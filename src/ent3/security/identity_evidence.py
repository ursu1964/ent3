"""Portable signed identity evidence for independently running trusted services."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Annotated, Protocol
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from ent3.security.exceptions import IdentityValidationError
from ent3.security.identifiers import CanonicalIdentifier
from ent3.security.principals import PrincipalKind

Signature = Annotated[
    str,
    StringConstraints(min_length=80, max_length=128, pattern=r"^[A-Za-z0-9_-]+$"),
]
PrincipalId = Annotated[
    str,
    StringConstraints(min_length=3, max_length=258, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$"),
]


class IdentityEvidenceFailure(StrEnum):
    MALFORMED = "malformed"
    UNKNOWN_KEY = "unknown_key"
    BAD_SIGNATURE = "bad_signature"
    WRONG_AUDIENCE = "wrong_audience"
    NOT_YET_VALID = "not_yet_valid"
    EXPIRED = "expired"
    REVOKED = "revoked"
    PROVIDER_UNAVAILABLE = "provider_unavailable"


class SignedIdentityEvidence(BaseModel):
    """Canonical Ed25519-signed identity claims; identifiers are derived from claims."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    format_version: int = Field(ge=1, le=1, strict=True)
    evidence_id: UUID
    issuer: CanonicalIdentifier
    subject: CanonicalIdentifier
    kind: PrincipalKind
    audiences: tuple[CanonicalIdentifier, ...] = Field(min_length=1, max_length=16)
    tenant_id: CanonicalIdentifier
    project_ids: frozenset[CanonicalIdentifier] = Field(min_length=1, max_length=128)
    identity_revision: int = Field(ge=0, strict=True)
    key_id: CanonicalIdentifier
    issued_at: datetime
    not_before: datetime
    expires_at: datetime
    signature: Signature

    @field_validator("issued_at", "not_before", "expires_at")
    @classmethod
    def require_aware_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("identity evidence timestamps must be timezone aware")
        return value.astimezone(UTC)

    @property
    def principal_id(self) -> str:
        """Derive the principal key only from the signed issuer and subject claims."""
        return f"{self.issuer}::{self.subject}"

    def signed_payload(self) -> bytes:
        return canonical_identity_json(self.model_dump(mode="json", exclude={"signature"}))

    def canonical_bytes(self) -> bytes:
        return canonical_identity_json(self)


class VerifiedIdentityEvidence(BaseModel):
    """Verification result. It contains signed claims, never caller-asserted IDs."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    evidence_id: UUID
    issuer: CanonicalIdentifier
    subject: CanonicalIdentifier
    principal_id: PrincipalId
    kind: PrincipalKind
    tenant_id: CanonicalIdentifier
    project_ids: frozenset[CanonicalIdentifier] = Field(min_length=1)
    identity_revision: int = Field(ge=0, strict=True)
    key_id: CanonicalIdentifier
    issued_at: datetime
    expires_at: datetime
    evidence_digest: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class IdentityEvidenceTrust(Protocol):
    """Configured key/revocation lookup; production providers remain deployment-selected."""

    @property
    def test_only(self) -> bool: ...

    def public_key(self, issuer: str, key_id: str) -> Ed25519PublicKey | None: ...

    def is_revoked(self, evidence_id: UUID, principal_id: str) -> bool: ...


def canonical_identity_json(value: BaseModel | dict[str, object]) -> bytes:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def verify_signed_identity_evidence(
    raw: bytes,
    trust: IdentityEvidenceTrust,
    *,
    expected_audience: str,
    now: datetime,
    maximum_lifetime: timedelta = timedelta(minutes=10),
) -> VerifiedIdentityEvidence:
    """Validate portable evidence; never accept an unsigned principal ID from a caller."""
    if len(raw) > 16_384 or maximum_lifetime <= timedelta(0):
        raise IdentityValidationError(IdentityEvidenceFailure.MALFORMED.value)
    if now.tzinfo is None or now.utcoffset() is None:
        raise IdentityValidationError(IdentityEvidenceFailure.MALFORMED.value)
    instant = now.astimezone(UTC)
    try:
        evidence = SignedIdentityEvidence.model_validate_json(raw)
        if evidence.canonical_bytes() != raw:
            raise ValueError("identity evidence is not canonical")
    except (ValueError, TypeError) as exc:
        raise IdentityValidationError(IdentityEvidenceFailure.MALFORMED.value) from exc

    try:
        key = trust.public_key(evidence.issuer, evidence.key_id)
        revoked = trust.is_revoked(evidence.evidence_id, evidence.principal_id)
    except Exception as exc:
        raise IdentityValidationError(IdentityEvidenceFailure.PROVIDER_UNAVAILABLE.value) from exc
    if key is None:
        raise IdentityValidationError(IdentityEvidenceFailure.UNKNOWN_KEY.value)
    try:
        signature = base64.urlsafe_b64decode(
            evidence.signature + "=" * (-len(evidence.signature) % 4)
        )
        key.verify(signature, evidence.signed_payload())
    except (ValueError, InvalidSignature) as exc:
        raise IdentityValidationError(IdentityEvidenceFailure.BAD_SIGNATURE.value) from exc
    if expected_audience not in evidence.audiences:
        raise IdentityValidationError(IdentityEvidenceFailure.WRONG_AUDIENCE.value)
    if evidence.not_before > instant or evidence.issued_at > instant:
        raise IdentityValidationError(IdentityEvidenceFailure.NOT_YET_VALID.value)
    if evidence.expires_at <= instant or evidence.expires_at <= evidence.issued_at:
        raise IdentityValidationError(IdentityEvidenceFailure.EXPIRED.value)
    if evidence.expires_at - evidence.issued_at > maximum_lifetime:
        raise IdentityValidationError(IdentityEvidenceFailure.EXPIRED.value)
    if revoked:
        raise IdentityValidationError(IdentityEvidenceFailure.REVOKED.value)

    return VerifiedIdentityEvidence(
        evidence_id=evidence.evidence_id,
        issuer=evidence.issuer,
        subject=evidence.subject,
        principal_id=evidence.principal_id,
        kind=evidence.kind,
        tenant_id=evidence.tenant_id,
        project_ids=evidence.project_ids,
        identity_revision=evidence.identity_revision,
        key_id=evidence.key_id,
        issued_at=evidence.issued_at,
        expires_at=evidence.expires_at,
        evidence_digest=hashlib.sha256(raw).hexdigest(),
    )


def require_runtime_identity_trust(trust: IdentityEvidenceTrust) -> None:
    """Prevent a synthetic test key store from being selected by deployed runtime code."""
    if trust.test_only:
        raise PermissionError("synthetic identity evidence trust is test-only")
