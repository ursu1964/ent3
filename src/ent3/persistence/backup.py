"""Encrypted PostgreSQL backup-set creation and read-only retention planning.

This module never writes a plaintext dump. PostgreSQL dump bytes are piped directly to
``age``; canonical manifest bytes exist only in process memory before age encryption.
"""

from __future__ import annotations

import fcntl
import hashlib
import ipaddress
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import tomllib
from collections.abc import Iterator, Mapping, Sequence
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
    load_pinned_public_key,
    verify_manifest_signature,
)


class BackupError(RuntimeError):
    """Backup preflight, integrity, or publication failed closed."""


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
    backup_root: Path
    age_recipient_file: Path
    signer_socket: Path
    manifest_public_key_file: Path
    expected_signer_key_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    pg_dump_binary: str = "pg_dump"
    pg_restore_binary: str = "pg_restore"
    psql_binary: str = "psql"
    age_binary: str = "age"
    require_quiescent: bool = True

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

    def dump_encrypted(self, evidence: SnapshotEvidence, destination: Path) -> tuple[int, int]: ...

    def encrypt_manifest(self, manifest: bytes, destination: Path) -> int: ...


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

    def dump_encrypted(self, evidence: SnapshotEvidence, destination: Path) -> tuple[int, int]:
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
        destination_fd = os.open(
            destination,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o600,
        )
        dump_process: subprocess.Popen[bytes] | None = None
        age_process: subprocess.Popen[bytes] | None = None
        plaintext_size = 0
        try:
            with os.fdopen(destination_fd, "wb", closefd=True) as encrypted_stream:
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
                    stdout=encrypted_stream,
                    stderr=subprocess.DEVNULL,
                    env={"PATH": password_env["PATH"], "LC_ALL": "C"},
                )
                if age_process.stdin is None:
                    raise BackupError("age input pipe could not be established")
                while chunk := dump_process.stdout.read(1024 * 1024):
                    age_process.stdin.write(chunk)
                    plaintext_size += len(chunk)
                age_process.stdin.close()
                dump_process.stdout.close()
                age_status = age_process.wait()
                dump_status = dump_process.wait()
                encrypted_stream.flush()
                os.fsync(encrypted_stream.fileno())
            if dump_status != 0 or age_status != 0:
                raise BackupError("pg_dump or age exited unsuccessfully")
            if destination.stat().st_size <= 0:
                raise BackupError("encrypted dump output is empty")
            if plaintext_size <= 0:
                raise BackupError("pg_dump produced an empty archive")
            return 0, plaintext_size
        except Exception:
            for process in (age_process, dump_process):
                if process is not None and process.poll() is None:
                    process.kill()
                    process.wait()
            destination.unlink(missing_ok=True)
            raise

    def encrypt_manifest(self, manifest: bytes, destination: Path) -> int:
        age_binary = shutil.which(self.config.age_binary)
        if age_binary is None:
            raise BackupError("age is unavailable")
        destination_fd = os.open(
            destination,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o600,
        )
        try:
            with os.fdopen(destination_fd, "wb", closefd=True) as stream:
                result = subprocess.run(
                    [
                        age_binary,
                        "--encrypt",
                        "--recipients-file",
                        str(self.config.age_recipient_file),
                    ],
                    input=manifest,
                    stdout=stream,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=30,
                    env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"},
                )
                stream.flush()
                os.fsync(stream.fileno())
            if result.returncode != 0 or destination.stat().st_size == 0:
                raise BackupError("age failed to encrypt the manifest")
            return 0
        except Exception:
            destination.unlink(missing_ok=True)
            raise


