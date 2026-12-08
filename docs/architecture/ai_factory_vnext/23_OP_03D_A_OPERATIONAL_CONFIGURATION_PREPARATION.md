# ENT3 OP-03D-A — Operational Configuration Preparation

Status: preparation only. No configuration or systemd unit was installed; no credential, key,
authorization, recovery state, service activation, migration, backup, or restore was performed.
Templates containing `@...@` or `<...>` are review material and are not operational configuration.

## 1. OP-03C installation evidence

The owner reports completion and acceptance of protected installation. This record transcribes the
owner's evidence; it does not independently repeat privileged installation checks.

| Check | Owner-reported result |
|---|---|
| Source checkpoint | `42703f89e20a4aa613b4713305671720b1d35de2` |
| Application | ENT3 `0.1.0`, wheel `ent3-0.1.0-py3-none-any.whl`, SHA-256 `c778ce6b5d26d6684ab9bdfd251a9590a07c19e416ad5eec0e067c1c79d8bd08` |
| Protected paths | Release `/opt/ent3/releases/0.1.0`; venv `/opt/ent3/venv`; interpreter `/usr/bin/python3.12` |
| Runtime dependencies | All 14 match approved inventory; `pip check` reports no broken requirements |
| Executables | Five console scripts are `root:root` 0755; all `--help` checks passed as intended identities |
| Access checks | Four service identities denied effective writes with intended supplementary groups; no unexpected named ACL entries |
| venv symlinks | `lib64 -> lib`; `bin/python3.12 -> /usr/bin/python3.12`; `bin/python -> python3.12`; `bin/python3 -> python3.12` |
| Service state | No operational services started |

The actual interpreter target is the approved `/usr/bin/python3.12`; the other three links resolve
within the protected venv to that interpreter. Directory metadata alone is not evidence of effective
service isolation; the owner-reported supplementary-group and ACL write-denial checks are the relevant
access evidence.

## 2. Identity and authorization registry

| Identity | UID | Primary GID | Runtime supplementary groups | Authorization |
|---|---:|---:|---|---|
| `ent3-anchor` | 995 | 982 | 978 (`ent3-anchor-socket`) | Anchor accepts only peer UID 994 |
| `ent3-recovery` | 994 | 981 | 978 (`ent3-anchor-socket`), 977 (`ent3-recovery-client`) | Socket validation is explicitly disabled until a legitimate validation client is approved; owner UID 1000 is an administrative transition peer only, subject to signed authorization |
| `ent3-backup` | 993 | 980 | 976 (`ent3-backup-authority-socket`) | Signer accepts only UID 993 |
| `ent3-backup-authority` | 992 | 979 | 976 (`ent3-backup-authority-socket`) | Signer key remains private to signer identity |
| owner `user` | 1000 | 1000 | 977 (`ent3-recovery-client`) per accepted host registry | Recovery transitions only through the signed authorization flow; not a validation peer |

Primary credential groups remain distinct from socket-access groups. No UID was added to a peer list
other than the already authorized owner transition UID 1000. The recovery actor ID and validation UID
remain owner decisions.

## 3. Authoritative configuration inventory

Readers/writers below follow the committed validators and the accepted filesystem plan. Root installs
configuration atomically only after review. Services read their own files; service identities do not
write configuration. Private credential/key paths are listed separately in section 4 and are not
ordinary configuration files.

| Exact path | Format / fields | Approved values and unresolved inputs | Owner:mode; readers/writers | Validation / dependencies |
|---|---|---|---|---|
| No anchor config file | CLI arguments: `--ledger-directory`, `--socket`, `--authority-id`, repeatable `--allowed-uid`, `--socket-gid` | Ledger `/var/lib/ent3/recovery-anchor/ledger`; socket `/run/ent3-anchor/anchor.sock`; allowed UID `994`; socket GID `978`; authority ID must equal recovery `authority_id` and remains owner decision | Unit `root:root` 0644; process reads argv; root controls unit | `ent3-generation-anchor --help`; `systemd-analyze verify`; daemon validates ledger and peer UIDs. Requires ledger directory and runtime directory |
| `/etc/ent3/recovery/service.toml` | TOML strict Pydantic schema; top-level fields `authority_id`, `recovery_key_id`, `recovery_private_key_file`, `state_file`, `owner_default_key_id`, `owner_public_key_files`, `owner_authorization_ledger`, `database`, `anchor_socket`, `authority_socket`, `socket_gid`, required `validation_enabled`, required `validation_uids`, `transition_peers`; `[database]` fields `host`, `port`, `database`, `username`, `password_file`, `connect_timeout` | Recommended mode: `validation_enabled = false`, `validation_uids = []`; approved socket paths `/run/ent3-anchor/anchor.sock`, `/run/ent3-recovery/authority.sock`; state `/var/lib/ent3/recovery/state.json`; replay ledger `/var/lib/ent3/recovery/owner-authorizations`; socket GID 977; endpoint `127.0.0.1:55432`; username `ent3_recovery_service`; timeout 5; transition UID 1000. Owner actor ID, authority/key IDs, key paths/material, owner key ID/path, database name, and DB password await approval/provisioning. No validation client UID is approved or provisioned | `root:ent3-recovery` 0640; root + recovery read; root writes | Strict schema/load; config and server constructors independently enforce mode/UID consistency, owner exclusion, uniqueness and peer disjointness. Requires OP-04 keys, OP-05 DB role/credential, initialized persistent state and anchor |
| `/home/user/.config/ent3/recovery/admin.toml` | TOML exact fields `socket_path`, `key_id`, `private_key_file` | Socket `/run/ent3-recovery/authority.sock`; key ID and private-key custody/path await OP-04 owner decision | `user:user` 0600; UID 1000 reads/writes | Owner CLI strict parser and owner private key permission check; requires recovery socket, pinned owner public key and corresponding private key |
| `/etc/ent3/backup-authority/service.toml` | TOML exact fields `socket_path`, `private_key_file`, `authorized_uid`, `socket_gid` | Socket `/run/ent3-backup-authority/manifest.sock`; authorized UID 993; GID 976. Private key path fixed as `/etc/ent3/backup-authority/manifest-ed25519-private.pem`; material/key ID await OP-04 | `root:ent3-backup-authority` 0640; root + signer read; root writes | Signer strict loader and private-key owner/mode check; requires OP-04 Ed25519 key ceremony and runtime dir |
| `/etc/ent3/backup/backup.toml` | TOML strict schema: `[target]` fields `host`, `port`, `database`, `username`, `password_file`; top level `approved_host`, `approved_port`, `approved_database`, `backup_root`, `age_recipient_file`, `signer_socket`, `manifest_public_key_file`, `expected_signer_key_id`, `pg_dump_binary`, `pg_restore_binary`, `psql_binary`, `age_binary`, `require_quiescent` | Endpoint `127.0.0.1:55432`; DB and expected signer key ID unresolved. Login `ent3_backup`; PGPASSFILE `/etc/ent3/backup/pgpass`; backup root `/srv/ent3-backups/postgres`; age recipient `/etc/ent3/backup/age-recipient.txt`; signer socket `/run/ent3-backup-authority/manifest.sock`; public key `/etc/ent3/backup/manifest-ed25519-public.pem`; PG18 paths `/usr/lib/postgresql/18/bin/{pg_dump,pg_restore,psql}`; age `/usr/bin/age`; quiescent `true` | `root:ent3-backup` 0640; root + backup read; root writes | Strict parser and runtime target, utility, encryption recipient, signer pin, credential and destination preflight; requires OP-04 recipient/public key/signer fingerprint and OP-05 DB role/credential |
| Restore | No separate installed config file or restore console entry point exists. Restore helper accepts explicit `BackupTarget` source/target values; scratch DB and role are explicit operation inputs, not persistent defaults | Restore host/port, nonce DB `ent3_restore_<8..40 lowercase alnum/underscore>`, restore role, password file, tmpfs workspace, and role allowlist require separately approved OP-05/restore plan. Must not be `ent3_dev`; endpoint must match source | Temporary credentials/workspace owner-controlled; no service config writer | `validate_restore_target`, `verify_scratch_database_isolation`, `verify_tmpfs_capacity`; B1 procedure and manual review. Never infer restore target from backup config |

