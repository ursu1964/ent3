"""Recovery-service-only PostgreSQL adapter for approval consumption.

This adapter belongs in the separately trusted recovery service. The application
repository has no database credential that can call the controlled operation.
"""

from __future__ import annotations

import base64
import hashlib
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol, cast

from sqlalchemy import text
from sqlalchemy.engine.row import RowMapping
from sqlalchemy.orm import Session

from ent3.persistence.generation_anchor import LedgerRecord, canonical_json
from ent3.persistence.recovery_authority import (
    OwnerAuthorizationChallenge,
    OwnerAuthorizationEvidence,
    OwnerTransitionIntent,
    RecoveryAuthority,
    RecoveryDocument,
    TransitionProposal,
)
from ent3.security.approvals import (
    ApprovalConsumptionOutcome,
    ApprovalConsumptionResult,
    ApprovalScope,
)
from ent3.security.exceptions import IdentityValidationError
from ent3.security.identity_evidence import (
    IdentityEvidenceTrust,
    require_runtime_identity_trust,
    verify_signed_identity_evidence,
)


class SessionFactory(Protocol):
    def __call__(self) -> Session: ...


class CurrentRecoveryAuthority(Protocol):
    @property
    def test_only(self) -> bool: ...

    def validate_current_state(self) -> RecoveryDocument: ...


class RecoveryDatabaseError(RuntimeError):
    """The controlled PostgreSQL recovery operation could not be established."""


@dataclass(frozen=True, slots=True)
class RecoveryTransitionResult:
    transition_id: uuid.UUID
    restore_epoch: uuid.UUID
    generation: int
    active: bool
    invalidated_approvals: int
    audit_event_id: uuid.UUID


class PostgresRecoveryTransitionAdapter:
    """Persist only the exact signed state committed by the online anchor.

    The recovery service verifies the owner signature and anchor ledger record before calling
    this adapter. PostgreSQL independently checks the signed document's bounded shape,
    generation and legal lifecycle position, and applies the complete DB transition atomically.
    """

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def current_epoch(self) -> uuid.UUID:
        with self._session_factory() as session, session.begin():
            state = (
                session.execute(text("SELECT * FROM ent3.lock_recovery_state()"))
                .mappings()
                .one_or_none()
            )
            if state is None:
                raise RecoveryDatabaseError("database has no current recovery epoch")
            return cast(uuid.UUID, state["restore_epoch"])

    @contextmanager
    def locked_transaction(self) -> Iterator[tuple[Session, RowMapping | None]]:
        """Hold the shared PostgreSQL recovery lock across anchor and database changes."""
        with self._session_factory() as session:
            with session.begin():
                locked = (
                    session.execute(text("SELECT * FROM ent3.lock_recovery_state()"))
                    .mappings()
                    .one_or_none()
                )
                yield session, locked

    def apply_anchored_transition_locked(
        self,
        session: Session,
        *,
        document: RecoveryDocument,
        anchor_record: LedgerRecord,
    ) -> RecoveryTransitionResult:
        _verify_anchor_binding(document, anchor_record)
        try:
            session.execute(
                text(
                    "SELECT * FROM ent3.record_recovery_transition(:transition_id, "
                    ":signed_state, :anchor_digest)"
                ),
                {
                    "transition_id": anchor_record.request_id,
                    "signed_state": document.encoded(),
                    "anchor_digest": bytes.fromhex(anchor_record.record_digest),
                },
            ).one()
            row = (
                session.execute(
                    text("SELECT * FROM ent3.apply_recovery_transition(:transition_id)"),
                    {"transition_id": anchor_record.request_id},
                )
                .mappings()
                .one()
            )
            return RecoveryTransitionResult(
                transition_id=row["transition_id"],
                restore_epoch=row["restore_epoch"],
                generation=row["authority_generation"],
                active=row["authority_active"],
                invalidated_approvals=row["invalidated_approvals"],
                audit_event_id=row["audit_event_id"],
            )
        except Exception as exc:
            raise RecoveryDatabaseError("anchored recovery transition failed closed") from exc

    def verify_prepared_transition(self, transition_id: uuid.UUID) -> datetime:
        try:
            with self._session_factory() as session, session.begin():
                row = (
                    session.execute(
                        text("SELECT * FROM ent3.verify_recovery_transition(:transition_id)"),
                        {"transition_id": transition_id},
                    )
                    .mappings()
                    .one()
                )
                return cast(datetime, row["verified_at"])
        except Exception as exc:
            raise RecoveryDatabaseError("recovery verification failed closed") from exc


