"""Provider-neutral source retrieval contracts and fail-closed materialization helpers."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from datetime import datetime
from typing import Protocol

from ent3.sources.models import (
    ContentIntegrityError,
    ContentLimitError,
    DocumentResolution,
    DocumentSourceRef,
    DocumentSourceStream,
    RepositoryFileRef,
    RepositoryFileResolution,
    RepositoryFileSourceStream,
    SourceAvailability,
    SourceDeniedError,
    SourceStateError,
    SyntheticTestVerificationPermit,
    VerifiedSourceContent,
    _require_evidence_receipt,
    verify_document_resolution,
    verify_repository_file_resolution,
)


class SourceResolver(Protocol):
    """An adapter resolves only immutable references and receives an explicit byte ceiling.

    Implementations must enforce `max_bytes` while reading, not only after buffering. They must
    bind the returned ACL evidence to the exact principal, scope and immutable target, and must not
    replace a requested version/commit. Real providers are outside this package.
    """

    def resolve_document(
        self,
        reference: DocumentSourceRef,
        *,
        principal_id: str,
        now: datetime,
        max_bytes: int,
    ) -> DocumentSourceStream:
        """Return bounded document bytes and source/ACL evidence for the exact version."""

    def resolve_repository_file(
        self,
        reference: RepositoryFileRef,
        *,
        principal_id: str,
        now: datetime,
        max_bytes: int,
    ) -> RepositoryFileSourceStream:
        """Return a regular file from the exact commit/path and its Git blob identity."""


def collect_bounded(chunks: Iterable[bytes], *, max_bytes: int) -> bytes:
    """Consume a byte iterator once, aborting as soon as the explicit caller limit is crossed."""
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise ValueError("an explicit positive content byte bound is required")
    iterator = _open_iterator(chunks)
    try:
        return _collect_bounded_iterator(iterator, max_bytes=max_bytes)
    finally:
        _close_iterator(iterator)


def _open_iterator(chunks: Iterable[bytes]) -> Iterator[bytes]:
    try:
        return iter(chunks)
    except BaseException:
        _close_iterator(chunks)
        raise


def _close_iterator(iterator: object) -> None:
    close = getattr(iterator, "close", None)
    if callable(close):
        try:
            close()
        except BaseException:
            pass


def _collect_bounded_iterator(iterator: Iterator[bytes], *, max_bytes: int) -> bytes:
    output = bytearray()
    for chunk in iterator:
        if not isinstance(chunk, bytes):
            raise TypeError("source adapter chunks must be bytes")
        if len(output) + len(chunk) > max_bytes:
            raise ContentLimitError("source content exceeds the caller-supplied byte bound")
        output.extend(chunk)
    return bytes(output)


def _validate_stream_bound(declared_byte_length: int, max_bytes: int) -> None:
    if (
        isinstance(declared_byte_length, bool)
        or not isinstance(declared_byte_length, int)
        or declared_byte_length < 0
    ):
        raise ContentIntegrityError("source declared byte length is invalid")
    if declared_byte_length > max_bytes:
        raise ContentLimitError("source content exceeds the caller-supplied byte bound")


def materialize_document(
    resolver: SourceResolver,
    reference: DocumentSourceRef,
    *,
    principal_id: str,
    now: datetime,
    max_bytes: int,
    test_permit: SyntheticTestVerificationPermit | None = None,
) -> VerifiedSourceContent:
    """Resolve once, verify ACL/integrity and return the exact bytes for downstream consumption."""
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise ValueError("an explicit positive content byte bound is required")
    stream = resolver.resolve_document(
        reference,
        principal_id=principal_id,
        now=now,
        max_bytes=max_bytes,
    )
    iterator = _open_iterator(stream.chunks)
    try:
        if stream.reference != reference:
            raise ContentIntegrityError("resolved source identity differs from requested identity")
        _require_evidence_receipt(
            receipt=stream.evidence_receipt,
            acl=stream.acl,
            target_id=reference.target_id,
            test_permit=test_permit,
        )
        if stream.state is not SourceAvailability.AVAILABLE:
            raise SourceStateError(f"source state is {stream.state.value}")
        tenant_id, project_id = (reference.tenant_id, reference.project_id)
        if not stream.acl.is_valid_for(
            principal_id=principal_id,
            tenant_id=tenant_id,
            project_id=project_id,
            target_id=reference.target_id,
            at=now,
        ):
            raise SourceDeniedError("current source ACL evidence is absent, invalid, or not allow")
        _validate_stream_bound(stream.declared_byte_length, max_bytes)
        content = _collect_bounded_iterator(iterator, max_bytes=max_bytes)
        resolution = DocumentResolution(
            reference=stream.reference,
            state=stream.state,
            acl=stream.acl,
            content_type=stream.content_type,
            declared_byte_length=stream.declared_byte_length,
            content_sha256=stream.content_sha256,
            content=content,
            evidence_receipt=stream.evidence_receipt,
        )
        return verify_document_resolution(
            resolution,
            expected=reference,
            principal_id=principal_id,
            now=now,
            max_bytes=max_bytes,
            test_permit=test_permit,
        )
    finally:
        _close_iterator(iterator)


def materialize_repository_file(
    resolver: SourceResolver,
    reference: RepositoryFileRef,
    *,
    principal_id: str,
    now: datetime,
    max_bytes: int,
    test_permit: SyntheticTestVerificationPermit | None = None,
) -> VerifiedSourceContent:
    """Resolve the requested immutable Git file once and verify the returned byte sequence."""
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise ValueError("an explicit positive content byte bound is required")
    stream = resolver.resolve_repository_file(
        reference,
        principal_id=principal_id,
        now=now,
        max_bytes=max_bytes,
    )
    iterator = _open_iterator(stream.chunks)
    try:
        if stream.reference != reference:
            raise ContentIntegrityError("resolved source identity differs from requested identity")
        _require_evidence_receipt(
            receipt=stream.evidence_receipt,
            acl=stream.acl,
            target_id=reference.target_id,
            test_permit=test_permit,
        )
        if stream.state is not SourceAvailability.AVAILABLE:
            raise SourceStateError(f"source state is {stream.state.value}")
        tenant_id, project_id = reference.repository.tenant_id, reference.repository.project_id
        if not stream.acl.is_valid_for(
            principal_id=principal_id,
            tenant_id=tenant_id,
            project_id=project_id,
            target_id=reference.target_id,
            at=now,
        ):
            raise SourceDeniedError("current source ACL evidence is absent, invalid, or not allow")
        _validate_stream_bound(stream.declared_byte_length, max_bytes)
        content = _collect_bounded_iterator(iterator, max_bytes=max_bytes)
        resolution = RepositoryFileResolution(
            reference=stream.reference,
            state=stream.state,
            entry_kind=stream.entry_kind,
            blob_id=stream.blob_id,
            acl=stream.acl,
            content_type=stream.content_type,
            declared_byte_length=stream.declared_byte_length,
            content_sha256=stream.content_sha256,
            content=content,
            evidence_receipt=stream.evidence_receipt,
        )
        return verify_repository_file_resolution(
            resolution,
            expected=reference,
            principal_id=principal_id,
            now=now,
            max_bytes=max_bytes,
            test_permit=test_permit,
        )
    finally:
        _close_iterator(iterator)
