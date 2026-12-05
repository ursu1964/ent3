from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from ent3.security.actions import Action, RiskLevel
from ent3.security.policy import AuthorizationRequest, PolicyEngine, PolicyRule
from ent3.security.principals import AuthenticatedPrincipal, PrincipalKind
from ent3.security.resources import ResourceRef, ResourceType
from tests.unit.security.identity_helpers import issue_test_principal


@pytest.fixture
def now() -> datetime:
    return datetime.now(UTC)


@pytest.fixture
def principal(now: datetime) -> AuthenticatedPrincipal:
    untrusted = AuthenticatedPrincipal(
        issuer="https://identity.example.test",
        subject="test-user-1",
        kind=PrincipalKind.HUMAN,
        tenant_id="tenant-a",
        project_ids=frozenset({"project-a"}),
        issued_at=now - timedelta(minutes=1),
        expires_at=now + timedelta(hours=1),
        validation_id=uuid4(),
    )
    return issue_test_principal(untrusted, now)


@pytest.fixture
def request_factory(principal: AuthenticatedPrincipal):
    def create(
        *,
        action: str = Action.DOCUMENT_READ.value,
        resource_type: str = ResourceType.DOCUMENT.value,
        resource_id: str = "document-1",
        tenant_id: str | None = "tenant-a",
        project_id: str | None = "project-a",
        identity: object | None = principal,
        task_id: str | None = "task-1",
        approval_id: str | None = None,
    ) -> AuthorizationRequest:
        resource = None
        if tenant_id is not None and project_id is not None:
            resource = ResourceRef(
                resource_type=resource_type,
                resource_id=resource_id,
                tenant_id=tenant_id,
                project_id=project_id,
            )
        return AuthorizationRequest(
            principal=identity,
            tenant_id=tenant_id,
            project_id=project_id,
            action=action,
            resource=resource,
            correlation_id="corr-test-1",
            task_id=task_id,
            approval_id=approval_id,
        )

    return create


@pytest.fixture
def allow_read_engine(principal: AuthenticatedPrincipal) -> PolicyEngine:
    return PolicyEngine(
        policy_version="test-v1",
        rules=(
            PolicyRule(
                action=Action.DOCUMENT_READ,
                resource_type=ResourceType.DOCUMENT,
                risk_level=RiskLevel.L0,
                principal_ids=frozenset({principal.principal_id}),
                tenant_id="tenant-a",
                project_id="project-a",
            ),
        ),
    )
