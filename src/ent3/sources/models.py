"""Immutable source identities, ACL evidence and verified same-byte content."""

from __future__ import annotations

import hashlib
import re
import weakref
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)


def _canonical_uuid(value: object) -> UUID:
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        raise ValueError("identifier must be a canonical UUID string")
    try:
        parsed = UUID(value)
    except ValueError as exc:
        raise ValueError("identifier must be a canonical UUID string") from exc
    if str(parsed) != value:
        raise ValueError("identifier must use lowercase canonical UUID encoding")
    return parsed


type CanonicalUUID = Annotated[UUID, BeforeValidator(_canonical_uuid)]


def validate_repository_path(value: str) -> str:
    """Validate the approved normalized POSIX repository-path shape, without Unicode rewriting."""
    if not isinstance(value, str):
        raise ValueError("repository path must be a string")
    try:
        encoded = value.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise ValueError("repository path must be valid UTF-8") from exc
    if not value or len(encoded) > 512:
        raise ValueError("repository path must contain 1 to 512 UTF-8 bytes")
    if "\x00" in value or "\\" in value:
        raise ValueError("repository path contains a forbidden separator or NUL")
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        raise ValueError("repository path must be relative")
    if any(part in {"", ".", ".."} for part in value.split("/")):
        raise ValueError("repository path must be normalized and contain no traversal")
    return value


type RepositoryPath = Annotated[StrictStr, AfterValidator(validate_repository_path)]


def _enum_before(enum_type: type[StrEnum], value: object) -> StrEnum:
    if isinstance(value, enum_type):
        return value
    if isinstance(value, str):
        try:
            return enum_type(value)
        except ValueError as exc:
            raise ValueError("unsupported enum value") from exc
    raise ValueError("value must be a supported string enum")


class SourceModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, frozen=True, arbitrary_types_allowed=True
    )


class GitObjectFormat(StrEnum):
    SHA1 = "sha1"
    SHA256 = "sha256"

    @property
    def hex_length(self) -> int:
        return 40 if self is GitObjectFormat.SHA1 else 64


type GitObjectFormatValue = Annotated[
    GitObjectFormat, BeforeValidator(lambda value: _enum_before(GitObjectFormat, value))
]


class GitObjectId(SourceModel):
    object_format: GitObjectFormatValue
    hex: StrictStr

    @field_validator("hex")
    @classmethod
    def lowercase_hex(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9a-f]+", value):
            raise ValueError("Git object ID must be lowercase hexadecimal")
        return value

    @classmethod
    def from_hex(cls, value: str, object_format: GitObjectFormat) -> GitObjectId:
        return cls(object_format=object_format, hex=value)

    @model_validator(mode="after")
    def format_length_matches(self) -> GitObjectId:
        if len(self.hex) != self.object_format.hex_length:
            raise ValueError("Git object ID length does not match object format")
        return self


class DocumentSourceRef(SourceModel):
    tenant_id: CanonicalUUID
    project_id: CanonicalUUID
    resource_id: CanonicalUUID
    version_id: CanonicalUUID

    @property
    def target_id(self) -> str:
        return f"document:{self.resource_id}:{self.version_id}"


class RepositorySourceRef(SourceModel):
    tenant_id: CanonicalUUID
    project_id: CanonicalUUID
    repository_id: CanonicalUUID
    commit: GitObjectId

    @property
    def target_id(self) -> str:
        return (
            f"repository:{self.repository_id}:{self.commit.object_format.value}:{self.commit.hex}"
        )


class RepositoryFileRef(SourceModel):
    repository: RepositorySourceRef
    path: RepositoryPath

    @property
    def target_id(self) -> str:
        return f"{self.repository.target_id}:{self.path}"


class ACLDecision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    UNKNOWN = "unknown"
    UNAVAILABLE = "unavailable"


