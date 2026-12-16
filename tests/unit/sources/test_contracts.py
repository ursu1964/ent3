from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

import ent3.sources.contracts as source_contracts
from ent3.sources.contracts import (
    SourceResolver,
    collect_bounded,
    materialize_document,
)
from ent3.sources.models import (
    ACLDecision,
    ACLValidityEvidence,
    ContentIntegrityError,
    ContentLimitError,
    DocumentResolution,
    DocumentSourceRef,
    DocumentSourceStream,
    SourceAvailability,
    SourceDeniedError,
    SourceStateError,
    _issue_synthetic_evidence_receipt,
    synthetic_test_verification_permit,
)

NOW = datetime(2026, 12, 13, tzinfo=UTC)
PRINCIPAL = "issuer.example::alice"


def _resolution(ref: DocumentSourceRef) -> DocumentResolution:
    content = b"exact content"
    return DocumentResolution(
        reference=ref,
        state=SourceAvailability.AVAILABLE,
        acl=ACLValidityEvidence(
            principal_id=PRINCIPAL,
            tenant_id=ref.tenant_id,
            project_id=ref.project_id,
            target_id=ref.target_id,
            decision="allow",
            authority="synthetic",
            authority_revision="r1",
            checked_at=NOW - timedelta(seconds=1),
            valid_until=NOW + timedelta(seconds=1),
        ),
        content_type="application/octet-stream",
        declared_byte_length=len(content),
        content_sha256=hashlib.sha256(content).hexdigest(),
        content=content,
    )


class _Resolver:
    def __init__(self, resolution: DocumentResolution) -> None:
        self.resolution = resolution
        self.calls = 0
        self.chunk_consumed = False

    def resolve_document(self, reference, *, principal_id, now, max_bytes):
        self.calls += 1
        assert reference == self.resolution.reference
        assert principal_id == PRINCIPAL
        assert now == NOW
        assert max_bytes > 0

        def chunks():
            self.chunk_consumed = True
            yield self.resolution.content[:4]
            yield self.resolution.content[4:]

        return DocumentSourceStream(
            reference=self.resolution.reference,
            state=self.resolution.state,
            acl=self.resolution.acl,
            content_type=self.resolution.content_type,
            declared_byte_length=self.resolution.declared_byte_length,
            content_sha256=self.resolution.content_sha256,
            chunks=chunks(),
            evidence_receipt=_issue_synthetic_evidence_receipt(
                self.resolution.acl, self.resolution.reference.target_id
            ),
        )

    def resolve_repository_file(self, reference, *, principal_id, now, max_bytes):
        raise AssertionError("document materialization must not resolve repository content")


def test_collect_bounded_consumes_byte_chunks_and_rejects_overflow() -> None:
    assert collect_bounded([b"abc", b"def"], max_bytes=6) == b"abcdef"
    with pytest.raises(ValueError):
        collect_bounded([b"abc", b"def"], max_bytes=5)
    with pytest.raises(TypeError):
        collect_bounded(["not bytes"], max_bytes=10)  # type: ignore[list-item]
    with pytest.raises(ValueError):
        collect_bounded([], max_bytes=0)


def test_collect_bounded_closes_stream_when_limit_is_exceeded() -> None:
    state = {"closed": False}

    def chunks():
        try:
            yield b"abc"
            yield b"def"
        finally:
            state["closed"] = True

    with pytest.raises(ValueError):
        collect_bounded(chunks(), max_bytes=5)
    assert state["closed"]


def test_collect_bounded_closes_interrupted_stream() -> None:
    state = {"closed": False}

    def chunks():
        try:
            yield b"partial"
            raise OSError("synthetic interruption")
        finally:
            state["closed"] = True

    with pytest.raises(OSError, match="synthetic interruption"):
        collect_bounded(chunks(), max_bytes=100)
    assert state["closed"]


