# STOR-07 — LUKS2 Encryption Design

**Status:** Preparation only. STOR-06 is **COMPLETE** per owner-reported execution and verification. LUKS initialization, passphrase entry, header backup, filesystem creation, mounting, and operational use have not been approved or performed.

## 1. STOR-06 completion record

The owner reports that the approved R4 integrated preflight, confirmation, physical partition creation, and independent post-write verification all passed. This report does not independently access the physical device or `/root` evidence directory.

| Item | Owner-reported result |
|---|---|
| New partition | `/dev/nvme0n1p4`; PARTUUID `4DEC5DAC-A0A7-4F2C-8F47-CA4D6A563E93` |
| GPT label and type | `ENT3_BACKUP`; Linux LUKS type 8309, GUID `CA7D7CCB-63ED-4C53-861C-1742536059CC` |
| Geometry | LBA 641605632–1715347455 inclusive; 1,073,741,824 sectors at 512 bytes = 512 GiB |
| Preservation | Original p1–p3 metadata and filesystem UUIDs preserved; GPT integrity passed |
| Remaining free sectors | 285,061,775 |
| Post-operation text table | `/root/ent3-storage-evidence/wd-nvme-post-stor06.sfdisk`, SHA-256 `e1b6b529d800ff435a75d9a94c9f64c5a79d8bf1b32597186ad798ffb6f65907` |
| Post-operation binary GPT | `/root/ent3-storage-evidence/wd-nvme-post-stor06.gpt`, SHA-256 `c0483adf177a1be89f6ab41f9b652c35ab084a99bf1366a90900ec78c32daf92` |

The owner reports both evidence files are synchronized, root:root mode 0600, and byte-for-byte verified against fresh captures. This record does not authorize or establish LUKS initialization.

## 2. Target identity and read-only preflight

The only proposed target is partition 4 on the previously approved secondary NVMe. Resolve both persistent links and compare every field below immediately before any separately approved format operation:

| Field | Required value |
|---|---|
| Disk persistent ID | `/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907` |
| Resolved disk | `/dev/nvme0n1`, WD PC SN810 |
| Disk GPT GUID | `DB5074F4-A910-4079-B4D5-870A1ADD43F3` |
| Disk capacity | 1,024,209,543,168 bytes |
| Logical sector size | 512 bytes |
| Partition persistent ID | `/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907-part4` |
| Resolved partition | `/dev/nvme0n1p4` |
| Partition number / PARTUUID | 4 / `4DEC5DAC-A0A7-4F2C-8F47-CA4D6A563E93` |
| Partition label / type | `ENT3_BACKUP` / `CA7D7CCB-63ED-4C53-861C-1742536059CC` |
| Start / end / size | 641605632 / 1715347455 / 1,073,741,824 sectors |

The following is a proposed read-only owner preflight, not run as part of this preparation. Stop if a command errors, a value differs, the partition is mounted, active as swap, has holders, or is already open through a device mapper. Do not infer success from partial output.

```bash
set -euo pipefail
DISK_ID=/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907
PART_ID=/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907-part4
DISK=$(readlink -e -- "$DISK_ID")
PART=$(readlink -e -- "$PART_ID")
test "$DISK" = /dev/nvme0n1
test "$PART" = /dev/nvme0n1p4
test -b "$DISK" && test -b "$PART"
/usr/sbin/blockdev --getsize64 "$DISK"
/usr/sbin/blockdev --getss "$DISK"
/usr/bin/lsblk --json --bytes --output PATH,TYPE,MODEL,SIZE,START,SECTORS,PARTN,PARTTYPE,PARTUUID,PARTLABEL,FSTYPE,UUID,MOUNTPOINTS -- "$DISK"
/usr/sbin/sgdisk --print "$DISK"
/usr/sbin/sgdisk --info=4 "$DISK"
/usr/sbin/sgdisk --verify "$DISK"
/usr/sbin/sfdisk --dump "$DISK"
if /usr/bin/findmnt --noheadings --raw --source "$PART" --output TARGET,SOURCE,FSTYPE,OPTIONS; then
  printf 'STOP: target partition is mounted\n' >&2
  exit 1
else
  rc=$?
  test "$rc" -eq 1 || exit "$rc"
fi
SWAPS=$(/usr/sbin/swapon --show=NAME --noheadings --raw)
while IFS= read -r swap_name; do
  test -n "$swap_name" || continue
  swap_real=$(readlink -e -- "$swap_name") || { printf 'STOP: cannot resolve swap device\n' >&2; exit 1; }
  test "$swap_real" != "$PART" || { printf 'STOP: target partition is active swap\n' >&2; exit 1; }
done <<< "$SWAPS"
PART_HOLDERS=/sys/class/block/$(basename "$PART")/holders
test -d "$PART_HOLDERS"
shopt -s nullglob
holders=("$PART_HOLDERS"/*)
test "${#holders[@]}" -eq 0 || { printf 'STOP: target partition has holders\\n' >&2; exit 1; }
```