class ACLValidityEvidence(SourceModel):
    principal_id: StrictStr
    tenant_id: CanonicalUUID
    project_id: CanonicalUUID
    target_id: StrictStr
    decision: ACLDecisionValue
    authority: StrictStr
    authority_revision: StrictStr
    checked_at: datetime
    valid_until: datetime

    @field_validator("principal_id", "target_id", "authority", "authority_revision")
    @classmethod
    def nonempty_evidence_fields(cls, value: str) -> str:
        if not value:
            raise ValueError("ACL evidence fields must be nonempty")
        return value

    @field_validator("checked_at", "valid_until")
    @classmethod
    def aware_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("ACL evidence timestamps must be timezone-aware")
        return value

    @model_validator(mode="after")
    def valid_interval(self) -> ACLValidityEvidence:
        if self.valid_until <= self.checked_at:
            raise ValueError("ACL evidence valid_until must follow checked_at")
        return self

    def is_valid_for(
        self,
        *,
        principal_id: str,
        tenant_id: UUID,
        project_id: UUID,
        target_id: str,
        at: datetime,
    ) -> bool:
        if at.tzinfo is None or at.utcoffset() is None:
            return False
        return (
            self.decision is ACLDecision.ALLOW
            and self.principal_id == principal_id
            and self.tenant_id == tenant_id
            and self.project_id == project_id
            and self.target_id == target_id
            and self.checked_at <= at < self.valid_until
        )


class SourceAvailability(StrEnum):
    AVAILABLE = "available"
    DELETED = "deleted"
    REVOKED = "revoked"
    UNAVAILABLE = "unavailable"
    INTEGRITY_MISMATCH = "integrity_mismatch"
    UNKNOWN = "unknown"


class RepositoryEntryKind(StrEnum):
    REGULAR_FILE = "regular_file"
    SYMLINK = "symlink"
    SUBMODULE = "submodule"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True, repr=False)
class SourceEvidenceReceipt:
    """Opaque identity receipt issued at the shared evidence boundary."""

    acl: ACLValidityEvidence
    target_id: str
    provenance: str

    def __repr__(self) -> str:
        return f"SourceEvidenceReceipt(provenance={self.provenance!r}, target_id=<redacted>)"


class SyntheticTestVerificationPermit:
    """Non-boolean capability for deliberately accepting synthetic evidence in tests."""

    __slots__ = ()


_SYNTHETIC_TEST_PERMIT = SyntheticTestVerificationPermit()
_SYNTHETIC_RECEIPTS: weakref.WeakSet[SourceEvidenceReceipt] = weakref.WeakSet()


def synthetic_test_verification_permit() -> SyntheticTestVerificationPermit:
    """Return the explicit test-only capability; it never conveys operational authority."""
    return _SYNTHETIC_TEST_PERMIT


def _issue_synthetic_evidence_receipt(
    acl: ACLValidityEvidence, target_id: str
) -> SourceEvidenceReceipt:
    receipt = SourceEvidenceReceipt(acl=acl, target_id=target_id, provenance="synthetic")
    _SYNTHETIC_RECEIPTS.add(receipt)
    return receipt


def _require_evidence_receipt(
    *,
    receipt: SourceEvidenceReceipt | None,
    acl: ACLValidityEvidence,
    target_id: str,
    test_permit: SyntheticTestVerificationPermit | None,
) -> None:
    if (
        receipt is None
        or receipt not in _SYNTHETIC_RECEIPTS
        or receipt.acl is not acl
        or receipt.target_id != target_id
        or receipt.provenance != "synthetic"
        or test_permit is not _SYNTHETIC_TEST_PERMIT
    ):
        raise SourceDeniedError("trusted source evidence is unavailable")


type ACLDecisionValue = Annotated[
    ACLDecision, BeforeValidator(lambda value: _enum_before(ACLDecision, value))
]
type SourceAvailabilityValue = Annotated[
    SourceAvailability, BeforeValidator(lambda value: _enum_before(SourceAvailability, value))
]
type RepositoryEntryKindValue = Annotated[
    RepositoryEntryKind, BeforeValidator(lambda value: _enum_before(RepositoryEntryKind, value))
]


