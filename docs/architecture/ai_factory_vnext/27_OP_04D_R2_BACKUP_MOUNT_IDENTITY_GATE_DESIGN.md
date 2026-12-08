# OP-04D-R2 — Mandatory Backup Mount Identity Gate Design

**Status (updated 2026-12-07):** MNT-I01 through MNT-I04A are locally accepted at implementation and isolated-regression level. MNT-I04B remains pending. No operational backup acceptance is claimed; operational backup execution remains blocked.

## 1. Existing implementation findings

The initial source inspection found that `BackupConfig` had only `backup_root` and no expected mountpoint, filesystem UUID/type, mapper name, LUKS UUID, partition PARTUUID, disk identity, or capacity policy. MNT-I01 adds those strict configuration fields and a separate operational validator. The legacy `validate_runtime()` still performs the older path/mode checks for the test seam; it is not the mount identity guard.

MNT-I02 replaces backup destination locking, staging, file creation, hashing, cleanup, and publication with descriptor-relative operations against held directory descriptors. The production PostgreSQL backend and operational CLI remain blocked pending MNT-I04B.

The proposed oneshot unit in report 19 allows writes to `/srv/ent3-backups/postgres` through `ReadWritePaths`; that directive does not prove that the expected filesystem is mounted there. A systemd dependency alone also cannot protect direct CLI invocation.

Before MNT-I01, the existing path `/srv/ent3-backups/postgres` was on the primary/root filesystem, owned by `ent3-backup:ent3-backup` mode 0700. Its parent was root:root mode 0755, so path-only code could write there when the encrypted mount was absent. The operational CLI and production backend now fail closed; MNT-I02 adds pinned descriptor operations and MNT-I03 application-level capacity enforcement. Final service/underlay integration remains a blocker.

## 2. Required identity chain

The future accepted configuration must pin this entire chain. Values not yet generated are explicitly pending; do not use placeholders in an operational config.

| Layer | Required identity | Status |
|---|---|---|
| Mountpoint | `/srv/ent3-backups`, an exact mountpoint (not an inherited root mount or a nested bind/subdirectory) | Proposed |
| Backup root | `/srv/ent3-backups/postgres` | Existing path; currently on primary filesystem |
| Filesystem | ext4, mounted read/write with `nodev,nosuid,noexec`; expected filesystem UUID | UUID unavailable until separately approved filesystem creation |
| Mapper | `/dev/mapper/ent3-backup-vault`, device-mapper name `ent3-backup-vault` | Proposed name |
| LUKS container | Expected LUKS UUID and LUKS2 type | UUID unavailable until approved STOR-07 initialization |
| Backing partition | PARTUUID `4DEC5DAC-A0A7-4F2C-8F47-CA4D6A563E93` | Owner-reported STOR-06 result |
| Physical disk | `/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907` resolving to the approved WD NVMe | Owner-reported inventory; reverify at provisioning |

Configuration fields should include fixed `backup_mountpoint`, `backup_root`, `expected_fstype`, `expected_mapper_name`, `expected_partition_partuuid`, and `expected_disk_by_id`, plus exact `expected_filesystem_uuid` and `expected_luks_uuid` after those ceremonies. Keep the existing `backup_root` field for compatibility or replace it in a separately reviewed schema migration; reject unknown/empty expected identity fields. Store the resulting operational config root-controlled and non-writable by service identities. The expected UUIDs are public metadata, not credentials.

## 3. Application guard design

Add a single `BackupVolumeGuard` (name illustrative) used by the CLI and service before any backup work. Do not rely on only a shell wrapper: the installed console script and direct Python API must fail closed too.

### 3.1 Resolve and verify the mount

1. Open the mountpoint through a symlink-free path walk from `/` (prefer `openat2` with `RESOLVE_NO_SYMLINKS|RESOLVE_NO_MAGICLINKS`; if unsupported, fail closed or use a reviewed component-by-component `openat(O_DIRECTORY|O_NOFOLLOW)` walk). Verify the target is a directory.
2. Parse `/proc/self/mountinfo` strictly. Reject malformed or duplicate relevant records. Require exactly one record whose mountpoint is `/srv/ent3-backups`; require the filesystem root field `/` (reject a bind mount/subtree), `ext4`, `rw`, and required `nodev,nosuid,noexec` options. Reject nested mounts under the backup mount and any mount at the backup root itself.
3. Compare the mount record major:minor with `fstat()` of the open mountpoint and with the block device node `/dev/mapper/ent3-backup-vault` (compare `st_rdev`, do not compare strings alone). The mount must not resolve to `/`, the PostgreSQL data filesystem, another partition, overlay, tmpfs, or an unexpected mapper.
4. Check the exact configured ext4 UUID by resolving `/dev/disk/by-uuid/<expected_filesystem_uuid>` and requiring its block-device major:minor to equal the mapper device. Fail if missing, duplicate/ambiguous, stale, or mapped to another device. A read-only `blkid -p` check may be used in provisioning diagnostics, but runtime authorization should not depend on a privileged subprocess or stale blkid cache.
5. Verify the mapper's kernel device-mapper UUID/type reports LUKS2 and the configured LUKS UUID. Verify its sysfs slave set is exactly the one partition whose PARTUUID is the approved value. Resolve that partition's parent disk through sysfs and verify the approved EUI by-id link resolves to that same parent. Reject extra slaves, loops, partitions, missing sysfs metadata, malformed DM UUID, or any mismatch. Do not infer the physical source from the mapper's human-readable name alone.
6. Compare the mountpoint descriptor's mount ID (`statx`, `STATX_MNT_ID`) with the parsed mount record. Require the backup-root descriptor to have that same mount ID and filesystem device. Mountinfo, device nodes, symlinks, and sysfs can change between checks; perform a final identity comparison before mutation/publication.

The service should use no `CAP_SYS_ADMIN`, no raw-disk write access, and no added `disk` group. The implementation must be able to read the required mountinfo/sysfs and public device-node metadata as `ent3-backup`; if the host denies a check, fail closed rather than broadening permissions or granting capabilities. Prefer kernel metadata over parsing human-oriented `lsblk` output at runtime.

### 3.2 Pin filesystem access and close races

A validate-then-use sequence against absolute paths is insufficient. Return a guard object holding open descriptors for the verified mount root and `postgres` directory for the complete backup lifetime. Record mount ID, device major:minor, filesystem UUID, mapper DM UUID, and backing partition identity in the guard.

Perform all destination operations relative to those descriptors: create the lock and staging directory with `openat`/`mkdirat`, open files with `O_EXCL|O_NOFOLLOW`, hash/read through file descriptors, clean up only the operation's own staging directory by descriptor, and publish with `renameat2(RENAME_NOREPLACE)` relative to the verified filesystem descriptor. Do not reopen destination paths by absolute pathname after validation. If Python's path APIs cannot provide the required descriptor-relative and no-follow semantics for a particular operation, add a small, reviewed syscall wrapper or fail closed; do not silently fall back to `Path` operations.

Revalidate mount ID and identity before staging, before accepting dump output, before manifest publication, and immediately before final rename. Hold the existing exclusive backup lock on the verified filesystem. If the mount identity changes or any descriptor operation fails, abort without publishing; clean only the job's own staging artifacts via the pinned descriptors and report cleanup failure. Never follow a changed path into the primary filesystem. A descriptor pins the filesystem object, but does not prevent root from forcibly removing the mapper/device; systemd lifecycle ordering and explicit stop-before-unmount remain required.

### 3.3 Filesystem and destination permissions

After existing contents are assessed and separately dispositioned, prepare the *underlying unmounted mountpoint* `/srv/ent3-backups` as `root:root` mode 000 with no named ACL entries. This blocks UID 993 from traversing to the current primary-filesystem `postgres` directory if the encrypted filesystem is absent. Do not make this change until its current contents have been reviewed and the owner separately approves the provisioning step.

On the mounted ext4 filesystem, proposed metadata is:

| Path | Owner:group | Mode | Access |
|---|---|---:|---|
| Mounted filesystem root `/srv/ent3-backups` | `root:ent3-backup` (0:980) | 0710 | root administers; backup service can traverse by its primary group, cannot list |
| `/srv/ent3-backups/postgres` | `ent3-backup:ent3-backup` (993:980) | 0700 | backup service writes/reads; root administers; no other reader |
| Underlying unmounted `/srv/ent3-backups` on primary root FS | `root:root` (0:0) | 000 | root only; service cannot traverse or write fallback data |

Require expected UID/GID/mode exactly, no symlink components, no unexpected ACL grants, and no nested filesystems below `postgres`. At runtime also require effective UID 993 and primary GID 980. Systemd supplementary GID 976 is only the signer-socket group and grants no destination access. Enforce service umask 0077. Root remains a trusted administrator and can bypass DAC; this design protects against missing/wrong mounts and non-root service execution, not a malicious host root.

### 3.4 Capacity gate

Use `fstatvfs()` on the verified backup-root descriptor, not a path that may resolve to another filesystem. Check free bytes and free inodes before staging and again before publication. Include existing completed sets, stale staging remnants, other filesystem use, estimated current dump growth, concurrent operation allowance, filesystem metadata overhead, and restoration scratch requirements. Retain the single-job lock.

Previously proposed values remain subject to explicit approval: retain at least 200 GiB free after the projected operation; warn at 50 GiB aggregate backup storage and stop at the proposed 100 GiB aggregate operational ceiling. The ceiling is not a hard quota unless code adds race-safe aggregate accounting and reservation; the current code does not enforce it. Automatic scheduling and deletion remain disabled. Capacity cannot be confirmed until ext4 exists and the expected volume is mounted.

## 4. systemd and operational controls

The future oneshot unit should remain `User=ent3-backup`, `Group=ent3-backup`, and only `SupplementaryGroups=ent3-backup-authority-socket`; preserve `NoNewPrivileges=yes`, `ProtectSystem=strict`, `ProtectHome=yes`, empty capability sets, `UMask=0077`, and the narrow `ReadWritePaths=/srv/ent3-backups/postgres`.

Add a required mount dependency for `/srv/ent3-backups/postgres`, and a `BindsTo=`/`After=` dependency on the exact generated mount unit so a systemd-managed unmount stops the backup unit. Determine the escaped mount-unit name with `systemd-escape --path --suffix=mount /srv/ent3-backups` during unit review. `RequiresMountsFor=` and `BindsTo=` improve startup/lifecycle behavior; they do not replace the application identity guard and do not constrain direct CLI calls. Do not add a crypttab passphrase file or unattended unlock. The owner must open the mapper and mount it interactively under separately approved STOR-07–STOR-12 procedures before a manual one-shot backup.

