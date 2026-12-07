# STOR-06 — Guarded Partition Creation Preparation

**Status:** **STOR-06 COMPLETE** — owner reports R4 integrated preflight, owner confirmation, physical partition creation, and independent post-write verification all passed. Completion evidence below is owner-reported; this report did not perform the physical operation.

## Owner-reported STOR-06 completion evidence

* Created `/dev/nvme0n1p4`, PARTUUID `4DEC5DAC-A0A7-4F2C-8F47-CA4D6A563E93`, GPT name `ENT3_BACKUP`, Linux LUKS type 8309 / GUID `CA7D7CCB-63ED-4C53-861C-1742536059CC`.
* Geometry: sectors 641605632–1715347455 inclusive; 1,073,741,824 sectors; 512 GiB.
* Owner reports p1–p3 metadata and filesystem UUIDs preserved, GPT integrity passed, and 285,061,775 sectors remain free.
* Post-STOR-06 sfdisk backup `/root/ent3-storage-evidence/wd-nvme-post-stor06.sfdisk`, SHA-256 `e1b6b529d800ff435a75d9a94c9f64c5a79d8bf1b32597186ad798ffb6f65907`.
* Post-STOR-06 binary GPT backup `/root/ent3-storage-evidence/wd-nvme-post-stor06.gpt`, SHA-256 `c0483adf177a1be89f6ab41f9b652c35ab084a99bf1366a90900ec78c32daf92`.
* Owner reports both post-operation files are root:root mode 0600, byte-for-byte verified against fresh captures, and synchronized.
* The supplied results do not authorize formatting, LUKS initialization, filesystem creation, mounting, service configuration, or backup operations.

## Approved partition design

| Field | Approved value |
|---|---|
| Persistent target | `/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907` |
| Expected resolved device | `/dev/nvme0n1`, WD PC SN810 |
| GPT disk GUID | `DB5074F4-A910-4079-B4D5-870A1ADD43F3` |
| Logical sector size | 512 bytes |
| Partition number | 4 |
| First / last sector | 641605632 / 1715347455, inclusive |
| Size | 1,073,741,824 sectors = 512 GiB |
| GPT type | Linux LUKS, `sgdisk` code `8309`, GUID `CA7D7CCB-63ED-4C53-861C-1742536059CC` |
| Partition name | `ENT3_BACKUP` |

Linux LUKS GPT type `8309` is appropriate because the partition is intended to contain a LUKS volume. `sgdisk` 1.0.10 on this host lists that type and supports `--pretend` for in-memory changes without writing the table.

## Owner-supplied preservation evidence

The following completion evidence was supplied by the owner; this preparation did not access `/root` or independently recalculate these values:

* Text baseline: `/root/ent3-storage-evidence/wd-nvme-original.sfdisk`, SHA-256 `68a64c7e1808fdf8972cb43c66cb0ff81302fc42c09d669c2c3fc8156d3ea34d`.
* Binary GPT backup: `/root/ent3-storage-evidence/wd-nvme-original.gpt`, SHA-256 `6f57dea81b0734c1b0fe5485c5d24a309af4575ed5c163f612b81c6e6908736b`.
* Both files reported `root:root` mode `0600`; parent directory reported `root:root` mode `0700`. Owner reports the binary backup matched a fresh GPT capture byte for byte.
* Historical encrypted images, each reported `root:root` mode `0600` in a `root:root` mode `0700` directory:
  * `/root/ent3-historical-backups/wd-part1-efi.img.age`; decrypted-image SHA-256 `fad911f0575d0d3e7d82ea58dda4c311c3720f9cc6a4e5c3779a525564e27274`.
  * `/root/ent3-historical-backups/wd-part2-swap.img.age`; decrypted-image SHA-256 `65ea8419b4ea155d7ed63a5c59e43a480aa0e4408e803b68aeada6f947a9e34f`.
  * `/root/ent3-historical-backups/wd-part3-ubuntu.img.age`; decrypted-image SHA-256 `bcfc65454bd7818b6b5448997d322038180613745c16a87ff2e8d8239b00c5c3`.
