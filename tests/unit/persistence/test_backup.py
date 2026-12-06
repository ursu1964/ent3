from __future__ import annotations

import hashlib
import os
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ent3.persistence.backup import (
    BackupConfig,
    BackupError,
    BackupRoleProfile,
    BackupService,
    BackupTarget,
    PostgresAgeBackend,
    RetentionInput,
    SnapshotEvidence,
    _exclusive_job_lock,
    _mount_for_path,
    retention_preview,
    validate_backup_role_profile,
    validate_restore_target,
    verify_ciphertext,
    verify_scratch_database_isolation,
    verify_tmpfs_capacity,
)
from ent3.persistence.backup_manifest import (
    MEASURED_RELATIONS,
    RowMeasurement,
    canonical_manifest_bytes,
)
from ent3.persistence.backup_signer import (
    ManifestSignerClient,
    ManifestSignerService,
    SignerError,
    key_id,
    verify_manifest_signature,
)


class SyntheticBackend:
    def __init__(self, evidence: SnapshotEvidence, *, dump_status: int = 0) -> None:
        self.evidence = evidence
        self.dump_status = dump_status
        self.fail_manifest = False
        self.entered: threading.Event | None = None
        self.release: threading.Event | None = None

    def preflight(self) -> Mapping[str, str]:
        return {"age": "age 1.2.synthetic", "pg_dump": "pg_dump 18.synthetic"}

    @contextmanager
    def snapshot(self) -> Iterator[SnapshotEvidence]:
        if self.entered is not None:
            self.entered.set()
        if self.release is not None and not self.release.wait(timeout=3):
            raise TimeoutError("synthetic snapshot release timed out")
        yield self.evidence

    def dump_encrypted(self, _evidence: SnapshotEvidence, destination: Path) -> tuple[int, int]:
        destination.write_bytes(
            b"AGE-SYNTHETIC-CIPHERTEXT:" + hashlib.sha256(b"private-dump-marker").digest()
        )
        destination.chmod(0o600)
        return self.dump_status, 22

    def encrypt_manifest(self, manifest: bytes, destination: Path) -> int:
        if self.fail_manifest:
            return 1
        destination.write_bytes(b"AGE-SYNTHETIC-MANIFEST:" + hashlib.sha256(manifest).digest())
        destination.chmod(0o600)
        return 0


