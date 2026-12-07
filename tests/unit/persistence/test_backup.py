from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ent3.persistence import backup as backup_module
from ent3.persistence.backup import (
    BackupConfig,
    BackupError,
    BackupRoleProfile,
    BackupService,
    BackupTarget,
    CapacityGuard,
    CapacityPolicy,
    CapacityReservation,
    PostgresAgeBackend,
    RetentionInput,
    SnapshotEvidence,
    _exclusive_job_lock_fd,
    _mount_for_path,
    _terminate_subprocess,
    capacity_reservation,
    retention_preview,
    scan_aggregate_usage,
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
from ent3.persistence.backup_volume import BackupVolumeGuard, BackupVolumeIdentityError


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

    def dump_encrypted(
        self, _evidence: SnapshotEvidence, destination_fd: int, capacity: CapacityGuard
    ) -> tuple[int, int]:
        capacity.write(
            destination_fd,
            b"AGE-SYNTHETIC-CIPHERTEXT:" + hashlib.sha256(b"private-dump-marker").digest(),
        )
        return self.dump_status, 22

    def encrypt_manifest(
        self, manifest: bytes, destination_fd: int, capacity: CapacityGuard
    ) -> int:
        if self.fail_manifest:
            return 1
        capacity.write(
            destination_fd,
            b"AGE-SYNTHETIC-MANIFEST:" + hashlib.sha256(manifest).digest(),
        )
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
        backup_mountpoint=tmp_path / "ent3-backups",
        backup_root=root,
        expected_filesystem_type="ext4",
        expected_filesystem_uuid="11111111-1111-4111-8111-111111111111",
        expected_mapper_name="ent3-backup-vault",
        expected_luks_type="LUKS2",
        expected_luks_uuid="22222222-2222-4222-8222-222222222222",
        expected_partition_partuuid="4DEC5DAC-A0A7-4F2C-8F47-CA4D6A563E93",
        expected_disk_by_id="/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907",
        expected_mount_options="rw,nodev,nosuid,noexec",
        expected_service_uid=993,
        expected_service_gid=980,
        minimum_free_after_bytes=214748364800,
        minimum_free_inodes=10000,
        aggregate_warning_bytes=53687091200,
        aggregate_max_bytes=107374182400,
        retention_days=14,
        automatic_deletion=False,
        automatic_scheduling=False,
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
        capacity_factory=lambda root_fd, cfg: CapacityGuard.prepare(
            root_fd,
            cfg,
            capacity_reader=lambda _fd: SimpleNamespace(
                f_bavail=400 * 1024**3,
                f_frsize=1,
                f_favail=cfg.minimum_free_inodes + 100,
            ),
        ),
    )


