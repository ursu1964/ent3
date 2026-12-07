# OP-04D-A — Independent Backup Storage Assessment

**Status:** Updated assessment. STOR-06 is **COMPLETE** per owner-reported execution evidence below. STOR-07 LUKS2 initialization, filesystem creation, and mounting remain preparation-only and require separate explicit approval.

## 1. Storage inventory and owner design agreement

The following target geometry and SMART results were supplied by the owner for this assessment. They are recorded as owner-verified evidence; this preparation did not run SMART tests or privileged partition-table queries.

| Item | Recorded value |
|---|---|
| Target | `/dev/nvme0n1`, WD PC SN810, nominal 1 TB NVMe |
| Persistent identifier | `/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907` |
| GPT disk identifier | `DB5074F4-A910-4079-B4D5-870A1ADD43F3` |
| Logical sector size | 512 bytes |
| Existing partitions | 1, 2, 3; owner reports all original metadata and filesystem UUIDs preserved |
| Partition 4 | Created at sectors 641605632–1715347455 inclusive; PARTUUID `4DEC5DAC-A0A7-4F2C-8F47-CA4D6A563E93`; name `ENT3_BACKUP` |
| Partition 4 capacity/type | 1,073,741,824 sectors = 512 GiB; Linux LUKS type 8309 / GUID `CA7D7CCB-63ED-4C53-861C-1742536059CC` |
| Remaining unallocated capacity | 285,061,775 sectors, owner-reported |
| Health | Both NVMe drives passed SMART overall-health assessment, owner-reported; individual attributes, timestamp, and test logs were not supplied |
| Storage management tooling | Installed, owner-reported |

The owner previously conditionally agreed to a 512 GiB encrypted backup partition if all three existing partitions remained unchanged. The owner now reports that the approved STOR-06 R4 preflight, confirmation, partition creation, and independent post-write verification completed successfully. That completion does not authorize LUKS initialization, filesystem creation, mounting, or service activation.

Read-only metadata observed during this preparation:

* `lsblk` reported `/dev/nvme0n1` as a 1,024,209,543,168-byte WD PC SN810 and showed three partitions: p1 500,170,752 bytes FAT16; p2 128,000,720,896 bytes swap; p3 200,000,143,360 bytes ext4. None of these three was shown mounted.
* The active root filesystem and the existing `/srv/ent3-backups/postgres` path are on `/dev/nvme1n1p2`, ext4. The source NVMe and proposed secondary backup NVMe are distinct physical devices, but remain in the same host failure domain.
* `/srv/ent3-backups` is currently `root:root` mode 0755; `/srv/ent3-backups/postgres` is `ent3-backup:ent3-backup` mode 0700. The proposed new mount must not hide or silently replace pre-existing data there. Its contents have not been inspected for this assessment.
* At the time of the original assessment, a non-privileged `sfdisk --dump /dev/nvme0n1` attempt was denied. The owner subsequently reports the R4 post-write verification passed and provides post-STOR-06 table backups below.
* The observed primary filesystem had 2,768,207,396,864 bytes available at assessment time. This is not a measurement of free space on the future backup filesystem. The owner previously reported 2.6 TB available on the current backup path; that path is currently on the primary filesystem and is not the proposed independent destination.

## 2. Non-destructive historical OS and data assessment

Do not run an automounting desktop file manager, `os-prober`, filesystem repair, journal replay, or any write test. First identify devices and filesystem signatures using metadata only:

```bash
lsblk --bytes --output PATH,TYPE,RM,RO,TRAN,SIZE,FSTYPE,FSVER,UUID,PKNAME,MOUNTPOINTS
findmnt --real --output TARGET,SOURCE,FSTYPE,OPTIONS
sudo blkid -p /dev/nvme0n1p1 /dev/nvme0n1p2 /dev/nvme0n1p3
sudo file -s /dev/nvme0n1p1 /dev/nvme0n1p2 /dev/nvme0n1p3
```

