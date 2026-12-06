"""Human approval contracts and a persistence-neutral validation service."""

from datetime import datetime
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ent3.security.actions import Action
from ent3.security.identifiers import CanonicalIdentifier
from ent3.security.principals import (
    AuthenticatedPrincipal,
    PrincipalKind,
    has_trusted_issuance,
)


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    REVOKED = "revoked"
    EXPIRED = "expired"
    CONSUMED = "consumed"


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    approval_id: CanonicalIdentifier
    requested_by: CanonicalIdentifier
    tenant_id: CanonicalIdentifier
    project_id: CanonicalIdentifier
    task_id: CanonicalIdentifier
    execution_id: CanonicalIdentifier | None = None
    action_attempt_id: CanonicalIdentifier | None = None
    idempotency_key: CanonicalIdentifier | None = None
    action: Action
    resource_id: CanonicalIdentifier
    policy_version: CanonicalIdentifier
    correlation_id: CanonicalIdentifier | None = None
    expires_at: datetime
    status: ApprovalStatus = ApprovalStatus.PENDING
    revision: int = Field(default=0, ge=0)
    remaining_uses: int = Field(default=1, ge=0)

    @field_validator("expires_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("approval expiry must be timezone-aware")
        return value


class ApprovalRecord(ApprovalRequest):
    approver: AuthenticatedPrincipal | None = None
    decision_reason: str | None = Field(default=None, max_length=128, pattern=r"^[a-z0-9_.-]+$")


class ApprovalScope(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    requested_by: CanonicalIdentifier
    tenant_id: CanonicalIdentifier
    project_id: CanonicalIdentifier
    task_id: CanonicalIdentifier
    execution_id: CanonicalIdentifier | None = None
    action_attempt_id: CanonicalIdentifier | None = None
    idempotency_key: CanonicalIdentifier | None = None
    correlation_id: CanonicalIdentifier | None = None
    action: Action
    resource_id: CanonicalIdentifier
    policy_version: CanonicalIdentifier


class ApprovalValidation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    valid: bool
    reason: str | None = None
    approver_id: str | None = None


class ApprovalConsumptionOutcome(StrEnum):
    CONSUMED = "consumed"
    MISSING = "missing"
    NOT_APPROVED = "not_approved"
    SCOPE_MISMATCH = "scope_mismatch"
    APPROVER_UNAUTHORIZED = "approver_unauthorized"
    EXPIRED = "expired"
    REVOKED = "revoked"
    POLICY_VERSION_MISMATCH = "policy_version_mismatch"
    REPLAYED = "replayed"
    STALE_REVISION = "stale_revision"
    NO_REMAINING_USAGE = "no_remaining_usage"
    IDEMPOTENCY_CONFLICT = "idempotency_conflict"
    IDENTITY_STALE = "identity_stale"
    RECOVERY_BLOCKED = "recovery_blocked"


class ApprovalConsumptionResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    outcome: ApprovalConsumptionOutcome
    approver_id: CanonicalIdentifier | None = None
    revision: int | None = Field(default=None, ge=0)
    consumption_id: str | None = None
    historical: bool = False

    @property
    def consumed(self) -> bool:
        return self.outcome is ApprovalConsumptionOutcome.CONSUMED and not self.historical


class ApprovalTransition(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    approval_id: str
    previous_status: ApprovalStatus
    new_status: ApprovalStatus
    actor: AuthenticatedPrincipal
    transitioned_at: datetime
    reason_code: str | None = Field(default=None, max_length=128, pattern=r"^[a-z0-9_.-]+$")

    @field_validator("transitioned_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("approval transition timestamp must be timezone-aware")
        return value


class ApprovalTransitionResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    changed: bool
    reason: str | None = None


class ApprovalStore(Protocol):
    """Persistence adapter contract; production atomicity must be integration-tested."""

    def get(self, approval_id: str) -> ApprovalRecord | None:
        """Fetch current approval state."""

    def validate_and_consume(
        self,
        approval_id: str,
        scope: ApprovalScope,
        *,
        now: datetime,
        expected_revision: int | None = None,
        principal: AuthenticatedPrincipal | None = None,
    ) -> ApprovalConsumptionResult:
        """Atomically validate current authority and consume it in one transaction.

        A persistent adapter must read the authoritative row under transaction/lock, compare
        every scope field and policy version, validate current status, approver authority,
        expiry/revocation, remaining usage and optional revision, then consume and append
        evidence before commit. No earlier ApprovalRecord snapshot may authorize this call.
        """

    def is_authorized_approver(
        self, approver: AuthenticatedPrincipal, scope: ApprovalScope
    ) -> bool:
        """Confirm current authority to approve this exact scope."""

    def transition(self, transition: ApprovalTransition) -> bool:
        """Atomically transition from previous_status and append attributable evidence."""


class ApprovalService:
    """Validate exact-scope human approval before a consequential boundary."""

    def __init__(self, store: ApprovalStore) -> None:
        self._store = store

    def transition(
        self,
        approval_id: str,
        new_status: ApprovalStatus,
        actor: AuthenticatedPrincipal,
        *,
        now: datetime,
        reason_code: str | None = None,
    ) -> ApprovalTransitionResult:
        """Approve, reject, cancel or revoke using explicit actor and state checks."""
        record = self._store.get(approval_id)
        if record is None:
            return ApprovalTransitionResult(changed=False, reason="approval_missing")
        expected = {
            ApprovalStatus.APPROVED: ApprovalStatus.PENDING,
            ApprovalStatus.REJECTED: ApprovalStatus.PENDING,
            ApprovalStatus.CANCELLED: ApprovalStatus.PENDING,
            ApprovalStatus.REVOKED: ApprovalStatus.APPROVED,
        }.get(new_status)
        if expected is None or record.status is not expected:
            return ApprovalTransitionResult(changed=False, reason="invalid_transition")
        scope = ApprovalScope(
            requested_by=record.requested_by,
            tenant_id=record.tenant_id,
            project_id=record.project_id,
            task_id=record.task_id,
            action=record.action.value,
            resource_id=record.resource_id,
            policy_version=record.policy_version,
        )
        if not has_trusted_issuance(actor, at=now):
            return ApprovalTransitionResult(changed=False, reason="actor_identity_untrusted")
        if new_status is ApprovalStatus.CANCELLED:
            if actor.principal_id != record.requested_by:
                return ApprovalTransitionResult(changed=False, reason="canceller_unauthorized")
        elif actor.kind is not PrincipalKind.HUMAN or not self._store.is_authorized_approver(
            actor, scope
        ):
            return ApprovalTransitionResult(changed=False, reason="approver_unauthorized")
        if now.tzinfo is None or now.utcoffset() is None:
            return ApprovalTransitionResult(changed=False, reason="invalid_timestamp")
        if now >= record.expires_at and new_status in {
            ApprovalStatus.APPROVED,
            ApprovalStatus.REJECTED,
            ApprovalStatus.CANCELLED,
        }:
            return ApprovalTransitionResult(changed=False, reason="approval_expired")
        transitioned = self._store.transition(
            ApprovalTransition(
                approval_id=approval_id,
                previous_status=expected,
                new_status=new_status,
                actor=actor,
                transitioned_at=now,
                reason_code=reason_code,
            )
        )
        if not transitioned:
            return ApprovalTransitionResult(changed=False, reason="state_conflict")
        return ApprovalTransitionResult(changed=True)

    def validate_and_consume(
        self,
        approval_id: str,
        scope: ApprovalScope,
        *,
        now: datetime,
        principal: AuthenticatedPrincipal | None = None,
    ) -> ApprovalValidation:
        if now.tzinfo is None or now.utcoffset() is None:
            return ApprovalValidation(valid=False, reason="invalid_timestamp")
        result = self._store.validate_and_consume(approval_id, scope, now=now, principal=principal)
        return ApprovalValidation(
            valid=result.consumed,
            reason=None if result.consumed else result.outcome.value,
            approver_id=result.approver_id,
        )
