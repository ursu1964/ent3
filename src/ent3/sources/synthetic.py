"""Deterministic in-memory source resolver for unit and isolated synthetic scenarios.

This module performs no network, filesystem, Git subprocess, database, or credential operations.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from datetime import datetime

from ent3.sources.models import (
    ContentLimitError,
    DocumentResolution,
    DocumentSourceRef,
    DocumentSourceStream,
    RepositoryFileRef,
    RepositoryFileResolution,
    RepositoryFileSourceStream,
    SourceDeniedError,
    SourceStateError,
    SyntheticTestVerificationPermit,
    _issue_synthetic_evidence_receipt,
    reference_scope,
)
from ent3.sources.models import (
    synthetic_test_verification_permit as _test_permit,
)


class SyntheticSourceAdapter:
    """Immutable-map adapter whose results depend only on constructor fixtures and arguments."""

    def __init__(
        self,
        *,
        documents: Iterable[DocumentResolution] = (),
        repository_files: Iterable[RepositoryFileResolution] = (),
        allowed_content_types: Collection[str] = (),
    ) -> None:
        self._allowed_content_types = frozenset(allowed_content_types)
        if any(not isinstance(value, str) or not value for value in self._allowed_content_types):
            raise ValueError("synthetic content types must be explicit nonempty strings")
        document_map: dict[DocumentSourceRef, DocumentResolution] = {}
        for document_resolution in documents:
            if document_resolution.reference in document_map:
                raise ValueError("duplicate synthetic document reference")
            document_map[document_resolution.reference] = document_resolution
        repository_map: dict[RepositoryFileRef, RepositoryFileResolution] = {}
        for repository_resolution in repository_files:
            if repository_resolution.reference in repository_map:
                raise ValueError("duplicate synthetic repository-file reference")
            repository_map[repository_resolution.reference] = repository_resolution
        self._documents = document_map
        self._repository_files = repository_map

    def resolve_document(
        self,
        reference: DocumentSourceRef,
        *,
        principal_id: str,
        now: datetime,
        max_bytes: int,
    ) -> DocumentSourceStream:
        self._check_limit(max_bytes)
        resolution = self._documents.get(reference)
        if resolution is None:
            raise SourceStateError("synthetic document source is unknown")
        self._require_admission(resolution, principal_id=principal_id, now=now)
        self._require_content_type(resolution.content_type)
        if len(resolution.content) > max_bytes:
            raise ContentLimitError("source content exceeds the caller-supplied byte bound")
        return DocumentSourceStream(
            reference=resolution.reference,
            state=resolution.state,
            acl=resolution.acl,
            content_type=resolution.content_type,
            declared_byte_length=resolution.declared_byte_length,
            content_sha256=resolution.content_sha256,
            chunks=iter((resolution.content,)),
            evidence_receipt=_issue_synthetic_evidence_receipt(
                resolution.acl, resolution.reference.target_id
            ),
        )

    def resolve_repository_file(
        self,
        reference: RepositoryFileRef,
        *,
        principal_id: str,
        now: datetime,
        max_bytes: int,
    ) -> RepositoryFileSourceStream:
        self._check_limit(max_bytes)
        resolution = self._repository_files.get(reference)
        if resolution is None:
            raise SourceStateError("synthetic repository file is unknown")
        try:
            reference.path.encode("ascii", errors="strict")
        except UnicodeEncodeError as exc:
            raise SourceStateError("synthetic adapter requires an unambiguous ASCII path") from exc
        self._require_admission(resolution, principal_id=principal_id, now=now)
        self._require_content_type(resolution.content_type)
        if len(resolution.content) > max_bytes:
            raise ContentLimitError("source content exceeds the caller-supplied byte bound")
        return RepositoryFileSourceStream(
            reference=resolution.reference,
            state=resolution.state,
            entry_kind=resolution.entry_kind,
            blob_id=resolution.blob_id,
            acl=resolution.acl,
            content_type=resolution.content_type,
            declared_byte_length=resolution.declared_byte_length,
            content_sha256=resolution.content_sha256,
            chunks=iter((resolution.content,)),
            evidence_receipt=_issue_synthetic_evidence_receipt(
                resolution.acl, resolution.reference.target_id
            ),
        )

    @staticmethod
    def _check_limit(max_bytes: int) -> None:
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
            raise ValueError("an explicit positive content byte bound is required")

    def _require_content_type(self, content_type: str) -> None:
        if content_type not in self._allowed_content_types:
            raise SourceStateError("synthetic content type is not explicitly configured")

    @staticmethod
    def _require_admission(
        resolution: DocumentResolution | RepositoryFileResolution,
        *,
        principal_id: str,
        now: datetime,
    ) -> None:
        if resolution.state.value != "available":
            raise SourceStateError(f"source state is {resolution.state.value}")
        reference = resolution.reference
        tenant_id, project_id = reference_scope(reference)
        if not resolution.acl.is_valid_for(
            principal_id=principal_id,
            tenant_id=tenant_id,
            project_id=project_id,
            target_id=reference.target_id,
            at=now,
        ):
            raise SourceDeniedError("current source ACL evidence is absent, invalid, or not allow")


def synthetic_test_verification_permit() -> SyntheticTestVerificationPermit:
    """Explicit test-only verification capability; never grants operational source authority."""
    return _test_permit()
