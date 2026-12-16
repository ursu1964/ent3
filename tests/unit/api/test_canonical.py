from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from ent3.api.canonical import (
    canonical_json_bytes,
    canonical_submission_bytes,
    canonical_submission_digest,
    submission_digest,
)
from ent3.api.schemas import SubmissionRequest, parse_submission_json
from ent3.security.principals import AuthenticatedPrincipal, PrincipalKind
from ent3.sources.models import (
    ACLValidityEvidence,
    DocumentResolution,
    DocumentSourceRef,
    SourceAvailability,
    SourceDeniedError,
    VerifiedSourceContent,
    _issue_synthetic_evidence_receipt,
    synthetic_test_verification_permit,
    verify_document_resolution,
)

_TENANT = uuid4()
_PROJECT = uuid4()
_RESOURCE = "00000000-0000-0000-0000-000000000001"
_VERSION = "00000000-0000-0000-0000-000000000002"


def _principal(
    issuer: str = "issuer.example", subject: str = "subject/1"
) -> AuthenticatedPrincipal:
    now = datetime.now(UTC)
    return AuthenticatedPrincipal(
        issuer=issuer,
        subject=subject,
        kind=PrincipalKind.HUMAN,
        tenant_id="tenant/1",
        project_ids=frozenset({"project/1"}),
        issued_at=now,
        expires_at=now + timedelta(minutes=5),
        validation_id=uuid4(),
    )


def _request() -> SubmissionRequest:
    return parse_submission_json(
        b'{"schema_version":"1.0","task_type":"document_analysis",'
        b'"input":{"source":{"resource_id":"00000000-0000-0000-0000-000000000001",'
        b'"version_id":"00000000-0000-0000-0000-000000000002"},"question":"q"}}'
    )


def _verified_source(
    principal: AuthenticatedPrincipal,
    *,
    now: datetime | None = None,
    valid_until: datetime | None = None,
) -> VerifiedSourceContent:
    reference = DocumentSourceRef(
        tenant_id=_TENANT,
        project_id=_PROJECT,
        resource_id=_RESOURCE,
        version_id=_VERSION,
    )
    content = b"verified source bytes"
    now = now or datetime.now(UTC)
    acl = ACLValidityEvidence(
        principal_id=principal.principal_id,
        tenant_id=_TENANT,
        project_id=_PROJECT,
        target_id=reference.target_id,
        decision="allow",
        authority="test-source-authority",
        authority_revision="r1",
        checked_at=now - timedelta(seconds=1),
        valid_until=valid_until or now + timedelta(days=1),
    )
    resolution = DocumentResolution(
        reference=reference,
        state=SourceAvailability.AVAILABLE,
        acl=acl,
        content_type="application/octet-stream",
        content_sha256=hashlib.sha256(content).hexdigest(),
        declared_byte_length=len(content),
        content=content,
        evidence_receipt=_issue_synthetic_evidence_receipt(acl, reference.target_id),
    )
    return verify_document_resolution(
        resolution,
        expected=reference,
        principal_id=principal.principal_id,
        now=now,
        max_bytes=1024,
        test_permit=synthetic_test_verification_permit(),
    )


def _canonical(principal: AuthenticatedPrincipal | None = None) -> bytes:
    selected_principal = principal or _principal()
    return canonical_submission_bytes(
        _request(),
        tenant_id=_TENANT,
        project_id=_PROJECT,
        principal=selected_principal,
        verified_sources=[_verified_source(selected_principal)],
        now=datetime.now(UTC),
        test_permit=synthetic_test_verification_permit(),
    )


def test_json_encoding_sorts_object_keys_and_has_stable_bytes() -> None:
    assert canonical_json_bytes({"z": 1, "a": {"y": True}}) == b'{"a":{"y":true},"z":1}'
    assert canonical_json_bytes({"a": 1, "z": 2}) == canonical_json_bytes({"z": 2, "a": 1})


