"""Deterministic, versioned request canonicalization and submission digests."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from ent3.api.schemas import (
    DocumentAnalysisInput,
    ReasoningInput,
    SourceCodeAnalysisInput,
    StructuredExtractionInput,
    SubmissionRequest,
    SummarizationInput,
)
from ent3.security.principals import AuthenticatedPrincipal
from ent3.sources.models import (
    DocumentSourceRef,
    RepositoryFileRef,
    SyntheticTestVerificationPermit,
    VerifiedSourceContent,
    _require_evidence_receipt,
    _require_verified_content,
)

REQUEST_DIGEST_VERSION = 1
SUBMISSION_OPERATION_ID = "task.submit"
API_VERSION = 1
_DIGEST_DOMAIN = b"ENT3\x00T04\x00SUBMISSION-DIGEST\x00"


def _json_value(value: object) -> object:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("canonical JSON object keys must be strings")
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise TypeError("unsupported canonical JSON input type")


def canonical_json_bytes(value: object) -> bytes:
    """Encode a validated JSON-compatible value deterministically as UTF-8."""
    try:
        encoded = json.dumps(
            _json_value(value),
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise ValueError("value cannot be encoded as canonical JSON") from exc
    return encoded


def _expected_source_keys(request: SubmissionRequest) -> list[tuple[str, ...]]:
    task_input = request.input
    if isinstance(
        task_input,
        (DocumentAnalysisInput, SummarizationInput, StructuredExtractionInput),
    ):
        return [("document", str(task_input.source.resource_id), str(task_input.source.version_id))]
    if isinstance(task_input, ReasoningInput):
        return [
            ("document", str(source.resource_id), str(source.version_id))
            for source in task_input.sources
        ]
    if isinstance(task_input, SourceCodeAnalysisInput):
        return [
            ("repository", str(task_input.repository_id), task_input.revision, path)
            for path in task_input.paths
        ]
    raise ValueError("unsupported task input")


def _verified_source_digests(
    request: SubmissionRequest,
    *,
    tenant_id: UUID,
    project_id: UUID,
    principal: AuthenticatedPrincipal,
    sources: Sequence[VerifiedSourceContent],
    now: datetime,
    test_permit: SyntheticTestVerificationPermit | None,
) -> list[str]:
    expected = _expected_source_keys(request)
    if len(sources) != len(expected):
        raise ValueError("one verified content object is required per source binding")
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("canonicalization evaluation time must be timezone-aware")
    principal_id = principal.principal_id
    digests: list[str] = []
    for key, source in zip(expected, sources, strict=True):
        reference = source.reference
        _require_verified_content(source)
        _require_evidence_receipt(
            receipt=source.evidence_receipt,
            acl=source.acl,
            target_id=reference.target_id,
            test_permit=test_permit,
        )
        if source.acl.principal_id != principal_id:
            raise ValueError("verified ACL evidence belongs to another principal")
        if source.acl.tenant_id != tenant_id or source.acl.project_id != project_id:
            raise ValueError("verified ACL evidence belongs to another scope")
        if isinstance(reference, DocumentSourceRef):
            if (
                key[0] != "document"
                or str(reference.resource_id) != key[1]
                or str(reference.version_id) != key[2]
                or reference.tenant_id != tenant_id
                or reference.project_id != project_id
            ):
                raise ValueError("verified document does not match the request binding and scope")
        elif isinstance(reference, RepositoryFileRef):
            repository = reference.repository
            if (
                key[0] != "repository"
                or str(repository.repository_id) != key[1]
                or repository.commit.hex != key[2]
                or reference.path != key[3]
                or repository.tenant_id != tenant_id
                or repository.project_id != project_id
            ):
                raise ValueError(
                    "verified repository file does not match the request binding and scope"
                )
        else:
            raise ValueError("unsupported verified source binding")
        if source.acl.target_id != reference.target_id:
            raise ValueError("verified ACL evidence does not match the source binding")
        if not source.acl.is_valid_for(
            principal_id=principal_id,
            tenant_id=tenant_id,
            project_id=project_id,
            target_id=reference.target_id,
            at=now,
        ):
            raise ValueError("verified ACL evidence is not valid at canonicalization time")
        if source.byte_length != len(source.content):
            raise ValueError("verified source byte length does not match its content")
        digest = source.content_sha256
        if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise ValueError("source digest must be lowercase SHA-256 hex")
        if hashlib.sha256(source.content).hexdigest() != digest:
            raise ValueError("verified source digest does not match its content")
        digests.append(digest)
    return digests


def canonical_submission_bytes(
    request: SubmissionRequest,
    *,
    tenant_id: UUID,
    project_id: UUID,
    principal: AuthenticatedPrincipal,
    verified_sources: Sequence[VerifiedSourceContent],
    now: datetime,
    test_permit: SyntheticTestVerificationPermit | None = None,
) -> bytes:
    """Canonicalize the request with its exact, already verified source buffers.

    Sources must be in request order; for repository analysis, there is one object per ordered path.
    This function checks identity/scope binding but performs no authorization or source resolution.
    """
    source_digests = _verified_source_digests(
        request,
        tenant_id=tenant_id,
        project_id=project_id,
        principal=principal,
        sources=verified_sources,
        now=now,
        test_permit=test_permit,
    )
    issuer = str(principal.issuer)
    subject = str(principal.subject)
    if not issuer or not subject:
        raise ValueError("issuer-qualified principal identity is required")
    try:
        issuer.encode("utf-8", errors="strict")
        subject.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise ValueError("principal identity must be canonical UTF-8") from exc

    document = {
        "digest_version": REQUEST_DIGEST_VERSION,
        "operation_id": SUBMISSION_OPERATION_ID,
        "api_version": API_VERSION,
        "schema_version": request.schema_version,
        "scope": {
            "tenant_id": str(tenant_id),
            "project_id": str(project_id),
            "principal_issuer": issuer,
            "principal_subject": subject,
        },
        "task_type": request.task_type,
        "input": request.input.model_dump(mode="json"),
        "source_content_sha256": source_digests,
    }
    return canonical_json_bytes(document)


def submission_digest(canonical_request: bytes) -> bytes:
    """Return the versioned SHA-256 request digest; key/credential material is not accepted."""
    if not isinstance(canonical_request, bytes):
        raise TypeError("canonical request must be bytes")
    if len(canonical_request) > 65_536:
        raise ValueError("canonical request exceeds 65,536 bytes")
    message = _DIGEST_DOMAIN + REQUEST_DIGEST_VERSION.to_bytes(2, "big") + canonical_request
    return hashlib.sha256(message).digest()


def canonical_submission_digest(
    request: SubmissionRequest,
    *,
    tenant_id: UUID,
    project_id: UUID,
    principal: AuthenticatedPrincipal,
    verified_sources: Sequence[VerifiedSourceContent],
    now: datetime,
    test_permit: SyntheticTestVerificationPermit | None = None,
) -> bytes:
    canonical = canonical_submission_bytes(
        request,
        tenant_id=tenant_id,
        project_id=project_id,
        principal=principal,
        verified_sources=verified_sources,
        now=now,
        test_permit=test_permit,
    )
    return submission_digest(canonical)
