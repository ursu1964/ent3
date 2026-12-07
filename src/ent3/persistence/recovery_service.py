"""Deployable recovery authority daemon with fail-closed startup and shutdown."""

from __future__ import annotations

import ipaddress
import logging
import os
import signal
import stat
import threading
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Literal

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from ent3.persistence.config import DatabaseSettings, make_session_factory
from ent3.persistence.owner_authorization import SignedOwnerAuthorization
from ent3.persistence.recovery_authority import (
    RecoveryAuthority,
    RecoveryAuthorityError,
    SocketAnchorBackend,
    UnixRecoveryAuthorityServer,
)
from ent3.persistence.recovery_database import (
    PostgresRecoveryTransitionAdapter,
    RecoveryTransitionCoordinator,
)

logger = logging.getLogger("ent3.recovery")
DbName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,62}$")]
KeyId = Annotated[str, StringConstraints(min_length=1, max_length=128)]
LiteralRecoveryService = Literal["ent3_recovery_service"]


class RecoveryDatabaseConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    host: str
    port: int = Field(ge=1, le=65535)
    database: DbName
    username: LiteralRecoveryService = "ent3_recovery_service"
    password_file: Path
    connect_timeout: int = Field(default=5, ge=1, le=30)

    @field_validator("host")
    @classmethod
    def explicit_ip(cls, value: str) -> str:
        try:
            address = ipaddress.ip_address(value)
        except ValueError as exc:
            raise ValueError("database host must be an explicit IP address") from exc
        if address.is_unspecified or address.is_multicast:
            raise ValueError("database host cannot be unspecified or multicast")
        return str(address)


