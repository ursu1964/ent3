"""Unprivileged, read-only identity checks for the future ENT3 backup mount.

This module verifies mount and device metadata only. It does not open block devices, perform
destination I/O, mount/unmount filesystems, or make path-based backup operations race-safe.
"""

from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class BackupVolumeIdentityError(RuntimeError):
    """The configured backup mount cannot be proven to be the approved volume."""


@dataclass(frozen=True, slots=True)
class MountInfoRecord:
    mount_id: int
    parent_id: int
    major: int
    minor: int
    root: str
    mountpoint: str
    mount_options: frozenset[str]
    filesystem_type: str
    source: str
    super_options: frozenset[str]


@dataclass(frozen=True, slots=True)
class DirectoryMetadata:
    uid: int
    gid: int
    mode: int
    device_major: int
    device_minor: int
    mount_id: int
    acl_xattrs: frozenset[str]


@dataclass(frozen=True, slots=True)
class BlockDeviceMetadata:
    major: int
    minor: int


@dataclass(frozen=True, slots=True)
class PartitionMetadata:
    name: str
    major: int
    minor: int
    number: int
    partuuid: str
    parent_name: str
    parent_major: int
    parent_minor: int
    parent_is_partition: bool
    parent_is_device_mapper: bool


@dataclass(frozen=True, slots=True)
class BackupVolumeEvidence:
    mountinfo: str
    mountpoint: DirectoryMetadata
    backup_root: DirectoryMetadata
    mount_source: BlockDeviceMetadata
    mapper: BlockDeviceMetadata
    filesystem_uuid_device: BlockDeviceMetadata
    partuuid_device: BlockDeviceMetadata
    disk_by_id_device: BlockDeviceMetadata
    mapper_name: str
    device_mapper_uuid: str
    slave_names: tuple[str, ...]
    partitions: tuple[PartitionMetadata, ...]


class BackupVolumeMetadataProvider(Protocol):
    """Supplies kernel/device-node metadata without opening block-device contents."""

    def collect(self, config: BackupVolumeConfig) -> BackupVolumeEvidence: ...


class BackupVolumeConfig(Protocol):
    @property
    def backup_mountpoint(self) -> Path: ...

    @property
    def backup_root(self) -> Path: ...

    @property
    def expected_filesystem_type(self) -> str: ...

    @property
    def expected_filesystem_uuid(self) -> str | None: ...

    @property
    def expected_mapper_name(self) -> str: ...

    @property
    def expected_luks_type(self) -> str: ...

    @property
    def expected_luks_uuid(self) -> str | None: ...

    @property
    def expected_partition_partuuid(self) -> str: ...

    @property
    def expected_disk_by_id(self) -> str: ...

    @property
    def expected_mount_options(self) -> str: ...

    @property
    def expected_service_uid(self) -> int: ...

    @property
    def expected_service_gid(self) -> int: ...

    def validate_operational(self) -> None: ...


_DM_LUKS_UUID = re.compile(
    r"^CRYPT-LUKS2-([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12})-.+$"
)
_MAJOR_MINOR = re.compile(r"^(0|[1-9][0-9]*):(0|[1-9][0-9]*)$")
_ACL_XATTRS = frozenset({"system.posix_acl_access", "system.posix_acl_default"})


def _decode_mount_field(value: str) -> str:
    result: list[str] = []
    index = 0
    while index < len(value):
        if value[index] != "\\":
            result.append(value[index])
            index += 1
            continue
        escaped = value[index + 1 : index + 4]
        if len(escaped) != 3 or any(char not in "01234567" for char in escaped):
            raise BackupVolumeIdentityError("mountinfo contains an invalid escape")
        result.append(chr(int(escaped, 8)))
        index += 4
    return "".join(result)