### Credentials and private key material (separate from configuration)

| Path | Expected ownership/mode | Provisioning dependency |
|---|---|---|
| `/etc/ent3/recovery/recovery-ed25519-private.pem` | `ent3-recovery:ent3-recovery` 0400 | OP-04 key ceremony |
| `/etc/ent3/recovery/db-password` | `ent3-recovery:ent3-recovery` 0400 | OP-05 role/credential |
| `/etc/ent3/backup-authority/manifest-ed25519-private.pem` | `ent3-backup-authority:ent3-backup-authority` 0400 | OP-04 signer ceremony |
| `/etc/ent3/backup/pgpass` | `ent3-backup:ent3-backup` 0400 | OP-05 backup role/credential |
| `/etc/ent3/backup/age-recipient.txt` | `root:ent3-backup` 0440 | OP-04 owner encryption recipient ceremony |
| `/etc/ent3/backup/manifest-ed25519-public.pem` | `root:ent3-backup` 0440 | Published signer public key after OP-04 |
| owner Ed25519 private key (path not finalized) | owner UID 1000, 0600 | Owner custody decision and OP-04 ceremony |

The recovery service's owner public-key file is `root:ent3-recovery` 0440. Do not copy secret or
private-key bytes into the configuration templates below.

## 4. Review templates (deliberately incomplete)

The following are templates only. Angle-bracket values make them invalid/incomplete until approved;
do not install them as-is. The anchor has no config file; its review command is shown with an
unresolved authority ID.

### Anchor unit argument set

```text
--ledger-directory /var/lib/ent3/recovery-anchor/ledger
--socket /run/ent3-anchor/anchor.sock
--authority-id <owner-approved-authority-id>
--allowed-uid 994
--socket-gid 978
```

### `/etc/ent3/recovery/service.toml`

```toml
authority_id = "<owner-approved-authority-id>"
recovery_key_id = "<OP-04-recovery-public-key-id>"
recovery_private_key_file = "/etc/ent3/recovery/recovery-ed25519-private.pem"
state_file = "/var/lib/ent3/recovery/state.json"
owner_default_key_id = "<OP-04-owner-public-key-id>"
owner_public_key_files = { "<OP-04-owner-public-key-id>" = "/etc/ent3/recovery/owner-ed25519-public.pem" }
owner_authorization_ledger = "/var/lib/ent3/recovery/owner-authorizations"
anchor_socket = "/run/ent3-anchor/anchor.sock"
authority_socket = "/run/ent3-recovery/authority.sock"
socket_gid = 977
validation_enabled = false
validation_uids = []
transition_peers = [{ uid = 1000, actor_id = "<owner-approved-actor-id>" }]

[database]
host = "127.0.0.1"
port = 55432
database = "<OP-05-approved-recovery-database>"
username = "ent3_recovery_service"
password_file = "/etc/ent3/recovery/db-password"
connect_timeout = 5
```

UID 1000 appears only under `transition_peers`; no validation UID is inferred. The recovery and anchor
authority IDs must match exactly.

### `/home/user/.config/ent3/recovery/admin.toml`

```toml
socket_path = "/run/ent3-recovery/authority.sock"
key_id = "<OP-04-owner-public-key-id>"
private_key_file = "<owner-approved-private-key-path>"
```

### `/etc/ent3/backup-authority/service.toml`

```toml
socket_path = "/run/ent3-backup-authority/manifest.sock"
private_key_file = "/etc/ent3/backup-authority/manifest-ed25519-private.pem"
authorized_uid = 993
socket_gid = 976
```

### `/etc/ent3/backup/backup.toml`

```toml
approved_host = "127.0.0.1"
approved_port = 55432
approved_database = "<OP-05-approved-backup-database>"
backup_root = "/srv/ent3-backups/postgres"
age_recipient_file = "/etc/ent3/backup/age-recipient.txt"
signer_socket = "/run/ent3-backup-authority/manifest.sock"
manifest_public_key_file = "/etc/ent3/backup/manifest-ed25519-public.pem"
expected_signer_key_id = "<OP-04-64-lowercase-hex-signer-key-id>"
pg_dump_binary = "/usr/lib/postgresql/18/bin/pg_dump"
pg_restore_binary = "/usr/lib/postgresql/18/bin/pg_restore"
psql_binary = "/usr/lib/postgresql/18/bin/psql"
age_binary = "/usr/bin/age"
require_quiescent = true

[target]
host = "127.0.0.1"
port = 55432
database = "<OP-05-approved-backup-database>"
username = "ent3_backup"
password_file = "$PGPASSFILE"
```

The backup CLI currently implements `create`; it has no independent restore config or executable.
Restoration follows the B1 isolated scratch-database procedure with explicit transient target values.

## 5. Corrected service unit review

The three permanent units are anchor, recovery authority, and backup manifest signer. Backup execution
is an explicit owner-run operation, not a scheduled systemd service. All three units use the installed
`/opt/ent3/venv/bin` entry points. `RuntimeDirectoryGroup` is unsupported and absent.

### `ent3-generation-anchor.service`

```ini
[Unit]
Description=ENT3 local append-only recovery generation anchor

[Service]
Type=simple
User=ent3-anchor
Group=ent3-anchor
SupplementaryGroups=ent3-anchor-socket
ExecStart=/opt/ent3/venv/bin/ent3-generation-anchor --ledger-directory /var/lib/ent3/recovery-anchor/ledger --socket /run/ent3-anchor/anchor.sock --authority-id @OWNER_APPROVED_AUTHORITY_ID@ --allowed-uid=994 --socket-gid=978
Restart=on-failure
RestartSec=2s
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
RestrictAddressFamilies=AF_UNIX
ReadWritePaths=/var/lib/ent3/recovery-anchor /run/ent3-anchor
RuntimeDirectory=ent3-anchor
RuntimeDirectoryMode=0750
CapabilityBoundingSet=
AmbientCapabilities=

[Install]
WantedBy=multi-user.target
```

The program sets runtime parent group/mode to GID 978/0710 and socket group/mode to GID 978/0660
before it listens. The former environment-file/`ExecStartPost` chgrp/chmod workaround is removed.

### `ent3-recovery.service`

```ini
[Unit]
Description=ENT3 trusted recovery authority
After=ent3-generation-anchor.service network-online.target
Requires=ent3-generation-anchor.service
Wants=network-online.target

[Service]
Type=simple
User=ent3-recovery
Group=ent3-recovery
SupplementaryGroups=ent3-anchor-socket ent3-recovery-client
ExecStart=/opt/ent3/venv/bin/ent3-recovery-authority serve --config /etc/ent3/recovery/service.toml
Restart=on-failure
RestartSec=2s
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
ReadWritePaths=/var/lib/ent3/recovery /run/ent3-recovery
RuntimeDirectory=ent3-recovery
RuntimeDirectoryMode=0750
CapabilityBoundingSet=
AmbientCapabilities=

[Install]
WantedBy=multi-user.target
```

