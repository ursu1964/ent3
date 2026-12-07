"""Encrypted PostgreSQL backup-set creation and read-only retention planning.

This module never writes a plaintext dump. PostgreSQL dump bytes are piped directly to
``age``; canonical manifest bytes exist only in process memory before age encryption.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import hashlib
import ipaddress
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import threading
import tomllib
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol, cast
from uuid import UUID, uuid4

import psycopg
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from ent3.persistence.backup_manifest import (
    MEASURED_RELATIONS,
    BackupManifest,
    RowMeasurement,
    canonical_manifest_bytes,
    sha256_hex,
)
from ent3.persistence.backup_signer import (
    ManifestSignerClient,
    key_id,
    verify_manifest_signature,
)
from ent3.persistence.backup_volume import (
    BackupVolumeGuard,
    directory_fd_mount_id,
    verify_backup_volume_identity,
)


class BackupError(RuntimeError):
    """Backup preflight, integrity, or publication failed closed."""


_LOGGER = logging.getLogger(__name__)
_MIB = 1024 * 1024
_GIB = 1024 * 1024 * 1024
_BACKUP_SET_INODES = 7  # stage directory, dump, signature, manifest, two sums, set index


@dataclass(frozen=True, slots=True)
class CapacityPolicy:
    warning_bytes: int
    maximum_aggregate_bytes: int
    minimum_free_bytes: int
    minimum_free_inodes: int


@dataclass(frozen=True, slots=True)
class AggregateUsage:
    bytes_used: int
    regular_files: int


@dataclass(frozen=True, slots=True)
class CapacityReservation:
    initial_usage_bytes: int
    maximum_output_bytes: int
    warning: bool


def capacity_reservation(
    *,
    aggregate_bytes: int,
    free_bytes: int,
    free_inodes: int,
    policy: CapacityPolicy,
    future_inodes: int = _BACKUP_SET_INODES,
) -> CapacityReservation:
    """Compute a fail-closed output budget that preserves aggregate and free-space limits."""
    if (
        policy.warning_bytes <= 0
        or policy.maximum_aggregate_bytes <= 0
        or policy.warning_bytes > policy.maximum_aggregate_bytes
        or policy.minimum_free_bytes <= 0
        or policy.minimum_free_inodes <= 0
        or future_inodes <= 0
    ):
        raise BackupError("capacity policy is malformed")
    values = (aggregate_bytes, free_bytes, free_inodes, future_inodes)
    if any(value < 0 for value in values):
        raise BackupError("capacity evidence contains a negative value")
    if aggregate_bytes > policy.maximum_aggregate_bytes:
        raise BackupError("aggregate backup storage already exceeds its maximum")
    if free_bytes < policy.minimum_free_bytes:
        raise BackupError("backup filesystem is below the required free-space reserve")
    if free_inodes < policy.minimum_free_inodes + future_inodes:
        raise BackupError("backup filesystem lacks the required free-inode reserve")
    aggregate_budget = policy.maximum_aggregate_bytes - aggregate_bytes
    free_space_budget = free_bytes - policy.minimum_free_bytes
    maximum_output_bytes = min(aggregate_budget, free_space_budget)
    if maximum_output_bytes <= 0:
        raise BackupError("no output capacity remains after required reserves")
    return CapacityReservation(
        initial_usage_bytes=aggregate_bytes,
        maximum_output_bytes=maximum_output_bytes,
        warning=aggregate_bytes >= policy.warning_bytes,
    )


class CapacityGuard:
    """Enforce per-operation byte/inode budgets against an open filesystem descriptor."""

    def __init__(
        self,
        *,
        root_fd: int,
        policy: CapacityPolicy,
        reservation: CapacityReservation,
        capacity_reader: Callable[[int], Any] = os.fstatvfs,
    ) -> None:
        self.root_fd = root_fd
        self.policy = policy
        self.reservation = reservation
        self.capacity_reader = capacity_reader
        self.bytes_written = 0
        self.pending_inodes = _BACKUP_SET_INODES
        self._warning_reported = reservation.warning
        self._root_identity = self._directory_identity(root_fd)
        self._directory_identities: dict[int, tuple[int, int, int]] = {
            root_fd: self._root_identity
        }
        self._output_identities: dict[int, tuple[int, int]] = {}
        self.ensure_capacity(future_inodes=_BACKUP_SET_INODES)

    @classmethod
    def prepare(
        cls,
        root_fd: int,
        config: BackupConfig,
        *,
        capacity_reader: Callable[[int], Any] = os.fstatvfs,
    ) -> CapacityGuard:
        policy = CapacityPolicy(
            warning_bytes=config.aggregate_warning_bytes,
            maximum_aggregate_bytes=config.aggregate_max_bytes,
            minimum_free_bytes=config.minimum_free_after_bytes,
            minimum_free_inodes=config.minimum_free_inodes,
        )
        usage = scan_aggregate_usage(root_fd)
        try:
            stats = capacity_reader(root_fd)
        except OSError as exc:
            raise BackupError("backup filesystem capacity is unavailable") from exc
        free_bytes = int(stats.f_bavail) * int(stats.f_frsize)
        reservation = capacity_reservation(
            aggregate_bytes=usage.bytes_used,
            free_bytes=free_bytes,
            free_inodes=int(stats.f_favail),
            policy=policy,
        )
        if reservation.warning:
            _LOGGER.warning(
                "aggregate backup storage reached warning threshold: %d bytes",
                usage.bytes_used,
            )
        return cls(
            root_fd=root_fd,
            policy=policy,
            reservation=reservation,
            capacity_reader=capacity_reader,
        )

    @property
    def remaining_output_bytes(self) -> int:
        return self.reservation.maximum_output_bytes - self.bytes_written

    def ensure_capacity(self, *, next_bytes: int = 0, future_inodes: int = 0) -> None:
        if next_bytes < 0 or future_inodes < 0:
            raise BackupError("negative capacity reservation is invalid")
        if self.bytes_written + next_bytes > self.reservation.maximum_output_bytes:
            raise BackupError("backup output would exceed the reserved aggregate capacity")
        try:
            stats = self.capacity_reader(self.root_fd)
        except OSError as exc:
            raise BackupError("backup filesystem capacity is unavailable") from exc
        free_bytes = int(stats.f_bavail) * int(stats.f_frsize)
        free_inodes = int(stats.f_favail)
        if int(stats.f_frsize) <= 0:
            raise BackupError("backup filesystem reports an invalid fragment size")
        if free_bytes < self.policy.minimum_free_bytes + next_bytes:
            raise BackupError("backup output would breach the free-space reserve")
        if free_inodes < self.policy.minimum_free_inodes + future_inodes:
            raise BackupError("backup operation would breach the free-inode reserve")

    def write(self, fd: int, payload: bytes | memoryview) -> None:
        self._verify_output_descriptor(fd)
        view = memoryview(payload)
        while view:
            self.ensure_capacity(next_bytes=len(view))
            try:
                written = os.write(fd, view)
            except InterruptedError:
                continue
            except OSError as exc:
                if exc.errno in {errno.ENOSPC, errno.EDQUOT}:
                    raise BackupError("backup filesystem ran out of reserved capacity") from exc
                raise
            if written <= 0:
                raise BackupError("backup output write made no progress")
            self.bytes_written += written
            view = view[written:]
            self.ensure_capacity()

    def register_directory(self, fd: int) -> None:
        metadata = os.fstat(fd)
        identity = self._directory_identity(fd)
        if (
            not stat.S_ISDIR(metadata.st_mode)
            or metadata.st_uid != os.geteuid()
            or stat.S_IMODE(metadata.st_mode) != 0o700
            or metadata.st_dev != os.fstat(self.root_fd).st_dev
            or identity[2] != self._root_identity[2]
        ):
            raise BackupError("staging descriptor is outside the pinned backup filesystem")
        self._directory_identities[fd] = identity

    def register_output(self, fd: int, directory_fd: int) -> None:
        expected_directory = self._directory_identities.get(directory_fd)
        if (
            expected_directory is None
            or self._directory_identity(directory_fd) != expected_directory
        ):
            raise BackupError("output parent is not a registered pinned backup directory")
        metadata = os.fstat(fd)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_nlink != 1
            or metadata.st_uid != os.geteuid()
            or stat.S_IMODE(metadata.st_mode) != 0o600
            or metadata.st_dev != expected_directory[0]
            or directory_fd_mount_id(fd) != expected_directory[2]
        ):
            raise BackupError("output descriptor is not bound to the pinned backup directory")
        self._output_identities[fd] = (metadata.st_dev, metadata.st_ino)

    def close_output(self, fd: int) -> None:
        self._output_identities.pop(fd, None)
        os.close(fd)

    def _verify_output_descriptor(self, fd: int) -> None:
        expected = self._output_identities.get(fd)
        if expected is None:
            raise BackupError("subprocess output descriptor is not registered")
        metadata = os.fstat(fd)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_nlink != 1
            or (metadata.st_dev, metadata.st_ino) != expected
            or metadata.st_dev != self._root_identity[0]
        ):
            raise BackupError("subprocess output descriptor changed identity")

    @staticmethod
    def _directory_identity(fd: int) -> tuple[int, int, int]:
        metadata = os.fstat(fd)
        if not stat.S_ISDIR(metadata.st_mode):
            raise BackupError("capacity descriptor is not a directory")
        return metadata.st_dev, metadata.st_ino, directory_fd_mount_id(fd)

    def before_inode_creation(self) -> None:
        if self.pending_inodes <= 0:
            raise BackupError("backup set inode reservation was exhausted")
        self.ensure_capacity(future_inodes=self.pending_inodes)

    def inode_created(self) -> None:
        if self.pending_inodes <= 0:
            raise BackupError("backup set created more inodes than reserved")
        self.pending_inodes -= 1

    def verify_complete(self) -> AggregateUsage:
        if self.pending_inodes != 0:
            raise BackupError("backup set did not use its complete inode reservation")
        usage = scan_aggregate_usage(self.root_fd)
        if usage.bytes_used > self.policy.maximum_aggregate_bytes:
            raise BackupError("aggregate backup storage exceeded its maximum")
        if usage.bytes_used != self.reservation.initial_usage_bytes + self.bytes_written:
            raise BackupError("aggregate backup storage changed unexpectedly during execution")
        self.ensure_capacity()
        self._warn_if_threshold(usage)
        return usage

    def verify_progress(self) -> AggregateUsage:
        usage = scan_aggregate_usage(self.root_fd)
        if usage.bytes_used > self.policy.maximum_aggregate_bytes:
            raise BackupError("aggregate backup storage exceeded its maximum")
        if usage.bytes_used != self.reservation.initial_usage_bytes + self.bytes_written:
            raise BackupError("backup output grew outside the bounded writer")
        self.ensure_capacity()
        self._warn_if_threshold(usage)
        return usage

    def _warn_if_threshold(self, usage: AggregateUsage) -> None:
        if usage.bytes_used >= self.policy.warning_bytes and not self._warning_reported:
            _LOGGER.warning(
                "aggregate backup storage reached warning threshold: %d bytes",
                usage.bytes_used,
            )
            self._warning_reported = True


class BackupTarget(BaseModel):
    """Explicit, credential-file-only PostgreSQL connection target."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    host: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    port: Annotated[int, Field(ge=1, le=65535)]
    database: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,62}$")]
    username: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,62}$")]
    password_file: Path

    @field_validator("host")
    @classmethod
    def require_literal_host(cls, value: str) -> str:
        try:
            address = ipaddress.ip_address(value)
        except ValueError as exc:
            raise ValueError("database target host must be an explicit IP address") from exc
        if address.is_unspecified or address.is_multicast:
            raise ValueError("database target host cannot be unspecified or multicast")
        return str(address)

    def validate_approved_target(
        self, *, approved_host: str, approved_port: int, approved_database: str
    ) -> None:
        if (self.host, self.port, self.database) != (
            approved_host,
            approved_port,
            approved_database,
        ):
            raise BackupError("database target differs from the explicit approved target")
        _check_password_file(self.password_file)


class BackupConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    target: BackupTarget
    approved_host: str
    approved_port: Annotated[int, Field(ge=1, le=65535)]
    approved_database: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,62}$")]
    backup_mountpoint: Path
    backup_root: Path
    expected_filesystem_type: Literal["ext4"]
    expected_filesystem_uuid: str | None = None
    expected_mapper_name: Literal["ent3-backup-vault"]
    expected_luks_type: Literal["LUKS2"]
    expected_luks_uuid: str | None = None
    expected_partition_partuuid: str
    expected_disk_by_id: Literal["/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907"]
    expected_mount_options: Literal["rw,nodev,nosuid,noexec"]
    expected_service_uid: Literal[993]
    expected_service_gid: Literal[980]
    minimum_free_after_bytes: Literal[214748364800]
    minimum_free_inodes: Literal[10000]
    aggregate_warning_bytes: Literal[53687091200]
    aggregate_max_bytes: Literal[107374182400]
    retention_days: Literal[14]
    automatic_deletion: Literal[False]
    automatic_scheduling: Literal[False]
    age_recipient_file: Path
    signer_socket: Path
    manifest_public_key_file: Path
    expected_signer_key_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    pg_dump_binary: str = "pg_dump"
    pg_restore_binary: str = "pg_restore"
    psql_binary: str = "psql"
    age_binary: str = "age"
    require_quiescent: bool = True

    @field_validator("expected_filesystem_uuid", "expected_luks_uuid")
    @classmethod
    def canonical_optional_uuid(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            return str(UUID(value))
        except ValueError as exc:
            raise ValueError("configured storage UUID is malformed") from exc

    @field_validator("expected_partition_partuuid")
    @classmethod
    def canonical_partition_uuid(cls, value: str) -> str:
        try:
            canonical = str(UUID(value))
        except ValueError as exc:
            raise ValueError("configured partition PARTUUID is malformed") from exc
        if canonical != "4dec5dac-a0a7-4f2c-8f47-ca4d6a563e93":
            raise ValueError("configured partition PARTUUID is not the approved target")
        return canonical

    @field_validator("approved_host")
    @classmethod
    def approved_host_is_literal(cls, value: str) -> str:
        try:
            return str(ipaddress.ip_address(value))
        except ValueError as exc:
            raise ValueError("approved host must be an explicit IP address") from exc

    def validate_runtime(self) -> None:
        self.target.validate_approved_target(
            approved_host=self.approved_host,
            approved_port=self.approved_port,
            approved_database=self.approved_database,
        )
        if not self.backup_root.is_dir() or self.backup_root.is_symlink():
            raise BackupError("backup root must be a pre-existing non-symlink directory")
        if stat.S_IMODE(self.backup_root.stat().st_mode) & 0o077:
            raise BackupError("backup root must not be accessible to group or other users")
        if not self.age_recipient_file.is_file() or self.age_recipient_file.is_symlink():
            raise BackupError("age recipient file is unavailable or unsafe")
        recipient = self.age_recipient_file.read_text(encoding="ascii").strip()
        if not recipient.startswith("age1") or len(recipient) > 160:
            raise BackupError("age recipient file does not contain one bounded age recipient")
        if (
            not self.manifest_public_key_file.is_file()
            or self.manifest_public_key_file.is_symlink()
        ):
            raise BackupError("pinned manifest public key is unavailable or unsafe")

    def validate_operational(self) -> None:
        """Reject review templates until all provisioned storage UUIDs are pinned."""
        if self.backup_mountpoint != Path("/srv/ent3-backups"):
            raise BackupError("backup mountpoint differs from the approved path")
        if self.backup_root != Path("/srv/ent3-backups/postgres"):
            raise BackupError("backup root differs from the approved path")
        if self.expected_filesystem_uuid is None or self.expected_luks_uuid is None:
            raise BackupError("storage UUIDs are unset; operational backup is disabled")
        if self.expected_filesystem_uuid == self.expected_luks_uuid:
            raise BackupError("filesystem and LUKS UUIDs must be distinct")


@dataclass(frozen=True, slots=True)
class SnapshotEvidence:
    snapshot_id: str
    database: str
    database_host: str
    database_port: int
    server_version: str
    server_version_num: int
    database_size_bytes: int
    alembic_revision: str
    started_at: datetime
    consistency: str
    measurements: Mapping[str, RowMeasurement]


@dataclass(frozen=True, slots=True)
class BackupRoleProfile:
    flags: tuple[bool, bool, bool, bool, bool, bool]
    connectable_databases: frozenset[str]
    memberships: frozenset[str]
    schema_usage: bool
    schema_create: bool
    table_write_privileges: tuple[tuple[str, str], ...]
    sequence_write_privileges: tuple[tuple[str, str], ...]
    function_execute_privileges: tuple[str, ...]
    owned_objects: tuple[str, ...]


class BackupBackend(Protocol):
    def preflight(self) -> Mapping[str, str]: ...

    def snapshot(self) -> AbstractContextManager[SnapshotEvidence]: ...

    def dump_encrypted(
        self, evidence: SnapshotEvidence, destination_fd: int, capacity: CapacityGuard
    ) -> tuple[int, int]: ...

    def encrypt_manifest(
        self, manifest: bytes, destination_fd: int, capacity: CapacityGuard
    ) -> int: ...


@dataclass(frozen=True, slots=True)
class BackupResult:
    backup_id: UUID
    published_path: Path
    manifest: BackupManifest


class PostgresAgeBackend:
    """Production PostgreSQL snapshot and age-stream backend."""

    def __init__(self, config: BackupConfig) -> None:
        self.config = config

    def preflight(self) -> Mapping[str, str]:
        self.config.validate_runtime()
        versions: dict[str, str] = {}
        utilities = (
            ("pg_dump", self.config.pg_dump_binary),
            ("pg_restore", self.config.pg_restore_binary),
            ("psql", self.config.psql_binary),
            ("age", self.config.age_binary),
        )
        for label, executable in utilities:
            resolved = shutil.which(executable)
            if resolved is None:
                raise BackupError(f"required utility is unavailable: {label}")
            try:
                completed = subprocess.run(
                    [resolved, "--version"],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"},
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise BackupError(f"required utility version check failed: {label}") from exc
            if completed.returncode != 0:
                raise BackupError(f"required utility version check failed: {label}")
            versions[label] = _safe_version(completed.stdout or completed.stderr)
        for label in ("pg_dump", "pg_restore", "psql"):
            if re.search(r"\b18(?:\.|\s)", versions[label]) is None:
                raise BackupError(f"{label} must be a PostgreSQL 18 client utility")
        return versions

    @contextmanager
    def snapshot(self) -> Iterator[SnapshotEvidence]:
        self.config.validate_runtime()
        password = _read_password(self.config.target.password_file)
        try:
            connection = psycopg.connect(
                host=self.config.target.host,
                port=self.config.target.port,
                dbname=self.config.target.database,
                user=self.config.target.username,
                password=password,
                connect_timeout=5,
                application_name="ent3-backup",
                autocommit=True,
            )
        except psycopg.Error as exc:
            raise BackupError("explicit backup database connection failed") from exc
        try:
            connection.execute("BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            started_at = datetime.now(UTC)
            verify_backup_role_boundary(connection)
            if self.config.require_quiescent:
                quiescent_row = connection.execute(
                    """SELECT count(*) FROM pg_catalog.pg_stat_activity
                    WHERE datname=current_database() AND backend_type='client backend'
                      AND pid <> pg_backend_pid()"""
                ).fetchone()
                if quiescent_row is None:
                    raise BackupError("database quiescence could not be verified")
                other_sessions = quiescent_row[0]
                if other_sessions:
                    raise BackupError("initial backup requires a verified quiescent database")
            snapshot_id = _fetch_one(connection, "SELECT pg_export_snapshot()")[0]
            database, server_version, server_version_num, database_size_bytes = _fetch_one(
                connection,
                "SELECT current_database(), current_setting('server_version'), "
                "current_setting('server_version_num')::integer, "
                "pg_catalog.pg_database_size(current_database())",
            )
            revision_row = _fetch_one(
                connection, "SELECT pg_catalog.to_regclass('public.alembic_version')"
            )[0]
            if revision_row is None:
                raise BackupError("target database has no Alembic revision record")
            revision = _fetch_one(connection, "SELECT version_num FROM public.alembic_version")[0]
            measurements = _measure_relations(connection)
            yield SnapshotEvidence(
                snapshot_id=snapshot_id,
                database=database,
                database_host=self.config.target.host,
                database_port=self.config.target.port,
                server_version=server_version,
                server_version_num=server_version_num,
                database_size_bytes=database_size_bytes,
                alembic_revision=revision,
                started_at=started_at,
                consistency=(
                    "verified_quiescent_snapshot"
                    if self.config.require_quiescent
                    else "exported_snapshot"
                ),
                measurements=measurements,
            )
            connection.execute("COMMIT")
        except Exception:
            try:
                connection.execute("ROLLBACK")
            except psycopg.Error:
                pass
            raise
        finally:
            connection.close()

    def dump_encrypted(
        self, evidence: SnapshotEvidence, destination_fd: int, capacity: CapacityGuard
    ) -> tuple[int, int]:
        self.config.target.validate_approved_target(
            approved_host=self.config.approved_host,
            approved_port=self.config.approved_port,
            approved_database=self.config.approved_database,
        )
        dump_binary = shutil.which(self.config.pg_dump_binary)
        age_binary = shutil.which(self.config.age_binary)
        if dump_binary is None or age_binary is None:
            raise BackupError("pg_dump or age is unavailable")
        password_env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "LC_ALL": "C",
            "PGPASSFILE": str(self.config.target.password_file),
        }
        dump_arguments = [
            dump_binary,
            "--no-password",
            "--host",
            self.config.target.host,
            "--port",
            str(self.config.target.port),
            "--username",
            self.config.target.username,
            "--dbname",
            self.config.target.database,
            "--format=custom",
            "--file=-",
            f"--snapshot={evidence.snapshot_id}",
        ]
        age_arguments = [
            age_binary,
            "--encrypt",
            "--recipients-file",
            str(self.config.age_recipient_file),
        ]
        dump_process: subprocess.Popen[bytes] | None = None
        age_process: subprocess.Popen[bytes] | None = None
        plaintext_size = [0]
        pump_errors: list[BaseException] = []
        pump_thread: threading.Thread | None = None
        try:
            dump_process = subprocess.Popen(
                dump_arguments,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=password_env,
            )
            if dump_process.stdout is None:
                raise BackupError("pg_dump pipe could not be established")
            age_process = subprocess.Popen(
                age_arguments,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={"PATH": password_env["PATH"], "LC_ALL": "C"},
            )
            if age_process.stdin is None or age_process.stdout is None:
                raise BackupError("age pipe could not be established")

            def pump_dump_stream() -> None:
                try:
                    assert dump_process is not None and dump_process.stdout is not None
                    assert age_process is not None and age_process.stdin is not None
                    while chunk := dump_process.stdout.read(64 * 1024):
                        age_process.stdin.write(chunk)
                        plaintext_size[0] += len(chunk)
                    age_process.stdin.close()
                except BaseException as exc:
                    pump_errors.append(exc)
                    if age_process is not None and age_process.stdin is not None:
                        try:
                            age_process.stdin.close()
                        except OSError:
                            pass

            pump_thread = threading.Thread(target=pump_dump_stream, daemon=True)
            pump_thread.start()
            while True:
                remaining = capacity.remaining_output_bytes
                read_size = min(64 * 1024, max(1, remaining))
                chunk = age_process.stdout.read(read_size)
                if not chunk:
                    break
                capacity.write(destination_fd, chunk)
            pump_thread.join()
            age_process.stdout.close()
            dump_process.stdout.close()
            age_status = age_process.wait()
            dump_status = dump_process.wait()
            os.fsync(destination_fd)
            if pump_errors:
                raise BackupError("pg_dump stream failed while encrypting backup") from (
                    pump_errors[0]
                )
            if dump_status != 0 or age_status != 0:
                raise BackupError("pg_dump or age exited unsuccessfully")
            if os.fstat(destination_fd).st_size <= 0:
                raise BackupError("encrypted dump output is empty")
            if plaintext_size[0] <= 0:
                raise BackupError("pg_dump produced an empty archive")
            return 0, plaintext_size[0]
        except BaseException:
            for process in (age_process, dump_process):
                _terminate_subprocess(process)
            if pump_thread is not None:
                pump_thread.join()
            for stream in (
                dump_process.stdout if dump_process is not None else None,
                age_process.stdin if age_process is not None else None,
                age_process.stdout if age_process is not None else None,
            ):
                if stream is not None:
                    stream.close()
            raise

    def encrypt_manifest(
        self, manifest: bytes, destination_fd: int, capacity: CapacityGuard
    ) -> int:
        age_binary = shutil.which(self.config.age_binary)
        if age_binary is None:
            raise BackupError("age is unavailable")
        process: subprocess.Popen[bytes] | None = None
        input_errors: list[BaseException] = []
        writer: threading.Thread | None = None
        try:
            process = subprocess.Popen(
                [
                    age_binary,
                    "--encrypt",
                    "--recipients-file",
                    str(self.config.age_recipient_file),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"},
            )
            if process.stdin is None or process.stdout is None:
                raise BackupError("age manifest pipes could not be established")

            def feed_manifest() -> None:
                try:
                    assert process is not None and process.stdin is not None
                    process.stdin.write(manifest)
                    process.stdin.close()
                except BaseException as exc:
                    input_errors.append(exc)
                    if process is not None and process.stdin is not None:
                        try:
                            process.stdin.close()
                        except OSError:
                            pass

            writer = threading.Thread(target=feed_manifest, daemon=True)
            writer.start()
            while True:
                remaining = capacity.remaining_output_bytes
                chunk = process.stdout.read(min(64 * 1024, max(1, remaining)))
                if not chunk:
                    break
                capacity.write(destination_fd, chunk)
            writer.join()
            process.stdout.close()
            result = process.wait()
            os.fsync(destination_fd)
            if input_errors:
                raise BackupError("age manifest input failed") from input_errors[0]
            if result != 0 or os.fstat(destination_fd).st_size == 0:
                raise BackupError("age failed to encrypt the manifest")
            return 0
        except BaseException:
            _terminate_subprocess(process)
            if writer is not None:
                writer.join()
            if process is not None:
                for stream in (process.stdin, process.stdout):
                    if stream is not None:
                        stream.close()
            raise


def _terminate_subprocess(process: subprocess.Popen[bytes] | None) -> None:
    if process is None or process.poll() is not None:
        return
    try:
        process.terminate()
    except OSError:
        pass
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except OSError:
            pass
        process.wait()


class BackupService:
    """Stage and atomically publish a complete encrypted backup set."""

    def __init__(
        self,
        *,
        config: BackupConfig,
        backend: BackupBackend,
        signer: ManifestSignerClient,
        public_key: Ed25519PublicKey,
        capacity_factory: Callable[[int, BackupConfig], CapacityGuard] | None = None,
    ) -> None:
        self.config = config
        self.backend = backend
        self.signer = signer
        self.public_key = public_key
        self.capacity_factory = capacity_factory or CapacityGuard.prepare
        if key_id(public_key) != config.expected_signer_key_id:
            raise BackupError("configured manifest public key does not match its pin")

    def create(self, *, backup_id: UUID | None = None) -> BackupResult:
        del backup_id
        raise BackupError("operational backup execution is disabled pending MNT-I04 acceptance")

    def _create_synthetic_for_test(self, *, backup_id: UUID | None = None) -> BackupResult:
        """Explicit isolated-test seam; never used by the operational CLI or systemd unit."""
        if isinstance(self.backend, PostgresAgeBackend):
            raise BackupError("synthetic test seam cannot execute the PostgreSQL backend")
        with BackupVolumeGuard.open_test_root(self.config.backup_root) as guard:
            return self._create_with_guard(guard, backup_id=backup_id, synthetic_test_only=True)

    def _create_with_guard(
        self,
        guard: BackupVolumeGuard,
        *,
        backup_id: UUID | None = None,
        synthetic_test_only: bool = False,
    ) -> BackupResult:
        """Internal descriptor writer; production use requires accepted MNT-I04 integration."""
        if guard.backup_root != self.config.backup_root:
            raise BackupError("pinned backup root differs from configured destination")
        if not guard.identity_verified and not synthetic_test_only:
            raise BackupError("backup volume guard lacks verified mount identity")
        if isinstance(self.backend, PostgresAgeBackend):
            raise BackupError(
                "PostgreSQL backup remains disabled pending MNT-I04 acceptance"
            )
        self.config.validate_runtime()
        versions = dict(self.backend.preflight())
        target_id = backup_id or uuid4()
        final_name = str(target_id)
        final_path = self.config.backup_root / final_name
        root_fd = guard.root_fd
        guard.revalidate()
        with _exclusive_job_lock_fd(root_fd):
            capacity = self.capacity_factory(root_fd, self.config)
            if _entry_exists(root_fd, final_name):
                raise BackupError("backup ID already exists; existing backup was preserved")
            staging_name = f".staging-{target_id}-{uuid4().hex}"
            capacity.before_inode_creation()
            os.mkdir(staging_name, 0o700, dir_fd=root_fd)
            capacity.inode_created()
            try:
                stage_fd = os.open(
                    staging_name,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=root_fd,
                )
            except Exception:
                _remove_unpinned_stage_if_owned(root_fd, staging_name)
                raise
            published = False
            try:
                capacity.register_directory(stage_fd)
                guard.revalidate()
                dump_name = f"{target_id}.dump.age"
                manifest_cipher_name = f"{target_id}.manifest.json.age"
                signature_name = f"{target_id}.manifest.json.sig"
                with self.backend.snapshot() as evidence:
                    guard.revalidate()
                    dump_fd = _open_output_at(stage_fd, dump_name, capacity)
                    try:
                        dump_exit, dump_plaintext_size = self.backend.dump_encrypted(
                            evidence, dump_fd, capacity
                        )
                        os.fsync(dump_fd)
                        dump_metadata = os.fstat(dump_fd)
                    finally:
                        capacity.close_output(dump_fd)
                    guard.revalidate()
                    capacity.verify_progress()
                    if dump_exit != 0 or dump_metadata.st_size <= 0:
                        raise BackupError("encrypted dump is incomplete")
                    dump_size = dump_metadata.st_size
                    dump_digest = _file_sha256_at(stage_fd, dump_name)
                    recipient = self.config.age_recipient_file.read_text(encoding="ascii").strip()
                    recipient_fingerprint = sha256_hex(recipient.encode("ascii"))
                    completed_at = datetime.now(UTC)
                    manifest = BackupManifest(
                        manifest_schema="ent3.backup-manifest.v1",
                        backup_id=target_id,
                        database=evidence.database,
                        database_host=evidence.database_host,
                        database_port=evidence.database_port,
                        server_version=evidence.server_version,
                        server_version_num=evidence.server_version_num,
                        alembic_revision=evidence.alembic_revision,
                        started_at=evidence.started_at,
                        completed_at=completed_at,
                        consistency=evidence.consistency,  # type: ignore[arg-type]
                        dump_filename=dump_name,
                        dump_plaintext_size=dump_plaintext_size,
                        dump_size=dump_size,
                        dump_sha256=dump_digest,
                        recipient_fingerprint=recipient_fingerprint,
                        signer_key_id=self.config.expected_signer_key_id,
                        tool_versions=versions,
                        measurements=dict(evidence.measurements),
                        dump_exit_status=cast(Literal[0], dump_exit),
                        manifest_encrypt_exit_status=0,
                    )
                    canonical = canonical_manifest_bytes(manifest)
                    signature = self.signer.sign(canonical)
                    verify_manifest_signature(
                        canonical,
                        signature,
                        self.public_key,
                        expected_key_id=self.config.expected_signer_key_id,
                    )
                    guard.revalidate()
                    _write_file_at(stage_fd, signature_name, signature, capacity)
                    manifest_fd = _open_output_at(stage_fd, manifest_cipher_name, capacity)
                    try:
                        manifest_exit = self.backend.encrypt_manifest(
                            canonical, manifest_fd, capacity
                        )
                        os.fsync(manifest_fd)
                        manifest_metadata = os.fstat(manifest_fd)
                    finally:
                        capacity.close_output(manifest_fd)
                    capacity.verify_progress()
                    if (
                        manifest_exit != 0
                        or manifest_metadata.st_size <= 0
                    ):
                        raise BackupError("encrypted manifest is incomplete")
                    manifest_cipher_digest = _file_sha256_at(stage_fd, manifest_cipher_name)
                    if _file_sha256_at(stage_fd, dump_name) != dump_digest:
                        raise BackupError("encrypted dump changed before publication")
                    _write_checksum_at(
                        stage_fd,
                        f"{dump_name}.sha256",
                        dump_digest,
                        dump_name,
                        capacity,
                    )
                    _write_checksum_at(
                        stage_fd,
                        f"{manifest_cipher_name}.sha256",
                        manifest_cipher_digest,
                        manifest_cipher_name,
                        capacity,
                    )
                    # The detached signature covers the canonical manifest with the dump hash.
                    # The outer ciphertext hash is stored in the set index and checksum file.
                    _write_file_at(
                        stage_fd,
                        "set.json",
                        _canonical_set_index(
                            target_id, manifest_cipher_name, manifest_cipher_digest
                        ),
                        capacity,
                    )
                guard.revalidate()
                capacity.verify_complete()
                os.fsync(stage_fd)
                guard.revalidate()
                _rename_noreplace(root_fd, staging_name, root_fd, final_name)
                published = True
                os.fsync(root_fd)
                guard.revalidate()
                capacity.verify_complete()
                return BackupResult(target_id, final_path, manifest)
            except BaseException:
                if not published:
                    _remove_staging_at(root_fd, staging_name, stage_fd)
                raise
            finally:
                os.close(stage_fd)

def verify_ciphertext(path: Path, expected_digest: str) -> None:
    """Reject missing, empty, modified, or symlinked encrypted artifacts."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
        raise BackupError("encrypted artifact is missing or unsafe")
    if _file_sha256(path) != expected_digest:
        raise BackupError("encrypted artifact SHA-256 verification failed")


def _fetch_one(connection: psycopg.Connection[object], query: Any) -> tuple[Any, ...]:
    row = connection.execute(query).fetchone()
    if row is None:
        raise BackupError("required database metadata is unavailable")
    return cast(tuple[Any, ...], row)


def verify_backup_role_boundary(connection: psycopg.Connection[object]) -> None:
    """Fail closed unless the login has the exact cluster/database backup boundary."""
    role_flags = _fetch_one(
        connection,
        """SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolinherit, rolbypassrls
        FROM pg_catalog.pg_roles WHERE rolname=current_user""",
    )
    connectable = frozenset(
        cast(str, cast(tuple[Any, ...], row)[0])
        for row in connection.execute(
            """SELECT datname FROM pg_catalog.pg_database
            WHERE datallowconn
              AND pg_catalog.has_database_privilege(current_user, oid, 'CONNECT')"""
        ).fetchall()
    )
    memberships = frozenset(
        cast(str, cast(tuple[Any, ...], row)[0])
        for row in connection.execute(
            """SELECT r.rolname FROM pg_catalog.pg_roles AS r
            WHERE r.rolname <> current_user
              AND pg_catalog.pg_has_role(current_user, r.oid, 'MEMBER')"""
        ).fetchall()
    )
    schema_usage, schema_create = _fetch_one(
        connection,
        "SELECT pg_catalog.has_schema_privilege(current_user, 'ent3', 'USAGE'), "
        "pg_catalog.has_schema_privilege(current_user, 'ent3', 'CREATE')",
    )
    table_writes = cast(
        tuple[tuple[str, str], ...],
        tuple(
            connection.execute(
                """SELECT c.relname, p.privilege_type
            FROM pg_catalog.pg_class AS c
            JOIN pg_catalog.pg_namespace AS n ON n.oid=c.relnamespace
            CROSS JOIN (VALUES ('INSERT'),('UPDATE'),('DELETE'),('TRUNCATE')) AS p(privilege_type)
            WHERE n.nspname='ent3' AND c.relkind IN ('r','p')
              AND pg_catalog.has_table_privilege(current_user,c.oid,p.privilege_type)
            ORDER BY c.relname,p.privilege_type"""
            ).fetchall()
        ),
    )
    sequence_writes = cast(
        tuple[tuple[str, str], ...],
        tuple(
            connection.execute(
                """SELECT c.relname, p.privilege_type
            FROM pg_catalog.pg_class AS c
            JOIN pg_catalog.pg_namespace AS n ON n.oid=c.relnamespace
            CROSS JOIN (VALUES ('USAGE'),('UPDATE')) AS p(privilege_type)
            WHERE n.nspname='ent3' AND c.relkind='S'
              AND pg_catalog.has_sequence_privilege(current_user,c.oid,p.privilege_type)
            ORDER BY c.relname,p.privilege_type"""
            ).fetchall()
        ),
    )
    function_exec = tuple(
        cast(str, cast(tuple[Any, ...], row)[0])
        for row in connection.execute(
            """SELECT p.oid::regprocedure::text
            FROM pg_catalog.pg_proc AS p
            JOIN pg_catalog.pg_namespace AS n ON n.oid=p.pronamespace
            WHERE n.nspname='ent3'
              AND pg_catalog.has_function_privilege(current_user,p.oid,'EXECUTE')
            ORDER BY p.oid::regprocedure::text"""
        ).fetchall()
    )
    owned_objects = tuple(
        cast(str, cast(tuple[Any, ...], row)[0])
        for row in connection.execute(
            """SELECT object_name FROM (
                SELECT 'database:' || datname AS object_name
                FROM pg_catalog.pg_database WHERE pg_get_userbyid(datdba)=current_user
                UNION ALL
                SELECT 'schema:' || nspname FROM pg_catalog.pg_namespace
                WHERE nspname='ent3' AND pg_get_userbyid(nspowner)=current_user
                UNION ALL
                SELECT 'relation:' || c.oid::regclass::text FROM pg_catalog.pg_class AS c
                JOIN pg_catalog.pg_namespace AS n ON n.oid=c.relnamespace
                WHERE n.nspname='ent3' AND pg_get_userbyid(c.relowner)=current_user
                UNION ALL
                SELECT 'function:' || p.oid::regprocedure::text FROM pg_catalog.pg_proc AS p
                JOIN pg_catalog.pg_namespace AS n ON n.oid=p.pronamespace
                WHERE n.nspname='ent3' AND pg_get_userbyid(p.proowner)=current_user
            ) AS owned ORDER BY object_name"""
        ).fetchall()
    )
    profile = BackupRoleProfile(
        flags=cast(tuple[bool, bool, bool, bool, bool, bool], role_flags),
        connectable_databases=connectable,
        memberships=memberships,
        schema_usage=cast(bool, schema_usage),
        schema_create=cast(bool, schema_create),
        table_write_privileges=table_writes,
        sequence_write_privileges=sequence_writes,
        function_execute_privileges=function_exec,
        owned_objects=owned_objects,
    )
    validate_backup_role_profile(profile, current_database=connection.info.dbname)


def validate_backup_role_profile(profile: BackupRoleProfile, *, current_database: str) -> None:
    if profile.flags != (True, False, False, False, False, True):
        raise BackupError("backup role flags differ from the restricted BYPASSRLS login profile")
    if profile.connectable_databases != frozenset({current_database}):
        raise BackupError("backup role has effective CONNECT outside the explicit target database")
    if profile.memberships:
        raise BackupError("backup role inherits or can assume another role")
    if not profile.schema_usage or profile.schema_create:
        raise BackupError("backup role schema privileges are unsafe")
    if profile.table_write_privileges or profile.sequence_write_privileges:
        raise BackupError("backup role has effective data mutation privileges")
    if profile.function_execute_privileges:
        raise BackupError("backup role has effective ENT3 function execution privileges")
    if profile.owned_objects:
        raise BackupError("backup role owns database objects")


def validate_restore_target(
    target: BackupTarget, *, source: BackupTarget, allowed_restore_roles: frozenset[str]
) -> None:
    """Validate an explicit disposable scratch target before any restore command is built."""
    if target.database == source.database or target.database == "ent3_dev":
        raise BackupError("restore target must differ from source and ent3_dev")
    if re.fullmatch(r"ent3_restore_[a-z0-9_]{8,40}", target.database) is None:
        raise BackupError("restore target must use the dedicated ent3_restore_ prefix")
    if (target.host, target.port) != (source.host, source.port):
        raise BackupError("restore target must match the explicitly approved PostgreSQL endpoint")
    if target.username not in allowed_restore_roles:
        raise BackupError("restore target role is not in the explicit restore allowlist")
    _check_password_file(target.password_file)


def verify_scratch_database_isolation(
    *, public_connect: bool, connectable_roles: frozenset[str], allowed_roles: frozenset[str]
) -> None:
    if public_connect or not connectable_roles or not connectable_roles <= allowed_roles:
        raise BackupError("scratch database CONNECT ACL is not isolated")


@dataclass(frozen=True, slots=True)
class RetentionInput:
    backup_id: UUID
    completed_at: datetime
    verified_complete: bool


@dataclass(frozen=True, slots=True)
class RetentionDecision:
    backup_id: UUID
    eligible: bool
    held: bool
    reason: str
    age_days: float


def retention_preview(
    backup_sets: Sequence[RetentionInput],
    *,
    now: datetime,
    holds: frozenset[UUID],
    retention: timedelta = timedelta(days=14),
) -> tuple[RetentionDecision, ...]:
    """Return preview-only hold-aware retention decisions; never deletes backup data."""
    if now.tzinfo is None or now.utcoffset() is None or retention <= timedelta(0):
        raise ValueError("retention preview requires an aware time and positive retention")
    now = now.astimezone(UTC)
    result: list[RetentionDecision] = []
    for backup in backup_sets:
        if backup.completed_at.tzinfo is None or backup.completed_at.utcoffset() is None:
            raise ValueError("backup completion timestamps must be timezone aware")
        age = max(0.0, (now - backup.completed_at.astimezone(UTC)).total_seconds() / 86400)
        held = backup.backup_id in holds
        if not backup.verified_complete:
            eligible, reason = False, "incomplete_or_unverified_set"
        elif held:
            eligible, reason = False, "owner_hold"
        elif now - backup.completed_at.astimezone(UTC) >= retention:
            eligible, reason = True, "expired_verified_set_preview_only"
        else:
            eligible, reason = False, "within_retention_window"
        result.append(RetentionDecision(backup.backup_id, eligible, held, reason, age))
    return tuple(sorted(result, key=lambda decision: str(decision.backup_id)))


def verify_tmpfs_capacity(path: Path, *, required_bytes: int) -> None:
    """Require an actual tmpfs mount with enough free bytes for plaintext restore scratch."""
    if required_bytes < 1:
        raise ValueError("required temporary storage must be positive")
    resolved = path.resolve(strict=True)
    mount, filesystem = _mount_for_path(resolved)
    if filesystem != "tmpfs":
        raise BackupError("plaintext restore scratch must be on tmpfs")
    stats = os.statvfs(mount)
    available = stats.f_bavail * stats.f_frsize
    if available < required_bytes:
        raise BackupError("tmpfs has insufficient free space for the verified archive size")


@contextmanager
def _exclusive_job_lock_fd(root_fd: int) -> Iterator[None]:
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open(".ent3-backup.lock", flags, 0o600, dir_fd=root_fd)
    try:
        metadata = os.fstat(fd)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_nlink != 1
            or metadata.st_uid != os.geteuid()
            or stat.S_IMODE(metadata.st_mode) != 0o600
        ):
            raise BackupError("backup job lock is not a protected regular file")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BackupError("another backup job is already active") from exc
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _entry_exists(directory_fd: int, name: str) -> bool:
    try:
        os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def scan_aggregate_usage(root_fd: int) -> AggregateUsage:
    """Count every regular file in completed sets, staging areas, and remnants."""
    root_metadata = os.fstat(root_fd)
    if not stat.S_ISDIR(root_metadata.st_mode):
        raise BackupError("backup root descriptor is not a directory")
    root_device = root_metadata.st_dev
    root_mount_id = directory_fd_mount_id(root_fd)
    total_bytes = 0
    regular_files = 0

    def visit(directory_fd: int) -> None:
        nonlocal total_bytes, regular_files
        for name in os.listdir(directory_fd):
            metadata = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
            if stat.S_ISDIR(metadata.st_mode):
                child_fd = os.open(
                    name,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=directory_fd,
                )
                try:
                    child = os.fstat(child_fd)
                    if (
                        child.st_dev != root_device
                        or directory_fd_mount_id(child_fd) != root_mount_id
                    ):
                        raise BackupError("backup tree contains a nested mount")
                    visit(child_fd)
                finally:
                    os.close(child_fd)
            elif stat.S_ISREG(metadata.st_mode):
                if metadata.st_dev != root_device or metadata.st_nlink != 1:
                    raise BackupError("backup tree contains a foreign or linked file")
                total_bytes += metadata.st_size
                regular_files += 1
                if total_bytes > (1 << 63) - 1:
                    raise BackupError("aggregate backup size is out of range")
            else:
                raise BackupError("backup tree contains an unsupported filesystem object")

    try:
        visit(root_fd)
    except OSError as exc:
        raise BackupError("aggregate backup storage could not be inspected safely") from exc
    return AggregateUsage(bytes_used=total_bytes, regular_files=regular_files)


def _open_output_at(directory_fd: int, name: str, capacity: CapacityGuard) -> int:
    if Path(name).name != name or name in {".", ".."}:
        raise BackupError("backup artifact name is invalid")
    capacity.before_inode_creation()
    fd = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o600,
        dir_fd=directory_fd,
    )
    capacity.inode_created()
    try:
        metadata = os.fstat(fd)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_nlink != 1
            or metadata.st_uid != os.geteuid()
            or stat.S_IMODE(metadata.st_mode) != 0o600
            or metadata.st_dev != os.fstat(directory_fd).st_dev
            or directory_fd_mount_id(fd) != directory_fd_mount_id(directory_fd)
        ):
            raise BackupError("new backup artifact metadata is unsafe")
        capacity.register_output(fd, directory_fd)
    except Exception:
        os.close(fd)
        raise
    return fd


def _write_file_at(
    directory_fd: int, name: str, data: bytes, capacity: CapacityGuard
) -> None:
    fd = _open_output_at(directory_fd, name, capacity)
    try:
        capacity.write(fd, data)
        os.fsync(fd)
    finally:
        capacity.close_output(fd)


def _write_checksum_at(
    directory_fd: int,
    name: str,
    digest: str,
    filename: str,
    capacity: CapacityGuard,
) -> None:
    if re.fullmatch(r"[0-9a-f]{64}", digest) is None or Path(filename).name != filename:
        raise BackupError("checksum metadata is invalid")
    _write_file_at(
        directory_fd,
        name,
        f"{digest}  {filename}\n".encode("ascii"),
        capacity,
    )


def _file_sha256_at(directory_fd: int, name: str) -> str:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory_fd)
    try:
        metadata = os.fstat(fd)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_nlink != 1
            or metadata.st_dev != os.fstat(directory_fd).st_dev
            or directory_fd_mount_id(fd) != directory_fd_mount_id(directory_fd)
        ):
            raise BackupError("backup artifact changed to an unsafe file")
        digest = hashlib.sha256()
        offset = 0
        while chunk := os.pread(fd, 1024 * 1024, offset):
            digest.update(chunk)
            offset += len(chunk)
        return digest.hexdigest()
    finally:
        os.close(fd)


def _rename_noreplace(source_dir_fd: int, source: str, target_dir_fd: int, target: str) -> None:
    renameat2 = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if renameat2 is None:
        raise BackupError("atomic no-replace directory publication is unavailable")
    renameat2.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    renameat2.restype = ctypes.c_int
    result = renameat2(
        source_dir_fd,
        os.fsencode(source),
        target_dir_fd,
        os.fsencode(target),
        1,  # RENAME_NOREPLACE
    )
    if result != 0:
        error = ctypes.get_errno()
        if error == errno.EEXIST:
            raise BackupError("backup publication target appeared during staging")
        raise OSError(error, os.strerror(error), target)


def _remove_staging_at(root_fd: int, name: str, stage_fd: int) -> None:
    """Remove only entries reachable through the pinned staging descriptor."""
    try:
        _remove_children_fd(stage_fd)
        stage_stat = os.fstat(stage_fd)
        if (
            stage_stat.st_dev != os.fstat(root_fd).st_dev
            or directory_fd_mount_id(stage_fd) != directory_fd_mount_id(root_fd)
        ):
            raise BackupError("staging directory is no longer on the pinned backup mount")
        entry_stat = os.stat(name, dir_fd=root_fd, follow_symlinks=False)
        if (stage_stat.st_dev, stage_stat.st_ino) != (entry_stat.st_dev, entry_stat.st_ino):
            raise BackupError("staging name was replaced; cleanup stopped safely")
        os.rmdir(name, dir_fd=root_fd)
        os.fsync(root_fd)
    except FileNotFoundError:
        return


def _remove_unpinned_stage_if_owned(root_fd: int, name: str) -> None:
    """Best-effort cleanup after mkdir/open failure, only if the entry is our safe directory."""
    try:
        metadata = os.stat(name, dir_fd=root_fd, follow_symlinks=False)
        if (
            not stat.S_ISDIR(metadata.st_mode)
            or metadata.st_uid != os.geteuid()
            or stat.S_IMODE(metadata.st_mode) != 0o700
        ):
            return
        fd = os.open(
            name,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=root_fd,
        )
        try:
            _remove_staging_at(root_fd, name, fd)
        finally:
            os.close(fd)
    except FileNotFoundError:
        return


def _remove_children_fd(directory_fd: int) -> None:
    parent_metadata = os.fstat(directory_fd)
    parent_mount_id = directory_fd_mount_id(directory_fd)
    for name in os.listdir(directory_fd):
        metadata = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
        if stat.S_ISDIR(metadata.st_mode):
            child_fd = os.open(
                name,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=directory_fd,
            )
            try:
                child_metadata = os.fstat(child_fd)
                if (
                    child_metadata.st_dev != parent_metadata.st_dev
                    or directory_fd_mount_id(child_fd) != parent_mount_id
                ):
                    raise BackupError("nested mount encountered during staging cleanup")
                _remove_children_fd(child_fd)
                child_stat = os.fstat(child_fd)
                current = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                if (child_stat.st_dev, child_stat.st_ino) != (current.st_dev, current.st_ino):
                    raise BackupError("staging child changed during cleanup")
                os.rmdir(name, dir_fd=directory_fd)
            finally:
                os.close(child_fd)
        else:
            if metadata.st_dev != parent_metadata.st_dev:
                raise BackupError("foreign filesystem entry encountered during cleanup")
            os.unlink(name, dir_fd=directory_fd)


def _measure_relations(connection: psycopg.Connection[object]) -> dict[str, RowMeasurement]:
    measurements: dict[str, RowMeasurement] = {}
    for table in sorted(MEASURED_RELATIONS):
        primary_key = connection.execute(
            """SELECT a.attname
            FROM pg_catalog.pg_index AS i
            CROSS JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k(attnum, position)
            JOIN pg_catalog.pg_attribute AS a
              ON a.attrelid=i.indrelid AND a.attnum=k.attnum
            WHERE i.indrelid=pg_catalog.to_regclass(%s) AND i.indisprimary
            ORDER BY k.position""",
            (f"ent3.{table}",),
        ).fetchall()
        if not primary_key:
            raise BackupError(f"required measured relation is unavailable: {table}")
        order_parts: list[Any] = [
            sql.SQL("t.{}").format(sql.Identifier(cast(str, cast(tuple[Any, ...], row)[0])))
            for row in primary_key
        ]
        order_by = cast(Any, sql.SQL(", ").join(order_parts))
        query = cast(
            Any,
            sql.SQL("SELECT pg_catalog.to_jsonb(t)::text FROM ent3.{} AS t ORDER BY {}").format(
                sql.Identifier(table), order_by
            ),
        )
        cursor = connection.execute(query)
        digest = hashlib.sha256()
        count = 0
        while rows := cursor.fetchmany(512):
            for row in rows:
                encoded = cast(str, cast(tuple[Any, ...], row)[0]).encode("utf-8")
                digest.update(len(encoded).to_bytes(8, "big"))
                digest.update(encoded)
                count += 1
        measurements[table] = RowMeasurement(row_count=count, sha256=digest.hexdigest())
    return measurements


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _read_password(path: Path) -> str:
    _check_password_file(path)
    value = path.read_text(encoding="utf-8").rstrip("\r\n")
    if not value:
        raise BackupError("backup database password file is empty")
    return value


def _check_password_file(path: Path) -> None:
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode):
        raise BackupError("database password file must be a regular non-symlink file")
    if metadata.st_uid != os.geteuid() or stat.S_IMODE(metadata.st_mode) & 0o077:
        raise BackupError("database password file owner or mode is unsafe")


def _safe_version(value: str) -> str:
    first_line = value.strip().splitlines()[0] if value.strip() else ""
    if not first_line or len(first_line) > 128 or any(ord(char) < 32 for char in first_line):
        raise BackupError("utility returned an invalid version string")
    return first_line


def _canonical_set_index(backup_id: UUID, manifest_name: str, manifest_hash: str) -> bytes:
    payload = {
        "backup_id": str(backup_id),
        "manifest_ciphertext": manifest_name,
        "manifest_ciphertext_sha256": manifest_hash,
        "schema": "ent3.backup-set-index.v1",
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")


def _mount_for_path(path: Path) -> tuple[Path, str]:
    """Resolve the longest mount point containing path from Linux mountinfo."""
    mountinfo = Path("/proc/self/mountinfo")
    if not mountinfo.is_file():
        raise BackupError("Linux mount information is unavailable")
    choices: list[tuple[Path, str]] = []
    for line in mountinfo.read_text(encoding="utf-8").splitlines():
        left, separator, right = line.partition(" - ")
        if not separator:
            continue
        left_fields, right_fields = left.split(), right.split()
        if len(left_fields) < 5 or not right_fields:
            raise BackupError("Linux mount information is malformed")
        mountpoint = Path(_unescape_mount_field(left_fields[4]))
        if path == mountpoint or mountpoint in path.parents:
            choices.append((mountpoint, right_fields[0]))
    if not choices:
        raise BackupError("temporary path is not on a recognized mounted filesystem")
    return max(choices, key=lambda item: len(item[0].parts))


def _unescape_mount_field(value: str) -> str:
    return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), value)


def load_backup_config(path: Path) -> BackupConfig:
    """Load a strict TOML backup configuration without reading secret values from it."""
    try:
        value = tomllib.loads(path.read_text(encoding="utf-8"))
        target = value["target"]
        password_path = target["password_file"]
        if password_path == "$PGPASSFILE":
            password_path = os.environ.get("PGPASSFILE", "")
            if not password_path:
                raise BackupError("systemd did not provide the requested PGPASSFILE credential")
        target["password_file"] = Path(password_path)
        for field in (
            "backup_mountpoint",
            "backup_root",
            "age_recipient_file",
            "signer_socket",
            "manifest_public_key_file",
        ):
            value[field] = Path(value[field])
        return BackupConfig.model_validate(value, strict=True)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise BackupError("backup configuration is invalid or unavailable") from exc


def main(argv: Sequence[str] | None = None) -> int:
    """Create one encrypted backup set from a protected TOML configuration."""
    import argparse
    import sys

    parser = argparse.ArgumentParser(prog="ent3-backup")
    subparsers = parser.add_subparsers(dest="operation", required=True)
    create_parser = subparsers.add_parser("create")
    create_parser.add_argument("--config", required=True, type=Path)
    create_parser.add_argument("--backup-id", type=UUID)
    arguments = parser.parse_args(argv)
    try:
        config = load_backup_config(arguments.config)
        config.validate_operational()
        verify_backup_volume_identity(config)
        raise BackupError(
            "operational backup is disabled until MNT-I04 is accepted"
        )
    except Exception:
        print("ent3-backup: backup failed closed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