class TransitionPeer(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    uid: int = Field(ge=0, strict=True)
    actor_id: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class RecoveryDaemonConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    authority_id: KeyId
    recovery_key_id: KeyId
    recovery_private_key_file: Path
    state_file: Path
    owner_default_key_id: KeyId
    owner_public_key_files: dict[KeyId, Path]
    owner_authorization_ledger: Path
    database: RecoveryDatabaseConfig
    anchor_socket: Path
    authority_socket: Path
    socket_gid: int = Field(ge=0, strict=True)
    validation_enabled: bool = Field(strict=True)
    validation_uids: list[int]
    transition_peers: list[TransitionPeer] = Field(min_length=1)

    @field_validator("validation_uids")
    @classmethod
    def unique_validation_uids(cls, values: list[int]) -> list[int]:
        if any(uid < 0 for uid in values) or len(values) != len(set(values)):
            raise ValueError("validation UIDs must be unique nonnegative integers")
        return values

    @model_validator(mode="after")
    def consistent_peer_configuration(self) -> RecoveryDaemonConfig:
        if self.validation_enabled != bool(self.validation_uids):
            raise ValueError("validation_enabled must match whether validation_uids is nonempty")
        if 1000 in self.validation_uids:
            raise ValueError("owner UID 1000 cannot be a validation peer")
        transition_uids = [peer.uid for peer in self.transition_peers]
        if len(transition_uids) != len(set(transition_uids)):
            raise ValueError("transition peer UIDs must be unique")
        if set(transition_uids).intersection(self.validation_uids):
            raise ValueError("validation and administrative UIDs must be distinct")
        return self


class RecoveryAuthorityDaemon:
    """Wires the anchor socket, restricted PostgreSQL role, authority and lifecycle coordinator."""

    def __init__(self, config: RecoveryDaemonConfig) -> None:
        self.config = config
        self._validate_paths()
        settings = DatabaseSettings(
            host=config.database.host,
            port=config.database.port,
            database=config.database.database,
            username=config.database.username,
            password_file=config.database.password_file,
            connect_timeout=config.database.connect_timeout,
        )
        self._engine = settings.make_engine(pool_size=2, max_overflow=0)
        self._session_factory = make_session_factory(self._engine)
        private_key = _load_private_key(config.recovery_private_key_file)
        owner_keys = {
            key_id: _load_public_key(path) for key_id, path in config.owner_public_key_files.items()
        }
        if config.owner_default_key_id not in owner_keys:
            raise RecoveryAuthorityError("default owner key is not pinned")
        self._owner_authorization = SignedOwnerAuthorization(
            owner_keys,
            default_key_id=config.owner_default_key_id,
            replay_ledger=config.owner_authorization_ledger,
        )
        database = PostgresRecoveryTransitionAdapter(self._session_factory)
        anchor = SocketAnchorBackend(config.anchor_socket, config.authority_id)
        self._authority = RecoveryAuthority(
            authority_id=config.authority_id,
            key_id=config.recovery_key_id,
            state_path=config.state_file,
            private_key=private_key,
            public_key=private_key.public_key(),
            anchor=anchor,
            owner_authorization=self._owner_authorization,
            owner_public_keys=owner_keys,
            database=database,
        )
        self._database = database
        self._coordinator = RecoveryTransitionCoordinator(
            database=database, authority=self._authority
        )
        self._server: UnixRecoveryAuthorityServer | None = None

    @classmethod
    def from_file(cls, path: Path) -> RecoveryAuthorityDaemon:
        _validate_protected_file(path, owner_uids={0, os.geteuid()}, max_mode=0o640)
        try:
            config = load_daemon_config(path)
        except (OSError, ValueError, ValidationError, tomllib.TOMLDecodeError) as exc:
            raise RecoveryAuthorityError("recovery daemon configuration is invalid") from exc
        return cls(config)

    def start(self) -> None:
        # Checks anchor availability and database state before opening the client socket.
        self._coordinator.reconcile_startup()
        head = self._authority.anchor.head()
        if head.generation > 0:
            current, _record = self._authority.latest_anchored_transition()
            if current.active:
                self._authority.validate_current_state()
        config = self.config
        peers = {peer.uid: peer.actor_id for peer in config.transition_peers}
        if len(peers) != len(config.transition_peers):
            raise RecoveryAuthorityError("transition peer UIDs must be unique")
        if set(peers).intersection(config.validation_uids):
            raise RecoveryAuthorityError("validation and administrative UIDs must be distinct")
        self._server = UnixRecoveryAuthorityServer(
            config.authority_socket,
            self._authority,
            validation_enabled=config.validation_enabled,
            validation_uids=set(config.validation_uids),
            transition_uids=set(peers),
            transition_actors=peers,
            transition_coordinator=self._coordinator,
            socket_mode=0o660,
            socket_gid=config.socket_gid,
        )
        logger.info("recovery authority ready; generation=%d", head.generation)

    def serve(self, stop_event: threading.Event) -> None:
        if self._server is None:
            raise RecoveryAuthorityError("recovery daemon has not passed startup checks")
        server = self._server
        worker = threading.Thread(
            target=server.serve_forever, name="recovery-authority", daemon=True
        )
        worker.start()
        try:
            while worker.is_alive() and not stop_event.wait(0.25):
                continue
        finally:
            server.shutdown()
            worker.join(timeout=5)
            server.close()
            self._server = None
            self._engine.dispose()
            logger.info("recovery authority stopped")

    def _validate_paths(self) -> None:
        _validate_protected_file(
            self.config.database.password_file,
            owner_uids={os.geteuid()},
            max_mode=0o400,
        )
        _validate_protected_file(
            self.config.recovery_private_key_file,
            owner_uids={os.geteuid()},
            max_mode=0o400,
        )
        for path in self.config.owner_public_key_files.values():
            _validate_protected_file(path, owner_uids={0, os.geteuid()}, max_mode=0o644)
        for directory in (
            self.config.state_file.parent,
            self.config.authority_socket.parent,
            self.config.owner_authorization_ledger,
        ):
            if (
                directory.is_symlink()
                or not directory.is_dir()
                or directory.stat().st_uid != os.geteuid()
            ):
                raise RecoveryAuthorityError("recovery service directory owner or type is invalid")
        if stat.S_IMODE(self.config.owner_authorization_ledger.stat().st_mode) & 0o077:
            raise RecoveryAuthorityError("owner authorization ledger permissions are too broad")
        if self.config.state_file.is_symlink() or self.config.anchor_socket.is_symlink():
            raise RecoveryAuthorityError("recovery state and anchor paths cannot be symlinks")


def load_daemon_config(path: Path) -> RecoveryDaemonConfig:
    _validate_protected_file(path, owner_uids={0, os.geteuid()}, max_mode=0o640)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        for field in (
            "recovery_private_key_file",
            "state_file",
            "owner_authorization_ledger",
            "anchor_socket",
            "authority_socket",
        ):
            value = raw.get(field)
            if not isinstance(value, str):
                raise ValueError(f"{field} must be a path string")
            raw[field] = Path(value)
        owner_files = raw.get("owner_public_key_files")
        if not isinstance(owner_files, dict) or any(
            not isinstance(value, str) for value in owner_files.values()
        ):
            raise ValueError("owner_public_key_files must map key IDs to path strings")
        raw["owner_public_key_files"] = {
            key_id: Path(value) for key_id, value in owner_files.items()
        }
        database = raw.get("database")
        if not isinstance(database, dict) or not isinstance(database.get("password_file"), str):
            raise ValueError("database.password_file must be a path string")
        database["password_file"] = Path(database["password_file"])
        return RecoveryDaemonConfig.model_validate(raw)
    except (OSError, ValueError, ValidationError, tomllib.TOMLDecodeError) as exc:
        raise RecoveryAuthorityError("recovery daemon configuration is invalid") from exc


def recovery_service_main(argv: Sequence[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="ent3-recovery-authority")
    subparsers = parser.add_subparsers(dest="operation", required=True)
    serve_parser = subparsers.add_parser("serve")
    serve_parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args(argv)
    daemon: RecoveryAuthorityDaemon | None = None
    stopped = threading.Event()
    previous_handlers: dict[int, object] = {}

    def request_stop(_signum: int, _frame: object) -> None:
        stopped.set()

    try:
        daemon = RecoveryAuthorityDaemon.from_file(args.config)
        daemon.start()
        for signum in (signal.SIGTERM, signal.SIGINT):
            previous_handlers[signum] = signal.signal(signum, request_stop)
        daemon.serve(stopped)
        return 0
    except Exception:
        logger.error("recovery authority startup or service failed")
        return 1
    finally:
        if daemon is not None and daemon._server is not None:
            daemon._server.close()
            daemon._engine.dispose()
        for previous_signum, handler in previous_handlers.items():
            signal.signal(previous_signum, handler)  # type: ignore[arg-type]


def _validate_protected_file(path: Path, *, owner_uids: set[int], max_mode: int) -> None:
    if path.is_symlink():
        raise RecoveryAuthorityError("protected file cannot be a symlink")
    try:
        metadata = path.stat()
    except OSError as exc:
        raise RecoveryAuthorityError("protected file is unavailable") from exc
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid not in owner_uids:
        raise RecoveryAuthorityError("protected file owner or type is invalid")
    if stat.S_IMODE(metadata.st_mode) & ~max_mode:
        raise RecoveryAuthorityError("protected file permissions are too broad")


def _load_private_key(path: Path) -> Ed25519PrivateKey:
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    except (OSError, ValueError, TypeError) as exc:
        raise RecoveryAuthorityError("recovery signing key is unreadable") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise RecoveryAuthorityError("recovery key must use Ed25519")
    return key


def _load_public_key(path: Path) -> Ed25519PublicKey:
    try:
        key = serialization.load_pem_public_key(path.read_bytes())
    except (OSError, ValueError, TypeError) as exc:
        raise RecoveryAuthorityError("owner public key is unreadable") from exc
    if not isinstance(key, Ed25519PublicKey):
        raise RecoveryAuthorityError("owner key must use Ed25519")
    return key
