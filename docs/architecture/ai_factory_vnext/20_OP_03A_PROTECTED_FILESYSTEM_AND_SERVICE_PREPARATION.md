# ENT3 OP-03A-R1 — Protected Filesystem and Service Configuration Reconciliation

Status: read-only host inspection and deployment preparation completed 2026-12-06. No identities,
memberships, paths, credentials, keys, services, database state, or runtime were changed. This record
reconciles the committed service entry points with the accepted R1/R2/B1 package and OP-02A identity
allocations. It does not authorize privileged provisioning.

## 1. Verified host identity registry

Read-only `getent`, `id`, and `getent group` results:

| Account | UID | Primary group / GID | GECOS | Home field | Shell | Permanent supplementary groups |
|---|---:|---|---|---|---|---|
| `ent3-anchor` | 995 | `ent3-anchor` / 982 | empty | `/var/lib/ent3/recovery-anchor` | `/usr/sbin/nologin` | none |
| `ent3-recovery` | 994 | `ent3-recovery` / 981 | empty | `/var/lib/ent3/recovery` | `/usr/sbin/nologin` | none |
| `ent3-backup` | 993 | `ent3-backup` / 980 | empty | `/var/lib/ent3/backup` | `/usr/sbin/nologin` | none |
| `ent3-backup-authority` | 992 | `ent3-backup-authority` / 979 | empty | `/var/lib/ent3/backup-authority` | `/usr/sbin/nologin` | none |
| `user` (owner) | 1000 | `user` / 1000 | `user` | `/home/user` | `/bin/bash` | `adm`, `cdrom`, `sudo`, `dip`, `plugdev`, `users`, `lpadmin`, `docker`, `ollama`, `ent3-recovery-client` |

| Group | GID | NSS members |
|---|---:|---|
| `ent3-anchor` | 982 | none |
| `ent3-recovery` | 981 | none |
| `ent3-backup` | 980 | none |
| `ent3-backup-authority` | 979 | none |
| `ent3-anchor-socket` | 978 | none |
| `ent3-recovery-client` | 977 | `user` |
| `ent3-backup-authority-socket` | 976 | none |

The four service home *fields* are present in NSS; their corresponding directories do not exist.
The three socket groups are distinct from credential-reading primary groups. systemd supplementary
groups remain process-only and are not permanent NSS account memberships. No account or membership
was modified. Owner memberships are preserved as found.

## 2. Authoritative filesystem matrix

This matrix is the OP-03A deployment target reconciled from the committed implementation and accepted
R1/R2/B1 and OP-02A package. `root` means UID/GID 0. Modes are octal. “Reader/writer” describes the
intended process access after installation, not current host access. Parent traversal is required at
each component; private directory execute permission grants traversal only to that directory’s
authorized owner/group. Runtime socket access groups confer transport access only; SO_PEERCRED UID and
the operation-specific authorization remain required.