def parse_mountinfo(payload: str) -> tuple[MountInfoRecord, ...]:
    """Parse all Linux mountinfo rows strictly; malformed rows invalidate the evidence."""
    if not payload or not payload.endswith("\n"):
        raise BackupVolumeIdentityError("mountinfo is empty or truncated")
    records: list[MountInfoRecord] = []
    mount_ids: set[int] = set()
    for line in payload.splitlines():
        if line.count(" - ") != 1:
            raise BackupVolumeIdentityError("mountinfo row has an invalid separator")
        left, right = line.split(" - ", maxsplit=1)
        left_fields = left.split()
        right_fields = right.split()
        if len(left_fields) < 6 or len(right_fields) != 3:
            raise BackupVolumeIdentityError("mountinfo row has an invalid field count")
        try:
            mount_id = int(left_fields[0], 10)
            parent_id = int(left_fields[1], 10)
        except ValueError as exc:
            raise BackupVolumeIdentityError("mountinfo has a malformed mount identifier") from exc
        if mount_id < 1 or parent_id < 1 or mount_id in mount_ids:
            raise BackupVolumeIdentityError("mountinfo has a duplicate or invalid mount identifier")
        mount_ids.add(mount_id)
        device_match = _MAJOR_MINOR.fullmatch(left_fields[2])
        if device_match is None:
            raise BackupVolumeIdentityError("mountinfo has a malformed device number")
        major, minor = (int(value, 10) for value in device_match.groups())
        mount_options = left_fields[5].split(",")
        super_options = right_fields[2].split(",")
        if (
            not mount_options
            or any(not item for item in mount_options)
            or len(mount_options) != len(set(mount_options))
            or not super_options
            or any(not item for item in super_options)
            or len(super_options) != len(set(super_options))
        ):
            raise BackupVolumeIdentityError("mountinfo has duplicate or empty mount options")
        records.append(
            MountInfoRecord(
                mount_id=mount_id,
                parent_id=parent_id,
                major=major,
                minor=minor,
                root=_decode_mount_field(left_fields[3]),
                mountpoint=_decode_mount_field(left_fields[4]),
                mount_options=frozenset(mount_options),
                filesystem_type=right_fields[0],
                source=_decode_mount_field(right_fields[1]),
                super_options=frozenset(super_options),
            )
        )
    if not records:
        raise BackupVolumeIdentityError("mountinfo contains no records")
    return tuple(records)


def _require_same_device(*devices: BlockDeviceMetadata) -> None:
    expected = (devices[0].major, devices[0].minor)
    if any((device.major, device.minor) != expected for device in devices[1:]):
        raise BackupVolumeIdentityError("block-device identities are contradictory")


def _require_directory(
    actual: DirectoryMetadata,
    *,
    uid: int,
    gid: int,
    mode: int,
    device: tuple[int, int],
    mount_id: int,
) -> None:
    if (actual.uid, actual.gid, actual.mode) != (uid, gid, mode):
        raise BackupVolumeIdentityError("backup directory ownership or mode is unsafe")
    if (actual.device_major, actual.device_minor) != device or actual.mount_id != mount_id:
        raise BackupVolumeIdentityError("backup directory is not on the verified mount")
    if actual.acl_xattrs & _ACL_XATTRS:
        raise BackupVolumeIdentityError("backup directory has a POSIX ACL")


