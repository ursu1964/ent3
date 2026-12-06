from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ent3.security.exceptions import IdentityValidationError
from ent3.security.identity_evidence import (
    SignedIdentityEvidence,
    canonical_identity_json,
    require_runtime_identity_trust,
    verify_signed_identity_evidence,
)
from ent3.security.principals import PrincipalKind

NOW = datetime(2026, 12, 5, 12, tzinfo=UTC)


class SyntheticIdentityTrust:
    test_only = True

    def __init__(self, key: Ed25519PrivateKey, *, revoked: bool = False) -> None:
        self.key = key
        self.revoked = revoked

    def public_key(self, issuer: str, key_id: str):
        if (issuer, key_id) != ("issuer.test", "ephemeral-key"):
            return None
        return self.key.public_key()

    def is_revoked(self, evidence_id, principal_id: str) -> bool:
        del evidence_id, principal_id
        return self.revoked


def signed_evidence(
    key: Ed25519PrivateKey,
    *,
    issued_at: datetime = NOW - timedelta(seconds=1),
    expires_at: datetime = NOW + timedelta(minutes=2),
    audience: str = "ent3-recovery-test",
) -> bytes:
    unsigned = SignedIdentityEvidence.model_validate(
        {
            "format_version": 1,
            "evidence_id": uuid4(),
            "issuer": "issuer.test",
            "subject": "principal-42",
            "kind": PrincipalKind.HUMAN,
            "audiences": (audience,),
            "tenant_id": "tenant-7",
            "project_ids": frozenset({"project-3"}),
            "identity_revision": 9,
            "key_id": "ephemeral-key",
            "issued_at": issued_at,
            "not_before": issued_at,
            "expires_at": expires_at,
            "signature": "A" * 86,
        }
    )
    signature = base64.urlsafe_b64encode(key.sign(unsigned.signed_payload())).rstrip(b"=").decode()
    return unsigned.model_copy(update={"signature": signature}).canonical_bytes()


def test_signed_identity_evidence_verifies_across_serialization_boundary() -> None:
    key = Ed25519PrivateKey.generate()
    trust = SyntheticIdentityTrust(key)
    raw = signed_evidence(key)
    # A separate verifier receives only canonical bytes and its pinned public key.
    verifier_process_trust = SyntheticIdentityTrust(key)
    result = verify_signed_identity_evidence(
        raw,
        verifier_process_trust,
        expected_audience="ent3-recovery-test",
        now=NOW,
    )
    assert result.principal_id == "issuer.test::principal-42"
    assert result.identity_revision == 9
    assert result.evidence_digest
    assert trust.public_key(result.issuer, result.key_id) is not None


def test_identity_verification_rejects_tampering_expiry_audience_and_revocation() -> None:
    key = Ed25519PrivateKey.generate()
    trust = SyntheticIdentityTrust(key)
    valid = signed_evidence(key)
    tampered_claims = SignedIdentityEvidence.model_validate_json(valid).model_dump(mode="json")
    tampered_claims["subject"] = "attacker"
    with pytest.raises(IdentityValidationError, match="bad_signature"):
        verify_signed_identity_evidence(
            canonical_identity_json(tampered_claims),
            trust,
            expected_audience="ent3-recovery-test",
            now=NOW,
        )

    with pytest.raises(IdentityValidationError, match="expired"):
        verify_signed_identity_evidence(
            signed_evidence(key, expires_at=NOW),
            trust,
            expected_audience="ent3-recovery-test",
            now=NOW,
        )
    with pytest.raises(IdentityValidationError, match="wrong_audience"):
        verify_signed_identity_evidence(
            signed_evidence(key, audience="another-service"),
            trust,
            expected_audience="ent3-recovery-test",
            now=NOW,
        )
    with pytest.raises(IdentityValidationError, match="revoked"):
        verify_signed_identity_evidence(
            valid,
            SyntheticIdentityTrust(key, revoked=True),
            expected_audience="ent3-recovery-test",
            now=NOW,
        )


def test_caller_asserted_principal_id_is_rejected() -> None:
    key = Ed25519PrivateKey.generate()
    evidence = SignedIdentityEvidence.model_validate_json(signed_evidence(key))
    fields = evidence.model_dump(mode="json")
    fields["principal_id"] = "attacker::claimed"
    with pytest.raises(IdentityValidationError, match="malformed"):
        verify_signed_identity_evidence(
            canonical_identity_json(fields),
            SyntheticIdentityTrust(key),
            expected_audience="ent3-recovery-test",
            now=NOW,
        )


def test_test_identity_trust_cannot_be_selected_for_runtime() -> None:
    with pytest.raises(PermissionError, match="test-only"):
        require_runtime_identity_trust(SyntheticIdentityTrust(Ed25519PrivateKey.generate()))
