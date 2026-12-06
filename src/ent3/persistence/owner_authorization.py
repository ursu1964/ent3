"""Owner-signed, one-operation recovery authorization and local administrative CLI."""

from __future__ import annotations

import base64
import os
import stat
import sys
import threading
import tomllib
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError

from ent3.persistence.recovery_authority import (
    AuthoritySocketReply,
    AuthoritySocketRequest,
    OwnerAuthorizationChallenge,
    OwnerAuthorizationEvidence,
    OwnerTransitionIntent,
    RecoveryAuthorityError,
    TransitionProposal,
    send_recovery_authority_request,
)

KeyIdentifier = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class SignedOwnerAuthorization:
    """Verify owner signatures against a pinned keyring; no implicit approval exists."""

    test_only = False

    def __init__(
        self,
        owner_public_keys: dict[str, Ed25519PublicKey],
        *,
        default_key_id: str,
        replay_ledger: Path,
    ) -> None:
        if not owner_public_keys:
            raise ValueError("at least one pinned owner public key is required")
        if default_key_id not in owner_public_keys:
            raise ValueError("default owner key must be pinned")
        self._keys = dict(owner_public_keys)
        self.default_key_id = default_key_id
        if replay_ledger.is_symlink() or not replay_ledger.is_dir():
            raise ValueError("owner authorization replay ledger must be a pre-existing directory")
        metadata = replay_ledger.stat()
        if metadata.st_uid != os.geteuid() or stat.S_IMODE(metadata.st_mode) & 0o077:
            raise ValueError("owner authorization replay ledger permissions are unsafe")
        self._replay_ledger = replay_ledger
        self._replay_lock = threading.Lock()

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
        if evidence is None:
            return None
        now = datetime.now(UTC)
        if (
            evidence.transition_id != proposal.transition_id
            or evidence.transition is not proposal.transition
            or evidence.current_epoch != current_epoch
            or evidence.current_generation != current_generation
            or evidence.actor_id != proposal.actor_id
            or evidence.request_digest != request_digest
            or evidence.recovery_evidence_digest != recovery_evidence_digest
            or evidence.key_id != self.default_key_id
            or evidence.authorization_ref != f"owner-auth:{proposal.transition_id}"
            or evidence.authorized_at > now
            or evidence.expires_at <= now
            or evidence.expires_at <= evidence.authorized_at
            or evidence.expires_at - evidence.authorized_at > timedelta(minutes=2)
        ):
            raise RecoveryAuthorityError("owner authorization is expired or mismatched")
        key = self._keys.get(evidence.key_id)
        if key is None:
            raise RecoveryAuthorityError("owner authorization key is not trusted")
        try:
            signature = base64.urlsafe_b64decode(
                evidence.signature + "=" * (-len(evidence.signature) % 4)
            )
            key.verify(signature, evidence.signed_payload())
        except (ValueError, InvalidSignature) as exc:
            raise RecoveryAuthorityError("owner authorization signature is invalid") from exc
        self._consume_authorization_id(evidence.transition_id)
        return evidence

    def _consume_authorization_id(self, authorization_id: UUID) -> None:
        marker = self._replay_ledger / f"{authorization_id}.used"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        with self._replay_lock:
            try:
                descriptor = os.open(marker, flags, 0o600)
            except FileExistsError as exc:
                raise RecoveryAuthorityError("owner authorization was already used") from exc
            try:
                os.write(descriptor, b"ENT3 recovery authorization consumed\n")
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            directory_fd = os.open(self._replay_ledger, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)


class OwnerAdminConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    socket_path: Path
    key_id: KeyIdentifier
    private_key_file: Path


def load_owner_admin_config(path: Path) -> OwnerAdminConfig:
    _require_protected_regular_file(path, owner={0, os.geteuid()}, max_mode=0o640)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        for field in ("socket_path", "private_key_file"):
            value = raw.get(field)
            if not isinstance(value, str):
                raise ValueError(f"{field} must be a path string")
            raw[field] = Path(value)
        return OwnerAdminConfig.model_validate(raw)
    except (OSError, ValueError, ValidationError, tomllib.TOMLDecodeError) as exc:
        raise RecoveryAuthorityError("owner CLI configuration is invalid") from exc


def load_owner_private_key(path: Path) -> Ed25519PrivateKey:
    _require_protected_regular_file(path, owner=os.geteuid(), max_mode=0o600)
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    except (OSError, ValueError, TypeError) as exc:
        raise RecoveryAuthorityError("owner signing key is unreadable") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise RecoveryAuthorityError("owner signing key must be Ed25519")
    return key


