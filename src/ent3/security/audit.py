"""Minimized, typed security audit evidence without a persistence implementation."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from ent3.security.actions import Action
from ent3.security.decisions import AuthorizationDecision, DecisionOutcome, DenialReason
from ent3.security.identifiers import CanonicalIdentifier, contains_sensitive_credential_pattern
from ent3.security.principals import PrincipalKind

_SENSITIVE_KEY_PARTS = (
    "token",
    "password",
    "credential",
    "secret",
    "private_key",
    "privatekey",
    "authorization",
    "prompt",
    "payload",
)


class SecurityAuditEvent(BaseModel):
    """Allow-listed security event fields; arbitrary payloads are rejected."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    event_id: UUID
    decision_id: UUID | None = None
    correlation_id: CanonicalIdentifier
    principal_id: CanonicalIdentifier | None = None
    principal_kind: PrincipalKind | None = None
    tenant_id: CanonicalIdentifier | None = None
    project_id: CanonicalIdentifier | None = None
    action: Action | None
    resource_id: CanonicalIdentifier | None = None
    policy_version: CanonicalIdentifier
    outcome: DecisionOutcome
    denial_reason: DenialReason | None = None
    occurred_at: datetime
    approval_id: CanonicalIdentifier | None = None

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("audit timestamp must be timezone-aware")
        return value

    @model_validator(mode="after")
    def require_outcome_reason_consistency(self) -> "SecurityAuditEvent":
        if self.outcome is DecisionOutcome.ALLOW and self.denial_reason is not None:
            raise ValueError("allowed audit events cannot carry a denial reason")
        if self.outcome is not DecisionOutcome.ALLOW and self.denial_reason is None:
            raise ValueError("non-allow audit events require a stable reason")
        return self


def serialize_security_audit_event(event: SecurityAuditEvent) -> dict[str, Any]:
    """Serialize only the reviewed audit contract fields, using JSON-safe values."""
    allowed_fields = (
        "event_id",
        "decision_id",
        "correlation_id",
        "principal_id",
        "principal_kind",
        "tenant_id",
        "project_id",
        "action",
        "resource_id",
        "policy_version",
        "outcome",
        "denial_reason",
        "occurred_at",
        "approval_id",
    )
    # Revalidate because Pydantic's model_copy(update=...) intentionally skips validation.
    validated = SecurityAuditEvent.model_validate(
        {field: getattr(event, field) for field in allowed_fields}
    )
    serialized = validated.model_dump(mode="json", include=set(allowed_fields))
    return {field: serialized[field] for field in allowed_fields}


def audit_event_from_decision(decision: AuthorizationDecision) -> SecurityAuditEvent:
    """Create audit evidence from validated decision fields only."""
    return SecurityAuditEvent(
        event_id=decision.decision_id,
        decision_id=decision.decision_id,
        correlation_id=decision.correlation_id,
        principal_id=decision.principal_id,
        tenant_id=decision.tenant_id,
        project_id=decision.project_id,
        action=decision.action,
        resource_id=decision.resource_id,
        policy_version=decision.policy_version,
        outcome=decision.outcome,
        denial_reason=decision.denial_reason,
        occurred_at=decision.evaluated_at,
        approval_id=decision.approval_id,
    )


def redact_sensitive_fields(value: Mapping[str, Any]) -> tuple[dict[str, Any], tuple[str, ...]]:
    """Copy an audit mapping while dropping sensitive or unnecessary payload fields."""
    redacted: list[str] = []

    def clean(item: Any, prefix: str = "") -> Any:
        if not isinstance(item, Mapping):
            if isinstance(item, (list, tuple)):
                return [clean(element, prefix) for element in item]
            if isinstance(item, str) and contains_sensitive_credential_pattern(item):
                redacted.append(prefix or "value")
                return None
            return item
        result: dict[str, Any] = {}
        for key, nested in item.items():
            name = str(key)
            lowered = name.lower().replace("-", "_")
            path = f"{prefix}.{name}" if prefix else name
            if any(part in lowered for part in _SENSITIVE_KEY_PARTS):
                redacted.append(path)
                continue
            result[name] = clean(nested, path)
        return result

    cleaned = clean(value)
    return cleaned if isinstance(cleaned, dict) else {}, tuple(redacted)