The `sudo` lines above are proposals for the owner's future terminal only and were not executed. Confirm each device by the persistent by-id path and its resolved partition device before using any privileged command. Do not mount the swap partition. A filesystem signature identifies a format, not whether its historical data matters.

For a future read-only inspection of p3, use a newly created, verified empty mountpoint only after separate owner approval. Do not use the mountpoint if it is already mounted, non-empty, a symlink, or has unexpected ownership. Mount ext4 with journal loading disabled:

```bash
sudo mount -t ext4 -o ro,noload,nodev,nosuid,noexec \
  /dev/nvme0n1p3 /mnt/ent3-storage-assessment
find /mnt/ent3-storage-assessment -xdev -maxdepth 2 -printf '%y %m %u:%g %s %TY-%Tm-%Td %TH:%TM %p\n'
```

Use only a metadata listing. If identifying an operating system is needed, read only its `/etc/os-release` after confirming the path is that of the mounted historical root. Do not open personal files, enumerate deeper user trees, preview files, or copy data. `ro,noload` is intended to avoid journal replay; if the filesystem is not clean, the resulting view may not reflect a fully replayed state. Stop on mount errors or indications of filesystem damage. Do not run `fsck`, `e2fsck`, `ntfsfix`, or a read-write mount as part of this assessment. Unmount only after confirming the exact mount source and target:

```bash
findmnt -rn -T /mnt/ent3-storage-assessment -o TARGET,SOURCE,FSTYPE,OPTIONS
sudo umount /mnt/ent3-storage-assessment
```

The owner should decide whether historical data is important based on their knowledge and a metadata-only inventory. The owner reports encrypted images were decrypted and their plaintext checksums matched the original partitions, but actual restoration has not been tested. If important historical data lacks a verified independent, recoverable copy, stop before LUKS initialization or any further operation that could affect it and obtain a specific preservation/recovery plan. The new partition must not be used as a reason to overwrite, shrink, repair, or relocate p1–p3.

## 3. Partition-table evidence procedure

Before any later partition-table operation, capture both a human-readable sfdisk dump and a binary GPT backup to a protected evidence directory on storage other than `/dev/nvme0n1`. The directory must already exist, be owner-controlled, mode 0700, and have adequate space. The following is a preparation template, not executed; replace the evidence path only after it has passed a non-destructive preflight. It refuses to overwrite output files:

```bash
set -euo pipefail
umask 077
DISK_ID=/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907
DISK=$(readlink -e -- "$DISK_ID")
EVIDENCE_DIR=/path/to/owner-approved/off-device/ent3-storage-evidence
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
TEXT="$EVIDENCE_DIR/nvme0n1-$STAMP.sfdisk.txt"
BINARY="$EVIDENCE_DIR/nvme0n1-$STAMP.gpt.bin"
test "$DISK" = /dev/nvme0n1
test -b "$DISK"
test -d "$EVIDENCE_DIR" && test ! -L "$EVIDENCE_DIR"
test "$(stat -c '%a' "$EVIDENCE_DIR")" = 700
test "$(stat -c '%u' "$EVIDENCE_DIR")" = "$(id -u)"
test ! -e "$TEXT" && test ! -L "$TEXT"
test ! -e "$BINARY" && test ! -L "$BINARY"
set -o noclobber
sfdisk --dump "$DISK" > "$TEXT"
sgdisk --backup="$BINARY" "$DISK"
set +o noclobber
sha256sum -- "$TEXT" "$BINARY"
sync -f "$TEXT"
sync -f "$BINARY"
sync -f "$EVIDENCE_DIR"
```

The binary backup and text dump are evidence, not proof by themselves that a later operation preserved p1–p3. Keep at least one verified copy outside the target device; ideally keep the two evidence copies on independent storage. Do not restore either backup as part of this plan. A partition-table backup is not a backup of partition contents.

## 4. Preservation acceptance criteria (pre-STOR-06)

Before and after any separately approved creation of p4, compare evidence captured from the same disk by persistent identifier. The future change is acceptable only if all of these are true:

