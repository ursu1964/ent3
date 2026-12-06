from datetime import datetime, timedelta
from threading import RLock

import pytest

from ent3.security.actions import Action, RiskLevel
from ent3.security.approvals import (
    ApprovalConsumptionOutcome,
    ApprovalConsumptionResult,
    ApprovalRecord,
    ApprovalScope,
    ApprovalService,
    ApprovalStatus,
)
from ent3.security.decisions import DecisionOutcome, DenialReason
from ent3.security.governance import ExecutionConstraints
from ent3.security.policy import PolicyEngine, PolicyRule
from ent3.security.principals import (
    AuthenticatedPrincipal,
    PrincipalKind,
    has_trusted_issuance,
)
from ent3.security.resources import ResourceType
from tests.unit.security.identity_helpers import issue_test_principal


class MemoryApprovalStore:
    """Atomic in-memory test double; it proves no database durability or concurrency."""

    def __init__(self, record: ApprovalRecord | None) -> None:
        self.record = record
        self.lock = RLock()

    def get(self, approval_id: str) -> ApprovalRecord | None:
        if self.record is None or self.record.approval_id != approval_id:
            return None
        return self.record

    def validate_and_consume(
        self, approval_id, scope, *, now, expected_revision=None, principal=None
    ) -> ApprovalConsumptionResult:
        with self.lock:
            record = self.get(approval_id)
            if record is None:
                return ApprovalConsumptionResult(outcome=ApprovalConsumptionOutcome.MISSING)
            if expected_revision is not None and record.revision != expected_revision:
                return ApprovalConsumptionResult(
                    outcome=ApprovalConsumptionOutcome.STALE_REVISION,
                    revision=record.revision,
                )
            if record.status is ApprovalStatus.REVOKED:
                return ApprovalConsumptionResult(outcome=ApprovalConsumptionOutcome.REVOKED)
            if record.status is ApprovalStatus.CONSUMED:
                return ApprovalConsumptionResult(outcome=ApprovalConsumptionOutcome.REPLAYED)
            if record.status is not ApprovalStatus.APPROVED:
                return ApprovalConsumptionResult(outcome=ApprovalConsumptionOutcome.NOT_APPROVED)
            if record.policy_version != scope.policy_version:
                return ApprovalConsumptionResult(
                    outcome=ApprovalConsumptionOutcome.POLICY_VERSION_MISMATCH
                )
            if (
                self._scope(record).model_copy(update={"correlation_id": scope.correlation_id})
                != scope
            ):
                return ApprovalConsumptionResult(outcome=ApprovalConsumptionOutcome.SCOPE_MISMATCH)
            if now.tzinfo is None or now.utcoffset() is None or now >= record.expires_at:
                return ApprovalConsumptionResult(outcome=ApprovalConsumptionOutcome.EXPIRED)
            approver = record.approver
            if (
                approver is None
                or not has_trusted_issuance(approver, at=now)
                or not self.is_authorized_approver(approver, scope)
            ):
                return ApprovalConsumptionResult(
                    outcome=ApprovalConsumptionOutcome.APPROVER_UNAUTHORIZED
                )
            if record.remaining_uses < 1:
                return ApprovalConsumptionResult(
                    outcome=ApprovalConsumptionOutcome.NO_REMAINING_USAGE
                )
            remaining = record.remaining_uses - 1
            new_status = ApprovalStatus.CONSUMED if remaining == 0 else ApprovalStatus.APPROVED
            self.record = record.model_copy(
                update={
                    "status": new_status,
                    "remaining_uses": remaining,
                    "revision": record.revision + 1,
                }
            )
            return ApprovalConsumptionResult(
                outcome=ApprovalConsumptionOutcome.CONSUMED,
                approver_id=approver.principal_id,
                revision=self.record.revision,
            )

    def is_authorized_approver(self, approver, scope) -> bool:
        return (
            approver.kind is PrincipalKind.HUMAN
            and approver.subject == "approver-1"
            and self.record is not None
            and self._scope(self.record).model_copy(update={"correlation_id": scope.correlation_id})
            == scope
        )

    @staticmethod
    def _scope(record: ApprovalRecord) -> ApprovalScope:
        return ApprovalScope(
            requested_by=record.requested_by,
            tenant_id=record.tenant_id,
            project_id=record.project_id,
            task_id=record.task_id,
            execution_id=record.execution_id,
            action_attempt_id=record.action_attempt_id,
            idempotency_key=record.idempotency_key,
            action=record.action,
            resource_id=record.resource_id,
            policy_version=record.policy_version,
        )

    def transition(self, transition) -> bool:
        with self.lock:
            if self.record is None or self.record.status is not transition.previous_status:
                return False
            approver = self.record.approver
            if transition.new_status is ApprovalStatus.APPROVED:
                approver = transition.actor
            self.record = self.record.model_copy(
                update={
                    "status": transition.new_status,
                    "approver": approver,
                    "revision": self.record.revision + 1,
                }
            )
            return True