Mount policy must be fail-closed: no `nofail` behavior that permits backup operation while missing; no automatic timer; stop backup before unmount/mapper close. A read-only unit `ConditionPathIsMountPoint=` alone is not sufficient because it checks only mountpoint status, not UUID/device identity.

## 5. Acceptance tests after implementation

These are proposed tests, not run. Exercise the guard with injected fixture metadata first; then use an isolated disposable loopback/VM environment for any privileged mount integration tests under separate authorization. Never use the production NVMe for tests.

**Positive cases**

* Exact mountpoint, ext4 UUID, rw/nodev/nosuid/noexec options, expected mount ID and major:minor.
* Expected mapper name and LUKS2 DM UUID, exactly one sysfs slave matching the PARTUUID, and parent resolving to the approved EUI by-id disk.
* Expected root and backup-root owners/modes, service identity, ACL state, capacity and inode reserve all pass.
* One synthetic backup stages and publishes on the fixture mount; all output remains on its major:minor and publication is no-replace.

**Negative cases (each must reject before any backup write)**

* No mount; root filesystem fallback; wrong mountpoint; wrong mount root/bind/subtree; nested mount; wrong filesystem type/UUID; read-only mount; missing required mount options.
* Wrong mapper path/name/major:minor, plain dm-crypt or wrong LUKS UUID, absent mapper, unexpected or multiple slaves, wrong partition PARTUUID, wrong physical disk EUI, or changed device links/sysfs.
* Symlink in any path component; duplicate/malformed mountinfo; unavailable or unreadable sysfs/proc data; duplicate/stale UUID link.
* Wrong process UID/GID, owner/group/mode mismatch, ACL grant, writable/listable underlying mountpoint, or untrusted nested destination.
* Insufficient free-byte or inode reserve; aggregate warning/max policy threshold; lock contention; existing backup ID.
* Inject unmount/remount or mapper change after initial validation, during staging, before signing, and immediately before rename. Assert no final set and no fallback write on the primary filesystem; cleanup touches only the original staging directory if it is still reachable.
* Simulate I/O error and cleanup failure; require nonzero status, generic failure output, no false success, and preserved evidence for manual inspection.

Tests should assert destination writes are confined to the fixture filesystem using recorded device/mount IDs, not merely by checking that the configured path string is unchanged. Existing unit tests already cover backup creation, non-overwrite, lock contention, and staging cleanup (`tests/unit/persistence/test_backup.py`); extend rather than weaken those checks. This design task did not run tests.

## 6. Implementation plan and gates

1. **Schema/API review:** settle expected UUID fields after STOR-07/08; add strict config validation and reject missing identities. Keep the production operation disabled until complete.
2. **Guard implementation:** add mountinfo, statx, sysfs, DM UUID, by-UUID and PARTUUID resolver with unit fixtures and fail-closed errors.
3. **Descriptor-relative I/O refactor:** route lock, staging, hashes, cleanup and no-replace publication through the guard's file descriptors; eliminate absolute destination path operations during a job.
4. **Permissions and systemd reconciliation:** after owner assesses current directory contents, separately provision the mode-000 underlying mountpoint and mounted filesystem modes; add mount dependencies and ensure the service has no mount/device-management capability.
5. **Acceptance testing:** run positive/negative unit tests and isolated mount race tests; verify systemd static unit and service-user denial of primary-filesystem fallback.
6. **Release:** review source changes, build a new versioned artifact, install under a separate approved deployment procedure, stage configuration UUID pins, and verify as UID 993. Do not reuse the accepted 0.1.0 artifact because it lacks this guard.
7. **Operational approval:** only after STOR-07 through STOR-12 complete, the owner approves a one-shot encrypted development backup and isolated restore drill. Keep scheduling/deletion disabled.

## 7. Owner decisions and blockers

* Supply and approve the LUKS UUID after STOR-07 and ext4 UUID after STOR-08; no operational config can be complete before then.
* Approve the mapper name `ent3-backup-vault` and exact mountpoint `/srv/ent3-backups`.
* Assess and disposition existing primary-filesystem contents at `/srv/ent3-backups/postgres` before changing the underlying mountpoint mode or mounting over it.
* Approve the underlying mode-000 fallback barrier and mounted-root/destination ownership and modes.
* Approve or revise the proposed mount options and previously proposed capacity limits.
* Authorize a separate application source change, tests, versioned rebuild, and installation only after this design is accepted.
* Acquire independent offline recovery storage; acquisition is postponed, so STOR-07 through STOR-12 remain blocked.
* Preserve the same-host NVMe failure-domain limitation and require a future independent backup destination for host-loss protection.

P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**. No source was changed, and no sudo, mount, storage, encryption, database, service, backup, commit, or push operation occurred.

## 8. Detailed implementation contract (conditional acceptance)

This section records the proposed implementation contract. It does not authorize source changes. The accepted ENT3 0.1.0 artifact lacks this contract and must not be used for operational backups against the future encrypted mount.

### 8.1 Exact operational configuration schema

Keep `BackupConfig` strict (`extra="forbid"`, frozen) and extend it with the following fields. UUID fields are optional only so a clearly incomplete review template can be represented; operational validation must reject `None`, empty strings, placeholders, malformed UUIDs, or mismatches. Do not write operational config until both UUIDs exist and have owner-approved values.

| Field | Type / constraint | Proposed value |
|---|---|---|
| `backup_mountpoint` | absolute `Path`, exact normalized path, no symlink components | `/srv/ent3-backups` |
| `backup_root` | absolute `Path`, exact descendant, no symlink components | `/srv/ent3-backups/postgres` |
| `expected_filesystem_type` | enum/literal | `ext4` |
| `expected_filesystem_uuid` | canonical UUID string or `None` in review template; required at run time | **unset pending STOR-08** |
| `expected_mapper_name` | restricted device-mapper name | `ent3-backup-vault` |
| `expected_luks_type` | enum/literal | `LUKS2` |
| `expected_luks_uuid` | canonical UUID string or `None` in review template; required at run time | **unset pending STOR-07** |
| `expected_partition_partuuid` | canonical UUID string | `4DEC5DAC-A0A7-4F2C-8F47-CA4D6A563E93` |
| `expected_disk_by_id` | fixed absolute by-id path | `/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907` |
| `expected_service_uid`, `expected_service_gid` | nonnegative integers | 993, 980 |
| `expected_mount_options` | immutable set; validator rejects weakening | `rw,nodev,nosuid,noexec` |
| `minimum_free_after_bytes` | positive integer | 214,748,364,800 (200 GiB) |
| `minimum_free_inodes` | positive integer | 10,000 |
| `aggregate_warning_bytes` | positive integer, below maximum | 53,687,091,200 (50 GiB) |
| `aggregate_max_bytes` | positive integer | 107,374,182,400 (100 GiB), including completed sets and staging |
| `retention_days` | positive integer | 14; preview only, hold-aware |
| `automatic_deletion` | literal false | false; reject true |
| `automatic_scheduling` | literal false / not configurable true | false; reject true |

The 50/100/200 GiB and inode values are proposals from this request and remain subject to explicit owner approval. Do not silently substitute defaults. A review template may omit the two unknown UUID keys; `load_backup_config()` can parse that template for linting, but `validate_operational()` and the CLI must reject it before any destination write. Preserve `extra="forbid"` so unknown config keys, including any synthetic-provider selector, fail parsing.

### 8.2 Proposed modules and interfaces

1. `src/ent3/persistence/backup_volume.py`
   - `BackupVolumeIdentity` immutable record: mount ID, mount major/minor, filesystem UUID/type, mapper name/DM UUID, LUKS UUID, backing partition major/minor/PARTUUID, parent-disk major/minor/by-id, mount options, mount-root field, and opened directory descriptors.
   - `BackupVolumeGuard.open(config: BackupConfig, *, effective_uid: int, effective_gid: int, supplementary_gids: frozenset[int]) -> BackupVolumeGuard`: validates config completeness and service identity; securely resolves/open descriptors; checks mountinfo, statx mount ID, block `st_rdev`, UUID links, DM sysfs metadata, slave chain, physical by-id, and exact directory metadata.
   - `guard.assert_current(phase: Literal[...]) -> None`: re-reads identity metadata and compares it with the captured identity before each write boundary. Any unavailable/changed metadata raises `BackupError`.
   - `guard.statvfs() -> os.statvfs_result`: uses `fstatvfs` on the held directory FD.
   - `guard.create_staging(name) -> BackupStaging`: safe directory-relative create/open, no-follow, no overwrite.
   - `BackupStaging.open_new_file(name, mode=0o600) -> int`, `write_all(fd, data)`, `hash_file(name)`, `fsync()`, `cleanup_owned()`, and `publish_noreplace(final_name)`: all relative to held directory descriptors; names are validated single path components.
   - Guard and staging context managers own/close FDs deterministically. They never close the mapper, mount, alter permissions, or invoke privileged commands.

2. `src/ent3/persistence/backup_capacity.py`
   - `scan_aggregate_usage(root_fd) -> AggregateUsage`: descriptor-relative scan of completed sets and all `.staging-*` remnants, no symlinks or nested mounts, count regular-file logical bytes (`st_size`) and entry/inode counts. Unexpected inode types or scan errors fail closed.
   - `estimate_projected_output(database_size_bytes, *, conservative_overhead) -> int`: bounded estimate for preflight; only an early rejection/reserve calculation, not the hard aggregate cap.
   - `CapacityPolicy.check_before_start(usage, statvfs, projected_bytes) -> CapacityDecision`: verifies the post-projection reserve and inode floor, returns warning at 50 GiB, rejects max violations.
   - `CapacityReservation` held under the backup lock. `write_bounded()` accounts each encrypted output write against remaining aggregate budget, including staging, and aborts before exceeding the 100 GiB accounted maximum. Recompute filesystem usage at required checkpoints and before publication. Do not automatically delete old or stale sets to make room.

3. `src/ent3/persistence/backup.py`
   - Keep `BackupConfig` strict and wire `BackupService.create()` to acquire one guard before lock/staging and retain it until cleanup or successful publication.
   - Move lock creation, temp directory creation, output files, checksums, fsync, cleanup, and final `RENAME_NOREPLACE` to the descriptor-relative API. Remove absolute-path destination operations and path-based `shutil.rmtree` from this flow.
   - Add a bounded encrypted-output relay: `age` writes to a pipe; the parent copies chunks to the already-open staging FD, enforces the aggregate byte budget, and kills both child processes on overrun or destination error. Drain encrypted output concurrently while feeding `pg_dump` input (for example with selectors or a dedicated bounded relay thread) so the pipe cannot deadlock when its buffer fills. Do the same for encrypted manifest output. Do not give child processes a destination pathname or directory FD.
   - Keep `pg_dump --file=-` streaming to a pipe and keep credentials out of argv. `age` receives only its recipient file and a pipe. Use configured explicit executable paths and a sanitized environment.
   - Call `guard.assert_current()` immediately before stage creation, before starting the dump, after the dump, before signer use/manifest output, before final rename, and after publication for success confirmation. A changed identity always returns failure; never report `published` unless every check and fsync passes.
   - Preserve testability through injected `BackupBackend` for unit tests, but operational construction remains private to the CLI path.

