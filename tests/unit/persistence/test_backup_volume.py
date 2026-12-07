from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import ValidationError

from ent3.persistence.backup import BackupConfig, BackupError
from ent3.persistence.backup import main as backup_main
from ent3.persistence.backup_volume import (
    BackupVolumeEvidence,
    BackupVolumeIdentityError,
    BlockDeviceMetadata,
    DirectoryMetadata,
    MountInfoRecord,
    PartitionMetadata,
    parse_mountinfo,
    verify_backup_volume_evidence,
)

PARTUUID = "4dec5dac-a0a7-4f2c-8f47-ca4d6a563e93"
LUKS_UUID = "22222222-2222-4222-8222-222222222222"
FILESYSTEM_UUID = "11111111-1111-4111-8111-111111111111"
MOUNTINFO = (
    "1 2 8:1 / / rw,relatime - ext4 /dev/root rw\n"
    "42 1 253:7 / /srv/ent3-backups rw,nodev,nosuid,noexec,relatime "
    "- ext4 /dev/mapper/ent3-backup-vault rw\n"
)


@pytest.fixture
def operational_config(tmp_path: Path) -> BackupConfig:
    root = tmp_path / "postgres"
    root.mkdir(mode=0o700)
    password = tmp_path / "pgpass"
    password.write_text("synthetic-password\n", encoding="ascii")
    password.chmod(0o600)
    recipient = tmp_path / "age-recipient"
    recipient.write_text("age1synthetic-recipient\n", encoding="ascii")
    public_key = tmp_path / "public.pem"
    public_key.write_text("synthetic public key placeholder\n", encoding="ascii")
    config = BackupConfig(
        target={
            "host": "127.0.0.1",
            "port": 55432,
            "database": "ent3_test_synthetic",
            "username": "ent3_backup",
            "password_file": password,
        },
        approved_host="127.0.0.1",
        approved_port=55432,
        approved_database="ent3_test_synthetic",
        backup_mountpoint=Path("/srv/ent3-backups"),
        backup_root=Path("/srv/ent3-backups/postgres"),
        expected_filesystem_type="ext4",
        expected_filesystem_uuid=FILESYSTEM_UUID,
        expected_mapper_name="ent3-backup-vault",
        expected_luks_type="LUKS2",
        expected_luks_uuid=LUKS_UUID,
        expected_partition_partuuid=PARTUUID.upper(),
        expected_disk_by_id=("/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907"),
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
        signer_socket=tmp_path / "signer.sock",
        manifest_public_key_file=public_key,
        expected_signer_key_id="a" * 64,
    )
    config.validate_operational()
    return config


@pytest.fixture
def valid_evidence() -> BackupVolumeEvidence:
    return BackupVolumeEvidence(
        mountinfo=MOUNTINFO,
        mountpoint=DirectoryMetadata(
            uid=0,
            gid=980,
            mode=0o710,
            device_major=253,
            device_minor=7,
            mount_id=42,
            acl_xattrs=frozenset(),
        ),
        backup_root=DirectoryMetadata(
            uid=993,
            gid=980,
            mode=0o700,
            device_major=253,
            device_minor=7,
            mount_id=42,
            acl_xattrs=frozenset(),
        ),
        mount_source=BlockDeviceMetadata(253, 7),
        mapper=BlockDeviceMetadata(253, 7),
        filesystem_uuid_device=BlockDeviceMetadata(253, 7),
        partuuid_device=BlockDeviceMetadata(259, 4),
        disk_by_id_device=BlockDeviceMetadata(259, 0),
        mapper_name="ent3-backup-vault",
        device_mapper_uuid=f"CRYPT-LUKS2-{LUKS_UUID}-ent3-backup-vault",
        slave_names=("nvme0n1p4",),
        partitions=(
            PartitionMetadata(
                name="nvme0n1p4",
                major=259,
                minor=4,
                number=4,
                partuuid=PARTUUID,
                parent_name="nvme0n1",
                parent_major=259,
                parent_minor=0,
                parent_is_partition=False,
                parent_is_device_mapper=False,
            ),
        ),
    )


def _verify(
    config: BackupConfig,
    evidence: BackupVolumeEvidence,
    *,
    uid: int = 993,
    gid: int = 980,
    groups: frozenset[int] = frozenset({976}),
) -> MountInfoRecord:
    return verify_backup_volume_evidence(
        config,
        evidence,
        effective_uid=uid,
        effective_gid=gid,
        supplementary_gids=groups,
    )


def test_mountinfo_parser_accepts_required_row_and_decodes_escaped_path() -> None:
    records = parse_mountinfo(
        "7 1 253:9 / /srv/ent3\\040backups rw,nodev,nosuid,noexec "
        "- ext4 /dev/mapper/ent3-backup-vault rw\n"
    )
    assert len(records) == 1
    assert records[0].mountpoint == "/srv/ent3 backups"
    assert records[0].major == 253
    assert records[0].minor == 9


@pytest.mark.parametrize(
    "payload",
    [
        "",
        "1 0 broken / / rw - ext4 /dev/root rw\n",
        "1 0 8:1 / / rw - ext4 /dev/root rw",
        "1 0 8:1 / / rw - ext4 /dev/root rw\n1 0 8:2 / / rw - ext4 /dev/other rw\n",
        "1 0 8:1 / / rw,rw - ext4 /dev/root rw\n",
        "1 0 8:1 / /bad\\zz rw - ext4 /dev/root rw\n",
    ],
)
def test_mountinfo_parser_rejects_malformed_or_ambiguous_rows(payload: str) -> None:
    with pytest.raises(BackupVolumeIdentityError):
        parse_mountinfo(payload)


