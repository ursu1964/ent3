"""Test-only identity adapter and issuer used by local contract tests."""

from datetime import datetime

from pydantic import SecretStr

from ent3.security.identity import IdentityValidationResult, authenticate
from ent3.security.principals import AuthenticatedPrincipal


class _TestIdentityProvider:
    def __init__(self, principal: AuthenticatedPrincipal, now: datetime) -> None:
        self._result = IdentityValidationResult(
            authenticated=True,
            principal=principal,
            validated_at=now,
        )

    def validate(
        self,
        credential: SecretStr,
        *,
        expected_audience: str,
        now: datetime,
    ) -> IdentityValidationResult:
        del now
        if credential.get_secret_value() != "test-only-token" or expected_audience != "ent3-test":
            raise ValueError("unexpected test identity request")
        return self._result


def issue_test_principal(
    principal: AuthenticatedPrincipal, now: datetime
) -> AuthenticatedPrincipal:
    """Issue a principal through authenticate; this provider is confined to test code."""
    return authenticate(
        _TestIdentityProvider(principal, now),
        SecretStr("test-only-token"),
        expected_audience="ent3-test",
        now=now,
    )