def verify_backup_volume_evidence(
    config: BackupVolumeConfig,
    evidence: BackupVolumeEvidence,
    *,
    effective_uid: int,
    effective_gid: int,
    supplementary_gids: frozenset[int],
) -> MountInfoRecord:
    """Validate complete identity evidence without touching destination contents."""
    config.validate_operational()
    if effective_uid != config.expected_service_uid or effective_gid != config.expected_service_gid:
        raise BackupVolumeIdentityError(
            "backup process identity is not the approved service identity"
        )
    if supplementary_gids - {effective_gid} != frozenset({976}):
        raise BackupVolumeIdentityError("backup process supplementary groups are not approved")

    mountpoint = str(config.backup_mountpoint)
    backup_root = str(config.backup_root)
    records = parse_mountinfo(evidence.mountinfo)
    target_records = tuple(record for record in records if record.mountpoint == mountpoint)
    if len(target_records) != 1:
        raise BackupVolumeIdentityError("expected exactly one mount at the configured mountpoint")
    record = target_records[0]
    if record.root != "/" or record.filesystem_type != config.expected_filesystem_type:
        raise BackupVolumeIdentityError("mount root or filesystem type is not approved")
    required_options = frozenset(config.expected_mount_options.split(","))
    if (
        not required_options <= record.mount_options
        or "ro" in record.mount_options
        or {"dev", "suid", "exec"} & record.mount_options
        or "rw" not in record.super_options
        or "ro" in record.super_options
        or {"dev", "suid", "exec"} & record.super_options
    ):
        raise BackupVolumeIdentityError("mount options are incomplete or read-only")
    if any(
        Path(other.mountpoint) != Path(mountpoint)
        and Path(mountpoint) in Path(other.mountpoint).parents
        for other in records
    ):
        raise BackupVolumeIdentityError("nested mount exists beneath the backup mount")
    if any(other.mountpoint == backup_root for other in records):
        raise BackupVolumeIdentityError("backup root is a separate mount")

    mount_device = BlockDeviceMetadata(record.major, record.minor)
    _require_same_device(
        mount_device,
        evidence.mount_source,
        evidence.mapper,
        evidence.filesystem_uuid_device,
    )
    _require_directory(
        evidence.mountpoint,
        uid=0,
        gid=config.expected_service_gid,
        mode=0o710,
        device=(record.major, record.minor),
        mount_id=record.mount_id,
    )
    _require_directory(
        evidence.backup_root,
        uid=config.expected_service_uid,
        gid=config.expected_service_gid,
        mode=0o700,
        device=(record.major, record.minor),
        mount_id=record.mount_id,
    )

    dm_match = _DM_LUKS_UUID.fullmatch(evidence.device_mapper_uuid)
    if evidence.mapper_name != config.expected_mapper_name or dm_match is None:
        raise BackupVolumeIdentityError("mapper name or device-mapper UUID is not approved")
    if dm_match.group(1).lower() != config.expected_luks_uuid:
        raise BackupVolumeIdentityError("device-mapper LUKS UUID does not match configuration")
    if config.expected_luks_type != "LUKS2":
        raise BackupVolumeIdentityError("only the approved LUKS2 type is accepted")
    if len(evidence.slave_names) != 1 or len(evidence.partitions) != 1:
        raise BackupVolumeIdentityError("LUKS mapper must have exactly one backing partition")
    partition = evidence.partitions[0]
    if partition.name != evidence.slave_names[0]:
        raise BackupVolumeIdentityError("mapper slave metadata is contradictory")
    if (
        partition.number != 4
        or partition.partuuid.lower() != config.expected_partition_partuuid
        or partition.parent_is_partition
        or partition.parent_is_device_mapper
    ):
        raise BackupVolumeIdentityError("backing partition metadata is not approved")
    if (partition.major, partition.minor) != (
        evidence.partuuid_device.major,
        evidence.partuuid_device.minor,
    ):
        raise BackupVolumeIdentityError("PARTUUID link does not identify the mapper slave")
    if (partition.parent_major, partition.parent_minor) != (
        evidence.disk_by_id_device.major,
        evidence.disk_by_id_device.minor,
    ):
        raise BackupVolumeIdentityError("physical disk by-id link does not match partition parent")
    return record


def verify_backup_volume_identity(
    config: BackupVolumeConfig,
    *,
    provider: BackupVolumeMetadataProvider | None = None,
) -> MountInfoRecord:
    """Collect and validate live unprivileged mount/device identity metadata."""
    config.validate_operational()
    source = provider if provider is not None else LinuxBackupVolumeMetadataProvider()
    try:
        evidence = source.collect(config)
        return verify_backup_volume_evidence(
            config,
            evidence,
            effective_uid=os.geteuid(),
            effective_gid=os.getegid(),
            supplementary_gids=frozenset(os.getgroups()),
        )
    except BackupVolumeIdentityError:
        raise
    except Exception as exc:
        raise BackupVolumeIdentityError("backup volume identity verification failed") from exc


