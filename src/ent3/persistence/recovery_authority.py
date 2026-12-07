"""Fail-closed recovery authority using Ed25519 and an online generation anchor."""

from __future__ import annotations

import base64
import hashlib
import os
import socket
import socketserver
import stat
import struct
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal, Protocol
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from ent3.persistence.generation_anchor import (
    AdvanceRequest,
    AnchorHead,
    GenerationAnchor,
    LedgerRecord,
    canonical_json,
)
from ent3.persistence.recovery import RecoveryTransition

Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=128)]
EncodedSignature = Annotated[
    str, StringConstraints(min_length=80, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
]


class RecoveryAuthorityError(RuntimeError):
    """Recovery authorization cannot be established safely."""


class RecoveryDocument(BaseModel):
    """Typed signed recovery state; canonical JSON bytes are the Ed25519 message."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    format_version: int = Field(ge=1, le=1, strict=True)
    authority_id: Identifier
    epoch_id: UUID
    previous_epoch_id: UUID | None = None
    generation: int = Field(ge=1, strict=True)
    active: bool
    transition: RecoveryTransition
    actor_id: Identifier
    backup_id: Identifier
    authorization_ref: Identifier
    issued_at: datetime
    expires_at: datetime
    key_id: Identifier
    signature: EncodedSignature

    @field_validator("issued_at", "expires_at")
    @classmethod
    def aware_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recovery timestamps must be timezone aware")
        return value.astimezone(UTC)

    def signed_payload(self) -> bytes:
        return canonical_json(self.model_dump(mode="json", exclude={"signature"}))

    def encoded(self) -> bytes:
        return canonical_json(self)


class TransitionProposal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    transition_id: UUID = Field(default_factory=uuid4)
    transition: RecoveryTransition
    epoch_id: UUID
    previous_epoch_id: UUID | None = None
    actor_id: Identifier
    backup_id: Identifier
    lifetime_seconds: int = Field(ge=1, le=3600, strict=True)

    def request_digest(self) -> str:
        return hashlib.sha256(canonical_json(self)).hexdigest()


class AuthoritySocketRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    operation: Literal["validate", "challenge", "transition"]
    proposal: TransitionProposal | None = None
    intent: OwnerTransitionIntent | None = None
    authorization: OwnerAuthorizationEvidence | None = None


class AuthoritySocketReply(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    ok: bool
    allowed: bool = False
    epoch_id: UUID | None = None
    generation: int | None = None
    expires_at: datetime | None = None
    error: str | None = Field(default=None, max_length=128)
    challenge: OwnerAuthorizationChallenge | None = None


class OwnerTransitionIntent(BaseModel):
    """Owner CLI request fields; actor and current generation are always daemon-derived."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    transition: RecoveryTransition
    epoch_id: UUID
    previous_epoch_id: UUID | None = None
    backup_id: Identifier
    lifetime_seconds: int = Field(ge=1, le=3600, strict=True)


class OwnerAuthorizationChallenge(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    proposal: TransitionProposal
    current_epoch: UUID | None
    current_generation: int = Field(ge=0, strict=True)
    recovery_evidence_digest: Digest
    issued_at: datetime
    expires_at: datetime
    key_id: Identifier

    def signed_payload(self) -> bytes:
        return OwnerAuthorizationEvidence.from_challenge(self, "A" * 86).signed_payload()


MAX_AUTHORITY_MESSAGE_BYTES = 16_384


class UnixRecoveryAuthorityServer(socketserver.ThreadingUnixStreamServer):
    """Peer-authenticated local interface with separate validate and transition UIDs."""

    daemon_threads = True

    def __init__(
        self,
        socket_path: Path,
        authority: RecoveryAuthority,
        *,
        validation_enabled: bool,
        validation_uids: set[int],
        transition_uids: set[int],
        transition_actors: dict[int, str] | None = None,
        transition_coordinator: RecoveryTransitionCoordinatorProtocol | None = None,
        socket_mode: int = 0o660,
        socket_gid: int | None = None,
    ) -> None:
        if type(validation_enabled) is not bool:
            raise ValueError("validation_enabled must be an explicit boolean")
        if any(type(uid) is not int or uid < 0 for uid in validation_uids):
            raise ValueError("validation UIDs must be nonnegative integers")
        if any(type(uid) is not int or uid < 0 for uid in transition_uids):
            raise ValueError("transition UIDs must be nonnegative integers")
        if validation_enabled and not validation_uids:
            raise ValueError("enabled validation requires explicit peer UIDs")
        if not validation_enabled and validation_uids:
            raise ValueError("disabled validation cannot have peer UIDs")
        if not transition_uids:
            raise ValueError("at least one transition peer UID is required")
        if 1000 in validation_uids:
            raise ValueError("owner UID 1000 cannot be a validation peer")
        if validation_uids.intersection(transition_uids):
            raise ValueError("validation and transition peer UIDs must be distinct")
        if socket_mode != 0o660:
            raise ValueError("recovery authority socket mode must be 0660")
        if socket_path.parent.is_symlink() or not socket_path.parent.is_dir():
            raise RecoveryAuthorityError("socket parent must be an existing non-symlink directory")
        if socket_gid is not None:
            parent_stat = socket_path.parent.stat()
            if parent_stat.st_uid != os.geteuid():
                raise RecoveryAuthorityError("recovery service does not own socket directory")
            if socket_gid not in os.getgroups() and os.getegid() != socket_gid:
                raise RecoveryAuthorityError("recovery service lacks the socket-access group")
            os.chown(socket_path.parent, -1, socket_gid)
            os.chmod(socket_path.parent, 0o710)
        if socket_path.exists() or socket_path.is_symlink():
            existing = socket_path.lstat()
            if not stat.S_ISSOCK(existing.st_mode) or existing.st_uid != os.geteuid():
                raise RecoveryAuthorityError("refusing to replace non-service socket path")
            probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                probe.connect(str(socket_path))
            except ConnectionRefusedError:
                socket_path.unlink()
            except OSError as exc:
                raise RecoveryAuthorityError(
                    "cannot determine whether authority socket is stale"
                ) from exc
            else:
                raise RecoveryAuthorityError("recovery authority is already listening")
            finally:
                probe.close()
        self.authority = authority
        self.validation_enabled = validation_enabled
        self.validation_uids = frozenset(validation_uids)
        self.transition_uids = frozenset(transition_uids)
        self.transition_actors = dict(transition_actors or {})
        self.transition_coordinator = transition_coordinator
        if transition_coordinator is not None and set(self.transition_actors) != set(
            self.transition_uids
        ):
            raise ValueError("every transition peer must map to exactly one authorized actor")
        super().__init__(str(socket_path), _RecoveryAuthorityHandler)
        socket_metadata = socket_path.lstat()
        self._socket_identity: tuple[int, int] | None = (
            socket_metadata.st_dev,
            socket_metadata.st_ino,
        )
        self._socket_path = socket_path
        os.chmod(socket_path, socket_mode)
        if socket_gid is not None:
            os.chown(socket_path, -1, socket_gid)

    def close(self) -> None:
        """Close the listener and unlink only the socket inode created by this instance."""
        self.server_close()
        identity = self._socket_identity
        self._socket_identity = None
        if identity is None:
            return
        try:
            metadata = self._socket_path.lstat()
        except FileNotFoundError:
            return
        if (metadata.st_dev, metadata.st_ino) == identity and stat.S_ISSOCK(metadata.st_mode):
            self._socket_path.unlink()


def _read_frame(conn: socket.socket, length: int) -> bytes:
    data = bytearray()
    while len(data) < length:
        chunk = conn.recv(length - len(data))
        if not chunk:
            raise RecoveryAuthorityError("truncated authority request")
        data.extend(chunk)
    return bytes(data)


def send_recovery_authority_request(
    socket_path: Path, request: AuthoritySocketRequest
) -> AuthoritySocketReply:
    payload = canonical_json(request)
    if len(payload) > MAX_AUTHORITY_MESSAGE_BYTES:
        raise RecoveryAuthorityError("authority request exceeds protocol size limit")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.connect(str(socket_path))
        conn.sendall(struct.pack("!I", len(payload)) + payload)
        length = struct.unpack("!I", _read_frame(conn, 4))[0]
        if length > MAX_AUTHORITY_MESSAGE_BYTES:
            raise RecoveryAuthorityError("authority response exceeds protocol size limit")
        return AuthoritySocketReply.model_validate_json(_read_frame(conn, length))


class _RecoveryAuthorityHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        service: UnixRecoveryAuthorityServer = self.server  # type: ignore[assignment]
        try:
            self.request.settimeout(5.0)
            if not hasattr(socket, "SO_PEERCRED"):
                raise RecoveryAuthorityError("peer credential verification is unsupported")
            credentials = self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            _pid, uid, _gid = struct.unpack("3i", credentials)
            length = struct.unpack("!I", _read_frame(self.request, 4))[0]
            if length == 0 or length > MAX_AUTHORITY_MESSAGE_BYTES:
                raise RecoveryAuthorityError("authority request size is invalid")
            raw = _read_frame(self.request, length)
            request = AuthoritySocketRequest.model_validate_json(raw)
            if canonical_json(request) != raw:
                raise RecoveryAuthorityError("authority request is not canonical")
            if request.operation == "validate":
                # This check intentionally precedes state, anchor, and database evaluation.
                if not service.validation_enabled:
                    raise PermissionError("recovery-state socket validation is disabled")
                if uid not in service.validation_uids:
                    raise PermissionError("peer cannot validate recovery state")
                if any((request.proposal, request.intent, request.authorization)):
                    raise RecoveryAuthorityError("validate request contains unexpected fields")
                document = service.authority.validate_current_state()
                reply = AuthoritySocketReply(
                    ok=True,
                    allowed=True,
                    epoch_id=document.epoch_id,
                    generation=document.generation,
                    expires_at=document.expires_at,
                )
            elif request.operation == "challenge":
                if uid not in service.transition_uids:
                    raise PermissionError("peer cannot request an owner challenge")
                if request.intent is None or request.proposal or request.authorization:
                    raise RecoveryAuthorityError("challenge request is malformed")
                coordinator = service.transition_coordinator
                if coordinator is None:
                    raise RecoveryAuthorityError("controlled transition coordinator is unavailable")
                challenge = coordinator.create_owner_challenge(
                    request.intent,
                    actor_id=service.transition_actors[uid],
                    owner_key_id=service.authority.owner_authorization_key_id,
                )
                reply = AuthoritySocketReply(ok=True, challenge=challenge)
            else:
                if uid not in service.transition_uids:
                    raise PermissionError("peer cannot request recovery transitions")
                if request.proposal is None or request.authorization is None or request.intent:
                    raise RecoveryAuthorityError("owner-signed transition request is required")
                if request.proposal.actor_id != service.transition_actors[uid]:
                    raise PermissionError("transition actor does not match the peer identity")
                coordinator = service.transition_coordinator
                if coordinator is None:
                    raise RecoveryAuthorityError("controlled transition coordinator is unavailable")
                result = coordinator.transition(
                    request.proposal, owner_evidence=request.authorization
                )
                reply = AuthoritySocketReply(
                    ok=True,
                    allowed=True,
                    epoch_id=result.restore_epoch,
                    generation=result.generation,
                )
        except Exception as exc:
            reply = AuthoritySocketReply(ok=False, error=type(exc).__name__)
        response = canonical_json(reply)
        self.request.sendall(struct.pack("!I", len(response)) + response)


class OwnerAuthorizationEvidence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    authorization_ref: Identifier
    transition_id: UUID
    transition: RecoveryTransition
    current_epoch: UUID | None
    current_generation: int = Field(ge=0, strict=True)
    recovery_evidence_digest: Digest
    request_digest: Digest
    actor_id: Identifier
    authorized_at: datetime
    expires_at: datetime
    key_id: Identifier
    signature: EncodedSignature

    @field_validator("authorized_at", "expires_at")
    @classmethod
    def aware_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("authorization timestamp must be timezone aware")
        return value.astimezone(UTC)

    def signed_payload(self) -> bytes:
        return canonical_json(self.model_dump(mode="json", exclude={"signature"}))

    @classmethod
    def from_challenge(
        cls, challenge: OwnerAuthorizationChallenge, signature: str
    ) -> OwnerAuthorizationEvidence:
        return cls(
            authorization_ref=f"owner-auth:{challenge.proposal.transition_id}",
            transition_id=challenge.proposal.transition_id,
            transition=challenge.proposal.transition,
            current_epoch=challenge.current_epoch,
            current_generation=challenge.current_generation,
            recovery_evidence_digest=challenge.recovery_evidence_digest,
            request_digest=challenge.proposal.request_digest(),
            actor_id=challenge.proposal.actor_id,
            authorized_at=challenge.issued_at,
            expires_at=challenge.expires_at,
            key_id=challenge.key_id,
            signature=signature,
        )


class OwnerAuthorization(Protocol):
    """Trusted interactive/manual owner-approval mechanism; no default is provided."""

    @property
    def test_only(self) -> bool: ...

    def authorize(
        self,
        proposal: TransitionProposal,
        request_digest: str,
        *,
        current_epoch: UUID | None,
        current_generation: int,
        recovery_evidence_digest: str,
        evidence: OwnerAuthorizationEvidence | None,
    ) -> OwnerAuthorizationEvidence | None: ...


class RecoveryTransitionResultProtocol(Protocol):
    @property
    def restore_epoch(self) -> UUID: ...

    @property
    def generation(self) -> int: ...


class RecoveryTransitionCoordinatorProtocol(Protocol):
    def create_owner_challenge(
        self,
        intent: OwnerTransitionIntent,
        *,
        actor_id: str,
        owner_key_id: str,
    ) -> OwnerAuthorizationChallenge: ...

    def transition(
        self,
        proposal: TransitionProposal,
        *,
        owner_evidence: OwnerAuthorizationEvidence | None = None,
    ) -> RecoveryTransitionResultProtocol: ...


def recovery_evidence_digest(
    head: AnchorHead,
    locked_state: object,
    activation_ready: bool | None,
) -> str:
    """Hash the exact anchor and locked PostgreSQL evidence used for authorization."""
    if locked_state is None:
        state_fields: dict[str, object] | None = None
    else:
        state_fields = {
            "restore_epoch": str(locked_state["restore_epoch"]),  # type: ignore[index]
            "authority_generation": int(locked_state["authority_generation"]),  # type: ignore[index]
            "authority_state_digest": bytes(
                locked_state["authority_state_digest"]  # type: ignore[index]
            ).hex(),
            "authority_active": bool(locked_state["authority_active"]),  # type: ignore[index]
            "authorization_expires_at": locked_state["authorization_expires_at"].isoformat(),  # type: ignore[index]
        }
    payload = {
        "anchor_authority_id": head.authority_id,
        "anchor_generation": head.generation,
        "anchor_record_digest": head.record_digest,
        "anchor_state_digest": head.state_digest,
        "database_state": state_fields,
        "activation_ready": activation_ready,
    }
    return hashlib.sha256(canonical_json(payload)).hexdigest()


class DatabaseEpochReader(Protocol):
    """Read the current database restore epoch using the controlled DB service path."""

    def current_epoch(self) -> UUID: ...


class DatabaseEpochReconciler(DatabaseEpochReader, Protocol):
    """Controlled database operation for an owner-authorized restore epoch rotation."""

    def reconcile_epoch(
        self, *, expected_epoch: UUID, target_epoch: UUID, authorization_ref: str
    ) -> bool: ...


class AnchorBackend(Protocol):
    """Minimum online anchor operations required by the recovery authority."""

    def head(self) -> AnchorHead: ...

    def latest_record(self) -> LedgerRecord | None: ...

    def compare_and_advance(self, request: AdvanceRequest) -> LedgerRecord: ...

    @property
    def test_only(self) -> bool: ...


class LocalAnchorBackend:
    """In-process adapter for isolated tests; production must use the authenticated socket."""

    test_only = True

    def __init__(self, anchor: GenerationAnchor) -> None:
        self.anchor = anchor

    def head(self) -> AnchorHead:
        return self.anchor.head()

    def latest_record(self) -> LedgerRecord | None:
        return self.anchor.latest_record()

    def compare_and_advance(self, request: AdvanceRequest) -> LedgerRecord:
        return self.anchor.compare_and_advance(request)


class SocketAnchorBackend:
    """Production-shaped adapter; every call traverses the authenticated Unix socket."""

    test_only = False

    def __init__(self, socket_path: Path, authority_id: str) -> None:
        self.socket_path = socket_path
        self.authority_id = authority_id

    def _request(self, request: BaseModel) -> tuple[AnchorHead, LedgerRecord | None]:
        from ent3.persistence.generation_anchor import (
            AdvanceRequest as AnchorAdvanceRequest,
        )
        from ent3.persistence.generation_anchor import (
            HeadRequest,
            send_anchor_request,
        )

        if not isinstance(request, (AnchorAdvanceRequest, HeadRequest)):
            raise TypeError("unsupported anchor request")
        reply = send_anchor_request(self.socket_path, request)
        if not reply.ok or reply.head is None:
            raise RecoveryAuthorityError(f"anchor request denied: {reply.error or 'invalid reply'}")
        return reply.head, reply.record

    def head(self) -> AnchorHead:
        from ent3.persistence.generation_anchor import HeadRequest

        return self._request(HeadRequest(operation="head", authority_id=self.authority_id))[0]

    def latest_record(self) -> LedgerRecord | None:
        from ent3.persistence.generation_anchor import HeadRequest

        return self._request(HeadRequest(operation="head", authority_id=self.authority_id))[1]

    def compare_and_advance(self, request: AdvanceRequest) -> LedgerRecord:
        head, record = self._request(request)
        if record is None or head.generation != request.generation:
            raise RecoveryAuthorityError("anchor did not commit requested generation")
        return record


class RecoveryAuthority:
    """Signs owner-authorized state and verifies it against the current online anchor.

    The anchor stores the exact signed document in each immutable record. The local state
    file is a cache only, so a crash after anchor commit can recover the committed state.
    Every validation rereads the anchor and database epoch; no active Boolean is cached.
    """

    def __init__(
        self,
        *,
        authority_id: str,
        key_id: str,
        state_path: Path,
        private_key: Ed25519PrivateKey,
        public_key: Ed25519PublicKey,
        anchor: AnchorBackend,
        owner_authorization: OwnerAuthorization,
        owner_public_keys: dict[str, Ed25519PublicKey],
        database: DatabaseEpochReader,
        max_state_lifetime: timedelta = timedelta(hours=1),
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if max_state_lifetime <= timedelta(0) or max_state_lifetime > timedelta(hours=1):
            raise ValueError("maximum state lifetime must be in (0, 1 hour]")
        self.authority_id = authority_id
        self.key_id = key_id
        self.state_path = state_path
        self.private_key = private_key
        self.public_key = public_key
        self.anchor = anchor
        self.owner_authorization = owner_authorization
        self.owner_public_keys = dict(owner_public_keys)
        self.database = database
        self.max_state_lifetime = max_state_lifetime
        self._clock = clock or (lambda: datetime.now(UTC))

    @property
    def owner_authorization_key_id(self) -> str:
        key_id = getattr(self.owner_authorization, "default_key_id", None)
        if not isinstance(key_id, str) or not key_id:
            raise RecoveryAuthorityError("owner authorization key ID is unavailable")
        return key_id

    @property
    def test_only(self) -> bool:
        return bool(self.anchor.test_only or self.owner_authorization.test_only)

    def transition(
        self,
        proposal: TransitionProposal,
        *,
        locked_database_epoch: UUID | None = None,
        locked_database_state: object = None,
        activation_ready: bool | None = None,
        owner_evidence: OwnerAuthorizationEvidence | None = None,
    ) -> RecoveryDocument:
        now = self._now()
        ttl = timedelta(seconds=proposal.lifetime_seconds)
        if ttl > self.max_state_lifetime:
            raise RecoveryAuthorityError("requested state lifetime exceeds configured maximum")
        head = self.anchor.head()
        current = self._load_anchored_document(head)
        self._validate_transition(current, proposal)
        request_digest = proposal.request_digest()
        if locked_database_epoch is None and proposal.transition is RecoveryTransition.ACTIVATE:
            try:
                locked_database_epoch = self.database.current_epoch()
            except Exception as exc:
                raise RecoveryAuthorityError("database epoch is unavailable") from exc
        current_epoch = (
            locked_database_epoch
            if locked_database_epoch is not None
            else current.epoch_id
            if current is not None
            else None
        )
        evidence_digest = recovery_evidence_digest(head, locked_database_state, activation_ready)
        evidence = self.owner_authorization.authorize(
            proposal,
            request_digest,
            current_epoch=current_epoch,
            current_generation=head.generation,
            recovery_evidence_digest=evidence_digest,
            evidence=owner_evidence,
        )
        if evidence is None:
            raise RecoveryAuthorityError("owner authorization denied")
        if (
            evidence.request_digest != request_digest
            or evidence.actor_id != proposal.actor_id
            or evidence.transition_id != proposal.transition_id
            or evidence.transition is not proposal.transition
            or evidence.current_epoch != current_epoch
            or evidence.current_generation != head.generation
            or evidence.recovery_evidence_digest != evidence_digest
        ):
            raise RecoveryAuthorityError("owner authorization is not bound to this proposal")
        if (
            evidence.authorized_at > now
            or evidence.expires_at <= now
            or evidence.expires_at <= evidence.authorized_at
            or evidence.expires_at - evidence.authorized_at > timedelta(minutes=10)
        ):
            raise RecoveryAuthorityError("owner authorization evidence is stale")
        owner_key = self.owner_public_keys.get(evidence.key_id)
        if owner_key is None:
            raise RecoveryAuthorityError("owner authorization key is not trusted")
        try:
            owner_signature = base64.urlsafe_b64decode(
                evidence.signature + "=" * (-len(evidence.signature) % 4)
            )
            owner_key.verify(owner_signature, evidence.signed_payload())
        except (ValueError, InvalidSignature) as exc:
            raise RecoveryAuthorityError("owner authorization signature is invalid") from exc
        if proposal.transition is RecoveryTransition.ACTIVATE:
            if locked_database_epoch != proposal.epoch_id:
                raise RecoveryAuthorityError("database epoch does not match activation proposal")

        generation = head.generation + 1
        active = proposal.transition is RecoveryTransition.ACTIVATE
        document = self._sign(
            RecoveryDocument.model_validate(
                {
                    "format_version": 1,
                    "authority_id": self.authority_id,
                    "epoch_id": proposal.epoch_id,
                    "previous_epoch_id": proposal.previous_epoch_id,
                    "generation": generation,
                    "active": active,
                    "transition": proposal.transition,
                    "actor_id": proposal.actor_id,
                    "backup_id": proposal.backup_id,
                    "authorization_ref": evidence.authorization_ref,
                    "issued_at": now,
                    "expires_at": now + ttl,
                    "key_id": self.key_id,
                    "signature": "A" * 86,
                }
            )
        )
        encoded = document.encoded()
        encoded_state = base64.urlsafe_b64encode(encoded).rstrip(b"=").decode("ascii")
        request = AdvanceRequest(
            operation="advance",
            authority_id=self.authority_id,
            expected_generation=head.generation,
            generation=generation,
            request_id=proposal.transition_id,
            state_digest=hashlib.sha256(encoded).hexdigest(),
            signed_state=encoded_state,
            transition=proposal.transition.value,
            actor_id=proposal.actor_id,
            occurred_at=now,
        )
        try:
            record = self.anchor.compare_and_advance(request)
        except Exception as exc:
            raise RecoveryAuthorityError("generation anchor did not authorize advancement") from exc
        if record.state_digest != request.state_digest or record.generation != generation:
            raise RecoveryAuthorityError("anchor response does not match signed state")
        self._persist_cache(encoded)
        return document

    def latest_anchored_transition(self) -> tuple[RecoveryDocument, LedgerRecord]:
        """Return the verified ledger head for restart reconciliation, including inactive state."""
        head = self.anchor.head()
        record = self.anchor.latest_record()
        document = self._load_anchored_document(head)
        if document is None or record is None:
            raise RecoveryAuthorityError("generation anchor has no committed transition")
        if record.generation != document.generation:
            raise RecoveryAuthorityError("anchor record does not match its signed state")
        self._verify_signature(document)
        return document, record

    def create_owner_challenge(
        self,
        proposal: TransitionProposal,
        *,
        locked_database_state: object,
        activation_ready: bool | None,
        owner_key_id: str,
        issued_at: datetime | None = None,
        lifetime: timedelta = timedelta(minutes=2),
    ) -> OwnerAuthorizationChallenge:
        now = issued_at or self._now()
        if lifetime <= timedelta(0) or lifetime > timedelta(minutes=2):
            raise RecoveryAuthorityError("owner challenge lifetime is outside the configured bound")
        head = self.anchor.head()
        current = self._load_anchored_document(head)
        self._validate_transition(current, proposal)
        current_epoch = current.epoch_id if current is not None else None
        if locked_database_state is not None:
            current_epoch = locked_database_state["restore_epoch"]  # type: ignore[index]
        if proposal.transition is RecoveryTransition.ACTIVATE and activation_ready is not True:
            raise RecoveryAuthorityError("database verification is required before activation")
        return OwnerAuthorizationChallenge(
            proposal=proposal,
            current_epoch=current_epoch,
            current_generation=head.generation,
            recovery_evidence_digest=recovery_evidence_digest(
                head, locked_database_state, activation_ready
            ),
            issued_at=now,
            expires_at=now + lifetime,
            key_id=owner_key_id,
        )

    def validate_current_state(self, *, now: datetime | None = None) -> RecoveryDocument:
        instant = now or self._now()
        head = self.anchor.head()
        document = self._load_anchored_document(head)
        if document is None:
            raise RecoveryAuthorityError("no anchored recovery state exists")
        self._verify_signature(document)
        if document.expires_at <= instant or document.issued_at > instant:
            raise RecoveryAuthorityError("recovery state is expired or from the future")
        if not document.active or document.transition is not RecoveryTransition.ACTIVATE:
            raise RecoveryAuthorityError("recovery authority is inactive")
        try:
            database_epoch = self.database.current_epoch()
        except Exception as exc:
            raise RecoveryAuthorityError("database epoch is unavailable") from exc
        if database_epoch != document.epoch_id:
            raise RecoveryAuthorityError("database epoch does not match anchored state")
        return document

    def reconcile_database_epoch(self) -> UUID:
        """Apply a signed, owner-authorized rotation through the controlled DB interface."""
        document = self._load_anchored_document(self.anchor.head())
        if (
            document is None
            or document.transition is not RecoveryTransition.ROTATE_EPOCH
            or document.active
            or document.previous_epoch_id is None
        ):
            raise RecoveryAuthorityError("no inactive, anchored epoch rotation is pending")
        reconcile = getattr(self.database, "reconcile_epoch", None)
        if not callable(reconcile):
            raise RecoveryAuthorityError("database epoch reconciliation is unavailable")
        try:
            current = self.database.current_epoch()
            if current == document.epoch_id:
                return current
            if current != document.previous_epoch_id:
                raise RecoveryAuthorityError("database epoch is neither prior nor target epoch")
            changed = reconcile(
                expected_epoch=document.previous_epoch_id,
                target_epoch=document.epoch_id,
                authorization_ref=document.authorization_ref,
            )
            if not changed or self.database.current_epoch() != document.epoch_id:
                raise RecoveryAuthorityError("database epoch reconciliation was not confirmed")
            return document.epoch_id
        except RecoveryAuthorityError:
            raise
        except Exception as exc:
            raise RecoveryAuthorityError("database epoch reconciliation failed") from exc

    def _validate_transition(
        self, current: RecoveryDocument | None, proposal: TransitionProposal
    ) -> None:
        if proposal.transition is RecoveryTransition.PREPARE:
            if current is not None or proposal.previous_epoch_id is not None:
                raise RecoveryAuthorityError("prepare is permitted only before the first state")
            return
        if current is None:
            raise RecoveryAuthorityError("transition requires an existing anchored state")
        if proposal.transition is RecoveryTransition.DEACTIVATE:
            if not current.active or proposal.epoch_id != current.epoch_id:
                raise RecoveryAuthorityError("deactivation must target the active current epoch")
            if proposal.previous_epoch_id != current.previous_epoch_id:
                raise RecoveryAuthorityError("deactivation cannot change epoch history")
        elif proposal.transition is RecoveryTransition.ROTATE_EPOCH:
            if current.active or proposal.epoch_id == current.epoch_id:
                raise RecoveryAuthorityError(
                    "epoch rotation requires inactive state and a fresh epoch"
                )
            if proposal.previous_epoch_id != current.epoch_id:
                raise RecoveryAuthorityError("epoch rotation must link the current epoch")
        elif proposal.transition is RecoveryTransition.ACTIVATE:
            if current.active or proposal.epoch_id != current.epoch_id:
                raise RecoveryAuthorityError("activation requires the current inactive epoch")
            if proposal.previous_epoch_id != current.previous_epoch_id:
                raise RecoveryAuthorityError("activation cannot change epoch history")

    def _load_anchored_document(self, head: AnchorHead) -> RecoveryDocument | None:
        record = self.anchor.latest_record()
        if head.generation == 0:
            if record is not None or head.state_digest is not None:
                raise RecoveryAuthorityError("empty anchor has inconsistent head evidence")
            return None
        if record is None or record.generation != head.generation:
            raise RecoveryAuthorityError("anchor head record is unavailable")
        try:
            encoded = base64.urlsafe_b64decode(
                record.signed_state + "=" * (-len(record.signed_state) % 4)
            )
            document = RecoveryDocument.model_validate_json(encoded)
        except (ValueError, TypeError) as exc:
            raise RecoveryAuthorityError("anchored recovery state is malformed") from exc
        if document.encoded() != encoded:
            raise RecoveryAuthorityError("anchored recovery state is not canonical")
        if (
            hashlib.sha256(encoded).hexdigest() != record.state_digest
            or record.state_digest != head.state_digest
            or document.generation != head.generation
            or document.authority_id != self.authority_id
            or record.authority_id != self.authority_id
        ):
            raise RecoveryAuthorityError("anchored state does not match current generation")
        self._verify_signature(document)
        self._persist_cache(encoded)
        return document

    def _sign(self, unsigned: RecoveryDocument) -> RecoveryDocument:
        payload = unsigned.signed_payload()
        signature = self.private_key.sign(payload)
        encoded = base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
        return unsigned.model_copy(update={"signature": encoded})

    def _verify_signature(self, document: RecoveryDocument) -> None:
        if document.key_id != self.key_id:
            raise RecoveryAuthorityError("recovery signing key identifier mismatch")
        try:
            signature = base64.urlsafe_b64decode(
                document.signature + "=" * (-len(document.signature) % 4)
            )
            self.public_key.verify(signature, document.signed_payload())
        except (ValueError, InvalidSignature) as exc:
            raise RecoveryAuthorityError("recovery state signature is invalid") from exc

    def _persist_cache(self, encoded: bytes) -> None:
        parent = self.state_path.parent
        if not parent.is_dir() or parent.is_symlink():
            raise RecoveryAuthorityError("state directory must exist and must not be a symlink")
        if self.state_path.is_symlink():
            raise RecoveryAuthorityError("state cache path must not be a symlink")
        fd, tmp_name = tempfile.mkstemp(prefix=".recovery-state-", dir=parent)
        try:
            os.fchmod(fd, 0o600)
            view = memoryview(encoded)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError("short write while persisting recovery state")
                view = view[written:]
            os.fsync(fd)
            os.close(fd)
            fd = -1
            os.replace(tmp_name, self.state_path)
            dir_fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except Exception:
            if fd >= 0:
                os.close(fd)
            try:
                os.unlink(tmp_name)
            except FileNotFoundError:
                pass
            raise

    def _now(self) -> datetime:
        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise RecoveryAuthorityError("trusted clock returned a naive timestamp")
        return now.astimezone(UTC)


def require_runtime_authority(authority: RecoveryAuthority) -> None:
    """Reject isolated test dependencies at runtime selection boundaries."""
    if authority.test_only:
        raise PermissionError("synthetic recovery authority is test-only")


def canonical_state_digest(document: RecoveryDocument) -> str:
    return hashlib.sha256(document.encoded()).hexdigest()
