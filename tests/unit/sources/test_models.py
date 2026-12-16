from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from ent3.sources.models import (
    ACLDecision,
    ACLValidityEvidence,
    ContentIntegrityError,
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
    SourceEvidenceReceipt,
    SourceStateError,
    _issue_synthetic_evidence_receipt,
    _require_verified_content,
    git_blob_object_id,
    synthetic_test_verification_permit,
    verify_document_resolution,
    verify_repository_file_resolution,
)

NOW = datetime(2026, 12, 13, tzinfo=UTC)
PRINCIPAL = "issuer.example::alice"


def _document_ref() -> DocumentSourceRef:
    return DocumentSourceRef(
        tenant_id=uuid4(),
        project_id=uuid4(),
        resource_id=uuid4(),
        version_id=uuid4(),
    )


def _acl(
    *,
    ref: DocumentSourceRef | RepositoryFileRef,
    decision: ACLDecision = ACLDecision.ALLOW,
    principal_id: str = PRINCIPAL,
    checked_at: datetime = NOW - timedelta(seconds=1),
    valid_until: datetime = NOW + timedelta(days=30),
) -> ACLValidityEvidence:
    source = ref.repository if isinstance(ref, RepositoryFileRef) else ref
    return ACLValidityEvidence(
        principal_id=principal_id,
        tenant_id=source.tenant_id,
        project_id=source.project_id,
        target_id=ref.target_id,
        decision=decision,
        authority="synthetic-source-authority",
        authority_revision="revision-1",
        checked_at=checked_at,
        valid_until=valid_until,
    )


def _document_resolution(
    *,
    ref: DocumentSourceRef | None = None,
    content: bytes = b"verified document bytes",
    state: SourceAvailability = SourceAvailability.AVAILABLE,
    acl: ACLValidityEvidence | None = None,
    digest: str | None = None,
    declared_length: int | None = None,
) -> DocumentResolution:
    target = ref or _document_ref()
    evidence = acl or _acl(ref=target)
    return DocumentResolution(
        reference=target,
        state=state,
        acl=evidence,
        content_type="application/x-synthetic-document",
        declared_byte_length=len(content) if declared_length is None else declared_length,
        content_sha256=digest or hashlib.sha256(content).hexdigest(),
        content=content,
        evidence_receipt=_issue_synthetic_evidence_receipt(evidence, target.target_id),
    )


def _repository_file() -> tuple[RepositoryFileRef, RepositoryFileResolution]:
    commit = GitObjectId(object_format="sha1", hex="a" * 40)
    repository = RepositorySourceRef(
        tenant_id=uuid4(),
        project_id=uuid4(),
        repository_id=uuid4(),
        commit=commit,
    )
    reference = RepositoryFileRef(repository=repository, path="src/main.py")
    content = b"print('synthetic')\n"
    evidence = _acl(ref=reference)
    resolution = RepositoryFileResolution(
        reference=reference,
        state="available",
        entry_kind=RepositoryEntryKind.REGULAR_FILE,
        blob_id=git_blob_object_id(content, GitObjectFormat.SHA1),
        acl=evidence,
        content_type="text/x-python",
        declared_byte_length=len(content),
        content_sha256=hashlib.sha256(content).hexdigest(),
        content=content,
        evidence_receipt=_issue_synthetic_evidence_receipt(evidence, reference.target_id),
    )
    return reference, resolution


@pytest.mark.parametrize(
    ("object_format", "length"), [(GitObjectFormat.SHA1, 40), (GitObjectFormat.SHA256, 64)]
)
def test_git_object_id_requires_full_lowercase_format_specific_hex(
    object_format: GitObjectFormat, length: int
) -> None:
    identity = GitObjectId(object_format=object_format, hex="a" * length)
    assert identity.object_format is object_format
    with pytest.raises(ValidationError):
        GitObjectId(object_format=object_format, hex="A" * length)
    with pytest.raises(ValidationError):
        GitObjectId(object_format=object_format, hex="a" * (length - 1))


def test_git_blob_framing_matches_independent_sha1_and_sha256_vectors() -> None:
    content = b"hello\n"
    assert git_blob_object_id(content, GitObjectFormat.SHA1).hex == (
        "ce013625030ba8dba906f756967f9e9ca394464a"
    )
    assert git_blob_object_id(content, GitObjectFormat.SHA256).hex == (
        "2cf8d83d9ee29543b34a87727421fdecb7e3f3a183d337639025de576db9ebb4"
    )


