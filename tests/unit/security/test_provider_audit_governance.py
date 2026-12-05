from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from ent3.security.audit import SecurityAuditEvent, redact_sensitive_fields
from ent3.security.decisions import DecisionOutcome, DenialReason
from ent3.security.governance import ExecutionConstraints
from ent3.security.provider_policy import (
    DataClass,
    DisabledToolExecutionPolicy,
    ProviderKind,
    ProviderPolicy,
    ProviderRequest,
)


def _provider_request(**overrides: str) -> ProviderRequest:
    fields = {
        "provider": ProviderKind.LOCAL_OLLAMA.value,
        "model_id": "approved-model",
        "data_class": DataClass.SYNTHETIC.value,
        "tenant_id": "tenant-test",
        "project_id": "project-test",
    }
    fields.update(overrides)
    return ProviderRequest(**fields)


def test_id17_external_provider_is_denied() -> None:
    decision = ProviderPolicy(allowed_ollama_models=frozenset({"approved-model"})).evaluate(
        _provider_request(provider=ProviderKind.EXTERNAL.value, model_id="any-model")
    )
    assert not decision.allowed
    assert decision.denial_reason is DenialReason.PROVIDER_DISALLOWED


def test_id17_unknown_ollama_model_is_denied() -> None:
    decision = ProviderPolicy(allowed_ollama_models=frozenset()).evaluate(
        _provider_request(model_id="not-approved")
    )
    assert decision.denial_reason is DenialReason.MODEL_DISALLOWED


def test_id18_unapproved_sensitive_data_is_denied() -> None:
    policy = ProviderPolicy(allowed_ollama_models=frozenset({"approved-model"}))
    for data_class in (DataClass.SENSITIVE.value, DataClass.UNKNOWN.value, "unclassified"):
        decision = policy.evaluate(_provider_request(data_class=data_class))
        assert decision.denial_reason is DenialReason.DATA_CLASS_DISALLOWED


def test_synthetic_local_ollama_candidate_can_be_allowed_without_invocation() -> None:
    decision = ProviderPolicy(allowed_ollama_models=frozenset({"approved-model"})).evaluate(
        _provider_request()
    )
    assert decision.allowed


def test_approved_non_sensitive_data_requires_scoped_approval() -> None:
    policy = ProviderPolicy(allowed_ollama_models=frozenset({"approved-model"}))
    no_approval = policy.evaluate(
        _provider_request(data_class=DataClass.APPROVED_NON_SENSITIVE.value)
    )
    with_reference = policy.evaluate(
        _provider_request(
            data_class=DataClass.APPROVED_NON_SENSITIVE.value,
            data_approval_id="data-approval-1",
        )
    )
    assert no_approval.denial_reason is DenialReason.DATA_CLASS_DISALLOWED
    assert with_reference.denial_reason is DenialReason.DATA_CLASS_DISALLOWED


class ApprovedDataStub:
    def is_approved(self, request: ProviderRequest) -> bool:
        return (
            request.data_approval_id == "data-approval-1"
            and request.tenant_id == "tenant-test"
            and request.project_id == "project-test"
        )


def test_scoped_approved_non_sensitive_data_can_pass_policy_contract() -> None:
    policy = ProviderPolicy(
        allowed_ollama_models=frozenset({"approved-model"}),
        data_approval_verifier=ApprovedDataStub(),
    )
    decision = policy.evaluate(
        _provider_request(
            data_class=DataClass.APPROVED_NON_SENSITIVE.value,
            data_approval_id="data-approval-1",
        )
    )
    assert decision.allowed


def test_data_approval_verifier_failure_fails_closed() -> None:
    class BrokenDataApprovalVerifier:
        def is_approved(self, request: ProviderRequest) -> bool:
            del request
            raise RuntimeError("approval service unavailable")

    policy = ProviderPolicy(
        allowed_ollama_models=frozenset({"approved-model"}),
        data_approval_verifier=BrokenDataApprovalVerifier(),
    )
    decision = policy.evaluate(
        _provider_request(
            data_class=DataClass.APPROVED_NON_SENSITIVE.value,
            data_approval_id="data-approval-1",
        )
    )
    assert decision.denial_reason is DenialReason.DATA_CLASS_DISALLOWED


def test_id19_untrusted_tool_execution_remains_disabled() -> None:
    assert not DisabledToolExecutionPolicy().permits_untrusted_execution()
    assert not ExecutionConstraints().untrusted_tool_execution_enabled


def test_id21_audit_redaction_removes_credentials_and_payloads() -> None:
    result, removed = redact_sensitive_fields(
        {
            "decision": "DENY",
            "access_token": "never-record-this",
            "nested": {"prompt": "sensitive text", "safe_reason": "scope mismatch"},
            "payload": {"secret": "hidden"},
        }
    )
    assert "access_token" not in result
    assert "prompt" not in result["nested"]
    assert "payload" not in result
    assert "decision" in result
    assert removed
    redacted_value, value_removed = redact_sensitive_fields({"reason": "Bearer sensitive-token"})
    assert redacted_value["reason"] is None
    assert value_removed == ("reason",)


def test_id21_audit_model_rejects_unexpected_credential_fields() -> None:
    with pytest.raises(ValidationError):
        SecurityAuditEvent(
            event_id=uuid4(),
            correlation_id="corr-1",
            action="document.read",
            policy_version="v1",
            outcome=DecisionOutcome.DENY,
            denial_reason=DenialReason.DEFAULT_DENY,
            occurred_at=datetime.now(UTC),
            access_token="should-not-be-here",
        )