class LinuxBackupVolumeMetadataProvider:
    """Collect public kernel/device metadata without opening block-device contents."""

    def collect(self, config: BackupVolumeConfig) -> BackupVolumeEvidence:
        config.validate_operational()
        mountpoint = config.backup_mountpoint
        backup_root = config.backup_root
        _require_absolute_clean_path(mountpoint)
        _require_absolute_clean_path(backup_root)
        _check_no_symlink_components(mountpoint)
        _check_no_symlink_components(backup_root)

        mountinfo = _read_mountinfo()
        mount_fd, mount_meta = _open_directory_metadata(mountpoint)
        try:
            backup_fd, backup_meta = _open_directory_metadata(backup_root)
            try:
                mapper_path = Path("/dev/mapper") / config.expected_mapper_name
                mapper = _block_device_metadata(mapper_path)
                fs_uuid_path = Path("/dev/disk/by-uuid") / str(config.expected_filesystem_uuid)
                fs_uuid_device = _block_device_metadata(fs_uuid_path)
                partuuid_path = Path("/dev/disk/by-partuuid") / config.expected_partition_partuuid
                partuuid_device = _block_device_metadata(partuuid_path)
                disk_device = _block_device_metadata(Path(config.expected_disk_by_id))
                major_minor = f"{mapper.major}:{mapper.minor}"
                sysfs_device = Path("/sys/dev/block") / major_minor
                mapper_name = _read_small_text(sysfs_device / "dm" / "name").strip()
                dm_uuid = _read_small_text(sysfs_device / "dm" / "uuid").strip()
                slaves_dir = sysfs_device / "slaves"
                try:
                    slave_names = tuple(sorted(os.listdir(slaves_dir)))
                except OSError as exc:
                    raise BackupVolumeIdentityError("mapper slave metadata is unavailable") from exc
                partitions = tuple(_partition_metadata(name) for name in slave_names)
                mount_source = _mount_source_device(config, mapper, mountinfo)
                return BackupVolumeEvidence(
                    mountinfo=mountinfo,
                    mountpoint=mount_meta,
                    backup_root=backup_meta,
                    mount_source=mount_source,
                    mapper=mapper,
                    filesystem_uuid_device=fs_uuid_device,
                    partuuid_device=partuuid_device,
                    disk_by_id_device=disk_device,
                    mapper_name=mapper_name,
                    device_mapper_uuid=dm_uuid,
                    slave_names=slave_names,
                    partitions=partitions,
                )
            finally:
                os.close(backup_fd)
        finally:
            os.close(mount_fd)


class BackupVolumeGuard:
    """Pinned mount and destination descriptors for descriptor-relative backup I/O."""

    def __init__(
        self,
        *,
        mount_fd: int | None,
        root_fd: int,
        mountpoint: Path | None,
        backup_root: Path,
        revalidator: tuple[BackupVolumeConfig, BackupVolumeMetadataProvider | None] | None,
    ) -> None:
        self.mount_fd = mount_fd
        self.root_fd = root_fd
        self.mountpoint = mountpoint
        self.backup_root = backup_root
        self._revalidator = revalidator
        self.identity_verified = revalidator is not None
        root_stat = os.fstat(root_fd)
        self._root_identity = (root_stat.st_dev, root_stat.st_ino, _fd_mount_id(root_fd))
        if mount_fd is None:
            self._mount_identity = None
        else:
            mount_stat = os.fstat(mount_fd)
            self._mount_identity = (mount_stat.st_dev, mount_stat.st_ino, _fd_mount_id(mount_fd))
        self._closed = False

    @classmethod
    def open_verified(
        cls,
        config: BackupVolumeConfig,
        *,
        provider: BackupVolumeMetadataProvider | None = None,
    ) -> BackupVolumeGuard:
        """Verify live identity, pin both directories, then verify the pinned objects again."""
        first_record = verify_backup_volume_identity(config, provider=provider)
        mount_fd = _open_directory_path(config.backup_mountpoint, path_only=True)
        try:
            root_fd = os.open(
                "postgres",
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=mount_fd,
            )
        except OSError as exc:
            os.close(mount_fd)
            raise BackupVolumeIdentityError("verified backup root could not be pinned") from exc
        try:
            guard = cls(
                mount_fd=mount_fd,
                root_fd=root_fd,
                mountpoint=config.backup_mountpoint,
                backup_root=config.backup_root,
                revalidator=(config, provider),
            )
        except Exception:
            os.close(root_fd)
            os.close(mount_fd)
            raise
        try:
            if guard._mount_identity is None or guard._root_identity[2] != first_record.mount_id:
                raise BackupVolumeIdentityError("pinned directory mount IDs do not match evidence")
            guard.revalidate()
            return guard
        except Exception:
            guard.close()
            raise

    @classmethod
    def open_test_root(cls, path: Path) -> BackupVolumeGuard:
        """Open a local directory for isolated tests; never selected by the operational CLI."""
        root_fd = _open_directory_path(path, path_only=False)
        try:
            return cls(
                mount_fd=None,
                root_fd=root_fd,
                mountpoint=None,
                backup_root=path,
                revalidator=None,
            )
        except Exception:
            os.close(root_fd)
            raise

    def revalidate(self) -> None:
        """Fail if the live mount/path no longer names the pinned filesystem objects."""
        if self._closed:
            raise BackupVolumeIdentityError("backup volume guard is closed")
        if self._revalidator is None:
            if self.mount_fd is not None:
                raise BackupVolumeIdentityError("backup volume revalidator is unavailable")
            self._verify_pinned_root()
            live_root_fd = _open_directory_path(self.backup_root, path_only=False)
            try:
                if _directory_identity(live_root_fd) != self._root_identity:
                    raise BackupVolumeIdentityError("backup root path was replaced")
            finally:
                os.close(live_root_fd)
            return
        config, provider = self._revalidator
        record = verify_backup_volume_identity(config, provider=provider)
        assert self.mount_fd is not None and self.mountpoint is not None
        live_mount_fd = _open_directory_path(self.mountpoint, path_only=True)
        try:
            live_root_fd = os.open(
                "postgres",
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=live_mount_fd,
            )
            try:
                if record.mount_id != self._root_identity[2]:
                    raise BackupVolumeIdentityError("backup mount ID changed during execution")
                if _directory_identity(live_mount_fd) != self._mount_identity:
                    raise BackupVolumeIdentityError("backup mountpoint was replaced")
                if _directory_identity(live_root_fd) != self._root_identity:
                    raise BackupVolumeIdentityError("backup destination was replaced")
                self._verify_pinned_root()
            finally:
                os.close(live_root_fd)
        finally:
            os.close(live_mount_fd)

    def _verify_pinned_root(self) -> None:
        if _directory_identity(self.root_fd) != self._root_identity:
            raise BackupVolumeIdentityError("pinned backup root identity changed")
        if self.mount_fd is not None and _directory_identity(self.mount_fd) != self._mount_identity:
            raise BackupVolumeIdentityError("pinned mountpoint identity changed")

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            os.close(self.root_fd)
        finally:
            if self.mount_fd is not None:
                os.close(self.mount_fd)

    def __enter__(self) -> BackupVolumeGuard:
        if self._closed:
            raise BackupVolumeIdentityError("backup volume guard is closed")
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _directory_identity(fd: int) -> tuple[int, int, int]:
    metadata = os.fstat(fd)
    if not stat.S_ISDIR(metadata.st_mode):
        raise BackupVolumeIdentityError("pinned backup path is no longer a directory")
    return metadata.st_dev, metadata.st_ino, _fd_mount_id(fd)