| Exact path | Purpose | Owner:group; mode | Authorized readers | Authorized writers | Required parent traversal | Creator; lifecycle |
|---|---|---|---|---|---|---|
| `/etc/ent3/` | Common protected config parent | `root:root` 0755 | root; all may traverse | root | `/`, `/etc` | Owner creates in directory phase; persistent |
| `/etc/ent3/recovery-anchor/` | Reserved protected config directory; current anchor uses unit arguments and installs no file here | `root:ent3-anchor` 0750 | root, anchor may traverse | root | `/etc/ent3` | Owner creates directory; persistent |
| `/etc/ent3/recovery/` | Recovery daemon config and public pins | `root:ent3-recovery` 0750 | root, recovery | root | `/etc/ent3` | Owner creates; persistent |
| `/etc/ent3/recovery/service.toml` | Strict recovery daemon config | `root:ent3-recovery` 0640 | root, recovery | root | recovery config dir | Separate config install; persistent |
| `/etc/ent3/recovery/recovery-ed25519-private.pem` | Recovery-state signing key | `ent3-recovery:ent3-recovery` 0400 | recovery only | controlled key import/rotation only | recovery config dir | Separate approved key ceremony; persistent; placeholder until provisioned |
| `/etc/ent3/recovery/recovery-ed25519-public.pem` | Pinned recovery public key | `root:ent3-recovery` 0440 | root, recovery | root | recovery config dir | Separate public-key install; persistent |
| `/etc/ent3/recovery/owner-ed25519-public.pem` | Pinned owner authorization verification key | `root:ent3-recovery` 0440 | root, recovery | root | recovery config dir | Separate public-key install; persistent |
| `/etc/ent3/recovery/db-password` | Recovery DB credential | `ent3-recovery:ent3-recovery` 0400 | recovery only | controlled secret delivery/rotation only | recovery config dir | Separate secret install; persistent; placeholder until provisioned |
| `/var/lib/ent3/` | Common service-state parent | `root:root` 0755 | all may traverse | root | `/`, `/var`, `/var/lib` | Owner creates in directory phase; persistent |
| `/var/lib/ent3/recovery-anchor/` | Anchor service state parent | `ent3-anchor:ent3-anchor` 0700 | anchor | anchor | `/var/lib/ent3` | Owner creates; persistent |
| `/var/lib/ent3/recovery-anchor/ledger/` | Append-only generation ledger | `ent3-anchor:ent3-anchor` 0700 | anchor only | anchor daemon only, append via exclusive immutable records | anchor state dir | Owner creates empty; anchor creates records; persistent, excluded from DB backups |
| `/var/lib/ent3/recovery-anchor/ledger/<20-digit-generation>.json` | Immutable generation record | `ent3-anchor:ent3-anchor` 0600 | anchor only | anchor creates new files only | ledger dir | Anchor daemon; persistent, never replace/delete |
| `/var/lib/ent3/recovery/` | Recovery signed state and owner replay-state parent | `ent3-recovery:ent3-recovery` 0700 | recovery only | recovery | `/var/lib/ent3` | Owner creates; persistent |
| `/var/lib/ent3/recovery/state.json` | Current signed recovery state/cache | `ent3-recovery:ent3-recovery` 0600 | recovery only | recovery | recovery state dir | Recovery daemon; persistent, nonauthoritative relative to anchor |
| `/var/lib/ent3/recovery/owner-authorizations/` | Single-use owner authorization replay ledger | `ent3-recovery:ent3-recovery` 0700 | recovery only | recovery | recovery state dir | Owner creates empty; recovery daemon adds markers; persistent |
| `/var/lib/ent3/backup/` | Backup identity home/state boundary | `ent3-backup:ent3-backup` 0700 | backup only | backup | `/var/lib/ent3` | Owner creates; persistent; helper does not use `$HOME` |
| `/var/lib/ent3/backup/tmp/` | Earlier B1 scratch proposal | **Not in active creation target** | none assigned | none | — | Current helper stages under backup destination; do not create unless later code/config requires it |
| `/var/lib/ent3/backup-authority/` | Signer identity state boundary | `ent3-backup-authority:ent3-backup-authority` 0700 | signer only | signer | `/var/lib/ent3` | Owner creates; persistent; current signer has no file-backed state |
| `/var/log/ent3/` | Common log parent | `root:root` 0755 | all may traverse | root | `/var/log` | Owner creates in directory phase; persistent |
| `/var/log/ent3/recovery/` | Recovery local operational logs if file logging is enabled | `root:ent3-recovery` 0750 | root, recovery | **No service writer under this mode** | `/var/log/ent3` | Owner creates; persistent; current unit uses journal, so do not add as a writable path without a reviewed logging change |
| `/etc/ent3/backup/` | Backup config and read-only public material | `root:ent3-backup` 0750 | root, backup | root | `/etc/ent3` | Owner creates; persistent |
| `/etc/ent3/backup/backup.toml` | Strict manual backup config | `root:ent3-backup` 0640 | root, backup | root | backup config dir | Separate config install; persistent |
| `/etc/ent3/backup/pgpass` | Backup database passfile | `ent3-backup:ent3-backup` 0400 | backup only | controlled secret delivery/rotation only | backup config dir | Separate secret install; persistent; never place secret in TOML |
| `/etc/ent3/backup/age-recipient.txt` | Public age encryption recipient | `root:root` 0444 | all | root | backup config dir | Separate public config install; persistent |
| `/etc/ent3/backup/manifest-ed25519-public.pem` | Pinned signer verification key | `root:ent3-backup` 0440 | root, backup | root | backup config dir | Separate public-key install; persistent |
| `/etc/ent3/backup-authority/` | Signer config and signing-key parent | `root:ent3-backup-authority` 0750 | root, signer | root | `/etc/ent3` | Owner creates; persistent |
| `/etc/ent3/backup-authority/service.toml` | Signer socket/UID/GID/key-path config | `root:ent3-backup-authority` 0640 | root, signer | root | signer config dir | Separate config install; persistent |
| `/etc/ent3/backup-authority/manifest-ed25519-private.pem` | Manifest signing key | `ent3-backup-authority:ent3-backup-authority` 0400 | signer only | controlled key import/rotation only | signer config dir | Separate approved key ceremony; persistent; placeholder until provisioned |
| `/srv/ent3-backups/` | Backup destination parent | `root:root` 0755 | all may traverse | root | `/`, `/srv` | Owner creates in directory phase; persistent; mount suitability unresolved |
| `/srv/ent3-backups/postgres/` | Encrypted published backup sets and private same-filesystem staging | `ent3-backup:ent3-backup` 0700 | backup only; owner/root for operations | backup | `/srv/ent3-backups` | Owner creates; helper creates/deletes only its own job staging; persistent destination |
| `/srv/ent3-backups/postgres/<backup-id>/` | One atomically published completed backup set | `ent3-backup:ent3-backup` 0700 | backup only; owner/root for operations | backup helper | backup destination | Backup helper publishes by directory rename; persistent until approved retention removes it |
| `/srv/ent3-backups/postgres/<backup-id>/<artifact>` | Encrypted dump/manifest plus detached signature, checksums and set index metadata | `ent3-backup:ent3-backup` 0600 | backup only; owner/root for operations | backup helper | published set directory | Backup helper; persistent under approved retention; dump plaintext is never written here |
| `/run/ent3-anchor/` | Anchor Unix socket parent | `ent3-anchor:ent3-anchor-socket` 0710 | anchor and processes in anchor-socket for traversal | anchor service | `/run` | systemd `RuntimeDirectory` creates primary-owned mode 0750; anchor daemon changes its group/mode before binding; runtime, recreated each start |
| `/run/ent3-anchor/anchor.sock` | Anchor protocol socket | `ent3-anchor:ent3-anchor-socket` 0660 | anchor and recovery transport group; anchor separately checks UID 994 | anchor service creates/removes socket inode | anchor runtime dir | Anchor daemon; runtime |
| `/run/ent3-recovery/` | Recovery Unix socket parent | `ent3-recovery:ent3-recovery-client` 0710 | recovery and `ent3-recovery-client` for traversal | recovery service | `/run` | systemd `RuntimeDirectory` creates primary-owned mode 0750; recovery daemon changes its group/mode before binding; runtime, recreated each start |
| `/run/ent3-recovery/authority.sock` | Recovery request/transition socket | `ent3-recovery:ent3-recovery-client` 0660 | recovery and recovery-client transport; daemon maps UID 1000 to owner actor | recovery service creates/removes socket inode | recovery runtime dir | Recovery daemon; runtime |
| `/run/ent3-backup-authority/` | Manifest signer socket parent | `ent3-backup-authority:ent3-backup-authority-socket` 0710 | signer and backup-authority-socket for traversal | signer service | `/run` | systemd `RuntimeDirectory` creates primary-owned mode 0750; signer identity's checked `ExecStartPre` changes group/mode before daemon launch; runtime, recreated each start |
| `/run/ent3-backup-authority/manifest.sock` | Manifest signer socket | `ent3-backup-authority:ent3-backup-authority-socket` 0660 | signer and backup transport group; signer separately checks UID 993 | signer service creates/removes socket inode | signer runtime dir | Signer daemon; runtime |
| `/opt/ent3/` | Root-controlled deployment prefix | `root:root` 0755 | all may traverse/read | root-controlled installer only | `/`, `/opt` | Owner creates in directory phase; persistent |
| `/opt/ent3/venv/` and `/opt/ent3/venv/bin/` | Python runtime and command directory | `root:root` 0755 | service-specific runtime/config readers | root-controlled deployment only | `/opt/ent3` | Separate executable installation from reviewed artifact; persistent/versioned |
| `/opt/ent3/venv/bin/ent3-generation-anchor` | Anchor service executable | `root:root` 0755 | anchor | root-controlled deployment only | `/opt/ent3/venv/bin` | Separate executable installation |
| `/opt/ent3/venv/bin/ent3-recovery-authority` | Recovery service executable | `root:root` 0755 | recovery | root-controlled deployment only | `/opt/ent3/venv/bin` | Separate executable installation |
| `/opt/ent3/venv/bin/ent3-recovery-admin` | Interactive owner authorization CLI | `root:root` 0755 | owner at invocation | root-controlled deployment only | `/opt/ent3/venv/bin` | Separate executable installation; never a service |
| `/opt/ent3/venv/bin/ent3-backup` | Manual backup helper | `root:root` 0755 | backup at invocation | root-controlled deployment only | `/opt/ent3/venv/bin` | Separate executable installation; no schedule |
| `/opt/ent3/venv/bin/ent3-backup-authority` | Manifest signer service executable | `root:root` 0755 | signer | root-controlled deployment only | `/opt/ent3/venv/bin` | Separate executable installation |
| `/etc/systemd/system/ent3-generation-anchor.service` | Anchor unit | `root:root` 0644 | systemd/root | root-controlled unit installer only | `/etc/systemd/system` | Separate unit installation; persistent; not done in OP-03A |
| `/etc/systemd/system/ent3-recovery.service` | Recovery unit | `root:root` 0644 | systemd/root | root-controlled unit installer only | `/etc/systemd/system` | Separate unit installation; persistent; not done in OP-03A |
| `/etc/systemd/system/ent3-backup-authority.service` | Signer unit | `root:root` 0644 | systemd/root | root-controlled unit installer only | `/etc/systemd/system` | Separate unit installation; persistent; not done in OP-03A |
| `/home/user/.config/ent3/recovery/admin.toml` | Owner CLI socket/key selection | `user:user` 0600 | UID 1000 only | owner | `/home/user`, `.config`, `ent3`, `recovery` | Proposed owner-local config path; not created in OP-03A; persistent |
| `/home/user/.config/ent3/recovery/owner-ed25519-private.pem` | Owner authorization signing key | `user:user` 0600 | UID 1000 only | owner key ceremony only | owner-local recovery dir | Proposed path, custody location needs owner confirmation; separate key ceremony; persistent |

