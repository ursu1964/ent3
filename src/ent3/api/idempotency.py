"""T04 epoch-bearing idempotency keys and versioned HMAC lookup aliases."""

from __future__ import annotations

import base64
import binascii
import hmac
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from ent3.security.principals import AuthenticatedPrincipal

_KEY_PATTERN = re.compile(r"e(0|[1-9][0-9]{0,18})\.([A-Za-z0-9_-]{43})\Z", re.ASCII)
_DOMAIN = b"ENT3\x00IDEM\x00KEY-LOOKUP\x00"
_ENCODING_VERSION = 1
_MAX_EPOCH = (1 << 63) - 1


class IdempotencyKeyError(ValueError):
    """An idempotency key is invalid or cannot be safely used."""


class EpochMismatchError(IdempotencyKeyError):
    """The key epoch does not match the independently validated active epoch."""


@dataclass(frozen=True, slots=True, repr=False)
class ParsedIdempotencyKey:
    epoch: int
    random_key: bytes = field(repr=False)

    def __post_init__(self) -> None:
        if isinstance(self.epoch, bool) or not isinstance(self.epoch, int):
            raise IdempotencyKeyError("idempotency epoch must be an integer")
        if not 0 <= self.epoch <= _MAX_EPOCH:
            raise IdempotencyKeyError("idempotency epoch is outside signed 64-bit range")
        if not isinstance(self.random_key, bytes) or len(self.random_key) != 32:
            raise IdempotencyKeyError("idempotency random key must be exactly 32 bytes")

    def __repr__(self) -> str:
        return f"ParsedIdempotencyKey(epoch={self.epoch}, random_key=<redacted>)"


def parse_idempotency_key(value: str) -> ParsedIdempotencyKey:
    """Parse Report 29's exact `e<epoch>.<43-char-base64url>` grammar."""
    if not isinstance(value, str) or len(value) > 64:
        raise IdempotencyKeyError("invalid idempotency key")
    match = _KEY_PATTERN.fullmatch(value)
    if match is None:
        raise IdempotencyKeyError("invalid idempotency key")
    epoch = int(match.group(1))
    if epoch > _MAX_EPOCH:
        raise IdempotencyKeyError("invalid idempotency key")
    token = match.group(2)
    try:
        decoded = base64.urlsafe_b64decode(token + "=")
    except (binascii.Error, ValueError) as exc:
        raise IdempotencyKeyError("invalid idempotency key") from exc
    if len(decoded) != 32 or base64.urlsafe_b64encode(decoded).decode("ascii").rstrip("=") != token:
        raise IdempotencyKeyError("invalid idempotency key")
    return ParsedIdempotencyKey(epoch=epoch, random_key=decoded)


@dataclass(frozen=True, slots=True)
class IdempotencyNamespace:
    tenant_id: UUID
    project_id: UUID
    operation_id: str
    api_version: int
    principal_issuer: str
    principal_subject: str


@dataclass(frozen=True, slots=True, repr=False)
class HMACKeyMaterial:
    key_version: str
    secret: bytes = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.key_version, str) or not self.key_version:
            raise ValueError("HMAC key version must be a nonempty string")
        if not isinstance(self.secret, bytes) or not self.secret:
            raise ValueError("key version and HMAC secret must be present")

    def __repr__(self) -> str:
        return f"HMACKeyMaterial(key_version={self.key_version!r}, secret=<redacted>)"


class HMACKeyProvider(Protocol):
    """Injected custody boundary; implementations are outside IMP-01."""

    def lookup_keys(self, *, epoch: int) -> Sequence[HMACKeyMaterial]:
        """Return active/retained HMAC keys allowed to resolve this epoch."""


@dataclass(frozen=True, slots=True, repr=False)
class LookupAlias:
    key_version: str
    digest: bytes = field(repr=False)

    def __repr__(self) -> str:
        return f"LookupAlias(key_version={self.key_version!r}, digest=<redacted>)"


def namespace_for_principal(
    *,
    tenant_id: UUID,
    project_id: UUID,
    principal: AuthenticatedPrincipal,
    operation_id: str = "task.submit",
    api_version: int = 1,
) -> IdempotencyNamespace:
    """Bind the complete issuer-qualified stable principal without making an authz decision."""
    return IdempotencyNamespace(
        tenant_id=tenant_id,
        project_id=project_id,
        operation_id=operation_id,
        api_version=api_version,
        principal_issuer=str(principal.issuer),
        principal_subject=str(principal.subject),
    )