class DocumentResolution(SourceModel):
    reference: DocumentSourceRef
    state: SourceAvailabilityValue
    acl: ACLValidityEvidence
    content_type: StrictStr
    declared_byte_length: StrictInt = Field(ge=0)
    content_sha256: StrictStr
    content: bytes = Field(repr=False)
    evidence_receipt: SourceEvidenceReceipt | None = Field(default=None, exclude=True, repr=False)

    @field_validator("content_type")
    @classmethod
    def valid_content_type_text(cls, value: str) -> str:
        if not value or any(ord(char) < 0x20 or ord(char) == 0x7F for char in value):
            raise ValueError("content type must be nonempty printable text")
        return value

    @field_validator("content_sha256")
    @classmethod
    def valid_sha256_text(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{64}", value):
            raise ValueError("content digest must be lowercase SHA-256 hex")
        return value


class RepositoryFileResolution(SourceModel):
    reference: RepositoryFileRef
    state: SourceAvailabilityValue
    entry_kind: RepositoryEntryKindValue
    blob_id: GitObjectId | None
    acl: ACLValidityEvidence
    content_type: StrictStr
    declared_byte_length: StrictInt = Field(ge=0)
    content_sha256: StrictStr
    content: bytes = Field(repr=False)
    evidence_receipt: SourceEvidenceReceipt | None = Field(default=None, exclude=True, repr=False)

    @field_validator("content_type")
    @classmethod
    def valid_content_type_text(cls, value: str) -> str:
        if not value or any(ord(char) < 0x20 or ord(char) == 0x7F for char in value):
            raise ValueError("content type must be nonempty printable text")
        return value

    @field_validator("content_sha256")
    @classmethod
    def valid_sha256_text(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{64}", value):
            raise ValueError("content digest must be lowercase SHA-256 hex")
        return value


type SourceReference = DocumentSourceRef | RepositoryFileRef
type Resolution = DocumentResolution | RepositoryFileResolution


@dataclass(frozen=True, slots=True, repr=False)
class DocumentSourceStream:
    reference: DocumentSourceRef
    state: SourceAvailability
    acl: ACLValidityEvidence
    content_type: str
    declared_byte_length: int
    content_sha256: str
    chunks: Iterable[bytes] = field(repr=False)
    evidence_receipt: SourceEvidenceReceipt | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True, repr=False)
class RepositoryFileSourceStream:
    reference: RepositoryFileRef
    state: SourceAvailability
    entry_kind: RepositoryEntryKind
    blob_id: GitObjectId | None
    acl: ACLValidityEvidence
    content_type: str
    declared_byte_length: int
    content_sha256: str
    chunks: Iterable[bytes] = field(repr=False)
    evidence_receipt: SourceEvidenceReceipt | None = field(default=None, repr=False)


def reference_scope(reference: SourceReference) -> tuple[UUID, UUID]:
    if isinstance(reference, DocumentSourceRef):
        return reference.tenant_id, reference.project_id
    return reference.repository.tenant_id, reference.repository.project_id


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True, repr=False)
class VerifiedSourceContent:
    """Verified content buffer; context preparation must consume this same byte object."""

    reference: SourceReference
    content_type: str
    byte_length: int
    content_sha256: str
    acl: ACLValidityEvidence
    content: bytes = field(repr=False)
    git_blob_id: GitObjectId | None = None
    evidence_receipt: SourceEvidenceReceipt | None = field(default=None, repr=False)

    def __repr__(self) -> str:
        return (
            f"VerifiedSourceContent(reference={self.reference!r}, "
            f"content_type={self.content_type!r}, "
            f"byte_length={self.byte_length}, content_sha256={self.content_sha256!r}, "
            "content=<redacted>)"
        )


_VERIFIED_CONTENT: weakref.WeakKeyDictionary[VerifiedSourceContent, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
)


def _verified_content_fingerprint(source: VerifiedSourceContent) -> tuple[object, ...]:
    return (
        source.reference,
        source.content_type,
        source.byte_length,
        source.content_sha256,
        source.acl,
        id(source.content),
        source.git_blob_id,
        source.evidence_receipt,
    )


def _issue_verified_content(source: VerifiedSourceContent) -> None:
    _VERIFIED_CONTENT[source] = _verified_content_fingerprint(source)


def _require_verified_content(source: VerifiedSourceContent) -> None:
    fingerprint = _VERIFIED_CONTENT.get(source)
    if fingerprint is None or fingerprint != _verified_content_fingerprint(source):
        raise SourceDeniedError("verified content issuance does not match this exact object")


class SourceResolutionError(ValueError):
    """A source cannot be safely resolved; messages must not contain payloads or credentials."""


class SourceDeniedError(SourceResolutionError):
    """Current ACL evidence does not allow this exact caller and source binding."""


class SourceStateError(SourceResolutionError):
    """Source is deleted, revoked, unavailable, corrupt, or in an unknown state."""


class ContentLimitError(SourceResolutionError):
    """Retrieved content exceeds the caller-supplied bound."""


class ContentIntegrityError(SourceResolutionError):
    """Content length, source identity, or digest does not match verified evidence."""