def _approval(
    now: datetime,
    principal: AuthenticatedPrincipal,
    *,
    status: ApprovalStatus = ApprovalStatus.APPROVED,
    policy_version: str = "test-v1",
) -> ApprovalRecord:
    approver = issue_test_principal(principal.model_copy(update={"subject": "approver-1"}), now)
    return ApprovalRecord(
        approval_id="approval-1",
        requested_by=principal.principal_id,
        tenant_id="tenant-a",
        project_id="project-a",
        task_id="task-1",
        action=Action.DOCUMENT_READ,
        resource_id="document-1",
        policy_version=policy_version,
        expires_at=now + timedelta(minutes=5),
        status=status,
        approver=approver if status is ApprovalStatus.APPROVED else None,
    )


def _approval_engine(principal: AuthenticatedPrincipal, store: MemoryApprovalStore) -> PolicyEngine:
    return PolicyEngine(
        policy_version="test-v1",
        rules=(
            PolicyRule(
                action=Action.DOCUMENT_READ,
                resource_type=ResourceType.DOCUMENT,
                risk_level=RiskLevel.L0,
                principal_ids=frozenset({principal.principal_id}),
                requires_human_approval=True,
            ),
        ),
        constraints=ExecutionConstraints(),
        approval_service=ApprovalService(store),
    )


def test_id11_consequential_action_requires_human_approval(
    principal: AuthenticatedPrincipal, request_factory, now: datetime
) -> None:
    engine = PolicyEngine(
        policy_version="test-v1",
        rules=(
            PolicyRule(
                action=Action.DOCUMENT_READ,
                resource_type=ResourceType.DOCUMENT,
                risk_level=RiskLevel.L0,
                principal_ids=frozenset({principal.principal_id}),
                requires_human_approval=True,
            ),
        ),
    )
    decision = engine.evaluate(request_factory(), now=now)
    assert decision.outcome is DecisionOutcome.REQUIRE_HUMAN_APPROVAL
    assert decision.denial_reason is DenialReason.APPROVAL_MISSING


@pytest.mark.parametrize(
    "status",
    [
        ApprovalStatus.PENDING,
        ApprovalStatus.REJECTED,
        ApprovalStatus.CANCELLED,
        ApprovalStatus.REVOKED,
    ],
)
def test_id12_id23_id25_nonapproved_or_revoked_approval_denied(
    principal: AuthenticatedPrincipal, request_factory, now: datetime, status: ApprovalStatus
) -> None:
    store = MemoryApprovalStore(_approval(now, principal, status=status))
    result = _approval_engine(principal, store).revalidate(
        request_factory(approval_id="approval-1"), now=now
    )
    assert result.outcome is DecisionOutcome.DENY
    assert result.denial_reason is DenialReason.APPROVAL_INVALID


def test_id13_approval_cannot_be_replayed(
    principal: AuthenticatedPrincipal, request_factory, now: datetime
) -> None:
    store = MemoryApprovalStore(_approval(now, principal))
    engine = _approval_engine(principal, store)
    request = request_factory(approval_id="approval-1")
    assert engine.evaluate(request, now=now).outcome is DecisionOutcome.REQUIRE_HUMAN_APPROVAL
    assert store.record is not None
    assert store.record.status is ApprovalStatus.APPROVED
    assert store.record.remaining_uses == 1
    assert engine.revalidate(request, now=now).outcome is DecisionOutcome.ALLOW
    assert engine.revalidate(request, now=now).outcome is DecisionOutcome.DENY


def test_id14_policy_version_change_invalidates_approval(
    principal: AuthenticatedPrincipal, request_factory, now: datetime
) -> None:
    store = MemoryApprovalStore(_approval(now, principal, policy_version="old-v0"))
    result = _approval_engine(principal, store).revalidate(
        request_factory(approval_id="approval-1"), now=now
    )
    assert result.denial_reason is DenialReason.APPROVAL_INVALID


def test_id13_approval_exact_scope_mismatch_denied(
    principal: AuthenticatedPrincipal, request_factory, now: datetime
) -> None:
    store = MemoryApprovalStore(_approval(now, principal))
    result = _approval_engine(principal, store).revalidate(
        request_factory(resource_id="different-document", approval_id="approval-1"), now=now
    )
    assert result.outcome is DecisionOutcome.DENY


def test_id26_missing_authorized_approver_denied(
    principal: AuthenticatedPrincipal, request_factory, now: datetime
) -> None:
    record = _approval(now, principal).model_copy(update={"approver": None})
    result = _approval_engine(principal, MemoryApprovalStore(record)).revalidate(
        request_factory(approval_id="approval-1"), now=now
    )
    assert result.outcome is DecisionOutcome.DENY


def test_id26_unauthorized_approver_denied(
    principal: AuthenticatedPrincipal, request_factory, now: datetime
) -> None:
    record = _approval(now, principal).model_copy(
        update={"approver": principal.model_copy(update={"subject": "unprivileged-user"})}
    )
    result = _approval_engine(principal, MemoryApprovalStore(record)).revalidate(
        request_factory(approval_id="approval-1"), now=now
    )
    assert result.outcome is DecisionOutcome.DENY