def _open_directory_path(path: Path, *, path_only: bool) -> int:
    """Open an absolute directory by a no-follow component walk from the root."""
    _require_absolute_clean_path(path)
    flags = (getattr(os, "O_PATH", os.O_RDONLY) if path_only else os.O_RDONLY)
    flags |= os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    current_fd = os.open("/", flags)
    try:
        for component in path.parts[1:]:
            next_fd = os.open(component, flags, dir_fd=current_fd)
            os.close(current_fd)
            current_fd = next_fd
        return current_fd
    except OSError as exc:
        os.close(current_fd)
        raise BackupVolumeIdentityError("backup directory path walk failed") from exc


def _require_absolute_clean_path(path: Path) -> None:
    if not path.is_absolute() or ".." in path.parts or path == Path("/"):
        raise BackupVolumeIdentityError("configured backup paths must be clean absolute paths")


def _check_no_symlink_components(path: Path) -> None:
    current = Path("/")
    for component in path.parts[1:]:
        current /= component
        try:
            metadata = os.lstat(current)
        except OSError as exc:
            raise BackupVolumeIdentityError("backup path component is unavailable") from exc
        if stat.S_ISLNK(metadata.st_mode):
            raise BackupVolumeIdentityError("backup path contains a symbolic link")


def _open_directory_metadata(path: Path) -> tuple[int, DirectoryMetadata]:
    flags = getattr(os, "O_PATH", os.O_RDONLY) | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = -1
    try:
        fd = os.open(path, flags)
        metadata = os.fstat(fd)
        mount_id = _fd_mount_id(fd)
        xattrs = frozenset(os.listxattr(path, follow_symlinks=False))
    except (OSError, BackupVolumeIdentityError) as exc:
        if fd >= 0:
            os.close(fd)
        raise BackupVolumeIdentityError(
            "directory identity or ACL metadata is unavailable"
        ) from exc
    if not stat.S_ISDIR(metadata.st_mode):
        os.close(fd)
        raise BackupVolumeIdentityError("backup path is not a directory")
    return fd, DirectoryMetadata(
        uid=metadata.st_uid,
        gid=metadata.st_gid,
        mode=stat.S_IMODE(metadata.st_mode),
        device_major=os.major(metadata.st_dev),
        device_minor=os.minor(metadata.st_dev),
        mount_id=mount_id,
        acl_xattrs=xattrs & _ACL_XATTRS,
    )


