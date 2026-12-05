"""Authorization decision evidence contracts."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from ent3.security.actions import Action, RiskLevel
from ent3.security.identifiers import CanonicalIdentifier


class DecisionOutcome(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    REQUIRE_HUMAN_APPROVAL = "REQUIRE_HUMAN_APPROVAL"


class DenialReason(StrEnum):
    MISSING_IDENTITY = "missing_identity"
    INVALID_IDENTITY = "invalid_identity"
    EXPIRED_IDENTITY = "expired_identity"
    REVOKED_IDENTITY = "revoked_identity"
    MISSING_TENANT = "missing_tenant"
    MISSING_PROJECT = "missing_project"
    TENANT_MISMATCH = "tenant_mismatch"
    PROJECT_MISMATCH = "project_mismatch"
    UNKNOWN_ACTION = "unknown_action"
    UNKNOWN_RESOURCE = "unknown_resource"
    MISSING_RESOURCE = "missing_resource"
    POLICY_UNAVAILABLE = "policy_unavailable"
    POLICY_INACTIVE = "policy_inactive"
    DEFAULT_DENY = "default_deny"
    L4_PROHIBITED = "l4_prohibited"
    STATE_CHANGING_DISABLED = "state_changing_disabled"
    TOOL_EXECUTION_DISABLED = "tool_execution_disabled"
    APPROVAL_MISSING = "approval_missing"
    APPROVAL_INVALID = "approval_invalid"
    APPROVAL_REVALIDATION_REQUIRED = "approval_revalidation_required"
    POLICY_ERROR = "policy_error"
    PROVIDER_DISALLOWED = "provider_disallowed"
    MODEL_DISALLOWED = "model_disallowed"
    DATA_CLASS_DISALLOWED = "data_class_disallowed"
    MALFORMED_IDENTIFIER = "malformed_identifier"


class AuthorizationDecision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_id: UUID
    correlation_id: CanonicalIdentifier
    principal_id: CanonicalIdentifier | None = None
    tenant_id: CanonicalIdentifier | None = None
    project_id: CanonicalIdentifier | None = None
    action: Action | None
    resource_id: CanonicalIdentifier | None = None
    risk_level: RiskLevel | None = None
    policy_version: CanonicalIdentifier
    outcome: DecisionOutcome
    denial_reason: DenialReason | None = None
    evaluated_at: datetime
    approval_id: CanonicalIdentifier | None = None

    @field_validator("evaluated_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("decision timestamp must be timezone-aware")
        return value

    @model_validator(mode="after")
    def require_outcome_reason_consistency(self) -> "AuthorizationDecision":
        if self.outcome is DecisionOutcome.ALLOW and self.denial_reason is not None:
            raise ValueError("allowed decisions cannot carry a denial reason")
        if self.outcome is not DecisionOutcome.ALLOW and self.denial_reason is None:
            raise ValueError("non-allow decisions require a stable reason")
        return self
