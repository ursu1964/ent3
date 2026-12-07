"""Tenant-scoped repositories; all writes participate in the caller's UnitOfWork."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from ent3.persistence.context import TenantProjectContext
from ent3.persistence.events import EventEnvelope, validate_event
from ent3.persistence.models import (
    ActionAttempt,
    Approval,
    ApprovalConsumption,
    ApprovalTransition,
    ApproverAuthority,
    Execution,
    LifecycleEvent,
    OutboxDelivery,
    PolicyVersion,
    Principal,
    PrincipalMembership,
    Project,
    Task,
    Tenant,
)
from ent3.persistence.models import (
    SecurityAuditEvent as SecurityAuditRow,
)
from ent3.security.audit import SecurityAuditEvent, serialize_security_audit_event
from ent3.version import __version__


class IdempotencyConflict(ValueError):
    """An idempotency key is already bound to different canonical request bytes."""


def canonical_digest(value: Any) -> bytes:
    """Create the fixed SHA-256 request identity digest used for replay guards."""
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if len(payload.encode("utf-8")) > 65_536:
        raise ValueError("canonical request exceeds 64 KiB")
    return hashlib.sha256(payload.encode("utf-8")).digest()


class TenantProjectRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_keys(self, tenant_key: str, project_key: str) -> TenantProjectContext | None:
        row = self._session.execute(
            select(Project.tenant_id, Project.project_id)
            .join(Tenant, Tenant.tenant_id == Project.tenant_id)
            .where(Tenant.tenant_key == tenant_key, Project.project_key == project_key)
        ).one_or_none()
        if row is None:
            return None
        return TenantProjectContext(tenant_id=row.tenant_id, project_id=row.project_id)

    def add_tenant(self, tenant_key: str, *, now: datetime | None = None) -> Tenant:
        tenant = Tenant(tenant_key=tenant_key, created_at=now or datetime.now(UTC), revision=0)
        self._session.add(tenant)
        return tenant

    def add_project(
        self, tenant_id: UUID, project_key: str, *, now: datetime | None = None
    ) -> Project:
        project = Project(
            tenant_id=tenant_id,
            project_key=project_key,
            created_at=now or datetime.now(UTC),
            revision=0,
        )
        self._session.add(project)
        return project


class PrincipalRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, principal_id: str) -> Principal | None:
        return self._session.get(Principal, principal_id)

    def record_verified_identity(
        self,
        *,
        principal_id: str,
        kind: str,
        issuer: str,
        subject_digest: bytes,
        identity_source: str,
        source_revision: str,
        verified_at: datetime,
        valid_until: datetime,
        identity_revision: int,
    ) -> Principal:
        """Persist provider-synchronized state; this record never authenticates a caller."""
        row = self._session.get(Principal, principal_id)
        values = {
            "kind": kind,
            "issuer": issuer,
            "subject_digest": subject_digest,
            "identity_source": identity_source,
            "source_revision": source_revision,
            "last_verified_at": verified_at,
            "valid_until": valid_until,
            "revoked_at": None,
            "identity_revision": identity_revision,
            "source_state": "available",
        }
        if row is None:
            row = Principal(principal_id=principal_id, created_at=verified_at, **values)
            self._session.add(row)
        else:
            for name, value in values.items():
                setattr(row, name, value)
        return row

    def mark_unavailable(self, principal_id: str) -> None:
        row = self._session.get(Principal, principal_id)
        if row is not None:
            row.source_state = "unavailable"


class MembershipRepository:
    def __init__(self, session: Session, context: TenantProjectContext) -> None:
        self._session = session
        self._context = context

    def get(self, principal_id: str) -> PrincipalMembership | None:
        return self._session.get(
            PrincipalMembership,
            (self._context.tenant_id, self._context.project_id, principal_id),
        )

    def add_or_revoke(
        self,
        principal_id: str,
        *,
        active: bool,
        now: datetime,
        revision: int,
    ) -> PrincipalMembership:
        row = self.get(principal_id)
        if row is None:
            row = PrincipalMembership(
                tenant_id=self._context.tenant_id,
                project_id=self._context.project_id,
                principal_id=principal_id,
                membership_state="active" if active else "revoked",
                valid_from=now,
                valid_to=None if active else now,
                revision=revision,
            )
            self._session.add(row)
        else:
            row.membership_state = "active" if active else "revoked"
            row.valid_from = now if active else row.valid_from
            row.valid_to = None if active else now
            row.revision = revision
        return row


class PolicyVersionRepository:
    def __init__(self, session: Session, context: TenantProjectContext) -> None:
        self._session = session
        self._context = context

    def add_immutable(
        self,
        version: str,
        content_digest: bytes,
        *,
        active_from: datetime,
        active_to: datetime | None = None,
    ) -> PolicyVersion:
        row = PolicyVersion(
            tenant_id=self._context.tenant_id,
            project_id=self._context.project_id,
            policy_version=version,
            content_digest=content_digest,
            active_from=active_from,
            active_to=active_to,
            created_at=datetime.now(UTC),
        )
        self._session.add(row)
        return row


class ApproverAuthorityRepository:
    def __init__(self, session: Session, context: TenantProjectContext) -> None:
        self._session = session
        self._context = context

    def add(
        self,
        *,
        principal_id: str,
        action: str,
        resource_id: str,
        source_revision: str,
        grant_revision: int,
        valid_from: datetime,
        valid_until: datetime,
        last_verified_at: datetime,
    ) -> ApproverAuthority:
        row = ApproverAuthority(
            tenant_id=self._context.tenant_id,
            project_id=self._context.project_id,
            principal_id=principal_id,
            action=action,
            resource_id=resource_id,
            source_revision=source_revision,
            grant_revision=grant_revision,
            valid_from=valid_from,
            valid_until=valid_until,
            last_verified_at=last_verified_at,
            source_state="available",
        )
        self._session.add(row)
        return row


class TaskRepository:
    def __init__(self, session: Session, context: TenantProjectContext) -> None:
        self._session = session
        self._context = context

    def create_with_outbox(
        self,
        *,
        submitter_id: str,
        idempotency_key: str,
        canonical_request: dict[str, Any],
        classification: str,
        destination: str,
        correlation_id: str,
        now: datetime,
        request_ref: str | None = None,
        payload_expires_at: datetime | None = None,
    ) -> Task:
        digest = canonical_digest(canonical_request)
        task_id = self._session.scalar(
            pg_insert(Task)
            .values(
                tenant_id=self._context.tenant_id,
                project_id=self._context.project_id,
                submitter_id=submitter_id,
                idempotency_key=idempotency_key,
                submission_digest=digest,
                classification=classification,
                created_at=now,
                updated_at=now,
                request_ref=request_ref,
                payload_expires_at=payload_expires_at,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    Task.tenant_id,
                    Task.project_id,
                    Task.submitter_id,
                    Task.idempotency_key,
                ]
            )
            .returning(Task.task_id)
        )
        if task_id is None:
            existing = self._session.scalar(
                select(Task).where(
                    Task.tenant_id == self._context.tenant_id,
                    Task.project_id == self._context.project_id,
                    Task.submitter_id == submitter_id,
                    Task.idempotency_key == idempotency_key,
                )
            )
            if existing is None:
                raise RuntimeError("idempotent task conflict could not be resolved")
            if existing.submission_digest != digest:
                raise IdempotencyConflict("task submission key was reused with a different request")
            return existing
        task = self._session.get(Task, task_id)
        if task is None:
            raise RuntimeError("inserted task could not be loaded in the current transaction")

        event_id = uuid4()
        event = EventEnvelope(
            schema_name="ent3.event-envelope",
            schema_version="1.0",
            event_id=event_id,
            event_type="task.submitted",
            event_class="state_transition",
            occurred_at=now,
            observed_at=now,
            source="ent3.persistence",
            source_version=__version__,
            tenant_id=str(self._context.tenant_id),
            project_id=str(self._context.project_id),
            actor_id=submitter_id,
            task_id=task.task_id,
            correlation_id=correlation_id,
            causation_id=None,
            parent_event_id=None,
            provenance={
                "kind": "system_transition",
                "method": "task_submission_unit_of_work",
                "evidence_refs": [f"task:{task.task_id}"],
            },
            lifecycle_state="submitted",
            outcome="accepted",
            classification={
                "level": classification,
                "retention_class": "lifecycle_event_90d",
                "legal_hold": False,
            },
            redaction={
                "state": "not_required",
                "policy_version": "redaction-v1",
                "redacted_fields": [],
            },
            data={
                "transition_id": str(uuid4()),
                "previous_state": None,
                "new_state": "submitted",
                "task_version": 0,
                "idempotency_ref": idempotency_key,
            },
        )
        validated = validate_event(event.model_dump(mode="json"))
        recorded_at = self._session.scalar(select(func.clock_timestamp()))
        if not isinstance(recorded_at, datetime):
            raise RuntimeError("database clock did not return a timestamp")
        envelope = validated.model_dump(mode="json")
        envelope["recorded_at"] = recorded_at.isoformat()
        lifecycle = LifecycleEvent(
            event_id=event_id,
            tenant_id=self._context.tenant_id,
            project_id=self._context.project_id,
            aggregate_type="task",
            aggregate_id=task.task_id,
            aggregate_version=0,
            event_type=validated.event_type,
            event_class=validated.event_class.value,
            schema_name=validated.schema_name,
            schema_version=validated.schema_version,
            occurred_at=validated.occurred_at,
            observed_at=validated.observed_at,
            recorded_at=recorded_at,
            source=validated.source,
            source_version=validated.source_version,
            correlation_id=validated.correlation_id,
            causation_id=validated.causation_id,
            parent_event_id=validated.parent_event_id,
            classification=validated.classification.level.value,
            redaction_state=validated.redaction.state.value,
            envelope=envelope,
        )
        self._session.add(lifecycle)
        self._session.flush()
        self._session.add(
            OutboxDelivery(
                tenant_id=self._context.tenant_id,
                project_id=self._context.project_id,
                event_id=event_id,
                destination=destination,
                idempotency_key=str(event_id),
                available_at=recorded_at,
                attempt_count=0,
                delivery_state="pending",
                created_at=recorded_at,
            )
        )
        return task


class LifecycleEventRepository:
    def __init__(self, session: Session, context: TenantProjectContext) -> None:
        self._session = session
        self._context = context

    def append(self, envelope: dict[str, Any]) -> LifecycleEvent:
        event = validate_event(envelope)
        if str(event.tenant_id) != str(self._context.tenant_id) or str(event.project_id) != str(
            self._context.project_id
        ):
            raise PermissionError("event scope differs from unit-of-work scope")
        self._validate_correction_refs(event)
        recorded_at = self._session.scalar(select(func.clock_timestamp()))
        if not isinstance(recorded_at, datetime):
            raise RuntimeError("database clock did not return a timestamp")
        payload = event.model_dump(mode="json")
        payload["recorded_at"] = recorded_at.isoformat()
        row = LifecycleEvent(
            event_id=event.event_id,
            tenant_id=self._context.tenant_id,
            project_id=self._context.project_id,
            aggregate_type=str(event.data.get("aggregate_type", "domain")),
            aggregate_id=event.task_id
            or event.execution_id
            or event.action_attempt_id
            or event.event_id,
            aggregate_version=event.data.get("aggregate_version"),
            event_type=event.event_type,
            event_class=event.event_class.value,
            schema_name=event.schema_name,
            schema_version=event.schema_version,
            occurred_at=event.occurred_at,
            observed_at=event.observed_at,
            recorded_at=recorded_at,
            source=event.source,
            source_version=event.source_version,
            correlation_id=event.correlation_id,
            causation_id=event.causation_id,
            parent_event_id=event.parent_event_id,
            correction_of=event.correction.correction_of if event.correction else None,
            supersedes=event.correction.supersedes if event.correction else None,
            correction_reason=event.correction.reason_code if event.correction else None,
            valid_from=event.correction.valid_from if event.correction else None,
            valid_to=event.correction.valid_to if event.correction else None,
            classification=event.classification.level.value,
            redaction_state=event.redaction.state.value,
            envelope=payload,
        )
        self._session.add(row)
        return row

    def _validate_correction_refs(self, event: EventEnvelope) -> None:
        if event.correction is None:
            return
        for reference in (event.correction.correction_of, event.correction.supersedes):
            if reference is None:
                continue
            target = self._session.scalar(
                select(LifecycleEvent).where(
                    LifecycleEvent.event_id == reference,
                    LifecycleEvent.tenant_id == self._context.tenant_id,
                    LifecycleEvent.project_id == self._context.project_id,
                )
            )
            if target is None or target.event_id == event.event_id:
                raise ValueError("correction references must exist in the same scope")
            seen = {event.event_id}
            current: LifecycleEvent | None = target
            while current is not None:
                if current.event_id in seen:
                    raise ValueError("correction/supersession cycle detected")
                seen.add(current.event_id)
                next_id = current.correction_of or current.supersedes
                if next_id is None:
                    break
                current = self._session.get(LifecycleEvent, next_id)


class SecurityAuditRepository:
    def __init__(self, session: Session, context: TenantProjectContext | None = None) -> None:
        self._session = session
        self._context = context

    def append(self, event: SecurityAuditEvent) -> SecurityAuditRow:
        serialize_security_audit_event(event)
        if self._context is None or event.approval_id is None:
            raise PermissionError(
                "authoritative audit evidence requires a scoped approval transition"
            )
        if str(event.tenant_id) != str(self._context.tenant_id) or str(event.project_id) != str(
            self._context.project_id
        ):
            raise PermissionError("audit event scope differs from unit-of-work scope")
        if not self._session.in_transaction():
            raise RuntimeError("authoritative audit writes require an active unit-of-work")
        approval_pk = self._session.scalar(
            select(Approval.approval_pk).where(
                Approval.approval_id == str(event.approval_id),
                Approval.tenant_id == self._context.tenant_id,
                Approval.project_id == self._context.project_id,
            )
        )
        if approval_pk is None:
            raise PermissionError("audit event does not identify a scoped persisted approval")
        transition_id = self._session.scalar(
            select(ApprovalTransition.transition_id)
            .where(
                ApprovalTransition.approval_pk == approval_pk,
                ApprovalTransition.tenant_id == self._context.tenant_id,
                ApprovalTransition.project_id == self._context.project_id,
            )
            .order_by(ApprovalTransition.revision.desc())
            .limit(1)
        )
        if transition_id is None:
            raise PermissionError("audit event has no persisted approval transition")
        event_id = self._session.scalar(
            select(func.ent3.write_approval_transition_audit(transition_id))
        )
        row = self._session.get(SecurityAuditRow, event_id)
        if row is None:
            raise RuntimeError("database audit operation did not persist transition evidence")
        return row


class OutboxRepository:
    def __init__(self, session: Session, context: TenantProjectContext) -> None:
        self._session = session
        self._context = context

    def by_event(self, event_id: UUID) -> list[OutboxDelivery]:
        return list(
            self._session.scalars(
                select(OutboxDelivery).where(
                    OutboxDelivery.tenant_id == self._context.tenant_id,
                    OutboxDelivery.project_id == self._context.project_id,
                    OutboxDelivery.event_id == event_id,
                )
            )
        )


class ExecutionRepository:
    def __init__(self, session: Session, context: TenantProjectContext) -> None:
        self._session = session
        self._context = context

    def get(self, execution_id: UUID) -> Execution | None:
        return self._session.scalar(
            select(Execution).where(
                Execution.execution_id == execution_id,
                Execution.tenant_id == self._context.tenant_id,
                Execution.project_id == self._context.project_id,
            )
        )


class ActionAttemptRepository:
    def __init__(self, session: Session, context: TenantProjectContext) -> None:
        self._session = session
        self._context = context

    def get(self, action_attempt_id: UUID) -> ActionAttempt | None:
        return self._session.scalar(
            select(ActionAttempt).where(
                ActionAttempt.action_attempt_id == action_attempt_id,
                ActionAttempt.tenant_id == self._context.tenant_id,
                ActionAttempt.project_id == self._context.project_id,
            )
        )


class ApprovalRepository:
    """Read-only approval repository; authoritative writes use SECURITY DEFINER functions."""

    def __init__(self, session: Session, context: TenantProjectContext) -> None:
        self._session = session
        self._context = context

    def get(self, approval_id: str) -> Approval | None:
        return self._session.scalar(
            select(Approval).where(
                Approval.approval_id == approval_id,
                Approval.tenant_id == self._context.tenant_id,
                Approval.project_id == self._context.project_id,
            )
        )

    def consumption(self, approval_pk: UUID, idempotency_key: str) -> ApprovalConsumption | None:
        return self._session.scalar(
            select(ApprovalConsumption).where(
                ApprovalConsumption.approval_pk == approval_pk,
                ApprovalConsumption.idempotency_key == idempotency_key,
            )
        )

    def transitions(self, approval_pk: UUID) -> list[ApprovalTransition]:
        return list(
            self._session.scalars(
                select(ApprovalTransition)
                .where(
                    ApprovalTransition.approval_pk == approval_pk,
                    ApprovalTransition.tenant_id == self._context.tenant_id,
                    ApprovalTransition.project_id == self._context.project_id,
                )
                .order_by(ApprovalTransition.revision)
            )
        )