def test_submission_encoding_is_deterministic_and_binds_issuer_and_subject() -> None:
    principal = _principal()
    first = _canonical(principal)
    second = _canonical(principal)
    changed_issuer = _canonical(_principal(issuer="another-issuer.example"))
    changed_subject = _canonical(_principal(subject="subject/2"))
    assert first == second
    assert first != changed_issuer
    assert first != changed_subject
    assert b"issuer.example" in first
    assert b"subject/1" in first


def test_submission_digest_is_fixed_length_and_domain_versioned() -> None:
    canonical = _canonical()
    digest = submission_digest(canonical)
    assert len(digest) == 32
    assert digest == submission_digest(canonical)
    assert digest != canonical[:32]


def test_source_binding_count_scope_and_identity_are_required() -> None:
    principal = _principal()
    with pytest.raises(ValueError, match="one verified content object"):
        canonical_submission_bytes(
            _request(),
            tenant_id=_TENANT,
            project_id=_PROJECT,
            principal=principal,
            verified_sources=[],
            now=datetime.now(UTC),
            test_permit=synthetic_test_verification_permit(),
        )
    verified = _verified_source(principal)
    wrong_reference = DocumentSourceRef(
        tenant_id=_TENANT,
        project_id=_PROJECT,
        resource_id=uuid4(),
        version_id=uuid4(),
    )
    wrong_binding = replace(verified, reference=wrong_reference)
    with pytest.raises(SourceDeniedError, match="exact object"):
        canonical_submission_bytes(
            _request(),
            tenant_id=_TENANT,
            project_id=_PROJECT,
            principal=principal,
            verified_sources=[wrong_binding],
            now=datetime.now(UTC),
            test_permit=synthetic_test_verification_permit(),
        )


def test_source_bytes_acl_scope_and_digest_are_rechecked() -> None:
    principal = _principal()
    verified = _verified_source(principal)
    invalid_digest = replace(verified, content_sha256="0" * 64)
    with pytest.raises(SourceDeniedError, match="exact object"):
        canonical_submission_bytes(
            _request(),
            tenant_id=_TENANT,
            project_id=_PROJECT,
            principal=principal,
            verified_sources=[invalid_digest],
            now=datetime.now(UTC),
            test_permit=synthetic_test_verification_permit(),
        )
    with pytest.raises(SourceDeniedError, match="exact object"):
        canonical_submission_bytes(
            _request(),
            tenant_id=_TENANT,
            project_id=_PROJECT,
            principal=principal,
            verified_sources=[replace(verified, content_type="text/plain")],
            now=datetime.now(UTC),
            test_permit=synthetic_test_verification_permit(),
        )


def test_direct_verified_content_does_not_establish_operational_trust() -> None:
    principal = _principal()
    source = _verified_source(principal)
    fabricated = VerifiedSourceContent(
        reference=source.reference,
        content_type=source.content_type,
        byte_length=source.byte_length,
        content_sha256=source.content_sha256,
        acl=source.acl,
        content=source.content,
    )
    with pytest.raises(SourceDeniedError, match="exact object"):
        canonical_submission_bytes(
            _request(),
            tenant_id=_TENANT,
            project_id=_PROJECT,
            principal=principal,
            verified_sources=[fabricated],
            now=datetime.now(UTC),
        )
    copied = replace(source)
    with pytest.raises(SourceDeniedError, match="exact object"):
        canonical_submission_bytes(
            _request(),
            tenant_id=_TENANT,
            project_id=_PROJECT,
            principal=principal,
            verified_sources=[copied],
            now=datetime.now(UTC),
            test_permit=synthetic_test_verification_permit(),
        )


def test_canonicalization_rejects_acl_evidence_expired_at_evaluation_time() -> None:
    principal = _principal()
    verified_at = datetime.now(UTC)
    valid_until = verified_at + timedelta(seconds=1)
    source = _verified_source(principal, now=verified_at, valid_until=valid_until)
    with pytest.raises(ValueError, match="not valid at canonicalization time"):
        canonical_submission_bytes(
            _request(),
            tenant_id=_TENANT,
            project_id=_PROJECT,
            principal=principal,
            verified_sources=[source],
            now=valid_until + timedelta(seconds=1),
            test_permit=synthetic_test_verification_permit(),
        )