Recovery startup checks DB and anchor state before exposing its socket; errors fail closed and the unit
retries after two seconds. `After=` does not prove socket readiness, and `network-online.target` does
not prove PostgreSQL readiness. The host PostgreSQL endpoint is not represented by an approved
systemd unit, so there is no invented DB unit dependency. `Type=notify` is unsupported by this
implementation. Runtime parent and socket ownership/modes are set by the recovery socket server before
the listener serves requests.

### `ent3-backup-authority.service`

```ini
[Unit]
Description=ENT3 backup manifest signing authority

[Service]
Type=simple
User=ent3-backup-authority
Group=ent3-backup-authority
SupplementaryGroups=ent3-backup-authority-socket
ExecStartPre=/usr/bin/chgrp ent3-backup-authority-socket /run/ent3-backup-authority
ExecStartPre=/usr/bin/chmod 0710 /run/ent3-backup-authority
ExecStart=/opt/ent3/venv/bin/ent3-backup-authority serve --config /etc/ent3/backup-authority/service.toml
Restart=on-failure
RestartSec=2s
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
RestrictAddressFamilies=AF_UNIX
ReadWritePaths=/run/ent3-backup-authority
RuntimeDirectory=ent3-backup-authority
RuntimeDirectoryMode=0750
CapabilityBoundingSet=
AmbientCapabilities=

[Install]
WantedBy=multi-user.target
```

`RuntimeDirectory=` creates the directory as signer primary group 979, mode 0750. `ExecStartPre`
runs as the service identity with supplementary GID 976; as directory owner it can change group to
one of its supplementary groups and set 0710. A failure prevents `ExecStart`. The implementation
creates the socket, sets mode 0660 and GID 976, then calls `listen()`. Therefore all socket access
permissions are correct before it accepts clients. The former `ExecStartPost` socket/directory
changes are removed; this resolves the prior readiness race and avoids a post-start permissions
window. The socket refuses to replace an existing path and cleanup removes only the socket inode it
created.

All three units retain empty capability sets, `NoNewPrivileges`, strict filesystem protection, narrow
write paths, private temp directories, kernel protections, SUID/SGID restrictions, locked personality,
W^X memory restriction, explicit address families, and restart-on-failure. `ProtectHome=yes` permits
the installed venv under `/opt`; no unit reads owner-home paths. Credential files remain individually
protected and readable only by the relevant service. No credential is passed in argv or unit text.

### Static unit verification

Temporary review files were written under `/tmp/ent3-op03d-a-unit-review/`; no unit was copied to
`/etc`, loaded, enabled, or started. Host `systemd-analyze` is version 255.4. Command:

```sh
systemd-analyze verify \
  /tmp/ent3-op03d-a-unit-review/ent3-generation-anchor.service \
  /tmp/ent3-op03d-a-unit-review/ent3-recovery.service \
  /tmp/ent3-op03d-a-unit-review/ent3-backup-authority.service
```

Result: exit code 0; no diagnostics. The installed executable targets and `/usr/bin/chgrp` and
`/usr/bin/chmod` exist. This is static unit verification, not runtime readiness or isolation proof.
Recovery's external PostgreSQL readiness and all configuration/key/database dependencies remain
unverified operationally.

## 6. Backup limits and destination

The proposed development limits are not configuration fields in the current `BackupConfig` schema:

| Limit/control | Status |
|---|---|
| At least 200 GiB free after the projected operation | Proposed, not enforced in the helper; preflight must include projected new encrypted set size and an approved margin, then preserve at least 200 GiB available |
| 50 GiB warning threshold | Proposed aggregate-storage warning for completed sets plus staging remnants; monitoring only, no automatic alert configured |
| 100 GiB aggregate maximum | Proposed operational aggregate limit for completed sets plus staging remnants; not enforced by code or quota, so it is not a hard cap |
| 14-day retention subject to holds | `retention_preview()` implements a 14-day default and hold-aware preview only; no deletion implementation/automation is authorized |
| Mandatory encryption | Implemented for dump and manifest: pg_dump streams directly to age; no plaintext dump is staged at destination. Recipient provisioning and actual backup remain pending |
| Automatic scheduling disabled | No timer/cron service is proposed; helper is manual. No automatic schedule installed |
| Automatic deletion disabled | Preview-only implementation; no deletion command or job is enabled pending retention verification |

The accepted destination `/srv/ent3-backups/postgres` is on `/dev/nvme1n1p2`, ext4, with 2.6 TB
available as reported at OP-03B, and is outside both the PostgreSQL data-volume directory and the Git
repository. It shares the same physical NVMe and host failure domain as PostgreSQL. There was no
on-host LUKS/device-mapper encryption layer in the earlier read-only inspection; age-encrypted
artifacts do not encrypt the filesystem. Concurrent ENT3 backup helper jobs are excluded by a lock;
staging is on the destination filesystem and atomically becomes the completed set. Abrupt termination
may leave staging remnants, which count toward aggregate usage. Restore scratch must be a separately
approved tmpfs sized for verified plaintext dump size plus margin. Same-host storage does not protect against full disk, NVMe,
host, theft, or site loss. Maintain per-run free-space/inode and growth checks. Independent backup
storage in a separate failure domain remains required for disaster recovery.

## 7. Staged installation procedure (proposed only)

### A. Safe before key and DB provisioning

No operational recovery/backup TOML is fully valid before those dependencies. A root-owned, mode-0640
anchor command/unit may be installed only after the owner approves one authority ID consistently across
anchor and recovery; it contains no credential. An owner CLI TOML is not safe to install until its
key ID and custody path are approved. Do not initialize the generation ledger as part of config
installation.

### B. Requires OP-04 cryptographic material

After the separate ceremony and owner approval: recovery private/public key files and key IDs; owner
private/public key and pinned key ID; signer private/public key and key fingerprint; age recipient.
Install public pins/config with exact ownership/modes only after checking no conflicts. Private
material requires its separate custody and permission procedure. Never generate or copy secrets via
the application configuration install procedure.

### C. Requires OP-05 database provisioning

After approval of recovery/backup database names, roles and credentials: install `/etc/ent3/recovery`
and `/etc/ent3/backup` TOML and their separate 0400 credential files; verify exact endpoint/role,
protected modes, DB reachability and role boundary. Backup config also requires the OP-04 signer pin
and age recipient, so it remains blocked until both OP-04 and OP-05 complete.

### D. Units

Units await separate installation and activation approval. Before installation, replace the anchor
authority placeholder with the single approved identifier; re-run `systemd-analyze verify` against
review copies; verify paths, owners, modes, supplementary groups, service effective write denial,
ACLs, socket-group traversal, config/credential readability, and external PostgreSQL readiness. Then
install root-owned 0644 unit files without overwriting existing files, daemon-reload, inspect loaded
properties, and keep disabled/stopped until separately authorized. No step above was executed.

For config-only files, a later approved procedure must use a protected staging directory, reject
existing targets and symlinks, write a temporary file with `install -o/-g/-m`, parse/validate with the
installed program's documented validation path, compare reviewed digest, then atomically rename only
after a non-destructive target check. Do not run root Python from the writable project checkout.
There is currently no standalone schema-validation CLI for these TOML files, so do not claim parser
validation without a safely provisioned runtime and complete dependencies.

