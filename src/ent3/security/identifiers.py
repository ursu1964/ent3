"""Canonical, bounded identifiers for authorization and security evidence."""

import re
from typing import Annotated, cast

from pydantic import AfterValidator, StringConstraints

_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_CREDENTIAL_RE = re.compile(
    r"(?i)(?:\b(?:bearer|basic)\s+|\b(?:token|secret|password|credential|api[_-]?key)\s*[:=])"
)
_JWT_RE = re.compile(r"^[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}$")


def is_canonical_identifier(value: object) -> bool:
    """Return true only for bounded, structurally safe, non-credential identifiers."""
    return (
        isinstance(value, str)
        and _IDENTIFIER_RE.fullmatch(value) is not None
        and _CREDENTIAL_RE.search(value) is None
        and _JWT_RE.fullmatch(value) is None
    )


def _validate_canonical_identifier(value: str) -> str:
    if not is_canonical_identifier(value):
        raise ValueError("identifier is malformed or contains credential-like content")
    return value


CanonicalIdentifier = Annotated[
    str,
    StringConstraints(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$"),
    AfterValidator(_validate_canonical_identifier),
]


def contains_sensitive_credential_pattern(value: str) -> bool:
    """Detect common credential encodings as a supplemental redaction signal."""
    return _CREDENTIAL_RE.search(value) is not None or _JWT_RE.fullmatch(value) is not None


def safe_identifier(value: object, *, fallback: str | None = None) -> str | None:
    """Keep a valid identifier or replace it with a non-sensitive fallback."""
    return cast(str, value) if is_canonical_identifier(value) else fallback
