from datetime import datetime, timedelta

import pytest
from pydantic import SecretStr

from ent3.security.exceptions import IdentityValidationError
from ent3.security.identity import (
    IdentityFailureReason,
    IdentityValidationResult,
    authenticate,
)
from ent3.security.principals import (
    AuthenticatedPrincipal,
    PrincipalKind,
    has_trusted_issuance,
    revoke_authenticated_principal,
)
from tests.unit.security.identity_helpers import issue_test_principal


class StubIdentityProvider:
    def __init__(
        self, result: IdentityValidationResult | None = None, raises: bool = False
    ) -> None:
        self.result = result
        self.raises = raises

    def validate(
        self,
        credential: SecretStr,
        *,
        expected_audience: str,
        now: datetime,
    ) -> IdentityValidationResult:
        assert credential.get_secret_value() == "test-only-token"
        assert expected_audience == "ent3-api"
        assert now.tzinfo is not None
        if self.raises:
            raise RuntimeError("stub provider outage")
        assert self.result is not None
        return self.result


def _principal(now: datetime, expires_at: datetime) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        issuer="https://issuer.example.test",
        subject="subject-1",
        kind=PrincipalKind.HUMAN,
        tenant_id="tenant-a",
        project_ids=frozenset({"project-a"}),
        issued_at=now - timedelta(minutes=1),
        expires_at=expires_at,
        validation_id="11111111-1111-4111-8111-111111111111",
    )


def test_id01_valid_human_identity_is_returned(now: datetime) -> None:
    principal = _principal(now, now + timedelta(hours=1))
    result = IdentityValidationResult(authenticated=True, principal=principal, validated_at=now)
    returned = authenticate(
        StubIdentityProvider(result),
        SecretStr("test-only-token"),
        expected_audience="ent3-api",
        now=now,
    )
    assert returned.model_copy(update={"validation_id": principal.validation_id}) != returned
    assert returned.validation_id != principal.validation_id
    assert has_trusted_issuance(returned, at=now)


def test_id02_valid_workload_identity_is_distinct(now: datetime) -> None:
    principal = _principal(now, now + timedelta(hours=1)).model_copy(
        update={"kind": PrincipalKind.WORKLOAD, "subject": "worker-1"}
    )
    result = IdentityValidationResult(authenticated=True, principal=principal, validated_at=now)
    returned = authenticate(
        StubIdentityProvider(result),
        SecretStr("test-only-token"),
        expected_audience="ent3-api",
        now=now,
    )
    assert returned.kind is PrincipalKind.WORKLOAD


def test_direct_principal_and_reconstructed_copy_have_no_trusted_issuance(now: datetime) -> None:
    principal = _principal(now, now + timedelta(hours=1))
    issued = issue_test_principal(principal, now)
    reconstructed = AuthenticatedPrincipal.model_validate(issued.model_dump())
    assert not has_trusted_issuance(principal, at=now)
    assert has_trusted_issuance(issued, at=now)
    assert not has_trusted_issuance(reconstructed, at=now)


def test_revoked_issued_identity_loses_authorization_eligibility(now: datetime) -> None:
    principal = issue_test_principal(_principal(now, now + timedelta(hours=1)), now)
    assert revoke_authenticated_principal(principal)
    assert not has_trusted_issuance(principal, at=now)


def test_id03_missing_identity_fails_closed(now: datetime) -> None:
    with pytest.raises(IdentityValidationError, match="missing_credential"):
        authenticate(StubIdentityProvider(), None, expected_audience="ent3-api", now=now)


@pytest.mark.parametrize(
    "reason",
    [
        IdentityFailureReason.INVALID_CREDENTIAL,
        IdentityFailureReason.INVALID_SIGNATURE,
        IdentityFailureReason.UNSUPPORTED_ALGORITHM,
        IdentityFailureReason.INVALID_ISSUER,
        IdentityFailureReason.INVALID_AUDIENCE,
        IdentityFailureReason.EXPIRED,
        IdentityFailureReason.NOT_YET_VALID,
    ],
)
def test_id04_id05_id06_id07_identity_failures_are_denied(
    now: datetime, reason: IdentityFailureReason
) -> None:
    result = IdentityValidationResult(
        authenticated=False,
        failure_reason=reason,
        validated_at=now,
    )
    with pytest.raises(IdentityValidationError, match=reason.value):
        authenticate(
            StubIdentityProvider(result),
            SecretStr("test-only-token"),
            expected_audience="ent3-api",
            now=now,
        )


def test_id05_expired_authenticated_result_is_rejected(now: datetime) -> None:
    principal = _principal(now, now - timedelta(seconds=1))
    result = IdentityValidationResult(authenticated=True, principal=principal, validated_at=now)
    with pytest.raises(IdentityValidationError, match="expired"):
        authenticate(
            StubIdentityProvider(result),
            SecretStr("test-only-token"),
            expected_audience="ent3-api",
            now=now,
        )


def test_id20_provider_failure_fails_closed(now: datetime) -> None:
    with pytest.raises(IdentityValidationError, match="provider_unavailable"):
        authenticate(
            StubIdentityProvider(raises=True),
            SecretStr("test-only-token"),
            expected_audience="ent3-api",
            now=now,
        )


def test_id24_revoked_identity_is_denied(now: datetime) -> None:
    result = IdentityValidationResult(
        authenticated=False,
        failure_reason=IdentityFailureReason.REVOKED,
        validated_at=now,
    )
    with pytest.raises(IdentityValidationError, match="revoked"):
        authenticate(
            StubIdentityProvider(result),
            SecretStr("test-only-token"),
            expected_audience="ent3-api",
            now=now,
        )