def _require_aware(value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("evaluation time must be timezone-aware")


def _verify_common(
    resolution: Resolution,
    *,
    expected: SourceReference,
    principal_id: str,
    now: datetime,
    max_bytes: int,
    test_permit: SyntheticTestVerificationPermit | None,
) -> tuple[bytes, str]:
    _require_aware(now)
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise ValueError("an explicit positive content byte bound is required")
    if resolution.reference != expected:
        raise ContentIntegrityError("resolved source identity differs from requested identity")
    _require_evidence_receipt(
        receipt=resolution.evidence_receipt,
        acl=resolution.acl,
        target_id=resolution.reference.target_id,
        test_permit=test_permit,
    )
    if resolution.state is not SourceAvailability.AVAILABLE:
        raise SourceStateError(f"source state is {resolution.state.value}")
    ref = resolution.reference
    tenant_id, project_id = reference_scope(ref)
    if not resolution.acl.is_valid_for(
        principal_id=principal_id,
        tenant_id=tenant_id,
        project_id=project_id,
        target_id=ref.target_id,
        at=now,
    ):
        raise SourceDeniedError("current source ACL evidence is absent, invalid, or not allow")
    content = resolution.content
    if len(content) > max_bytes:
        raise ContentLimitError("source content exceeds the caller-supplied byte bound")
    if len(content) != resolution.declared_byte_length:
        raise ContentIntegrityError("source content length does not match declared length")
    actual_digest = hashlib.sha256(content).hexdigest()
    if not hmac_compare_hex(actual_digest, resolution.content_sha256):
        raise ContentIntegrityError("source content digest does not match verified digest")
    return content, actual_digest


def hmac_compare_hex(left: str, right: str) -> bool:
    """Constant-time compare for fixed-format digest strings."""
    import hmac

    return hmac.compare_digest(left, right)


def git_blob_object_id(content: bytes, object_format: GitObjectFormat) -> GitObjectId:
    """Compute a Git blob ID over the canonical `blob <length>\0<content>` framing."""
    framed = b"blob " + str(len(content)).encode("ascii") + b"\x00" + content
    algorithm = "sha1" if object_format is GitObjectFormat.SHA1 else "sha256"
    return GitObjectId(object_format=object_format, hex=hashlib.new(algorithm, framed).hexdigest())


def verify_document_resolution(
    resolution: DocumentResolution,
    *,
    expected: DocumentSourceRef,
    principal_id: str,
    now: datetime,
    max_bytes: int,
    test_permit: SyntheticTestVerificationPermit | None = None,
) -> VerifiedSourceContent:
    content, digest = _verify_common(
        resolution,
        expected=expected,
        principal_id=principal_id,
        now=now,
        max_bytes=max_bytes,
        test_permit=test_permit,
    )
    verified = VerifiedSourceContent(
        reference=resolution.reference,
        content_type=resolution.content_type,
        byte_length=len(content),
        content_sha256=digest,
        acl=resolution.acl,
        content=content,
        evidence_receipt=resolution.evidence_receipt,
    )
    _issue_verified_content(verified)
    return verified


def verify_repository_file_resolution(
    resolution: RepositoryFileResolution,
    *,
    expected: RepositoryFileRef,
    principal_id: str,
    now: datetime,
    max_bytes: int,
    test_permit: SyntheticTestVerificationPermit | None = None,
) -> VerifiedSourceContent:
    if resolution.entry_kind is not RepositoryEntryKind.REGULAR_FILE:
        raise SourceStateError("repository source entry is not a regular file")
    blob_id = resolution.blob_id
    if blob_id is None or blob_id.object_format is not expected.repository.commit.object_format:
        raise ContentIntegrityError(
            "repository blob identity is missing or uses another object format"
        )
    content, digest = _verify_common(
        resolution,
        expected=expected,
        principal_id=principal_id,
        now=now,
        max_bytes=max_bytes,
        test_permit=test_permit,
    )
    if git_blob_object_id(content, blob_id.object_format) != blob_id:
        raise ContentIntegrityError("repository blob ID does not match Git-framed content")
    verified = VerifiedSourceContent(
        reference=resolution.reference,
        content_type=resolution.content_type,
        byte_length=len(content),
        content_sha256=digest,
        acl=resolution.acl,
        content=content,
        git_blob_id=blob_id,
        evidence_receipt=resolution.evidence_receipt,
    )
    _issue_verified_content(verified)
    return verified