4. `src/ent3/persistence/backup.py` CLI construction
   - `main()` accepts only the existing `create --config ... [--backup-id ...]` interface. It does not accept a backend/provider/plugin option and ignores no environment selector.
   - A private production factory constructs exactly `PostgresAgeBackend`, `ManifestSignerClient`, and the configured pinned key loader. Check exact production backend type before execution, and have a CLI-level test prove synthetic/test backend injection is rejected.
   - Synthetic `BackupBackend` implementations remain available only to direct unit-test construction of `BackupService`; do not add a synthetic CLI mode, config toggle, or operational environment variable.

5. `tests/unit/persistence/test_backup_volume.py`, `test_backup_capacity.py`, and extensions to `test_backup.py`
   - Inject fixture mountinfo/sysfs/device metadata; do not mock away the actual comparison algorithms.
   - Existing synthetic backend tests continue to exercise package logic without any real mount, but must explicitly use an internal non-operational service constructor and must not be reachable through the console entry point.

### 8.3 Unprivileged LUKS verification and privilege boundary

The backup process must run as UID 993, primary GID 980, with only the intended supplementary socket GID 976. It receives no `sudo`, `CAP_SYS_ADMIN`, `CAP_DAC_OVERRIDE`, `CAP_SYS_RAWIO`, `disk` group, or permission to write/open physical block devices.

The proposed verifier needs metadata, not block contents:

* Parse `/proc/self/mountinfo` and use `statx(STATX_MNT_ID)` plus `fstat()` on directory FDs to bind the target path to the live mount/device.
* `stat()` the mapper and `/dev/disk/by-uuid`, `/dev/disk/by-partuuid`, and by-id links; compare block `st_rdev` major/minor. `stat()` does not read the block contents and ordinarily does not require the device node's read permission.
* Read the kernel-exported `/sys/dev/block/<major>:<minor>/dm/name`, `dm/uuid`, and `slaves` metadata. Require the device-mapper UUID to identify `CRYPT-LUKS2` and the configured LUKS UUID; check the mapper name independently. Require exactly one slave partition, the expected PARTUUID, partition number 4, and the expected parent disk by-id major/minor.
* Verify the filesystem UUID through the exact `/dev/disk/by-uuid/<configured UUID>` udev link and same major/minor as the mapper. Do not invoke `cryptsetup status`, `blkid` against raw devices, or `cryptsetup luksUUID` in the unprivileged runtime path; those may require device-node reads or privilege and create needless access to raw data. Provisioning-time root diagnostics remain separate.