After all OP gates are met, the manual installation sequence is: prepare completed final files (no
placeholders) under root-controlled `/root/ent3-config-stage/`; record and owner-review their SHA-256
digests; verify every source is root-owned, regular, non-symlink, and not writable by group/other;
check every destination is absent and not a symlink; then install only the approved category. The
root-owned config targets use these exact modes:

```sh
sudo /bin/bash -eu <<'SH'
install_new() {
  src=$1 dst=$2 group=$3
  test -f "$src" && test ! -L "$src"
  test "$(/usr/bin/stat -c %u -- "$src")" = 0
  mode=$(/usr/bin/stat -c %a -- "$src")
  (( (8#$mode & 022) == 0 ))
  test ! -e "$dst" && test ! -L "$dst"
  /usr/bin/install -o root -g "$group" -m 0640 -- "$src" "$dst"
  /usr/bin/cmp -- "$src" "$dst"
  test "$(/usr/bin/stat -c '%U:%G %a' -- "$dst")" = "root:$group 640"
}
install_new /root/ent3-config-stage/recovery/service.toml \
  /etc/ent3/recovery/service.toml ent3-recovery
install_new /root/ent3-config-stage/backup-authority/service.toml \
  /etc/ent3/backup-authority/service.toml ent3-backup-authority
install_new /root/ent3-config-stage/backup/backup.toml \
  /etc/ent3/backup/backup.toml ent3-backup
SH
```

These commands are separate by dependency category and must not run while the respective gate is
pending; each needs an immediately preceding `test ! -e TARGET && test ! -L TARGET` conflict check.
Recovery and backup TOML both await prerequisites, so none of these commands is currently eligible.
The owner CLI file is installed by UID 1000 as `user:user` 0600 only after OP-04; it is not copied by
the root config procedure. Public key pins and secret/credential material use separate procedures
and the ownership in section 3, not these TOML commands. The corrected unit files are a separate
root:root 0644 category and await D approval.

Read-only verification after a separately approved installation uses `stat -c '%U:%G %a %n'`,
`namei -l`, `getfacl -cp`, `readlink -e`, and `findmnt -T` on each source, destination, and parent;
compare destination bytes to the owner-reviewed staged digest, parse TOML syntax with Python 3.12's
standard-library `tomllib` (syntax check only), then perform implementation schema validation only
after all required keys/DB dependencies exist. Run `systemd-analyze verify` against review unit copies
and re-check effective service-account access with the final supplementary groups and ACLs. Do not
start any service as a configuration validation shortcut.

## 8. Blockers, acceptance state, and Git

Owner decisions still needed: one authority ID; recovery validation UID(s) and owner actor ID; database
names/role provisioning; owner key custody and IDs; recovery and signer key ceremonies; age recipient;
signer key fingerprint; restore scratch endpoint/role/tmpfs approval; approval of the proposed 200/50/100
GiB limits; and a future independent backup-storage failure domain. Service activation also awaits
runtime dependency/readiness review and separate approval.

`P01-T03` remains **PARTIAL — ACCEPTANCE PENDING**. Canonical INF-A, PG-A, DB-A, DA-001, DA-002,
DA-003, and T01-D12 are preserved. No permanent configuration or unit was installed and no service
was started.

## OP-04B recovery-key ceremony completion evidence (owner-reported, 2026-12-06)

The owner reports completing and accepting the reviewed OP-04B protected recovery-key ceremony,
including the explicit approval phrase `APPROVE recovery-ed25519-dev-01`. Recorded results:

| Field | Accepted value |
|---|---|
| Authority ID | `dev-recovery` |
| Recovery key ID | `recovery-ed25519-dev-01` |
| Algorithm / serialization | Ed25519 / unencrypted PKCS#8 PEM private key |
| Private-key path | `/etc/ent3/recovery/recovery-ed25519-private.pem` |
| Private-key owner and mode | UID 994, GID 981, mode `0400` |
| Public SPKI-DER SHA-256 | `00b839a8a81300ad6c4e321494088986b5fcbc854df0208a6d8154bc99e9a967` |
| Executed ceremony-script SHA-256 | `43f8b2db8b7f7f4f18821131cf614c53b7daf9da4a63bc751df23370b07141f9` |

The owner reports that all fail-closed checks passed. No permanent recovery public-key file,
configuration, recovery state, or generation ledger was changed. This records the owner-provided
completion evidence; the private key was not read, copied, displayed, or regenerated for this record.
It supersedes the recovery-key-ceremony-pending item in this preparation report only. The backup
manifest signer key remains an independent OP-04C ceremony and must not reuse the recovery key.

`P01-T03` remains **PARTIAL — ACCEPTANCE PENDING**. OP-04B completion does not install configuration,
initialize recovery state, provision database roles, activate runtime, or establish backup/restore
acceptance.

## OP-04C backup manifest signer ceremony completion evidence (owner-reported, 2026-12-06)

The owner reports completing and accepting the separate OP-04C Ed25519 signer ceremony, including
approval of generation and publication of the exact generated key ID. Recorded results:

| Field | Accepted value |
|---|---|
| Private key | `/etc/ent3/backup-authority/manifest-ed25519-private.pem`, UID:GID `992:979`, mode `0400` |
| Public key | `/etc/ent3/backup/manifest-ed25519-public.pem`, UID:GID `0:980`, mode `0440` |
| Algorithm | Ed25519 |
| Application-compatible raw-public-key SHA-256 key ID | `d64f5e3807ddc0b0cb5b33ed2ce2ed4def13cba7973767823e1781575f37ea6e` |
| Executed ceremony-script SHA-256 | `2476b82ce705fc4967f1172f3a62020694760b389421ad1cc77729ca72171343` |

The owner reports that all fail-closed checks passed and temporary artifacts were removed. No recovery
key, configuration, state, ledger, or service was changed. This records the owner-provided evidence;
neither service private key was read, copied, displayed, or regenerated for this record. The signer
private key remains separate from the recovery authority key, and the backup execution identity has
only the public verification key.

`P01-T03` remains **PARTIAL — ACCEPTANCE PENDING**. OP-04C completion does not install configuration,
provision database roles, activate runtime, perform a backup, or establish restoration acceptance.

## VAL-D01–VAL-D10 implementation and 0.3.0 configuration contract

ENT3 0.3.0 requires both `validation_enabled` (strict boolean) and `validation_uids` (explicit
list). Disabled mode requires an empty UID list; enabled mode requires a nonempty list of unique,
nonnegative UIDs disjoint from all transition peers. UID 1000 is prohibited from validation
authorization. Configuration validation and the Unix server constructor independently enforce the
same invariants. Missing or contradictory values prevent daemon construction.

When disabled, a `validate` socket request is rejected before peer evaluation, recovery readiness,
anchor/database checks, or recovery metadata is returned. Owner challenge and signed transition
operations remain available to configured transition peers. This flag gates only socket validation:
internal recovery state verification and approval consumption continue to verify anchored signatures,
expiry and database epoch and fail closed on unavailable evidence.

VAL-D01–D10 reconciliation against the approved meanings:

| ID | Approved requirement | Result |
|---|---|---|
| D01 | Required strict `validation_enabled` boolean, with no default | **PASS** — missing and non-boolean values fail configuration validation |
| D02 | Required UID list consistent with validation mode | **PASS** — enabled requires nonempty; disabled requires empty |
| D03 | Reject malformed, contradictory, duplicate, and overlapping peer settings | **PASS** — config and server constructors enforce the relevant invariants |
| D04 | Explicit disabled mode denies every socket validation peer | **PASS** — denied before readiness checks or metadata disclosure |
| D05 | Preserve internal recovery, anchor, epoch, and consumption safeguards | **PASS** — covered by unit and isolated PostgreSQL tests |
| D06 | Preserve signed owner transitions and replay protection | **PASS** — both validation modes tested, including replay rejection |
| D07 | No placeholder validation identities or unauthorized identity reuse | **PASS** — no validation identity is provisioned or authorized |
| D08 | Separate task authorization; future T04/T05 integration deferred | **PARTIAL** — separation is preserved; P01-T04/T05 integration remains pending |
| D09 | Comprehensive regression coverage | **PASS** — VAL-04 completed with 258 passed, 0 skipped, 0 failed |
| D10 | Breaking configuration contract and separate versioned deployment | **PARTIAL** — 0.3.0 source/config contract is versioned; protected deployment remains pending |

The source contract and isolated regression validation are complete; D08 integration and D10
protected deployment are not complete. No database migration is required.

VAL-C01–C04 acceptance: **PASS**. C01 is covered by independent config/server invariant tests; C02
by disabled-mode tests proving denial precedes state access and disclosure; C03 by both-mode signed
transition, invalid-signature, expiry, replay, and unauthorized-peer cases; C04 by internal recovery
and approval-consumption failure tests proving unavailable evidence returns a blocked/denied result.

No validation client identity is provisioned. The future client and authorization boundary remain
dependent on P01-T04/P01-T05 architecture and approval. The earlier 0.2.0 example using UID 1001 is
superseded and did not authorize that identity. Event schema compatibility and historical provenance
remain unchanged; dependency versions, graph and hashes are unchanged. Existing 0.1.0 and 0.2.0
protected releases remain untouched. Building and installing 0.3.0 requires separate release
authorization.

### VAL-04 isolated PostgreSQL integration execution and cleanup evidence

VAL-04R1 reused the accepted Report 27 rootless PostgreSQL 18 procedure. Run token:
`20261207_78cf2dab`. The container was `ent3-val04r1-20261207-78cf2dab-pg` (ID
`356e3d72e9dcaf95884381056a3eb60551568cdb3f32c5844a59eb4e6c62f8e9`), using approved image index
and local image ID `sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328`. PostgreSQL
18.7 (`server_version_num=180007`) reported system identifier `7716571629362364458` and PGDATA
`/var/lib/postgresql/18/docker`; it was published only on `127.0.0.1:55439`. The run-owned network
was `ent3-val04r1-20261207-78cf2dab-net` (ID
`f230fd1a41249bfb62018399b24dcb49c46fb8b8cc4f08bffe6ea0e03aa908ab`) and the ephemeral volume was
`ent3_val04r1_20261207_78cf2dab_pgdata`.

Before each role, database, ACL, migration, and regression mutation phase, the container ID, image,
network, named volume, loopback mapping, PGDATA, server version, database target, and system
identifier were rechecked. Six run-scoped databases (`core`, `recsvc`, `rectrans`, `reccons`, `fresh`,
and `upgrade`) reached Alembic head `ad4c2b9e6f10`; `upgrade` also passed the intermediate
`6c2a8b7d4e91` revision. Two empty `ent3_dev` and `ent3_test` sentinels existed only in this isolated
cluster and were not test connection targets.

Read-only catalog verification found `PUBLIC CONNECT` revoked on every connectable database and the
effective CONNECT sets limited to the approved role/database matrix. `ent3_recovery_service` had the
required restricted login flags, no role memberships, no direct recovery-state table writes, and the
exact seven migration-defined function EXECUTE grants. The two previously failing boundary tests
passed unchanged. Disabled validation denied peers before readiness or metadata disclosure; enabled
validation accepted only its configured test UID. Owner-signed transitions succeeded in both modes;
forged signatures, expiry, replay after authorization consumption, and unauthorized peers were
rejected in both modes. Internal anchor/database state checks and approval-consumption fail-closed
behavior remained intact.

The final complete regression result was **258 passed, 0 skipped, 0 failed**. The first VAL-04 run
exposed an invalid test fixture that retained validation UIDs in disabled mode; the fixture was
corrected to use an empty list in that mode. One initial consumption concurrency observation timed
out; the isolated test and module reruns passed, and the final full run passed. No assertion or skip
condition was weakened. The separate rootless bridge network did not disable external egress, as
documented in the accepted Report 27 procedure; no test required external services.

Cleanup removed only the run-token container, network, volume, five disposable credentials, and
run-scoped temporary evidence. Port 55439 had no listener afterward. Post-cleanup inspection
confirmed the existing container ID `79d2278121d697bbebc6d0b1b76ea2bec081f4b4142454cddc5350b3baf0c85b`,
its persistent volume `ent3_ent3_pgdata`, image, and loopback port 55432 remained unchanged. No
persistent PostgreSQL database or role was accessed or modified. No forensic-erasure claim is made
for temporary credential storage.

Ruff, mypy (34 source files), `uv lock --check`, and `git diff --check` passed after the final source
review. VAL-04 establishes isolated regression evidence only. Protected 0.3.0 artifact creation and
installation, configuration installation, service activation, database provisioning, and
operational backup execution remain separately gated. `P01-T03` remains **PARTIAL — ACCEPTANCE
PENDING**.

## OP-03D-B5 acceptance and finalized 0.3.0 configuration reconciliation

This addendum supersedes the earlier review drafts in sections 4–5 where they contain unresolved
angle-bracket values or `/opt/ent3/venv` executable paths. It records approved configuration
decisions and finalized review templates for the installed ENT3 0.3.0 release; it does not record
configuration installation or service activation. File modes and owners below are the approved
targets, not claims that these configuration files have been installed.

### CFG-D01–D10 approved decision register

| ID | Approved decision |
|---|---|
| D01 | Recovery database: `ent3_dev`. |
| D02 | Backup source database: `ent3_dev`. |
| D03 | Owner transition actor ID: `owner-uid-1000`, bound to UID 1000. |
| D04 | Owner authorization key ID: `owner-ed25519-dev-01`. |
| D05 | Recovery authority ID: `dev-recovery`. |
| D06 | Recovery socket validation: `validation_enabled = false`. |
| D07 | Disabled validation peer set: `validation_uids = []`. |
| D08 | Owner administration config path: `/home/user/.config/ent3/recovery/admin.toml`. |
| D09 | Owner authorization private key remains in owner-controlled encrypted removable custody. |
| D10 | Age decryption identity remains in owner-controlled encrypted removable custody. |

These approved values preserve the separation between validation and owner transition identities.
No UID 1000 validation permission is introduced. External removable media and its eventual mount
path have not been provisioned; no private key path for that media is guessed.

### CFG-C01–C06 reconciliations