def _fd_mount_id(fd: int) -> int:
    try:
        payload = Path(f"/proc/self/fdinfo/{fd}").read_text(encoding="ascii")
    except OSError as exc:
        raise BackupVolumeIdentityError("open directory mount ID is unavailable") from exc
    matches = re.findall(r"^mnt_id:\s*([0-9]+)$", payload, re.MULTILINE)
    if len(matches) != 1:
        raise BackupVolumeIdentityError("open directory has missing or ambiguous mount ID")
    return int(matches[0], 10)


def directory_fd_mount_id(fd: int) -> int:
    """Return the kernel mount ID for an already-open descriptor, failing closed."""
    return _fd_mount_id(fd)


def _block_device_metadata(path: Path) -> BlockDeviceMetadata:
    try:
        metadata = os.stat(path)
    except OSError as exc:
        raise BackupVolumeIdentityError("expected block-device metadata is unavailable") from exc
    if not stat.S_ISBLK(metadata.st_mode):
        raise BackupVolumeIdentityError("expected identity path is not a block device")
    return BlockDeviceMetadata(os.major(metadata.st_rdev), os.minor(metadata.st_rdev))


def _read_mountinfo() -> str:
    try:
        return Path("/proc/self/mountinfo").read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise BackupVolumeIdentityError("mountinfo is unavailable") from exc


def _read_small_text(path: Path) -> str:
    try:
        with path.open("rb") as stream:
            payload = stream.read(4097)
    except OSError as exc:
        raise BackupVolumeIdentityError("required sysfs metadata is unavailable") from exc
    if len(payload) > 4096:
        raise BackupVolumeIdentityError("required sysfs metadata is unexpectedly large")
    try:
        return payload.decode("ascii")
    except UnicodeDecodeError as exc:
        raise BackupVolumeIdentityError("required sysfs metadata is malformed") from exc


def _mount_source_device(
    config: BackupVolumeConfig,
    mapper: BlockDeviceMetadata,
    mountinfo: str,
) -> BlockDeviceMetadata:
    records = parse_mountinfo(mountinfo)
    targets = [record for record in records if record.mountpoint == str(config.backup_mountpoint)]
    if len(targets) != 1 or not targets[0].source.startswith("/dev/"):
        raise BackupVolumeIdentityError("mount source is missing or ambiguous")
    source = _block_device_metadata(Path(targets[0].source))
    _require_same_device(mapper, source)
    return source


def _partition_metadata(name: str) -> PartitionMetadata:
    if not name or "/" in name or name in {".", ".."}:
        raise BackupVolumeIdentityError("mapper has an invalid slave name")
    class_path = Path("/sys/class/block") / name
    try:
        device_path = _read_small_text(class_path / "dev").strip()
        partition_number = int(_read_small_text(class_path / "partition").strip())
        uevent = _read_small_text(class_path / "uevent")
        resolved = class_path.resolve(strict=True)
    except (OSError, ValueError, UnicodeError) as exc:
        raise BackupVolumeIdentityError("mapper slave partition metadata is unavailable") from exc
    device_match = _MAJOR_MINOR.fullmatch(device_path)
    if device_match is None:
        raise BackupVolumeIdentityError("partition has malformed major/minor metadata")
    partuuids = re.findall(r"^PARTUUID=(.+)$", uevent, re.MULTILINE)
    if len(partuuids) != 1:
        raise BackupVolumeIdentityError("partition PARTUUID metadata is missing or ambiguous")
    parent_path = resolved.parent
    parent_name = parent_path.name
    try:
        parent_dev = _read_small_text(parent_path / "dev").strip()
    except (OSError, UnicodeError) as exc:
        raise BackupVolumeIdentityError("physical parent disk metadata is unavailable") from exc
    parent_match = _MAJOR_MINOR.fullmatch(parent_dev)
    if parent_match is None:
        raise BackupVolumeIdentityError("parent disk has malformed major/minor metadata")
    parent_class_path = Path("/sys/class/block") / parent_name
    return PartitionMetadata(
        name=name,
        major=int(device_match.group(1), 10),
        minor=int(device_match.group(2), 10),
        number=partition_number,
        partuuid=partuuids[0].lower(),
        parent_name=parent_name,
        parent_major=int(parent_match.group(1), 10),
        parent_minor=int(parent_match.group(2), 10),
        parent_is_partition=(parent_class_path / "partition").exists(),
        parent_is_device_mapper=(parent_class_path / "dm").exists(),
    )