@pytest.mark.parametrize(
    "path", ["/etc/passwd", "../secret", "src/../secret", "src//file", "src\\file", "C:/file", ""]
)
def test_repository_path_rejects_absolute_noncanonical_and_traversal(path: str) -> None:
    repository = RepositorySourceRef(
        tenant_id=uuid4(),
        project_id=uuid4(),
        repository_id=uuid4(),
        commit=GitObjectId(object_format="sha1", hex="a" * 40),
    )
    with pytest.raises(ValidationError):
        RepositoryFileRef(repository=repository, path=path)


def test_repository_path_is_not_unicode_normalized() -> None:
    repository = RepositorySourceRef(
        tenant_id=uuid4(),
        project_id=uuid4(),
        repository_id=uuid4(),
        commit=GitObjectId(object_format="sha256", hex="c" * 64),
    )
    path = "src/cafe\u0301.py"
    assert RepositoryFileRef(repository=repository, path=path).path == path


def test_acl_evidence_requires_aware_ordered_timestamps_and_exact_binding() -> None:
    ref = _document_ref()
    evidence = _acl(ref=ref, valid_until=NOW + timedelta(days=365))
    assert evidence.is_valid_for(
        principal_id=PRINCIPAL,
        tenant_id=ref.tenant_id,
        project_id=ref.project_id,
        target_id=ref.target_id,
        at=NOW,
    )
    assert not evidence.is_valid_for(
        principal_id="another::principal",
        tenant_id=ref.tenant_id,
        project_id=ref.project_id,
        target_id=ref.target_id,
        at=NOW,
    )
    assert not evidence.is_valid_for(
        principal_id=PRINCIPAL,
        tenant_id=ref.tenant_id,
        project_id=ref.project_id,
        target_id=ref.target_id,
        at=evidence.valid_until,
    )
    with pytest.raises(ValidationError):
        ACLValidityEvidence(
            principal_id=PRINCIPAL,
            tenant_id=ref.tenant_id,
            project_id=ref.project_id,
            target_id=ref.target_id,
            decision="allow",
            authority="source",
            authority_revision="1",
            checked_at=NOW,
            valid_until=NOW,
        )


def test_expired_acl_and_unknown_or_unavailable_acl_fail_closed() -> None:
    ref = _document_ref()
    expired = _document_resolution(ref=ref, acl=_acl(ref=ref, valid_until=NOW))
    with pytest.raises(SourceDeniedError):
        verify_document_resolution(
            expired,
            expected=ref,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
            test_permit=synthetic_test_verification_permit(),
        )
    for decision in (ACLDecision.UNKNOWN, ACLDecision.UNAVAILABLE):
        unresolved = _document_resolution(ref=ref, acl=_acl(ref=ref, decision=decision))
        with pytest.raises(SourceDeniedError):
            verify_document_resolution(
                unresolved,
                expected=ref,
                principal_id=PRINCIPAL,
                now=NOW,
                max_bytes=1024,
                test_permit=synthetic_test_verification_permit(),
            )


def test_verified_document_preserves_same_bytes_and_fails_on_integrity_or_acl() -> None:
    ref = _document_ref()
    resolution = _document_resolution(ref=ref)
    verified = verify_document_resolution(
        resolution,
        expected=ref,
        principal_id=PRINCIPAL,
        now=NOW,
        max_bytes=1024,
        test_permit=synthetic_test_verification_permit(),
    )
    assert verified.content is resolution.content
    assert verified.content_sha256 == hashlib.sha256(verified.content).hexdigest()
    assert "verified document bytes" not in repr(verified)

    corrupt = _document_resolution(ref=ref, digest="0" * 64)
    with pytest.raises(ContentIntegrityError):
        verify_document_resolution(
            corrupt,
            expected=ref,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
            test_permit=synthetic_test_verification_permit(),
        )

    denied = _document_resolution(ref=ref, acl=_acl(ref=ref, decision=ACLDecision.DENY))
    with pytest.raises(SourceDeniedError):
        verify_document_resolution(
            denied,
            expected=ref,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
            test_permit=synthetic_test_verification_permit(),
        )