* Owner reports all three decrypted images matched their original partition checksums, backup filesystem synchronization completed, encrypted image total approximately 307 GiB, and primary NVMe free capacity 2.3 TiB. Actual restoration has not been tested.

The script checks the exact text and binary GPT backup SHA-256 values, file and directory ownership/modes, and the complete current binary GPT capture against the trusted original. It checks the three encrypted images' ownership/modes and exact binary age 1.1.1 sizes against original partition byte sizes 500,170,752; 128,000,720,896; and 200,000,143,360. For binary age output with one default passphrase scrypt stanza (logN=18), the expected size is `plaintext_bytes + 16 nonce bytes + 16 * ceil(plaintext_bytes / 65536) authentication-tag bytes + 150 header bytes`. This rejects unexpected sizes more tightly than a broad allowance. [The age v1 format specification](https://c2sp.org/age%40v1.0.0) documents the 16-byte nonce and authenticated 64 KiB chunks; [age v1.1.1 source](https://raw.githubusercontent.com/FiloSottile/age/v1.1.1/scrypt.go) defines the default scrypt work factor. Size and metadata checks do not verify ciphertext integrity. The script does not decrypt images or recalculate the supplied plaintext hashes; those are owner-reported plaintext verification results, not ciphertext hashes.

Read-only checks confirmed `/dev/disk/by-id/nvme-eui.8ce38e0500e5e918` resolves to `/dev/nvme1n1`, the approved primary KIOXIA NVMe (4,096,805,658,624 bytes). `/boot/efi` is an actual separate `vfat` mountpoint from `/dev/nvme1n1p1`, which resolves from the approved primary EFI identifier; root is on `/dev/nvme1n1p2`. The script requires `findmnt --mountpoint /boot/efi` to return that exact mountpoint and verifies the source against the approved primary EFI partition, so a root-filesystem fallback fails closed. It verifies root and EFI are on the approved primary and not the target; evidence storage must also resolve to that primary. It checks mount, swap, and kernel-holder diagnostics with command-error handling and verifies original p1–p3 filesystem UUIDs before and after any approved write.

## Prepared script and checks

* Script: `/tmp/ent3-stor06-partition-creation.sh`
* Size: 29,168 bytes
* Current owner/mode: `user:user` `0600`; it is not the root-controlled executable copy.
* SHA-256: `272d47a9d6e7780bef9b6cc285af1daad5f2e3014aa4417438a861d50c78b1b4`
* `bash -n`: passed, actual exit status 0.
* Embedded Python blocks: all 4 passed static AST parsing.
* ShellCheck: unavailable on this host; no package was installed.
* All 21 hardcoded executable paths were checked for executable files and matching command resolution under `PATH=/usr/sbin:/usr/bin:/sbin:/bin`; all passed.
* The owner-reported R3 physical-device preflight stopped before any partition-table write at the model check. Actual raw `lsblk -dnro MODEL` outputs encode spaces (`WD\x20PC\x20SN810...` and `KXG8AZN84T09\x20LA\x20KIOXIA`); normal per-device `lsblk -dn -o MODEL` outputs the expected literal model strings. R4 uses separate normal-format model queries.
* R4 also fixes two confirmed output-compatibility defects: this host ignores `swapon --output NAME` with `--show` and emitted the full row, so the script now uses `swapon --show=NAME`; raw `lsblk PARTLABEL` output is not safe for labels containing spaces, so kernel partition metadata is now parsed from `lsblk --json`.
* All 21 hardcoded executable paths passed executable-file and sanitized-PATH resolution checks. `bash -n` exit 0; four embedded Python blocks parsed; parser regressions passed 16/16; the isolated sparse-file GPT fixture passed simulation, write, integrity, preservation, and usable-LBA checks.
* Unprivileged read-only checks passed for both separately queried model strings, disk type and parent, target p1–p3 mountpoint emptiness, root/EFI `findmnt` topology, mount-tree JSON parsing, and corrected name-only swap output. `swapon` reported only `/swap.img`.
* Actual `blkid` UUID reads for target p1–p3, `blockdev` geometry reads, `sfdisk --dump`, and `sgdisk --verify` were inaccessible without privilege. They returned permission errors; the unprivileged `sgdisk` output included invalid zero-capacity/GPT diagnostics and is not evidence about the target's GPT state. A read-only privileged diagnostic block is provided below. No `sudo`, script execution, physical partition write, historical plaintext access, or storage modification occurred during R4 preparation.

