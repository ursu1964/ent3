"""OIDC-compatible identity adapter contracts; no concrete provider is selected."""

from datetime import datetime
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from ent3.security.exceptions import IdentityValidationError
from ent3.security.principals import AuthenticatedPrincipal, _issue_after_validation


class IdentityFailureReason(StrEnum):
    MISSING_CREDENTIAL = "missing_credential"
    INVALID_CREDENTIAL = "invalid_credential"
    INVALID_SIGNATURE = "invalid_signature"
    UNSUPPORTED_ALGORITHM = "unsupported_algorithm"
    INVALID_ISSUER = "invalid_issuer"
    INVALID_AUDIENCE = "invalid_audience"
    NOT_YET_VALID = "not_yet_valid"
    EXPIRED = "expired"
    REVOKED = "revoked"
    PROVIDER_UNAVAILABLE = "provider_unavailable"


class IdentityClaims(BaseModel):
    """Untrusted claim data; this type is deliberately not an authenticated principal."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    issuer: str = Field(min_length=1)
    subject: str = Field(min_length=1)
    audience: tuple[str, ...] = Field(min_length=1)
    issued_at: datetime
    not_before: datetime | None = None
    expires_at: datetime
    tenant_id: str = Field(min_length=1)
    project_ids: frozenset[str] = Field(min_length=1)

    @field_validator("issued_at", "not_before", "expires_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("identity claim timestamps must be timezone-aware")
        return value


class IdentityValidationResult(BaseModel):
    """Result returned by an adapter after its full credential validation procedure."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    authenticated: bool
    principal: AuthenticatedPrincipal | None = None
    failure_reason: IdentityFailureReason | None = None
    validated_at: datetime

    @model_validator(mode="after")
    def enforce_result_shape(self) -> "IdentityValidationResult":
        if self.validated_at.tzinfo is None or self.validated_at.utcoffset() is None:
            raise ValueError("validated_at must be timezone-aware")
        if self.authenticated and (self.principal is None or self.failure_reason is not None):
            raise ValueError("authenticated result requires a principal and no failure reason")
        if not self.authenticated and (self.principal is not None or self.failure_reason is None):
            raise ValueError("failed result requires a reason and cannot include a principal")
        return self


class IdentityProvider(Protocol):
    """Adapter contract for a future OIDC-compatible human/workload identity provider."""

    def validate(
        self,
        credential: SecretStr,
        *,
        expected_audience: str,
        now: datetime,
    ) -> IdentityValidationResult:
        """Validate credentials, including cryptographic and issuer/audience checks."""


def authenticate(
    provider: IdentityProvider,
    credential: SecretStr | None,
    *,
    expected_audience: str,
    now: datetime,
) -> AuthenticatedPrincipal:
    """Return only a provider-validated, time-valid principal; fail closed otherwise."""
    if credential is None or not credential.get_secret_value():
        raise IdentityValidationError(IdentityFailureReason.MISSING_CREDENTIAL.value)
    try:
        result = provider.validate(
            credential,
            expected_audience=expected_audience,
            now=now,
        )
    except Exception as exc:
        raise IdentityValidationError(IdentityFailureReason.PROVIDER_UNAVAILABLE.value) from exc
    if not result.authenticated or result.principal is None:
        reason = result.failure_reason or IdentityFailureReason.INVALID_CREDENTIAL
        raise IdentityValidationError(reason.value)
    if result.validated_at > now:
        raise IdentityValidationError(IdentityFailureReason.NOT_YET_VALID.value)
    if not result.principal.is_valid_at(now):
        raise IdentityValidationError(IdentityFailureReason.EXPIRED.value)
    # Adapter-selected UUIDs are metadata only. Authorization trusts this new object
    # because this function issued it after the configured adapter returned success.
    return _issue_after_validation(result.principal)
