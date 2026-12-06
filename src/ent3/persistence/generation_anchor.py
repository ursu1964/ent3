"""Append-only generation anchor and authenticated local socket protocol."""

from __future__ import annotations

import argparse
import base64
import fcntl
import hashlib
import json
import os
import re
import socket
import socketserver
import stat
import struct
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator

MAX_MESSAGE_BYTES = 16_384
MAX_RECORD_BYTES = MAX_MESSAGE_BYTES
ZERO_DIGEST = "0" * 64
HexDigest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
EncodedState = Annotated[
    str, StringConstraints(min_length=1, max_length=12_000, pattern=r"^[A-Za-z0-9_-]+$")
]
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class AnchorError(RuntimeError):
    """Base error for a fail-closed generation anchor."""


class AnchorCorruptionError(AnchorError):
    """Raised when persistent ledger bytes are malformed or inconsistent."""


class AnchorConflictError(AnchorError):
    """Raised when compare-and-advance does not match the current head."""


class LedgerRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    format_version: Literal[1]
    authority_id: Identifier
    generation: Annotated[int, Field(ge=1, strict=True)]
    request_id: UUID
    state_digest: HexDigest
    signed_state: EncodedState
    transition: Literal["prepare", "activate", "deactivate", "rotate_epoch"]
    actor_id: Identifier
    occurred_at: datetime
    previous_digest: HexDigest
    record_digest: HexDigest

    @field_validator("occurred_at")
    @classmethod
    def aware_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("ledger timestamp must be timezone aware")
        return value.astimezone(UTC)