`/var/lib/ent3/backup/tmp` is intentionally excluded from active creation: the committed helper uses
`tempfile.mkdtemp(..., dir=backup_root)` so each staging set is created under
`/srv/ent3-backups/postgres` and atomically published on that filesystem. `/var/lib/ent3/backup` is
retained for the allocated service home boundary but is not the helper's staging area.

### Matrix categories

* **Persistent service state:** `/var/lib/ent3/{recovery-anchor/ledger,recovery,recovery/owner-authorizations,backup,backup-authority}` and `/var/log/ent3/recovery`.
* **Runtime socket paths:** `/run/ent3-anchor`, `/run/ent3-recovery`, `/run/ent3-backup-authority` and their sockets. systemd owns create/remove lifecycle; anchor/recovery daemons and the signer's checked `ExecStartPre` apply separate socket-group traversal before listening.
* **Protected executable installation:** `/opt/ent3/venv` and its five root-owned console scripts.
* **Configuration files:** `/etc/ent3/{recovery,backup,backup-authority}` contain root-installed TOML; `/etc/ent3/recovery-anchor` is reserved but the anchor currently receives its configuration as unit arguments. Public pins are distinct from secrets.
* **Credentials and private keys:** recovery key/DB password and signer private key are service-owned 0400; backup passfile is backup-owned 0400; owner private key is user-owned 0600 at the proposed owner-local path. Key/credential installation remains a separate approved operation.
* **Backup destination:** `/srv/ent3-backups/postgres` is a private persistent directory on the same root filesystem as PostgreSQL data and Git, with encrypted dump/manifest payloads and unencrypted integrity/index metadata protected by mode 0600 and the parent mode 0700.

## 3. Read-only filesystem and utility inspection

Checked with `stat`, `test -e`, `test -L`, `findmnt -T`, `namei -l`, `df -h`, and `df -i`; no file
contents, credentials, keys, or hidden key metadata were read.