The commands above are inspection examples, not a complete guarded formatter. The operator must compare all reported geometry and identifiers to the table above. No physical device read was performed for this report.

### Existing-signature inspection

No current evidence establishes whether p4 has a filesystem, LUKS header, or other signature. Inspect without wiping or changing signatures:

```bash
/usr/sbin/cryptsetup isLuks --verbose /dev/nvme0n1p4
/usr/sbin/wipefs --no-act --output DEVICE,OFFSET,TYPE,UUID,LABEL /dev/nvme0n1p4
/usr/sbin/blkid -p -o export /dev/nvme0n1p4
```

Record each exit status and full non-secret output. `isLuks` returning false is only evidence that it did not recognize a LUKS signature; it is not proof the partition contains no valuable data. A reported signature, ambiguous probe, permission or I/O error, or disagreement between probes is a hard stop for owner inspection and a separately approved disposition. Never use `wipefs --all`, `dd`, a formatter, or a repair command as a probe. No signature inspection was performed in this documentation task.

## 3. Proposed LUKS2 parameters

These are design values for explicit owner approval, not a command authorization:

| Parameter | Proposal | Rationale / constraint |
|---|---|---|
| Format | LUKS2, attached header | Keeps the header with the volume and suits manual owner unlock. |
| Cipher | `aes-xts-plain64` | Common disk-encryption mode; confidentiality only, no per-sector authentication. |
| Key size | 512 bits total for XTS (two 256-bit keys) | Confirm actual cryptsetup reports the expected XTS interpretation before formatting. |
| Passphrase KDF | Argon2id | Memory-hard LUKS2 KDF; cryptsetup calibrates parameters at format time. |
| Iteration time | 2000 ms target | Current local cryptsetup help reports a 2-second default; benchmark on the actual owner workstation and retain a usable unlock margin. |
| Sector size | 512 bytes proposed | Matches reported logical sector size and current local cryptsetup default. Read physical sector size and actual cryptsetup defaults at the ceremony; if the device reports 4 KiB physical sectors or defaults differ, pause for review rather than silently changing the value. |
| Label | `ENT3_BACKUP_LUKS` proposed | Human-readable LUKS metadata label; owner approval required. |
| Discard / TRIM | Disabled | Do not enable `allow-discards`. |
| Detached header / token / keyfile | None | No unattended unlock material or separate header device. |