def owner_admin_main(argv: Sequence[str] | None = None) -> int:
    """Request a daemon challenge and sign it only after typed confirmation."""
    import argparse

    parser = argparse.ArgumentParser(prog="ent3-recovery-admin")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument(
        "--transition",
        required=True,
        choices=("prepare", "deactivate", "rotate_epoch", "activate"),
    )
    parser.add_argument("--epoch", required=True, type=UUID)
    parser.add_argument("--previous-epoch", type=UUID)
    parser.add_argument("--backup-id", required=True, help="owner-verified backup identifier")
    parser.add_argument("--lifetime-seconds", type=int, default=600)
    args = parser.parse_args(argv)
    try:
        config = load_owner_admin_config(args.config)
        private_key = load_owner_private_key(config.private_key_file)
        from ent3.persistence.recovery import RecoveryTransition

        intent = OwnerTransitionIntent(
            transition=RecoveryTransition(args.transition),
            epoch_id=args.epoch,
            previous_epoch_id=args.previous_epoch,
            backup_id=args.backup_id,
            lifetime_seconds=args.lifetime_seconds,
        )
        challenge_reply = send_recovery_authority_request(
            config.socket_path,
            AuthoritySocketRequest(operation="challenge", intent=intent),
        )
        challenge = _require_challenge(challenge_reply, intent, config.key_id)
        _confirm_challenge(challenge)
        signature = base64.urlsafe_b64encode(private_key.sign(challenge.signed_payload()))
        evidence = OwnerAuthorizationEvidence.from_challenge(
            challenge, signature.rstrip(b"=").decode("ascii")
        )
        result = send_recovery_authority_request(
            config.socket_path,
            AuthoritySocketRequest(
                operation="transition",
                proposal=challenge.proposal,
                authorization=evidence,
            ),
        )
        if not result.ok:
            raise RecoveryAuthorityError("recovery transition was rejected")
        print("owner-authorized recovery transition recorded")
        return 0
    except (OSError, ValueError, EOFError, RecoveryAuthorityError) as exc:
        print(
            f"ent3-recovery-admin: authorization failed ({type(exc).__name__})",
            file=sys.stderr,
        )
        return 1


def _require_challenge(
    reply: AuthoritySocketReply, intent: OwnerTransitionIntent, key_id: str
) -> OwnerAuthorizationChallenge:
    challenge = reply.challenge
    if not reply.ok or challenge is None:
        raise RecoveryAuthorityError("daemon did not provide an owner challenge")
    now = datetime.now(UTC)
    if challenge.issued_at > now or challenge.expires_at <= now:
        raise RecoveryAuthorityError("daemon challenge is outside its validity interval")
    if (
        challenge.key_id != key_id
        or challenge.proposal.transition is not intent.transition
        or challenge.proposal.epoch_id != intent.epoch_id
        or challenge.proposal.previous_epoch_id != intent.previous_epoch_id
        or challenge.proposal.backup_id != intent.backup_id
        or challenge.proposal.lifetime_seconds != intent.lifetime_seconds
    ):
        raise RecoveryAuthorityError("daemon challenge does not match the requested operation")
    return challenge


def _confirm_challenge(challenge: OwnerAuthorizationChallenge) -> None:
    proposal = challenge.proposal
    expected = (
        f"authorize {proposal.transition.value} generation {challenge.current_generation} "
        f"actor {proposal.actor_id} epoch {proposal.epoch_id}"
    )
    print(f"Operation: {proposal.transition.value}")
    print(f"Actor: {proposal.actor_id}")
    print(f"Current epoch: {challenge.current_epoch}")
    print(f"Target epoch: {proposal.epoch_id}")
    print(f"Previous epoch: {proposal.previous_epoch_id}")
    print(f"Backup identifier: {proposal.backup_id}")
    print(f"Recovery state lifetime: {proposal.lifetime_seconds} seconds")
    print(f"Request digest: {proposal.request_digest()}")
    print(f"Current generation: {challenge.current_generation}")
    print(f"Recovery evidence SHA-256: {challenge.recovery_evidence_digest}")
    print(f"Authorization expires: {challenge.expires_at.isoformat()}")
    print(f"Authorization ID: {proposal.transition_id}")
    if input(f"Type exactly '{expected}' to sign: ") != expected:
        raise RecoveryAuthorityError("owner confirmation did not match")


def _require_protected_regular_file(path: Path, *, owner: int | set[int], max_mode: int) -> None:
    if path.is_symlink():
        raise RecoveryAuthorityError("protected file path must not be a symlink")
    metadata = path.stat()
    allowed_owners = {owner} if isinstance(owner, int) else owner
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid not in allowed_owners:
        raise RecoveryAuthorityError("protected file owner or type is invalid")
    if stat.S_IMODE(metadata.st_mode) & ~max_mode:
        raise RecoveryAuthorityError("protected file permissions are too broad")
