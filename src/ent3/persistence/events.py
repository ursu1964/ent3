"""Strict registered event-envelope profiles and the P01-T02 audit adapter."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ent3.security.audit import SecurityAuditEvent
from ent3.security.decisions import DecisionOutcome, DenialReason
from ent3.security.identifiers import CanonicalIdentifier
from ent3.security.principals import PrincipalKind
from ent3.version import __version__

MAX_EVENT_BYTES = 65_536
MAX_EVENT_DEPTH = 8
MAX_EVENT_PROPERTIES = 64


class EventClass(StrEnum):
    OBSERVED = "observed_event"
    ASSERTED = "asserted_dependency"
    INFERRED = "inferred_hypothesis"
    VERIFIED_CAUSAL = "verified_causal_relationship"
    POLICY_DECISION = "policy_decision"
    STATE_TRANSITION = "state_transition"
    TASK_EFFECT = "task_effect"
    RESOURCE_MEASUREMENT = "resource_measurement"
    HUMAN_AUTHORIZATION = "human_authorization"
    INCIDENT = "incident"
    RECOVERY_ACTION = "recovery_action"


class ProvenanceKind(StrEnum):
    DIRECT = "direct_observation"
    ASSERTION = "source_assertion"
    INFERENCE = "inference"
    REVIEWED = "reviewed_verification"
    SYSTEM = "system_transition"


class ClassificationLevel(StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


class RedactionState(StrEnum):
    NOT_REQUIRED = "not_required"
    REDACTED = "redacted"
    PARTIALLY_REDACTED = "partially_redacted"
    BLOCKED = "blocked"


class StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=False)


class ClockMetadata(StrictModel):
    source: str = Field(max_length=128)
    quality: str
    uncertainty_ms: float | None = Field(ge=0)

    @model_validator(mode="after")
    def validate_quality(self) -> ClockMetadata:
        if self.quality not in {"synchronized", "estimated", "unknown"}:
            raise ValueError("unsupported clock quality")
        return self


class Provenance(StrictModel):
    kind: ProvenanceKind
    method: str = Field(min_length=1, max_length=128)
    evidence_refs: tuple[str, ...] = Field(max_length=64)
    confidence: float | None = Field(default=None, ge=0, le=1)
    reviewer_id: CanonicalIdentifier | None = None


class Classification(StrictModel):
    level: ClassificationLevel
    retention_class: str = Field(min_length=1, max_length=64)
    legal_hold: bool = False


class Redaction(StrictModel):
    state: RedactionState
    policy_version: CanonicalIdentifier
    redacted_fields: tuple[str, ...] = Field(max_length=128)


class Measurement(StrictModel):
    name: str = Field(min_length=1, max_length=64)
    value: float | None = None
    unit: str | None = Field(default=None, max_length=32)
    source: str = Field(min_length=1, max_length=128)
    interval_start: datetime | None = None
    interval_end: datetime | None = None
    availability: str

    @model_validator(mode="after")
    def validate_measurement(self) -> Measurement:
        if self.availability not in {"measured", "not_collected", "unknown", "redacted"}:
            raise ValueError("unsupported measurement availability")
        if self.interval_start and self.interval_start.tzinfo is None:
            raise ValueError("measurement timestamps must be timezone-aware")
        if self.interval_end and self.interval_end.tzinfo is None:
            raise ValueError("measurement timestamps must be timezone-aware")
        if self.interval_start and self.interval_end and self.interval_end < self.interval_start:
            raise ValueError("measurement interval is reversed")
        if self.availability != "measured" and self.value is not None:
            raise ValueError("unavailable measurements cannot contain numeric values")
        return self


class Correction(StrictModel):
    correction_of: UUID | None = None
    supersedes: UUID | None = None
    reason_code: CanonicalIdentifier | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None

    @model_validator(mode="after")
    def validate_interval(self) -> Correction:
        if self.valid_from and self.valid_to and self.valid_to <= self.valid_from:
            raise ValueError("correction validity interval is reversed")
        return self


class EventEnvelope(StrictModel):
    """Base v1.0 envelope. Event data must also pass a registered strict profile."""

    schema_name: str = Field(pattern=r"^ent3\.event-envelope$")
    schema_version: str = Field(pattern=r"^1\.0$")
    event_id: UUID
    event_type: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,127}$")
    event_class: EventClass
    occurred_at: datetime | None
    observed_at: datetime
    recorded_at: datetime | None = None
    clock: ClockMetadata | None = None
    source: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,128}$")
    source_version: str = Field(max_length=128)
    tenant_id: CanonicalIdentifier | None
    project_id: CanonicalIdentifier | None
    actor_id: CanonicalIdentifier | None = None
    approver_id: CanonicalIdentifier | None = None
    workload_id: CanonicalIdentifier | None = None
    action: CanonicalIdentifier | None = None
    resource_id: CanonicalIdentifier | None = None
    task_id: UUID | None = None
    action_attempt_id: UUID | None = None
    execution_id: UUID | None = None
    correlation_id: CanonicalIdentifier | None
    causation_id: UUID | None
    parent_event_id: UUID | None
    trace_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    span_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{16}$")
    provenance: Provenance
    lifecycle_state: str | None = Field(default=None, max_length=64)
    outcome: str | None = Field(default=None, max_length=64)
    error_class: str | None = Field(default=None, max_length=128)
    policy_decision_id: UUID | None = None
    authorization_id: CanonicalIdentifier | None = None
    approval_id: CanonicalIdentifier | None = None
    policy_version: CanonicalIdentifier | None = None
    risk_tier: str | None = None
    measurements: tuple[Measurement, ...] = Field(default=(), max_length=128)
    classification: Classification
    payload_ref: str | None = Field(default=None, max_length=512)
    redaction: Redaction
    correction: Correction | None = None
    data: dict[str, Any]

    PROFILE_MODELS: ClassVar[dict[str, type[StrictModel]]] = {}

    @field_validator("occurred_at", "observed_at", "recorded_at")
    @classmethod
    def aware_datetime(cls, value: datetime | None) -> datetime | None:
        if value is not None:
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("event timestamps must be timezone-aware")
            return value.astimezone(UTC)
        return value

    @model_validator(mode="after")
    def validate_scope_and_profile(self) -> EventEnvelope:
        if (self.tenant_id is None) != (self.project_id is None):
            raise ValueError("tenant_id and project_id must both be present or both absent")
        if self.task_id is not None and self.tenant_id is None:
            raise ValueError("task events require tenant and project scope")
        if self.event_class is EventClass.VERIFIED_CAUSAL:
            if (
                self.provenance.kind is not ProvenanceKind.REVIEWED
                or not self.provenance.reviewer_id
                or not self.provenance.evidence_refs
            ):
                raise ValueError("verified causal claims require reviewed evidence")
        model = self.PROFILE_MODELS.get(self.event_type)
        if model is None:
            raise ValueError("unknown event type")
        model.model_validate(self.data)
        _validate_json_limits(self.model_dump(mode="json"))
        return self


class SecurityDecisionData(StrictModel):
    outcome: DecisionOutcome
    reason_code: DenialReason | None
    principal_kind: PrincipalKind | None
    decision_time: datetime

    @field_validator("decision_time")
    @classmethod
    def decision_time_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("decision time must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def reason_consistent(self) -> SecurityDecisionData:
        if (self.outcome is DecisionOutcome.ALLOW) != (self.reason_code is None):
            raise ValueError("security outcome and reason code are inconsistent")
        return self


class TaskSubmittedData(StrictModel):
    transition_id: CanonicalIdentifier
    previous_state: str | None
    new_state: str
    task_version: int = Field(ge=0)
    idempotency_ref: CanonicalIdentifier


class ApprovalConsumedData(StrictModel):
    approval_revision: int = Field(ge=0)
    identity_revision: int = Field(ge=0)
    authority_revision: int = Field(ge=0)
    use_ordinal: int = Field(ge=1)
    remaining_uses: int = Field(ge=0, le=1)
    result: str = Field(pattern=r"^consumed$")
    request_identity_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class OutboxDeliveryData(StrictModel):
    outbox_id: UUID
    destination_id: CanonicalIdentifier
    delivery_status: str
    attempt_number: int = Field(ge=0)
    available_at: datetime
    lease_until: datetime | None
    published_at: datetime | None
    safe_error_code: CanonicalIdentifier | None


EventEnvelope.PROFILE_MODELS.update(
    {
        "security.decision": SecurityDecisionData,
        "task.submitted": TaskSubmittedData,
        "approval.consumed": ApprovalConsumedData,
        "outbox.delivery": OutboxDeliveryData,
    }
)


def _validate_json_limits(value: Any, depth: int = 0) -> None:
    if depth > MAX_EVENT_DEPTH:
        raise ValueError("event nesting exceeds maximum depth")
    if isinstance(value, dict):
        if len(value) > MAX_EVENT_PROPERTIES:
            raise ValueError("event object exceeds maximum property count")
        for nested in value.values():
            _validate_json_limits(nested, depth + 1)
    elif isinstance(value, list):
        for nested in value:
            _validate_json_limits(nested, depth + 1)
    elif isinstance(value, (str, int, float, bool)) or value is None:
        return
    else:
        raise ValueError("event contains a non-JSON value")
    if depth == 0 and len(json.dumps(value, separators=(",", ":")).encode()) > MAX_EVENT_BYTES:
        raise ValueError("event exceeds maximum serialized size")


def validate_event(payload: dict[str, Any]) -> EventEnvelope:
    """Validate the base envelope and its registered strict event-type data profile."""
    return EventEnvelope.model_validate(payload)


def security_audit_to_envelope(event: SecurityAuditEvent) -> EventEnvelope:
    """Map the P01-T02 allow-listed audit contract without dropping or renaming evidence."""
    if (event.tenant_id is None) != (event.project_id is None):
        raise ValueError("security audit scope must include both tenant and project")
    data = SecurityDecisionData(
        outcome=event.outcome,
        reason_code=event.denial_reason,
        principal_kind=event.principal_kind,
        decision_time=event.occurred_at,
    )
    return EventEnvelope(
        schema_name="ent3.event-envelope",
        schema_version="1.0",
        event_id=event.event_id,
        event_type="security.decision",
        event_class=EventClass.POLICY_DECISION,
        occurred_at=event.occurred_at,
        observed_at=event.occurred_at,
        recorded_at=None,
        source="ent3.security",
        source_version=__version__,
        tenant_id=event.tenant_id,
        project_id=event.project_id,
        actor_id=event.principal_id,
        action=event.action.value if event.action else None,
        resource_id=event.resource_id,
        correlation_id=event.correlation_id,
        causation_id=None,
        parent_event_id=None,
        provenance=Provenance(
            kind=ProvenanceKind.SYSTEM,
            method="p01_t02_security_audit_adapter",
            evidence_refs=(str(event.decision_id or event.event_id),),
        ),
        policy_decision_id=event.decision_id,
        approval_id=event.approval_id,
        policy_version=event.policy_version,
        classification=Classification(
            level=ClassificationLevel.INTERNAL, retention_class="security_audit_180d"
        ),
        redaction=Redaction(
            state=RedactionState.NOT_REQUIRED, policy_version="redaction-v1", redacted_fields=()
        ),
        data=data.model_dump(mode="json"),
    )
