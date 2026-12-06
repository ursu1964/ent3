"""Central default-deny authorization evaluation and revalidation contracts."""

from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from ent3.security.actions import ACTION_RISK, Action, RiskLevel, is_state_changing
from ent3.security.approvals import ApprovalScope, ApprovalService
from ent3.security.decisions import AuthorizationDecision, DecisionOutcome, DenialReason
from ent3.security.governance import ExecutionConstraints
from ent3.security.identifiers import CanonicalIdentifier, is_canonical_identifier, safe_identifier
from ent3.security.principals import (
    AuthenticatedPrincipal,
    has_trusted_issuance,
    is_trusted_identity_revoked,
    was_trusted_issued,
)
from ent3.security.resources import ResourceRef, ResourceType


class PolicyRule(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    action: Action
    resource_type: ResourceType
    risk_level: RiskLevel
    principal_ids: frozenset[CanonicalIdentifier] = Field(min_length=1)
    tenant_id: CanonicalIdentifier | None = None
    project_id: CanonicalIdentifier | None = None
    requires_human_approval: bool = False


class AuthorizationRequest(BaseModel):
    """Untrusted request context evaluated against an explicit current policy."""

    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    principal: object | None = None
    tenant_id: str | None = None
    project_id: str | None = None
    action: str
    resource: object | None = None
    correlation_id: str
    task_id: str | None = None
    execution_id: str | None = None
    action_attempt_id: str | None = None
    idempotency_key: str | None = None
    approval_id: str | None = None
    data_class: str | None = None


class AuthorizationRevalidator(Protocol):
    def revalidate(self, request: AuthorizationRequest) -> AuthorizationDecision:
        """Re-evaluate immediately before a consequential action."""


class PolicyEngine:
    """Pure in-process policy evaluator; not a persistent policy service."""

    def __init__(
        self,
        *,
        policy_version: str,
        rules: tuple[PolicyRule, ...],
        constraints: ExecutionConstraints | None = None,
        active: bool = True,
        approval_service: ApprovalService | None = None,
    ) -> None:
        self._policy_version = policy_version
        self._rules = rules
        self._constraints = constraints or ExecutionConstraints()
        self._active = active
        self._approval_service = approval_service

    def evaluate(
        self,
        request: AuthorizationRequest,
        *,
        now: datetime | None = None,
    ) -> AuthorizationDecision:
        return self._evaluate_safely(request, now=now, consume_approval=False)

    def _evaluate_safely(
        self,
        request: AuthorizationRequest,
        *,
        now: datetime | None,
        consume_approval: bool,
    ) -> AuthorizationDecision:
        instant = now or datetime.now(UTC)
        try:
            return self._evaluate(request, instant, consume_approval=consume_approval)
        except Exception:
            return self._decision(
                request,
                DecisionOutcome.DENY,
                DenialReason.POLICY_ERROR,
                None,
                instant,
            )

    def _evaluate(
        self,
        request: AuthorizationRequest,
        now: datetime,
        *,
        consume_approval: bool = False,
    ) -> AuthorizationDecision:
        if not self._active or not is_canonical_identifier(self._policy_version):
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.POLICY_UNAVAILABLE, None, now
            )
        if not self._request_identifiers_valid(request):
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.MALFORMED_IDENTIFIER, None, now
            )
        if request.principal is None:
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.MISSING_IDENTITY, None, now
            )
        if not isinstance(request.principal, AuthenticatedPrincipal):
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.INVALID_IDENTITY, None, now
            )
        principal = request.principal
        if not was_trusted_issued(principal):
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.INVALID_IDENTITY, None, now
            )
        if is_trusted_identity_revoked(principal):
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.REVOKED_IDENTITY, None, now
            )
        if not has_trusted_issuance(principal, at=now):
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.EXPIRED_IDENTITY, None, now
            )
        if not request.tenant_id:
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.MISSING_TENANT, None, now
            )
        if not request.project_id:
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.MISSING_PROJECT, None, now
            )
        if request.tenant_id != principal.tenant_id:
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.TENANT_MISMATCH, None, now
            )
        if request.project_id not in principal.project_ids:
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.PROJECT_MISMATCH, None, now
            )
        if not isinstance(request.resource, ResourceRef):
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.MISSING_RESOURCE, None, now
            )
        resource = request.resource
        if resource.tenant_id != request.tenant_id:
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.TENANT_MISMATCH, None, now
            )
        if resource.project_id != request.project_id:
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.PROJECT_MISMATCH, None, now
            )
        try:
            action = Action(request.action)
            resource_type = ResourceType(resource.resource_type)
        except ValueError:
            reason = (
                DenialReason.UNKNOWN_ACTION
                if request.action not in {item.value for item in Action}
                else DenialReason.UNKNOWN_RESOURCE
            )
            return self._decision(request, DecisionOutcome.DENY, reason, None, now)

        candidates = [
            rule
            for rule in self._rules
            if rule.action is action and rule.resource_type is resource_type
        ]
        matching = [
            rule
            for rule in candidates
            if principal.principal_id in rule.principal_ids
            and (rule.tenant_id is None or rule.tenant_id == request.tenant_id)
            and (rule.project_id is None or rule.project_id == request.project_id)
        ]
        if len(matching) > 1:
            return self._decision(
                request,
                DecisionOutcome.DENY,
                DenialReason.POLICY_ERROR,
                ACTION_RISK[action],
                now,
            )
        if not matching:
            action_risk = ACTION_RISK[action]
            return self._decision(
                request,
                DecisionOutcome.DENY,
                DenialReason.DEFAULT_DENY,
                action_risk,
                now,
            )
        rule = matching[0]
        inherent_risk = ACTION_RISK[action]
        ordered_risks = list(RiskLevel)
        effective_risk = max(
            (rule.risk_level, inherent_risk),
            key=ordered_risks.index,
        )
        if effective_risk is RiskLevel.L4:
            return self._decision(
                request, DecisionOutcome.DENY, DenialReason.L4_PROHIBITED, effective_risk, now
            )
        # P01-T02's approved posture is read-only. Runtime configuration and reconstructed
        # constraint models cannot activate mutating actions before a separately approved gate.
        if is_state_changing(action):
            return self._decision(
                request,
                DecisionOutcome.DENY,
                DenialReason.STATE_CHANGING_DISABLED,
                effective_risk,
                now,
            )
        # Tool execution remains prohibited until P01-T08 validates isolation. A permissive
        # policy rule or copied constraints object is not evidence that this gate passed.
        if action is Action.TOOL_EXECUTE:
            return self._decision(
                request,
                DecisionOutcome.DENY,
                DenialReason.TOOL_EXECUTION_DISABLED,
                effective_risk,
                now,
            )
        if not self._constraints.permits(effective_risk):
            reason = (
                DenialReason.STATE_CHANGING_DISABLED
                if is_state_changing(action)
                else DenialReason.DEFAULT_DENY
            )
            return self._decision(request, DecisionOutcome.DENY, reason, effective_risk, now)
        if rule.requires_human_approval:
            if not request.approval_id:
                return self._decision(
                    request,
                    DecisionOutcome.REQUIRE_HUMAN_APPROVAL,
                    DenialReason.APPROVAL_MISSING,
                    effective_risk,
                    now,
                )
            if not consume_approval:
                return self._decision(
                    request,
                    DecisionOutcome.REQUIRE_HUMAN_APPROVAL,
                    DenialReason.APPROVAL_REVALIDATION_REQUIRED,
                    effective_risk,
                    now,
                )
            if self._approval_service is None or request.task_id is None:
                return self._decision(
                    request,
                    DecisionOutcome.DENY,
                    DenialReason.APPROVAL_INVALID,
                    effective_risk,
                    now,
                )
            check = self._approval_service.validate_and_consume(
                request.approval_id,
                ApprovalScope(
                    requested_by=principal.principal_id,
                    tenant_id=request.tenant_id,
                    project_id=request.project_id,
                    task_id=request.task_id,
                    execution_id=request.execution_id,
                    action_attempt_id=request.action_attempt_id,
                    idempotency_key=request.idempotency_key,
                    action=action.value,
                    resource_id=resource.resource_id,
                    policy_version=self._policy_version,
                ),
                now=now,
                principal=principal,
            )
            if not check.valid:
                return self._decision(
                    request,
                    DecisionOutcome.DENY,
                    DenialReason.APPROVAL_INVALID,
                    effective_risk,
                    now,
                )
        return self._decision(request, DecisionOutcome.ALLOW, None, effective_risk, now)

    def revalidate(
        self,
        request: AuthorizationRequest,
        *,
        now: datetime | None = None,
    ) -> AuthorizationDecision:
        """Re-run current identity, scope, policy and approval checks at an action boundary."""
        return self._evaluate_safely(request, now=now, consume_approval=True)

    def _decision(
        self,
        request: AuthorizationRequest,
        outcome: DecisionOutcome,
        reason: DenialReason | None,
        risk_level: RiskLevel | None,
        evaluated_at: datetime,
    ) -> AuthorizationDecision:
        principal = request.principal
        resource = request.resource
        try:
            action = Action(request.action)
        except (TypeError, ValueError):
            action = None
        trusted_principal = principal if was_trusted_issued(principal) else None
        return AuthorizationDecision(
            decision_id=uuid4(),
            correlation_id=safe_identifier(request.correlation_id, fallback="invalid-correlation"),
            principal_id=(
                safe_identifier(trusted_principal.principal_id)
                if isinstance(trusted_principal, AuthenticatedPrincipal)
                else None
            ),
            tenant_id=safe_identifier(request.tenant_id),
            project_id=safe_identifier(request.project_id),
            action=action,
            resource_id=(
                safe_identifier(resource.resource_id) if isinstance(resource, ResourceRef) else None
            ),
            risk_level=risk_level,
            policy_version=safe_identifier(self._policy_version, fallback="unavailable"),
            outcome=outcome,
            denial_reason=reason,
            evaluated_at=evaluated_at,
            approval_id=safe_identifier(request.approval_id),
        )

    @staticmethod
    def _request_identifiers_valid(request: AuthorizationRequest) -> bool:
        required = (request.correlation_id,)
        optional = (
            request.tenant_id,
            request.project_id,
            request.task_id,
            request.execution_id,
            request.action_attempt_id,
            request.idempotency_key,
            request.approval_id,
        )
        if not all(is_canonical_identifier(value) for value in required):
            return False
        if not all(value is None or is_canonical_identifier(value) for value in optional):
            return False
        if isinstance(request.resource, ResourceRef):
            if not all(
                is_canonical_identifier(value)
                for value in (
                    request.resource.resource_id,
                    request.resource.tenant_id,
                    request.resource.project_id,
                )
            ):
                return False
        return True