These assumptions must be validated in the eventual systemd sandbox before acceptance. `PrivateDevices=yes` would hide the required host block-device links unless narrowly exposed, so do not enable it without a tested read-only metadata exposure design. Prefer `DevicePolicy=closed` with no `DeviceAllow` for read/write access, and verify that metadata `stat()`/sysfs reads still work while opening block nodes is denied. If a host/sandbox denies a required check, stop. Do not grant the service membership in `disk` or broaden device-node permissions to make a check pass. Linux device-mapper exposes its UUID in the device-mapper UUID namespace; pin its value and validate the actual formatting produced on the provisioned system before finalizing parser expectations. [cryptsetup device-mapper UUID implementation](https://github.com/nelenkov/cryptsetup/blob/master/lib/libdevmapper.c)

The group/file/mount permission design is not a substitute for identity checks. `/srv/ent3-backups` underneath the mount must be root:root 000 with no additional ACL grants, after existing content disposition. On the mounted filesystem, mount root is root:ent3-backup 0710 and `postgres` is UID:GID 993:980 mode 0700. Runtime requires exact effective UID 993 and GID 980; supplementary group set must be the approved set (976 only, apart from the primary GID). The service has no authority to alter mount/device identity.

### 8.4 Capacity enforcement semantics

* Aggregate warning at 50 GiB: log/return a warning and continue only if all hard limits and reserves pass.
* Aggregate maximum 100 GiB: define the application-accounted maximum as the sum of logical bytes (`st_size`) for regular files in complete sets, incomplete/stale staging remnants, current staging, and manifest/checksum/signature files. Reject before work if already at/above the cap. During encryption, enforce a serialized remaining-byte budget in the parent relay before writing each chunk. Kill children, fail the operation, and clean only its own staging directory if a chunk would exceed the budget. The 200 GiB free-space reserve separately covers allocation rounding, filesystem metadata, and other disk use.
* Projected free reserve: before dump, require `f_bavail * f_frsize` to cover the conservative estimated output plus 200 GiB. Recheck using `fstatvfs` during staging and before publication. If the estimate is unavailable or capacity drops below the reserve, fail closed. Keep room for filesystem metadata and output rounding.
* Minimum free inodes: require `f_favail >= 10,000` before staging and before publication; additionally account for the small fixed number of new set entries.
* Concurrency: retain an exclusive `flock`, but open it relative to the verified root FD and validate inode type, ownership, mode and link count. The lock serializes cooperating ENT3 jobs, not arbitrary root activity; root remains trusted.
* Retention: continue 14-day hold-aware preview only. No expiration/deletion path is added. Staging remnants count against both warning and maximum and require manual inspection; never auto-remove them to pass preflight.
* Hard-limit scope: application accounting can enforce the ENT3 service's aggregate cap against writers that honor the locked interface. A filesystem project quota could add defense in depth, but its support, mount options, owner mapping, and host tooling are not verified; it is not assumed by this contract. The 100 GiB application cap is not protection against a privileged administrator or unrelated writer bypassing the application.

### 8.5 Acceptance matrix additions

All tests below are required before a rebuilt artifact can be accepted. They are not run in this preparation.

| Area | Positive case | Negative/failure cases |
|---|---|---|
| Incomplete config | Review template parses as non-operational | Missing LUKS UUID or FS UUID, placeholder, malformed UUID, unknown field, changed fixed PARTUUID/path/options: CLI exits nonzero before any destination access |
| Mount identity | Exact ext4 mount and configured identities pass | Unmounted path, primary root fallback, wrong mountpoint, bind/subtree/nested mount, wrong FS UUID/type, RO or missing nodev/nosuid/noexec |
| LUKS/device chain | Exact mapper DM UUID/name, one expected p4 slave, correct PARTUUID and parent EUI | Plain dm-crypt, wrong LUKS UUID, wrong mapper name, missing/extra slave, wrong PARTUUID, another disk, stale/ambiguous udev symlink, inaccessible sysfs |
| Path/metadata | All components non-symlink; expected mount ID; root 0:980/0710, destination 993:980/0700, no named ACL; unmounted underlay 0:0/000 | Symlink or magic-link component, wrong owner/group/mode/ACL, path on another mount, service identity or supplementary-group mismatch, writable underlay |
| Capacity | Usage below warning; 10,000 inode floor and 200 GiB post-projection reserve hold | At warning (warning emitted), at/over 100 GiB, less than reserve, less than 10,000 free inodes, statvfs error, excess staging remnants |
| Streaming cap | Encrypted chunks stay within reserved aggregate budget; final no-replace publish succeeds | Age output crossing remaining budget; child killed, no published set, own staging cleaned; manifest output cap enforced too |
| Races | Stable mount through entire fixture run | Change mount ID/device/UUID after open, before stage, during dump, before manifest, immediately before rename; no final publication and no writes to primary fallback |
| Cleanup | Only own staging names removed relative to pinned FD | I/O or unmount failure; nonzero exit, cleanup error reported, no path-based cleanup of replacement mount or fallback tree |
| CLI provider boundary | CLI creates only real `PostgresAgeBackend`; expected operational artifacts/config required | Synthetic provider, plugin/environment/config provider selector rejected; direct synthetic unit fixtures remain test-only |
| Regression | Existing atomic set, manifest, no-overwrite, signer, DB snapshot and lock tests remain passing | Any regression in encryption stream, signer, checksums, fsync ordering or no-overwrite behavior blocks release |

Race tests must assert filesystem major/minor and mount ID of every created artifact, not merely inspect path strings. Use injected kernel metadata for unit tests and a disposable isolated loopback/VM filesystem for integration tests only after separate authorization. Do not use the actual NVMe for testing.

### 8.6 Compatibility and release impact

* The TOML schema changes and is strict: current configs will need explicit identity and capacity fields. Incomplete review templates are not operational configs.
* Current direct calls to `BackupService(config, backend, ...)` used by unit tests can remain, but the service requires an explicit test fixture guard or test-only constructor. Production `main()` cannot accept those providers.
* The current destination output path behavior changes to descriptor-relative file operations and a bounded parent relay. PostgreSQL/age remain streaming; peak plaintext memory remains bounded to a fixed chunk, not the full dump.
* Operational failure output stays generic; logs may include safe mismatch categories and measured free capacity, but never credentials, passphrases, keys, decrypted data, or sensitive manifest contents.
* A new reviewed source checkpoint, wheel, dependency/artifact verification, protected installation, configuration installation, and unit verification are required. The installed 0.1.0 release cannot be considered compatible with this mandatory protection.
* No raw-device read privilege is required if sysfs and udev metadata are available in the service namespace. Confirm this against actual UID 993 and the final sandbox; inability to inspect metadata is a blocker, not a reason to grant broad access.

### 8.7 Owner decisions required before implementation and acceptance

1. Approve exact config keys and fixed identity values above; supply the LUKS and ext4 UUIDs after the separately approved ceremonies. They remain unset now, and the CLI must fail closed.
2. Approve the 50 GiB warning, 100 GiB aggregate maximum, 200 GiB projected reserve, 10,000-inode floor, and 14-day preview-only retention policy. Decide whether to investigate ext4 project quota as additional defense.
3. Approve the underlying mountpoint 000 barrier only after current primary-filesystem destination contents have been assessed and dispositioned.
4. Approve the mounted root and `postgres` ownership/modes and no-extra-ACL requirement.
5. Approve the service sandbox metadata visibility approach (`PrivateDevices`/`DevicePolicy`) after a non-privileged compatibility design is tested; no disk group or raw-device open permission is proposed.
6. Source implementation and tests for MNT-I01/MNT-I02 are authorized. Artifact rebuild and installation remain unauthorized and are not part of this preparation.

Offline recovery storage acquisition is postponed. STOR-07 through STOR-12 remain pending, and P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## 9. MNT-I01 implementation evidence

MNT-I01 is implemented in this working tree, limited to strict configuration and unprivileged mount/device identity verification:

* `src/ent3/persistence/backup.py` extends strict `BackupConfig` with the approved mountpoint, root, ext4/LUKS identity fields, fixed PARTUUID/by-id identity, service UID/GID, mount options, capacity thresholds, retention preview, and false-only scheduling/deletion flags. The LUKS UUID and filesystem UUID default to unset; `validate_operational()` rejects either unset, wrong path, or malformed/inconsistent values. Pydantic `extra="forbid"` rejects provider-selector fields. The CLI has no provider option, verifies config and host identity, then stops with a generic failure pending MNT-I04. Public `BackupService.create()` now always fails closed; the explicitly private synthetic test seam is used only by unit tests.
* `src/ent3/persistence/backup_volume.py` strictly parses every mountinfo row, validates the exact mountpoint/mount ID, ext4 type, root `/`, required read-write/nodev/nosuid/noexec settings, source and mapper major/minor, mapper name, LUKS2 DM UUID, filesystem-UUID udev link, one-slave chain, partition number/PARTUUID, and approved physical-disk by-id major/minor. It opens mountpoint/root directories read-only with `O_PATH`, obtains mount IDs from `/proc/self/fdinfo`, checks exact owner/group/mode and rejects POSIX access/default ACL xattrs. It uses `stat()` for block nodes and read-only sysfs/udev metadata; it never opens block-device contents or invokes privileged commands.
* `tests/unit/persistence/test_backup_volume.py` exercises synthetic mountinfo/evidence only, including malformed/truncated/duplicate records; escaped paths; wrong mounts, options, IDs, UUIDs, mapper/slave/disk chain, modes, ACLs, service IDs/groups; incomplete config; unavailable metadata; and CLI provider rejection/blocking. `tests/unit/persistence/test_backup.py` additionally proves the production PostgreSQL backend cannot enter the backup flow; synthetic destination tests do not establish operational mount safety.

Filesystem UUID evidence is currently the exact `/dev/disk/by-uuid/<configured UUID>` udev link resolving to the same block major/minor as the mounted mapper. The service does not read the mapped block device to independently parse the ext4 superblock. LUKS UUID evidence is the kernel-exported device-mapper UUID; the service does not read the LUKS header. These checks avoid block read permission and broad device access, but depend on trusted kernel/sysfs and udev metadata. Validate actual format strings and visibility under the final systemd sandbox before acceptance. The device-mapper UUID convention is defined by cryptsetup's device-mapper integration ([implementation](https://github.com/nelenkov/cryptsetup/blob/master/lib/libdevmapper.c)).

ACL verification checks for the presence of either POSIX ACL xattr name and fails if ACL metadata cannot be enumerated. The mounted filesystem root and `postgres` directory are visible and checked. The unmounted underlying `/srv/ent3-backups` directory is hidden by the active mount and cannot be verified by this unprivileged runtime check; its root:root 000 mode and no-ACL condition require a separately reviewed pre-mount provisioning check. Do not treat this implementation as proof of that hidden underlay state. Linux permits listing xattr names with search access, which is compatible with the proposed mounted-root 0710 mode; if the host denies enumeration, the verifier fails closed ([getfacl(1) permission notes](https://www.man7.org/linux/man-pages/man1/getfacl.1.html)).

### Verification results

* Isolated backup mount-identity and backup regression tests at MNT-I01: **49 passed**.
* Full suite: **190 passed, 19 skipped, 2 failed**. Both failures are pre-existing integration database-state mismatches in `tests/integration/persistence/test_postgres_boundary.py`: the connected PostgreSQL instance lacks role `ent3_recovery_service` and function `ent3.lock_recovery_state()`. No migration or database change was attempted.
* Ruff: full repository check passed.
* mypy: passed for all 33 source files.
* `uv lock --check`: passed; lock remains unchanged.
* No physical storage metadata was queried; all mount evidence tests used isolated synthetic records. No sudo, mount, encryption, DB, service, installed-artifact, commit, or push operation occurred.

### Remaining blockers and scope

MNT-I04 final systemd/underlay integration remains required before any operational backup. LUKS/filesystem UUIDs, the mounted volume, and offline recovery media remain unavailable; STOR-07 through STOR-12 remain pending. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## 10. MNT-I02 descriptor-relative implementation evidence

MNT-I02 is authorized and implemented in the local source tree. No installed artifact was changed and operational backups remain disabled.

* `BackupVolumeGuard.open_verified()` verifies live identity, opens the mountpoint and `postgres` directory through a no-follow component walk, keeps both directory descriptors open, and revalidates mount identity and path-to-inode/mount-ID correspondence. A test-only root guard is used exclusively by isolated synthetic backup tests; it is not exposed as an operational CLI option.
* Lock creation/opening, staging creation, artifact creation, digest reads, cleanup, directory sync, and publication are relative to pinned descriptors. Opens use `O_NOFOLLOW`; artifacts require exclusive creation and regular single-link metadata. The lock is descriptor-relative and flocked. Cleanup traverses only the pinned staging descriptor and does not follow symlinks. Abrupt interruption may leave an unpublished `.staging-*` directory for later reviewed disposition; it cannot redirect writes to a replacement path.
* `renameat2(RENAME_NOREPLACE)` publishes the staged directory atomically without replacing an existing target. If the primitive is unavailable or the target appears concurrently, publication fails closed. Files and staging/root directories are synchronized. If the final rename succeeds but the subsequent root-directory sync fails, the published set is preserved and the call fails; it is not deleted or overwritten.
* `pg_dump`/`age` output is streamed through bounded pipes to already-open file descriptors created under the pinned staging descriptor. The service hashes through no-follow descriptor-relative opens. MNT-I03 adds per-chunk output and capacity enforcement.
* Adversarial tests exercise backup-root symlink substitution during dump, staged-file symlink substitution, a competing publication target, backend failure cleanup, guard/config mismatch, and descriptor closure on success and failure. Mount/device identity mismatch coverage remains in isolated MNT-I01 tests; no physical mount was used.

The operational CLI verifies identity and stops. Public `create()` fails closed for every backend. Production-backend calls are also rejected by the internal writer; synthetic output tests use only `_create_synthetic_for_test()`. Publication is revalidated after rename and fsync; if the mount path changed after publication, the call fails and preserves the published set for inspection. This implementation is not acceptance of operational backup safety.

### Read-only investigation of PostgreSQL regression failures

The two integration failures are in `tests/integration/persistence/test_postgres_boundary.py`. Its read-only role/function assertions fail because the connected `ent3_test` database, as `ent3_app` on PostgreSQL `180007`, reports no `ent3_recovery_service` role and no `ent3.lock_recovery_state()` function. The related `ent3.consume_approval(...)` function is present. A separate `BEGIN READ ONLY` catalog query reproduced those facts; the transaction was rolled back. No database object was created, modified, or removed, and the assertions were neither suppressed nor changed.

### MNT-I02 validation results

* Targeted backup and mount-identity tests: **55 passed**.
* Full regression suite: **196 passed, 19 skipped, 2 failed**. The unchanged failures are the two PostgreSQL boundary integration failures described above: missing `ent3_recovery_service` role and missing `ent3.lock_recovery_state()` function.
* Ruff: passed. Mypy: passed for all 33 source files. `uv lock --check`: passed; lock unchanged. `git diff --check`: passed.
* No sudo, physical-device access/change, encryption, mount, database change, service activation, installed-artifact change, commit, or push occurred.

## 11. MNT-I03 capacity enforcement evidence

MNT-I03 is authorized and implemented in the local source tree. The production PostgreSQL backup route remains blocked pending MNT-I04.

* The strict policy applies a 50 GiB aggregate warning, a 100 GiB application-enforced aggregate maximum across all regular files below the backup root (completed sets, current staging, and interrupted staging remnants), a 200 GiB free-space reserve, and a 10,000-free-inode reserve. The preflight reserves the seven inodes required for one staging directory and its six files.
* Under the existing descriptor-relative exclusive job lock, preflight scans the tree without following symlinks, rejects unsupported objects, linked files, and nested mounts, then obtains bytes/inodes with `fstatvfs()` on the pinned root descriptor. The per-run output budget is the lower of remaining aggregate allowance and free bytes above the reserve.
* `pg_dump` output is piped into `age`; age ciphertext is read through a bounded 64 KiB pipe and written only with the capacity guard to the verified open output descriptor. Every chunk checks projected aggregate budget and live free-space/inode reserves. ENOSPC and EDQUOT abort the run, terminate and reap both subprocesses, then remove only that run's stage through its pinned descriptor. Interrupted writes retry EINTR; Python-level interruption follows the same cleanup path.
* The service re-scans after streamed output and before publication to detect unaccounted growth; it fails closed if aggregate accounting differs from the tracked bytes. Existing published sets and retention-hold files are never deleted or rewritten. Retention remains preview-only and automatic deletion remains disabled.
* The 100 GiB maximum is enforced by ENT3 application code for writers using the locked interface. It is not a filesystem quota and cannot constrain root, unrelated writers, or a process bypassing the application. External writes can race between scans and consume capacity; live free-space checks detect pressure during output and the final scan rejects over-limit aggregate state, but no hard aggregate bound against external writers is claimed. Project quotas are not configured.
* Synthetic tests cover warning/maximum/free-space/inode boundaries, exact output-budget use, rejection before exceeding the output budget, ENOSPC, EDQUOT, interrupted writes, aggregate counting of completed and staging files, unsafe symlinks, preservation of existing backups/holds on capacity failure, and unexpected output growth.

### MNT-I03 validation results

* Targeted backup and mount-identity tests: **65 passed**.
* Full regression suite: **206 passed, 19 skipped, 2 failed**. The same two PostgreSQL boundary failures remain: `ent3_recovery_service` is absent and `ent3.lock_recovery_state()` is absent in `ent3_test`. This matches the read-only catalog investigation above; no database changes or test suppressions were made.
* Ruff: passed. Mypy: passed for all 33 source files. `uv lock --check`: passed; lock unchanged. `git diff --check` and Report 27 whitespace validation: passed.

MNT-I03 does not change the operational CLI gate. Only synthetic backup outputs in isolated test directories were created. No operational/database backup, retention deletion, physical storage operation, encryption, mount, database change, service activation, installed-artifact modification, commit, or push was performed. MNT-I04 remains the final blocker before operational backup enablement. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## 12. MNT-I04A consolidated integration and security review

MNT-I04A integrates the accepted local I01–I03 protections and validates their relationship. It does not enable operational backup execution, install the changed application, install systemd units, or accept a real mounted volume. `BackupService.create()` fails closed for every backend. The only output-producing route in source is the explicitly private `_create_synthetic_for_test()` seam used by isolated unit tests; it rejects `PostgresAgeBackend`. The `ent3-backup` console entry point accepts only `create --config --backup-id`, has no provider/plugin/environment selector, validates strict operational configuration and mount identity, and exits failed-closed before destination I/O. `ent3-backup-authority` is a signing service entry point; it does not write backup sets. No other backup writer is registered in `pyproject.toml`.

### Consolidated acceptance matrix

| Area | I01–I03 implementation evidence | MNT-I04A result / remaining condition |
|---|---|---|
| Configuration and provider boundary | Strict `BackupConfig`; unknown keys rejected; unset/malformed filesystem or LUKS UUIDs reject operational validation; synthetic provider is not a CLI option. | Pass locally. CLI and public service API remain fail-closed pending I04B and provisioning. |
| Mount and device identity | Exact mountpoint/mount ID, ext4 type/root/options, mapper name and `CRYPT-LUKS2` UUID, filesystem UUID link, one p4 slave, PARTUUID, disk by-id major/minor, process UID/GID/groups, owner/mode and ACL checks. | Pass in isolated synthetic evidence tests only. Real mount and sandbox metadata visibility are unverified. UUIDs remain unset. |
| Descriptor binding and path races | Pinned mount/root descriptors; no-follow path walk; descriptor-relative lock, stage, output, digest, cleanup and rename; registered output descriptors must still refer to the originally opened single-link regular file. | Pass in isolated adversarial tests. Live mount replacement returns failure; open descriptors continue to pin the original filesystem and do not redirect to the underlay. A set already renamed before a post-rename mismatch is preserved for inspection, not deleted. |
| Revalidation and publication | Identity revalidated around staging and publication; `renameat2(RENAME_NOREPLACE)` plus file/directory fsync; no overwrite. | Pass in unit tests. External unmount immediately after the final check may make a correctly written set inaccessible; systemd lifecycle ordering and manual mount discipline remain necessary. |
| Subprocess output | pg_dump-to-age stream uses a bounded pipe; encrypted bytes are relayed through registered FDs; no child gets a destination path/FD; subprocess output is not buffered in memory; writer checks capacity before and after each bounded write and children are terminated/reaped on failure. | Pass in synthetic/error-path tests. Real pg_dump/age execution is intentionally blocked pending I04B. External writers can still consume filesystem space between checks. |
| Capacity/accounting | Aggregate scanner counts all regular-file `st_size` values recursively, including completed sets and staging remnants. The tracked outputs are encrypted database dump, detached signature, encrypted canonical manifest, dump checksum sidecar, manifest-ciphertext checksum sidecar, and `set.json` index. All six created files go through the bounded writer; final scan reconciles aggregate bytes with tracked output bytes. | Pass locally. 50 GiB warning; 100 GiB application-accounted maximum; 200 GiB free-space reserve; 10,000 free-inode floor with seven-inode per-set reservation. No filesystem quota is installed. No automatic deletion. Root/unrelated writers can bypass the application cap; final scans and free-space checks detect many but not all concurrent external-write races. |
| Thresholds and retention | Warning is emitted when usage is already at threshold or first reaches it during this operation. Retention remains a preview; held or existing sets are not modified or automatically deleted. | Pass in unit tests. Policy remains a local application control, not a storage quota. |
| Cleanup and failure handling | Failure cleanup is descriptor-relative and restricted to the operation's own staging directory. Abrupt termination may leave staging remnants, which count against aggregate capacity and require manual review. | Pass in unit tests. A detected replacement or cleanup problem fails the operation; no cleanup follows a replacement mount pathname. |
| Entry-point bypass review | `ent3-backup` is the sole backup executor CLI. The public service API always rejects; the private synthetic seam is test-only by convention and rejects the PostgreSQL backend. `ent3-backup-authority` signs manifests only. | No exposed CLI bypass found. Python code executing inside the same process remains trusted; private methods are not a security boundary against arbitrary code injection. |

### Systemd mount dependency and sandbox preparation

The systemd unit design remains a review package, not installed or activated. The generated names for the future mount dependencies are `srv-ent3\x2dbackups.mount` and `dev-mapper-ent3\x2dbackup\x2dvault.device`. The backup oneshot should use `RequiresMountsFor=/srv/ent3-backups/postgres`, `BindsTo=srv-ent3\x2dbackups.mount`, and `After=srv-ent3\x2dbackups.mount`; it must stop before an orderly unmount/mapper close. No timer, automount, `nofail`, unattended unlock, or crypttab passphrase file is proposed. These dependencies do not replace the application identity guard and do not secure a manually invoked CLI.

Retain `User=ent3-backup`, `Group=ent3-backup`, only `SupplementaryGroups=ent3-backup-authority-socket`, `NoNewPrivileges=yes`, empty capability sets, `ProtectSystem=strict`, `ProtectHome=yes`, `PrivateTmp=yes`, and a narrow `ReadWritePaths=/srv/ent3-backups/postgres`. Do not enable `PrivateDevices=yes` unless a reviewed metadata exposure arrangement passes tests. Under the final sandbox, verify read-only visibility and successful metadata inspection of `/proc/self/mountinfo`, `/proc/self/fdinfo`, `/sys/dev/block`, `/sys/class/block`, `/dev/mapper`, `/dev/disk/by-uuid`, `/dev/disk/by-partuuid`, and the approved physical `/dev/disk/by-id` link, while separately proving that no block node can be opened for reading or writing and no disk group/capability is granted. Test `DevicePolicy=closed` without `DeviceAllow` for the raw devices. Keep `ProtectKernelTunables=yes` only if the required read-only sysfs evidence remains visible. Do not narrow `/proc` with `ProcSubset=pid` until mountinfo visibility is demonstrated. Evaluate `PrivateMounts` propagation behavior and require systemd `BindsTo`/ordering plus application revalidation; never infer safety from `ReadWritePaths` alone.

Before a future mount, inspect and disposition the existing underlying `/srv/ent3-backups` contents. Do not hide or erase data by mounting over it. Only after explicit approval and a clean, separately reviewed preflight, set the unmounted mountpoint to `root:root` mode `000` with no access/default ACL grants. Verify owner, group, mode, ACL xattrs, mount status, and that UID 993 cannot traverse or create entries there. Once mounted, verify mount root `root:ent3-backup` mode `0710`, destination `ent3-backup:ent3-backup` mode `0700`, no additional ACL, and that only the approved service identity can traverse/write the destination. This underlay check must run while unmounted; the runtime verifier cannot see through the mounted filesystem to validate the hidden underlying directory. No such checks or changes were performed for this acceptance step.

### Isolated PostgreSQL regression environment plan

The full regression suite currently has two reproducible PostgreSQL boundary failures and 19 recovery integration skips. Do not run these destructive test paths against `ent3_test` or `ent3_dev`: service integration cases issue `TRUNCATE`, and transition/consumption cases exercise mutable approval state.

1. Provision a disposable local PostgreSQL 18 cluster or isolated VM/instance, with a unique cluster data directory and socket/port that cannot resolve to the existing server. Confirm its `system_identifier`, data directory, port, and database names before allowing test credentials.
2. Create isolated `ent3_test` and recovery-specific databases plus only test roles. In this disposable cluster, apply all migrations through current Alembic head `ad4c2b9e6f10`; the missing `ent3.lock_recovery_state()` is expected to appear after migration `8d3f0b2a1c74_atomic_recovery_approval_consumption.py`. Precreate the exact roles required by migrations, including `ent3_recovery_service`, so conditional grants are applied. Then repeat the boundary assertions read-only before running integration cases.
3. Generate disposable, unrelated test passwords and store them in mode-0600 test-only files. The current recovery fixtures hardcode `/home/user/.config/ent3/secrets/...` for bootstrap/app credentials and require `ENT3_RECOVERY_SERVICE_TEST_DB_NAME`, `ENT3_RECOVERY_TRANSITION_TEST_DB_NAME`, `ENT3_RECOVERY_TEST_DB_NAME`, `ENT3_RECOVERY_TEST_DB_PASSWORD_FILE`, and the corresponding host/port variables. Before running skipped cases, add reviewed test-fixture environment overrides for every hardcoded secret-file path, or use a fully isolated test account/container whose paths cannot resolve to owner credentials. Never point them at production/development credential files.
4. Configure every database-name, host, port, bootstrap secret, and app secret explicitly for the disposable cluster. Prove with read-only `current_database()`, server address/port, server version, and system identifier checks that each fixture connects only to that cluster. Run one integration group at a time; the known service cases may truncate their configured test database. Snapshot/restore or recreate only the disposable cluster between groups as needed.
5. Run the two boundary tests and each recovery integration file, then the full suite. Capture skips with reasons. Remove the disposable cluster and test credentials only under a separately approved cleanup plan; this OP-04A work did not create or alter any database or credential.

### MNT-I04B prerequisites and current validation

Before MNT-I04B can be authorized, complete or explicitly defer: (a) provisioned LUKS2 and ext4 UUID values and reviewed complete operational config; (b) approved age recipient and offline decryption custody; (c) safe underlay contents disposition and owner approval of mode `000`; (d) a mounted-volume/sandbox integration proving metadata visibility without raw-device access; (e) systemd dependency, restart/stop and mount-loss tests on temporary review copies; and (f) a new reviewed artifact build/install plan after source acceptance. The isolated PostgreSQL role/migration setup and fixture credential-path overrides were completed for MNT-I04A-R2; see sections 13–14. Until the remaining MNT-I04B conditions are accepted, do not enable operational backup execution.

At the MNT-I04A review point, targeted backup and mount-identity tests **68 passed**; the full suite had **209 passed, 19 skipped, 2 failed**. The two failures were `test_postgresql18_schema_and_runtime_role_boundary` (connected `ent3_test` lacked role `ent3_recovery_service`) and `test_approval_consumption_fails_closed_without_recovery_anchor` (connected `ent3_test` lacked `ent3.lock_recovery_state()`). The 19 skips stated that isolated recovery PostgreSQL test credentials were not configured. No failures or skips were suppressed. This intermediate result was superseded by the MNT-I04A-R2 isolated regression run recorded in section 14. Ruff, mypy for 33 source files, `uv lock --check`, and `git diff --check` passed at that review point. No existing-database changes, sudo, physical storage operation, encryption, mount, service activation, installed-artifact change, commit, or push occurred.

MNT-I04A is complete at local source integration and review level only. Operational backup execution remains disabled. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## 13. MNT-I04A-R1 isolated PostgreSQL regression preparation

This section replaces the abbreviated PostgreSQL execution plan in §12 with a repository-checked runbook. It is preparation only: no cluster, database, role, credential, service, or persistent volume was created or changed.

### 13.1 Exact current failure and skip inventory

The two failures in the latest full run are both in `tests/integration/persistence/test_postgres_boundary.py`:

| Test | Current failure | Required condition in isolated target |
|---|---|---|
| `test_postgresql18_schema_and_runtime_role_boundary` | Catalog assertion errors because `ent3_recovery_service` is absent; the assertion also requires the expected `consume_approval` ACL, `lock_recovery_state()` owner/config/ACL, role permissions, and row-security boundary. | Apply all migrations through `ad4c2b9e6f10` with `ent3_recovery_service` precreated, then run unchanged assertions as `ent3_app`. |
| `test_approval_consumption_fails_closed_without_recovery_anchor` | `ent3.lock_recovery_state()` is absent, so PostgreSQL raises `UndefinedFunction` before the expected permission-denial result. | Apply migration `8d3f0b2a1c74` and all later migrations; preserve the assertion and verify the function's restricted EXECUTE ACL. |

`pytest --collect-only -q` against the three recovery modules exited 0 and collected **19** node IDs; the module-level skip guard marks them skipped until their database name and service-password file are configured:

| File | Collected skip node IDs | Count |
|---|---|---:|
| `test_postgres_recovery_service.py` | `test_daemon_start_owner_cli_transition_and_safe_shutdown`; `test_unauthorized_peer_and_forged_owner_signature_are_rejected`; `test_missing_credentials_invalid_configuration_and_database_outage_fail_startup`; `test_unavailable_anchor_fails_before_authority_socket_is_opened`; `test_restart_reconciles_exact_anchor_ahead_transition_after_database_failure` | 5 |
| `test_postgres_recovery_transitions.py` | `test_full_epoch_rotation_audit_rollback_and_restart`; `test_recovery_transition_function_grants_and_generation_replay`; `test_recovery_deactivation_wins_race_against_consumption` | 3 |
| `test_postgres_recovery_consumption.py` | `test_recovery_service_role_is_restricted_and_success_is_atomic`; `test_duplicate_is_historical_evidence_and_has_no_new_permit`; `test_conflicting_idempotency_identity_is_rejected`; `test_exact_action_attempt_binding_and_stale_revision`; `test_stale_identity_and_approver_authority_are_rejected[seed_values0-identity_stale]`; `test_stale_identity_and_approver_authority_are_rejected[seed_values1-approver_unauthorized]`; `test_audit_failure_rolls_back_consumption_transition_and_attempt`; `test_ambiguous_commit_reconciles_as_historical_without_reexecution`; `test_expired_approval_and_recovery_state_during_lock_wait`; `test_independent_sessions_serialize_single_use_consumption`; `test_revocation_and_consumption_serialize_in_both_orders` | 11 |

The three recovery modules run destructive fixture setup: service and transition modules truncate `ent3.tenants`, `ent3.restore_epochs`, and `ent3.recovery_transition_records` with `CASCADE`; consumption also resets/seeds mutable approval state and creates/removes a test trigger/function for its rollback case. They must never target `ent3_dev`, the existing `ent3_test`, or any existing PostgreSQL cluster. Existing assertions and module skip conditions must remain intact.

### 13.2 Repository requirements and blockers

The migration files do not create PostgreSQL roles. The base migration creates schema `ent3 AUTHORIZATION ent3_migrator`; later migrations refer to fixed role names, set function owners, and use `SET LOCAL ROLE` for capability-owner work. Migration `8d3f0b2a1c74` conditionally grants `lock_recovery_state()` and `consume_approval()` to `ent3_recovery_service`, so that login must exist before that revision is applied. The test modules use fixed login names and include explicit assertions against fixed roles and database names.

Required test-cluster role inventory:

| Role | Required purpose and profile |
|---|---|
| `ent3_migrator` | Dedicated non-superuser migration login; owns schema and migration-created objects. It needs `SET ROLE` membership to `ent3_approval_mutator`, `ent3_audit_writer`, and `ent3_recovery_ops`, which migration SQL explicitly assumes. It is not a test runtime login. |
| `ent3_approval_mutator`, `ent3_audit_writer`, `ent3_identity_sync`, `ent3_global_event_reader`, `ent3_global_event_writer`, `ent3_retention`, `ent3_recovery`, `ent3_audit_reader`, `ent3_recovery_ops` | `NOLOGIN` migration/function-owner and capability roles required by the committed migrations. Provision from the reviewed package with no unintended memberships; grant only the migration role's required `SET ROLE` memberships within the disposable cluster. |
| `ent3_app` | Restricted `LOGIN` used by boundary, outbox, audit, transition, and consumption tests. `NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`; no recovery-operation membership. Its effective grants must match migrations: it must not write authoritative audit/approval/consumption rows or execute the successful recovery consumption function. |
| `ent3_recovery_service` | `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS`, no capability-role memberships or object ownership. It receives only migration-defined schema usage and exact function EXECUTE grants. Precreate before migration `8d3f0b2a1c74`. |
| `ent3_bootstrap` | Test-fixture setup/cleanup login. It must truncate and seed the isolated schemas and create/drop the audit-failure trigger/function. For a minimal, reliable test harness, confine its elevated setup privileges to the disposable cluster only; do not create or alter this role on the existing cluster. |

The schema/function acceptance is code-derived: schema `ent3` is created for `ent3_migrator`; later revisions revoke schema access from `PUBLIC`, install role-specific grants and RLS policies, and switch ownership using the three `SET ROLE` owners above. At head, `ent3_recovery_service` must have no direct table DML and no membership in `ent3_approval_mutator` or `ent3_recovery_ops`; its effective `EXECUTE` set in schema `ent3` must be exactly `apply_recovery_transition`, `consume_approval`, `lock_recovery_state`, `reconcile_approval_consumption`, `record_recovery_transition`, `recovery_activation_ready`, and `verify_recovery_transition`. The boundary suite also asserts no `PUBLIC EXECUTE` on the protected consumption/lock endpoints and verifies function owner, `SECURITY DEFINER`, and hardened `search_path` settings. Do not satisfy a failure with manual post-migration grants.

Database `ent3` is the schema name, not a separately created database requirement. Migrations create the schema and tables/functions. For migrations, run the Alembic command with explicit `ENT3_MIGRATION_DB_HOST`, `PORT`, `NAME`, `USER`, and `PASSWORD_FILE`, targeting the isolated database as `ent3_migrator`; verify the role can set the migration owner roles before starting. Do not rely on implicit local socket or environment defaults.

Credential files must be disposable, unrelated test secrets with mode `0600`, stored only inside the isolated run directory and never printed or placed in command arguments. Existing common-test overrides are `ENT3_TEST_DB_HOST`, `PORT`, `NAME`, `USER`, `PASSWORD_FILE` and `ENT3_BOOTSTRAP_DB_HOST`, `PORT`, `USER`, `PASSWORD_FILE`. Recovery modules share `ENT3_RECOVERY_TEST_DB_HOST`, `PORT`, `ENT3_RECOVERY_TEST_DB_PASSWORD_FILE`, and use three separate names: `ENT3_RECOVERY_SERVICE_TEST_DB_NAME`, `ENT3_RECOVERY_TRANSITION_TEST_DB_NAME`, and `ENT3_RECOVERY_TEST_DB_NAME`.

**Required fixture-only source preparation:** service, transition, and consumption test modules hard-code `/home/user/.config/ent3/secrets/postgres_bootstrap_password`; transition and consumption also hard-code `postgres_app_password`. The service password path is already overrideable, but bootstrap and app paths are not. Before execution, prepare and review a test-only patch adding optional environment-file overrides (proposed names: `ENT3_RECOVERY_TEST_BOOTSTRAP_DB_PASSWORD_FILE` and `ENT3_RECOVERY_TEST_APP_DB_PASSWORD_FILE`) with safe `/nonexistent` defaults. Do not alter test assertions, role names, SQL behavior, or skip conditions. This fixture patch and execution require separate owner authorization; no source files were changed for this preparation.

**Role-name constraint:** the migrations and test SQL require the exact role identifiers above; suffixed role names would not work without changing canonical migration SQL and assertions. Use a newly initialized, network-isolated PostgreSQL cluster with an empty role namespace. Those canonical identifiers are unique within that cluster and cannot affect same-named roles in any other cluster. If “unique role names” means unique identifier strings rather than an isolated role namespace, stop: a separate architecture/test-harness change is needed and is not authorized here.

### 13.3 Isolated target names and privilege boundary

For each run, generate a unique lowercase run token such as `<UTC-date>_<8-hex-random>` and choose database identifiers below PostgreSQL's 63-byte limit:

* `ent3_i04ar1_<run-token>_core` — boundary, outbox, authoritative-audit tests.
* `ent3_i04ar1_<run-token>_recsvc` — recovery-service tests.
* `ent3_i04ar1_<run-token>_rectrans` — transition tests.
* `ent3_i04ar1_<run-token>_reccons` — consumption tests.
* `ent3_i04ar1_<run-token>_fresh` — fresh full migration test.
* `ent3_i04ar1_<run-token>_upgrade` — migration upgrade-path test.

Grant `CONNECT` only as follows after `PUBLIC CONNECT` has been revoked: `ent3_app` on `core`, `rectrans`, and `reccons`; `ent3_recovery_service` on `recsvc`, `rectrans`, and `reccons`; `ent3_bootstrap` on `core`, `recsvc`, `rectrans`, and `reccons`; and `ent3_migrator` only on the six databases during their migration/verification windows. The cluster setup administrator may connect to all run databases, but it is never supplied to pytest. No test login connects to the `fresh` or `upgrade` migration-check databases. The two fixed sentinel names `ent3_dev` and `ent3_test` have no test-role grants and are not test targets.

Create an isolated PostgreSQL 18 instance (prefer a disposable VM/container with no mount or socket access to the existing PostgreSQL service). Use a new run-scoped data directory/ephemeral volume, private Unix socket directory, a newly selected loopback-only port, and no existing persistent ENT3/PostgreSQL volume. Do not use port `55432`, the default system socket, `DATABASE_URL`, or any inherited `PG*` variable. A sanitized environment must set every test and migration connection field explicitly. Before test credentials exist, record and verify the isolated instance identity (`system_identifier`, data directory, address, port, server version) and prove it is not the existing cluster. Keep network egress disabled where the chosen VM/container supports it.

The recovery consumption test asks PostgreSQL whether `ent3_recovery_service` can connect to databases named `ent3_dev` and `ent3_test`, and expects both answers to be false. To retain this exact assertion while testing a uniquely named database, create empty **sentinel databases in the isolated cluster only** named `ent3_dev` and `ent3_test`, with `CONNECT` revoked from `PUBLIC` and all test roles. These sentinels are not copies of, connections to, or replacements for the real databases. Record this distinction in the run log. Do not connect any test client to a sentinel.

On every connectable non-template database in the disposable cluster, explicitly revoke `CONNECT` from `PUBLIC`; grant `CONNECT` only to the scoped test principals required by that database. Also revoke `PUBLIC CONNECT` on `template1` before any database cloning. Do not run broad ACL changes against an existing cluster. Verify effective `CONNECT` for each login over every `datallowconn` database using `has_database_privilege`, which incorporates `PUBLIC` and inherited grants; inspect `pg_auth_members`/`pg_has_role` as well. Expected service-role connections are limited to the three recovery test databases; `ent3_dev`, `ent3_test`, sentinels, and migration-only databases must be false. `ent3_app` and `ent3_bootstrap` should connect only to their explicitly assigned test database set. Migration credentials connect only where migrations are being run. The bootstrap test principal may be elevated only inside this disposable cluster; no login used by the tests may be a cluster superuser except the isolated setup principal where necessary.

Read-only ACL verification query shape (run as the isolated cluster administrator only):

```sql
SELECT d.datname,
       EXISTS (
           SELECT 1
           FROM pg_catalog.aclexplode(
               COALESCE(d.datacl, pg_catalog.acldefault('d', d.datdba))
           ) AS acl
           WHERE acl.grantee = 0 AND acl.privilege_type = 'CONNECT'
       ) AS public_connect
FROM pg_catalog.pg_database AS d
WHERE d.datallowconn
ORDER BY d.datname;

SELECT r.rolname, d.datname,
       pg_catalog.has_database_privilege(r.rolname, d.oid, 'CONNECT') AS can_connect
FROM pg_catalog.pg_roles AS r
CROSS JOIN pg_catalog.pg_database AS d
WHERE d.datallowconn
  AND r.rolname IN (
      'ent3_app', 'ent3_bootstrap', 'ent3_migrator', 'ent3_recovery_service'
  )
ORDER BY r.rolname, d.datname;

SELECT member.rolname AS member, granted.rolname AS granted_role,
       m.admin_option, m.inherit_option, m.set_option
FROM pg_catalog.pg_auth_members AS m
JOIN pg_catalog.pg_roles AS member ON member.oid = m.member
JOIN pg_catalog.pg_roles AS granted ON granted.oid = m.roleid
WHERE member.rolname IN (
    'ent3_app', 'ent3_bootstrap', 'ent3_migrator', 'ent3_recovery_service'
)
ORDER BY member.rolname, granted.rolname;
```

Before migrations, create the exact role inventory above in the disposable cluster, with random passwords for LOGIN roles. Grant `ent3_migrator` only the role memberships required to execute the committed `SET LOCAL ROLE` statements; use the approved migration/role package and verify memberships. Precreate `ent3_recovery_service` before upgrading to `8d3f0b2a1c74`. Do not hand-author alternate function definitions or grant workarounds. The migrations must establish the schema grants, RLS policies, function ownership, revocations and exact EXECUTE grants that the unchanged tests assert.

### 13.4 Migration validation and run order

1. **Isolation gate:** confirm the process sees only the run-specific socket/data directory and port; verify no symlink or mount path points into the existing PostgreSQL persistent volume. Confirm target names do not equal `ent3_dev`/`ent3_test` except for the empty sentinels, and show all `ENT3_*_DB_*`, `PG*`, `DATABASE_URL`, and SQLAlchemy connection variables that can influence test selection are explicitly sanitized (print names/target values only; never print passwords).
2. **Fresh migration:** create the unique `..._fresh` database owned by `ent3_migrator`; run `uv run alembic upgrade head` with only the explicit migration connection variables. Require head `ad4c2b9e6f10`, all **9 repository migration revisions** present, schema `ent3`, and a single linear lineage. Record the Alembic output and exit status.
3. **Upgrade path:** create `..._upgrade`, apply `uv run alembic upgrade 6c2a8b7d4e91`, verify that revision read-only, then apply `uv run alembic upgrade head`. Require successful execution of `8d3f0b2a1c74` and `ad4c2b9e6f10`; verify head and the same function/ACL assertions as the fresh DB. This directly exercises the upgrade that introduces `lock_recovery_state()` and the conditional recovery-service grant.
4. **Read-only schema/privilege gate:** before pytest, as setup administrator run read-only catalog queries for migration head, required relations/functions, function owner/security/search-path, exact effective `EXECUTE`, absence of PUBLIC EXECUTE where required, role flags/memberships, table/sequence writes, schema CREATE, and effective CONNECT including `PUBLIC` for every database. Abort before tests on any mismatch; do not repair ACLs manually to make tests pass.
5. **Boundary tests:** run both previously failing tests first against `..._core`, with `ENT3_TEST_DB_*` explicitly set to that database. Require both to pass unchanged. The environment also sets the isolated bootstrap identity for audit/outbox tests.
6. **Recovery groups:** run the three recovery files one at a time with their three unique database names and the explicit password-file variables. Their setup fixtures mutate/truncate those databases. Record per-file collected, passed, skipped, failed counts and exit status. Do not let two files share a database.
7. **Full regression:** set the complete sanitized common, bootstrap, migration, and recovery environment; run `uv run pytest -q`. Require **zero failures and zero skips**, and account for all collected tests. A skip, including one caused by missing test credentials or an unrecognized fixture variable, is a failed acceptance gate until explained and resolved without weakening tests. Also rerun Ruff, mypy, `uv lock --check`, and `git diff --check` after any fixture-only patch.

### 13.5 Protection, cleanup, and acceptance evidence

Protection gates: do not discover/reuse a running service by changing its ACLs; do not point at port 55432; do not mount or bind the existing PostgreSQL volume; do not reuse existing `ent3_bootstrap`, app, or recovery passwords; do not connect to real `ent3_dev` or `ent3_test`; and do not write to, migrate, reset, restore, or drop any existing database. Abort if the expected isolated server identity cannot be proved from the connection itself. The test run must use only run-scoped database names and disposable credentials. Existing persistent-volume contents and roles remain outside the test cluster and untouched.

After the run, capture final read-only evidence: every test connection target from the harness logs (no secret values), isolated `system_identifier` and PGDATA identity, database list and effective CONNECT matrix, role flags/memberships, migration heads, and exact pytest per-file/full-suite counts. Stop only the run-owned disposable PostgreSQL instance; verify the exact PID/PGDATA/system identifier before stopping. Remove only the uniquely named disposable VM/container and its ephemeral volume after a second owner confirmation. Recheck that the existing PostgreSQL service, its `ent3_dev`/`ent3_test` databases, role catalog, and persistent volume were not targets or bind mounts. Delete run-scoped test secret files as part of the disposable environment teardown; do not claim forensic erasure on flash storage.

Expected acceptance evidence: fresh and upgrade databases both reach `ad4c2b9e6f10`; all expected schemas/relations and `lock_recovery_state()` exist; `ent3_recovery_service` has the exact role flags, no memberships, no direct data writes, and only the expected operation EXECUTE grants; no unauthorized effective CONNECT derives from PUBLIC; all 19 listed recovery cases run with no skip; both boundary failures pass unchanged; the full regression suite has zero failures and zero skips; static/lock/diff checks pass; and teardown evidence proves only the run-scoped disposable environment was removed.

### 13.6 Authorization required for execution

This document authorizes no database operation. Before the run, obtain separate explicit owner approval for: (1) a narrowly scoped test-fixture change that only adds recovery bootstrap/app password-file environment overrides; (2) creation and use of the isolated PostgreSQL 18 VM/container, run-scoped roles/databases, disposable credentials, and migrations; (3) execution of database-mutating integration tests, including their documented `TRUNCATE`, seed, and temporary trigger operations; and (4) teardown of the isolated environment and its ephemeral volume. Approval must name the run token, isolated cluster/data-directory identity, port/socket, exact database list, and cleanup target. If the owner requires globally unique role strings rather than a separate cluster role namespace, obtain separate approval for a migration/test-harness design change before provisioning.

No database, role, credential, migration, service, or volume changes were performed during this preparation. Operational backup execution remains disabled; P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## 14. MNT-I04A-R2 execution and cleanup evidence

MNT-I04A-R2 was executed only against a run-owned rootless Docker PostgreSQL instance. The approved PostgreSQL image index digest was `sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328`; the local image ID matched it and the image platform was `linux/amd64`. The rootless container used the dedicated run volume `ent3_i04ar2_20261207_75f1c4ab_pgdata`, dedicated bridge network `ent3-i04ar2-20261207-75f1c4ab-net`, and loopback-only host port `127.0.0.1:55439`. Its PGDATA was `/var/lib/postgresql/18/docker`.

Before each migration phase and each test phase, the container ID, image ID, network, named volume, loopback binding, database name, PostgreSQL version, PGDATA, server address/port, and `system_identifier` were verified. The observed PostgreSQL server was 18.7 (`server_version_num=180007`) with system identifier `7716336094347874347`. All test and migration connection variables were passed through a sanitized environment with the custom port; no test or migration command targeted port `55432` or used an inherited/default PostgreSQL connection setting.

The run created six uniquely named databases:

* `ent3_i04ar2_20261207_75f1c4ab_core`
* `ent3_i04ar2_20261207_75f1c4ab_recsvc`
* `ent3_i04ar2_20261207_75f1c4ab_rectrans`
* `ent3_i04ar2_20261207_75f1c4ab_reccons`
* `ent3_i04ar2_20261207_75f1c4ab_fresh`
* `ent3_i04ar2_20261207_75f1c4ab_upgrade`

The isolated cluster also contained empty `ent3_dev` and `ent3_test` sentinels solely for the unchanged recovery-service CONNECT assertion. No client connected to either sentinel. Canonical migration/test roles existed only in this cluster's separate role namespace. All database ACL checks included `PUBLIC`; `PUBLIC CONNECT` was false for all connectable databases, including `postgres` and `template1`.

### Fixture change

Only the three recovery integration test modules changed. They now read the recovery bootstrap and app password file paths from `ENT3_RECOVERY_TEST_BOOTSTRAP_DB_PASSWORD_FILE` and `ENT3_RECOVERY_TEST_APP_DB_PASSWORD_FILE`, defaulting to `/nonexistent`. Existing recovery service password override remains in use. Assertions, production source, migration SQL, skip conditions, and test behavior were unchanged. Ruff verified the fixture edits.

Five 48-byte disposable passwords were generated in run-scoped files owned by UID 1000, mode `0600`, under a UID-1000 mode-`0700` temporary directory. They were never printed. `ent3_bootstrap` was initially created as an isolated setup superuser, then tightened before final regression execution: it is now `NOSUPERUSER`, has only the required `BYPASSRLS` fixture attribute, inherits ownership/setup privileges through `ent3_migrator`, and has `pg_read_all_stats` solely to observe concurrency wait events. Its effective CONNECT set was exactly `core`, `recsvc`, `rectrans`, and `reccons`; it could not connect to either sentinel, either migration-only database, `postgres`, or `template1`. `ent3_recovery_service` had its expected flags, no role memberships, no direct data-write privileges, and effective CONNECT only to the three recovery databases. `ent3_app` could connect only to `core`, `rectrans`, and `reccons`. `ent3_migrator` CONNECT was revoked after migrations. The recovery tests confirmed the exact service function EXECUTE set and restricted table/function privileges.

### Migration and regression results

All migration commands exited `0`:

| Target | Migration sequence | Result |
|---|---|---|
| `core` | `alembic upgrade head` | `ad4c2b9e6f10` |
| `recsvc` | `alembic upgrade head` | `ad4c2b9e6f10` |
| `rectrans` | `alembic upgrade head` | `ad4c2b9e6f10` |
| `reccons` | `alembic upgrade head` | `ad4c2b9e6f10` |
| `fresh` | `alembic upgrade head` | `ad4c2b9e6f10` |
| `upgrade` | `alembic upgrade 6c2a8b7d4e91`, then `alembic upgrade head` | Both exited `0`; final revision `ad4c2b9e6f10` |

Initial isolated targeted runs passed the boundary file **6/6**, recovery service **5/5**, transitions **3/3**, and consumption **11/11**. After bootstrap privilege tightening, two consumption concurrency checks showed that the non-superuser fixture observer lacked visibility into other sessions' wait events. Granting only `pg_read_all_stats` to the isolated bootstrap role resolved the fixture prerequisite; consumption then passed **11/11**, and service and transition files passed **5/5** and **3/3** under the tightened role. The final complete regression run, after all fixture and role changes, passed **230 passed, 0 skipped, 0 failed**. The two former PostgreSQL boundary failures and all 19 formerly skipped recovery tests passed; no assertion or skip was suppressed.

Final checks: Ruff passed; mypy passed for 33 source files; `uv lock --check` passed; `git diff --check` passed. No production source, installed artifact, physical storage, permanent service, or backup runtime was changed or activated.

### Cleanup and existing infrastructure verification

Only these run-owned resources were removed: container `ent3-i04ar2-20261207-75f1c4ab-pg` (ID `31f9c5a245f0ceb9cabab2a8c6425af81871c0e4c8fe04ae0e1f3a3f9e7df38c`), volume `ent3_i04ar2_20261207_75f1c4ab_pgdata`, network `ent3-i04ar2-20261207-75f1c4ab-net` (ID `3d3aa777c68bd58980ad87eea7159d2153f4de7894b0ad0e10d250ce47022627`), the run-scoped temporary credential directory, and five named temporary helper scripts. Post-cleanup Docker listings returned no matching run container, volume, or network; port `55439` had no listener. Temporary credentials were deleted with the run directory; no forensic-erasure claim is made.

The existing container `ent3-postgres-1` remained running with ID `79d2278121d697bbebc6d0b1b76ea2bec081f4b4142454cddc5350b3baf0c85b`, the existing volume `ent3_ent3_pgdata`, the existing bootstrap password bind, and loopback port `55432`. Its ID, image, published port, and mounts were read-only inspected after the run. All provisioning and test commands addressed only the run-specific container/volume/network and port `55439`; none connected to port `55432`. Existing database contents and role catalogs were not queried or modified during this run.

The test network was a separate rootless Docker bridge, with PostgreSQL published only on host loopback. It was not configured as an internal/no-egress network because the rootless internal network did not support the required host port publication; the test suite itself required no external services. This is recorded as a network-isolation limitation of the disposable test environment.

MNT-I04A-R2 execution and cleanup are complete. Operational backups remain disabled pending MNT-I04B. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## 15. Implementation checkpoint status (2026-12-07)

The owner accepted the MNT-I04A-R2 isolated regression result. The final regression baseline is
**230 passed, 0 skipped, 0 failed**. The two former PostgreSQL failures and all 19 former skips
passed in the disposable PostgreSQL 18 environment described in section 14.

| Work item | Local implementation / isolated validation status | Operational status |
|---|---|---|
| MNT-I01 — strict configuration and mount identity | Accepted locally | Not operationally accepted |
| MNT-I02 — descriptor-relative operations and race protection | Accepted locally | Not operationally accepted |
| MNT-I03 — capacity enforcement and safe failure handling | Accepted locally | Not operationally accepted |
| MNT-I04A — source integration and security review | Accepted locally; isolated PostgreSQL regression baseline 230/0/0 | Not operationally accepted |
| MNT-I04B — systemd, mounted-volume, underlay, and final operational integration | Pending | Not accepted; backups remain disabled |

This checkpoint records local source and test acceptance only. It does not accept a mounted
encrypted volume, systemd deployment, installed artifact rebuild/replacement, live backup, retention
operation, restoration, or production service activation. Operational backup execution remains
disabled. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## 16. CFG-C06-D1–D4 unmounted backup-directory protection acceptance

The owner accepted the read-only diagnosis and CFG-C06-D1–D4 correction. The encrypted backup
volume is absent because STOR-07–12 remain deliberately deferred. This correction protected only
the underlying unmounted mountpoint directory; it did not create, mount, encrypt, format, or otherwise
modify a storage device. The owner reports that all guarded preflight and post-change checks passed.

### Diagnosis and correction

Before correction, exact mountpoint queries found no mount at `/srv/ent3-backups` or below it. The
path resolved to the root ext4 filesystem on `/dev/nvme1n1p2` (UUID
`df6ec83a-7095-4103-af63-f3d285ab19df`, PARTUUID
`e8764fa9-43a5-41b7-8b10-fd09e6a2f081`), confirmed by the approved primary NVMe partition
identifier. There were no path symlinks, named ACL entries, or unexpected contents: the directory
contained only the empty `postgres` child. The unmounted mountpoint was `root:root 0755`, contrary
to the required `root:root 000`; the child was `993:980 0700`. Because the parent was traversable,
the backup identity could reach its owned child on the root filesystem. The observed mismatch was
the unmounted mountpoint mode. No inference is made about which assertion produced the earlier
suppressed CFG-C06 verifier diagnostic.

The accepted correction changed only `/srv/ent3-backups` to mode `0000`, using its verified open
directory descriptor. Owner-reported post-change metadata:

| Path | Owner:group | Mode | Inode | Result |
|---|---:|---:|---:|---|
| `/srv/ent3-backups` (unmounted mountpoint) | `root:root` | `0000` | `33425835` | Required unmounted protection verified |
| `/srv/ent3-backups/postgres` (underlying directory) | `993:980` | `0700` | `33425836` | Metadata checked unchanged |

The owner reports that exact mount absence, root filesystem identity, path type, ownership, ACL,
complete contents inventory, descriptor device/inode binding, process-idle checks, and post-change
metadata checks passed. The owner also reports effective UID 993 traversal, listing, and write
access denial at the mountpoint and `stat`/write denial for its `postgres` child. `stat()` on the
mode-`000` mountpoint itself may succeed; the access checks correctly test operations requiring
traversal or access within it. No probe file creation was used. The only authorized mutation was
`os.fchmod(target_fd, 0)`.

### STOR-C01–C04 corrections and evidence

| Finding | Applied control | Evidence/status |
|---|---|---|
| STOR-C01 | Test effective traversal, listing, and write denial on the mountpoint; test effective write denial and child `stat` denial. Do not require `stat(mountpoint)` itself to fail. | Owner reports all access checks passed. |
| STOR-C02 | Compare both held directory descriptors against preflight device/inode and metadata snapshots; recheck mountpoint descriptor owner, group, and mode immediately before `fchmod`. | Owner reports preflight and post-change descriptor checks passed. |
| STOR-C03 | Check for a running backup process before the operation and immediately before the mode change; document descriptor and privilege limitations. | Owner reports process checks passed. This check is a point-in-time observation and cannot prevent a later launch. |
| STOR-C04 | Remove `O_CREAT` probes; rely on non-mutating effective-access checks, denied listing, and denied child `stat`. | The operation changes no test files; the sole filesystem mutation is the mountpoint `fchmod`. |

Synthetic unprivileged tests using disposable directories passed: mountpoint `stat` succeeded while
effective traversal/read/write and listing were denied; child effective write access and child `stat`
were denied through the protected parent; no probe files were created and synthetic contents stayed
unchanged. Descriptor/device/inode replacement tests detected substitution of both the mountpoint
and its child. These synthetic tests did not access the real storage path or execute privileged
commands.

### Acceptance boundary and limitations

The unmounted-directory protection correction is accepted. It does not constitute mount identity or
mounted-volume acceptance: the encrypted volume remains absent pending STOR-07–12, and **MNT-I04B
remains pending/not accepted**. Operational backup execution remains disabled.

Changing directory permissions does not revoke access through descriptors opened before the change.
The point-in-time process check cannot prevent a concurrent launch after its final check, and
privileged processes can bypass discretionary permissions. Preserve the disabled backup state and
avoid concurrent service activation during any future related operation. A future mounted-volume
acceptance must independently verify mapper/LUKS/filesystem identity, device identity, mount options,
mounted ownership and permissions, and systemd protection. No storage or database operation was
performed during this documentation update. `P01-T03` remains **PARTIAL — ACCEPTANCE PENDING**.

## OP-05D2 pre-migration backup and restoration gate (accepted design)

The accepted OP-05D2 design requires a separately authorized encrypted pre-migration backup and a
successful isolated restoration **before any permanent database role, ACL, or HBA change**. The
one-off backup is to use the existing protected bootstrap path after confirming it can produce a
complete backup; it does not depend on premature provisioning of the permanent `ent3_backup` role.
Operational backup execution remains disabled, and MNT-I04B remains pending; neither status is
changed by this design record.

After restoration, preserve a protected evidence record outside the disposable PostgreSQL
infrastructure. It must remain available and be checked after disposable container, network, volume,
credential, and temporary-artifact cleanup. Record ciphertext/artifact verification, isolated cluster
identity, restore completion and validation, timestamps, and cleanup inventory; exclude credentials,
password hashes, and database payload.

Before the first persistent role/ACL/HBA mutation, separately capture and verify protected rollback
snapshots for: (1) role attributes and memberships, excluding password hashes; (2) cluster-wide and
per-database ACLs, including PUBLIC, schema/object grants, and template databases; and (3) active HBA
files, include relationships, ownership, modes, and relevant metadata. These snapshots support
reviewed, scoped rollback only; never blindly restore a whole-cluster snapshot over later state.

The current blockers are STOR-07–12 and external age-key custody, the not-yet-performed encrypted
pre-migration backup and isolated restoration, durable retained restoration evidence, the three
pre-change rollback snapshots, and separate owner authorization for each database change. The
recovery role must be separately authorized and created before migration `8d3f0b2a1c74`; its
conditional grants are not applied retroactively by this design. No database or storage operation
was performed by this documentation update.