| Path(s) checked | Result |
|---|---|
| `/etc/ent3` and proposed children | Absent; `/etc` is root:root 0755 on `/` (`/dev/nvme1n1p2`, ext4, rw). |
| `/var/lib/ent3`, `/var/log/ent3` and service children | Absent; `/var/lib` root:root 0755 and `/var/log` root:syslog 0775, both on `/`. |
| `/srv/ent3-backups` and `/srv/ent3-backups/postgres` | Both absent. `/srv` is root:root 0755 on `/`; destination currently has no dedicated mount and would be on `/` if created without a mount change. |
| `/mnt/ent3-keyvault` | Absent; `/mnt` root:root 0755 on `/`. Encrypted removable media is not selected/mounted. |
| `/opt/ent3` | Absent; `/opt` root:root 0755 on `/`. |
| Owner proposal `/home/user/.config/ent3/recovery/*` | Recovery subdirectory and proposed files absent. Existing `.config` is `user:user` 0700; existing `/home/user/.config/ent3` is `user:user` 0755. |
| `/run/ent3-anchor`, `/run/ent3-recovery`, `/run/ent3-backup-authority` | Absent; `/run` is tmpfs, 6.3 GiB total, about 6.3 GiB free at inspection. |
| PostgreSQL 18 tools and age | All four requested executable files exist as regular `root:root` 0755 files on `/`: `/usr/lib/postgresql/18/bin/pg_dump`, `pg_restore`, `psql`; `/usr/bin/age`. This verifies path presence only, not versions, package provenance, or runtime preflight. |

At inspection, `/` was 3.7 TiB total, 985 GiB used, 2.6 TiB free (28%); inode use was 7%. A later
OP-03A-R1 read-only check measured 2,768,460,345,344 bytes available. These are snapshots, not
capacity reservations. `docker volume inspect ent3_ent3_pgdata` reports the PostgreSQL data volume at
`/home/user/.local/share/docker/volumes/ent3_ent3_pgdata/_data`; both that path and the proposed
`/srv/ent3-backups/postgres` resolve to `/dev/nvme1n1p2`, ext4 mounted at `/`. The candidate is a
separate directory outside the data-volume path and outside Git root `/home/user/projects/ent3`, but
shares the same filesystem, physical NVMe device, and host failure domain. `lsblk` shows a plain ext4
partition directly on `nvme1n1`; no on-host LUKS/device-mapper encryption layer was visible. Age
encryption protects the backup artifact contents at rest when created; it does not make the filesystem
or host encrypted. Conditional development use is acceptable only for the initial encrypted backup
and isolated restoration drill, with the owner acknowledging the same-disk risk and verifying
capacity before each operation. This is not protection against disk, host, or site loss. A future
independent backup target is required for disaster recovery.

## 4. Protected executable deployment proposal

Use `/opt/ent3/venv` as the sole permanent Python runtime and install prefix. Build/install only from a
reviewed immutable source revision or a separately verified artifact; install the venv, package,
interpreter links, and five `pyproject.toml` entry points as root-owned, service-non-writable files.
Do not point a permanent unit at `/home/user/projects/ent3`, an editable install, a user venv, or a
mutable source tree. Configure the permanent units to call:

* `/opt/ent3/venv/bin/ent3-generation-anchor`
* `/opt/ent3/venv/bin/ent3-recovery-authority`
* `/opt/ent3/venv/bin/ent3-backup-authority`

`ent3-recovery-admin` remains an interactive owner CLI, not a service. `ent3-backup` remains an
owner-invoked helper; no recurring backup unit or schedule is authorized by this task. Install the
PostgreSQL/age host tools separately from Python package installation and verify provenance/version
before use. The four approved tool paths are fixed in the template below.

The R1/B1 unit proposals have been reconciled to `/opt/ent3/venv/bin`. This is a path proposal only;
the target does not exist until the later separately approved artifact installation.

### Reproducible artifact and installation procedure (prepared only)

The repository has a tracked `uv.lock` with Python `==3.12.*`, exact package versions, registry URLs,
and SHA-256 hashes for resolved distributions. `pyproject.toml` pins the build backend and requires
uv `0.12.0`. OP-03C-A executed the unprivileged preparation and disposable install described in
`21_OP_03C_A_ARTIFACT_PREPARATION_REPORT.md`. Permanent installation remains a separate approved step:

1. Select an owner-reviewed signed release tag and immutable Git commit; require a clean source tree.
   Record the tag verification, commit ID, `uv.lock` SHA-256, Python/uv versions, and build-environment
   image or package provenance. Do not build from an arbitrary working tree.
2. In an isolated, unprivileged builder using Python 3.12 and uv 0.12.0, export runtime requirements
   from the locked source with `uv export --locked --no-dev --no-emit-project`, then fetch only binary
   distributions with pip `--require-hashes`. Build requirements must also be exact and hash-checked;
   retain both wheelhouses, the wheel, source commit, lockfile, build logs, and provenance record in
   one versioned release bundle. Build dependencies are part of provenance.
3. Compute the wheel SHA-256 in the builder and have the owner approve that exact digest with the
   release record. Transfer the wheel and lockfile through the approved artifact channel. On the
   host, check the wheel digest against that separately authenticated release record before install:

   ```sh
   rtk proxy sha256sum --check --strict /APPROVED_RELEASE/ent3-<version>-py3-none-any.whl.sha256
   ```

   The checksum file itself must arrive through an authenticated channel; a checksum beside an
   untrusted wheel is not provenance.
4. Transfer only an immutable, root-controlled deployment bundle containing the verified wheel,
   hash-locked runtime requirements, and wheelhouse to a protected staging location outside the
   project checkout. Create `/opt/ent3/venv` with `/usr/bin/python3.12`; install dependencies with
   that venv's explicit Python and `pip install --no-index --find-links ... --require-hashes -r
   runtime-requirements.txt`, then install the application wheel offline with `--no-deps`. Do not run
   a setup script from the bundle as root. Do not use editable mode, Conda, `PYTHONPATH`, imports
   from the writable checkout, or a project-directory working directory for a permanent service.
5. Keep `/opt/ent3`, the venv, interpreter, site-packages, console scripts, and parent directories
   owned by root and not writable by any service UID/GID. Record installed file hashes and package
   versions. Verify all five entry points resolve under `/opt/ent3/venv/bin`; verify service UIDs
   cannot write to the venv and that no `sys.path`/environment entry points into the project checkout.
6. Only after artifact and executable review may unit files be separately staged/verified/installed.
   This task does not build, transfer, install, or activate the release artifact.

Prepared deployment command shape, to be run only after owner approval of the artifact inventory and
authenticated wheel digest, in a separately authorized installation window. Stage the complete bundle
as root-owned and non-writable before these commands; the commands invoke only the system Python/pip
and do not execute bundle scripts:

```sh
rtk proxy sudo test "$(stat -c '%U:%G:%a' /var/cache/ent3/releases/RELEASE)" = root:root:755
rtk proxy sudo find /var/cache/ent3/releases/RELEASE -xdev ! -user root -print
rtk proxy sudo find /var/cache/ent3/releases/RELEASE -xdev -perm /022 -print
rtk proxy sudo sha256sum --check --strict /var/cache/ent3/releases/RELEASE/approved-SHA256SUMS
rtk proxy sudo /usr/bin/python3.12 -m venv /opt/ent3/venv
rtk proxy sudo /opt/ent3/venv/bin/python -m pip install --no-index \
  --find-links /var/cache/ent3/releases/RELEASE/wheelhouse \
  --require-hashes -r /var/cache/ent3/releases/RELEASE/runtime-requirements.txt
