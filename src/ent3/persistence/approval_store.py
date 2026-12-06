"""PostgreSQL approval store using database-controlled mutation functions."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ent3.persistence.context import TenantProjectContext
from ent3.persistence.models import Approval, ApproverAuthority, PrincipalMembership
from ent3.security.actions import Action
from ent3.security.approvals import (
    ApprovalConsumptionOutcome,
    ApprovalConsumptionResult,
    ApprovalRecord,
    ApprovalScope,
    ApprovalStatus,
    ApprovalTransition,
)
from ent3.security.identifiers import is_canonical_identifier
from ent3.security.principals import (
    AuthenticatedPrincipal,
    has_trusted_issuance,
    was_trusted_issued,
)


class PostgresApprovalStore:
    """Read scoped approval state; delegate consumption to the recovery service."""

    def __init__(
        self,
        session: Session,
        context: TenantProjectContext,
        recovery_service: ApprovalRecoveryService | None = None,
    ) -> None:
        self._session = session
        self._context = context
        self._recovery_service = recovery_service

    def get(self, approval_id: str) -> ApprovalRecord | None:
        row = self._session.scalar(
            select(Approval).where(
                Approval.approval_id == approval_id,
                Approval.tenant_id == self._context.tenant_id,
                Approval.project_id == self._context.project_id,
            )
        )
        if row is None:
            return None
        return ApprovalRecord(
            approval_id=row.approval_id,
            requested_by=row.requested_by,
            tenant_id=str(row.tenant_id),
            project_id=str(row.project_id),
            task_id=str(row.task_id),
            execution_id=str(row.execution_id),
            action_attempt_id=str(row.action_attempt_id),
            idempotency_key=None,
            action=Action(row.action),
            resource_id=row.resource_id,
            policy_version=row.policy_version,
            expires_at=row.expires_at,
            status=ApprovalStatus(row.status),
            revision=row.revision,
            remaining_uses=row.remaining_uses,
            approver=None,
        )

    def validate_and_consume(
        self,
        approval_id: str,
        scope: ApprovalScope,
        *,
        now: datetime,
        expected_revision: int | None = None,
        principal: AuthenticatedPrincipal | None = None,
        identity_evidence: bytes | None = None,
    ) -> ApprovalConsumptionResult:
        if not self._valid_request_identity(scope, principal, now):
            return ApprovalConsumptionResult(outcome=ApprovalConsumptionOutcome.SCOPE_MISMATCH)
        if self._recovery_service is None or identity_evidence is None:
            return ApprovalConsumptionResult(outcome=ApprovalConsumptionOutcome.RECOVERY_BLOCKED)
        return self._recovery_service.consume(
            approval_id=approval_id,
            scope=scope,
            identity_evidence=identity_evidence,
            expected_revision=expected_revision,
        )

    def is_authorized_approver(
        self, approver: AuthenticatedPrincipal, scope: ApprovalScope
    ) -> bool:
        if not was_trusted_issued(approver):
            return False
        if not self._session.in_transaction():
            raise RuntimeError("authority checks require an active unit-of-work transaction")
        row = self._session.scalar(
            select(ApproverAuthority.authority_id)
            .join(
                PrincipalMembership,
                (PrincipalMembership.tenant_id == ApproverAuthority.tenant_id)
                & (PrincipalMembership.project_id == ApproverAuthority.project_id)
                & (PrincipalMembership.principal_id == ApproverAuthority.principal_id),
            )
            .where(
                ApproverAuthority.tenant_id == self._context.tenant_id,
                ApproverAuthority.project_id == self._context.project_id,
                ApproverAuthority.principal_id == approver.principal_id,
                ApproverAuthority.action == scope.action.value,
                ApproverAuthority.resource_id == scope.resource_id,
                ApproverAuthority.source_state == "available",
                ApproverAuthority.revoked_at.is_(None),
                ApproverAuthority.valid_from <= text("clock_timestamp()"),
                ApproverAuthority.valid_until > text("clock_timestamp()"),
                ApproverAuthority.last_verified_at <= text("clock_timestamp()"),
                PrincipalMembership.membership_state == "active",
                PrincipalMembership.valid_from <= text("clock_timestamp()"),
                (
                    PrincipalMembership.valid_to.is_(None)
                    | (PrincipalMembership.valid_to > text("clock_timestamp()"))
                ),
            )
            .limit(1)
        )
        return row is not None

    def transition(self, transition: ApprovalTransition) -> bool:
        if not self._session.in_transaction():
            raise RuntimeError("approval transitions require an active unit-of-work transaction")
        if not has_trusted_issuance(transition.actor, at=transition.transitioned_at):
            return False
        record = self.get(transition.approval_id)
        if record is None:
            return False
        outcome = self._session.scalar(
            text(
                "SELECT ent3.transition_approval(:approval_id, :previous_status, "
                ":new_status, :actor_id, :reason_code, :expected_revision)"
            ),
            {
                "approval_id": transition.approval_id,
                "previous_status": transition.previous_status.value,
                "new_status": transition.new_status.value,
                "actor_id": transition.actor.principal_id,
                "reason_code": transition.reason_code,
                "expected_revision": record.revision,
            },
        )
        return isinstance(outcome, str) and outcome == "changed"

    @staticmethod
    def _valid_request_identity(
        scope: ApprovalScope,
        principal: AuthenticatedPrincipal | None,
        now: datetime,
    ) -> bool:
        return bool(
            principal is not None
            and has_trusted_issuance(principal, at=now)
            and principal.principal_id == scope.requested_by
            and principal.tenant_id == scope.tenant_id
            and scope.project_id in principal.project_ids
            and scope.execution_id
            and scope.action_attempt_id
            and scope.idempotency_key
            and scope.correlation_id
            and is_canonical_identifier(scope.idempotency_key)
            and is_canonical_identifier(scope.correlation_id)
        )


class ApprovalRecoveryService(Protocol):
    """Separate recovery-service boundary; identity is supplied as signed evidence."""

    def consume(
        self,
        *,
        approval_id: str,
        scope: ApprovalScope,
        identity_evidence: bytes,
        expected_revision: int | None,
    ) -> ApprovalConsumptionResult: ...