def test_canonical_json_rejects_non_json_values_and_nonfinite_numbers() -> None:
    with pytest.raises(ValueError):
        canonical_json_bytes({"value": float("nan")})
    with pytest.raises(ValueError):
        canonical_json_bytes({"value": object()})
    with pytest.raises(ValueError) as error:
        canonical_json_bytes({1: "numeric", "1": "string"})
    assert str(error.value) == "value cannot be encoded as canonical JSON"
    assert isinstance(error.value.__cause__, ValueError)
    assert str(error.value.__cause__) == "canonical JSON object keys must be strings"


def test_submission_digest_matches_independent_known_answer_vector() -> None:
    canonical = (
        b'{"api_version":1,"digest_version":1,"input":{"question":"fixed"},'
        b'"operation_id":"task.submit","schema_version":"1.0",'
        b'"scope":{"project_id":"p","tenant_id":"t"},'
        b'"source_content_sha256":["' + b"a" * 64 + b'"],'
        b'"task_type":"document_analysis"}'
    )
    assert submission_digest(canonical).hex() == (
        "be03b0794913d39b048dee6229d5dcce4ba7bc3dc55897a255c9d0218717d5e3"
    )


def test_complete_submission_encoding_matches_independent_known_answer_vector() -> None:
    tenant_id = UUID("00000000-0000-0000-0000-000000000001")
    project_id = UUID("00000000-0000-0000-0000-000000000002")
    principal = _principal(issuer="https://issuer.example", subject="user:42")
    reference = DocumentSourceRef(
        tenant_id=tenant_id,
        project_id=project_id,
        resource_id=_RESOURCE,
        version_id=_VERSION,
    )
    content = b"verified source bytes"
    now = datetime.now(UTC)
    acl = ACLValidityEvidence(
        principal_id=principal.principal_id,
        tenant_id=tenant_id,
        project_id=project_id,
        target_id=reference.target_id,
        decision="allow",
        authority="test-source-authority",
        authority_revision="known-r1",
        checked_at=now - timedelta(seconds=1),
        valid_until=now + timedelta(minutes=1),
    )
    source = verify_document_resolution(
        DocumentResolution(
            reference=reference,
            state=SourceAvailability.AVAILABLE,
            acl=acl,
            content_type="application/octet-stream",
            declared_byte_length=len(content),
            content_sha256=hashlib.sha256(content).hexdigest(),
            content=content,
            evidence_receipt=_issue_synthetic_evidence_receipt(acl, reference.target_id),
        ),
        expected=reference,
        principal_id=principal.principal_id,
        now=now,
        max_bytes=1024,
        test_permit=synthetic_test_verification_permit(),
    )
    expected = (
        b'{"api_version":1,"digest_version":1,"input":{"question":"q","source":'
        b'{"resource_id":"00000000-0000-0000-0000-000000000001",'
        b'"version_id":"00000000-0000-0000-0000-000000000002"}},'
        b'"operation_id":"task.submit","schema_version":"1.0","scope":'
        b'{"principal_issuer":"https://issuer.example","principal_subject":"user:42",'
        b'"project_id":"00000000-0000-0000-0000-000000000002",'
        b'"tenant_id":"00000000-0000-0000-0000-000000000001"},'
        b'"source_content_sha256":["3c4e8ae60ebb67b2caa0b9773e647e70ddd6ed553600ca3157941af4744d26d9"],'
        b'"task_type":"document_analysis"}'
    )
    actual = canonical_submission_bytes(
        _request(),
        tenant_id=tenant_id,
        project_id=project_id,
        principal=principal,
        verified_sources=[source],
        now=now,
        test_permit=synthetic_test_verification_permit(),
    )
    assert actual == expected
    assert (
        canonical_submission_digest(
            _request(),
            tenant_id=tenant_id,
            project_id=project_id,
            principal=principal,
            verified_sources=[source],
            now=now,
            test_permit=synthetic_test_verification_permit(),
        ).hex()
        == "b463f96c56852cfc1cac670445b7fdb31fb556a54d0f3eb2f362f0e85c66a4b7"
    )