rtk proxy sudo /opt/ent3/venv/bin/python -m pip install --no-index --no-deps \
  /var/cache/ent3/releases/RELEASE/ent3-0.1.0-py3-none-any.whl
rtk proxy sudo /opt/ent3/venv/bin/python -m pip check
rtk proxy sudo /opt/ent3/venv/bin/python -I -c 'import ent3; print(ent3.__file__)'
rtk proxy sudo find /opt/ent3/venv -xdev -perm /022 -print
rtk proxy sudo find /opt/ent3/venv -xdev ! -user root -print
rtk proxy sudo test -x /opt/ent3/venv/bin/ent3-generation-anchor
rtk proxy sudo test -x /opt/ent3/venv/bin/ent3-recovery-authority
rtk proxy sudo test -x /opt/ent3/venv/bin/ent3-recovery-admin
rtk proxy sudo test -x /opt/ent3/venv/bin/ent3-backup
rtk proxy sudo test -x /opt/ent3/venv/bin/ent3-backup-authority
```

The staging and installed-tree `find` commands must print no paths; run service-identity write
probes for each daemon before activation. Verify the import path is under `/opt/ent3/venv` and not the
project checkout, and verify all five entry points resolve under the venv. Any digest mismatch or
nonempty ownership/mode check blocks installation.

## 5. systemd compatibility assessment

Committed entry points in `pyproject.toml` match the three daemons and two manual commands above.
The service code supports the proposed Linux Unix sockets, SO_PEERCRED checks, explicit numeric UIDs
and GIDs, absolute paths, `ProtectSystem=strict`, `ProtectHome=yes`, `NoNewPrivileges=yes`,
`PrivateTmp=yes`, and narrow writable state/socket paths. Suggested service process identities and
supplementary groups are:

| Unit | User:Group | SupplementaryGroups | Dependencies and writable paths |
|---|---|---|---|
| `ent3-generation-anchor.service` | `ent3-anchor:ent3-anchor` | `ent3-anchor-socket` (GID 978) | Runs first; writes ledger and `/run/ent3-anchor`; AF_UNIX only; allows peer UID 994. |
| `ent3-recovery.service` | `ent3-recovery:ent3-recovery` | `ent3-anchor-socket` (978), `ent3-recovery-client` (977) | `Requires=`/`After=ent3-generation-anchor.service`; writes recovery state/replay ledger and `/run/ent3-recovery`; AF_UNIX plus loopback IP for PostgreSQL; owner transition peer UID 1000. |
| `ent3-backup-authority.service` | `ent3-backup-authority:ent3-backup-authority` | `ent3-backup-authority-socket` (976) | Writes only its runtime socket; AF_UNIX only; allows backup peer UID 993. |

The host runs systemd 255.4. `RuntimeDirectoryGroup` is not a recognized Service key and is removed
from the corrected unit templates. `RuntimeDirectoryMode=0750` lets systemd create each directory
owned by the unit's primary user/group. Anchor and recovery then use their supplementary socket-group
membership to set the parent group/mode to GID 978/977 and 0710 before binding. The signer does not
change its parent group in code; the corrected unit uses `ExecStartPre` under the signer identity to
change the RuntimeDirectory to group 976/mode 0710 before the daemon starts. The signer creates its
socket as group 976/mode 0660 before calling `listen()`. A failed pre-start permission change blocks
the daemon from starting.

Root-controlled `tmpfiles.d` was evaluated and is not selected. A `d` rule could pre-create the
directories with socket-group ownership, but combining it with `RuntimeDirectory=` would let
systemd reset owner/group/mode during service startup; omitting `RuntimeDirectory=` would weaken
service-scoped cleanup. Anchor and recovery adjust their runtime directory before binding; the signer
uses a narrow `ExecStartPre` adjustment before binding. Do not add a competing tmpfiles rule.

Use `ReadWritePaths=/var/lib/ent3/recovery-anchor /run/ent3-anchor` for anchor and
`ReadWritePaths=/var/lib/ent3/recovery /run/ent3-recovery` for recovery. Do not grant the recovery
unit write access to `/var/log/ent3/recovery` while that directory is root:recovery 0750; its group
has no write bit. The current service can log to journald. The signer needs only
`ReadWritePaths=/run/ent3-backup-authority`; the current signer does not persist data in
`/var/lib/ent3/backup-authority`, so omit that path unless a later implementation uses it.

Recovery must start after the anchor socket exists. A `network-online.target` dependency does not
prove that PostgreSQL is accepting connections. PostgreSQL is currently managed outside these three
system units; systemd cannot establish its actual readiness/dependency until that runtime boundary is
separately approved and reviewed. Keep recovery fail-closed and verify DB readiness without exposing
credentials before enabling it. `ProtectHome=yes` is compatible with `/opt/ent3`; owner CLI and key
remain outside the service unit.

OP-03D-A records the accepted installation evidence and corrected unit copies. On systemd 255.4,
`systemd-analyze verify` returned 0 with no diagnostics after the accepted executable installation.
This is static verification, not runtime readiness or isolation proof. No unit was installed, loaded,
enabled, or started.

## 6. Operational configuration templates

Replace every angle-bracket placeholder from an approved source before installation. Placeholders are
deliberately non-operational; no credential or cryptographic material was created. IDs below are the
verified host allocations.

The anchor has no configuration file. Its installed unit supplies the ledger/socket paths,
owner-approved authority ID, allowed recovery UID 994, and socket GID 978 as CLI arguments.

### Recovery daemon (`/etc/ent3/recovery/service.toml`)

```toml
authority_id = "<owner-approved-authority-id>"
recovery_key_id = "<recovery-public-key-id>"
recovery_private_key_file = "/etc/ent3/recovery/recovery-ed25519-private.pem"
state_file = "/var/lib/ent3/recovery/state.json"
owner_default_key_id = "<owner-public-key-id>"
owner_public_key_files = { "<owner-public-key-id>" = "/etc/ent3/recovery/owner-ed25519-public.pem" }
owner_authorization_ledger = "/var/lib/ent3/recovery/owner-authorizations"
anchor_socket = "/run/ent3-anchor/anchor.sock"
authority_socket = "/run/ent3-recovery/authority.sock"
socket_gid = 977
validation_uids = [<approved-validation-peer-uid>]
transition_peers = [{ uid = 1000, actor_id = "<owner-approved-actor-id>" }]