def test_materializer_resolves_once_and_returns_the_consumable_buffer(monkeypatch) -> None:
    reference = DocumentSourceRef(
        tenant_id=uuid4(), project_id=uuid4(), resource_id=uuid4(), version_id=uuid4()
    )
    resolver: SourceResolver = _Resolver(_resolution(reference))
    with pytest.raises(ValueError):
        materialize_document(
            resolver,
            reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=0,
            test_permit=synthetic_test_verification_permit(),
        )
    assert resolver.calls == 0  # type: ignore[attr-defined]
    limited_resolver = _Resolver(_resolution(reference))
    with pytest.raises(ContentLimitError):
        materialize_document(
            limited_resolver,
            reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=5,
            test_permit=synthetic_test_verification_permit(),
        )
    assert not limited_resolver.chunk_consumed
    collected: list[bytes] = []
    verify = source_contracts.verify_document_resolution

    def record_collected(resolution, **kwargs):
        collected.append(resolution.content)
        return verify(resolution, **kwargs)

    monkeypatch.setattr(source_contracts, "verify_document_resolution", record_collected)
    verified = materialize_document(
        resolver,
        reference,
        principal_id=PRINCIPAL,
        now=NOW,
        max_bytes=1024,
        test_permit=synthetic_test_verification_permit(),
    )
    assert verified.content == b"exact content"
    assert verified.content is collected[0]
    downstream_buffers: list[bytes] = []

    def consume_downstream(content: bytes) -> None:
        downstream_buffers.append(content)

    consume_downstream(verified.content)
    assert downstream_buffers[0] is collected[0]
    assert resolver.calls == 1  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("rejection", "error"),
    [
        ("receipt", SourceDeniedError),
        ("acl", SourceDeniedError),
        ("state", SourceStateError),
        ("identity", ContentIntegrityError),
        ("declared_length", ContentLimitError),
        ("declared_mismatch", ContentIntegrityError),
    ],
)
def test_materializer_closes_stream_for_precollection_rejections(rejection, error) -> None:
    reference = DocumentSourceRef(
        tenant_id=uuid4(), project_id=uuid4(), resource_id=uuid4(), version_id=uuid4()
    )
    resolution = _resolution(reference)
    closed = {"value": False}

    class TrackedChunks:
        def __init__(self):
            self.remaining = iter((b"unused",))

        def __iter__(self):
            return self

        def __next__(self):
            return next(self.remaining)

        def close(self):
            closed["value"] = True

    acl = resolution.acl
    state = resolution.state
    stream_reference = reference
    declared_length = resolution.declared_byte_length
    receipt = _issue_synthetic_evidence_receipt(acl, reference.target_id)
    if rejection == "receipt":
        receipt = None
    elif rejection == "acl":
        acl = acl.model_copy(update={"decision": ACLDecision.DENY})
        receipt = _issue_synthetic_evidence_receipt(acl, reference.target_id)
    elif rejection == "state":
        state = SourceAvailability.REVOKED
    elif rejection == "identity":
        stream_reference = DocumentSourceRef(
            tenant_id=uuid4(), project_id=uuid4(), resource_id=uuid4(), version_id=uuid4()
        )
    elif rejection == "declared_length":
        declared_length = 6
    elif rejection == "declared_mismatch":
        declared_length = 5

    stream = DocumentSourceStream(
        reference=stream_reference,
        state=state,
        acl=acl,
        content_type=resolution.content_type,
        declared_byte_length=declared_length,
        content_sha256=resolution.content_sha256,
        chunks=TrackedChunks(),
        evidence_receipt=receipt,
    )

    class Resolver:
        def resolve_document(self, *args, **kwargs):
            return stream

        def resolve_repository_file(self, *args, **kwargs):
            raise AssertionError("repository resolution is not expected")

    with pytest.raises(error):
        materialize_document(
            Resolver(),
            reference,
            principal_id=PRINCIPAL,
            now=NOW,
            max_bytes=5 if rejection == "declared_length" else 1024,
            test_permit=synthetic_test_verification_permit(),
        )
    assert closed["value"]


def test_source_protocol_does_not_make_provider_limits_implicit() -> None:
    assert "max_bytes" in SourceResolver.resolve_document.__annotations__
    assert "max_bytes" in SourceResolver.resolve_repository_file.__annotations__