The script requires execution only from the root-owned `/usr/local/sbin/ent3-stor06-partition-creation.sh` copy with owner/group root and mode 0700, launched through a sanitized privileged Bash environment. Its strict parser accepts persistent device nodes ending in `-partN` and kernel nodes ending in `pN`, parses headers before partition rows, and rejects malformed, duplicate, missing, or unrecognized metadata. It checks the device identity/capacities, root and EFI exclusion, primary evidence storage, table integrity and checksums, encrypted image metadata and bounds, partition inactivity, UUIDs, absence of p4, exact p1–p3 baseline, and equality of a fresh binary GPT capture with the trusted backup. It verifies the complete simulated p4 row, then requests the exact approval phrase and repeats preflight before one write. Post-write checks compare all sfdisk fields for p1–p3, verify p4 type/name/start/size/unique GUID, check GPT integrity and original filesystem UUIDs, and compare kernel-visible partition metadata and geometry for all four partitions.

The actual embedded parser was extracted and executed against synthetic sfdisk fixtures: 16/16 positive/negative cases passed. Positive cases accepted persistent `-partN` baseline paths and kernel `pN` current paths, and validated pre- and post-write tables. Negative cases rejected altered p1 geometry/UUID/type/attributes, altered p3 name, altered p4 geometry/type/name, missing or duplicate headers, unexpected partitions, and duplicate, unrecognized, or malformed fields. Synthetic partition GUIDs, labels, and attributes are test inputs, not claims about the protected original baseline.

The actual `sgdisk` non-writing simulation was also tested against an isolated sparse regular-file GPT fixture, never a physical block device. It reported clean GPT integrity and the complete p4 row (`4 641605632 1715347455 512.0 GiB 8309 ENT3_BACKUP`); a binary GPT capture before and after simulation was byte-identical. In the same fixture only, a real p4 GPT write was followed by `sgdisk --verify` and the actual post-write parser: p1–p3 metadata remained identical, p4 geometry/type/name matched, and first/last usable LBAs remained 34 and 2000409230. No physical device was changed.

No automatic table restore, write retry, or reboot is performed. If the single write may have begun and any later check fails, the script returns nonzero and instructs the operator to stop and inspect the state without retrying or restoring. It creates only a protected temporary workspace under `/run`, which is removed before success is reported.

## Proposed protected R4 replacement procedure

This procedure has not been run. It verifies the current installed R3 digest and metadata, checks the existing R2 rollback copy without changing it, preserves R3 as a separate protected hard-link rollback copy, stages and verifies R4, then atomically renames the staged R4 file over the installed pathname. It refuses pre-existing staging or R3 rollback paths. All paths are under `/usr/local/sbin` on the same filesystem:

```bash
set -euo pipefail
SRC=/tmp/ent3-stor06-partition-creation.sh
DST=/usr/local/sbin/ent3-stor06-partition-creation.sh
STAGE=/usr/local/sbin/.ent3-stor06-r4-stage
STAGED="$STAGE/ent3-stor06-partition-creation.sh"
R2=/usr/local/sbin/ent3-stor06-partition-creation.R2.rollback.sh
R3=/usr/local/sbin/ent3-stor06-partition-creation.R3.rollback.sh
OLD=8e257ff3f3fa91d4a055e4448b680bed344a10d38a141fec95fe9c424404ff54
R2_SHA=380266ad3d042a9016d813b34c8ea034f3c3541938dc547fbce248cd3419d725
NEW=272d47a9d6e7780bef9b6cc285af1daad5f2e3014aa4417438a861d50c78b1b4

test -f "$SRC"
test ! -L "$SRC"
printf '%s  %s\n' "$NEW" "$SRC" | sha256sum --check

# Confirm existing R2 rollback is protected and unchanged; this block never alters it.
sudo /usr/bin/test -f "$R2"
sudo /usr/bin/test ! -L "$R2"
printf '%s  %s\n' "$R2_SHA" "$R2" | sudo /usr/bin/sha256sum --check
sudo /usr/bin/test "$(sudo /usr/bin/stat -c '%u:%g:%a' -- "$R2")" = 0:0:700

sudo /usr/bin/test -f "$DST"
sudo /usr/bin/test ! -L "$DST"
printf '%s  %s\n' "$OLD" "$DST" | sudo /usr/bin/sha256sum --check
sudo /usr/bin/test "$(sudo /usr/bin/stat -c '%u:%g:%a' -- "$DST")" = 0:0:700
sudo /usr/bin/test ! -e "$STAGE"
sudo /usr/bin/test ! -L "$STAGE"
sudo /usr/bin/test ! -e "$R3"
sudo /usr/bin/test ! -L "$R3"

sudo /usr/bin/mkdir -m 0700 -- "$STAGE"
sudo /usr/bin/install --owner=0 --group=0 --mode=0700 -- "$SRC" "$STAGED"
printf '%s  %s\n' "$NEW" "$STAGED" | sudo /usr/bin/sha256sum --check
sudo /bin/bash -n "$STAGED"
sudo /usr/bin/stat -c '%n %F %U:%G %a %s bytes' "$STAGED"

# Preserve installed R3 without overwriting any existing rollback path.
sudo /usr/bin/ln -T -- "$DST" "$R3"
printf '%s  %s\n' "$OLD" "$R3" | sudo /usr/bin/sha256sum --check
sudo /usr/bin/test "$(sudo /usr/bin/stat -c '%u:%g:%a' -- "$R3")" = 0:0:700

# Reconfirm installed R3 immediately before atomic same-filesystem replacement.
printf '%s  %s\n' "$OLD" "$DST" | sudo /usr/bin/sha256sum --check
sudo /usr/bin/test "$(sudo /usr/bin/stat -c '%u:%g:%a' -- "$DST")" = 0:0:700
sudo /usr/bin/mv -T -- "$STAGED" "$DST"
printf '%s  %s\n' "$NEW" "$DST" | sudo /usr/bin/sha256sum --check
sudo /usr/bin/test "$(sudo /usr/bin/stat -c '%u:%g:%a' -- "$DST")" = 0:0:700
sudo /usr/bin/stat -c '%n %F %U:%G %a %s bytes' "$DST"
sudo /usr/bin/rmdir -- "$STAGE"
```

If any check fails, stop and inspect. Preserve the existing R2 rollback copy and all partial R3/R4 staging state. Do not restore either rollback script without a separately reviewed procedure. This preparation does not authorize running the replacement commands.

## Read-only privileged diagnostics still required

Run this block only when separately authorized to inspect the physical-device state. Every listed operation reads device metadata; the block contains no partition-table write, backup, repair, simulation, or mutation command. The unprivileged `sgdisk --verify` result was permission-limited and must not be interpreted as a GPT finding.

```bash
sudo /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C \
  /bin/bash --noprofile --norc -c '
set -eu
/usr/bin/lsblk -dn -o MODEL -- /dev/nvme0n1
/usr/bin/lsblk -dn -o MODEL -- /dev/nvme1n1
/usr/bin/lsblk -dnro TYPE -- /dev/nvme0n1
/usr/bin/lsblk -dnro PKNAME -- /dev/nvme1n1p2
/usr/bin/lsblk -dnro PKNAME -- /dev/nvme1n1p1
/usr/bin/lsblk -nrpo MOUNTPOINTS -- /dev/nvme0n1p1
/usr/bin/lsblk -nrpo MOUNTPOINTS -- /dev/nvme0n1p2
/usr/bin/lsblk -nrpo MOUNTPOINTS -- /dev/nvme0n1p3
/usr/bin/findmnt -rn -T / -o SOURCE
/usr/bin/findmnt --noheadings --raw --mountpoint /boot/efi --output TARGET,SOURCE,FSTYPE
/usr/sbin/swapon --show=NAME --noheadings --raw
/usr/sbin/blkid -p -s UUID -o value -- /dev/nvme0n1p1
/usr/sbin/blkid -p -s UUID -o value -- /dev/nvme0n1p2
/usr/sbin/blkid -p -s UUID -o value -- /dev/nvme0n1p3
/usr/sbin/blockdev --getss /dev/nvme0n1
/usr/sbin/blockdev --getsize64 /dev/nvme0n1
/usr/sbin/blockdev --getsize64 /dev/nvme1n1
/usr/sbin/sfdisk --dump /dev/nvme0n1
/usr/sbin/sgdisk --verify /dev/nvme0n1
'
```

