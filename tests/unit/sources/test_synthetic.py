from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

import ent3.sources.contracts as source_contracts
from ent3.sources.contracts import materialize_document, materialize_repository_file
from ent3.sources.models import (
    ACLDecision,
    ACLValidityEvidence,
    ContentLimitError,
    DocumentResolution,
    DocumentSourceRef,
    GitObjectFormat,
    GitObjectId,
    RepositoryEntryKind,
    RepositoryFileRef,
    RepositoryFileResolution,
    RepositorySourceRef,
    SourceAvailability,
    SourceDeniedError,
    SourceStateError,
    git_blob_object_id,
)
from ent3.sources.synthetic import SyntheticSourceAdapter, synthetic_test_verification_permit

NOW = datetime(2026, 12, 13, tzinfo=UTC)
PRINCIPAL = "issuer.example::alice"


def _document(
    *,
    decision: ACLDecision = ACLDecision.ALLOW,
    state: SourceAvailability = SourceAvailability.AVAILABLE,
) -> DocumentResolution:
    ref = DocumentSourceRef(
        tenant_id=uuid4(), project_id=uuid4(), resource_id=uuid4(), version_id=uuid4()
    )
    content = b"synthetic bytes"
    acl = ACLValidityEvidence(
        principal_id=PRINCIPAL,
        tenant_id=ref.tenant_id,
        project_id=ref.project_id,
        target_id=ref.target_id,
        decision=decision,
        authority="synthetic-acl",
        authority_revision="revision-1",
        checked_at=NOW - timedelta(seconds=1),
        valid_until=NOW + timedelta(seconds=1),
    )
    return DocumentResolution(
        reference=ref,
        state=state,
        acl=acl,
        content_type="application/x-synthetic",
        declared_byte_length=len(content),
        content_sha256=hashlib.sha256(content).hexdigest(),
        content=content,
    )


def _repository_file(path: str = "src/synthetic.py") -> RepositoryFileResolution:
    repository = RepositorySourceRef(
        tenant_id=uuid4(),
        project_id=uuid4(),
        repository_id=uuid4(),
        commit=GitObjectId(object_format="sha1", hex="1" * 40),
    )
    ref = RepositoryFileRef(repository=repository, path=path)
    content = b"# synthetic only\n"
    acl = ACLValidityEvidence(
        principal_id=PRINCIPAL,
        tenant_id=repository.tenant_id,
        project_id=repository.project_id,
        target_id=ref.target_id,
        decision="allow",
        authority="synthetic-acl",
        authority_revision="revision-1",
        checked_at=NOW - timedelta(seconds=1),
        valid_until=NOW + timedelta(seconds=1),
    )
    return RepositoryFileResolution(
        reference=ref,
        state="available",
        entry_kind=RepositoryEntryKind.REGULAR_FILE,
        blob_id=git_blob_object_id(content, GitObjectFormat.SHA1),
        acl=acl,
        content_type="text/x-python",
        declared_byte_length=len(content),
        content_sha256=hashlib.sha256(content).hexdigest(),
        content=content,
    )


def test_synthetic_document_resolution_is_repeatable_and_same_byte(monkeypatch) -> None:
    resolution = _document()
    adapter = SyntheticSourceAdapter(
        documents=[resolution], allowed_content_types={"application/x-synthetic"}
    )
    with pytest.raises(SourceDeniedError):
        materialize_document(
            adapter,
            resolution.reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
        )
    collected: list[bytes] = []
    verify = source_contracts.verify_document_resolution

    def record_collected(materialized, **kwargs):
        collected.append(materialized.content)
        return verify(materialized, **kwargs)

    monkeypatch.setattr(source_contracts, "verify_document_resolution", record_collected)
    first = materialize_document(
        adapter,
        resolution.reference,
        principal_id=PRINCIPAL,
        now=NOW,
        max_bytes=1024,
        test_permit=synthetic_test_verification_permit(),
    )
    second = materialize_document(
        adapter,
        resolution.reference,
        principal_id=PRINCIPAL,
        now=NOW,
        max_bytes=1024,
        test_permit=synthetic_test_verification_permit(),
    )
    assert first.content == second.content == resolution.content
    assert first.content is collected[0]
    assert second.content is collected[1]
    assert first.content is not resolution.content
    downstream_buffer = first.content
    assert downstream_buffer is collected[0]
    assert first.content_sha256 == second.content_sha256


def test_synthetic_adapter_fails_closed_for_acl_state_missing_and_size() -> None:
    denied = _document(decision=ACLDecision.DENY)
    with pytest.raises(SourceDeniedError):
        SyntheticSourceAdapter(
            documents=[denied], allowed_content_types={"application/x-synthetic"}
        ).resolve_document(
            denied.reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
        )

    unavailable = _document(state=SourceAvailability.UNAVAILABLE)
    with pytest.raises(SourceStateError):
        SyntheticSourceAdapter(
            documents=[unavailable], allowed_content_types={"application/x-synthetic"}
        ).resolve_document(
            unavailable.reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
        )

    resolution = _document()
    adapter = SyntheticSourceAdapter(
        documents=[resolution], allowed_content_types={"application/x-synthetic"}
    )
    with pytest.raises(ContentLimitError):
        adapter.resolve_document(
            resolution.reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1,
        )
    with pytest.raises(SourceStateError):
        adapter.resolve_document(
            DocumentSourceRef(
                tenant_id=uuid4(), project_id=uuid4(), resource_id=uuid4(), version_id=uuid4()
            ),
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
        )


def test_synthetic_repository_resolution_preserves_commit_path_and_blob() -> None:
    resolution = _repository_file()
    adapter = SyntheticSourceAdapter(
        repository_files=[resolution], allowed_content_types={"text/x-python"}
    )
    verified = materialize_repository_file(
        adapter,
        resolution.reference,
        principal_id=PRINCIPAL,
        now=NOW,
        max_bytes=1024,
        test_permit=synthetic_test_verification_permit(),
    )
    assert verified.reference == resolution.reference
    assert verified.git_blob_id == resolution.blob_id
    assert verified.content == resolution.content
    assert verified.content is not resolution.content


def test_synthetic_adapter_rejects_duplicate_fixture_identity() -> None:
    resolution = _document()
    with pytest.raises(ValueError, match="duplicate synthetic document"):
        SyntheticSourceAdapter(
            documents=[resolution, resolution],
            allowed_content_types={"application/x-synthetic"},
        )


def test_synthetic_adapter_requires_ascii_paths_and_explicit_content_types() -> None:
    unicode_resolution = _repository_file("src/cafe\u0301.py")
    adapter = SyntheticSourceAdapter(
        repository_files=[unicode_resolution], allowed_content_types={"text/x-python"}
    )
    with pytest.raises(SourceStateError, match="ASCII path"):
        adapter.resolve_repository_file(
            unicode_resolution.reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
        )

    resolution = _document()
    unconfigured = SyntheticSourceAdapter(documents=[resolution])
    with pytest.raises(SourceStateError, match="content type"):
        unconfigured.resolve_document(
            resolution.reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
        )