def test_fabricated_or_copied_evidence_cannot_establish_trust() -> None:
    ref = _document_ref()
    resolution = _document_resolution(ref=ref)
    with pytest.raises(SourceDeniedError):
        verify_document_resolution(
            resolution,
            expected=ref,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
        )

    assert resolution.evidence_receipt is not None
    copied_receipt = replace(resolution.evidence_receipt)
    fabricated = SourceEvidenceReceipt(
        acl=resolution.acl,
        target_id=ref.target_id,
        provenance="synthetic",
    )
    for receipt in (copied_receipt, fabricated):
        forged = resolution.model_copy(update={"evidence_receipt": receipt})
        with pytest.raises(SourceDeniedError):
            verify_document_resolution(
                forged,
                expected=ref,
                principal_id=PRINCIPAL,
                now=NOW,
                max_bytes=1024,
                test_permit=synthetic_test_verification_permit(),
            )
    with pytest.raises(SourceDeniedError):
        verify_document_resolution(
            resolution,
            expected=ref,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
            test_permit=True,
        )


def test_unavailable_state_and_size_mismatch_fail_closed() -> None:
    ref = _document_ref()
    unavailable = _document_resolution(ref=ref, state=SourceAvailability.UNAVAILABLE)
    with pytest.raises(SourceStateError):
        verify_document_resolution(
            unavailable,
            expected=ref,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
            test_permit=synthetic_test_verification_permit(),
        )
    wrong_length = _document_resolution(ref=ref, declared_length=1)
    with pytest.raises(ContentIntegrityError):
        verify_document_resolution(
            wrong_length,
            expected=ref,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
            test_permit=synthetic_test_verification_permit(),
        )


@pytest.mark.parametrize(
    "state",
    [
        SourceAvailability.DELETED,
        SourceAvailability.REVOKED,
        SourceAvailability.UNAVAILABLE,
        SourceAvailability.INTEGRITY_MISMATCH,
        SourceAvailability.UNKNOWN,
    ],
)
def test_every_non_available_source_state_fails_closed(state: SourceAvailability) -> None:
    ref = _document_ref()
    resolution = _document_resolution(ref=ref, state=state)
    with pytest.raises(SourceStateError):
        verify_document_resolution(
            resolution,
            expected=ref,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
            test_permit=synthetic_test_verification_permit(),
        )


def test_repository_verification_requires_regular_file_matching_blob_format() -> None:
    reference, resolution = _repository_file()
    verified = verify_repository_file_resolution(
        resolution,
        expected=reference,
        principal_id=PRINCIPAL,
        now=NOW,
        max_bytes=1024,
        test_permit=synthetic_test_verification_permit(),
    )
    assert verified.git_blob_id == resolution.blob_id
    assert verified.content is resolution.content
    _require_verified_content(verified)

    substitutions = (
        replace(verified),
        replace(verified, content_type="text/plain"),
        replace(verified, byte_length=verified.byte_length + 1),
        replace(verified, content_sha256="0" * 64),
        replace(verified, content=bytes(bytearray(verified.content))),
        replace(verified, git_blob_id=GitObjectId(object_format="sha1", hex="f" * 40)),
    )
    for substituted in substitutions:
        with pytest.raises(SourceDeniedError, match="exact object"):
            _require_verified_content(substituted)

    symlink = resolution.model_copy(update={"entry_kind": RepositoryEntryKind.SYMLINK})
    with pytest.raises(SourceStateError):
        verify_repository_file_resolution(
            symlink,
            expected=reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
            test_permit=synthetic_test_verification_permit(),
        )

    wrong_format = resolution.model_copy(
        update={"blob_id": GitObjectId(object_format="sha256", hex="d" * 64)}
    )
    with pytest.raises(ContentIntegrityError):
        verify_repository_file_resolution(
            wrong_format,
            expected=reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
            test_permit=synthetic_test_verification_permit(),
        )

    wrong_blob = resolution.model_copy(
        update={"blob_id": GitObjectId(object_format="sha1", hex="f" * 40)}
    )
    with pytest.raises(ContentIntegrityError, match="Git-framed content"):
        verify_repository_file_resolution(
            wrong_blob,
            expected=reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=1024,
            test_permit=synthetic_test_verification_permit(),
        )