| Finding | Reconciled result |
|---|---|
| C01 — deployment paths | All three reviewed permanent units below invoke explicit entry points under `/opt/ent3/releases/0.3.0/venv/bin`. The shared `/opt/ent3/venv` and older 0.1.0/0.2.0 release paths are not used by these unit templates. |
| C02 — service identities | Anchor `995:982` supplementary `978`; recovery `994:981` supplementary `978,977`; backup `993:980` supplementary `976`; backup authority `992:979` supplementary `976`. Credential groups remain distinct from socket-access groups. Owner UID 1000 is used only for signed owner transitions. |
| C03 — recovery validation contract | The 0.3.0 recovery template explicitly sets `validation_enabled = false` and `validation_uids = []`. Owner-signed transition configuration remains separate. |
| C04 — signer schema | The signer TOML contains exactly the four implemented fields: `socket_path`, `private_key_file`, `authorized_uid`, and `socket_gid`. |
| C05 — backup storage identity | Filesystem and LUKS UUIDs remain unknown and unset. They are omitted rather than guessed; operational validation must fail closed until STOR provisioning supplies them. |
| C06 — mount directory modes | Required metadata is: unmounted `/srv/ent3-backups` root:root `000`; mounted filesystem root root:ent3-backup `0710`; mounted `postgres` directory ent3-backup:ent3-backup `0700`. The owner reported `CFG-C06_STORAGE=FAIL`; the cause is not available because diagnostics were suppressed and is not inferred here. |

### Finalized 0.3.0 systemd review templates

The following are complete review templates for the three proposed units. Target ownership is
`root:root`, mode `0644`. Runtime directories are created by systemd and the signer unit's ordered
`ExecStartPre` commands set its socket-access group and traversal mode before `ExecStart`; the
signer must establish socket ownership and restricted socket permissions before listening. The
units were previously checked as temporary review copies with `systemd-analyze verify` exit status
0 and no diagnostics. They remain uninstalled and inactive.

#### `/etc/systemd/system/ent3-generation-anchor.service`

```ini
[Unit]
Description=ENT3 local append-only recovery generation anchor

[Service]
Type=simple
User=ent3-anchor
Group=ent3-anchor
SupplementaryGroups=ent3-anchor-socket
ExecStart=/opt/ent3/releases/0.3.0/venv/bin/ent3-generation-anchor --ledger-directory /var/lib/ent3/recovery-anchor/ledger --socket /run/ent3-anchor/anchor.sock --authority-id dev-recovery --allowed-uid=994 --socket-gid=978
Restart=on-failure
RestartSec=2s
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
RestrictAddressFamilies=AF_UNIX
ReadWritePaths=/var/lib/ent3/recovery-anchor /run/ent3-anchor
RuntimeDirectory=ent3-anchor
RuntimeDirectoryMode=0750
CapabilityBoundingSet=
AmbientCapabilities=

[Install]
WantedBy=multi-user.target
```

#### `/etc/systemd/system/ent3-recovery.service`

```ini
[Unit]
Description=ENT3 trusted recovery authority
After=ent3-generation-anchor.service network-online.target
Requires=ent3-generation-anchor.service
Wants=network-online.target

[Service]
Type=simple
User=ent3-recovery
Group=ent3-recovery
SupplementaryGroups=ent3-anchor-socket ent3-recovery-client
ExecStart=/opt/ent3/releases/0.3.0/venv/bin/ent3-recovery-authority serve --config /etc/ent3/recovery/service.toml
Restart=on-failure
RestartSec=2s
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
ReadWritePaths=/var/lib/ent3/recovery /run/ent3-recovery
RuntimeDirectory=ent3-recovery
RuntimeDirectoryMode=0750
CapabilityBoundingSet=
AmbientCapabilities=

[Install]
WantedBy=multi-user.target
```

#### `/etc/systemd/system/ent3-backup-authority.service`

```ini
[Unit]
Description=ENT3 backup manifest signing authority

[Service]
Type=simple
User=ent3-backup-authority
Group=ent3-backup-authority
SupplementaryGroups=ent3-backup-authority-socket
ExecStartPre=/usr/bin/chgrp ent3-backup-authority-socket /run/ent3-backup-authority
ExecStartPre=/usr/bin/chmod 0710 /run/ent3-backup-authority
ExecStart=/opt/ent3/releases/0.3.0/venv/bin/ent3-backup-authority serve --config /etc/ent3/backup-authority/service.toml
Restart=on-failure
RestartSec=2s
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
RestrictAddressFamilies=AF_UNIX
ReadWritePaths=/run/ent3-backup-authority
RuntimeDirectory=ent3-backup-authority
RuntimeDirectoryMode=0750
CapabilityBoundingSet=
AmbientCapabilities=

[Install]
WantedBy=multi-user.target
```

The signer `ExecStartPre` commands run as UID 992, primary GID 979, supplementary GID 976. They
operate only on the service's own systemd-created runtime directory. A failure prevents signer
startup. Socket creation and restrictive socket mode remain the signer's responsibility before it
accepts connections. Credential files are not made readable by the socket group.

### Finalized 0.3.0 configuration review templates and readiness

The TOML files below are target templates only. Target system configuration ownership is
`root:service-primary-group`, mode `0640`, except the owner admin file (`user:user`, `0600`). No
incomplete template is authorized for installation.

#### `/etc/ent3/recovery/service.toml`

```toml
authority_id = "dev-recovery"
recovery_key_id = "recovery-ed25519-dev-01"
recovery_private_key_file = "/etc/ent3/recovery/recovery-ed25519-private.pem"
state_file = "/var/lib/ent3/recovery/state.json"
owner_default_key_id = "owner-ed25519-dev-01"
owner_public_key_files = { "owner-ed25519-dev-01" = "/etc/ent3/recovery/owner-ed25519-public.pem" }
owner_authorization_ledger = "/var/lib/ent3/recovery/owner-authorizations"
anchor_socket = "/run/ent3-anchor/anchor.sock"
authority_socket = "/run/ent3-recovery/authority.sock"
socket_gid = 977
validation_enabled = false
validation_uids = []
transition_peers = [{ uid = 1000, actor_id = "owner-uid-1000" }]

[database]
host = "127.0.0.1"
port = 55432
database = "ent3_dev"
username = "ent3_recovery_service"
password_file = "/etc/ent3/recovery/db-password"
connect_timeout = 5
```

Schema values and paths above are approved and match the 0.3.0 contract. The file is not ready to
install or start until OP-05 provisions the database role and credential at the declared path.
Recovery state/ledger initialization and service activation remain separate gated actions.

#### `/etc/ent3/backup-authority/service.toml`

```toml
socket_path = "/run/ent3-backup-authority/manifest.sock"
private_key_file = "/etc/ent3/backup-authority/manifest-ed25519-private.pem"
authorized_uid = 993
socket_gid = 976
```

This is the exact four-field signer schema. The key pair is owner-reported accepted and verified
below. Installation and signer activation still require separate approval and unit review.

#### `/etc/ent3/backup/backup.toml`

```toml
approved_host = "127.0.0.1"
approved_port = 55432
approved_database = "ent3_dev"
backup_mountpoint = "/srv/ent3-backups"
backup_root = "/srv/ent3-backups/postgres"
expected_filesystem_type = "ext4"
expected_mapper_name = "ent3-backup-vault"
expected_luks_type = "LUKS2"
expected_partition_partuuid = "4dec5dac-a0a7-4f2c-8f47-ca4d6a563e93"
expected_disk_by_id = "/dev/disk/by-id/nvme-eui.e8238fa6bf530001001b448b4ab98907"
expected_mount_options = "rw,nodev,nosuid,noexec"
expected_service_uid = 993
expected_service_gid = 980
minimum_free_after_bytes = 214748364800
minimum_free_inodes = 10000
aggregate_warning_bytes = 53687091200
aggregate_max_bytes = 107374182400
retention_days = 14
automatic_deletion = false
automatic_scheduling = false
age_recipient_file = "/etc/ent3/backup/age-recipient.txt"
signer_socket = "/run/ent3-backup-authority/manifest.sock"
manifest_public_key_file = "/etc/ent3/backup/manifest-ed25519-public.pem"
expected_signer_key_id = "d64f5e3807ddc0b0cb5b33ed2ce2ed4def13cba7973767823e1781575f37ea6e"
pg_dump_binary = "/usr/lib/postgresql/18/bin/pg_dump"
pg_restore_binary = "/usr/lib/postgresql/18/bin/pg_restore"
psql_binary = "/usr/lib/postgresql/18/bin/psql"
age_binary = "/usr/bin/age"
require_quiescent = true

[target]
host = "127.0.0.1"
port = 55432
database = "ent3_dev"
username = "ent3_backup"
password_file = "/etc/ent3/backup/pgpass"
```

