"""Identity principal value objects.

Only trusted identity-provider adapters should construct ``AuthenticatedPrincipal``
instances after validating signature, issuer, audience, time claims and revocation.
Raw or unverified claims have a separate type in :mod:`ent3.security.identity` and are
not accepted as principals by policy evaluation.
"""

from datetime import datetime
from enum import StrEnum
from threading import RLock
from uuid import UUID
from weakref import ReferenceType, ref

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ent3.security.identifiers import CanonicalIdentifier


class PrincipalKind(StrEnum):
    HUMAN = "human"
    WORKLOAD = "workload"


class AuthenticatedPrincipal(BaseModel):
    """Provider-validated identity metadata with explicit tenant/project scope."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    issuer: CanonicalIdentifier
    subject: CanonicalIdentifier
    kind: PrincipalKind
    tenant_id: CanonicalIdentifier
    project_ids: frozenset[CanonicalIdentifier] = Field(min_length=1)
    issued_at: datetime
    expires_at: datetime
    validation_id: UUID

    @field_validator("issued_at", "expires_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("identity timestamps must be timezone-aware")
        return value

    def is_valid_at(self, instant: datetime) -> bool:
        """Return whether the provider-validated identity is currently time-valid."""
        return self.issued_at <= instant < self.expires_at

    @property
    def principal_id(self) -> str:
        """Return an issuer-qualified, non-secret principal identifier."""
        return f"{self.issuer}::{self.subject}"


# Trust is an in-process issuance record, not a cryptographic credential. It binds the
# freshly minted validation identifier to the exact object issued by authenticate().
_TRUST_LOCK = RLock()
_TRUSTED: dict[UUID, tuple[ReferenceType[AuthenticatedPrincipal], bool]] = {}


def _issue_after_validation(principal: AuthenticatedPrincipal) -> AuthenticatedPrincipal:
    """Mint a fresh principal and record object-bound evidence after adapter validation."""
    from uuid import uuid4

    issued = AuthenticatedPrincipal(
        issuer=principal.issuer,
        subject=principal.subject,
        kind=principal.kind,
        tenant_id=principal.tenant_id,
        project_ids=principal.project_ids,
        issued_at=principal.issued_at,
        expires_at=principal.expires_at,
        validation_id=uuid4(),
    )
    identifier = issued.validation_id

    def discard(reference: ReferenceType[AuthenticatedPrincipal]) -> None:
        with _TRUST_LOCK:
            current = _TRUSTED.get(identifier)
            if current is not None and current[0] is reference:
                _TRUSTED.pop(identifier, None)

    with _TRUST_LOCK:
        _TRUSTED[identifier] = (ref(issued, discard), False)
    return issued


def has_trusted_issuance(principal: object, *, at: datetime) -> bool:
    """Verify live, non-revoked issuance evidence for this exact principal object."""
    if not isinstance(principal, AuthenticatedPrincipal):
        return False
    with _TRUST_LOCK:
        record = _TRUSTED.get(principal.validation_id)
        if record is None or record[0]() is not principal or record[1]:
            return False
    return principal.is_valid_at(at)


def was_trusted_issued(principal: object) -> bool:
    """Return whether this exact object was issued, regardless of expiry/revocation."""
    if not isinstance(principal, AuthenticatedPrincipal):
        return False
    with _TRUST_LOCK:
        record = _TRUSTED.get(principal.validation_id)
        return record is not None and record[0]() is principal


def is_trusted_identity_revoked(principal: object) -> bool:
    """Return whether the exact issued identity has an in-process revocation record."""
    if not isinstance(principal, AuthenticatedPrincipal):
        return False
    with _TRUST_LOCK:
        record = _TRUSTED.get(principal.validation_id)
        return record is not None and record[0]() is principal and record[1]


def revoke_authenticated_principal(principal: AuthenticatedPrincipal) -> bool:
    """Revoke an issued identity in this process; returns false for unissued identities."""
    with _TRUST_LOCK:
        record = _TRUSTED.get(principal.validation_id)
        if record is None or record[0]() is not principal:
            return False
        _TRUSTED[principal.validation_id] = (record[0], True)
        return True