This workstation reports cryptsetup 2.7.0. Its local help reports LUKS2, Argon2id, 2000 ms, 1,048,576 KiB maximum PBKDF memory, four parallel threads, AES-XTS-PLAIN64, and 512-byte sectors. These local compiled defaults are planning evidence only; the actual machine/tool version must be checked at execution time. Do not force PBKDF iterations or assume its memory/parallelism values apply elsewhere. Cryptsetup documents that PBKDF calibration is resource-dependent and can reduce memory when the configured maximum is unavailable. [cryptsetup-luksFormat(8)](https://www.man7.org/linux/man-pages/man8/cryptsetup-luksFormat.8.html)

The 512-byte sector choice remains an owner decision after checking physical sector size. Cryptsetup supports sector sizes from 512 to 4096 bytes; its documentation notes the device-aware default and warns that sector sizes larger than the underlying physical sector can affect power-failure consistency. [cryptsetup-luksFormat(8)](https://www.man7.org/linux/man-pages/man8/cryptsetup-luksFormat.8.html)

LUKS XTS does not authenticate stored sectors. Backup payloads still require the separately mandated age encryption, manifest signatures, checksums, and restore validation. Do not claim that LUKS alone detects corruption or malicious modification.

## 4. Interactive passphrase ceremony

The passphrase must be chosen by the owner using an independent, high-entropy method; it must not be generated by this assistant or copied from another account/system. Use a unique phrase and an encoding that avoids keyboard-layout ambiguity (cryptsetup recommends 7-bit ASCII for portability). Enter it twice only at the local interactive cryptsetup prompt. Do not pass it through command arguments, a key file, shell variable, environment variable, stdin redirection, shell history, clipboard, remote session recording, or service configuration. Confirm the active keyboard layout before the ceremony.

Keep the phrase under owner-controlled offline custody, separate from the encrypted volume. No service account receives it. Unlocking is a manual owner action; unattended unlock and automatic backup scheduling remain disabled. After formatting, a separately approved `cryptsetup open --type luks --test-passphrase /dev/nvme0n1p4` can validate a candidate interactively without activating a mapper. The cryptsetup manual describes `--test-passphrase` as checking a passphrase without activating the device. [cryptsetup-open(8)](https://man7.org/linux/man-pages/man8/cryptsetup-open.8.html)

The future format operation is destructive to the target's existing metadata and keyslots. It must be preceded by exact target checks, signature assessment, a fresh post-STOR-06 partition-table check, and explicit owner approval naming the PARTUUID. Do not use batch mode. Stop on any unexpected signature or uncertainty; no automatic retry or wiping is permitted.

## 5. Header backup and recovery custody

Immediately after an approved format, record `cryptsetup luksDump` and `cryptsetup luksUUID` output (not passphrase material), then create a binary header backup with `cryptsetup luksHeaderBackup`. The header backup contains LUKS metadata/keyslots and is sensitive: anyone who obtains it together with a valid passphrase may gain access to the data. Keep it on owner-controlled encrypted offline storage, not solely on this NVMe, the primary NVMe, the repository, or the unlocked backup filesystem. Prefer two separately stored encrypted offline copies if the owner has suitable media. Do not assume media exists.

Use a unique no-overwrite filename, restrictive owner-only directory and file permissions (directory 0700, file 0600), record the LUKS UUID, cryptsetup version, creation time, storage location and SHA-256, and synchronize the copy. Validate the backup read-only by using it as a header for `luksDump` and interactive `open --test-passphrase`; do not test restoration by writing a header to the production partition. Header backups are also required after any future keyslot or header metadata change. Cryptsetup documents header backups as including the LUKS header and keyslot area; restoring one writes metadata and requires careful device matching. [cryptsetup FAQ](https://kernel.googlesource.com/pub/scm/utils/cryptsetup/cryptsetup/%2B/c9d32b7462a18163e44b72246688e2e0be1dc052/FAQ.md), [cryptsetup(8)](https://man7.org/linux/man-pages/man8/cryptsetup.8.html)

If the header backup is unavailable, unverified, or only stored in the same host failure domain, stop before filesystem creation or backup use. Header restore is a separate recovery operation requiring a fresh protected copy of the current header, exact PARTUUID and LUKS UUID match, and explicit recovery approval. Never automatically restore a header. Losing both a usable header and its backup, or losing the passphrase, can make all encrypted data inaccessible. A header backup is not a data backup and provides no recovery from media failure by itself.

## 6. Storage topology and limits

Proposed future topology, after separate approvals:

```text
/dev/nvme0n1p4 (PARTUUID 4DEC5DAC-A0A7-4F2C-8F47-CA4D6A563E93)
  -> LUKS2 (manual owner passphrase)
  -> /dev/mapper/ent3-backups
  -> ext4 (separate future approval)
  -> /srv/ent3-backups (mount identity gate required)
```

The backup partition is on a different NVMe from current root/database storage, but remains in the same host, chassis, power, controller/platform, theft, fire, and administrative failure domain. It is not protection against complete host or site loss. A future independent/off-host backup remains required for disaster recovery.

The existing `/srv/ent3-backups/postgres` is on the primary/root filesystem. Its contents and disposition must be assessed before any future mount hides that path. The installed backup application does not validate mount source, LUKS state, or filesystem UUID. Before any backup invocation, an enforced preflight or reviewed wrapper must require the expected mounted filesystem source/UUID, active LUKS mapper, destination ownership/mode, sufficient capacity and no fallback path. A systemd mount dependency alone does not protect manual CLI invocation. If an enforceable mount identity gate is unavailable, backup execution remains blocked.

The source-level assessment and required race-safe mount identity design are recorded separately in [report 27, OP-04D-R2 Backup Mount Identity Gate Design](27_OP_04D_R2_BACKUP_MOUNT_IDENTITY_GATE_DESIGN.md). The report 19 oneshot unit excerpt is not sufficient for activation until reconciled with that design.

The proposed development policy remains subject to explicit approval: 200 GiB free capacity after projected operation, 50 GiB aggregate-storage warning, 100 GiB aggregate operational maximum, 14-day hold-aware retention preview, mandatory age encryption, scheduling disabled, and deletion disabled. The aggregate cap is not a hard quota in committed application code. Include staging remnants, temporary files, concurrent operations, and restoration scratch in capacity planning. The 512 GiB partition is not 512 GiB of usable backup payload.

## 7. Approval-gated sequence

| Stage | Work | Gate / stop condition |
|---|---|---|
| STOR-06 | Create GPT p4 and verify preservation | Complete per owner report and report 25 evidence. |
| STOR-07A | Recheck exact disk/partition identity, GPT, geometry, signatures, mount/swap/holder state, cryptsetup version and sector sizes | Read-only owner preflight; stop on any discrepancy or signature. |
| STOR-07B | Approve exact LUKS2 parameters, passphrase custody, and available encrypted header-backup media | Explicit owner decision; do not assume media exists. |
| STOR-07C | Initialize LUKS2 and test passphrase interactively | Separate explicit approval naming exact PARTUUID; destructive format only after all checks. |
| STOR-07D | Create and verify encrypted offline header-backup copies | Separate approval and custody verification; do not restore-test on production. |
| STOR-08 | Resolve current mountpoint contents; separately approve filesystem creation, mount identity gate and mount procedure | No filesystem until LUKS/header recovery prerequisites pass. |
| Later operations | Backup configuration, capacity/retention controls, independent storage and restore drill | Separate approvals; scheduling and deletion stay disabled until validated. |

No STOR-07A–07D action was performed in this preparation. No sudo, storage read, format, encryption, mount, key generation, application change, commit, or push occurred.

## 8. Owner decisions and blockers

The following decisions are required before any STOR-07 provisioning:

1. Approve or revise the proposed LUKS2 cipher, key size, Argon2id target and sector size after actual physical-sector and cryptsetup checks.
2. Confirm p4 has no valuable or conflicting signature/data, based on the proposed read-only inspection; any signature or probe disagreement blocks formatting pending a specific disposition.
3. Choose and confirm owner-controlled offline passphrase custody and an interactive unlock procedure.
4. Confirm availability of one or preferably two encrypted offline media locations for the sensitive header backup, distinct from the target NVMe; otherwise stop before filesystem creation and operational use.
5. Approve or revise label `ENT3_BACKUP_LUKS`.
6. Resolve and approve disposition of existing `/srv/ent3-backups` state before mounting over it.
7. Require an enforced mount identity gate before any backup operation; the current installed app does not enforce it itself.
8. Retain the same-host limitation and future independent-storage requirement in backup acceptance criteria.

Historical p1–p3 restoration remains untested. Owner authorization private-key and age decryption-identity removable-media custody blockers remain unresolved. Backup capacity controls remain proposed, not hard-enforced. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## 9. Related operational records

* Report 24, [OP-04D-A Independent Backup Storage Assessment](24_OP_04D_A_INDEPENDENT_BACKUP_STORAGE_ASSESSMENT.md), records the storage inventory and STOR-06 completion update.
* Report 25, [STOR-06 Guarded Partition Creation Preparation](25_STOR_06_GUARDED_PARTITION_CREATION_PREPARATION.md), records the R4 preparation and owner-reported physical completion evidence.

Untracked files `lib` and `python3.12` are outside this change and remain untouched. Canonical INF-A, PG-A, DB-A, DA-001, DA-002, DA-003, and T01-D12 remain unchanged.