`expected_filesystem_uuid` and `expected_luks_uuid` are intentionally absent, not guessed or
replaced with placeholders. Operational validation must reject this template until STOR provisioning
records both actual UUIDs. The age recipient, OP-05 role/password, mount acceptance (including
MNT-I04B), and separate operational-backup approval are also outstanding. This template is not
installable or operational; scheduling and deletion stay disabled and operational backup execution
remains disabled.

#### Owner administration configuration readiness

Target path: `/home/user/.config/ent3/recovery/admin.toml`; owner `user:user`, mode `0600`.
The implemented schema requires `socket_path`, `key_id`, and `private_key_file`. The approved values
for the first two are `/run/ent3-recovery/authority.sock` and `owner-ed25519-dev-01`. The private key
remains on encrypted owner-controlled removable media and its actual mounted absolute path is not
yet known. Therefore no complete owner TOML is emitted or installable yet; do not create a partial
file or substitute a guessed path. Once the owner supplies and verifies the media mount path, the
complete file can be assembled without changing the custody decision.

### OP-03D-B5 actual protected-key verification evidence (owner-reported)

The owner reports accepting the actual protected key verification with these independent outcomes:

| Check | Owner-reported result |
|---|---|
| `KEY_ACCEPTANCE` | **PASS** |
| `CFG-C06_STORAGE` | **FAIL** |
| `MNT-I04B` | **NOT_ACCEPTED_BY_THIS_VERIFICATION** |

The owner reports that key metadata, ACLs, authorized service-identity loaders, the recovery and
manifest public fingerprint pins, backup signer private/public key-pair consistency, and all eight
unauthorized private-key read-denial checks passed. The verification script was 32,970 bytes with
SHA-256 `c73a5a5c35ccd416893cb5a6dc8648a12206598b45550382e0759f40b7718775`. These are owner-reported
execution results; this documentation update did not rerun the privileged verification. Private key
contents and private-key hashes were not recorded here.

The storage check failed, but its diagnostics were suppressed; its original failure cause is
unknown and is not inferred. A subsequent owner-approved CFG-C06-D1–D4 correction changed only the
mode of the unmounted `/srv/ent3-backups` directory to `0000`; the observed unmounted-directory
mode discrepancy is resolved. This does not establish that the encrypted volume is mounted or
accepted. STOR-07–12 remain deferred, MNT-I04B remains pending, and operational backups remain
disabled. The owner-reported correction evidence is recorded below. No storage, key, configuration,
database, or service state was changed by this documentation update. `P01-T03` remains
**PARTIAL — ACCEPTANCE PENDING**.

### CFG-C06-D1–D4 unmounted-directory correction (owner-reported)

The owner reports accepting CFG-C06-D1–D4 and STOR-C01–C04 and completing the guarded owner-run
correction. Preflight and post-change checks passed. The unmounted mountpoint is now `root:root`
mode `0000`, inode `33425835`. The underlying `postgres` directory remains `993:980` mode `0700`,
inode `33425836`, with its checked metadata unchanged. Effective UID 993 traversal, listing, write
access, and `postgres` child-stat checks were denied. The correction addressed only unmounted
mountpoint protection; it does not accept a mounted volume, MNT-I04B, operational backups, or
STOR-07–12. `P01-T03` remains **PARTIAL — ACCEPTANCE PENDING**.

## OP-05 database baseline and reconciliation record (planning status)

This addendum consolidates OP-05A, OP-05C1–C4, OP-05D1, and the accepted OP-05D2 design. It
distinguishes owner-reported/read-only operational evidence from proposals and design acceptance.
It records no database mutation, role/ACL/HBA change, migration, backup, or restore.

### Evidence and current database inventory

| Item | Recorded result | Evidence class |
|---|---|---|
| PostgreSQL target | PostgreSQL 18.7; host-published endpoint `127.0.0.1:55432`; database `ent3_dev`; login used for bootstrap inventory `ent3_bootstrap` | OP-05C1–C4 owner-reported read-only verification |
| Persistent cluster identity | `pg_controldata` system identifier `7715809776317497387`; pinned for proposed SQL sessions | Independently obtained operational identity evidence, owner-reported |
| Bootstrap authentication | Protected bootstrap credential passed the accepted metadata/format check; authentication succeeded through the protected file procedure | Owner-reported; no value or digest recorded |
| Direct migrator login | Database CONNECT, CREATE, and TEMPORARY were true; only non-system schema was `public`, owned by `pg_database_owner`; migrator had USAGE and CREATE there | OP-05C4 owner-reported read-only result |
| ENT3 application state | No ENT3 application relations; `ent3` schema absent; Alembic metadata absent | OP-05C3/4 owner-reported read-only results |
| Database inventory | `ent3_dev`, `ent3_test`, `ent3_t03fresh`, and `ent3_t03upgrade` were present in the reported inventory | OP-05D1 accepted read-only baseline |
| Existing roles | Thirteen `ent3_*` roles were returned by the inventory. All twelve existing expected roles matched their recorded attributes. `ent3_recovery_service` and `ent3_backup` were absent. | OP-05D1 accepted role inventory; future-role absence is not a provisioning failure at this stage |
| Memberships | Existing memberships reported with `ADMIN=false`, `INHERIT=false`, `SET=true` | OP-05D1 accepted read-only baseline |
| Database ownership | `ent3_dev` was owned by `ent3_migrator` | OP-05D1 accepted read-only baseline |
| PUBLIC database privileges | `PUBLIC CONNECT` remained on `postgres` and both template databases. `PUBLIC TEMPORARY` remained on the four listed ENT3 databases and `postgres`. | OP-05D1 accepted read-only baseline; see discrepancy correction below |
| `pg_control_system()` | `EXECUTE` was effective through `PUBLIC`; direct migrator login was able to execute it. | OP-05C3/4 and OP-05D1 accepted read-only findings |

The role inventory and privilege results describe the observed cluster at the OP-05D1 check. They
are not authorization to change existing principals, memberships, database ownership, PUBLIC ACLs,
or HBA configuration. The read-only inventory did not establish the presence or absence of
application payload data beyond the explicitly reported relation inventory; it does not waive the
pre-migration backup and restoration gate.

### OP-05 preparation and correction history

- **OP-05A** reviewed the accepted recovery/backup contracts, migration requirements, role boundaries,
  and P01-T04/T05 dependencies. It identified that the recovery role must exist before migration
  `8d3f0b2a1c74` can apply its conditional recovery-service grants.
- **OP-05C1–C4** established the pinned cluster identifier, corrected the host-published versus
  container-internal endpoint distinction, applied read-only SQL session safety requirements, and
  verified bootstrap and direct migrator login behavior without changing privileges. Alembic
  metadata was explicitly reported absent, not invalid.