class AnchorHead(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    authority_id: Identifier
    generation: Annotated[int, Field(ge=0, strict=True)]
    record_digest: HexDigest
    state_digest: HexDigest | None = None


class AdvanceRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    operation: Literal["advance"]
    authority_id: Identifier
    expected_generation: Annotated[int, Field(ge=0, strict=True)]
    generation: Annotated[int, Field(ge=1, strict=True)]
    request_id: UUID
    state_digest: HexDigest
    signed_state: EncodedState
    transition: Literal["prepare", "activate", "deactivate", "rotate_epoch"]
    actor_id: Identifier
    occurred_at: datetime

    @field_validator("occurred_at")
    @classmethod
    def aware_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("anchor request timestamp must be timezone aware")
        return value.astimezone(UTC)


class HeadRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    operation: Literal["head"]
    authority_id: Identifier


class AnchorReply(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    ok: StrictBool
    head: AnchorHead | None = None
    record: LedgerRecord | None = None
    error: Annotated[str, StringConstraints(max_length=128)] | None = None


def canonical_json(value: BaseModel | dict[str, object]) -> bytes:
    """Return deterministic UTF-8 JSON with no insignificant whitespace."""
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _record_digest(fields: dict[str, object]) -> str:
    return hashlib.sha256(canonical_json(fields)).hexdigest()


class GenerationAnchor:
    """Durable generation ledger using immutable per-generation record files.

    A pending temporary file is not a committed record and is ignored on restart. The
    committed record is installed with an exclusive atomic hard link and the directory
    is fsynced. No API permits deleting, truncating, or replacing a committed record.
    """

    def __init__(self, ledger_directory: Path, authority_id: str) -> None:
        self.ledger_directory = ledger_directory
        self.authority_id = authority_id
        self._thread_lock = threading.RLock()
        self._lock_path = ledger_directory / ".anchor.lock"
        if not ledger_directory.is_dir() or ledger_directory.is_symlink():
            raise AnchorError("ledger directory must exist and must not be a symlink")
        with self._serialized():
            self._recover_pending_files()
            self._head = self._read_and_validate()

    def _recover_pending_files(self) -> None:
        recovered = False
        for path in self.ledger_directory.glob(".pending-*.tmp"):
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode):
                raise AnchorCorruptionError("pending ledger path is not a regular file")
            path.unlink()
            recovered = True
        if recovered:
            dir_fd = os.open(self.ledger_directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)

    def head(self) -> AnchorHead:
        with self._serialized():
            self._head = self._read_and_validate()
            return self._head

    def latest_record(self) -> LedgerRecord | None:
        with self._serialized():
            head = self._read_and_validate()
            if head.generation == 0:
                return None
            path = self.ledger_directory / f"{head.generation:020d}.json"
            return LedgerRecord.model_validate_json(self._read_regular_file(path))

    def compare_and_advance(self, request: AdvanceRequest) -> LedgerRecord:
        if request.authority_id != self.authority_id:
            raise AnchorConflictError("authority identifier mismatch")
        if request.generation != request.expected_generation + 1:
            raise AnchorConflictError("generation must advance by exactly one")
        try:
            state_bytes = base64.urlsafe_b64decode(
                request.signed_state + "=" * (-len(request.signed_state) % 4)
            )
        except ValueError as exc:
            raise AnchorConflictError("signed state encoding is invalid") from exc
        if hashlib.sha256(state_bytes).hexdigest() != request.state_digest:
            raise AnchorConflictError("signed state digest does not match request")
        with self._serialized():
            current = self._read_and_validate()
            if request.expected_generation != current.generation:
                # Idempotent response supports recovery from a lost socket reply only
                # when the exact request has already committed.
                prior = self._find_request(request.request_id)
                if prior is not None and self._matches_request(prior, request):
                    return prior
                raise AnchorConflictError("expected generation does not match ledger head")
            if self._find_request(request.request_id) is not None:
                raise AnchorConflictError("request identifier has already been used")
            if request.generation <= current.generation:
                raise AnchorConflictError("generation is not strictly increasing")
            fields: dict[str, object] = {
                "format_version": 1,
                "authority_id": request.authority_id,
                "generation": request.generation,
                "request_id": str(request.request_id),
                "state_digest": request.state_digest,
                "signed_state": request.signed_state,
                "transition": request.transition,
                "actor_id": request.actor_id,
                "occurred_at": request.occurred_at.astimezone(UTC)
                .isoformat()
                .replace("+00:00", "Z"),
                "previous_digest": current.record_digest,
            }
            digest = _record_digest(fields)
            record = LedgerRecord.model_validate_json(
                canonical_json({**fields, "record_digest": digest})
            )
            self._commit_record(record)
            self._head = AnchorHead(
                authority_id=self.authority_id,
                generation=record.generation,
                record_digest=record.record_digest,
                state_digest=record.state_digest,
            )
            return record

    @contextmanager
    def _serialized(self) -> Iterator[None]:
        self._thread_lock.acquire()
        fd: int | None = None
        try:
            fd = os.open(
                self._lock_path,
                os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0),
                0o600,
            )
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise AnchorError("anchor lock path is not a regular file")
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            if fd is not None:
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                finally:
                    os.close(fd)
            self._thread_lock.release()

    def _read_and_validate(self) -> AnchorHead:
        records: list[LedgerRecord] = []
        for path in sorted(self.ledger_directory.iterdir()):
            if path.name == ".anchor.lock":
                continue
            if path.name.startswith(".pending-") and path.name.endswith(".tmp"):
                continue
            if not re.fullmatch(r"[0-9]+\.json", path.name):
                raise AnchorCorruptionError("unexpected path in generation ledger")
            if len(path.name) != 25:
                raise AnchorCorruptionError("ledger generation filename has invalid width")
            try:
                raw = self._read_regular_file(path)
                record = LedgerRecord.model_validate_json(raw)
            except (OSError, ValueError, TypeError) as exc:
                raise AnchorCorruptionError("ledger record is malformed") from exc
            if canonical_json(record) != raw:
                raise AnchorCorruptionError("ledger record is not canonical")
            expected_name = f"{record.generation:020d}.json"
            if path.name != expected_name:
                raise AnchorCorruptionError("ledger record filename does not match generation")
            digest_fields = record.model_dump(mode="json", exclude={"record_digest"})
            # Pydantic renders UTC timestamps with Z; keep hash encoding canonical.
            if _record_digest(digest_fields) != record.record_digest:
                raise AnchorCorruptionError("ledger record digest mismatch")
            try:
                state_bytes = base64.urlsafe_b64decode(
                    record.signed_state + "=" * (-len(record.signed_state) % 4)
                )
            except ValueError as exc:
                raise AnchorCorruptionError("signed state encoding is invalid") from exc
            if hashlib.sha256(state_bytes).hexdigest() != record.state_digest:
                raise AnchorCorruptionError("signed state digest mismatch")
            records.append(record)

        previous = ZERO_DIGEST
        expected_generation = 1
        for record in records:
            if record.authority_id != self.authority_id:
                raise AnchorCorruptionError("ledger authority identifier mismatch")
            if record.generation != expected_generation or record.previous_digest != previous:
                raise AnchorCorruptionError("ledger sequence or hash chain is broken")
            previous = record.record_digest
            expected_generation += 1
        return AnchorHead(
            authority_id=self.authority_id,
            generation=expected_generation - 1,
            record_digest=previous,
            state_digest=records[-1].state_digest if records else None,
        )

    def _find_request(self, request_id: UUID) -> LedgerRecord | None:
        for path in self.ledger_directory.glob("[0-9]*.json"):
            try:
                record = LedgerRecord.model_validate_json(self._read_regular_file(path))
            except (OSError, ValueError):
                raise AnchorCorruptionError("ledger record is malformed") from None
            if record.request_id == request_id:
                return record
        return None

    @staticmethod
    def _matches_request(record: LedgerRecord, request: AdvanceRequest) -> bool:
        return (
            record.authority_id == request.authority_id
            and record.generation == request.generation
            and record.state_digest == request.state_digest
            and record.signed_state == request.signed_state
            and record.transition == request.transition
            and record.actor_id == request.actor_id
            and record.occurred_at == request.occurred_at
        )

    @staticmethod
    def _read_regular_file(path: Path) -> bytes:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_RECORD_BYTES:
                raise AnchorCorruptionError("ledger record is not a bounded regular file")
            chunks: list[bytes] = []
            remaining = info.st_size
            while remaining:
                chunk = os.read(fd, min(remaining, 4096))
                if not chunk:
                    raise AnchorCorruptionError("ledger record changed during read")
                chunks.append(chunk)
                remaining -= len(chunk)
            return b"".join(chunks)
        finally:
            os.close(fd)

    def _commit_record(self, record: LedgerRecord) -> None:
        final_path = self.ledger_directory / f"{record.generation:020d}.json"
        temporary_path = self.ledger_directory / f".pending-{record.request_id}.tmp"
        fd = os.open(
            temporary_path,
            os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0),
            0o600,
        )
        try:
            payload = canonical_json(record)
            view = memoryview(payload)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError("short write while persisting ledger record")
                view = view[written:]
            os.fsync(fd)
        finally:
            os.close(fd)
        try:
            os.link(temporary_path, final_path, follow_symlinks=False)
        except FileExistsError as exc:
            raise AnchorCorruptionError("committed generation file already exists") from exc
        os.unlink(temporary_path)
        dir_fd = os.open(self.ledger_directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)