class RecoveryTransitionCoordinator:
    """Serialize owner transitions, anchor advancement, and DB application lock-first."""

    def __init__(
        self,
        *,
        database: PostgresRecoveryTransitionAdapter,
        authority: RecoveryAuthority,
    ) -> None:
        self._database = database
        self._authority = authority

    def create_owner_challenge(
        self,
        intent: OwnerTransitionIntent,
        *,
        actor_id: str,
        owner_key_id: str,
    ) -> OwnerAuthorizationChallenge:
        """Derive current state under the DB lock; never trust generation from the peer."""
        reconcile_completed = False
        challenge: OwnerAuthorizationChallenge | None = None
        with self._database.locked_transaction() as (session, locked_state):
            head = self._authority.anchor.head()
            current = None
            if head.generation > 0:
                current, record = self._authority.latest_anchored_transition()
                if not _locked_state_matches(locked_state, current):
                    db_generation = (
                        cast(int, locked_state["authority_generation"])
                        if locked_state is not None
                        else 0
                    )
                    if record.generation != db_generation + 1:
                        raise RecoveryDatabaseError(
                            "anchor and database cannot be reconciled for owner authorization"
                        )
                    self._database.apply_anchored_transition_locked(
                        session, document=current, anchor_record=record
                    )
                    reconcile_completed = True
            elif locked_state is not None:
                raise RecoveryDatabaseError("database state exists without an anchor record")
            if not reconcile_completed:
                proposal = TransitionProposal(
                    transition_id=uuid.uuid4(),
                    transition=intent.transition,
                    epoch_id=intent.epoch_id,
                    previous_epoch_id=intent.previous_epoch_id,
                    actor_id=actor_id,
                    backup_id=intent.backup_id,
                    lifetime_seconds=intent.lifetime_seconds,
                )
                ready: bool | None = None
                if intent.transition.value == "activate":
                    ready = session.execute(
                        text("SELECT ent3.recovery_activation_ready()")
                    ).scalar_one()
                challenge = self._authority.create_owner_challenge(
                    proposal,
                    locked_database_state=locked_state,
                    activation_ready=ready,
                    owner_key_id=owner_key_id,
                )
        if reconcile_completed:
            raise RecoveryDatabaseError(
                "the pending anchored transition was reconciled; request a fresh challenge"
            )
        if challenge is None:
            raise RecoveryDatabaseError("owner challenge could not be established")
        return challenge

    def reconcile_startup(self) -> None:
        """Reconcile only an exact one-generation anchor lead; never activate state."""
        with self._database.locked_transaction() as (session, locked_state):
            head = self._authority.anchor.head()
            if head.generation == 0:
                if locked_state is not None:
                    raise RecoveryDatabaseError("database state exists without an anchor record")
                return
            document, record = self._authority.latest_anchored_transition()
            if _locked_state_matches(locked_state, document):
                return
            db_generation = (
                cast(int, locked_state["authority_generation"]) if locked_state is not None else 0
            )
            if record.generation != db_generation + 1:
                raise RecoveryDatabaseError("anchor and database state diverged")
            self._database.apply_anchored_transition_locked(
                session, document=document, anchor_record=record
            )
        with self._database.locked_transaction() as (_session, locked_state):
            head = self._authority.anchor.head()
            document, _record = self._authority.latest_anchored_transition()
            if not _locked_state_matches(locked_state, document):
                raise RecoveryDatabaseError("startup reconciliation was not confirmed")
            if document.active:
                self._authority.validate_current_state()

    def transition(
        self,
        proposal: TransitionProposal,
        *,
        owner_evidence: OwnerAuthorizationEvidence | None = None,
    ) -> RecoveryTransitionResult:
        with self._database.locked_transaction() as (session, locked_state):
            head = self._authority.anchor.head()
            synchronized = head.generation == 0 and locked_state is None
            if head.generation > 0:
                anchored_document, anchored_record = self._authority.latest_anchored_transition()
                synchronized = _locked_state_matches(locked_state, anchored_document)
                if not synchronized:
                    database_generation = (
                        locked_state["authority_generation"] if locked_state is not None else 0
                    )
                    if anchored_record.generation != database_generation + 1:
                        raise RecoveryDatabaseError(
                            "anchor and database differ by more than one transition"
                        )
                    return self._database.apply_anchored_transition_locked(
                        session, document=anchored_document, anchor_record=anchored_record
                    )
            if not synchronized:
                raise RecoveryDatabaseError(
                    "anchor and database recovery state cannot be reconciled"
                )
            database_epoch = (
                cast(uuid.UUID, locked_state["restore_epoch"]) if locked_state is not None else None
            )
            activation_ready: bool | None = None
            if proposal.transition.value == "activate":
                activation_ready = session.execute(
                    text("SELECT ent3.recovery_activation_ready()")
                ).scalar_one()
                if activation_ready is not True:
                    raise RecoveryDatabaseError(
                        "database verification is required before activation"
                    )
            document = self._authority.transition(
                proposal,
                locked_database_epoch=database_epoch,
                locked_database_state=locked_state,
                activation_ready=activation_ready,
                owner_evidence=owner_evidence,
            )
            anchor_record = self._authority.anchor.latest_record()
            if anchor_record is None:
                raise RecoveryDatabaseError("anchor did not commit the transition record")
            return self._database.apply_anchored_transition_locked(
                session, document=document, anchor_record=anchor_record
            )

    def verify_prepared_transition(self, transition_id: uuid.UUID) -> datetime:
        """Record DB-derived lifecycle checks before any activation can be authorized."""
        return self._database.verify_prepared_transition(transition_id)