@pytest.fixture
def backup_fixture(
    tmp_path: Path,
) -> Iterator[tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path]]:
    root = tmp_path / "backups"
    root.mkdir(mode=0o700)
    password = tmp_path / "pgpass"
    password.write_text("synthetic-password\n", encoding="utf-8")
    password.chmod(0o600)
    recipient = tmp_path / "age-recipient.txt"
    recipient.write_text("age1synthetic-recipient\n", encoding="ascii")
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key()
    public_path = tmp_path / "manifest-public.pem"
    public_path.write_bytes(
        public_key.public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    socket_path = tmp_path / "signer" / "manifest.sock"
    config = BackupConfig(
        target=BackupTarget(
            host="127.0.0.1",
            port=55432,
            database="ent3_test_synthetic",
            username="ent3_backup",
            password_file=password,
        ),
        approved_host="127.0.0.1",
        approved_port=55432,
        approved_database="ent3_test_synthetic",
        backup_root=root,
        age_recipient_file=recipient,
        signer_socket=socket_path,
        manifest_public_key_file=public_path,
        expected_signer_key_id=key_id(public_key),
    )
    now = datetime.now(UTC)
    evidence = SnapshotEvidence(
        snapshot_id="00000003-00000001-1",
        database="ent3_test_synthetic",
        database_host="127.0.0.1",
        database_port=55432,
        server_version="18.7",
        server_version_num=180007,
        database_size_bytes=4096,
        alembic_revision="8d3f0b2a1c74",
        started_at=now,
        consistency="verified_quiescent_snapshot",
        measurements={
            table: RowMeasurement(row_count=0, sha256=hashlib.sha256(b"").hexdigest())
            for table in MEASURED_RELATIONS
        },
    )
    backend = SyntheticBackend(evidence)
    service = ManifestSignerService(
        socket_path=socket_path,
        signing_key=private_key,
        authorized_uid=os.geteuid(),
    )
    service.start()
    stop = threading.Event()
    thread = threading.Thread(target=service.serve_forever, args=(stop,), daemon=True)
    thread.start()
    try:
        yield config, backend, private_key, socket_path
    finally:
        stop.set()
        service.close()
        thread.join(timeout=2)


def _backup_service(
    config: BackupConfig, backend: SyntheticBackend, private_key: Ed25519PrivateKey
) -> BackupService:
    return BackupService(
        config=config,
        backend=backend,
        signer=ManifestSignerClient(config.signer_socket),
        public_key=private_key.public_key(),
    )


def test_publishes_complete_encrypted_backup_set_atomically(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    target_id = uuid4()
    result = _backup_service(config, backend, private_key).create(backup_id=target_id)
    expected_names = {
        f"{target_id}.dump.age",
        f"{target_id}.dump.age.sha256",
        f"{target_id}.manifest.json.age",
        f"{target_id}.manifest.json.age.sha256",
        f"{target_id}.manifest.json.sig",
        "set.json",
    }
    assert {path.name for path in result.published_path.iterdir()} == expected_names
    assert result.published_path.stat().st_mode & 0o777 == 0o700
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in result.published_path.iterdir())
    assert not list(config.backup_root.glob(".staging-*"))
    artifacts = b"".join(path.read_bytes() for path in result.published_path.iterdir())
    assert b"private-dump-marker" not in artifacts
    signature = (result.published_path / f"{target_id}.manifest.json.sig").read_bytes()
    verify_manifest_signature(
        canonical_manifest_bytes(result.manifest),
        signature,
        private_key.public_key(),
        expected_key_id=key_id(private_key.public_key()),
    )
    verify_ciphertext(result.published_path / f"{target_id}.dump.age", result.manifest.dump_sha256)


def test_incomplete_dump_is_rejected_and_staging_is_removed(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    backend.dump_status = 1
    target_id = uuid4()
    with pytest.raises(BackupError, match="incomplete"):
        _backup_service(config, backend, private_key).create(backup_id=target_id)
    assert not (config.backup_root / str(target_id)).exists()
    assert not list(config.backup_root.glob(".staging-*"))


def test_manifest_encryption_failure_cleans_stage_only(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    backend.fail_manifest = True
    target_id = uuid4()
    with pytest.raises(BackupError, match="manifest is incomplete"):
        _backup_service(config, backend, private_key).create(backup_id=target_id)
    assert not (config.backup_root / str(target_id)).exists()
    assert not list(config.backup_root.glob(".staging-*"))


@pytest.mark.parametrize("bad_signature", [True, False])
def test_failed_signing_or_verification_never_publishes(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
    bad_signature: bool,
) -> None:
    config, backend, private_key, _socket_path = backup_fixture

    class BrokenSigner:
        def sign(self, _manifest: bytes) -> bytes:
            if bad_signature:
                return bytes(64)
            raise SignerError("synthetic signer failure")

    service = BackupService(
        config=config,
        backend=backend,
        signer=BrokenSigner(),  # type: ignore[arg-type]
        public_key=private_key.public_key(),
    )
    target_id = uuid4()
    with pytest.raises((SignerError, SignerError), match="signer|signature"):
        service.create(backup_id=target_id)
    assert not (config.backup_root / str(target_id)).exists()
    assert not list(config.backup_root.glob(".staging-*"))


def test_modified_ciphertext_and_manifest_are_rejected(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    result = _backup_service(config, backend, private_key).create()
    dump = result.published_path / result.manifest.dump_filename
    dump.write_bytes(dump.read_bytes() + b"tampered")
    with pytest.raises(BackupError, match="SHA-256"):
        verify_ciphertext(dump, result.manifest.dump_sha256)

    original = canonical_manifest_bytes(result.manifest)
    modified = canonical_manifest_bytes(result.manifest.model_copy(update={"database": "changed"}))
    signature = (result.published_path / f"{result.backup_id}.manifest.json.sig").read_bytes()
    with pytest.raises(SignerError, match="signature"):
        verify_manifest_signature(
            modified,
            signature,
            private_key.public_key(),
            expected_key_id=key_id(private_key.public_key()),
        )
    assert original != modified


def test_existing_backup_is_preserved_and_not_overwritten(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    target_id = uuid4()
    service = _backup_service(config, backend, private_key)
    result = service.create(backup_id=target_id)
    before = {path.name: path.read_bytes() for path in result.published_path.iterdir()}
    with pytest.raises(BackupError, match="already exists"):
        service.create(backup_id=target_id)
    assert {path.name: path.read_bytes() for path in result.published_path.iterdir()} == before


def test_backup_job_lock_excludes_a_concurrent_job(tmp_path: Path) -> None:
    root = tmp_path / "backup-root"
    root.mkdir(mode=0o700)
    acquired = threading.Event()
    release = threading.Event()
    result: list[BaseException] = []

    def holder() -> None:
        with _exclusive_job_lock(root):
            acquired.set()
            release.wait(timeout=3)

    thread = threading.Thread(target=holder)
    thread.start()
    assert acquired.wait(timeout=2)
    try:
        with pytest.raises(BackupError, match="already active"):
            with _exclusive_job_lock(root):
                pass
    except BaseException as exc:
        result.append(exc)
        raise
    finally:
        release.set()
        thread.join(timeout=2)
    assert not result


def test_explicit_target_validation_and_restore_scratch_isolation(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
    tmp_path: Path,
) -> None:
    config, _backend, _private_key, _socket_path = backup_fixture
    source = config.target
    scratch_password = tmp_path / "scratch.pgpass"
    scratch_password.write_text("scratch", encoding="ascii")
    scratch_password.chmod(0o600)
    valid = BackupTarget(
        host="127.0.0.1",
        port=55432,
        database="ent3_restore_abc12345",
        username="ent3_restore_admin",
        password_file=scratch_password,
    )
    validate_restore_target(
        valid, source=source, allowed_restore_roles=frozenset({"ent3_restore_admin"})
    )
    for database in ("ent3_dev", "ent3_test_synthetic"):
        bad = valid.model_copy(update={"database": database})
        with pytest.raises(BackupError):
            validate_restore_target(
                bad, source=source, allowed_restore_roles=frozenset({"ent3_restore_admin"})
            )
    with pytest.raises(BackupError, match="CONNECT ACL"):
        verify_scratch_database_isolation(
            public_connect=True,
            connectable_roles=frozenset({"ent3_restore_admin"}),
            allowed_roles=frozenset({"ent3_restore_admin"}),
        )
    verify_scratch_database_isolation(
        public_connect=False,
        connectable_roles=frozenset({"ent3_restore_admin"}),
        allowed_roles=frozenset({"ent3_restore_admin"}),
    )


def test_retention_preview_respects_holds_and_incomplete_sets() -> None:
    now = datetime(2026, 12, 5, tzinfo=UTC)
    expired, held, incomplete, recent = (uuid4() for _ in range(4))
    decisions = retention_preview(
        (
            RetentionInput(expired, now - timedelta(days=20), True),
            RetentionInput(held, now - timedelta(days=20), True),
            RetentionInput(incomplete, now - timedelta(days=30), False),
            RetentionInput(recent, now - timedelta(days=2), True),
        ),
        now=now,
        holds=frozenset({held}),
    )
    by_id = {item.backup_id: item for item in decisions}
    assert by_id[expired].eligible and by_id[expired].reason.endswith("preview_only")
    assert by_id[held].held and not by_id[held].eligible
    assert not by_id[incomplete].eligible
    assert not by_id[recent].eligible


def test_tmpfs_capacity_rejects_persistent_restore_scratch(tmp_path: Path) -> None:
    mount, filesystem = _mount_for_path(tmp_path.resolve())
    if filesystem == "tmpfs":
        pytest.skip("temporary test filesystem is already tmpfs")
    with pytest.raises(BackupError, match="must be on tmpfs"):
        verify_tmpfs_capacity(tmp_path, required_bytes=1)


def test_postgresql18_preflight_rejects_missing_utilities(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, _backend, _private_key, _socket_path = backup_fixture
    missing = config.model_copy(
        update={
            "pg_dump_binary": "ent3-test-missing-pg-dump",
            "pg_restore_binary": "ent3-test-missing-pg-restore",
            "psql_binary": "ent3-test-missing-psql",
            "age_binary": "ent3-test-missing-age",
        }
    )
    with pytest.raises(BackupError, match="unavailable"):
        PostgresAgeBackend(missing).preflight()


def test_backup_role_profile_accounts_for_clusterwide_privileges() -> None:
    valid = BackupRoleProfile(
        flags=(True, False, False, False, False, True),
        connectable_databases=frozenset({"ent3_test_synthetic"}),
        memberships=frozenset(),
        schema_usage=True,
        schema_create=False,
        table_write_privileges=(),
        sequence_write_privileges=(),
        function_execute_privileges=(),
        owned_objects=(),
    )
    validate_backup_role_profile(valid, current_database="ent3_test_synthetic")
    unsafe = (
        replace(
            valid,
            connectable_databases=frozenset({"postgres", "ent3_test_synthetic"}),
        ),
        replace(valid, memberships=frozenset({"ent3_read_all"})),
        replace(valid, function_execute_privileges=("ent3.consume_approval()",)),
        replace(valid, flags=(True, False, False, False, True, True)),
    )
    for profile in unsafe:
        with pytest.raises(BackupError):
            validate_backup_role_profile(profile, current_database="ent3_test_synthetic")