def _recv_exact(conn: socket.socket, length: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < length:
        chunk = conn.recv(length - len(chunks))
        if not chunk:
            raise AnchorError("truncated socket frame")
        chunks.extend(chunk)
    return bytes(chunks)


def send_anchor_request(socket_path: Path, request: HeadRequest | AdvanceRequest) -> AnchorReply:
    payload = canonical_json(request)
    if len(payload) > MAX_MESSAGE_BYTES:
        raise AnchorError("request exceeds protocol size limit")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.connect(str(socket_path))
        conn.sendall(struct.pack("!I", len(payload)) + payload)
        length = struct.unpack("!I", _recv_exact(conn, 4))[0]
        if length > MAX_MESSAGE_BYTES:
            raise AnchorError("response exceeds protocol size limit")
        return AnchorReply.model_validate_json(_recv_exact(conn, length))


class _AnchorHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        service: UnixAnchorServer = self.server  # type: ignore[assignment]
        try:
            if not hasattr(socket, "SO_PEERCRED"):
                raise AnchorError("peer credential verification is unsupported")
            credentials = self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            _pid, uid, _gid = struct.unpack("3i", credentials)
            if uid not in service.allowed_uids:
                raise PermissionError("unauthorized socket peer")
            length = struct.unpack("!I", _recv_exact(self.request, 4))[0]
            if length == 0 or length > MAX_MESSAGE_BYTES:
                raise AnchorError("request size is invalid")
            raw = _recv_exact(self.request, length)
            data = json.loads(raw)
            operation = data.get("operation") if isinstance(data, dict) else None
            request: HeadRequest | AdvanceRequest
            if operation == "head":
                request = HeadRequest.model_validate_json(raw)
                if canonical_json(request) != raw:
                    raise AnchorError("request is not canonical")
                if request.authority_id != service.anchor.authority_id:
                    raise AnchorConflictError("authority identifier mismatch")
                reply = AnchorReply(
                    ok=True,
                    head=service.anchor.head(),
                    record=service.anchor.latest_record(),
                )
            elif operation == "advance":
                request = AdvanceRequest.model_validate_json(raw)
                if canonical_json(request) != raw:
                    raise AnchorError("request is not canonical")
                record = service.anchor.compare_and_advance(request)
                reply = AnchorReply(
                    ok=True,
                    record=record,
                    head=AnchorHead(
                        authority_id=record.authority_id,
                        generation=record.generation,
                        record_digest=record.record_digest,
                        state_digest=record.state_digest,
                    ),
                )
            else:
                raise AnchorError("unsupported operation")
        except Exception as exc:
            reply = AnchorReply(ok=False, error=type(exc).__name__)
        response = canonical_json(reply)
        self.request.sendall(struct.pack("!I", len(response)) + response)


class UnixAnchorServer(socketserver.ThreadingUnixStreamServer):
    """Threaded Unix socket server restricted to explicitly configured peer UIDs."""

    daemon_threads = True

    def __init__(
        self,
        socket_path: Path,
        anchor: GenerationAnchor,
        *,
        allowed_uids: set[int],
        socket_mode: int = 0o660,
        socket_gid: int | None = None,
    ) -> None:
        if not allowed_uids:
            raise ValueError("at least one authorized peer UID is required")
        if socket_mode != 0o660:
            raise ValueError("anchor socket mode must be 0660")
        if socket_path.parent.is_symlink() or not socket_path.parent.is_dir():
            raise AnchorError("socket parent must be an existing non-symlink directory")
        if socket_gid is not None:
            parent_stat = socket_path.parent.stat()
            if parent_stat.st_uid != os.geteuid():
                raise AnchorError("anchor service does not own socket directory")
            if socket_gid not in os.getgroups() and os.getegid() != socket_gid:
                raise AnchorError("anchor service lacks the socket-access group")
            os.chown(socket_path.parent, -1, socket_gid)
            os.chmod(socket_path.parent, 0o710)
        if socket_path.exists() or socket_path.is_symlink():
            existing = socket_path.lstat()
            if not stat.S_ISSOCK(existing.st_mode):
                raise AnchorError("refusing to replace non-socket path")
            if existing.st_uid != os.geteuid():
                raise AnchorError("stale socket is not owned by the anchor service identity")
            probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                probe.connect(str(socket_path))
            except ConnectionRefusedError:
                socket_path.unlink()
            except OSError as exc:
                raise AnchorError("cannot determine whether existing socket is stale") from exc
            else:
                raise AnchorError("an anchor server is already listening on this socket")
            finally:
                probe.close()
        self.anchor = anchor
        self.allowed_uids = frozenset(allowed_uids)
        super().__init__(str(socket_path), _AnchorHandler)
        os.chmod(socket_path, socket_mode)
        if socket_gid is not None:
            os.chown(socket_path, -1, socket_gid)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the standalone local generation-anchor socket service."""
    parser = argparse.ArgumentParser(description="ENT3 local generation anchor")
    parser.add_argument("--ledger-directory", type=Path, required=True)
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument("--authority-id", required=True)
    parser.add_argument("--allowed-uid", type=int, action="append", required=True)
    parser.add_argument("--socket-gid", type=int, required=True)
    args = parser.parse_args(argv)
    if any(uid < 0 for uid in args.allowed_uid) or args.socket_gid < 0:
        parser.error("peer UID and socket GID values must be nonnegative")
    anchor = GenerationAnchor(args.ledger_directory, args.authority_id)
    server = UnixAnchorServer(
        args.socket,
        anchor,
        allowed_uids=set(args.allowed_uid),
        socket_gid=args.socket_gid,
    )
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0
