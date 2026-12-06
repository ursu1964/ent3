from __future__ import annotations

import base64
import hashlib
import os
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ent3.persistence.generation_anchor import AdvanceRequest, AnchorHead, GenerationAnchor
from ent3.persistence.recovery import RecoveryTransition
from ent3.persistence.recovery_authority import (
    AuthoritySocketRequest,
    LocalAnchorBackend,
    OwnerAuthorizationEvidence,
    RecoveryAuthority,
    RecoveryAuthorityError,
    RecoveryDocument,
    TransitionProposal,
    UnixRecoveryAuthorityServer,
    require_runtime_authority,
    send_recovery_authority_request,
)

NOW = datetime(2026, 12, 5, 12, tzinfo=UTC)
EPOCH = UUID("00000000-0000-0000-0000-000000000101")
NEW_EPOCH = UUID("00000000-0000-0000-0000-000000000202")


class SyntheticOwnerAuthorization:
    test_only = True

    def __init__(self, *, allow: bool = True) -> None:
        self.allow = allow
        self.key_id = "ephemeral-owner-key"
        self.private_key = Ed25519PrivateKey.generate()

    def authorize(
        self,
        proposal: TransitionProposal,
        request_digest: str,
        *,
        current_epoch: UUID | None,
        current_generation: int,
        recovery_evidence_digest: str,
        evidence: OwnerAuthorizationEvidence | None,
    ) -> OwnerAuthorizationEvidence | None:
        del evidence
        if not self.allow:
            return None
        unsigned = OwnerAuthorizationEvidence(
            authorization_ref=f"test-auth-{proposal.transition_id}",
            transition_id=proposal.transition_id,
            transition=proposal.transition,
            current_epoch=current_epoch,
            current_generation=current_generation,
            recovery_evidence_digest=recovery_evidence_digest,
            request_digest=request_digest,
            actor_id=proposal.actor_id,
            authorized_at=NOW,
            expires_at=NOW + timedelta(minutes=5),
            key_id=self.key_id,
            signature="A" * 86,
        )
        signature = base64.urlsafe_b64encode(self.private_key.sign(unsigned.signed_payload()))
        return unsigned.model_copy(update={"signature": signature.rstrip(b"=").decode()})


class SyntheticDatabase:
    def __init__(self, epoch: UUID) -> None:
        self.epoch = epoch

    def current_epoch(self) -> UUID:
        return self.epoch

    def reconcile_epoch(
        self, *, expected_epoch: UUID, target_epoch: UUID, authorization_ref: str
    ) -> bool:
        del authorization_ref
        if self.epoch != expected_epoch:
            return False
        self.epoch = target_epoch
        return True


class SyntheticAnchorBackend(LocalAnchorBackend):
    def __init__(self, anchor: GenerationAnchor) -> None:
        super().__init__(anchor)
        self.reported_generation: int | None = None

    def head(self) -> AnchorHead:
        head = self.anchor.head()
        if self.reported_generation is None:
            return head
        return head.model_copy(update={"generation": self.reported_generation})


def build_authority(
    tmp_path: Path,
    *,
    owner: SyntheticOwnerAuthorization | None = None,
    database: SyntheticDatabase | None = None,
    anchor: SyntheticAnchorBackend | None = None,
    now: datetime = NOW,
) -> RecoveryAuthority:
    tmp_path.mkdir(parents=True, exist_ok=True)
    ledger_path = tmp_path / "ledger"
    ledger_path.mkdir(exist_ok=True)
    state_path = tmp_path / "state"
    state_path.mkdir(exist_ok=True)
    backend = anchor or SyntheticAnchorBackend(GenerationAnchor(ledger_path, "dev-recovery"))
    owner_authorization = owner or SyntheticOwnerAuthorization()
    key = Ed25519PrivateKey.generate()
    return RecoveryAuthority(
        authority_id="dev-recovery",
        key_id="ephemeral-test-key",
        state_path=state_path / "state.json",
        private_key=key,
        public_key=key.public_key(),
        anchor=backend,
        owner_authorization=owner_authorization,
        owner_public_keys={
            owner_authorization.key_id: owner_authorization.private_key.public_key()
        },
        database=database or SyntheticDatabase(EPOCH),
        max_state_lifetime=timedelta(minutes=30),
        clock=lambda: now,
    )