[database]
host = "127.0.0.1"
port = 55432
database = "<approved-recovery-database>"
username = "ent3_recovery_service"
password_file = "/etc/ent3/recovery/db-password"
connect_timeout = 5
```

The validation UID and actor/authority/key IDs remain unset by design. UID 1000 must appear only in
`transition_peers`, not `validation_uids`. Database port/name must match a separately approved
database endpoint.

### Owner CLI (`/home/user/.config/ent3/recovery/admin.toml`)

```toml
socket_path = "/run/ent3-recovery/authority.sock"
key_id = "<owner-public-key-id>"
private_key_file = "/home/user/.config/ent3/recovery/owner-ed25519-private.pem"
```

The key custody/path is proposed only. The key must be owner-owned mode 0600, and the CLI config
owner-owned mode 0600. Neither is placed in the project or readable by a service account.

### Backup signer (`/etc/ent3/backup-authority/service.toml`)

```toml
socket_path = "/run/ent3-backup-authority/manifest.sock"
private_key_file = "/etc/ent3/backup-authority/manifest-ed25519-private.pem"
authorized_uid = 993
socket_gid = 976
```

### Backup helper (`/etc/ent3/backup/backup.toml`)

```toml
approved_host = "127.0.0.1"
approved_port = 55432
approved_database = "<approved-backup-database>"
backup_root = "/srv/ent3-backups/postgres"
age_recipient_file = "/etc/ent3/backup/age-recipient.txt"
signer_socket = "/run/ent3-backup-authority/manifest.sock"
manifest_public_key_file = "/etc/ent3/backup/manifest-ed25519-public.pem"
expected_signer_key_id = "<64-lowercase-hex-signer-key-id>"
pg_dump_binary = "/usr/lib/postgresql/18/bin/pg_dump"
pg_restore_binary = "/usr/lib/postgresql/18/bin/pg_restore"
psql_binary = "/usr/lib/postgresql/18/bin/psql"
age_binary = "/usr/bin/age"
require_quiescent = true

[target]
host = "127.0.0.1"
port = 55432
database = "<approved-backup-database>"
username = "ent3_backup"
password_file = "$PGPASSFILE"
```

The application substitutes the approved database name and signer key fingerprint only after they
are established. `PGPASSFILE` must be supplied through the separately protected owner-approved
credential mechanism; do not embed a password in TOML, unit text, command arguments, or Git.

## 7. Exact owner-executed directory creation commands (prepared, not executed)

Run only in a separately authorized provisioning window after reviewing this record. The first block is a
non-destructive all-target conflict check: it exits before creation if any target exists, is a
symlink, or cannot be inspected. Existing paths are never adopted or modified by these commands.
Re-run `namei -l` and `findmnt -T` for every prefix immediately before the check. If anything differs
from this inspection, stop for review. These commands create directories only; they do not install
configuration, executables, keys, credentials, unit files, or state files. `/run` directories are
created by systemd at service start and are not created here.

```sh
rtk proxy sudo bash -eu <<'SH'
set -o pipefail
paths=(
  /etc/ent3 /etc/ent3/recovery-anchor /etc/ent3/recovery /etc/ent3/backup /etc/ent3/backup-authority
  /var/lib/ent3 /var/lib/ent3/recovery-anchor /var/lib/ent3/recovery-anchor/ledger
  /var/lib/ent3/recovery /var/lib/ent3/recovery/owner-authorizations
  /var/lib/ent3/backup /var/lib/ent3/backup-authority
  /var/log/ent3 /var/log/ent3/recovery
  /srv/ent3-backups /srv/ent3-backups/postgres
  /opt/ent3
)
for path in "${paths[@]}"; do
  if [[ -e "$path" || -L "$path" ]]; then
    printf 'STOP: target exists; inspect without changing it: %s\n' "$path" >&2
    exit 1
  fi
done
for parent in /etc /var /var/lib /var/log /srv /opt; do
  [[ -d "$parent" && ! -L "$parent" ]] || {
    printf 'STOP: parent missing or symlinked; inspect: %s\n' "$parent" >&2
    exit 1
  }