@pytest.mark.parametrize(
    ("target", "initial", "actor_kind", "actor_subject"),
    [
        (ApprovalStatus.APPROVED, ApprovalStatus.PENDING, PrincipalKind.HUMAN, "approver-1"),
        (ApprovalStatus.REJECTED, ApprovalStatus.PENDING, PrincipalKind.HUMAN, "approver-1"),
        (ApprovalStatus.CANCELLED, ApprovalStatus.PENDING, PrincipalKind.HUMAN, "test-user-1"),
        (ApprovalStatus.REVOKED, ApprovalStatus.APPROVED, PrincipalKind.HUMAN, "approver-1"),
    ],
)
def test_approval_lifecycle_transitions_require_authorized_actor(
    principal: AuthenticatedPrincipal,
    now: datetime,
    target: ApprovalStatus,
    initial: ApprovalStatus,
    actor_kind: PrincipalKind,
    actor_subject: str,
) -> None:
    record = _approval(now, principal, status=initial)
    if initial is ApprovalStatus.APPROVED:
        record = record.model_copy(
            update={
                "approver": issue_test_principal(
                    principal.model_copy(update={"subject": "approver-1"}), now
                )
            }
        )
    store = MemoryApprovalStore(record)
    actor = issue_test_principal(
        principal.model_copy(update={"kind": actor_kind, "subject": actor_subject}), now
    )
    outcome = ApprovalService(store).transition(
        "approval-1", target, actor, now=now, reason_code="test_transition"
    )
    assert outcome.changed
    assert store.record is not None
    assert store.record.status is target


def test_id12_expired_approval_denied(principal: AuthenticatedPrincipal, now: datetime) -> None:
    record = _approval(now, principal).model_copy(update={"expires_at": now - timedelta(seconds=1)})
    service = ApprovalService(MemoryApprovalStore(record))
    result = service.validate_and_consume(
        "approval-1",
        ApprovalScope(
            requested_by=principal.principal_id,
            tenant_id="tenant-a",
            project_id="project-a",
            task_id="task-1",
            action=Action.DOCUMENT_READ.value,
            resource_id="document-1",
            policy_version="test-v1",
        ),
        now=now,
    )
    assert not result.valid
    assert result.reason == ApprovalConsumptionOutcome.EXPIRED.value


def test_atomic_consumption_rejects_stale_revision_and_revocation(
    principal: AuthenticatedPrincipal, now: datetime
) -> None:
    record = _approval(now, principal)
    scope = MemoryApprovalStore._scope(record)
    stale_store = MemoryApprovalStore(
        record.model_copy(update={"revision": 1, "status": ApprovalStatus.REVOKED})
    )
    stale = stale_store.validate_and_consume(
        "approval-1", scope, now=now, expected_revision=record.revision
    )
    assert stale.outcome is ApprovalConsumptionOutcome.STALE_REVISION

    revoked = MemoryApprovalStore(record.model_copy(update={"status": ApprovalStatus.REVOKED}))
    result = revoked.validate_and_consume("approval-1", scope, now=now)
    assert result.outcome is ApprovalConsumptionOutcome.REVOKED


def test_atomic_consumption_rejects_scope_policy_and_remaining_use_mismatch(
    principal: AuthenticatedPrincipal, now: datetime
) -> None:
    record = _approval(now, principal)
    store = MemoryApprovalStore(record)
    scope = MemoryApprovalStore._scope(record)
    wrong_task = scope.model_copy(update={"task_id": "task-other"})
    assert (
        store.validate_and_consume("approval-1", wrong_task, now=now).outcome
        is ApprovalConsumptionOutcome.SCOPE_MISMATCH
    )
    wrong_policy = scope.model_copy(update={"policy_version": "policy-other"})
    assert (
        store.validate_and_consume("approval-1", wrong_policy, now=now).outcome
        is ApprovalConsumptionOutcome.POLICY_VERSION_MISMATCH
    )
    exhausted = MemoryApprovalStore(record.model_copy(update={"remaining_uses": 0}))
    assert (
        exhausted.validate_and_consume("approval-1", scope, now=now).outcome
        is ApprovalConsumptionOutcome.NO_REMAINING_USAGE
    )


def test_atomic_consumption_increments_revision_and_rejects_repeated_use(
    principal: AuthenticatedPrincipal, now: datetime
) -> None:
    record = _approval(now, principal)
    store = MemoryApprovalStore(record)
    scope = MemoryApprovalStore._scope(record)
    first = store.validate_and_consume("approval-1", scope, now=now)
    second = store.validate_and_consume("approval-1", scope, now=now)
    assert first.outcome is ApprovalConsumptionOutcome.CONSUMED
    assert first.revision == record.revision + 1
    assert second.outcome is ApprovalConsumptionOutcome.REPLAYED


def test_historical_consumption_is_evidence_without_a_fresh_permit() -> None:
    result = ApprovalConsumptionResult(
        outcome=ApprovalConsumptionOutcome.CONSUMED,
        consumption_id="consumption-1",
        historical=True,
    )
    assert not result.consumed