def proposal(
    transition: RecoveryTransition, *, epoch: UUID = EPOCH, previous: UUID | None = None
) -> TransitionProposal:
    return TransitionProposal(
        transition_id=uuid4(),
        transition=transition,
        epoch_id=epoch,
        previous_epoch_id=previous,
        actor_id="test-owner",
        backup_id="backup-test",
        lifetime_seconds=600,
    )


def make_active(authority: RecoveryAuthority) -> None:
    authority.transition(proposal(RecoveryTransition.PREPARE))
    authority.transition(proposal(RecoveryTransition.ACTIVATE))


def test_ed25519_state_lifecycle_and_restart_validation(tmp_path: Path) -> None:
    authority = build_authority(tmp_path)
    prepared = authority.transition(proposal(RecoveryTransition.PREPARE))
    assert not prepared.active
    active = authority.transition(proposal(RecoveryTransition.ACTIVATE))
    assert active.active
    assert authority.validate_current_state().epoch_id == EPOCH
    with pytest.raises(PermissionError, match="test-only"):
        require_runtime_authority(authority)

    restarted = build_authority_with_key(tmp_path, authority)
    assert restarted.validate_current_state().generation == active.generation


def build_authority_with_key(tmp_path: Path, prior: RecoveryAuthority) -> RecoveryAuthority:
    return RecoveryAuthority(
        authority_id=prior.authority_id,
        key_id=prior.key_id,
        state_path=prior.state_path,
        private_key=prior.private_key,
        public_key=prior.public_key,
        anchor=prior.anchor,
        owner_authorization=prior.owner_authorization,
        owner_public_keys={
            prior.owner_authorization.key_id: prior.owner_authorization.private_key.public_key()
        },
        database=prior.database,
        max_state_lifetime=prior.max_state_lifetime,
        clock=prior._clock,
    )


def test_owner_denial_and_unauthorized_transition_do_not_advance_anchor(tmp_path: Path) -> None:
    denied = build_authority(tmp_path, owner=SyntheticOwnerAuthorization(allow=False))
    with pytest.raises(RecoveryAuthorityError, match="owner authorization denied"):
        denied.transition(proposal(RecoveryTransition.PREPARE))
    assert denied.anchor.head().generation == 0

    with pytest.raises(RecoveryAuthorityError, match="requires an existing"):
        build_authority(tmp_path / "new").transition(proposal(RecoveryTransition.ACTIVATE))


def test_transition_requires_valid_owner_signature_bound_to_exact_proposal(tmp_path: Path) -> None:
    class ForgedOwnerAuthorization(SyntheticOwnerAuthorization):
        def authorize(
            self,
            transition: TransitionProposal,
            request_digest: str,
            **kwargs: object,
        ) -> OwnerAuthorizationEvidence | None:
            evidence = super().authorize(transition, request_digest, **kwargs)  # type: ignore[arg-type]
            if evidence is None:
                return None
            return evidence.model_copy(update={"signature": "B" * 86})

    authority = build_authority(tmp_path, owner=ForgedOwnerAuthorization())
    with pytest.raises(RecoveryAuthorityError, match="signature is invalid"):
        authority.transition(proposal(RecoveryTransition.PREPARE))
    assert authority.anchor.head().generation == 0


def test_authority_socket_rejects_transition_from_validation_only_peer(tmp_path: Path) -> None:
    authority = build_authority(tmp_path)
    socket_path = tmp_path / "authority.sock"
    server = UnixRecoveryAuthorityServer(
        socket_path,
        authority,
        validation_uids={os.getuid()},
        transition_uids={os.getuid() + 1},
    )
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        reply = send_recovery_authority_request(
            socket_path,
            AuthoritySocketRequest(
                operation="transition",
                proposal=proposal(RecoveryTransition.PREPARE),
            ),
        )
        assert not reply.ok
        assert reply.error == "PermissionError"
        assert authority.anchor.head().generation == 0
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def test_expired_state_fails_closed(tmp_path: Path) -> None:
    authority = build_authority(tmp_path)
    make_active(authority)
    expired = build_authority_with_key(tmp_path, authority)
    expired._clock = lambda: NOW + timedelta(hours=1)
    with pytest.raises(RecoveryAuthorityError, match="expired"):
        expired.validate_current_state()


def test_missing_anchor_state_fails_closed(tmp_path: Path) -> None:
    authority = build_authority(tmp_path)
    with pytest.raises(RecoveryAuthorityError, match="no anchored"):
        authority.validate_current_state()