class BackupService:
    """Stage and atomically publish a complete encrypted backup set."""

    def __init__(
        self,
        *,
        config: BackupConfig,
        backend: BackupBackend,
        signer: ManifestSignerClient,
        public_key: Ed25519PublicKey,
    ) -> None:
        self.config = config
        self.backend = backend
        self.signer = signer
        self.public_key = public_key
        if key_id(public_key) != config.expected_signer_key_id:
            raise BackupError("configured manifest public key does not match its pin")

    def create(self, *, backup_id: UUID | None = None) -> BackupResult:
        self.config.validate_runtime()
        versions = dict(self.backend.preflight())
        target_id = backup_id or uuid4()
        final_path = self.config.backup_root / str(target_id)
        with _exclusive_job_lock(self.config.backup_root):
            if final_path.exists() or final_path.is_symlink():
                raise BackupError("backup ID already exists; existing backup was preserved")
            staging_path = Path(
                tempfile.mkdtemp(prefix=f".staging-{target_id}-", dir=self.config.backup_root)
            )
            try:
                dump_name = f"{target_id}.dump.age"
                manifest_cipher_name = f"{target_id}.manifest.json.age"
                signature_name = f"{target_id}.manifest.json.sig"
                dump_path = staging_path / dump_name
                manifest_cipher_path = staging_path / manifest_cipher_name
                signature_path = staging_path / signature_name
                with self.backend.snapshot() as evidence:
                    dump_exit, dump_plaintext_size = self.backend.dump_encrypted(
                        evidence, dump_path
                    )
                    if dump_exit != 0 or not dump_path.is_file() or dump_path.stat().st_size <= 0:
                        raise BackupError("encrypted dump is incomplete")
                    dump_size = dump_path.stat().st_size
                    dump_digest = _file_sha256(dump_path)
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
                    self._write_file(signature_path, signature)
                    manifest_exit = self.backend.encrypt_manifest(canonical, manifest_cipher_path)
                    if (
                        manifest_exit != 0
                        or not manifest_cipher_path.is_file()
                        or manifest_cipher_path.stat().st_size <= 0
                    ):
                        raise BackupError("encrypted manifest is incomplete")
                    manifest_cipher_digest = _file_sha256(manifest_cipher_path)
                    if _file_sha256(dump_path) != dump_digest:
                        raise BackupError("encrypted dump changed before publication")
                    self._write_checksum(
                        staging_path / f"{dump_name}.sha256", dump_digest, dump_name
                    )
                    self._write_checksum(
                        staging_path / f"{manifest_cipher_name}.sha256",
                        manifest_cipher_digest,
                        manifest_cipher_name,
                    )
                    # The detached signature covers the canonical manifest with the dump hash.
                    # The outer ciphertext hash is stored in the set index and checksum file.
                    self._write_file(
                        staging_path / "set.json",
                        _canonical_set_index(
                            target_id, manifest_cipher_name, manifest_cipher_digest
                        ),
                    )
                _fsync_directory(staging_path)
                if final_path.exists() or final_path.is_symlink():
                    raise BackupError("backup publication target appeared during staging")
                os.rename(staging_path, final_path)
                _fsync_directory(self.config.backup_root)
                return BackupResult(target_id, final_path, manifest)
            except Exception:
                shutil.rmtree(staging_path, ignore_errors=True)
                raise

    @staticmethod
    def _write_file(path: Path, data: bytes) -> None:
        fd = os.open(
            path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600
        )
        try:
            with os.fdopen(fd, "wb", closefd=True) as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            path.unlink(missing_ok=True)
            raise

    @classmethod
    def _write_checksum(cls, path: Path, digest: str, filename: str) -> None:
        if re.fullmatch(r"[0-9a-f]{64}", digest) is None or Path(filename).name != filename:
            raise BackupError("checksum metadata is invalid")
        cls._write_file(path, f"{digest}  {filename}\n".encode("ascii"))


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
def _exclusive_job_lock(root: Path) -> Iterator[None]:
    lock_path = root / ".ent3-backup.lock"
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise BackupError("backup job lock is not a regular file")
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


def _fsync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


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
        public_key = load_pinned_public_key(
            config.manifest_public_key_file, config.expected_signer_key_id
        )
        result = BackupService(
            config=config,
            backend=PostgresAgeBackend(config),
            signer=ManifestSignerClient(config.signer_socket),
            public_key=public_key,
        ).create(backup_id=arguments.backup_id)
        print(
            json.dumps(
                {
                    "backup_id": str(result.backup_id),
                    "outcome": "published",
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )
        return 0
    except Exception:
        print("ent3-backup: backup failed closed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