def test_postgres_backup_service_is_blocked_pending_descriptor_io(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, _backend, private_key, _socket_path = backup_fixture
    public_key = private_key.public_key()
    operational_config = config.model_copy(update={"expected_signer_key_id": key_id(public_key)})
    service = BackupService(
        config=operational_config,
        backend=PostgresAgeBackend(operational_config),
        signer=ManifestSignerClient(operational_config.signer_socket),
        public_key=public_key,
    )
    with pytest.raises(BackupError, match="operational backup execution is disabled"):
        service.create()
    assert not (config.backup_root / ".ent3-backup.lock").exists()


def test_public_create_cannot_select_synthetic_destination_guard(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    with pytest.raises(BackupError, match="operational backup execution is disabled"):
        _backup_service(config, backend, private_key).create()
    assert not (config.backup_root / ".ent3-backup.lock").exists()


def test_publishes_complete_encrypted_backup_set_atomically(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    target_id = uuid4()
    result = _backup_service(config, backend, private_key)._create_synthetic_for_test(
        backup_id=target_id
    )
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
        _backup_service(config, backend, private_key)._create_synthetic_for_test(
            backup_id=target_id
        )
    assert not (config.backup_root / str(target_id)).exists()
    assert not list(config.backup_root.glob(".staging-*"))


def test_manifest_encryption_failure_cleans_stage_only(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    backend.fail_manifest = True
    target_id = uuid4()
    with pytest.raises(BackupError, match="manifest is incomplete"):
        _backup_service(config, backend, private_key)._create_synthetic_for_test(
            backup_id=target_id
        )
    assert not (config.backup_root / str(target_id)).exists()
    assert not list(config.backup_root.glob(".staging-*"))


def test_mount_root_path_replacement_during_dump_cannot_redirect_or_escape_cleanup(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
    tmp_path: Path,
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    original_dump = backend.dump_encrypted
    outside = tmp_path / "attacker-controlled"
    outside.mkdir(mode=0o700)
    held = tmp_path / "pinned-original"

    def replace_root(
        evidence: SnapshotEvidence, destination_fd: int, capacity: CapacityGuard
    ) -> tuple[int, int]:
        result = original_dump(evidence, destination_fd, capacity)
        config.backup_root.rename(held)
        config.backup_root.symlink_to(outside, target_is_directory=True)
        return result

    backend.dump_encrypted = replace_root  # type: ignore[method-assign]
    target_id = uuid4()
    with pytest.raises(BackupVolumeIdentityError):
        _backup_service(config, backend, private_key)._create_synthetic_for_test(
            backup_id=target_id
        )
    assert config.backup_root.is_symlink()
    assert list(outside.iterdir()) == []
    assert not list(held.glob(".staging-*"))
    assert not (held / str(target_id)).exists()


def test_mount_root_replacement_after_rename_fails_without_deleting_published_set(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    held = tmp_path / "pinned-published-volume"
    outside = tmp_path / "replacement-volume"
    outside.mkdir(mode=0o700)
    original_rename = backup_module._rename_noreplace

    def publish_then_replace(
        source_dir_fd: int, source: str, target_dir_fd: int, target_name: str
    ) -> None:
        original_rename(source_dir_fd, source, target_dir_fd, target_name)
        config.backup_root.rename(held)
        config.backup_root.symlink_to(outside, target_is_directory=True)

    monkeypatch.setattr(backup_module, "_rename_noreplace", publish_then_replace)
    target_id = uuid4()
    with pytest.raises(BackupVolumeIdentityError):
        _backup_service(config, backend, private_key)._create_synthetic_for_test(
            backup_id=target_id
        )
    assert (held / str(target_id)).is_dir()
    assert not list(held.glob(".staging-*"))
    assert list(outside.iterdir()) == []


def test_symlink_substitution_for_staged_artifact_is_not_followed_or_published(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
    tmp_path: Path,
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    victim = tmp_path / "victim"
    victim.write_bytes(b"must remain unchanged")
    original_dump = backend.dump_encrypted

    def substitute_artifact(
        evidence: SnapshotEvidence, destination_fd: int, capacity: CapacityGuard
    ) -> tuple[int, int]:
        result = original_dump(evidence, destination_fd, capacity)
        stage = next(config.backup_root.glob(".staging-*"))
        staged_dump = next(stage.glob("*.dump.age"))
        staged_dump.unlink()
        staged_dump.symlink_to(victim)
        return result

    backend.dump_encrypted = substitute_artifact  # type: ignore[method-assign]
    target_id = uuid4()
    with pytest.raises(BackupError, match="unsupported filesystem object"):
        _backup_service(config, backend, private_key)._create_synthetic_for_test(
            backup_id=target_id
        )
    assert victim.read_bytes() == b"must remain unchanged"
    assert not (config.backup_root / str(target_id)).exists()
    assert not list(config.backup_root.glob(".staging-*"))


def test_service_closes_pinned_directory_descriptors_after_failure(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    backend.fail_manifest = True
    guards: list[BackupVolumeGuard] = []
    original_open = BackupVolumeGuard.open_test_root.__func__

    def capture_guard(cls: type[BackupVolumeGuard], path: Path) -> BackupVolumeGuard:
        guard = original_open(cls, path)
        guards.append(guard)
        return guard

    monkeypatch.setattr(BackupVolumeGuard, "open_test_root", classmethod(capture_guard))
    with pytest.raises(BackupError, match="manifest is incomplete"):
        _backup_service(config, backend, private_key)._create_synthetic_for_test()
    assert len(guards) == 1
    assert guards[0]._closed


def test_service_closes_pinned_directory_descriptors_after_success(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    guards: list[BackupVolumeGuard] = []
    original_open = BackupVolumeGuard.open_test_root.__func__

    def capture_guard(cls: type[BackupVolumeGuard], path: Path) -> BackupVolumeGuard:
        guard = original_open(cls, path)
        guards.append(guard)
        return guard

    monkeypatch.setattr(BackupVolumeGuard, "open_test_root", classmethod(capture_guard))
    result = _backup_service(config, backend, private_key)._create_synthetic_for_test()
    assert result.published_path.is_dir()
    assert len(guards) == 1
    assert guards[0]._closed


def test_pinned_guard_must_match_configured_backup_root(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
    tmp_path: Path,
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    other_root = tmp_path / "other-root"
    other_root.mkdir(mode=0o700)
    guard = BackupVolumeGuard.open_test_root(other_root)
    try:
        with pytest.raises(BackupError, match="differs from configured destination"):
            _backup_service(config, backend, private_key)._create_with_guard(
                guard, synthetic_test_only=True
            )
    finally:
        guard.close()


def test_atomic_noreplace_preserves_target_appearing_during_staging(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    target_id = uuid4()
    target = config.backup_root / str(target_id)
    original_rename = backup_module._rename_noreplace

    def create_competing_target(
        source_dir_fd: int, source: str, target_dir_fd: int, target_name: str
    ) -> None:
        target.mkdir(mode=0o700)
        (target / "owner-data").write_bytes(b"preserve")
        original_rename(source_dir_fd, source, target_dir_fd, target_name)

    monkeypatch.setattr(backup_module, "_rename_noreplace", create_competing_target)
    with pytest.raises(BackupError, match="publication target appeared"):
        _backup_service(config, backend, private_key)._create_synthetic_for_test(
            backup_id=target_id
        )
    assert (target / "owner-data").read_bytes() == b"preserve"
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
        capacity_factory=lambda root_fd, cfg: CapacityGuard.prepare(
            root_fd,
            cfg,
            capacity_reader=lambda _fd: SimpleNamespace(
                f_bavail=400 * 1024**3,
                f_frsize=1,
                f_favail=cfg.minimum_free_inodes + 100,
            ),
        ),
    )
    target_id = uuid4()
    with pytest.raises((SignerError, SignerError), match="signer|signature"):
        service._create_synthetic_for_test(backup_id=target_id)
    assert not (config.backup_root / str(target_id)).exists()
    assert not list(config.backup_root.glob(".staging-*"))


def test_modified_ciphertext_and_manifest_are_rejected(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    result = _backup_service(config, backend, private_key)._create_synthetic_for_test()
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
    result = service._create_synthetic_for_test(backup_id=target_id)
    before = {path.name: path.read_bytes() for path in result.published_path.iterdir()}
    with pytest.raises(BackupError, match="already exists"):
        service._create_synthetic_for_test(backup_id=target_id)
    assert {path.name: path.read_bytes() for path in result.published_path.iterdir()} == before


def test_backup_job_lock_excludes_a_concurrent_job(tmp_path: Path) -> None:
    root = tmp_path / "backup-root"
    root.mkdir(mode=0o700)
    acquired = threading.Event()
    release = threading.Event()
    result: list[BaseException] = []

    @contextmanager
    def acquire_lock() -> Iterator[None]:
        root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            with _exclusive_job_lock_fd(root_fd):
                yield
        finally:
            os.close(root_fd)

    def holder() -> None:
        with acquire_lock():
            acquired.set()
            release.wait(timeout=3)

    thread = threading.Thread(target=holder)
    thread.start()
    assert acquired.wait(timeout=2)
    try:
        with pytest.raises(BackupError, match="already active"):
            with acquire_lock():
                pass
    except BaseException as exc:
        result.append(exc)
        raise
    finally:
        release.set()
        thread.join(timeout=2)
    assert not result


def test_capacity_policy_boundaries_and_warning_threshold() -> None:
    policy = CapacityPolicy(
        warning_bytes=50,
        maximum_aggregate_bytes=100,
        minimum_free_bytes=20,
        minimum_free_inodes=10,
    )
    below_warning = capacity_reservation(
        aggregate_bytes=49,
        free_bytes=80,
        free_inodes=17,
        policy=policy,
    )
    assert not below_warning.warning
    assert below_warning.maximum_output_bytes == 51
    at_warning = capacity_reservation(
        aggregate_bytes=50,
        free_bytes=80,
        free_inodes=17,
        policy=policy,
    )
    assert at_warning.warning
    assert at_warning.maximum_output_bytes == 50
    with pytest.raises(BackupError, match="already exceeds its maximum"):
        capacity_reservation(
            aggregate_bytes=101,
            free_bytes=80,
            free_inodes=17,
            policy=policy,
        )
    with pytest.raises(BackupError, match="free-space reserve"):
        capacity_reservation(
            aggregate_bytes=0,
            free_bytes=19,
            free_inodes=17,
            policy=policy,
        )
    with pytest.raises(BackupError, match="free-inode reserve"):
        capacity_reservation(
            aggregate_bytes=0,
            free_bytes=80,
            free_inodes=16,
            policy=policy,
        )


def test_capacity_writer_accepts_exact_budget_and_rejects_growth(
    tmp_path: Path,
) -> None:
    root = tmp_path / "capacity-root"
    root.mkdir(mode=0o700)
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    policy = CapacityPolicy(10, 100, 20, 10)
    reservation = CapacityReservation(0, 80, False)
    guard = CapacityGuard(
        root_fd=root_fd,
        policy=policy,
        reservation=reservation,
        capacity_reader=lambda _fd: SimpleNamespace(
            f_bavail=100, f_frsize=1, f_favail=20
        ),
    )
    output_fd = os.open(
        "output", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=root_fd
    )
    guard.register_output(output_fd, root_fd)
    try:
        guard.write(output_fd, b"x" * 80)
        assert os.fstat(output_fd).st_size == 80
        with pytest.raises(BackupError, match="exceed the reserved aggregate capacity"):
            guard.write(output_fd, b"y")
        assert os.fstat(output_fd).st_size == 80
    finally:
        guard.close_output(output_fd)
        os.close(root_fd)


def test_capacity_guard_rejects_unregistered_and_reused_output_descriptors(
    tmp_path: Path,
) -> None:
    root = tmp_path / "bound-root"
    other = tmp_path / "other-root"
    root.mkdir(mode=0o700)
    other.mkdir(mode=0o700)
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    other_fd = os.open(other, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    guard = CapacityGuard(
        root_fd=root_fd,
        policy=CapacityPolicy(10, 100, 20, 10),
        reservation=CapacityReservation(0, 80, False),
        capacity_reader=lambda _fd: SimpleNamespace(
            f_bavail=100, f_frsize=1, f_favail=20
        ),
    )
    external_fd = os.open(
        "external", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=other_fd
    )
    trusted_fd = os.open(
        "trusted", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=root_fd
    )
    guard.register_output(trusted_fd, root_fd)
    try:
        with pytest.raises(BackupError, match="not registered"):
            guard.write(external_fd, b"reject")
        os.close(external_fd)
        os.close(trusted_fd)
        replacement_fd = os.open(
            "replacement", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=root_fd
        )
        if replacement_fd != trusted_fd:
            os.dup2(replacement_fd, trusted_fd)
            os.close(replacement_fd)
        try:
            with pytest.raises(BackupError, match="changed identity"):
                guard.write(trusted_fd, b"reject")
        finally:
            os.close(trusted_fd)
    finally:
        os.close(other_fd)
        os.close(root_fd)


def test_capacity_violation_aborts_and_removes_only_current_stage(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    target_id = uuid4()
    constrained = config.model_copy(
        update={"aggregate_warning_bytes": 1, "aggregate_max_bytes": 16}
    )
    with pytest.raises(BackupError, match="reserved aggregate capacity"):
        _backup_service(constrained, backend, private_key)._create_synthetic_for_test(
            backup_id=target_id
        )
    assert not (config.backup_root / str(target_id)).exists()
    assert not list(config.backup_root.glob(".staging-*"))


def test_capacity_abort_terminates_and_reaps_subprocess() -> None:
    process = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _terminate_subprocess(process)
    assert process.returncode is not None
    assert process.returncode < 0


@pytest.mark.parametrize("error_number", [28, 122])
def test_capacity_writer_fails_closed_on_enospc_or_edquot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error_number: int,
) -> None:
    root = tmp_path / "write-error-root"
    root.mkdir(mode=0o700)
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    output_fd = os.open("output", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=root_fd)
    guard = CapacityGuard(
        root_fd=root_fd,
        policy=CapacityPolicy(10, 100, 20, 10),
        reservation=CapacityReservation(0, 80, False),
        capacity_reader=lambda _fd: SimpleNamespace(
            f_bavail=100, f_frsize=1, f_favail=20
        ),
    )
    guard.register_output(output_fd, root_fd)

    def fail_write(_fd: int, _data: bytes | memoryview) -> int:
        raise OSError(error_number, "synthetic storage exhaustion")

    monkeypatch.setattr(backup_module.os, "write", fail_write)
    try:
        with pytest.raises(BackupError, match="ran out of reserved capacity"):
            guard.write(output_fd, b"x")
    finally:
        guard.close_output(output_fd)
        os.close(root_fd)


def test_aggregate_scan_includes_completed_and_staging_files_and_rejects_symlinks(
    tmp_path: Path,
) -> None:
    root = tmp_path / "aggregate-root"
    completed = root / "completed"
    staging = root / ".staging-interrupted"
    completed.mkdir(parents=True, mode=0o700)
    staging.mkdir(mode=0o700)
    (completed / "archive.age").write_bytes(b"complete")
    (staging / "partial.age").write_bytes(b"partial")
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        usage = scan_aggregate_usage(root_fd)
        assert usage.bytes_used == len(b"complete") + len(b"partial")
        assert usage.regular_files == 2
        (root / "unsafe-link").symlink_to(completed / "archive.age")
        with pytest.raises(BackupError, match="unsupported filesystem object"):
            scan_aggregate_usage(root_fd)
    finally:
        os.close(root_fd)


def test_existing_backup_and_retention_hold_are_preserved_on_capacity_failure(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture
    held = config.backup_root / "held-backup"
    held.mkdir(mode=0o700)
    retained = held / "hold.json"
    retained.write_bytes(b"owner retention hold")
    (held / "backup.age").write_bytes(b"existing backup")
    too_small = config.model_copy(
        update={
            "aggregate_warning_bytes": 1,
            "aggregate_max_bytes": len(b"owner retention hold") + len(b"existing backup") - 1,
        }
    )
    service = _backup_service(too_small, backend, private_key)
    with pytest.raises(BackupError, match="already exceeds its maximum"):
        service._create_synthetic_for_test()
    assert retained.read_bytes() == b"owner retention hold"
    assert (held / "backup.age").read_bytes() == b"existing backup"
    assert not list(config.backup_root.glob(".staging-*"))


def test_unexpected_unbounded_backend_growth_is_rejected_and_cleaned(
    backup_fixture: tuple[BackupConfig, SyntheticBackend, Ed25519PrivateKey, Path],
) -> None:
    config, backend, private_key, _socket_path = backup_fixture

    def unbounded_dump(
        _evidence: SnapshotEvidence, destination_fd: int, _capacity: CapacityGuard
    ) -> tuple[int, int]:
        os.write(destination_fd, b"x" * 32)
        return 0, 1

    backend.dump_encrypted = unbounded_dump  # type: ignore[method-assign]
    tiny_limit = config.model_copy(
        update={"aggregate_warning_bytes": 1, "aggregate_max_bytes": 16}
    )
    with pytest.raises(BackupError, match="aggregate backup storage exceeded"):
        _backup_service(tiny_limit, backend, private_key)._create_synthetic_for_test()
    assert not list(config.backup_root.glob(".staging-*"))
    assert not [path for path in config.backup_root.iterdir() if path.is_dir()]


def test_capacity_writer_retries_interrupted_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "interrupted-write-root"
    root.mkdir(mode=0o700)
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    output_fd = os.open("output", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=root_fd)
    guard = CapacityGuard(
        root_fd=root_fd,
        policy=CapacityPolicy(10, 100, 20, 10),
        reservation=CapacityReservation(0, 80, False),
        capacity_reader=lambda _fd: SimpleNamespace(
            f_bavail=100, f_frsize=1, f_favail=20
        ),
    )
    guard.register_output(output_fd, root_fd)
    original_write = os.write
    calls = 0

    def interrupt_once(fd: int, data: bytes | memoryview) -> int:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise InterruptedError
        return original_write(fd, data)

    monkeypatch.setattr(backup_module.os, "write", interrupt_once)
    try:
        guard.write(output_fd, b"interrupted then completed")
        assert os.fstat(output_fd).st_size == len(b"interrupted then completed")
        assert calls == 2
    finally:
        guard.close_output(output_fd)
        os.close(root_fd)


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