def test_generation_mismatch_fails_closed(tmp_path: Path) -> None:
    authority = build_authority(tmp_path)
    make_active(authority)
    backend = authority.anchor
    assert isinstance(backend, SyntheticAnchorBackend)
    backend.reported_generation = 3
    with pytest.raises(RecoveryAuthorityError, match="anchor head record is unavailable"):
        authority.validate_current_state()


def test_stale_epoch_and_lower_anchor_generation_fail_closed(tmp_path: Path) -> None:
    database = SyntheticDatabase(EPOCH)
    authority = build_authority(tmp_path, database=database)
    make_active(authority)
    database.epoch = NEW_EPOCH
    with pytest.raises(RecoveryAuthorityError, match="database epoch does not match"):
        authority.validate_current_state()

    database.epoch = EPOCH
    backend = authority.anchor
    assert isinstance(backend, SyntheticAnchorBackend)
    backend.reported_generation = 1
    with pytest.raises(RecoveryAuthorityError, match="anchor head record is unavailable"):
        authority.validate_current_state()


def test_invalid_ed25519_signature_fails_closed(tmp_path: Path) -> None:
    authority = build_authority(tmp_path)
    make_active(authority)
    backend = authority.anchor
    assert isinstance(backend, SyntheticAnchorBackend)
    prior = backend.latest_record()
    assert prior is not None
    encoded = base64.urlsafe_b64decode(prior.signed_state + "=" * (-len(prior.signed_state) % 4))
    document = RecoveryDocument.model_validate_json(encoded)
    tampered = document.model_copy(
        update={
            "signature": "B" * 86,
            "generation": 3,
            "active": False,
            "transition": RecoveryTransition.DEACTIVATE,
        }
    )
    signed_bytes = tampered.encoded()
    text = base64.urlsafe_b64encode(signed_bytes).rstrip(b"=").decode()
    backend.anchor.compare_and_advance(
        AdvanceRequest(
            operation="advance",
            authority_id="dev-recovery",
            expected_generation=2,
            generation=3,
            request_id=uuid4(),
            state_digest=hashlib.sha256(signed_bytes).hexdigest(),
            signed_state=text,
            transition="deactivate",
            actor_id="test-owner",
            occurred_at=NOW,
        )
    )
    with pytest.raises(RecoveryAuthorityError, match="signature is invalid"):
        authority.validate_current_state()


def test_database_epoch_reconciliation_requires_inactive_anchored_rotation(tmp_path: Path) -> None:
    db = SyntheticDatabase(EPOCH)
    authority = build_authority(tmp_path, database=db)
    authority.transition(proposal(RecoveryTransition.PREPARE))
    rotated = authority.transition(
        proposal(RecoveryTransition.ROTATE_EPOCH, epoch=NEW_EPOCH, previous=EPOCH)
    )
    assert rotated.transition is RecoveryTransition.ROTATE_EPOCH
    assert authority.reconcile_database_epoch() == NEW_EPOCH
    assert db.current_epoch() == NEW_EPOCH


def test_controlled_restore_deactivates_rotates_reconciles_then_reactivates(
    tmp_path: Path,
) -> None:
    db = SyntheticDatabase(EPOCH)
    authority = build_authority(tmp_path, database=db)
    authority.transition(proposal(RecoveryTransition.PREPARE))
    authority.transition(proposal(RecoveryTransition.ACTIVATE))
    authority.transition(proposal(RecoveryTransition.DEACTIVATE))
    rotation = authority.transition(
        proposal(RecoveryTransition.ROTATE_EPOCH, epoch=NEW_EPOCH, previous=EPOCH)
    )
    assert not rotation.active
    assert rotation.generation == 4
    assert db.current_epoch() == EPOCH
    assert authority.reconcile_database_epoch() == NEW_EPOCH

    activated = authority.transition(
        proposal(RecoveryTransition.ACTIVATE, epoch=NEW_EPOCH, previous=EPOCH)
    )
    assert activated.active
    assert activated.generation == 5
    assert authority.validate_current_state().epoch_id == NEW_EPOCH


def test_active_epoch_cannot_rotate_without_prior_deactivation(tmp_path: Path) -> None:
    authority = build_authority(tmp_path)
    make_active(authority)
    with pytest.raises(RecoveryAuthorityError, match="requires inactive state"):
        authority.transition(
            proposal(RecoveryTransition.ROTATE_EPOCH, epoch=NEW_EPOCH, previous=EPOCH)
        )
    assert authority.anchor.head().generation == 2