def _field(tag: int, value: bytes) -> bytes:
    if not 0 <= tag <= 255 or len(value) > 0xFFFFFFFF:
        raise ValueError("HMAC namespace field is not encodable")
    return bytes((tag,)) + len(value).to_bytes(4, "big") + value


def encode_lookup_message(
    key: ParsedIdempotencyKey,
    namespace: IdempotencyNamespace,
) -> bytes:
    """Encode all lookup fields with fixed tags, lengths, order and format version."""
    if not isinstance(key, ParsedIdempotencyKey):
        raise IdempotencyKeyError("idempotency key material is invalid")
    if isinstance(key.epoch, bool) or not isinstance(key.epoch, int):
        raise IdempotencyKeyError("idempotency epoch must be an integer")
    if not 0 <= namespace.api_version <= 0xFFFF:
        raise ValueError("API version must fit uint16")
    if not 0 <= key.epoch <= _MAX_EPOCH:
        raise IdempotencyKeyError("idempotency epoch is outside signed 64-bit range")
    if not isinstance(key.random_key, bytes) or len(key.random_key) != 32:
        raise IdempotencyKeyError("idempotency random key must be exactly 32 bytes")
    try:
        issuer = namespace.principal_issuer.encode("utf-8", errors="strict")
        subject = namespace.principal_subject.encode("utf-8", errors="strict")
        operation = namespace.operation_id.encode("ascii", errors="strict")
    except UnicodeEncodeError as exc:
        raise ValueError("principal must be UTF-8 and operation ID must be ASCII") from exc
    if not issuer or not subject or not operation:
        raise ValueError("issuer-qualified principal and operation are required")
    fields = (
        (1, namespace.tenant_id.bytes),
        (2, namespace.project_id.bytes),
        (3, issuer),
        (4, subject),
        (5, operation),
        (6, namespace.api_version.to_bytes(2, "big")),
        (7, key.epoch.to_bytes(8, "big")),
        (8, key.random_key),
    )
    return (
        _DOMAIN
        + _ENCODING_VERSION.to_bytes(2, "big")
        + b"".join(_field(tag, value) for tag, value in fields)
    )


def lookup_aliases(
    key_value: str,
    *,
    namespace: IdempotencyNamespace,
    active_epoch: int,
    key_materials: Sequence[HMACKeyMaterial],
) -> tuple[LookupAlias, ...]:
    """Calculate one alias per supplied active/retained key version; persist none here."""
    if isinstance(active_epoch, bool) or not isinstance(active_epoch, int):
        raise IdempotencyKeyError("active epoch must be an integer")
    if not 0 <= active_epoch <= _MAX_EPOCH:
        raise IdempotencyKeyError("active epoch is outside signed 64-bit range")
    parsed = parse_idempotency_key(key_value)
    if parsed.epoch != active_epoch:
        raise EpochMismatchError("idempotency key epoch is not active")
    if not key_materials:
        raise IdempotencyKeyError("no eligible HMAC key is available")
    versions = [item.key_version for item in key_materials]
    if len(set(versions)) != len(versions):
        raise IdempotencyKeyError("duplicate HMAC key version")
    message = encode_lookup_message(parsed, namespace)
    return tuple(
        LookupAlias(
            key_version=material.key_version,
            digest=hmac.digest(material.secret, message, "sha256"),
        )
        for material in key_materials
    )


def lookup_aliases_from_provider(
    key_value: str,
    *,
    namespace: IdempotencyNamespace,
    active_epoch: int,
    provider: HMACKeyProvider,
) -> tuple[LookupAlias, ...]:
    """Resolve eligible key material through an injected custody interface."""
    parsed = parse_idempotency_key(key_value)
    if parsed.epoch != active_epoch:
        raise EpochMismatchError("idempotency key epoch is not active")
    keys = provider.lookup_keys(epoch=parsed.epoch)
    return lookup_aliases(
        key_value,
        namespace=namespace,
        active_epoch=active_epoch,
        key_materials=keys,
    )