1. The resolved persistent identifier still names the intended WD drive, and the GPT disk GUID remains `DB5074F4-A910-4079-B4D5-870A1ADD43F3`.
2. Logical sector size remains 512 bytes.
3. p1, p2, and p3 remain present and each retains exactly its pre-change start sector, end sector, sector count, type GUID, unique partition GUID, name, and attributes. Compare `sfdisk --dump` plus `sgdisk --info=1`, `--info=2`, and `--info=3` captured before and after.
4. No existing partition is moved, resized, reformatted, relabeled, or assigned a new unique GUID. Existing filesystem UUIDs and signatures remain unchanged.
5. p4 alone occupies sectors 641605632–1715347455 inclusive (512 GiB at 512 bytes/sector), with no overlap, and GPT verification reports no structural issue. The selected partition type GUID and name must be an explicit owner decision before writing; do not infer them from this assessment.
6. The post-change partition map and GPT verification are captured and compared before any LUKS initialization. Any difference to p1–p3, ambiguity, I/O error, device identity mismatch, overlap, or unexpected additional partition is a stop condition. Do not attempt automatic rollback or restore a table without a separately reviewed recovery plan.

Prepared future read-only comparison commands (not executed):

```bash
DISK=/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907
readlink -e -- "$DISK"
lsblk --bytes --output PATH,START,SECTORS,PARTTYPE,PARTUUID,PARTLABEL,FSTYPE,UUID "$DISK"
sudo sfdisk --dump "$DISK"
sudo sgdisk --print "$DISK"
sudo sgdisk --verify "$DISK"
sudo sgdisk --info=1 "$DISK"
sudo sgdisk --info=2 "$DISK"
sudo sgdisk --info=3 "$DISK"
```

Save pre-change and post-change outputs under distinct no-clobber names and compare them field by field against the criteria above. The privileged invocations are proposed only; none were run.

## 5. Fail-closed encrypted backup mount design

Proposed future topology:

```text
/dev/nvme0n1p4 (GPT, 512 GiB)
  -> LUKS2 container (owner-held passphrase, no unattended key file)
  -> /dev/mapper/ent3-backups
  -> ext4 mounted at /srv/ent3-backups
  -> /srv/ent3-backups/postgres, ent3-backup:ent3-backup 0700
```

The current application validates that `backup_root` is an existing, non-symlink private directory. It does **not** validate the mount source, mountpoint, LUKS state, filesystem UUID, or storage device. Thus application validation alone does not prevent writing to the primary filesystem if the secondary volume is unavailable.

Fail-closed conditions required before any backup may run:

* Inspect and resolve the existing `/srv/ent3-backups` contents before mounting there; mounting the new filesystem over this directory would hide existing state. Do not delete, relocate, or copy it without separate owner approval.
* After that state has an approved disposition, make the unmounted mountpoint root-owned and inaccessible to service identities (proposed mode 000). When the encrypted filesystem is mounted, its root should be root-owned and traverseable only as required; its `postgres` child remains `ent3-backup:ent3-backup` 0700. Setting the underlying mountpoint to mode 000 is a DAC fallback barrier, not a substitute for mount checks. Any directory mode change is future privileged work requiring its own approval.
* Before invoking the backup CLI, require `mountpoint -q /srv/ent3-backups`; verify `findmnt` reports the exact expected mapper, ext4, expected filesystem UUID, and required restrictive mount options; verify `cryptsetup status ent3-backups`; verify the destination directory is a non-symlink, mode 0700, owned by UID/GID 993:980; and verify the configured path resolves beneath this mount. Abort on any mismatch.
* This gate must cover every invocation. A future systemd unit may order against and require the specific mount, but that does not protect a manually run CLI. Since the committed application does not check mount identity and source changes are outside this task, an owner-approved wrapper or operational preflight must be mandatory before enabling backups. If direct CLI execution cannot be prevented or gated, do not approve backup execution.
* Do not use an unattended passphrase file, key file, environment variable, or command-line passphrase. Automatic scheduling remains disabled. Unmount and close the mapping only after confirming no backup or restore process is using it.