def test_complete_expected_identity_passes(
    operational_config: BackupConfig, valid_evidence: BackupVolumeEvidence
) -> None:
    record = _verify(operational_config, valid_evidence)
    assert record.mount_id == 42
    assert record.filesystem_type == "ext4"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda value: replace(
            value, mountinfo=value.mountinfo.replace("/srv/ent3-backups", "/srv/wrong")
        ),
        lambda value: replace(
            value, mountinfo=value.mountinfo.replace("ext4 /dev/mapper", "xfs /dev/mapper")
        ),
        lambda value: replace(
            value,
            mountinfo=value.mountinfo.replace("rw,nodev,nosuid,noexec", "ro,nodev,nosuid,noexec"),
        ),
        lambda value: replace(
            value,
            mountinfo=value.mountinfo.replace(
                "/dev/mapper/ent3-backup-vault rw\n",
                "/dev/mapper/ent3-backup-vault ro\n",
            ),
        ),
        lambda value: replace(
            value,
            mountinfo=value.mountinfo.replace("/ /srv/ent3-backups", "/subtree /srv/ent3-backups"),
        ),
        lambda value: replace(value, mountpoint=replace(value.mountpoint, mount_id=41)),
        lambda value: replace(value, backup_root=replace(value.backup_root, mode=0o770)),
        lambda value: replace(value, mountpoint=replace(value.mountpoint, gid=0)),
        lambda value: replace(
            value,
            backup_root=replace(
                value.backup_root, acl_xattrs=frozenset({"system.posix_acl_access"})
            ),
        ),
        lambda value: replace(value, mapper_name="wrong-mapper"),
        lambda value: replace(
            value, device_mapper_uuid=f"CRYPT-LUKS2-{FILESYSTEM_UUID}-ent3-backup-vault"
        ),
        lambda value: replace(value, filesystem_uuid_device=BlockDeviceMetadata(253, 8)),
        lambda value: replace(value, slave_names=("nvme1n1p4",)),
        lambda value: replace(value, partitions=(replace(value.partitions[0], number=3),)),
        lambda value: replace(
            value,
            partitions=(
                replace(value.partitions[0], partuuid="33333333-3333-4333-8333-333333333333"),
            ),
        ),
        lambda value: replace(value, partuuid_device=BlockDeviceMetadata(259, 5)),
        lambda value: replace(value, disk_by_id_device=BlockDeviceMetadata(259, 1)),
        lambda value: replace(
            value, partitions=(replace(value.partitions[0], parent_is_device_mapper=True),)
        ),
        lambda value: replace(value, partitions=(value.partitions[0], value.partitions[0])),
        lambda value: replace(
            value,
            mountinfo=value.mountinfo
            + "43 42 8:9 / /srv/ent3-backups/postgres rw - ext4 /dev/other rw\n",
        ),
    ],
)
def test_identity_mismatches_fail_closed(
    operational_config: BackupConfig,
    valid_evidence: BackupVolumeEvidence,
    mutate,
) -> None:
    with pytest.raises(BackupVolumeIdentityError):
        _verify(operational_config, mutate(valid_evidence))


@pytest.mark.parametrize(
    ("uid", "gid", "groups"),
    [
        (1000, 1000, frozenset()),
        (993, 979, frozenset({976})),
        (993, 980, frozenset({976, 977})),
    ],
)
def test_unapproved_process_identity_fails_closed(
    operational_config: BackupConfig,
    valid_evidence: BackupVolumeEvidence,
    uid: int,
    gid: int,
    groups: frozenset[int],
) -> None:
    with pytest.raises(BackupVolumeIdentityError):
        _verify(operational_config, valid_evidence, uid=uid, gid=gid, groups=groups)


def test_incomplete_or_unapproved_operational_config_fails_closed(
    operational_config: BackupConfig,
) -> None:
    with pytest.raises(ValidationError):
        BackupConfig.model_validate(
            {
                **operational_config.model_dump(),
                "synthetic_backend": "enabled",
            },
            strict=True,
        )
    missing_luks = operational_config.model_copy(update={"expected_luks_uuid": None})
    with pytest.raises(BackupError, match="storage UUIDs are unset"):
        missing_luks.validate_operational()
    wrong_path = operational_config.model_copy(update={"backup_root": Path("/tmp/backups")})
    with pytest.raises(BackupError, match="backup root differs"):
        wrong_path.validate_operational()


def test_operational_cli_has_no_synthetic_provider_option() -> None:
    with pytest.raises(SystemExit) as exc_info:
        backup_main(["create", "--config", "/unused/config.toml", "--backend", "synthetic"])
    assert exc_info.value.code == 2


def test_unavailable_metadata_provider_fails_closed(
    operational_config: BackupConfig,
) -> None:
    from ent3.persistence.backup_volume import verify_backup_volume_identity

    class UnavailableProvider:
        def collect(self, _config: BackupConfig) -> BackupVolumeEvidence:
            raise OSError("synthetic missing sysfs evidence")

    with pytest.raises(BackupVolumeIdentityError, match="identity verification failed"):
        verify_backup_volume_identity(operational_config, provider=UnavailableProvider())


def test_operational_cli_stays_blocked_after_identity_check(
    operational_config: BackupConfig,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import ent3.persistence.backup as backup_module

    monkeypatch.setattr(backup_module, "load_backup_config", lambda _path: operational_config)
    monkeypatch.setattr(backup_module, "verify_backup_volume_identity", lambda _config: None)

    def forbidden_service(*_args: object, **_kwargs: object) -> object:
        pytest.fail("path-based service construction must stay blocked until MNT-I02-I04")

    monkeypatch.setattr(backup_module, "BackupService", forbidden_service)
    assert backup_main(["create", "--config", "/unused/config.toml"]) == 1
    assert "backup failed closed" in capsys.readouterr().err