Compare the model, UUID, geometry, and GPT results with the approved inventory and trusted backups. Stop on any discrepancy; do not repair or write the partition table.

## Historical proposed execution and owner confirmation

The following invocation and confirmation phrase were prepared before execution. The owner now reports R4 execution and independent verification complete; this preparation did not rerun the command.

```bash
sudo /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C \
  /bin/bash --noprofile --norc /usr/local/sbin/ent3-stor06-partition-creation.sh
```

The script pauses only after its full initial read-only preflight and non-writing simulation. The exact owner phrase required to proceed is:

```text
CREATE STOR-06 PARTITION 4 ON EUI e8238fa6bf530001001b448b4ab98907
```

The approval covers only the GPT entry for partition 4. It does not cover formatting, LUKS initialization, filesystem creation, mount configuration, or service activation.

## Owner-reported privileged diagnostics and exact-layout fixture results

The owner reports privileged read-only diagnostics passed: both NVMe capacities, logical sector size, all three historical filesystem UUIDs, original GPT geometry and integrity, exact encrypted backup sizes, and both trusted GPT backup checksums matched. Reported physical GPT values are 2,000,409,264 total sectors, 512-byte sectors, first usable LBA 2048, last usable LBA 2,000,409,230, and 1,358,803,599 free sectors. These results were supplied by the owner; they were not re-read here.

Using the owner-supplied complete `sfdisk` baseline, an isolated sparse regular file reproduced the physical geometry: 1,024,209,543,168 bytes (2,000,409,264 sectors), 512-byte sectors, first usable LBA 2048, and last usable LBA 2,000,409,230. The owner-provided p1–p3 start, size, type, and UUID fields were used; no name or attrs fields were added. The fixture used the approved GPT disk identifier and fixture-only device paths.

R4 pre-write parser comparison passed against the p1–p3 baseline. The R4 `sgdisk --pretend` simulation passed GPT integrity and the full expected p4 row. A fixture-only p4 creation passed post-write GPT integrity and parser comparison: all original p1–p3 metadata remained equal; p4 start/size/type/name matched the approved design; first/last usable LBAs remained 2048/2,000,409,230. This is a regular-file fixture result only; no binary equivalence with the physical GPT backup is claimed. Before cleanup the sparse image had the expected apparent size and occupied 80 512-byte blocks. The temporary directory and image were removed successfully, and the path was confirmed absent.

## Failure handling and remaining limits

* Any identity, checksum, metadata, inactive-state, baseline, GPT, simulation, or prompt mismatch stops before the write.
* If `sgdisk` fails or any post-write/kernel-visible check fails, do not rerun the script, restore a GPT backup, or reboot. Preserve the current disk state and evidence; inspect the partition table through a separately reviewed recovery procedure.
* The supplied backup and restore checks are not independent restoration tests. Historical restoration remains untested.
* STOR-06 created only a partition entry. This operation did not format or encrypt the new partition.
* P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## STOR-07 handoff

STOR-06 is complete per owner-reported physical execution and verification evidence. LUKS2 initialization, passphrase custody, header backup, filesystem creation, mounting, and backup use remain separate approval gates. The preparation-only design and exact target preflight are in [report 26, STOR-07 LUKS2 Encryption Design](26_STOR_07_LUKS2_ENCRYPTION_DESIGN.md). No STOR-07 operation is authorized by STOR-06 completion.

## Scope and Git status

No `sudo`, script execution, physical storage write, format, encryption, mount, historical plaintext access, application source change, service/database action, SF3 access, Ollama invocation, commit, or push occurred during this documentation update or the sparse-file fixture tests. The owner separately reports the approved STOR-06 partition write and verification completed successfully. Untracked `lib` and `python3.12` are untouched. INF-A, PG-A, DB-A, DA-001, DA-002, DA-003, and T01-D12 remain unchanged.