done
SH
```

Only after that check passes and the owner accepts the same-disk backup limitation, create parent and
protected leaves explicitly. `mkdir` fails if a target has appeared since the preflight; the helper
checks each target and parent again. `chown` applies only to the single directory created by the
preceding successful `mkdir`. No recursive ownership/mode changes or `install -d` on existing paths
are used. Stop immediately on any failed command; do not continue a partially completed block.

```sh
rtk proxy bash -eu <<'SH'
set -o pipefail
create_dir() {
  path=$1 owner=$2 group=$3 mode=$4
  if [[ -e "$path" || -L "$path" ]]; then
    printf 'STOP: target exists; refusing to alter it: %s\n' "$path" >&2
    exit 1
  fi
  parent=${path%/*}
  [[ -d "$parent" && ! -L "$parent" ]] || {
    printf 'STOP: parent missing or symlinked: %s\n' "$parent" >&2
    exit 1
  }
  rtk proxy sudo mkdir -m "$mode" -- "$path"
  rtk proxy sudo chown "$owner:$group" -- "$path"
}

create_dir /etc/ent3 root root 0755
create_dir /var/lib/ent3 root root 0755
create_dir /var/log/ent3 root root 0755
create_dir /srv/ent3-backups root root 0755
create_dir /opt/ent3 root root 0755

create_dir /etc/ent3/recovery-anchor root ent3-anchor 0750
create_dir /etc/ent3/recovery root ent3-recovery 0750
create_dir /etc/ent3/backup root ent3-backup 0750
create_dir /etc/ent3/backup-authority root ent3-backup-authority 0750

create_dir /var/lib/ent3/recovery-anchor ent3-anchor ent3-anchor 0700
create_dir /var/lib/ent3/recovery-anchor/ledger ent3-anchor ent3-anchor 0700
create_dir /var/lib/ent3/recovery ent3-recovery ent3-recovery 0700
create_dir /var/lib/ent3/recovery/owner-authorizations ent3-recovery ent3-recovery 0700
create_dir /var/lib/ent3/backup ent3-backup ent3-backup 0700
create_dir /var/lib/ent3/backup-authority ent3-backup-authority ent3-backup-authority 0700
create_dir /var/log/ent3/recovery root ent3-recovery 0750
create_dir /srv/ent3-backups/postgres ent3-backup ent3-backup 0700
SH
```

The proposed development destination is conditionally accepted on the existing root filesystem for
the initial encrypted backup and isolated restoration drill. Before executing this block, the owner
must acknowledge the same-NVMe/same-host failure domain, set a free-space/inode reserve, and verify
the destination remains outside the PostgreSQL volume and Git root. This does not provide
disk/host-loss recovery. The owner-local `admin.toml` and key directory are not included because
owner key custody/path remains a separate decision.

## 8. Read-only post-creation verification commands

Run after separately authorized directory creation and before any file/unit installation. These
commands only report metadata for comparison with the matrix; they do not repair state. Use the
read-only sudo form because private parents are not traversable by the login account.

```sh
rtk proxy sudo stat -c '%F|%U:%G|%a|%n' \
  /etc/ent3 /etc/ent3/recovery-anchor /etc/ent3/recovery /etc/ent3/backup \
  /etc/ent3/backup-authority /var/lib/ent3 \
  /var/lib/ent3/recovery-anchor /var/lib/ent3/recovery-anchor/ledger \
  /var/lib/ent3/recovery /var/lib/ent3/recovery/owner-authorizations \
  /var/lib/ent3/backup /var/lib/ent3/backup-authority \
  /var/log/ent3 /var/log/ent3/recovery /srv/ent3-backups \
  /srv/ent3-backups/postgres /opt/ent3
rtk proxy sudo namei -l /etc/ent3/recovery /var/lib/ent3/recovery-anchor/ledger \
  /var/lib/ent3/recovery/owner-authorizations /srv/ent3-backups/postgres /opt/ent3
rtk proxy findmnt -T /srv/ent3-backups/postgres
rtk proxy df -h /srv/ent3-backups/postgres /var/lib/ent3 /run
rtk proxy df -i /srv/ent3-backups/postgres /var/lib/ent3 /run
rtk proxy sudo find /etc/ent3 /var/lib/ent3 /var/log/ent3 /srv/ent3-backups /opt/ent3 \
  -xdev -type l -print
rtk proxy getent passwd ent3-anchor ent3-recovery ent3-backup ent3-backup-authority user
rtk proxy id ent3-anchor
rtk proxy id ent3-recovery
rtk proxy id ent3-backup
rtk proxy id ent3-backup-authority
rtk proxy id user
rtk proxy getent group ent3-anchor-socket
rtk proxy getent group ent3-recovery-client
rtk proxy getent group ent3-backup-authority-socket
```

Verify the destination remains separate from the data volume path and Git root, while recording that
all three use the same physical filesystem/device:

```sh
rtk docker volume inspect ent3_ent3_pgdata
rtk proxy realpath -m /srv/ent3-backups/postgres
rtk proxy realpath /home/user/.local/share/docker/volumes/ent3_ent3_pgdata/_data
rtk git rev-parse --show-toplevel
rtk proxy findmnt -T /srv/ent3-backups/postgres
rtk proxy findmnt -T /home/user/.local/share/docker/volumes/ent3_ent3_pgdata/_data
rtk proxy df -B1 -P /srv/ent3-backups/postgres
rtk proxy lsblk -s -o NAME,TYPE,PKNAME,SIZE,FSTYPE,MOUNTPOINTS /dev/nvme1n1p2
```

For later growth tracking, compare current free bytes/inodes with the owner-approved reserve before
each operation, and record published-set sizes after each run. These checks do not authorize a
backup or restoration.

After the separately authorized unit-installation/start stage, verify only the runtime paths with
read-only metadata commands:

```sh
rtk proxy sudo stat -c '%F|%U:%G|%a|%n' \
  /run/ent3-anchor /run/ent3-anchor/anchor.sock \
  /run/ent3-recovery /run/ent3-recovery/authority.sock \
  /run/ent3-backup-authority /run/ent3-backup-authority/manifest.sock
rtk proxy systemctl show ent3-generation-anchor.service ent3-recovery.service \
  ent3-backup-authority.service -p User -p Group -p SupplementaryGroups -p RuntimeDirectory
```

Do not use `chown -R`, `chmod -R`, overwrite-capable `install` on existing files, or a cleanup command
to resolve a discrepancy. Stop and review unexpected paths, mounts, ownership, or mode output.

## 9. Remaining blockers and preserved acceptance state

1. The backup destination's logical separation is verified, but it shares the PostgreSQL volume's
   filesystem/device and same-host failure domain. Initial development use is conditional on owner
   acknowledgement, capacity reserve, mode/ownership verification, and age-encrypted dump/manifest
   content. Independent storage is required for disaster recovery.
2. Recovery/backup database names, backup signer/recovery key IDs and material, owner actor ID,
   validation peer UID, and database credentials are not yet provisioned. Templates cannot be
   installed until approved values replace placeholders.
3. Owner signing key custody and exact owner CLI config path remain a separate owner-controlled
   decision. No key was read or generated.
4. The repository has a tracked hash-locked `uv.lock`, but no reviewed versioned release artifact,
   artifact digest/provenance record, or installed `/opt/ent3/venv` exists. Follow section 4's
   reproducible build/install procedure in a separate authorized deployment window.
5. Corrected unit copies have no unsupported directives, but complete verification awaits actual
   executable targets. PostgreSQL readiness and its runtime dependency remain to be reviewed before
   service activation.
6. `/var/lib/ent3/backup/tmp` appears in an earlier setup proposal but is unused by current committed
   backup code; active creation is omitted pending a code/config requirement.
7. Identity presence does not accept permanent recovery service, database-role, backup, or restore
   operation. No `ent3_dev` migration or runtime activation is authorized here.

DA-001, DA-002, DA-003, and T01-D12 remain unchanged. `P01-T03` remains **PARTIAL — ACCEPTANCE
PENDING**. Canonical INF-A, PG-A, and DB-A definitions are preserved. No SF3, Ollama, backup, restore,
or runtime activation was accessed or performed.

## 10. Git working-tree snapshot

At the start of OP-03A, `git status --short --branch` reported `main...origin/main` and existing
uncommitted modifications to:

* `docs/architecture/ai_factory_vnext/18_P01_T03_RECOVERY_AUTHORITY_PROVISIONING_PLAN.md`
* `docs/architecture/ai_factory_vnext/19_P01_T03_RECOVERY_AND_BACKUP_APPROVAL_PACKAGES.md`

Those owner-provided changes were inspected and preserved. The OP-03A report is new; during OP-03A-R1
the OP-02A package was further reconciled with the corrected unit paths/runtime mechanism and
conditional B1 destination assessment. No source code or permanent host state was changed.

## 11. OP-03B owner-reported directory creation results (2026-12-06)

OP-03B is accepted. The owner reports that all 17 approved persistent directories in section 7 were
manually created and verified with the listed ownership and modes; no directory-creation commands
from this preparation report were executed by the assistant. In particular, `/opt/ent3` is
`root:root` 0755 and `/srv/ent3-backups/postgres` is `ent3-backup:ent3-backup` 0700. The owner reports
no symbolic links in the provisioned directory trees. A read-only unprivileged cross-check confirmed
accessible entries and found no symlink under `/opt/ent3`; traversal into the two protected mode-0700
leaves was denied as expected, and the backup destination could not be enumerated as UID 1000. No
sudo was used to bypass these permissions.

At owner verification, `/srv/ent3-backups/postgres` resides on `/dev/nvme1n1p2`, ext4, with 2.6 TB
available. It shares the physical storage failure domain with the PostgreSQL data volume and Git
checkout despite being outside both their paths. It is conditionally accepted for the initial
development backup/restoration drill with pre-operation capacity checks and growth monitoring. It
does not provide protection from full disk or host loss. Independent backup storage remains required.
Directory metadata alone is not evidence that effective service isolation has been achieved.

## 12. OP-03C-A artifact preparation status

See [OP-03C-A artifact preparation report](21_OP_03C_A_ARTIFACT_PREPARATION_REPORT.md) for the
checkpoint-derived wheel, hash-checked dependency wheelhouse, disposable offline installation, and
prepared protected-install commands. Artifacts remain in an unprivileged temporary directory;
owner approval and authenticated digest evidence are pending. Nothing was installed under
`/opt/ent3`.

At OP-03C-A completion, the working tree retains the two previously modified operational documents
(`18_P01_T03_RECOVERY_AUTHORITY_PROVISIONING_PLAN.md` and
`19_P01_T03_RECOVERY_AND_BACKUP_APPROVAL_PACKAGES.md`) and the two untracked reports 20 and 21.
No source, lockfile, canonical architecture definition, or application implementation file changed.

## 13. OP-03C and OP-03D-A acceptance evidence

The owner reports OP-03C permanent installation accepted at `/opt/ent3/releases/0.1.0` and
`/opt/ent3/venv` with `/usr/bin/python3.12`, ENT3 0.1.0, wheel SHA-256
`c778ce6b5d26d6684ab9bdfd251a9590a07c19e416ad5eec0e067c1c79d8bd08`, 14 approved runtime
dependencies, successful `pip check`, and five `root:root` 0755 entry points. All five help checks
passed under intended identities; four service identities passed effective write-denial checks with
intended supplementary groups; no unexpected named ACL entries were reported. Actual links are
`lib64 -> lib`, `bin/python3.12 -> /usr/bin/python3.12`, `bin/python -> python3.12`, and
`bin/python3 -> python3.12`. No operational services were started. Full configuration inventory,
templates, corrected signer startup order, and unresolved owner decisions are in
`23_OP_03D_A_OPERATIONAL_CONFIGURATION_PREPARATION.md`.