- **OP-05D1** completed the accepted role, membership, database, schema, object, and effective
  privilege inventory. Its SQL defects were corrected and isolated PostgreSQL 18.7 compatibility
  was reported before the owner accepted the baseline.
- **OP-05D2** is accepted at design level only. DB-REC-C01–C08 require preserving the observed
  baseline, assessing cluster-wide impact before any PUBLIC ACL change, and completing encrypted
  backup plus isolated restoration before any permanent role, ACL, or HBA mutation.

The **DB-PRE-C01–C32** history records successive read-only preflight corrections, not 32 changes to
the live database. The accepted correction history covers protected credential format/metadata and
descriptor-bound reads; independently pinned cluster identity and safe read-only session settings;
complete catalog/effective-privilege coverage; correct Alembic metadata and search-path handling;
startup safety and identity checks for every SQL session; safe handling of absent future roles and
cross-database dependency identifiers; preservation of sensitive-output filtering; accurate SQL
ordering and completion markers; and restoration of the accepted authentication wrapper, credential
stability checks, and full privilege/Alembic inventories in the consolidated procedure. The final
OP-05D1 inventory was accepted only after the standalone summaries carried explicit completion
markers. No credentials, password hashes, or credential digests are reproduced here.

For traceability, the identified later correction groups include: **C07–C14**—independent
`pg_controldata` identity, startup safety settings, all-schema/effective privilege and shared
dependency inventory, correct Alembic search-path and candidate handling, identity gates on each
SQL session, and validation of Alembic relation location/type/ownership; **C15–C20**—committed
credential filenames, ancestor protection, credential metadata/format/stability, descriptor-bound
ACL checks and descriptor-based credential reads; **C21–C26**—sensitive configuration filtering,
host/container endpoint distinction, separate successful session markers, source-based expected-role
comparison, `pg_control_system()` privilege provenance, and qualified SQL ordering expressions;
**C27–C32**—restoration of descriptor-bound authentication checks, effective privilege coverage,
safe absent-future-role handling, complete Alembic/search-path evidence, both session identities, and
validation of failure paths against isolated PostgreSQL 18.7. These describe preparation-command
corrections only; they do not imply any database mutation.

### Proposed requirements versus accepted design

`DB-OP01`–`DB-OP12` are **proposed operational requirements** carried by OP-05 planning. They are
not asserted to be previously committed normative requirements. OP-05D2's accepted design applies
least-privilege and effective-access review to the future recovery and backup roles, database ACLs,
PUBLIC grants, and HBA isolation while preserving existing principals and databases. It does not
authorize execution or make these proposed controls operationally accepted.

The accepted **DB-REC-C01–C08** planning corrections are:

| Correction | Accepted design treatment |
|---|---|
| C01 | Defer revoking PUBLIC EXECUTE on `pg_control_system()` absent separate justification and approval. |
| C02 | Assess the exact cluster-wide ACL impact and preserve existing principals and template-database behavior. |
| C03 | Resolve bootstrap without premature permanent backup-role provisioning: use the existing bootstrap path for the separately authorized encrypted pre-migration backup, subject to complete-read preflight. |
| C04 | Provide the full ordered provisioning sequence, rollback approach, verification matrix, and owner decision gates. |
| C05 | Classify DB-OP01–12 as proposed operational requirements, not previously committed normative requirements. |
| C06 | Complete encrypted backup and isolated restoration before any permanent role, ACL, or HBA change. |
| C07 | Preserve protected restoration evidence after disposable infrastructure cleanup. |
| C08 | Capture separate protected role, ACL, and HBA rollback snapshots; exclude password hashes from the role snapshot. |

### PUBLIC CONNECT discrepancy and correction

An earlier paragraph in this report says read-only catalog verification found `PUBLIC CONNECT`
revoked on every connectable database. That statement describes the **disposable VAL-04 regression
cluster**, not the persistent PostgreSQL cluster on port 55432. OP-05D1 later established that the
persistent cluster still has `PUBLIC CONNECT` on `postgres` and both template databases. The two
records concern different clusters; the earlier wording was too broad and must not be used as live
cluster evidence. Current persistent-cluster status is the OP-05D1 inventory above.

Revocation of `PUBLIC EXECUTE` on `pg_control_system()` is deferred unless a separately justified,
impact-reviewed change is approved. Any future cluster-wide ACL proposal must enumerate the affected
databases, including `postgres`, `template0`, and `template1`, effective principals, application and
maintenance connections, cloning behavior, and required explicit grants. Existing databases,
roles, memberships, and template behavior must be preserved unless each change is separately
approved. No broad `REVOKE` is authorized by this report.

### Accepted OP-05D2 backup-first design and execution boundary

The accepted sequence is: (1) read-only identity and completeness preflight using the existing
bootstrap path, without provisioning `ent3_backup`; (2) create and verify a separately authorized,
encrypted pre-migration backup; (3) restore it into an isolated disposable PostgreSQL environment
and verify the restored database; (4) retain protected restoration evidence outside the disposable
infrastructure and verify that it remains available after cleanup; (5) capture and verify three
separate protected rollback snapshots—role attributes/memberships **without password hashes**,
cluster/database/schema/object ACLs including PUBLIC and template databases, and active HBA files,
includes, and metadata; only then (6) after separate authorization, begin permanent role, ACL, or
HBA changes.

The restoration evidence is to record artifact verification, isolated cluster identity, restore
completion and validation, timestamps, and disposable-resource cleanup, without credentials or
database payload. Rollback snapshots are evidence for reviewed, scoped compensation; they are not
authorization for wholesale restoration over intervening changes. Any rollback must compare the
current state to the snapshot and reverse only the authorized change set.

The `ent3_recovery_service` role must be separately authorized and created before migration
`8d3f0b2a1c74` is applied, so the migration's conditional grants can take effect. Its absence from
the current database is expected before provisioning. `ent3_backup` is not a prerequisite for the
one-off bootstrap backup and must not be provisioned prematurely. Later backup-role provisioning,
ACL changes, and HBA changes each require their own review and authorization after the backup/restore
gate.

### Remaining blockers and acceptance state

| Blocker | Current status |
|---|---|
| Encrypted backup storage and LUKS/STOR work | STOR-07–12 deliberately deferred; encrypted volume absent |
| Age-key custody and usable recipient | External encrypted removable custody remains unresolved/unavailable for the planned operation |
| Pre-migration encrypted backup | Not performed or accepted; bootstrap completeness must be confirmed in the authorized preflight |
| Isolated restoration | Not performed or accepted; must precede permanent database changes |
| Retained restoration evidence | Not yet produced; must survive disposable-cluster cleanup |
| Protected rollback snapshots | Not yet captured; three separate snapshots required before any persistent role/ACL/HBA change |
| MNT-I04B / operational backup acceptance | Pending; operational backup execution remains disabled |
| Permanent database role/ACL/HBA changes and migration | Not authorized or performed; recovery role must precede migration `8d3f0b2a1c74` |
| Owner authorization and execution gates | Separate authorization is required for the one-off backup/restore, snapshot capture, role provisioning, ACL changes, HBA changes, migration, and any activation |

This addendum records accepted planning and previously reported read-only evidence only. It does not
change source, credentials, database state, roles, memberships, ACLs, HBA configuration, storage, or
service state. Operational backups remain disabled and `P01-T03` remains **PARTIAL — ACCEPTANCE
PENDING**.