The current backup helper's `backup_root` content checks and its atomic publication are useful integrity controls, but they do not establish where storage is mounted. A systemd dependency by itself is insufficient for invocations outside that unit.

## 6. LUKS2 custody and header backup

The proposed LUKS2 passphrase must be created/selected and retained by the owner in a separate, owner-controlled offline custody location. It must not be stored on the encrypted backup device, in the repository, in service configuration, in shell history, process arguments, environment variables, or a service credential. Unlocking is an interactive owner action; unattended backup scheduling is out of scope.

After LUKS initialization and after any keyslot change, a separately approved procedure must create a LUKS header backup with `cryptsetup luksHeaderBackup` and verify its file hash. Store the header backup on protected encrypted offline media, separate from the target NVMe and separate from the passphrase custody where practical. The header backup is sensitive: anyone with it and the passphrase may gain access to the encrypted volume. Maintain at least two controlled recovery copies if the owner accepts that custody risk; periodically verify readability without writing to the production header. A lost/damaged header without a usable header backup or lost passphrase may make all backup data unrecoverable. Do not claim cryptographic protection against host compromise while the volume is unlocked.

No passphrase, LUKS header backup, keyslot, key file, or encryption metadata was created or changed for this assessment.

## 7. Future provisioning stages and separate approval gates

Every stage below is a future proposal. Approval for one stage does not authorize the next.

| Gate | Proposed stage | Required evidence before proceeding |
|---|---|---|
| 0 | Owner classifies existing historical data as important/not important/unknown; confirms independent backup status and the availability/custody plan for owner authorization and age decryption media | If important data lacks a verified independent copy, stop for a separate preservation plan. Removable-media availability remains unknown. |
| 1 | Read-only drive identity, partition, filesystem-signature, mount, SMART, and capacity assessment | Confirm target by persistent ID, record full SMART report and exact current partition geometry. No automount or repairs. |
| 2 | Save and independently verify sfdisk text dump and sgdisk binary GPT backup off the target drive | Confirm evidence directory is on an independent device, protected, no-clobber, and hashes recorded. |
| 3 | Owner approves exact p4 geometry/type/name and p1–p3 preservation criteria | Completed for the STOR-06 operation, per owner report. This approval covered only the partition-table edit. |
| 4 | Verify p4 creation and p1–p3 invariance | Completed per owner report; post-STOR-06 evidence is recorded in section 11 and report 25. |
| 5 | Owner separately approves LUKS2 initialization on confirmed p4 | Pending. Report 26 contains the proposed read-only preflight, signature inspection, parameters, passphrase ceremony, and custody plan. |
| 6 | Verify LUKS metadata and create protected header backup | Pending separate approval and encrypted offline custody decision; no filesystem before recovery evidence is verified. |
| 7 | Owner separately approves ext4 creation, controlled mountpoint layout, and fail-closed permissions | Pending. First assess/disposition existing `/srv/ent3-backups` state and require a mount identity gate. |
| 8 | Owner separately approves crypttab/mount-unit or interactive mount procedure | Validate expected LUKS UUID, mapper, filesystem UUID, options, boot behavior, mount identity checks, and absence of fallback writes. No `nofail` behavior that permits backup CLI to proceed without the volume. |
| 9 | Owner separately approves operational integration and a development backup/restoration drill | Implement/enforce the mandatory mount gate, capacity preflight, encryption, and restore isolation first. Keep automatic scheduling and deletion disabled. |

This is the historical pre-STOR-06 assessment text. The owner later approved type 8309/name `ENT3_BACKUP` and reports p4 creation and p1–p3 preservation complete. Historical encrypted images reportedly passed plaintext checksum comparison, while actual restoration remains untested. See section 11 and report 25 for the completion evidence; this original section did not issue a partition command.

## 8. Capacity and failure-domain limits

