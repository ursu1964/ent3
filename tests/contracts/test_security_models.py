from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import SecretStr, ValidationError

from ent3.security.audit import SecurityAuditEvent, serialize_security_audit_event
from ent3.security.decisions import AuthorizationDecision, DecisionOutcome, DenialReason
from ent3.security.identity import IdentityValidationResult
from ent3.security.principals import AuthenticatedPrincipal, PrincipalKind


def _principal(now: datetime) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        issuer="https://issuer.example.test",
        subject="contract-user",
        kind=PrincipalKind.HUMAN,
        tenant_id="tenant-contract",
        project_ids=frozenset({"project-contract"}),
        issued_at=now - timedelta(minutes=1),
        expires_at=now + timedelta(minutes=30),
        validation_id=uuid4(),
    )


def test_authenticated_identity_contract_serializes_only_safe_metadata() -> None:
    now = datetime.now(UTC)
    principal = _principal(now)
    result = IdentityValidationResult(
        authenticated=True,
        principal=principal,
        validated_at=now,
    )
    encoded = result.model_dump_json()
    assert "contract-user" in encoded
    assert "access_token" not in encoded
    assert "credential" not in encoded


def test_identity_claims_cannot_be_substituted_for_authenticated_principal() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValidationError):
        IdentityValidationResult(
            authenticated=True,
            principal={"subject": "unverified-claim"},
            validated_at=now,
        )


def test_decision_contract_has_correlated_terminal_outcome() -> None:
    now = datetime.now(UTC)
    decision = AuthorizationDecision(
        decision_id=uuid4(),
        correlation_id="correlation-contract",
        principal_id="https://issuer.example.test::contract-user",
        tenant_id="tenant-contract",
        project_id="project-contract",
        action="document.read",
        resource_id="doc-contract",
        policy_version="policy-v1",
        outcome=DecisionOutcome.DENY,
        denial_reason=DenialReason.DEFAULT_DENY,
        evaluated_at=now,
    )
    assert decision.correlation_id == "correlation-contract"
    assert decision.outcome is DecisionOutcome.DENY


def test_audit_contract_rejects_credentials_and_unnecessary_payloads() -> None:
    with pytest.raises(ValidationError):
        SecurityAuditEvent(
            event_id=uuid4(),
            correlation_id="correlation-contract",
            action="document.read",
            policy_version="policy-v1",
            outcome=DecisionOutcome.DENY,
            occurred_at=datetime.now(UTC),
            credential=SecretStr("test-secret"),
            prompt="private source text",
        )


@pytest.mark.parametrize(
    "field_value",
    [
        "Bearer abc.def.ghi",
        "token=super-secret",
        "x" * 129,
        "bad identifier with spaces",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.signaturevalue123",
    ],
)
def test_audit_identifier_fields_reject_sensitive_or_malformed_values(field_value: str) -> None:
    with pytest.raises(ValidationError):
        SecurityAuditEvent(
            event_id=uuid4(),
            correlation_id=field_value,
            action="document.read",
            policy_version="policy-v1",
            outcome=DecisionOutcome.DENY,
            denial_reason=DenialReason.DEFAULT_DENY,
            occurred_at=datetime.now(UTC),
        )


def test_audit_action_is_allowlisted_and_serializer_has_explicit_fields() -> None:
    event = SecurityAuditEvent(
        event_id=uuid4(),
        correlation_id="corr-valid-1",
        principal_id="issuer.example::principal-1",
        tenant_id="tenant-a",
        project_id="project-a",
        action="document.read",
        policy_version="policy-v1",
        outcome=DecisionOutcome.DENY,
        denial_reason=DenialReason.DEFAULT_DENY,
        occurred_at=datetime.now(UTC),
    )
    serialized = serialize_security_audit_event(event)
    assert serialized["action"] == "document.read"
    assert set(serialized) == set(SecurityAuditEvent.model_fields)
    with pytest.raises(ValidationError):
        serialize_security_audit_event(event.model_copy(update={"action": "secret=raw-content"}))
