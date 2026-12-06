from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ent3.persistence.owner_authorization import SignedOwnerAuthorization
from ent3.persistence.recovery import RecoveryTransition
from ent3.persistence.recovery_authority import (
    OwnerAuthorizationChallenge,
    OwnerAuthorizationEvidence,
    RecoveryAuthorityError,
    TransitionProposal,
)


def build_signed_request(
    *,
    private_key: Ed25519PrivateKey,
    key_id: str,
    transition: RecoveryTransition = RecoveryTransition.DEACTIVATE,
    generation: int = 3,
    issued_at: datetime | None = None,
) -> tuple[OwnerAuthorizationChallenge, OwnerAuthorizationEvidence]:
    now = issued_at or datetime.now(UTC)
    proposal = TransitionProposal(
        transition_id=uuid4(),
        transition=transition,
        epoch_id=uuid4(),
        previous_epoch_id=uuid4(),
        actor_id="recovery-owner:fixture",
        backup_id="synthetic-backup:fixture",
        lifetime_seconds=600,
    )
    challenge = OwnerAuthorizationChallenge(
        proposal=proposal,
        current_epoch=uuid4(),
        current_generation=generation,
        recovery_evidence_digest="a" * 64,
        issued_at=now,
        expires_at=now + timedelta(minutes=2),
        key_id=key_id,
    )
    signature = base64.urlsafe_b64encode(private_key.sign(challenge.signed_payload()))
    evidence = OwnerAuthorizationEvidence.from_challenge(
        challenge, signature.rstrip(b"=").decode("ascii")
    )
    return challenge, evidence


def authorize(
    adapter: SignedOwnerAuthorization,
    challenge: OwnerAuthorizationChallenge,
    evidence: OwnerAuthorizationEvidence,
) -> OwnerAuthorizationEvidence | None:
    return adapter.authorize(
        challenge.proposal,
        challenge.proposal.request_digest(),
        current_epoch=challenge.current_epoch,
        current_generation=challenge.current_generation,
        recovery_evidence_digest=challenge.recovery_evidence_digest,
        evidence=evidence,
    )


def test_signed_owner_authorization_is_exact_and_persistently_single_use(tmp_path: Path) -> None:
    replay_ledger = tmp_path / "used"
    replay_ledger.mkdir(mode=0o700)
    key = Ed25519PrivateKey.generate()
    adapter = SignedOwnerAuthorization(
        {"owner-key-1": key.public_key()}, default_key_id="owner-key-1", replay_ledger=replay_ledger
    )
    challenge, evidence = build_signed_request(private_key=key, key_id="owner-key-1")

    assert authorize(adapter, challenge, evidence) == evidence
    with pytest.raises(RecoveryAuthorityError, match="already used"):
        authorize(adapter, challenge, evidence)

    restarted_adapter = SignedOwnerAuthorization(
        {"owner-key-1": key.public_key()}, default_key_id="owner-key-1", replay_ledger=replay_ledger
    )
    with pytest.raises(RecoveryAuthorityError, match="already used"):
        authorize(restarted_adapter, challenge, evidence)
    assert (replay_ledger / f"{challenge.proposal.transition_id}.used").is_file()


@pytest.mark.parametrize("mutation", ["actor", "generation", "operation", "evidence", "expiry"])
def test_signed_owner_authorization_rejects_mismatched_or_expired_claims(
    tmp_path: Path, mutation: str
) -> None:
    replay_ledger = tmp_path / "used"
    replay_ledger.mkdir(mode=0o700)
    key = Ed25519PrivateKey.generate()
    adapter = SignedOwnerAuthorization(
        {"owner-key-1": key.public_key()}, default_key_id="owner-key-1", replay_ledger=replay_ledger
    )
    challenge, evidence = build_signed_request(private_key=key, key_id="owner-key-1")
    changes: dict[str, object] = {
        "actor": evidence.model_copy(update={"actor_id": "other-owner"}),
        "generation": evidence.model_copy(
            update={"current_generation": evidence.current_generation + 1}
        ),
        "operation": evidence.model_copy(update={"transition": RecoveryTransition.ACTIVATE}),
        "evidence": evidence.model_copy(update={"recovery_evidence_digest": "b" * 64}),
        "expiry": evidence.model_copy(
            update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)}
        ),
    }
    with pytest.raises(RecoveryAuthorityError):
        authorize(adapter, challenge, changes[mutation])  # type: ignore[arg-type]
    assert not list(replay_ledger.iterdir())


def test_forged_and_untrusted_owner_signatures_are_rejected(tmp_path: Path) -> None:
    replay_ledger = tmp_path / "used"
    replay_ledger.mkdir(mode=0o700)
    trusted = Ed25519PrivateKey.generate()
    forged = Ed25519PrivateKey.generate()
    adapter = SignedOwnerAuthorization(
        {"owner-key-1": trusted.public_key()},
        default_key_id="owner-key-1",
        replay_ledger=replay_ledger,
    )
    challenge, _evidence = build_signed_request(private_key=trusted, key_id="owner-key-1")
    bad_signature = base64.urlsafe_b64encode(forged.sign(challenge.signed_payload()))
    forged_evidence = OwnerAuthorizationEvidence.from_challenge(
        challenge, bad_signature.rstrip(b"=").decode("ascii")
    )
    with pytest.raises(RecoveryAuthorityError, match="signature is invalid"):
        authorize(adapter, challenge, forged_evidence)
    assert not list(replay_ledger.iterdir())