class PostgresRecoveryServiceAdapter:
    """Validate identity and external recovery state under a DB transaction lock.

    ``lock_recovery_state`` takes a transaction-scoped PostgreSQL advisory lock.
    The online anchor check occurs before the approval function is called and before that
    transaction can release the lock. Current database timestamps, not caller time, bound
    identity and recovery evidence. The operation remains fail-closed while the installed
    SQL function verifies the authenticated service identity and active recovery state.
    """

    def __init__(
        self,
        *,
        session_factory: SessionFactory,
        recovery_authority: CurrentRecoveryAuthority,
        identity_trust: IdentityEvidenceTrust,
        identity_audience: str,
        test_only: bool = False,
    ) -> None:
        self._session_factory = session_factory
        self._recovery_authority = recovery_authority
        self._identity_trust = identity_trust
        self._identity_audience = identity_audience
        self.test_only = bool(test_only or recovery_authority.test_only or identity_trust.test_only)

    def require_runtime(self) -> None:
        if self.test_only:
            raise PermissionError("synthetic recovery service dependencies are test-only")
        require_runtime_identity_trust(self._identity_trust)

    def consume(
        self,
        *,
        approval_id: str,
        scope: ApprovalScope,
        identity_evidence: bytes,
        expected_revision: int | None,
    ) -> ApprovalConsumptionResult:
        try:
            self.require_runtime()
            return self._consume_locked(
                approval_id=approval_id,
                scope=scope,
                identity_evidence=identity_evidence,
                expected_revision=expected_revision,
            )
        except (IdentityError, IdentityValidationError):
            return ApprovalConsumptionResult(outcome=ApprovalConsumptionOutcome.IDENTITY_STALE)
        except Exception:
            # Database, authority, and ambiguous transaction errors all fail closed. An
            # unknown commit outcome is never retried here because external work may exist.
            return ApprovalConsumptionResult(outcome=ApprovalConsumptionOutcome.RECOVERY_BLOCKED)

    def _consume_locked(
        self,
        *,
        approval_id: str,
        scope: ApprovalScope,
        identity_evidence: bytes,
        expected_revision: int | None,
    ) -> ApprovalConsumptionResult:
        task_id = uuid.UUID(scope.task_id)
        execution_id = uuid.UUID(scope.execution_id or "")
        action_attempt_id = uuid.UUID(scope.action_attempt_id or "")
        with self._session_factory() as session:
            if not session.in_transaction():
                session.begin()
            try:
                locked = (
                    session.execute(text("SELECT * FROM ent3.lock_recovery_state()"))
                    .mappings()
                    .one_or_none()
                )
                if locked is None:
                    raise RecoveryDatabaseError("database has no current recovery state")

                # This is deliberately online and performed while the DB transaction lock
                # is held. Matching a generation alone is not proof against same-generation
                # rollback; controlled restore must rotate the epoch before reactivation.
                document = self._recovery_authority.validate_current_state()
                database_now = session.execute(text("SELECT clock_timestamp()")).scalar_one()
                if not self._matches_locked_state(locked, document, database_now):
                    raise RecoveryDatabaseError("database and anchored recovery state differ")

                verified = verify_signed_identity_evidence(
                    identity_evidence,
                    self._identity_trust,
                    expected_audience=self._identity_audience,
                    now=database_now,
                    maximum_lifetime=timedelta(minutes=10),
                )
                if (
                    verified.principal_id != scope.requested_by
                    or verified.tenant_id != scope.tenant_id
                    or scope.project_id not in verified.project_ids
                ):
                    raise IdentityError("signed identity does not authorize this scope")

                session.execute(
                    text(
                        "SELECT set_config('ent3.tenant_id', :tenant, true), "
                        "set_config('ent3.project_id', :project, true)"
                    ),
                    {"tenant": scope.tenant_id, "project": scope.project_id},
                )

                result = session.execute(
                    text(
                        "SELECT outcome, consumption_id, approval_revision, approver_id, "
                        "historical FROM ent3.consume_approval(:approval_id, :task_id, "
                        ":execution_id, :action_attempt_id, :requester_id, :action, "
                        ":resource_id, :policy_version, :idempotency_key, :request_digest, "
                        ":correlation_id, :expected_revision)"
                    ),
                    {
                        "approval_id": approval_id,
                        "task_id": task_id,
                        "execution_id": execution_id,
                        "action_attempt_id": action_attempt_id,
                        "requester_id": verified.principal_id,
                        "action": scope.action.value,
                        "resource_id": scope.resource_id,
                        "policy_version": scope.policy_version,
                        "idempotency_key": scope.idempotency_key,
                        "request_digest": _request_digest(scope),
                        "correlation_id": scope.correlation_id,
                        "expected_revision": expected_revision,
                    },
                ).one()
                try:
                    session.commit()
                except Exception:
                    try:
                        session.rollback()
                    except Exception:
                        # The connection may already be gone after a server-side commit.
                        # Reconciliation uses a fresh connection below.
                        pass
                    reconciled = self._reconcile_ambiguous_commit(
                        approval_id=approval_id, scope=scope
                    )
                    if reconciled is not None:
                        return reconciled
                    raise RecoveryDatabaseError("approval commit outcome is unknown") from None
                return ApprovalConsumptionResult(
                    outcome=ApprovalConsumptionOutcome(result.outcome),
                    approver_id=result.approver_id,
                    revision=result.approval_revision,
                    consumption_id=(str(result.consumption_id) if result.consumption_id else None),
                    historical=bool(result.historical),
                )
            except Exception:
                session.rollback()
                raise

    def _reconcile_ambiguous_commit(
        self, *, approval_id: str, scope: ApprovalScope
    ) -> ApprovalConsumptionResult | None:
        """Read durable idempotency evidence on a new connection; never replay effects."""
        with self._session_factory() as session, session.begin():
            session.execute(
                text(
                    "SELECT set_config('ent3.tenant_id', :tenant, true), "
                    "set_config('ent3.project_id', :project, true)"
                ),
                {"tenant": scope.tenant_id, "project": scope.project_id},
            )
            row = (
                session.execute(
                    text(
                        "SELECT outcome, consumption_id, approval_revision, approver_id, "
                        "historical FROM ent3.reconcile_approval_consumption("
                        ":approval_id, :attempt_id, :idempotency_key, :request_digest)"
                    ),
                    {
                        "approval_id": approval_id,
                        "attempt_id": uuid.UUID(scope.action_attempt_id or ""),
                        "idempotency_key": scope.idempotency_key,
                        "request_digest": _request_digest(scope),
                    },
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                return None
            if row["outcome"] == ApprovalConsumptionOutcome.IDEMPOTENCY_CONFLICT.value:
                return ApprovalConsumptionResult(
                    outcome=ApprovalConsumptionOutcome.IDEMPOTENCY_CONFLICT
                )
            if row["outcome"] != ApprovalConsumptionOutcome.CONSUMED.value:
                return None
            return ApprovalConsumptionResult(
                outcome=ApprovalConsumptionOutcome.CONSUMED,
                approver_id=row["approver_id"],
                revision=row["approval_revision"],
                consumption_id=str(row["consumption_id"]),
                historical=True,
            )

    @staticmethod
    def _matches_locked_state(
        locked: RowMapping, document: RecoveryDocument, database_now: datetime
    ) -> bool:
        return bool(
            locked["restore_epoch"] == document.epoch_id
            and locked["authority_generation"] == document.generation
            and locked["authority_state_digest"] == hashlib.sha256(document.encoded()).digest()
            and locked["authority_active"] is True
            and locked["authorization_expires_at"] == document.expires_at
            and document.active
            and document.expires_at > database_now
            and document.issued_at <= database_now
        )


class IdentityError(RuntimeError):
    """Cross-process identity evidence failed validation or scope binding."""


def _request_digest(scope: ApprovalScope) -> bytes:
    identity: dict[str, object] = {
        "requested_by": scope.requested_by,
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "task_id": scope.task_id,
        "execution_id": scope.execution_id,
        "action_attempt_id": scope.action_attempt_id,
        "action": scope.action.value,
        "resource_id": scope.resource_id,
        "policy_version": scope.policy_version,
        "idempotency_key": scope.idempotency_key,
    }
    payload = json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).digest()


def _verify_anchor_binding(document: RecoveryDocument, record: LedgerRecord) -> None:
    try:
        anchored_state = base64.urlsafe_b64decode(
            record.signed_state + "=" * (-len(record.signed_state) % 4)
        )
        digest_fields = record.model_dump(mode="json", exclude={"record_digest"})
        computed_record_digest = hashlib.sha256(canonical_json(digest_fields)).hexdigest()
    except (TypeError, ValueError) as exc:
        raise RecoveryDatabaseError("anchor record is malformed") from exc
    if (
        anchored_state != document.encoded()
        or record.state_digest != hashlib.sha256(document.encoded()).hexdigest()
        or record.record_digest != computed_record_digest
        or record.authority_id != document.authority_id
        or record.generation != document.generation
        or record.transition != document.transition.value
        or record.actor_id != document.actor_id
        or record.occurred_at != document.issued_at
    ):
        raise RecoveryDatabaseError("signed state does not match the durable anchor record")


def _locked_state_matches(locked: RowMapping | None, document: RecoveryDocument) -> bool:
    if locked is None:
        return False
    return bool(
        locked["restore_epoch"] == document.epoch_id
        and locked["authority_generation"] == document.generation
        and locked["authority_state_digest"] == hashlib.sha256(document.encoded()).digest()
        and locked["authority_active"] is document.active
        and locked["authorization_expires_at"] == document.expires_at
    )