The proposed 512 GiB partition is capacity for the encrypted volume, not a promised usable backup quota. LUKS, ext4 metadata, backup staging, temporary artifacts, concurrent operations, and restoration scratch space consume capacity. The development policy previously proposed (200 GiB free reserve after a projected operation, 50 GiB aggregate warning threshold, 100 GiB aggregate operational maximum, 14-day hold-aware retention preview, mandatory age encryption, automatic scheduling/deletion disabled) remains subject to explicit approval. The aggregate warning/maximum is not a hard quota in committed code. Manual preflight/postflight monitoring is required; leave additional space for in-flight staging and restore scratch.

The proposed secondary NVMe is a different physical device from the current database/root NVMe, which reduces exposure to failure of that one source device. It is still in the same host, controller/platform, power, theft, fire, and administrative failure domain. It does not provide complete-disk or host-loss disaster recovery. A future independent/off-host backup destination remains required for that objective.

## 9. Remaining owner decisions and blockers

* Confirm whether p1/p2/p3 contain important historical data and whether each important dataset has a verified independent copy. STOR-06 preservation backups were owner-reported verified, but their independent restoration has not been tested.
* STOR-06 partition approval and creation are complete per owner-reported evidence. Separate approval is required for LUKS2 initialization, filesystem creation, mount configuration, and operational use; see [report 26, STOR-07 LUKS2 Encryption Design](26_STOR_07_LUKS2_ENCRYPTION_DESIGN.md).
* Decide LUKS passphrase custody, encrypted header-backup media and custody, interactive unlock procedure, and whether the owner accepts single-host availability limitations.
* Resolve the protected owner-authorization private-key and age decryption identity custody blockers. USB/removable-media availability is unconfirmed; neither ceremony nor backup encryption is ready on that basis.
* Decide how to assess/preserve current contents under `/srv/ent3-backups` before covering that path with a mount.
* Require an enforced mount identity gate because the installed backup application does not validate mount source or UUID.
* Obtain explicit approval of the backup capacity limits and a future independent backup-storage requirement.
* The earlier conditional agreement authorized only STOR-06, now complete. No STOR-07 or later provisioning is authorized by this assessment.

## 10. Scope and repository status

This documentation update did not execute `sudo`, access physical devices, mount, format, initialize encryption, write a filesystem, read/copy historical data, generate keys, start services, alter databases or source, commit, or push. The owner separately reports STOR-06 partition creation and verification complete. Untracked `lib` and `python3.12` are untouched. INF-A, PG-A, DB-A, DA-001, DA-002, DA-003, and T01-D12 remain unchanged. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## 11. STOR-06 completion update

The owner reports the protected R4 preflight, exact interactive approval, partition creation, and independent post-write verification all passed. Partition 4 is `/dev/nvme0n1p4`, PARTUUID `4DEC5DAC-A0A7-4F2C-8F47-CA4D6A563E93`, label `ENT3_BACKUP`, Linux LUKS GPT type 8309, sectors 641605632–1715347455, capacity 512 GiB. Original p1–p3 metadata and filesystem UUIDs were preserved, GPT integrity passed, and 285,061,775 sectors remain free. These are owner-reported completion results.

Post-operation evidence files reported root:root mode 0600, synchronized, and byte-for-byte verified against fresh captures:

* `/root/ent3-storage-evidence/wd-nvme-post-stor06.sfdisk` — SHA-256 `e1b6b529d800ff435a75d9a94c9f64c5a79d8bf1b32597186ad798ffb6f65907`.
* `/root/ent3-storage-evidence/wd-nvme-post-stor06.gpt` — SHA-256 `c0483adf177a1be89f6ab41f9b652c35ab084a99bf1366a90900ec78c32daf92`.

This storage remains in the same host failure domain as the database storage. LUKS initialization and all later provisioning remain separate approval gates.

## 12. STOR-07 preparation

Preparation-only LUKS2 design, exact target identity, signature inspection procedure, proposed encryption parameters, interactive passphrase ceremony, header-backup custody, and owner decisions are recorded in [report 26](26_STOR_07_LUKS2_ENCRYPTION_DESIGN.md). No STOR-07 device inspection or provisioning was performed for that report.
