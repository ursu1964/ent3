import json
from datetime import timedelta
from uuid import uuid4

import pytest

from ent3.security.actions import Action, RiskLevel
from ent3.security.audit import audit_event_from_decision, serialize_security_audit_event
from ent3.security.decisions import DecisionOutcome, DenialReason
from ent3.security.governance import ExecutionConstraints
from ent3.security.identity import IdentityClaims
from ent3.security.policy import PolicyEngine, PolicyRule
from ent3.security.principals import (
    AuthenticatedPrincipal,
    PrincipalKind,
    revoke_authenticated_principal,
)
from ent3.security.resources import ResourceRef, ResourceType
from tests.unit.security.identity_helpers import issue_test_principal


def test_id01_read_only_action_allowed_with_matching_scope(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    decision = allow_read_engine.evaluate(request_factory(), now=now)
    assert decision.outcome is DecisionOutcome.ALLOW
    assert decision.decision_id


def test_id03_missing_identity_denied(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    result = allow_read_engine.evaluate(request_factory(identity=None), now=now)
    assert result.denial_reason is DenialReason.MISSING_IDENTITY


def test_unverified_claims_are_not_accepted_as_principal(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    result = allow_read_engine.evaluate(request_factory(identity={"sub": "unverified"}), now=now)
    assert result.denial_reason is DenialReason.INVALID_IDENTITY


def test_unverified_identity_claims_object_is_not_authorization_evidence(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    claims = IdentityClaims(
        issuer="https://identity.example.test",
        subject="test-user-1",
        audience=("ent3-api",),
        issued_at=now - timedelta(minutes=1),
        expires_at=now + timedelta(hours=1),
        tenant_id="tenant-a",
        project_ids=frozenset({"project-a"}),
    )
    decision = allow_read_engine.evaluate(request_factory(identity=claims), now=now)
    assert decision.outcome is DecisionOutcome.DENY
    assert decision.denial_reason is DenialReason.INVALID_IDENTITY


def test_directly_constructed_principal_cannot_authorize(
    principal, allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    forged = AuthenticatedPrincipal(
        issuer=principal.issuer,
        subject=principal.subject,
        kind=principal.kind,
        tenant_id=principal.tenant_id,
        project_ids=principal.project_ids,
        issued_at=now - timedelta(minutes=1),
        expires_at=now + timedelta(hours=1),
        validation_id=uuid4(),
    )
    decision = allow_read_engine.evaluate(request_factory(identity=forged), now=now)
    assert decision.outcome is DecisionOutcome.DENY
    assert decision.denial_reason is DenialReason.INVALID_IDENTITY


def test_fabricated_validation_id_and_reconstruction_cannot_authorize(
    principal, allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    forged = AuthenticatedPrincipal.model_validate(
        principal.model_dump() | {"validation_id": str(uuid4())}
    )
    rebuilt = AuthenticatedPrincipal.model_validate(principal.model_dump())
    for candidate in (forged, rebuilt, principal.model_copy()):
        decision = allow_read_engine.evaluate(request_factory(identity=candidate), now=now)
        assert decision.outcome is DecisionOutcome.DENY
        assert decision.denial_reason is DenialReason.INVALID_IDENTITY


def test_modified_security_claim_copies_cannot_authorize(
    principal, allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    changed_principals = (
        principal.model_copy(update={"tenant_id": "tenant-b"}),
        principal.model_copy(update={"project_ids": frozenset({"project-b"})}),
        principal.model_copy(update={"kind": PrincipalKind.WORKLOAD}),
        principal.model_copy(update={"expires_at": now + timedelta(days=1)}),
        principal.model_copy(update={"validation_id": uuid4()}),
    )
    for changed in changed_principals:
        decision = allow_read_engine.evaluate(request_factory(identity=changed), now=now)
        assert decision.outcome is DecisionOutcome.DENY
        assert decision.denial_reason is DenialReason.INVALID_IDENTITY


def test_principal_tenant_and_project_mismatches_are_denied(
    principal, allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    other_tenant = issue_test_principal(
        AuthenticatedPrincipal(
            issuer=principal.issuer,
            subject="other-tenant-user",
            kind=PrincipalKind.HUMAN,
            tenant_id="tenant-b",
            project_ids=frozenset({"project-a"}),
            issued_at=now - timedelta(minutes=1),
            expires_at=now + timedelta(hours=1),
            validation_id=uuid4(),
        ),
        now,
    )
    other_project = issue_test_principal(
        AuthenticatedPrincipal(
            issuer=principal.issuer,
            subject="other-project-user",
            kind=PrincipalKind.HUMAN,
            tenant_id="tenant-a",
            project_ids=frozenset({"project-b"}),
            issued_at=now - timedelta(minutes=1),
            expires_at=now + timedelta(hours=1),
            validation_id=uuid4(),
        ),
        now,
    )
    assert (
        allow_read_engine.evaluate(request_factory(identity=other_tenant), now=now).denial_reason
        is DenialReason.TENANT_MISMATCH
    )
    assert (
        allow_read_engine.evaluate(request_factory(identity=other_project), now=now).denial_reason
        is DenialReason.PROJECT_MISMATCH
    )
    for candidate, expected_reason in (
        (other_tenant, DenialReason.TENANT_MISMATCH),
        (other_project, DenialReason.PROJECT_MISMATCH),
    ):
        matching_engine = PolicyEngine(
            policy_version="test-v1",
            rules=(
                PolicyRule(
                    action=Action.DOCUMENT_READ,
                    resource_type=ResourceType.DOCUMENT,
                    risk_level=RiskLevel.L0,
                    principal_ids=frozenset({candidate.principal_id}),
                ),
            ),
        )
        decision = matching_engine.evaluate(request_factory(identity=candidate), now=now)
        assert decision.outcome is DecisionOutcome.DENY
        assert decision.denial_reason is expected_reason


def test_resource_tenant_and_project_mismatches_are_denied(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    request = request_factory()
    for resource, reason in (
        (
            ResourceRef(
                resource_type=ResourceType.DOCUMENT,
                resource_id="document-1",
                tenant_id="tenant-b",
                project_id="project-a",
            ),
            DenialReason.TENANT_MISMATCH,
        ),
        (
            ResourceRef(
                resource_type=ResourceType.DOCUMENT,
                resource_id="document-1",
                tenant_id="tenant-a",
                project_id="project-b",
            ),
            DenialReason.PROJECT_MISMATCH,
        ),
    ):
        decision = allow_read_engine.evaluate(
            request.model_copy(update={"resource": resource}), now=now
        )
        assert decision.outcome is DecisionOutcome.DENY
        assert decision.denial_reason is reason


def test_id08_unknown_or_unauthorized_action_is_denied(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    result = allow_read_engine.evaluate(request_factory(action="document.delete"), now=now)
    assert result.denial_reason is DenialReason.UNKNOWN_ACTION


def test_id08_known_but_unauthorized_action_is_denied(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    result = allow_read_engine.evaluate(
        request_factory(
            action=Action.SOURCE_READ.value,
            resource_type=ResourceType.SOURCE_CODE.value,
        ),
        now=now,
    )
    assert result.outcome is DecisionOutcome.DENY
    assert result.denial_reason is DenialReason.DEFAULT_DENY


def test_id09_unauthorized_resource_is_default_denied(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    result = allow_read_engine.evaluate(
        request_factory(resource_type=ResourceType.SOURCE_CODE.value), now=now
    )
    assert result.denial_reason is DenialReason.DEFAULT_DENY


def test_unknown_resource_type_is_denied(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    result = allow_read_engine.evaluate(request_factory(resource_type="unknown"), now=now)
    assert result.denial_reason is DenialReason.UNKNOWN_RESOURCE


def test_id10_missing_tenant_and_project_are_denied(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    tenant_result = allow_read_engine.evaluate(request_factory(tenant_id=None), now=now)
    project_result = allow_read_engine.evaluate(request_factory(project_id=None), now=now)
    assert tenant_result.denial_reason is DenialReason.MISSING_TENANT
    assert project_result.denial_reason is DenialReason.MISSING_PROJECT


def test_id10_cross_tenant_and_project_are_denied(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    tenant_result = allow_read_engine.evaluate(request_factory(tenant_id="tenant-b"), now=now)
    project_result = allow_read_engine.evaluate(request_factory(project_id="project-b"), now=now)
    assert tenant_result.denial_reason is DenialReason.TENANT_MISMATCH
    assert project_result.denial_reason is DenialReason.PROJECT_MISMATCH


def test_id15_revalidation_uses_current_policy(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    decision = allow_read_engine.revalidate(
        request_factory(action=Action.STATE_CHANGE.value), now=now
    )
    assert decision.outcome is DecisionOutcome.DENY


def test_id16_l4_is_never_authorized(principal, request_factory, now) -> None:
    engine = PolicyEngine(
        policy_version="test-v1",
        rules=(
            PolicyRule(
                action=Action.PROHIBITED,
                resource_type=ResourceType.DOCUMENT,
                risk_level=RiskLevel.L0,
                principal_ids=frozenset({principal.principal_id}),
            ),
        ),
    )
    decision = engine.evaluate(request_factory(action=Action.PROHIBITED.value), now=now)
    assert decision.denial_reason is DenialReason.L4_PROHIBITED


def test_id22_model_requested_privilege_expansion_is_default_denied(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    result = allow_read_engine.evaluate(request_factory(action="security.change"), now=now)
    assert result.outcome is DecisionOutcome.DENY


def test_id20_inactive_policy_fails_closed(request_factory, now) -> None:
    engine = PolicyEngine(policy_version="test-v1", rules=(), active=False)
    result = engine.evaluate(request_factory(), now=now)
    assert result.denial_reason is DenialReason.POLICY_UNAVAILABLE


def test_id20_policy_exception_fails_closed(request_factory, now) -> None:
    class BrokenEngine(PolicyEngine):
        def _evaluate(self, request, now):
            raise RuntimeError("simulated policy failure")

    engine = BrokenEngine(policy_version="test-v1", rules=())
    result = engine.evaluate(request_factory(), now=now)
    assert result.denial_reason is DenialReason.POLICY_ERROR


def test_id19_tool_execution_is_denied_by_initial_constraints(
    principal, request_factory, now
) -> None:
    engine = PolicyEngine(
        policy_version="test-v1",
        rules=(
            PolicyRule(
                action=Action.TOOL_EXECUTE,
                resource_type=ResourceType.TOOL,
                risk_level=RiskLevel.L0,
                principal_ids=frozenset({principal.principal_id}),
            ),
        ),
        constraints=ExecutionConstraints(maximum_risk_level=RiskLevel.L1),
    )
    result = engine.evaluate(
        request_factory(action=Action.TOOL_EXECUTE.value, resource_type=ResourceType.TOOL.value),
        now=now,
    )
    assert result.denial_reason is DenialReason.TOOL_EXECUTION_DISABLED


def test_id_state_changing_task_class_is_disabled(principal, request_factory, now) -> None:
    engine = PolicyEngine(
        policy_version="test-v1",
        rules=(
            PolicyRule(
                action=Action.STATE_CHANGE,
                resource_type=ResourceType.TASK,
                risk_level=RiskLevel.L2,
                principal_ids=frozenset({principal.principal_id}),
            ),
        ),
        constraints=ExecutionConstraints(maximum_risk_level=RiskLevel.L3),
    )
    result = engine.evaluate(
        request_factory(action=Action.STATE_CHANGE.value, resource_type=ResourceType.TASK.value),
        now=now,
    )
    assert result.denial_reason is DenialReason.STATE_CHANGING_DISABLED


def test_policy_rule_cannot_downgrade_inherent_action_risk(principal, request_factory, now) -> None:
    engine = PolicyEngine(
        policy_version="test-v1",
        rules=(
            PolicyRule(
                action=Action.STATE_CHANGE,
                resource_type=ResourceType.TASK,
                risk_level=RiskLevel.L0,
                principal_ids=frozenset({principal.principal_id}),
            ),
        ),
        constraints=ExecutionConstraints(maximum_risk_level=RiskLevel.L3),
    )
    result = engine.evaluate(
        request_factory(action=Action.STATE_CHANGE.value, resource_type=ResourceType.TASK.value),
        now=now,
    )
    assert result.denial_reason is DenialReason.STATE_CHANGING_DISABLED
    assert result.risk_level is RiskLevel.L2


def test_ambiguous_matching_policy_rules_fail_closed(principal, request_factory, now) -> None:
    rule = PolicyRule(
        action=Action.DOCUMENT_READ,
        resource_type=ResourceType.DOCUMENT,
        risk_level=RiskLevel.L0,
        principal_ids=frozenset({principal.principal_id}),
    )
    engine = PolicyEngine(policy_version="test-v1", rules=(rule, rule))
    result = engine.evaluate(request_factory(), now=now)
    assert result.outcome is DecisionOutcome.DENY
    assert result.denial_reason is DenialReason.POLICY_ERROR


def test_sensitive_unknown_action_and_malformed_correlation_are_not_serialized(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    secret_action = allow_read_engine.evaluate(
        request_factory(action="token=secret-value"), now=now
    )
    malformed_correlation = allow_read_engine.evaluate(
        request_factory().model_copy(update={"correlation_id": "Bearer hidden-secret"}), now=now
    )
    assert secret_action.outcome is DecisionOutcome.DENY
    assert secret_action.action is None
    assert "secret-value" not in secret_action.model_dump_json()
    audit_json = json.dumps(
        serialize_security_audit_event(audit_event_from_decision(secret_action))
    )
    assert "secret-value" not in audit_json
    assert malformed_correlation.denial_reason is DenialReason.MALFORMED_IDENTIFIER
    assert malformed_correlation.correlation_id == "invalid-correlation"
    assert "hidden-secret" not in malformed_correlation.model_dump_json()


def test_revoked_principal_is_denied_by_policy(principal, allow_read_engine, request_factory, now):
    assert revoke_authenticated_principal(principal)
    decision = allow_read_engine.evaluate(request_factory(), now=now)
    assert decision.outcome is DecisionOutcome.DENY
    assert decision.denial_reason is DenialReason.REVOKED_IDENTITY


def test_expired_trusted_principal_is_denied(principal, allow_read_engine, request_factory, now):
    decision = allow_read_engine.evaluate(request_factory(), now=now + timedelta(hours=2))
    assert decision.outcome is DecisionOutcome.DENY
    assert decision.denial_reason is DenialReason.EXPIRED_IDENTITY


def test_read_only_constraint_cannot_be_combined_with_enabled_mutations() -> None:
    with pytest.raises(ValueError, match="read-only posture"):
        ExecutionConstraints(read_only_tasks_only=True, state_changing_actions_enabled=True)


def test_sec005_contradictory_l3_configuration_cannot_authorize_state_change(
    principal, request_factory, now
) -> None:
    matching_rule = PolicyRule(
        action=Action.STATE_CHANGE,
        resource_type=ResourceType.TASK,
        risk_level=RiskLevel.L3,
        principal_ids=frozenset({principal.principal_id}),
    )
    # Normal construction rejects the exact contradictory settings.
    with pytest.raises(ValueError, match="read-only posture"):
        ExecutionConstraints(
            read_only_tasks_only=True,
            state_changing_actions_enabled=True,
            maximum_risk_level=RiskLevel.L3,
        )

    # Reconstructed models can bypass Pydantic validation, so policy must still deny.
    copied_constraints = ExecutionConstraints().model_copy(
        update={
            "read_only_tasks_only": True,
            "state_changing_actions_enabled": True,
            "maximum_risk_level": RiskLevel.L3,
        }
    )
    engine = PolicyEngine(
        policy_version="test-v1",
        rules=(matching_rule,),
        constraints=copied_constraints,
    )
    decision = engine.evaluate(
        request_factory(
            action=Action.STATE_CHANGE.value,
            resource_type=ResourceType.TASK.value,
        ),
        now=now,
    )
    assert decision.outcome is DecisionOutcome.DENY
    assert decision.denial_reason is DenialReason.STATE_CHANGING_DISABLED


def test_reconstructed_permissive_constraints_cannot_enable_untrusted_tools(
    principal, request_factory, now
) -> None:
    copied_constraints = ExecutionConstraints().model_copy(
        update={
            "read_only_tasks_only": False,
            "untrusted_tool_execution_enabled": True,
            "maximum_risk_level": RiskLevel.L3,
        }
    )
    engine = PolicyEngine(
        policy_version="test-v1",
        rules=(
            PolicyRule(
                action=Action.TOOL_EXECUTE,
                resource_type=ResourceType.TOOL,
                risk_level=RiskLevel.L1,
                principal_ids=frozenset({principal.principal_id}),
            ),
        ),
        constraints=copied_constraints,
    )
    decision = engine.evaluate(
        request_factory(action=Action.TOOL_EXECUTE.value, resource_type=ResourceType.TOOL.value),
        now=now,
    )
    assert decision.outcome is DecisionOutcome.DENY
    assert decision.denial_reason is DenialReason.TOOL_EXECUTION_DISABLED


def test_oversized_identifier_is_denied_without_propagation(
    allow_read_engine: PolicyEngine, request_factory, now
) -> None:
    huge = "x" * 5000
    decision = allow_read_engine.evaluate(
        request_factory().model_copy(update={"correlation_id": huge}), now=now
    )
    assert decision.outcome is DecisionOutcome.DENY
    assert decision.denial_reason is DenialReason.MALFORMED_IDENTIFIER
    assert huge not in decision.model_dump_json()
