# P01-T03 Recovery and Backup Approval Packages

Status: approval package only. Permanent provisioning described here was not performed. Part 4B used
and removed a temporary restricted database login and disposable test signing keys. No permanent key
or identity was provisioned; no backup or restore was run; no application runtime was activated; and
`ent3_dev` was not migrated. `ent3.consume_approval` is restricted to the recovery-service database
role; the application role cannot execute it, and no application runtime is active.

This package refines the earlier proposal in `18_P01_T03_RECOVERY_AUTHORITY_PROVISIONING_PLAN.md`.
The owner selected a dedicated local recovery authority, separate recovery OS identity and credential,
systemd service, independently protected local append-only generation anchor, `/srv/ent3-backups/postgres`,
age encryption to an owner-held offline encrypted removable identity, separate backup-manifest signing
authority, fourteen-day retention, and a read-only `BYPASSRLS` backup role. These are architecture
selections, not provisioning authorization. The anchor is outside the PostgreSQL volume and its
backups, but remains on the workstation. No PostgreSQL cryptographic extension is proposed.

## Owner selections and remaining execution gates

The owner selections above supersede the earlier unresolved alternatives. Proposed paths below are
not established host locations; verify the filesystem, UID/GID availability, mount state, and
permissions before any separately authorized provisioning. Required gates remaining before execution:

1. Verify `/srv/ent3-backups/postgres` is outside the PostgreSQL named volume and meets the owner's
   capacity, filesystem, and access expectations.
2. Select/label the encrypted removable device and mount it at `/mnt/ent3-keyvault` for owner key
   ceremonies and restore drills. The device is not to remain mounted during routine backup.
3. Implement and review the local generation-anchor service, recovery service, database migration,
   and backup-manifest signing service described below.

Until these gates pass and commands are separately authorized, recovery remains blocked and DB-A14
remains pending.

## PACKAGE R1 — Recovery OS identity, filesystem and service provisioning

### Proposed boundary and files

The service runs as a dedicated system identity. It is not the application UID, the login user, or the
rootless Docker daemon identity. It connects to PostgreSQL over loopback using a separate database
credential. It reads a signed state document and local cache; the authoritative generation floor is
obtained from the separate local anchor service on every authorization decision. If the anchor is
unavailable, stale, or cannot prove freshness, the operation fails closed.

| Path | Owner:group | Mode | Purpose |
|---|---|---:|---|
| `/etc/ent3/recovery/` | `root:ent3-recovery` | `0750` | Root-installed service configuration and pinned public key |
| `/etc/ent3/recovery/recovery-ed25519-private.pem` | `ent3-recovery:ent3-recovery` | `0400` | Recovery-state signing key; exclude from all DB backups |
| `/etc/ent3/recovery/recovery-ed25519-public.pem` | `root:ent3-recovery` | `0440` | Public verification material, pinned by service |
| `/etc/ent3/recovery/db-password` | `ent3-recovery:ent3-recovery` | `0400` | DB service credential; never exposed to application |
| `/var/lib/ent3/recovery/` | `ent3-recovery:ent3-recovery` | `0700` | Signed state and nonauthoritative cache; not the generation anchor |
| `/var/lib/ent3/recovery/state.json` | `ent3-recovery:ent3-recovery` | `0600` | Current signed state document |
| `/var/log/ent3/recovery/` | `root:ent3-recovery` | `0750` | Local operational log; authoritative audit is in PostgreSQL and generation ledger |
| `/run/ent3-recovery/` | `ent3-recovery:ent3-recovery-client` | `0710` | Unix socket directory; authorized client group can traverse without listing |
| `/run/ent3-recovery/authority.sock` | `ent3-recovery:ent3-recovery-client` | `0660` | Authenticated local request socket; peer UID and owner signature still gate transitions |
| `/etc/ent3/recovery-anchor/` | `root:ent3-anchor` | `0750` | Anchor service configuration |
| `/var/lib/ent3/recovery-anchor/ledger/` | `ent3-anchor:ent3-anchor` | `0700` | Append-only immutable generation records, outside PostgreSQL volume/backups |
| `/var/lib/ent3/recovery-anchor/ledger/00000000000000000001.json` | `ent3-anchor:ent3-anchor` | `0600` | Example canonical hash-chained generation record; file is never overwritten |
| `/run/ent3-anchor/` | `ent3-anchor:ent3-anchor-socket` | `0710` | Socket directory; authorized recovery-service group may traverse, not list |
| `/run/ent3-anchor/anchor.sock` | `ent3-anchor:ent3-anchor-socket` | `0660` | Local compare-and-advance API; only recovery-service group may connect |

`ent3-anchor` is a separate `nologin` OS identity running a minimal local service. Only that service
can read/write the ledger; `ent3-recovery` gets API access through the peer-credential-checked Unix
socket and cannot edit/truncate the ledger. Each canonical record contains authority ID, strictly
increasing generation, request ID, state digest, exact signed-state bytes, transition, actor, UTC
time, previous-record digest and record digest. A record is written and fsynced under a unique
temporary name, installed with an exclusive hard link, then the directory is fsynced. Startup
validates every filename, canonical record, state digest, sequence and hash-chain link. It removes
only leftover regular temporary records that were never committed; committed generation files are
never truncated, replaced or deleted. A crash after record commit but before the recovery-state
cache write is repaired from the signed state retained in the committed record. `ent3-anchor-socket` grants access to the
anchor socket only; it is not the `ent3-recovery` credential group. The anchor service must never
receive `ent3-recovery` as a supplementary group. The anchor rejects reused/lower generations and
broken hash-chain heads. The local app socket group is not created or used by the current runtime.
When a reviewed app identity exists, its socket API may submit a consumption request, but cannot
submit a “recovery valid” flag, choose a generation/epoch, or activate/deactivate recovery.

### State format and transition rules

`state.json` is UTF-8 canonical JSON (sorted keys, fixed separators, no duplicate keys). It contains
exactly: `format_version`, `authority_id`, `epoch_id`, `previous_epoch_id`, `generation`, `active`,
`transition`, `actor_id`, `authorization_ref`, `backup_id`, `issued_at`, `expires_at`, `key_id`, and
`signature`. UUIDs and timestamps use canonical forms; unknown fields are rejected. The Ed25519
signature covers the canonical serialization without `signature`. The service checks the signature,
pinned key ID, expiry using a trusted clock, current anchor generation and state digest, allowed
transition, and DB current epoch before it requests consumption.

Allowed transitions are `prepare`, `rotate_epoch`, `activate`, and `deactivate`. `rotate_epoch` creates
a fresh random epoch, links the previous epoch, and invalidates every earlier approval. `activate`
requires a completed restore check, the new epoch committed to the DB, and recorded invalidation and
audit evidence. Every transition increments the independently stored generation. State missing,
malformed, expired, inactive, unverifiable, generation-mismatched, anchor-unavailable, or inconsistent
with DB state means deny. There is no offline grace period and no runtime test-provider selection.

The local anchor service must provide an authenticated, append-only compare-and-advance operation over
`(authority_id, generation, state_digest, transition, actor, timestamp)`. It must reject generation
reuse and lower generations. A locally cached response is usable only within the service's configured
short validity interval and must be bound to a unique request nonce; the development proposal requires
an online local-anchor check for each activation and consumption. A signed state or database flag by
itself is not freshness/anti-rollback evidence. The recovery service identity cannot read or modify
the ledger file; the anchor daemon owns it and accepts generation operations only over its restricted
socket.

### Owner-executed host commands (not executed)

Identity and socket-group creation is centralized in the OP-02A canonical matrix and command block
at the end of this package. Use that block for all R1 identities; it supersedes earlier account and
group variants. OP-03 provisions the protected directories, after identity creation and verification.
Key import remains a separate owner-controlled ceremony; no key-generation command is part of OP-02A.

The app-facing socket is not provisioned by these commands. The current service remains closed to the
app until the application identity is separately installed and reviewed.

For runtime socket directories, do not set `RuntimeDirectoryGroup` (unsupported by the host's
systemd 255.4). `RuntimeDirectoryMode=0750` creates the directory under the unit's primary group.
The anchor and recovery socket implementations change their own parent directory to the configured
socket GID and mode 0710 before binding. The signer uses checked `ExecStartPre` chgrp/chmod commands
before socket creation; the daemon sets socket group/mode before listen, so no client permission
window follows listener startup.
Root-controlled tmpfiles.d rules are not used alongside `RuntimeDirectory=` because systemd owns the
runtime directory lifecycle and may reset tmpfiles metadata. The runtime-directory lifecycle and
socket startup/cleanup implementation must be preserved.

After key custody and service software are approved, the owner imports the recovery Ed25519 key
created by an owner-controlled protected key ceremony. Do not generate the permanent key on the
recovery host. Set modes as follows:

```sh
sudo sh -c 'set -eu; key=/etc/ent3/recovery/recovery-ed25519-private.pem; \
  test ! -e "$key"; tmp=$(mktemp /etc/ent3/recovery/.ed25519-private.XXXXXX); \
  trap "rm -f -- \"$tmp\"" EXIT; umask 077; \
  openssl genpkey -algorithm ED25519 -out "$tmp"; chmod 0400 "$tmp"; \
  chown ent3-recovery:ent3-recovery "$tmp"; ln -- "$tmp" "$key"'
sudo sh -c 'set -eu; key=/etc/ent3/recovery/recovery-ed25519-public.pem; \
  test ! -e "$key"; tmp=$(mktemp /etc/ent3/recovery/.ed25519-public.XXXXXX); \
  trap "rm -f -- \"$tmp\"" EXIT; \
  openssl pkey -in /etc/ent3/recovery/recovery-ed25519-private.pem -pubout -out "$tmp"; \
  chmod 0440 "$tmp"; chown root:ent3-recovery "$tmp"; ln -- "$tmp" "$key"'
sudo chown ent3-recovery:ent3-recovery /etc/ent3/recovery/recovery-ed25519-private.pem
sudo chmod 0400 /etc/ent3/recovery/recovery-ed25519-private.pem
sudo chown root:ent3-recovery /etc/ent3/recovery/recovery-ed25519-public.pem
sudo chmod 0440 /etc/ent3/recovery/recovery-ed25519-public.pem
```

The private key must never be readable by `ent3-app`, placed in PostgreSQL, included in backups,
passed in command arguments, or stored in Git. Its creation/import and backup policy remain approval
gates.

Proposed `/etc/systemd/system/ent3-recovery.service`:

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

`service.toml` follows the strict typed schema in the Part 4B section below. It contains absolute
paths, explicit numeric peer UIDs/GIDs and explicit PostgreSQL IP/port/database, but no password or
private key. The DB password is in `/etc/ent3/recovery/db-password`, owned by `ent3-recovery` mode
`0400`, delivered through an owner-controlled secret channel. The local anchor is reached only
through its peer-credential-checked socket. The DB password is not an app credential.
`ProtectSystem=strict` plus narrow explicit write paths limits filesystem writes; deployment review
must confirm that the selected Python runtime and package installation are accessible with
`ProtectHome=yes`. The service uses the local anchor socket; no remote-anchor credential is accepted.

Proposed `/etc/systemd/system/ent3-generation-anchor.service`:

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
```

The authority ID placeholder must be replaced with one owner-approved value shared by recovery
configuration. The anchor implementation sets the runtime parent and socket group/modes before
binding; no environment file or `ExecStartPost` permission changes are required.

Only the anchor daemon has write access to the ledger. The API validates peer UID, serializes
compare-and-advance calls, durably commits before returning, and exposes no delete, truncate, edit, or
replace operation. The anchor daemon receives no recovery DB credential, recovery private signing
key, backup credential, backup private key, or rootless Docker socket access. Its only supplementary
group is the anchor socket-access group.
Owner-run install/start/verification commands for both units:

```sh
sudo systemd-analyze verify /etc/systemd/system/ent3-generation-anchor.service
sudo systemd-analyze verify /etc/systemd/system/ent3-recovery.service
sudo stat -c '%U:%G %a %n' /var/lib/ent3/recovery-anchor \
  /var/lib/ent3/recovery-anchor/ledger /etc/ent3/recovery/recovery-ed25519-public.pem \
  /var/lib/ent3/recovery /var/log/ent3/recovery
sudo stat -c '%U:%G %a %n' /run/ent3-anchor /run/ent3-anchor/anchor.sock \
  /run/ent3-recovery /run/ent3-recovery/authority.sock
sudo systemctl show ent3-generation-anchor.service ent3-recovery.service \
  -p User -p Group -p SupplementaryGroups
sudo systemd-run --wait --collect --pipe --uid=ent3-recovery --gid=ent3-recovery \
  --supplementary-groups=ent3-anchor-socket /usr/bin/test -x /run/ent3-anchor
sudo systemd-run --wait --collect --pipe --uid=ent3-recovery --gid=ent3-recovery \
  --supplementary-groups=ent3-recovery-client /usr/bin/test -x /run/ent3-recovery
sudo stat -c '%U:%G %a %n' /run/ent3-backup-authority \
  /run/ent3-backup-authority/manifest.sock
sudo systemctl show ent3-backup.service ent3-backup-authority.service \
  -p User -p Group -p SupplementaryGroups
sudo systemd-run --wait --collect --pipe --uid=ent3-backup --gid=ent3-backup \
  --supplementary-groups=ent3-backup-authority-socket \
  /usr/bin/test -x /run/ent3-backup-authority
sudo systemctl daemon-reload
sudo systemctl start ent3-generation-anchor.service
sudo systemctl status --no-pager ent3-generation-anchor.service
sudo systemctl start ent3-recovery.service
sudo systemctl status --no-pager ent3-recovery.service
sudo journalctl -u ent3-generation-anchor.service -u ent3-recovery.service \
  --since '10 minutes ago' --no-pager
```

Do not enable autostart until implementation and recovery tests pass. Shutdown order:

```sh
sudo systemctl stop ent3-recovery.service
sudo systemctl stop ent3-generation-anchor.service
sudo systemctl status --no-pager ent3-recovery.service ent3-generation-anchor.service
```

Do not remove the ledger as a service rollback step.

Verification commands after provisioning (owner-executed):

```sh
sudo systemd-analyze verify /etc/systemd/system/ent3-recovery.service
sudo stat -c '%U:%G %a %n' /etc/ent3/recovery \
  /etc/ent3/recovery/recovery-ed25519-private.pem \
  /etc/ent3/recovery/recovery-ed25519-public.pem \
  /var/lib/ent3/recovery /var/log/ent3/recovery
sudo -u ent3-app test ! -r /etc/ent3/recovery/recovery-ed25519-private.pem
sudo -u ent3-app test ! -w /var/lib/ent3/recovery
sudo systemctl daemon-reload
sudo systemctl start ent3-recovery.service
sudo systemctl status --no-pager ent3-recovery.service
sudo journalctl -u ent3-recovery.service --since '10 minutes ago' --no-pager
```

No `ent3-app` identity/group membership is created by this package. The socket remains unavailable to
the app until a separately reviewed application identity and peer-authenticated socket policy exist.
Do not enable service autostart until anchor and database integration tests are accepted. The service
must not access the rootless Docker socket or alter Docker settings.

Shutdown and rollback, after the service has been explicitly deactivated in the anchor and DB:

```sh
sudo systemctl stop ent3-recovery.service
sudo systemctl status --no-pager ent3-recovery.service
sudo rm -f /etc/systemd/system/ent3-recovery.service
sudo systemctl daemon-reload
```

Removal of identity, signing key, state, logs, or DB records is a separate destructive owner action;
do not include it in routine rollback. Recovery must remain inactive if the service is stopped or
removed.

### R1 verification and assumptions

Verify service UID/GID, file modes, private-key unreadability to app, socket peer credentials, service
hardening, anchor compare-and-advance, key ID pinning/rotation, invalid-state rejection, restart
behavior, and DB unavailable behavior. After recovery-service restart, reread anchor and signed state;
never restore a cached active Boolean. The local anchor protects against the app identity and ordinary
database-volume restore/replay only while the host and anchor filesystem remain intact. A privileged
host/root compromise can modify the anchor ledger, replace its service binary, or roll back both
recovery state and anchor. A complete workstation image/disk rollback also rolls back the local
generation floor. This local anchor does not provide hardware- or remote-grade anti-rollback and must
not be represented as protection against those threats. Matching anchor generation and state digest do
not prove that the database has not been rolled back to an older snapshot from the same generation and
epoch. Such a snapshot can restore previously consumed approvals or omit later revocation/audit rows
while still matching the local anchor. This architecture cannot detect an unauthorized same-generation
database rollback. Controlled restoration therefore requires, before the restore: owner-authorized
recovery deactivation, durable advancement of the independently stored anchor generation, a fresh
epoch rotation, and invalidation of all pre-restore approvals. After restore, the controlled DB epoch
update and invalidation evidence must be verified before an explicit owner-authorized reactivation at a
further anchor generation. If the sequence is bypassed, recovery remains blocked. Recovery service
compromise, anchor service compromise, recovery signing-key theft, PostgreSQL superuser compromise,
and trusted-clock failure remain trust assumptions. A privileged host compromise can rewrite the
local ledger; a complete workstation image/disk rollback can roll back both the anchor and DB and is
not prevented by this local design.

## PACKAGE R2 — Trusted recovery service and database authorization integration

### Database role and controlled-operation plan

Use separate PostgreSQL principals:

| Role | Type | Access |
|---|---|---|
| `ent3_recovery_ops` | `NOLOGIN`, dedicated function owner | Minimum RLS-scoped read/write on recovery epoch, replay tombstone, and security-audit relations required by recovery procedures; owns fixed SQL `SECURITY DEFINER` operations |
| `ent3_recovery_service` | `LOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`, `NOBYPASSRLS` | `CONNECT`, schema `USAGE`, `EXECUTE` on named recovery/consume operations, and only the socket-access group needed for the local anchor; no direct table DML or capability-role membership |
| `ent3_app` | existing restricted runtime role | No `EXECUTE` on successful `consume_approval` or recovery activation/rotation functions; cannot read recovery credential or private key |

The present `ent3_recovery` NOLOGIN role has direct table grants. The integration migration must revoke
those grants and install narrow operation ownership/policies before this plan is activated. Likewise,
revoke `EXECUTE` on the successful consumption path from `ent3_app`. Do not grant the service raw
`INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, `CREATE`, `BYPASSRLS`, ownership, or `SET ROLE` access.

The controlled migration adds `authority_generation bigint NOT NULL`, `authority_state_digest
bytea`, and `authority_active boolean NOT NULL DEFAULT false` to the current recovery-state record (or
an equivalent singleton relation), with a 32-byte digest constraint and fail-closed defaults. It
adds an RLS policy for `ent3_recovery_ops` only. Existing approval rows continue to bind to
`issued_restore_epoch`; the service checks that value against the locked current epoch.

Proposed owner-run role skeleton after review (password delivered separately, never embedded in SQL or
shell history):

```sql
CREATE ROLE ent3_recovery_ops NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
  NOINHERIT NOREPLICATION NOBYPASSRLS;
CREATE ROLE ent3_recovery_service LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
  NOINHERIT NOREPLICATION NOBYPASSRLS;
GRANT CONNECT ON DATABASE ent3_test TO ent3_recovery_service;
GRANT USAGE ON SCHEMA ent3 TO ent3_recovery_service;
REVOKE ALL ON ALL TABLES IN SCHEMA ent3 FROM ent3_recovery_service;
REVOKE ALL ON SCHEMA ent3 FROM ent3_recovery_service;
GRANT USAGE ON SCHEMA ent3 TO ent3_recovery_service;
```

The production SQL migration, not an interactive owner session, must create and own fixed operations,
fully qualify every relation/function, use a hardened `search_path` (`pg_catalog, ent3`), reject
PUBLIC execution, validate typed/bounded arguments, enforce a `session_user = 'ent3_recovery_service'`
check, and grant exact signatures only to the recovery service. Proposed operation names are:

- `ent3.lock_recovery_state()` returns `(restore_epoch uuid, authority_generation bigint,
  authority_state_digest bytea, authority_active boolean)` and locks the singleton/current row until
  transaction end. It has no caller-controlled state arguments.
- `ent3.record_recovery_transition(p_transition_id uuid, p_signed_state bytea,
  p_anchor_record_digest bytea)` stores bounded signed-state bytes and the local anchor head digest
  after the trusted recovery service has verified both. It accepts no caller-supplied validity Boolean
  or free-form audit event.
- `ent3.apply_recovery_transition(p_transition_id uuid)` consumes a bounded transition record
  previously written by the authenticated recovery-service path and derives the new epoch,
  generation, state digest, and active state from that record. It accepts no caller-supplied
  `active`/validity Boolean or arbitrary evidence JSON.
- Existing `ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint)`
  is replaced with the approved implementation; it revalidates current scope, principal and
  membership freshness, approver authority, policy version, action attempt, approval revision,
  expiry, revocation, idempotency and recovery epoch, then persists consumption, transition and
  controlled audit evidence in one transaction.
- `ent3.reconcile_approval_consumption(text,uuid,text,bytea)` is a read-only, scope-bound
  reconciliation operation for an ambiguous database commit. It returns historical evidence only
  when the durable consumption and its authoritative allow-audit row both exist; it cannot create a
  consumption or a fresh execution permit.
- `ent3.verify_recovery_transition(uuid)` derives lifecycle verification from committed database
  state, records the verification evidence, and does not accept a caller-supplied validity Boolean.
- `ent3.recovery_activation_ready()` returns a database-derived readiness result only when the
  current epoch is verified and inactive. The transition coordinator calls it before an activation
  can advance the independent anchor.

The service receives `EXECUTE` only on the seven fixed service functions listed above. The migration revokes the existing
app grant using the installed signature:

```sql
REVOKE ALL ON FUNCTION ent3.consume_approval(
  text, uuid, uuid, uuid, text, text, text, text, text, bytea, text, bigint
) FROM PUBLIC, ent3_app;
GRANT EXECUTE ON FUNCTION ent3.lock_recovery_state() TO ent3_recovery_service;
GRANT EXECUTE ON FUNCTION ent3.record_recovery_transition(uuid, bytea, bytea)
  TO ent3_recovery_service;
GRANT EXECUTE ON FUNCTION ent3.apply_recovery_transition(uuid) TO ent3_recovery_service;
GRANT EXECUTE ON FUNCTION ent3.consume_approval(
  text, uuid, uuid, uuid, text, text, text, text, text, bytea, text, bigint
) TO ent3_recovery_service;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA ent3 FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE ent3_migrator IN SCHEMA ent3
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE ent3_approval_mutator IN SCHEMA ent3
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE ent3_audit_writer IN SCHEMA ent3
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE ent3_recovery_ops IN SCHEMA ent3
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
```

The current consumption migration installs `lock_recovery_state`,
`consume_approval`, and `reconcile_approval_consumption` as `SECURITY DEFINER` functions owned by
`ent3_recovery_ops`; the audit-writing helper remains owned by `ent3_audit_writer`. Each installed
service endpoint has `REVOKE ALL ... FROM PUBLIC` and validates `session_user`. The controlled
record/apply recovery-transition functions remain a separate unimplemented part of R2. The owner
roles receive only the table rights needed by their functions. The service role gets no direct grants
on `restore_epochs`, `approval_replay_tombstones`, approvals, audit, or transition tables.
Consumption transition/audit rows are derived from database records, never arbitrary caller JSON.

PostgreSQL does not verify Ed25519 or the local ledger itself in this selected architecture. It trusts
the authenticated `ent3_recovery_service` database principal to verify both before it records a
transition and invokes consumption. The application role, backup role, `PUBLIC`, and unrelated DB
roles cannot call these functions. Compromise of the recovery service or its credential is therefore
inside the trusted computing base.

Backup-role function-execution verification is mandatory after the backup role and recovery functions
are provisioned. `PUBLIC` is a PostgreSQL pseudo-role of which every role is a member, so checking
only explicit memberships is insufficient. Run this query as a read-only database auditor; it must
return zero rows:

```sql
SELECT p.oid::regprocedure AS executable_sensitive_function
FROM pg_catalog.pg_proc AS p
JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
WHERE n.nspname = 'ent3'
  AND (p.proname LIKE '%approval%' OR p.proname LIKE '%recovery%'
       OR p.proname LIKE '%restore_epoch%')
  AND pg_catalog.has_function_privilege('ent3_backup', p.oid, 'EXECUTE');
```

Also verify the role has no capability-role membership (expected zero rows):

```sql
SELECT r.rolname AS inherited_role
FROM pg_catalog.pg_roles AS r
WHERE r.rolname IN ('ent3_app', 'ent3_approval_mutator', 'ent3_recovery',
                    'ent3_recovery_ops', 'ent3_recovery_service', 'ent3_migrator')
  AND pg_catalog.pg_has_role('ent3_backup', r.oid, 'MEMBER');
```

The role receives no direct or inherited execute grant, including through `PUBLIC`, on approval
mutation, approval consumption, recovery activation, epoch rotation, or recovery-state functions.
`BYPASSRLS` only bypasses row policies; it grants no function execution or table write privilege.
These SQL checks have not been run: `ent3_backup` and recovery-authority functions are not provisioned,
and provisioning is outside this authorization. The current migration source explicitly revokes PUBLIC
execution for `transition_approval`, `consume_approval`, and controlled audit functions. The new
recovery operations require the same revocation and the query above before acceptance.

These are API names, not currently installed functions. Transition evidence is created only from
database-persisted approval/transition records and an authorized transition ID; the caller cannot
submit arbitrary audit JSON or a trusted `recovery_valid` Boolean. Audit rows are append-only and
the audit function derives them from authoritative rows. Recovery and consume functions use no
dynamic SQL. Every function has `REVOKE ALL ... FROM PUBLIC`; only the service role gets the exact
`EXECUTE` grant. The application cannot call the success path directly through SQL.

### Authorization flow, freshness, restore, and races

1. Initial activation begins inactive. The owner authorizes a `prepare` transition; under the DB row
   lock, the service advances the local anchor to the new generation in inactive state, writes the
   bounded transition record, then calls `apply_recovery_transition(transition_id)` to persist the
   new epoch and invalidation/audit evidence, and commits. A separate activation transaction
   re-locks the row, confirms the exact anchor head and completed checks, advances the anchor to active,
   writes the matching DB active generation, and commits. Any failure/mismatch leaves the two states
   inconsistent and consumption blocked; reconciliation must restore a matching inactive state before
   retry. No single database flag enables recovery.
2. An app submits the exact action-attempt request over an authenticated Unix socket. The service
   authenticates the peer UID and independently validates trusted principal evidence against the
   configured identity issuer/key material; it does not trust app-supplied identity/authority
   freshness Booleans. It does not expose a generic “valid recovery” API.
3. The service fetches the latest signed state from its trusted store, verifies Ed25519, expiry,
   authority/key IDs and canonical format, then performs an online read/compare against the local
   monotonic anchor. It rejects stale state and any mismatch between the anchor, state, and current DB
   epoch/generation. The service submits the exact approved request using its separate DB credential.
4. The service opens one DB transaction and calls a controlled `lock_recovery_state()` operation,
   which locks the singleton row and holds the lock through commit. Only after acquiring that lock
   does the service query the local anchor. It compares current epoch, generation, state digest
   and active status, then calls the controlled consume function in that same transaction. The
   consume function validates database time, approval epoch, revocation/revision/expiry, membership,
   authority freshness, policy, action attempt and idempotency, and atomically writes consumption,
   transition and audit evidence. The service cannot pass an arbitrary Boolean to skip these checks.
5. Deactivation/revocation follows the same lock-first protocol: acquire the DB row lock, advance the
   anchor to the new inactive generation while retaining the lock, update DB state and evidence, then
   commit. Thus consumption and revocation serialize on the same row. If consumption got the lock
   first, it commits before revocation can advance the anchor. If revocation got it first, every later
   consumption reads the inactive or changed anchor and denies. A network or commit failure after the
   anchor advances leaves anchor/DB inconsistent; the service fails closed and reconciles before any
   activation. It never acknowledges revocation until both the anchor and DB update are durable. A
   service outage means no consumption and no successful revocation acknowledgement.
6. On recovery-service restart, re-fetch the anchor and state; do not trust memory/cache. On DB restart,
   every consume again validates anchor and DB epoch. An older backup may have the same generation and
   epoch as the current anchor if no authority transition occurred between that snapshot and the
   rollback; the local anchor cannot detect that unauthorized same-generation rollback. Controlled
   restore therefore requires deactivation, an anchor generation advance outside the DB backup,
   fresh epoch rotation, and invalidation of all pre-restore approvals before the restore. Afterward,
   controlled DB reconciliation records the fresh epoch and invalidation evidence; explicit
   owner-authorized activation advances the anchor again. Recovery remains inactive if any step or
   evidence is missing. This procedure does not protect against privileged host compromise or complete
   workstation rollback.
7. Every anchor transition must be performed by the trusted service using this lock-first
   protocol. Direct anchor-administrator changes are break-glass operations: stop consumption, make
   the DB unavailable to the service, update the anchor, then reconcile DB state before reopening
   service access. Replaying a once-valid signed state fails because the local anchor ledger has
   advanced and will not return a lower generation/state digest. A signature alone is not
   anti-rollback. If the anchor cannot prove its current head, DB restore freshness cannot be
   established and runtime remains blocked.

Direct SQL by `ent3_app` fails because it lacks `EXECUTE` and cannot authenticate as
`ent3_recovery_service`. Compromised application credentials may submit malicious requests to the
service, but the service verifies identity evidence and the DB operation validates approval and exact
action binding. Compromise of the recovery service process, its DB credential, DB superuser, anchor,
or signing key can authorize malicious state; these remain explicit trusted-computing-base
assumptions. Expired authorization denies on service validation and database-time check. Do not retry
an ambiguous commit as a new effect; resolve the durable idempotency record first.

### R2 acceptance checks

Use a separately provisioned isolated test authority only in test configuration. It must not be
selectable by deployed runtime. Verify service login grants, app direct-SQL rejection, no table DML,
function ownership/search path/PUBLIC privileges, forged input and audit-fabrication rejection,
missing/invalid/stale anchor denial, service restart, DB restart, old-backup epoch mismatch,
revocation/consume lock ordering, concurrent single-use consumption on independent connections,
and rollback after audit failure. Synthetic authority results are interface/transaction evidence only;
they do not accept a real recovery-authority integration or authorize development runtime activation.

## PACKAGE B1 — Encrypted backup and isolated restore provisioning

### B1-C01–B1-C07 corrections (Part 3 implementation)

| Correction | Required control and implementation status |
|---|---|
| B1-C01 — effective database access | The backup login is `NOINHERIT`, has no memberships, owns no objects, and receives `BYPASSRLS` only to make a complete read-only dump. Because `BYPASSRLS` is cluster-wide, it is accepted only with no effective connection to any other connectable database, no effective writes, and no effective ENT3 function execution. `PUBLIC CONNECT` and inherited grants are included in the effective-privilege review. The runtime profile verifier fails closed on any mismatch. |
| B1-C02 — complete publication | All encrypted artifacts, detached signature, hashes, and set index are staged under a private directory on the destination filesystem, checked, fsynced, and published by one directory rename. Failures remove only the job's staging directory; a prior published set is preserved. |
| B1-C03 — consistent measurements | The helper measures the exact exported PostgreSQL snapshot passed to `pg_dump`; the exporter remains open through dump completion. The initial drill requires the application runtime to be stopped and `require_quiescent = true`, which rejects other client backends. |
| B1-C04 — offline age identity | The owner labels and encrypts the removable identity device on a separately controlled ceremony machine, records custody and key fingerprint out of band, verifies the identity can decrypt a synthetic artifact, unmounts it, and stores it offline in owner-controlled custody. It is mounted only for an authorized isolated restore drill, never exposed to backup or signer identities, and unmounted after verification. The restore host is a disposable PostgreSQL 18 instance with a separately approved endpoint, scratch DB, roles, tmpfs workspace, and runtime disabled. |
| B1-C05 — explicit targets and restore fidelity | Every source and restore connection specifies host, port, database, and username. The helper rejects ambient libpq defaults and unapproved tuples. Restore preserves owner, ACL, RLS policy, and function ownership metadata; no `--no-owner`, `--no-acl`, or row-security bypass option is permitted. |
| B1-C06 — scratch isolation first | The restore operator creates a nonce-named disposable database from `template0`, revokes `PUBLIC CONNECT`, grants only the explicit restore and object-owner roles, and verifies effective database access before decrypting or restoring sensitive content. Application/runtime roles remain disconnected and inactive. |
| B1-C07 — utilities and temporary storage | Runtime preflight requires PostgreSQL 18 `pg_dump`, `pg_restore`, and `psql`, plus `age`; it checks versions before work. Python supplies hashing and locking. The restore helper verifies a real tmpfs mount and free capacity for the manifest-declared plaintext dump plus margin. `age-inspect`, `sha256sum`, shell `flock`, and OpenSSL are not backup-runtime dependencies. No packages are installed by this implementation. |

The software and synthetic tests implement these controls; no permanent identities, signer service,
age identity, actual backup, or restore was provisioned or exercised. Database-wide role verification
against the eventual dedicated backup login remains a provisioning acceptance gate.
Read-only host utility inspection on 2026-12-05 found `age`, `pg_dump`, and `pg_restore` unavailable;
the available `psql` reported PostgreSQL 16.15. A newer OP-03A-R1 inspection on 2026-12-06 found all
four required executable paths present, including the PostgreSQL 18 client paths and `/usr/bin/age`.
Path presence does not verify installed versions, provenance, or the backup runtime preflight.

### Exact proposed paths, tools, roles and keys

The owner-selected development destination is `/srv/ent3-backups/postgres`. OP-03A-R1 verified it is
outside both the PostgreSQL volume path `/home/user/.local/share/docker/volumes/ent3_ent3_pgdata/_data`
and the Git root `/home/user/projects/ent3`; all resolve on the same `/dev/nvme1n1p2` ext4 filesystem
mounted at `/`. This is conditionally accepted for the initial development encrypted backup and
isolated restoration drill only, subject to owner acceptance of the same-disk failure domain, a
pre-operation capacity check, and directory owner/mode verification. The verified available space was
2,768,460,345,344 bytes at inspection; the value changes over time. The root filesystem is persistent
across reboot, but no disk-encryption layer was visible in the read-only block-device inventory.
The owner must verify the installed age-encryption workflow protects every published backup artifact
at rest. This same-host copy does not protect against disk, host, or site loss. A future backup policy
must add an independent storage failure domain.

Proposed destination owner is `ent3-backup:ent3-backup`, root directory mode `0700`, per-set directory
mode `0700`, and encrypted artifacts/metadata mode `0600`.
Retention is 14 days, subject to an owner-controlled hold. The backup helper streams `pg_dump` directly
to `age`; it stages the ciphertext, signed/encrypted manifest, detached signature and checksums in one
private directory, fsyncs the complete set, then atomically renames that directory into its published
name. It never writes dump plaintext to disk.

The helper verifies PostgreSQL 18 client utilities (`pg_dump`, `pg_restore`, `psql`) and `age` before
starting. At each run, the owner records destination free bytes and inode availability, compares
free capacity with expected database growth and retained encrypted-set sizes, and confirms the
configured reserve. After publication, record each set's byte size and update the growth trend. Stop
before backup if free space/inodes fall below the owner-approved reserve; set a specific reserve
before the first run. Python's `hashlib` provides SHA-256, Python `fcntl.flock` provides job exclusion, and the
project's pinned `cryptography` dependency provides Ed25519 key loading and verification. `age-keygen`
is used only on the owner's offline key-ceremony machine. `sha256sum`, `flock`, OpenSSL, and
`age-inspect` are not backup-runtime dependencies. Do not install tools as part of this package; record
and review their resolved paths, versions and hashes before owner provisioning.

`ent3_backup` is a dedicated `LOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`,
`NOINHERIT`, `BYPASSRLS` role with `CONNECT` only to the explicitly selected backup database, schema
`USAGE`, and `SELECT` on the approved dump relations/sequences. `BYPASSRLS` is cluster-wide: the role
must own no object, have no role memberships (including `SET ROLE` paths), receive no write grants,
and have no effective function `EXECUTE` grants in `ent3`. PostgreSQL includes `PUBLIC` in effective
privilege checks; `REVOKE CONNECT ... FROM ent3_backup` cannot override `PUBLIC CONNECT`. Before the
login is created, inventory all databases and effective connections, preserve the reviewed access
needed by existing principals, revoke `CONNECT` from `PUBLIC` on non-target databases, and explicitly
grant `CONNECT` back only to their approved principals. Revoke `PUBLIC CONNECT` on `template1` before
future databases are cloned from it. Verify the backup login's effective database set contains exactly
the approved target and inspect `pg_has_role`, `has_function_privilege`, object ownership and direct
table rights. If existing access cannot be preserved through reviewed explicit grants, stop before
creating the login. Silently using `--enable-row-security` is not acceptable because it can omit rows.

The age recipient public key is installed read-only for `ent3-backup`. The age identity/private key is
generated and held by the owner on offline encrypted removable storage mounted at
`/mnt/ent3-keyvault` only for key ceremonies or restore drills; it is never stored on the database
host. A separate local `ent3-backup-authority` identity and signer service holds the backup-manifest
signing key at `/etc/ent3/backup-authority/manifest-ed25519-private.pem`, mode `0400`. The backup
process can submit manifest bytes to the signer socket but cannot read the private key. The
verification public key is pinned in owner-controlled storage. Neither key is reused for recovery
signing or age decryption. Key rotation retains old decryption keys until every retained backup using
them has expired or been re-encrypted and independently verified.

### Owner-executed setup templates (not executed)

Use the OP-02A identity matrix and creation commands for both backup identities and the
`ent3-backup-authority-socket` group. OP-03 provisions these paths separately after identity
verification. The backup root must be private because `BackupConfig.validate_runtime()` rejects
group/other access; the backup config directory is readable by the `ent3-backup` primary group.
`ent3-backup-client` is not required: the primary group supplies the needed config-directory access,
and the backup root is private to the service account.

Use the complete non-destructive directory preflight and creation block in
`20_OP_03A_PROTECTED_FILESYSTEM_AND_SERVICE_PREPARATION.md`, section 7. It creates the backup root
with the approved `ent3-backup:ent3-backup` mode `0700`; do not create `/var/lib/ent3/backup/tmp`, as
the committed helper stages on the destination filesystem itself.

Before creating those paths, the owner verifies the selected filesystem and effective permissions:

```sh
findmnt -T /srv/ent3-backups/postgres
stat -c '%U:%G %a %n' /srv /srv/ent3-backups /srv/ent3-backups/postgres
namei -l /srv/ent3-backups/postgres
rtk docker volume inspect ent3_ent3_pgdata
```

Owner unlocks/mounts the encrypted removable storage at `/mnt/ent3-keyvault` on a separate offline
machine, then generates the age identity there, not on the database host:

```sh
umask 077
age-keygen -o /mnt/ent3-keyvault/ent3-postgres-backup.agekey
age-keygen -y /mnt/ent3-keyvault/ent3-postgres-backup.agekey \
  > /mnt/ent3-keyvault/ent3-postgres-backup.recipient
```

Owner transfers only `ent3-postgres-backup.recipient` to the host using the approved config channel,
then installs it as `/etc/ent3/backup/age-recipient.txt`, root-owned and `0444`:

```sh
sudo install -o root -g root -m 0444 /APPROVED_STAGING_PATH/ent3-postgres-backup.recipient \
  /etc/ent3/backup/age-recipient.txt
```

The private identity remains offline and owner-controlled. Verify the encrypted volume is mounted before key access and
unmount it after the owner ceremony. The removable-device identity/label and encryption unlock
procedure are owner-controlled; these commands do not format or unlock a device.

The dedicated `ent3-backup-authority` identity and socket group are created by the OP-02A commands.
After OP-03 creates and verifies the paths, generate a different Ed25519 key only after separate
provisioning approval. The parent directory stays root-controlled; only the signer identity can read
the key:

```sh
sudo install -d -o root -g ent3-backup-authority -m 0750 /etc/ent3/backup-authority
sudo install -d -o ent3-backup-authority -g ent3-backup-authority -m 0700 \
  /var/lib/ent3/backup-authority
sudo install -d -o ent3-backup-authority -g ent3-backup-authority-socket -m 0710 \
  /run/ent3-backup-authority
sudo sh -c 'set -eu; key=/etc/ent3/backup-authority/manifest-ed25519-private.pem; \
  test ! -e "$key"; tmp=$(mktemp /etc/ent3/backup-authority/.manifest-private.XXXXXX); \
  trap "rm -f -- \"$tmp\"" EXIT; umask 077; \
  openssl genpkey -algorithm ED25519 -out "$tmp"; chmod 0400 "$tmp"; \
  chown ent3-backup-authority:ent3-backup-authority "$tmp"; ln -- "$tmp" "$key"'
sudo sh -c 'set -eu; key=/etc/ent3/backup/manifest-ed25519-public.pem; \
  test ! -e "$key"; tmp=$(mktemp /etc/ent3/backup/.manifest-public.XXXXXX); \
  trap "rm -f -- \"$tmp\"" EXIT; \
  openssl pkey -in /etc/ent3/backup-authority/manifest-ed25519-private.pem -pubout -out "$tmp"; \
  chmod 0440 "$tmp"; chown root:ent3-backup "$tmp"; ln -- "$tmp" "$key"'
sudo chown ent3-backup-authority:ent3-backup-authority \
  /etc/ent3/backup-authority/manifest-ed25519-private.pem
sudo chmod 0400 /etc/ent3/backup-authority/manifest-ed25519-private.pem
sudo chown root:ent3-backup /etc/ent3/backup/manifest-ed25519-public.pem
sudo chmod 0440 /etc/ent3/backup/manifest-ed25519-public.pem
```

The signer service accepts requests only from the `ent3-backup` UID over its local socket, signs a
bounded canonical manifest, and returns a detached signature. Copy/pin the public key in
owner-controlled storage before the first backup. This separates signing-key read access from the
backup process; because both services run on one workstation, privileged host compromise can still
replace the signer or invoke its socket. A compromised backup process can ask the signer to attest
to false manifest contents unless the signer independently validates the dump; the initial
development signer authenticates the manifest producer, not database correctness.

Proposed `/etc/systemd/system/ent3-backup-authority.service`:

```ini
[Unit]
Description=ENT3 backup manifest signing authority

[Service]
Type=simple
User=ent3-backup-authority
Group=ent3-backup-authority
SupplementaryGroups=ent3-backup-authority-socket
ExecStart=/opt/ent3/venv/bin/ent3-backup-authority serve --config /etc/ent3/backup-authority/service.toml
ExecStartPre=/usr/bin/chgrp ent3-backup-authority-socket /run/ent3-backup-authority
ExecStartPre=/usr/bin/chmod 0710 /run/ent3-backup-authority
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
```

The service creates `/run/ent3-backup-authority/manifest.sock` as
`ent3-backup-authority:ent3-backup-authority-socket` mode `0660` before calling `listen()`, authenticates
the peer UID, and accepts only bounded canonical JSON manifests. The two `ExecStartPre` commands set
the RuntimeDirectory group/mode to socket GID 976/0710 before the service starts; they run as the
directory-owning signer identity with GID 976 supplementary membership. Failure prevents daemon
startup. Do not use `ExecStartPost` to change socket access after the listener has started. Install,
start, verification, and stop commands are the R1 systemd sequence substituting
`ent3-backup-authority.service`; keep it disabled until the signer implementation and
negative tests exist.

DB role is provisioned through reviewed migrations or owner DB administration, then password is set
interactively using `\password ent3_backup` in a protected `psql` session. Do not put a password in
SQL source, shell arguments, environment dumps, or Git. Deliver the credential to
`/etc/ent3/backup/pgpass` owned by `ent3-backup:ent3-backup`, mode `0400`, with exact entry
`127.0.0.1:55432:<approved_database>:ent3_backup:<secret>`; libpq `PGPASSFILE` points there. Server-side
credential rotation and file replacement must be coordinated without printing the secret.

The reviewed SQL grant shape is below. First snapshot and review the current database ACLs and
principal-to-database connections. Revoke `PUBLIC CONNECT` on each non-target database only after
recording and explicitly re-granting the reviewed connections needed by bootstrap, migration,
application and maintenance identities. Never rely on a membership or `PUBLIC` grant for
`ent3_backup` isolation:

```sql
CREATE ROLE ent3_backup LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
  NOINHERIT NOREPLICATION BYPASSRLS;
REVOKE CONNECT ON DATABASE ent3_test FROM PUBLIC;
GRANT CONNECT ON DATABASE ent3_test TO ent3_backup;
GRANT USAGE ON SCHEMA ent3 TO ent3_backup;
GRANT SELECT ON ALL TABLES IN SCHEMA ent3 TO ent3_backup;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA ent3 TO ent3_backup;
ALTER DEFAULT PRIVILEGES FOR ROLE ent3_migrator IN SCHEMA ent3
  GRANT SELECT ON TABLES TO ent3_backup;
ALTER DEFAULT PRIVILEGES FOR ROLE ent3_migrator IN SCHEMA ent3
  GRANT SELECT ON SEQUENCES TO ent3_backup;
```

Replace `ent3_test` only with the separately approved backup database. Before creating the login,
generate and review the effective database ACL transition for every connectable database. Revoke
`PUBLIC CONNECT` on each non-target database and explicitly restore approved non-backup principals;
also revoke it on `template1` so newly cloned databases do not inherit broad connection access.
Because `BYPASSRLS` is cluster-wide, do not grant role membership, object ownership, schema `CREATE`,
table writes, or `EXECUTE` on `ent3` functions. Keep function `PUBLIC EXECUTE` revoked for relevant
ENT3 functions and explicitly grant application/service operations to their reviewed roles. Do not
run a blanket revoke unless required runtime grants have been inventoried and restored explicitly.
If migrations create objects as an owner other than `ent3_migrator`, record corresponding default
`SELECT` grants for that owner.

Verify the backup login has exactly one effective database connection, after accounting for
`PUBLIC`, inherited memberships, `datallowconn`, and all database ACLs:

```sql
SELECT d.datname
FROM pg_catalog.pg_database AS d
WHERE d.datallowconn
  AND pg_catalog.has_database_privilege('ent3_backup', d.oid, 'CONNECT');
```

Also verify that it has no role memberships, owns no database/schema/table/function, has no table
write privilege, and has no effective function execution. `has_function_privilege` includes
`PUBLIC` and inherited role grants:

```sql
SELECT r.rolname
FROM pg_catalog.pg_roles AS r
WHERE r.rolname <> 'ent3_backup'
  AND pg_catalog.pg_has_role('ent3_backup', r.oid, 'MEMBER');

SELECT p.oid::regprocedure
FROM pg_catalog.pg_proc AS p
JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
WHERE n.nspname = 'ent3'
  AND pg_catalog.has_function_privilege('ent3_backup', p.oid, 'EXECUTE');

SELECT c.relname, p.privilege_type
FROM pg_catalog.pg_class AS c
JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
CROSS JOIN (VALUES ('INSERT'), ('UPDATE'), ('DELETE'), ('TRUNCATE')) AS p(privilege_type)
WHERE n.nspname = 'ent3' AND c.relkind IN ('r', 'p')
  AND pg_catalog.has_table_privilege('ent3_backup', c.oid, p.privilege_type);
```

### Backup and authenticated metadata procedure

`ent3-backup create --config /etc/ent3/backup/backup.toml` is the reviewed one-shot interface. It is not
scheduled or enabled by this package. The protected TOML file contains explicit source host, port,
database and username; set `target.password_file = "$PGPASSFILE"` so systemd `LoadCredential` supplies
the mode-`0400` secret file through the path variable. The process never reads `PGPASSWORD`. The file
also names the owner-only destination, read-only age-recipient file, signer socket, pinned public-key file and key
fingerprint. The helper does not fall back to ambient `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, or
`PGPASSWORD` values.

Before a job, the helper verifies required utility availability and PostgreSQL 18 client versions,
validates the explicit target against the approved host/port/database tuple, checks the destination
directory and credentials file, verifies the public-key pin, and takes a nonblocking Python `flock`
lock. For the initial drill, `require_quiescent = true`: the helper opens a repeatable-read, read-only
transaction and refuses the snapshot if any other client backend is connected. The owner must also
verify the application runtime is stopped and will remain stopped for the drill. The transaction
exports one PostgreSQL snapshot; all row counts/checksums are measured under it, and `pg_dump` imports
the same snapshot using `--snapshot`. The exporter remains open until the dump and measurements finish.

The helper streams `pg_dump --format=custom --file=-` directly to `age --encrypt`; neither dump
plaintext nor manifest plaintext is written to a file. It does not use `--no-owner`, `--no-acl`, or
`--enable-row-security`: the backup must retain original ownership, grants, forced-RLS policies,
function ownership and complete table contents. The manifest is a bounded canonical JSON record with
backup UUID, explicit database endpoint, server version, Alembic revision, UTC interval, snapshot mode,
dump ciphertext size/SHA-256, recipient fingerprint, pinned signer key ID, PostgreSQL/age client
versions, successful exit statuses, and deterministic row counts/checksums for tasks, approvals,
consumptions, audit, replay tombstones, lifecycle events and outbox deliveries.

The helper sends only canonical manifest bytes to the signer socket. The signer validates the full
manifest schema and bounds, obtains the kernel peer UID, requires the dedicated `ent3-backup` UID, and
signs with its protected Ed25519 key. The backup process verifies the detached signature against its
separate pinned public key before encrypting the manifest to the age recipient. The signer has no age
identity, database credential, recovery credential or recovery signing key. The signature authenticates
the manifest producer and bytes; it does not independently prove dump correctness.

Each run stages the encrypted dump, its checksum, encrypted manifest, its checksum, detached signature
and bounded set index in a private `0700` directory on the destination filesystem. It fsyncs artifacts
and staging metadata, verifies hashes/signature again, and publishes the entire directory with one
same-filesystem rename. Existing backup IDs are never overwritten. On failure it removes only its own
incomplete staging directory; a published set is never removed during failure cleanup. Operational
logs contain only the outcome and opaque backup ID, never credentials, keys, manifest contents, row
data, command lines or database errors.

The set is verified at creation by SHA-256 checks, canonical manifest validation, signer-key pin check
and Ed25519 verification. During an authorized offline review, decrypt the manifest only on the
owner-controlled verification environment and run the project's `verify_ciphertext` and
`verify_manifest_signature` helpers against the separately pinned public key. Do not place the age
identity on the database or backup service host. Retain the signing public-key pin independently of
the archives and age key. The retention library produces a preview only; no deletion command is
provided or enabled.

The eventual oneshot unit may invoke exactly:

```ini
User=ent3-backup
Group=ent3-backup
SupplementaryGroups=ent3-backup-authority-socket
ExecStart=/opt/ent3/venv/bin/ent3-backup create --config /etc/ent3/backup/backup.toml
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ReadWritePaths=/srv/ent3-backups/postgres
LoadCredential=pgpass:/etc/ent3/backup/pgpass
Environment=PGPASSFILE=%d/pgpass
```

The isolated signer unit runs as `ent3-backup-authority`, has no database credential and receives no
age/recovery key. Its runtime directory is `ent3-backup-authority:ent3-backup-authority-socket`
`0710`; `manifest.sock` is `ent3-backup-authority:ent3-backup-authority-socket` `0660`. Provision
`ent3-backup-authority-socket` as a dedicated system group and include it only in the backup unit's
supplementary groups. The signer additionally requires the configured backup UID from `SO_PEERCRED`.
Installing either unit or enabling any schedule remains separately authorized work.

### Isolated restore and verification (owner-authorized drill only)

No restore is executed by B1 implementation work. An owner-authorized drill must use a disposable
PostgreSQL 18 target on an explicitly selected endpoint, never `ent3_dev`, the source database, or the
persistent volume as a scratch target. Before decrypting anything, validate the target name against
`ent3_restore_<date>_<nonce>`, validate the exact host/port/database/restore-role tuple, verify the
scratch database has `PUBLIC CONNECT` revoked, and verify effective `CONNECT` is limited to the
restore operator and explicitly approved object-owner/migration roles. Keep all application/runtime
roles disconnected and inactive.

The restore authority must have sufficient privilege to restore the recorded object owners, grants,
RLS policies and function owners. Confirm every referenced PostgreSQL role exists before restore. Use
an empty `template0` target; do not use `--no-owner`, `--no-acl`, or any option that strips RLS policy
or function ownership. The custom-format archive carries object ownership, ACLs and policies by
PostgreSQL default. The scratch database's own connection ACL stays separately restricted and must
not be widened by restored database metadata.

The exact connection target is supplied on every database utility invocation; no libpq host, port,
user or database defaults are accepted. Passwords are read from protected password files only:

```sh
set -eu
umask 077
export PGPASSFILE=/OWNER_PROTECTED_PATH/restore.pgpass
RESTORE_HOST=127.0.0.1
RESTORE_PORT=55432
RESTORE_DB=ent3_restore_APPROVED_NONCE
RESTORE_ADMIN=ent3_restore_admin
AGE_IDENTITY=/mnt/ent3-keyvault/ent3-postgres-backup.agekey
BACKUP_DIR=/srv/ent3-backups/postgres/APPROVED_BACKUP_UUID
WORK=/APPROVED_TMPFS/ent3-restore-APPROVED_NONCE
install -d -m 0700 "$WORK"

createdb --no-password --host="$RESTORE_HOST" --port="$RESTORE_PORT" \
  --username="$RESTORE_ADMIN" --maintenance-db=postgres --template=template0 \
  --owner=ent3_migrator "$RESTORE_DB"
psql --no-password --host="$RESTORE_HOST" --port="$RESTORE_PORT" \
  --username="$RESTORE_ADMIN" --dbname=postgres \
  --command="REVOKE CONNECT ON DATABASE $RESTORE_DB FROM PUBLIC"
psql --no-password --host="$RESTORE_HOST" --port="$RESTORE_PORT" \
  --username="$RESTORE_ADMIN" --dbname=postgres \
  --command="GRANT CONNECT ON DATABASE $RESTORE_DB TO $RESTORE_ADMIN, ent3_migrator"

# First verify the signed manifest and ciphertext checksums using the pinned public key.
# The age identity is mounted only for this owner ceremony; it is not copied to the host.
age --decrypt --identity "$AGE_IDENTITY" \
  "$BACKUP_DIR/APPROVED_BACKUP_UUID.manifest.json.age" \
  > "$WORK/manifest.json"
# Compare signature, signer-key pin and both ciphertext hashes before dump decryption.
# Check tmpfs free space against manifest.dump_plaintext_size plus the approved safety margin.
age --decrypt --identity "$AGE_IDENTITY" \
  --output "$WORK/restore.dump" \
  "$BACKUP_DIR/APPROVED_BACKUP_UUID.dump.age"
pg_restore --no-password --host="$RESTORE_HOST" --port="$RESTORE_PORT" \
  --username="$RESTORE_ADMIN" --dbname="$RESTORE_DB" --exit-on-error \
  "$WORK/restore.dump"
```

Before running these commands, verify `$WORK` resolves to an actual `tmpfs` mount with enough free
space for the manifest-declared plaintext archive size and safety margin. The implementation's
`verify_tmpfs_capacity` rejects persistent filesystems and insufficient free bytes. If that check
fails, stop; do not fall back to persistent scratch. The owner-controlled age identity is required for
restore and remains offline except during this ceremony. It is never available to `ent3-backup` or the
manifest signer.

After restore, verify PostgreSQL 18 major version, Alembic revision equals the repository head recorded
in the signed manifest, and expected PK/unique/FK/RLS/policy and role boundaries. Compare scoped
tenant/project/task/execution/action-attempt counts and checksums, approval state, audit evidence,
outbox records, idempotency keys and replay tombstones with the signed manifest. Then verify stale
approval replay is denied after a fresh independently anchored epoch is established; do not activate
runtime as part of the drill. Record operator, backup ID, target endpoint/database, signature result,
restore start/end, schema head, verification results and cleanup result in protected audit evidence.

Restored recovery-state rows are treated as stale. Before any authorized activation, the recovery
authority must compare the restored DB epoch/generation with the independent anchor, advance the
generation, rotate to a fresh epoch, tombstone/invalidate all pre-restore approvals, write audit
evidence, verify the result, and only then allow the DB activation operation. If that path is not
implemented and independently verified, keep recovery blocked.

After owner review and cleanup authorization, remove only the approved scratch database and plaintext
scratch directory. Do not remove the encrypted source backup or owner-held decryption key. Do not claim
secure erasure on persistent media or assert that tmpfs contents cannot reach swap.

### Retention

Retain verified encrypted backups for 14 days. Enforce retention only over completed encrypted backup
sets (dump, signed/encrypted manifest, signature, checksum) whose age is at least 14 days and which
are not under a hold. Preview candidate names and ages first; owner approves the retention job before
it is enabled. Never use `find ... -delete` as an unreviewed scheduled command. Periodically perform an
isolated restore, verify owner key availability, and preserve the signed drill evidence outside the DB
volume. Backup encryption/decryption key custody and recovery signing key custody remain separate.

## Actual acceptance matrix (2026-12-05 Part 3)

Status below preserves the canonical PG-A and DB-A scopes in `P01-T03.md`. New PostgreSQL evidence
comes from isolated databases with synthetic rows and a temporary restricted recovery-service login.
It does not establish a permanently provisioned recovery authority, host identity, signing key, or
runtime integration.

| Acceptance | Current result |
|---|---|
| INF-A01–INF-A12 | **PASS, as recorded** for the accepted rootless PostgreSQL infrastructure; INF-A07 is restart persistence, not backup/restore. |
| PG-A01 / DB-A03 | **PASS, isolated:** complete chain from an empty database and upgrade from `91d8a4c02e6f` both reach `ad4c2b9e6f10`; `ent3_dev` remains unmigrated. |
| DB-A01 | **PASS, reported:** reproducible PostgreSQL 18.7 development environment; infrastructure record is separate. |
| DB-A02 | **PASS, reported:** locked dependency compatibility checks. |
| PG-A03 / DB-A04 | **PASS, reported:** tenant/project isolation and runtime privilege boundary integration coverage. |
| PG-A02 / DB-A08 | **PASS, isolated:** injected audit failure rolls back approval, action attempt, consumption, transition, and audit writes in the same PostgreSQL transaction. |
| PG-A04 / DB-A06 | **PASS, isolated only:** successful single-use consumption updates approval revision/status and action-attempt state and writes evidence; permanent recovery-authority acceptance remains pending. |
| PG-A05 / DB-A07 | **PASS, isolated only:** consumption and revocation serialize in both orders using independent PostgreSQL connections; permanent recovery-authority acceptance remains pending. |
| PG-A06–PG-A09 / DB-A05 | **PASS, isolated only:** scope, identity freshness, approver authority, policy, exact action-attempt binding, revision, expiry, revocation, idempotency, and recovery-state checks were exercised; permanent authority-source integration remains pending. |
| PG-A10 / DB-A09 | **PASS, isolated only:** consumption, approval transition, and authoritative audit evidence commit together and roll back together on audit failure. |
| PG-A11 / DB-A11 | **PASS, isolated only:** identical retries return historical evidence without a fresh permit; conflicting idempotency is rejected; adapter reconciliation reads durable consumption plus audit evidence after a simulated lost commit acknowledgement. |
| PG-A12 / PG-A13 / DB-A10 | **PASS, reported:** task/event/outbox transaction, duplicate protection, and scoped integrity; worker leases/dispatch are outside this work package. |
| DB-A12 | **PASS, reported:** strict approved event-envelope validation tests. |
| DB-A13 | **PARTIAL:** runtime access controls tested; approved retention execution and complete retention evidence are not established. |
| PG-A14 | **PASS, reported:** restart persistence verification. |
| PG-A15 / DB-A14 | **PENDING:** no backup, isolated restore, replay invalidation drill, or restore evidence. |
| DB-A15 | **PASS, isolated Part 4:** final regression and quality-gate results are recorded below; all recovery integration cases were enabled for the final run. |
| Recovery-authority integration | **PASS, isolated only (Part 4B):** daemon startup, strict configuration, protected credential loading, Unix peer authorization, online anchor/database checks, owner-signed transitions, restart reconciliation, and fail-closed startup/shutdown passed against synthetic fixtures. Permanent identities, keys, credential and service remain unprovisioned. |
| Synthetic recovery-interface verification | **PASS, Part 1 isolated tests:** 15 new tests cover immutable anchor commits, concurrency, restart/torn-write recovery, corruption, peer authorization, Ed25519 validation, expiry, epoch reconciliation and unauthorized transitions. Not production recovery acceptance. |
| Successful atomic approval consumption / consumption audit atomicity | **PASS, isolated only:** success and full rollback are verified with synthetic data; production recovery-authority acceptance remains pending. |
| Concurrent approval consumption | **PASS, isolated only:** independent-connection single-use and consume/revoke races are verified; production recovery-authority acceptance remains pending. |
| B1-C01–B1-C07 / backup helper | **IMPLEMENTED, synthetic tests only:** role-boundary profile, consistent snapshot, staged atomic publication, explicit targets, offline identity procedure, scratch isolation, and utility/tmpfs preflight are documented and coded. No database backup role or host identity was provisioned. |
| Backup signer boundary | **IMPLEMENTED, synthetic tests only:** bounded canonical manifests, protected Ed25519 key loading, pinned verification, Unix socket peer UID authorization, dedicated socket-group provisioning design; signer service/key are not installed. |
| DB-A14 | **PENDING:** no actual encrypted PostgreSQL backup, isolated restoration, or independent restore evidence has been produced. |
| Recovery-transition database operations | **PASS, isolated synthetic PostgreSQL:** deactivation, fresh epoch rotation, approval revision/status invalidation, replay tombstones, verification, explicit activation, and atomic transition audit are implemented at migration `ad4c2b9e6f10`. Permanent owner authorization and key custody remain pending. |

Part 3 collected 160 cases: 149 passed and 11 recovery integration cases were skipped without
isolated credentials. Part 4 collected 163 cases: 163 passed, zero skipped, including those 11
recovery cases and three new transition lifecycle cases. Part 4B collected 175 cases: 175 passed,
zero skipped or deselected, including five daemon integration cases. Ruff, Ruff format, strict mypy,
locked dependency validation, and Git whitespace checks passed. DA-001, DA-002, DA-003 and T01-D12
remain unchanged. P01-T03 remains PARTIAL — ACCEPTANCE PENDING; no full acceptance is claimed.

## Part 4 and Part 4B implementation and owner provisioning readiness (2026-12-06)

Migration `ad4c2b9e6f10` adds `ent3.record_recovery_transition(uuid,bytea,bytea)`,
`ent3.apply_recovery_transition(uuid)`, `ent3.verify_recovery_transition(uuid)`, and
`ent3.recovery_activation_ready()`. Together with the existing lock, consumption, and reconciliation
functions, the temporary login had `EXECUTE` on exactly seven functions. The new endpoints are owned
by `ent3_recovery_ops`, use `search_path=pg_catalog` and `row_security=on`, reject PUBLIC execution,
and check `session_user`. The trigger-only transition-record guard is not executable by PUBLIC or the
recovery login. The login has no direct table mutation grants.

The coordinator takes the PostgreSQL advisory lock before reading or advancing the anchor. A
transition record binds canonical signed-state bytes to the anchor-record digest. SQL derives the
epoch and lifecycle state from that record, rejects stale, skipped, duplicate, or replayed generations,
and writes transition audit evidence in the same transaction. Rotation advances approval revisions,
revokes pending/approved rows from the prior epoch, appends transition evidence, and creates replay
tombstones. Verification derives from database evidence; activation is rejected until the epoch is
verified while inactive. A crash after anchor advancement but before database commit leaves the service
fail-closed; restart reconciliation applies only the exact next anchored record. The documented
same-generation unauthorized rollback limitation remains.

Three temporary isolated databases and an ephemeral recovery login were used with synthetic data. The
login had NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOINHERIT, NOREPLICATION, NOBYPASSRLS, no table
mutation, and CONNECT only to the recovery test databases. PUBLIC CONNECT on `postgres` and
`template1` was temporarily revoked and restored; no `ent3_dev` access was granted. Fresh migrations
and upgrade from `91d8a4c02e6f` reached `ad4c2b9e6f10`. The full suite collected 163 tests and passed
163 with no skips, including all 11 previously skipped recovery cases and three new transition cases.
No tests were deselected.

Part 4B implements `ent3-recovery-authority serve --config PATH` and `ent3-recovery-admin
--config PATH --transition {prepare,deactivate,rotate_epoch,activate} --epoch UUID
--backup-id ID [--previous-epoch UUID] [--lifetime-seconds N]`. The daemon loads strict TOML,
requires an explicit IP/port/database target and the fixed `ent3_recovery_service` login, reads a
protected password file and recovery key, pins owner public keys, verifies the online anchor and
PostgreSQL state before opening its socket, and reconciles only an exact single-generation-ahead
anchored transition. It never activates automatically. The admin CLI receives a short-lived exact
challenge, displays the bound actor/operation/epoch/generation/evidence, requires typed confirmation,
and signs with its locally protected Ed25519 key. The daemon maps the authenticated Unix peer UID to
the actor; signed evidence is single-use in a protected replay ledger. The service and owner CLI have
separate socket/identity permissions. Entry points are present for `ent3-generation-anchor`,
`ent3-recovery-authority`, `ent3-recovery-admin`, `ent3-backup-authority`, and `ent3-backup`.

Part 4B used isolated synthetic databases and a temporary restricted database login. The complete
test suite collected 175 tests and passed 175 with zero skips or deselections. The temporary login,
credential and databases were removed after verification. This is isolated PostgreSQL evidence
only: permanent owner authorization, key custody, host identities, database credential, service
installation, and restart under permanent identities remain unaccepted. No backup or restoration
was run; DB-A14 remains pending.

### Part 4B operational configuration formats

The recovery daemon config is root-owned TOML mode `0640` (or service-owned with no group/other
write bits), its private recovery key and DB password are service-owned mode `0400`, owner public keys
are root/service-owned and not group/other writable, and state/socket/replay directories are owned by
the daemon with the replay directory mode `0700`. Paths are absolute in deployment. `host` must be a
literal IP address; no DNS name, default database, or application credential is accepted.

```toml
authority_id = "owner-issued-authority-id"
recovery_key_id = "owner-issued-recovery-key-id"
recovery_private_key_file = "/etc/ent3/recovery/recovery-ed25519-private.pem"
state_file = "/var/lib/ent3/recovery/state.json"
owner_default_key_id = "owner-issued-owner-key-id"
owner_public_key_files = { "owner-issued-owner-key-id" = "/etc/ent3/recovery/owner-ed25519-public.pem" }
owner_authorization_ledger = "/var/lib/ent3/recovery/owner-authorizations"
anchor_socket = "/run/ent3-anchor/anchor.sock"
authority_socket = "/run/ent3-recovery/authority.sock"
socket_gid = 150 # example only; replace with provisioned numeric recovery-client group ID
validation_enabled = false
validation_uids = []
transition_peers = [{ uid = 1000, actor_id = "<owner-approved-actor-id>" }]

[database]
host = "127.0.0.1"
port = 5432
database = "<owner-approved-recovery-database>"
username = "ent3_recovery_service"
password_file = "/etc/ent3/recovery/db-password"
connect_timeout = 5
```

The former illustrative validation UID is superseded. Disabled mode requires
`validation_enabled = false` and `validation_uids = []`; enabling validation requires a separately
approved legitimate client identity. Admin TOML contains `socket_path`, `key_id`, and `private_key_file`;
the admin private key is user-owned mode `0600`. The owner must use a distinct interactive OS
identity allowed by the transition UID map. Do not copy the owner's private key to the daemon or
application. The anchor CLI accepts only `--ledger-directory`, `--socket`, `--authority-id`, one or
more `--allowed-uid`, and `--socket-gid`. The backup signer accepts `serve --config PATH`; the backup
helper accepts `create --config PATH [--backup-id UUID]`.

### Staged owner provisioning sequence (proposal only; not executed)

Run each stage only after separate owner authorization and verify each stage before continuing.
Package versions must come from an approved signed repository; use a dedicated immutable application
environment installed under `/opt/ent3` so systemd `ProtectHome=yes` does not hide executables.

1. **Host packages:** review provenance and versions, then install PostgreSQL 18 client utilities,
   `age`, Python 3.12/venv support, and systemd tooling using the approved OS package manager. Confirm
   `pg_dump`, `pg_restore`, `psql`, and `age` versions and executable paths. This proposal does not
   authorize package installation in this work.
2. **Dedicated identities and socket groups:** create the four non-login service identities
   `ent3-anchor`, `ent3-recovery`, `ent3-backup`, and `ent3-backup-authority` using the canonical
   OP-02A command block below. Create only `ent3-anchor-socket`, `ent3-recovery-client`, and
   `ent3-backup-authority-socket`. The existing owner account `user` (UID 1000) may be added to
   `ent3-recovery-client` only after separate owner approval. Do not create a separate owner-admin
   group. Record allocated numeric IDs and use them in strict configs and peer-credential checks.
3. **Protected paths:** install `/etc/ent3/{anchor,recovery,backup,backup-authority}` root-owned and
   non-writable by services; create service-owned mode-`0700` anchor ledger, recovery state/replay,
   and backup-authority state; create the private backup destination where the helper stages and
   publishes same-filesystem encrypted sets; create dedicated runtime socket directories. Use the
   complete conflict-checked OP-03A-R1 directory command block.
   Verify mount, free space and modes.
4. **Key ceremonies:** on owner-controlled hosts, create and fingerprint the anchor/recovery/owner
   Ed25519 keys; pin only public keys in daemon config. Keep recovery private key readable only by
   `ent3-recovery`. Keep owner private key with the separate operator. Keep age decryption identity
   offline. The backup signer receives neither the recovery credential nor age identity. Initialize
   the anchor ledger only if its directory is confirmed empty; the CLI refuses a non-empty ledger.
5. **Application and units:** install the reviewed hash-locked application artifact under
   `/opt/ent3/venv` using the OP-03A-R1 release procedure;
   verify all five console scripts with `--help`. Install owner-reviewed systemd units with dedicated
   users/groups, `NoNewPrivileges=yes`, `ProtectSystem=strict`, `ProtectHome=yes`, `PrivateTmp=yes`,
   `UMask=0077`, and narrow writable paths. Use actual commands:
   `/opt/ent3/venv/bin/ent3-generation-anchor --ledger-directory ... --socket ... --authority-id ...
   --allowed-uid <recovery-uid> --socket-gid <anchor-socket-gid>`;
   `/opt/ent3/venv/bin/ent3-recovery-authority serve --config /etc/ent3/recovery/service.toml`;
   `/opt/ent3/venv/bin/ent3-backup-authority serve --config /etc/ent3/backup-authority/service.toml`.
   The owner command is `/opt/ent3/venv/bin/ent3-recovery-admin --config
   /etc/ent3/recovery/admin.toml ...` and is not installed as a service. The backup helper is invoked
   manually as `ent3-backup create --config /etc/ent3/backup/backup.toml` only after a separately
   authorized backup operation. Do not enable a timer.
6. **Database role:** after review of the final migration and selected approved target database,
   create `ent3_recovery_service` with `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT
   NOREPLICATION NOBYPASSRLS`. Provision its password through an owner-controlled credential
   channel into a service-readable `0400` file, never through command arguments. Grant CONNECT only
   on the owner-approved recovery database. Verify cluster-wide effective CONNECT including PUBLIC,
   all inherited memberships, `BYPASSRLS`, function EXECUTE ACLs and absence of direct table
   mutation. Never use `ent3_dev` for a test; its migration remains separately gated.
7. **Service verification:** verify anchor head and socket owner/group/mode; start anchor then recovery
   daemon; inspect generic service health without logging credential/evidence payloads; verify daemon
   startup fails closed with unavailable anchor or database; run an owner-authorized synthetic
   lifecycle exercise and restart reconciliation. Verify no application UID can connect to the
   recovery socket or use the recovery DB credential. Rollback stops only newly installed units and
   preserves ledger and keys; it never reactivates application consumption.
8. **Actual backup and restore drill:** a separate owner authorization is required. Verify destination
   mount identity/capacity, staging capacity and PostgreSQL utilities; create only a completed
   encrypted set with signed canonical manifest; then restore to a fresh isolated PostgreSQL 18
   scratch cluster with runtime disabled, PUBLIC CONNECT revoked, restricted scratch credentials,
   and explicit host/port/database/user/password-file target. Preserve ownership, grants, RLS policy
   and function ownership. Verify restore, invalidate pre-restore approvals, advance generation,
   verify transition and explicit reactivation only under the owner procedure. Preserve signed drill
   evidence outside the DB volume. DB-A14 remains pending until this drill is accepted.

These commands are planning text only. No package, identity, key, credential, service, schedule,
production role, backup, or restore was provisioned during Part 4B.

### OP-02A canonical OS identity and socket boundaries (2026-12-06)

This is the single active OS identity and socket provisioning authority for R1, R2 and B1. It
supersedes earlier identity/group variants in this package. The retired
ent3-recovery-client-socket name is retained here only as historical traceability; it must not be
provisioned. The owner-admin socket-group proposal is withdrawn: the existing owner account uses
recovery-client for filesystem
transport, while the daemon enforces authorization using the peer UID and signed evidence.

#### OP02-D01 through OP02-D06 disposition

The repository did not previously define these OP-02D identifiers. They map here to this request's
six decision areas.

| Disposition | Result |
|---|---|
| OP02-D01 canonical service identities | Compatible. Four dedicated non-login service identities use same-named primary groups and automatically allocated system IDs. |
| OP02-D02 socket groups | Compatible. Use only anchor-socket, recovery-client and backup-authority-socket. backup-client is unnecessary and is removed from active instructions. |
| OP02-D03 owner administration | Compatible. UID 1000 user is transport-authorized only by group; exact UID/actor mapping and owner signature are required for transitions. |
| OP02-D04 home policy | Compatible. Explicit home fields under /var/lib are not created with useradd; OP-03 creates paths separately. Source and units do not derive configuration paths from HOME. |
| OP02-D05 documentation reconciliation | Complete in this addendum and the active R1/B1 references below. Older proposal text is marked superseded or replaced. |
| OP02-D06 owner commands | Prepared below. No identity, group, membership or directory commands were executed. |

#### Authoritative identity and membership matrix

| OS identity | Primary group | Home field; not created at OP-02 | Shell | Permanent supplementary groups | systemd SupplementaryGroups | Role boundary |
|---|---|---|---|---|---|---|
| ent3-anchor | ent3-anchor | /var/lib/ent3/recovery-anchor | /usr/sbin/nologin | none | ent3-anchor-socket | Owns only the append-only generation ledger and anchor state. No recovery or database credential. |
| ent3-recovery | ent3-recovery | /var/lib/ent3/recovery | /usr/sbin/nologin | none | ent3-anchor-socket ent3-recovery-client | Owns the recovery signing key and recovery database credential. Anchor access is through its authenticated socket. |
| ent3-backup | ent3-backup | /var/lib/ent3/backup | /usr/sbin/nologin | none | ent3-backup-authority-socket | Owns its database passfile; reads backup configuration through its primary group. Uses a public age recipient only. |
| ent3-backup-authority | ent3-backup-authority | /var/lib/ent3/backup-authority | /usr/sbin/nologin | none | ent3-backup-authority-socket | Owns only the manifest-signing private key. No database, recovery or age decryption credential. |
| user (owner operator) | existing user primary group | /home/user | /bin/bash | ent3-recovery-client, only after separate owner approval | not a service | Interactive owner identity, UID 1000, owns its own mode-0600 owner key. It is not a service identity. |

The service accounts have no permanent supplementary memberships. The SupplementaryGroups entries
above are service-process groups supplied by the reviewed systemd units at runtime; they are not
written into the service accounts' NSS group membership. The owner account's recovery-client
membership is a separate, permanent user modification and requires separate owner approval. Do not
change any other existing owner group membership.

#### Socket access matrix

| Socket | Filesystem group and mode | Transport peer check | Authorized operation |
|---|---|---|---|
| /run/ent3-anchor/anchor.sock | ent3-anchor-socket; directory 0710, socket 0660 | Anchor accepts only the configured recovery-service UID through SO_PEERCRED. | Recovery service may read/advance the anchor using the exact generation protocol. Group membership alone does not pass the UID check. |
| /run/ent3-recovery/authority.sock | ent3-recovery-client; directory 0710, socket 0660 | Daemon obtains SO_PEERCRED UID. validation_uids and transition_peers are disjoint; owner transition UID maps to one configured actor_id. | Validation peers can validate only. Owner peer can request a challenge and transition only with matching owner-signed evidence. |
| /run/ent3-backup-authority/manifest.sock | ent3-backup-authority-socket; directory 0710, socket 0660 | Signer accepts only the configured ent3-backup UID through SO_PEERCRED. | Backup process can submit bounded manifests for signing; group membership alone does not pass the UID check. |

The directory/socket group grants permission to reach a socket. It does not authorize a recovery
operation. The owner CLI challenge binds the exact transition, transition ID, actor, target and
previous epoch, current generation, recovery evidence digest, key ID, issuance and expiry (at most
two minutes). The daemon checks the peer UID-to-actor mapping, signature, request digest, evidence
digest, current epoch and generation, expiration, and one-use transition ID. Replay IDs are durably
consumed. Operation-specific database checks still gate transitions, including verification before
activation. Adding user to
recovery-client therefore grants transport access only; it does not by itself authorize a transition.

#### Credential ownership matrix

| Material | Owner and mode | Readable by | Explicitly unavailable to |
|---|---|---|---|
| Recovery private key at /etc/ent3/recovery/recovery-ed25519-private.pem | ent3-recovery:ent3-recovery, 0400 | Recovery daemon | Application, anchor, backup service, signer and owner CLI |
| Recovery DB password at /etc/ent3/recovery/db-password | ent3-recovery:ent3-recovery, 0400 | Recovery daemon | Application, anchor, backup service, signer and owner CLI |
| Anchor ledger under /var/lib/ent3/recovery-anchor/ledger | ent3-anchor:ent3-anchor, directory 0700 | Anchor service | Recovery service can use only the anchor socket; other services cannot access ledger files |
| Backup passfile at /etc/ent3/backup/pgpass | ent3-backup:ent3-backup, 0400 | Backup helper, delivered as a protected systemd credential | Backup signer, recovery daemon, anchor, application and owner CLI |
| Manifest signing private key at /etc/ent3/backup-authority/manifest-ed25519-private.pem | ent3-backup-authority:ent3-backup-authority, 0400 | Signer service | Backup helper, recovery daemon, anchor, application and owner |
| Owner signing private key | user: owned by UID 1000, 0600, held in owner-controlled storage | Interactive owner CLI | Every service and the application |
| age decryption identity | Owner-controlled encrypted offline media; never installed on this host | Owner during the separately authorized restore ceremony | All service identities and application |

The backup helper verifies that its password file is a regular non-symlink file owned by its effective UID
and has no group/other permission bits. Therefore no group grants backup credential access.
The code also requires backup_root to be private (no group/other permission bits). The existing
backup-client group adds no necessary permission: /etc/ent3/backup can be root:ent3-backup mode
0750 with backup.toml root:ent3-backup mode 0640, while the private backup root is
ent3-backup:ent3-backup mode 0700. The age recipient remains root:root mode 0444, and the pinned
signer public key is root:ent3-backup mode 0440. Do not create backup-client. This keeps the signer
socket group separate from the backup service's primary-group configuration access and owner-only
passfile.

#### Owner authorization and trust limitation

The proposed development owner operator is the existing user account, UID 1000. The service TOML
must map that numeric UID to the approved actor_id in transition_peers and must not also list UID
1000 in validation_uids. The owner public key is pinned by key ID in the daemon config; the private
key remains user-owned and is loaded only by the local administrative CLI.

The host administrator remains trusted. A privileged administrator can alter daemon configuration
or binaries, impersonate local UIDs, or read/replace host-resident key files. This local boundary
does not protect against a malicious root-equivalent host administrator or a complete host rollback.
Owner-controlled key custody and host administration remain part of the trust model.

#### Owner-executed identity commands (proposal only; not executed)

Run the service identity block before the separately approved owner-group step. It creates no
directories, keys, credentials, database roles or services. Compatible existing system groups/users
are verified and reused without mutation; name, ID, primary-group, home, shell, membership or
sudo/docker conflicts fail closed. System UIDs and GIDs are allocated by Ubuntu. The block expects
empty socket-group member lists; do not run it after adding user to recovery-client.

~~~sh
rtk proxy bash -c '
set -eu
fail() { printf "STOP: %s\n" "$*" >&2; exit 1; }

check_group() {
  name=$1
  entry=$(getent group "$name" || true)
  if [ -n "$entry" ]; then
    gid=$(printf "%s\n" "$entry" | cut -d: -f3)
    members=$(printf "%s\n" "$entry" | cut -d: -f4)
    gid_owner=$(getent group "$gid" | cut -d: -f1)
    [ "$gid" -ge 100 ] && [ "$gid" -lt 1000 ] || fail "group $name is not an allocated system group"
    [ "$gid_owner" = "$name" ] || fail "GID for $name is aliased or conflicting"
    [ -z "$members" ] || fail "group $name has unexpected NSS members"
  fi
}

ensure_group() {
  name=$1
  entry=$(getent group "$name" || true)
  if [ -n "$entry" ]; then
    gid=$(printf "%s\n" "$entry" | cut -d: -f3)
    printf "verified existing group: %s gid=%s\n" "$name" "$gid"
  else
    rtk proxy sudo groupadd --system "$name"
    gid=$(getent group "$name" | cut -d: -f3)
    printf "created group: %s gid=%s\n" "$name" "$gid"
  fi
}

check_account() {
  name=$1
  home=$2
  entry=$(getent passwd "$name" || true)
  if [ -z "$entry" ]; then
    return 0
  fi
  uid=$(printf "%s\n" "$entry" | cut -d: -f3)
  gid=$(printf "%s\n" "$entry" | cut -d: -f4)
  actual_home=$(printf "%s\n" "$entry" | cut -d: -f6)
  shell=$(printf "%s\n" "$entry" | cut -d: -f7)
  group_entry=$(getent group "$name" || true)
  [ -n "$group_entry" ] || fail "primary group for $name is missing"
  primary_gid=$(printf "%s\n" "$group_entry" | cut -d: -f3)
  uid_owner=$(getent passwd "$uid" | cut -d: -f1)
  groups=$(id -nG "$name")
  [ "$uid" -ge 100 ] && [ "$uid" -lt 1000 ] || fail "account $name is not an allocated system account"
  [ "$uid_owner" = "$name" ] || fail "UID for $name is aliased or conflicting"
  [ "$gid" = "$primary_gid" ] || fail "account $name has the wrong primary group"
  [ "$actual_home" = "$home" ] || fail "account $name has the wrong home field"
  [ "$shell" = /usr/sbin/nologin ] || fail "account $name has an interactive shell"
  [ "$groups" = "$name" ] || fail "account $name has unexpected permanent supplementary groups"
  case " $(id -nG "$name") " in
    *" sudo "*|*" docker "*) fail "account $name has privileged host group access" ;;
  esac
}

ensure_account() {
  name=$1
  home=$2
  entry=$(getent passwd "$name" || true)
  if [ -n "$entry" ]; then
    uid=$(printf "%s\n" "$entry" | cut -d: -f3)
    gid=$(printf "%s\n" "$entry" | cut -d: -f4)
    printf "verified existing account: %s uid=%s gid=%s\n" "$name" "$uid" "$gid"
  else
    rtk proxy sudo useradd --system --no-create-home --home-dir "$home" \
      --shell /usr/sbin/nologin --gid "$name" "$name"
    uid=$(id -u "$name")
    gid=$(id -g "$name")
    printf "created account: %s uid=%s gid=%s\n" "$name" "$uid" "$gid"
  fi
}

check_group ent3-anchor
check_group ent3-recovery
check_group ent3-backup
check_group ent3-backup-authority
check_group ent3-anchor-socket
check_group ent3-recovery-client
check_group ent3-backup-authority-socket
check_account ent3-anchor /var/lib/ent3/recovery-anchor
check_account ent3-recovery /var/lib/ent3/recovery
check_account ent3-backup /var/lib/ent3/backup
check_account ent3-backup-authority /var/lib/ent3/backup-authority

ensure_group ent3-anchor
ensure_group ent3-recovery
ensure_group ent3-backup
ensure_group ent3-backup-authority
ensure_group ent3-anchor-socket
ensure_group ent3-recovery-client
ensure_group ent3-backup-authority-socket

ensure_account ent3-anchor /var/lib/ent3/recovery-anchor
ensure_account ent3-recovery /var/lib/ent3/recovery
ensure_account ent3-backup /var/lib/ent3/backup
ensure_account ent3-backup-authority /var/lib/ent3/backup-authority
'
~~~

If a name exists but fails a check, stop for owner review. Do not change its UID, GID, home, shell,
membership or files in place. If an existing compatible identity passes every check, the block leaves
it unchanged. Record the allocated IDs for OP-03 service configuration; never copy numeric examples
from this package.

Only after separate owner approval, add the development owner to the recovery socket transport group:

~~~sh
rtk proxy id -u user
# Proceed only if this prints 1000 and the owner separately approves the membership change.
rtk proxy sudo usermod --append --groups ent3-recovery-client user
~~~

This command must not be combined with service account creation. It preserves all existing user
memberships. After approval, verify that user is the only supplementary member of recovery-client
and that the daemon maps UID 1000 only to the intended transition actor. Membership alone does not
authorize a transition.

#### Post-creation verification

~~~sh
rtk proxy id ent3-anchor
rtk proxy getent passwd ent3-anchor
rtk proxy id ent3-recovery
rtk proxy getent passwd ent3-recovery
rtk proxy id ent3-backup
rtk proxy getent passwd ent3-backup
rtk proxy id ent3-backup-authority
rtk proxy getent passwd ent3-backup-authority
rtk proxy getent group ent3-anchor-socket
rtk proxy getent group ent3-recovery-client
rtk proxy getent group ent3-backup-authority-socket
rtk proxy systemctl show ent3-generation-anchor.service ent3-recovery.service ent3-backup.service ent3-backup-authority.service -p User -p Group -p SupplementaryGroups
~~~

Verify that all service users have the stated home/shell/primary group, no permanent supplementary
groups, and no sudo/docker membership. Verify systemd SupplementaryGroups separately from NSS
membership. Verify allocated numeric IDs in the strict configs and SO_PEERCRED mappings before
starting any unit. The owner account's optional group membership is verified separately with
id user and getent group ent3-recovery-client.

#### Non-destructive rollback for newly created, unused identities/groups

Rollback is a separate owner action. First confirm all four units are inactive, no process runs under
the service UIDs, no key/config/ledger/backup files are owned by those IDs, and no other account is a
member of a group being removed. Never use userdel -r. Never delete OP-03 state, credentials, keys,
archives, or directories as an identity rollback.

Use the provisioning output to fill the arrays with only identities and groups marked created by
this OP-02A run. Do not include names marked verified-existing. Confirm no corresponding files,
running processes or unit installations exist. Do not remove an account whose primary group was
verified-existing: userdel may remove that empty same-named group automatically. If that case occurs,
stop for a separately reviewed removal method. Check whether each newly created group remains after
user removal before attempting groupdel.

~~~sh
created_users=()  # Fill only from the recorded "created account" output.
created_groups=() # Fill only from the recorded "created group" output.
for name in "${created_users[@]}"; do
  rtk proxy sudo userdel "$name"
done
for name in "${created_groups[@]}"; do
  if getent group "$name" >/dev/null; then
    rtk proxy sudo groupdel "$name"
  fi
done
~~~

Remove user from recovery-client only if this provisioning added that membership and a separately
authorized rollback approves its removal:

~~~sh
rtk proxy sudo gpasswd --delete user ent3-recovery-client
~~~

Never remove a pre-existing compatible account/group or any group with unexpected members. Do not
remove owner memberships, service data or key material without separate authorization.

### OP-03A-R1 deployment configuration reconciliation (2026-12-06)

This addendum is the active R1/R2/B1 filesystem, unit and artifact-deployment reconciliation. The
authoritative matrix and exact manual directory commands are in
`20_OP_03A_PROTECTED_FILESYSTEM_AND_SERVICE_PREPARATION.md`. This package's proposed anchor,
recovery, signer and backup executable paths now use `/opt/ent3/venv/bin`; do not use prior
`/usr/local/bin` or `/usr/local/libexec` variants. `RuntimeDirectoryGroup` is unsupported by the
host systemd 255.4 and must not appear in units.

systemd `RuntimeDirectory=` creates each runtime directory as the unit's primary user/group at
mode 0750. The anchor and recovery Unix-socket implementations change the parent group/mode to the
configured socket GID and 0710 before binding, using their supplementary socket groups; socket files
are mode 0660 and carry the configured socket GID. The signer uses `ExecStartPre` chgrp/chmod
commands to set `/run/ent3-backup-authority` to group `ent3-backup-authority-socket`/0710 before
launch; signer code sets socket group/mode before listen. Keep the
separate primary credential groups and socket groups. Keep each peer UID check (recovery UID 994 at
the anchor, owner UID 1000 mapped only as a transition peer at recovery, and backup UID 993 at the
signer). No tmpfiles.d rule is used alongside RuntimeDirectory: that would compete with systemd's
directory lifecycle and metadata. Unit startup must fail closed if socket group/mode application
fails; the code refuses non-socket collisions and removes only its own stale/created socket inode.

The recovery unit requires and follows `ent3-generation-anchor.service`. It writes only the recovery
state/replay directories and its socket runtime directory; `/var/log/ent3/recovery` remains journal
only because the approved root:recovery 0750 mode is not service-writable. The signer writes only
its socket directory; it has no database, age, or recovery credential. The manual backup helper
stages ciphertext and same-filesystem publication under `/srv/ent3-backups/postgres`; it is not
installed as a recurring service or timer by this package.

The repository's tracked `uv.lock` pins the Python 3.12 runtime dependency graph with distribution
hashes; the project requires uv 0.12.0 and pins setuptools 84.2.1 as build backend. OP-03C-A prepared
the wheel and locked binary wheelhouse from checkpoint `42703f89e20a4aa613b4713305671720b1d35de2`
in an unprivileged temporary directory, then verified an offline disposable Python 3.12 install.
Permanent deployment still requires owner approval of the artifact inventory and an independently
authenticated wheel digest. The corrected procedure installs hash-locked runtime requirements with
the explicit `/usr/bin/python3.12` venv interpreter and installs the verified wheel offline with
`--no-deps`; it does not use `uv sync --no-install-project`. No editable install, Conda environment,
or project-checkout import path is allowed. Installed code and console scripts must remain
root-owned and non-writable by service identities. See
`20_OP_03A_PROTECTED_FILESYSTEM_AND_SERVICE_PREPARATION.md` and
`21_OP_03C_A_ARTIFACT_PREPARATION_REPORT.md` for the tested commands, inventory, and remaining gates.

OP-03A-R1 verified `/srv/ent3-backups/postgres` is outside both the Docker volume directory and Git
root, but is on the same `/dev/nvme1n1p2` ext4 filesystem and physical NVMe device as both. It is
conditionally acceptable only for the initial development encrypted backup and isolated restoration
drill, with owner acknowledgement, capacity-reserve monitoring and strict `ent3-backup:ent3-backup`
0700 destination ownership. The dump and manifest payloads are age-encrypted; detached signature,
checksums and set index are plaintext metadata at 0600 under the private directory. No on-host
filesystem encryption layer was visible. This does not protect against disk/host/site loss; a future
independent storage failure domain is required for disaster recovery.

OP-03B owner-reported completion: all 17 approved persistent directories were created and verified;
the exact path, owner, group, and mode registry is recorded in report 20. The verified deployment
parent is `/opt/ent3` root:root 0755, and `/srv/ent3-backups/postgres` is
`ent3-backup:ent3-backup` 0700. On 2026-12-06 `/` was `/dev/nvme1n1p2`, ext4, with approximately
2.6 TB available. That is the same physical storage failure domain as PostgreSQL data. Owner
reported no symbolic links in the provisioned directory trees; the unprivileged cross-check could
not traverse two mode-0700 leaves. This does not establish service isolation by directory metadata
alone. Track free bytes and inode use before each operation and backup growth after publication;
the same-host destination remains conditional for the initial development backup/restoration drill
only and cannot protect against full disk or host loss. Independent backup storage remains required.


## Rollback and authorization boundary

R1 service shutdown leaves recovery inactive. R2 database role/function migration rollback must
revoke service grants first and must not regrant successful consumption to `ent3_app`; any rollback
that reopens the direct app path is prohibited. B1 rollback disables scheduled backup, preserves all
verified encrypted backups and keys, and removes only incomplete artifacts after inspection. Any
destructive role/key/archive removal needs a separate owner instruction. No package authorizes
privileged execution, key generation, backup/restore, runtime activation, migration of `ent3_dev`,
rootful Docker, or removal of the persistent PostgreSQL volume.

## OP-03D-A configuration and deployment reconciliation (2026-12-06)

The owner reports OP-03C permanent installation accepted at `/opt/ent3/releases/0.1.0` and
`/opt/ent3/venv`, using `/usr/bin/python3.12`, ENT3 0.1.0, and the reviewed application wheel digest
`c778ce6b5d26d6684ab9bdfd251a9590a07c19e416ad5eec0e067c1c79d8bd08`. Fourteen runtime dependencies,
`pip check`, five root-owned executable entries, five identity-scoped help invocations, and the
service-account effective write-denial checks were reported passing. No service was started. This is
owner-reported installation evidence, not service activation acceptance.

The anchor has no configuration file: its implemented configuration is the CLI arguments in the
unit. The R1 anchor unit above is reconciled to use actual recovery peer UID 994 and socket GID 978,
with a placeholder for the owner-approved authority ID. Its implementation changes runtime directory
and socket access before binding, so the former environment file and `ExecStartPost` commands are
removed. The recovery TOML retains UID 1000 only as a signed transition peer; validation peer UID,
actor ID, authority/key IDs, database names, credentials, and OP-04/OP-05 material remain unresolved.

The signer unit uses `ExecStartPre` to set its owned runtime directory to socket GID 976/mode 0710.
The signer implementation sets the socket GID/mode 976/0660 before `listen()`. This removes the
prior `ExecStartPost` readiness/permission gap while retaining the distinct primary credential group
GID 979 and socket-access group GID 976. Corrected temporary copies of anchor, recovery, and signer
units passed `systemd-analyze verify` on systemd 255.4 with exit code 0 and no diagnostics after the
accepted executable installation. This is static verification only; database readiness and service
runtime isolation remain pending.

B1's 14-day retention routine remains preview-only and hold-aware; there is no automatic deletion.
No backup timer is proposed. The age-encrypted dump and manifest implementation is mandatory, but
the proposed 200 GiB free-space floor, 50 GiB warning, and 100 GiB maximum are not enforced config
fields and remain unapproved operational controls. The 2.6 TB `/dev/nvme1n1p2` ext4 destination is
outside the PostgreSQL data-volume path and Git checkout but shares their physical NVMe failure
domain. It is conditionally acceptable only for the initial development backup/restoration drill;
independent storage is still required for disk/host loss protection. See
`20_OP_03A_PROTECTED_FILESYSTEM_AND_SERVICE_PREPARATION.md` and
`23_OP_03D_A_OPERATIONAL_CONFIGURATION_PREPARATION.md` for complete templates, inventory, and
staged installation gates.

OP-04A capacity clarification: the proposed 50 GiB warning and 100 GiB operational maximum apply to
aggregate destination usage (completed sets plus staging remnants), not per-set size. The proposed
200 GiB reserve is to remain available after projected backup growth. These are owner-approval
gates, not code-enforced limits; 100 GiB is not a hard quota. Manual read-only checks must include
staging remnants, other filesystem use, free inodes, growth projection, and separate tmpfs capacity
for any later restore. Preserve the same-NVMe limitation.

## References

- [Earlier recovery-authority provisioning plan](18_P01_T03_RECOVERY_AUTHORITY_PROVISIONING_PLAN.md)
- [P01-T03 canonical specification and acceptance definitions](../../specifications/ai_factory_vnext/P01-T03.md)
- [PostgreSQL 18 `pg_dump`](https://www.postgresql.org/docs/18/app-pgdump.html)
- [PostgreSQL 18 `pg_restore`](https://www.postgresql.org/docs/18/app-pgrestore.html)
- [PostgreSQL 18 `CREATE ROLE` and `BYPASSRLS`](https://www.postgresql.org/docs/18/sql-createrole.html)
- [age project usage](https://github.com/FiloSottile/age)

## VAL-04 ENT3 0.3.0 isolated validation-mode regression evidence

The owner authorized VAL-04 isolated PostgreSQL integration testing. Reusing the accepted Report 27
rootless PostgreSQL 18 procedure, the complete ENT3 0.3.0 suite passed **258 passed, 0 skipped,
0 failed**. Disabled validation denied peers without state disclosure; enabled validation authorized
only its configured test peer. Owner-signed transitions worked in both modes, while invalid
signatures, expiry, replay after authorization consumption, and unauthorized peers were rejected.
Internal recovery verification and approval-consumption safeguards remained fail-closed. All six
run-scoped databases reached migration head `ad4c2b9e6f10`; the upgrade-path database also passed
through `6c2a8b7d4e91`. Effective role and CONNECT boundaries passed with `PUBLIC CONNECT` revoked.
VAL-D01–D07 and D09 passed: the strict required mode and UID contract, fail-closed peer validation,
disabled denial, internal recovery safeguards, transition authorization, identity restrictions, and
comprehensive regression coverage were verified. D08 remains **PARTIAL** pending P01-T04/T05 task
authorization integration; D10 remains **PARTIAL** because protected 0.3.0 deployment is pending,
although the breaking configuration contract is versioned in source. VAL-C01–C04 passed: independent
constructor invariants, denial before readiness/disclosure, both-mode signed-transition attack
coverage, and fail-closed internal approval/recovery safeguards were covered by unit and isolated
integration tests.

Run token `20261207_78cf2dab` used the approved image digest
`sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328`, isolated system identifier
`7716571629362364458`, and loopback port `55439`. The container, network, volume, disposable
credentials, and temporary evidence were removed; the existing persistent PostgreSQL service,
volume, and port `55432` were verified unchanged. An early disabled-mode test fixture was corrected
to use an empty UID list. One initial consumption concurrency observation timed out; isolated
reruns and the final full suite passed. The rootless bridge did not disable external egress; no test
required external services. No database migration is required by the validation configuration
contract, historical event records were untouched, and dependency versions/hashes remain unchanged.

VAL-04 is isolated regression acceptance only. Protected 0.3.0 release operations and service
activation remain separate approvals. Operational backups remain disabled and `P01-T03` remains
**PARTIAL — ACCEPTANCE PENDING**.

## OP-05D2 database baseline and backup-first sequencing clarification

The OP-05D2 reconciliation is accepted at design level only. Its DB-OP01–12 controls are proposed
operational requirements, not previously committed normative requirements and not execution
authorization. OP-05A, OP-05C1–C4, and OP-05D1 findings are consolidated in
`23_OP_03D_A_OPERATIONAL_CONFIGURATION_PREPARATION.md`.

The accepted persistent-cluster read-only baseline reported PostgreSQL 18.7 at host-published
`127.0.0.1:55432`, cluster system identifier `7715809776317497387`, and database `ent3_dev`. The
inventory found no ENT3 schema, application relations, or Alembic metadata; it listed
`ent3_dev`, `ent3_test`, `ent3_t03fresh`, and `ent3_t03upgrade`. Twelve existing expected roles
matched; `ent3_recovery_service` and `ent3_backup` were absent. `PUBLIC CONNECT` remained on
`postgres` and both template databases, and `PUBLIC TEMPORARY` remained on the four listed ENT3
databases and `postgres`. `pg_control_system()` EXECUTE was effective through PUBLIC. These are
read-only observations, not approved changes.

The earlier `PUBLIC CONNECT`-revoked result in the VAL-04 evidence is for its disposable regression
cluster, not the persistent cluster. No cluster-wide PUBLIC ACL mutation is authorized here. Any
future proposal must inventory and preserve existing principals, databases, and template behavior;
revocation of PUBLIC EXECUTE on `pg_control_system()` is specifically deferred absent separate
justification and approval.

Before any permanent role, ACL, or HBA change, the accepted order requires a separately authorized
encrypted pre-migration backup using the existing bootstrap path (without premature creation of
`ent3_backup`), successful restore and validation in an isolated disposable PostgreSQL environment,
and protected restoration evidence retained and checked after disposable-resource cleanup. Before
the first persistent change, capture three separate protected rollback snapshots: role attributes
and memberships without password hashes; cluster/database/schema/object ACLs including PUBLIC and
both templates; and active HBA files, includes, and metadata. These snapshots support reviewed,
scoped compensation only, not blind whole-cluster restoration.

After the backup/restore gate and separate authorization, create `ent3_recovery_service` before
migration `8d3f0b2a1c74`, whose conditional grants require that role to exist. The backup role is not
needed for the one-off bootstrap backup. Permanent role provisioning, ACL changes, HBA changes,
migration, and service activation remain distinct authorization gates. STOR-07–12, age-key custody,
the encrypted pre-migration backup, isolated restoration, retained evidence, rollback snapshots, and
MNT-I04B remain blockers; operational backups remain disabled and P01-T03 remains **PARTIAL —
ACCEPTANCE PENDING**.

## PERS-S01-F lifecycle-event RLS security acceptance (2026-12-10)

### Finding and accepted remediation

The PERS-S01 source investigation classified the `lifecycle_events` RLS omission as **HIGH**. The
confirmed pre-fix reproduction upgraded a disposable database only to `ad4c2b9e6f10`, observed
`relrowsecurity=false` and `relforcerowsecurity=false`, inserted events for multiple scopes, and
connected as `ent3_app` without setting tenant/project context. A query for a known event in another
tenant returned one row. The original schema migration created the relation; the role/security
migration granted `SELECT, INSERT, UPDATE` to `ent3_app` and created two global-event policies, but
did not enable RLS on `lifecycle_events`. Those policies therefore did not constrain ordinary table
access. This is a confirmed isolated PostgreSQL reproduction of the source-level vulnerability,
not evidence that the persistent `ent3_dev` database had been migrated or exploited.

The accepted forward-only remediation is migration `e9c4a71d6b20`, parent
`ad4c2b9e6f10`. It refuses an unrecognized pre-migration table, role, owner, policy, privilege, or
membership state; enables and forces RLS; installs the six approved permissive/restrictive policies;
removes table-level and column-level `UPDATE` from `ent3_app`; and verifies the effective privilege
boundary. The scoped application path permits only correctly scoped reads/appends. The global reader
capability remains `SELECT` only; the global writer remains `INSERT` only, with global-row scope
guards. `INSERT ... RETURNING` is denied for the insert-only writer because it would require
`SELECT`. The migration preserves the separate retention, recovery, and backup boundaries and
refuses a downgrade that would restore the vulnerable access state. It does not silently reverse the
security change.

### Isolated acceptance evidence

The authorized disposable PostgreSQL 18.7 run used cluster system identifier
`7717143328662990891`, internal endpoint `ent3-pg:5432`, and run
`20261209T032929Z_4bcb82ac`. It rejected persistent identifier `7715809776317497387` and the
persistent endpoint `127.0.0.1:55432`. Fresh and upgrade-path databases reached migration head
`e9c4a71d6b20`. The focused lifecycle migration module passed 8/8; its coverage included the
pre-fix reproduction, catalog and policy assertions, cross-tenant and same-tenant/cross-project
isolation, missing/malformed/reset scope context, global-role access and write boundaries, effective
privileges, backup-role reads and denied writes, atomic rollback after injected DDL failure, and
forward-only downgrade protection. The focused revocation/consumption serialization test passed
1/1; the recovery-consumption module passed 11/11 after corrections. The final complete isolated
regression run then passed 265 tests, with the one approved ISO-D15 skip described below. No
permanent database connection or mutation was part of these runs.

The migration test correction history is retained: the effective-privilege assertion originally
produced 29 positional observations against a 27-entry expected tuple. The missing expected values were
made explicit as separately named role/privilege assertions, without dropping any of the 29 checks.
The policy normalizer was corrected to preserve SQL literal contents and to distinguish casts,
operators, quoted values, and logical grouping; the added regression test is the sole node added when
the collected inventory increased from 265 to 266. Recovery lock tests retain the five-second
deadline and now check worker readiness, exact backend blocking, fresh observations, outcomes and
cleanup. The final E501 change was formatting-only and AST-equivalent.

### Regression and filesystem-specific result

The accepted full run used runner image
`sha256:6eaf83a15fd64163d637a4a151158bf9ceae2332bea08eddc43bc09b9eb01f39` and source-manifest
SHA-256 `1fe934f687c1af484dd446de96781dfc1b439067aea94d05ac6e8ffe54c23d8e`. It collected 266
tests: **265 passed, 1 skipped, 0 failed, 0 errors**, pytest exit 0. There were no deselections or
expected failures. The run emitted ten Alembic `path_separator` deprecation warnings. The sole skip was
`tests/unit/persistence/test_backup.py::test_tmpfs_capacity_rejects_persistent_restore_scratch`
because the isolated runner's temporary filesystem was already tmpfs (ISO-D15). The exact test was
then run separately with the existing host Python environment and an explicit temporary directory
verified as ext4; it collected 1 and passed 1, with no skip or failure. Thus all **266 distinct test
cases passed across the two authorized environments**; this combined statement does not turn the
container's approved skip into a pass in that run.

The full-run execution log is
`/tmp/ent3-full-regression-20261210-r3/execution-full.log`, SHA-256
`f32182cc31618392b2c963319910359f3d18c3661f42cc9afbfb397c6e2c3b73`. The host-ext4 test log is
`/tmp/ent3-isod15-host-ext4-20261210-run1/test.log`, SHA-256
`fa9e3533b35a88a74556fc57accd42b610c5a67e044c34d241f8e2084e3d687e`. The last focused recovery
run log is `/tmp/ent3-recovery-final-20261210-r1/execution-full.log`, SHA-256
`4014351ca023107f48f293f7c565ed6539a07dfeb1bc410d762b8488a54e8019`. Logs are protected
run evidence; they contain no credential values.

### Canonical acceptance reconciliation

The canonical definitions in `P01-T03.md` are unchanged. This table records the PERS-S01 evidence
against those definitions; a pass in the isolated test environment is not permanent database or
deployment acceptance.

| Criterion | PERS-S01-F result and boundary |
|---|---|
| DB-S05 | **PASS for isolated lifecycle-event RLS acceptance.** Forced RLS, transaction-local scope, least-privilege application access, scoped/global policy separation and negative role/context cases were verified. DB-S05 remains an operational control requirement; permanent provisioning and runtime integration are not accepted here. |
| PG-A01 | **PERS-S01 migration increment PASS, isolated.** Fresh and upgrade paths reached the single tested head `e9c4a71d6b20`; migration catalog/privilege assertions passed. This evidence does not independently claim the full canonical ORM-metadata comparison or production/permanent migration acceptance. |
| PG-A03 | **PERS-S01 `lifecycle_events` slice PASS, isolated.** The full suite and focused RLS cases exercise the tenant/project, context, role, global-event, and protected-table boundaries relevant to this correction. This run does not independently re-adjudicate every clause in canonical PG-A03; the earlier Report 19 “PASS, reported” entry is not upgraded to permanent or operational acceptance. |
| DB-A04 | **PERS-S01 evidence supports the `lifecycle_events` portion of its canonical PG-A03 mapping only.** This addendum does not reissue full DB-A04 acceptance or claim permanent `ent3_dev`/operational tenant-isolation acceptance. |
| DB-A14 | **PENDING.** No encrypted backup, isolated restoration, restore-epoch/replay-invalidation drill, or protected restoration evidence was produced by PERS-S01-F. A passing test suite is not backup/restore evidence. |

### Fingerprints, execution history, and remaining gates

The final accepted runner and manifest are identified above. The four accepted source candidates have
these SHA-256 fingerprints:

| Candidate | SHA-256 |
|---|---|
| `migrations/versions/e9c4a71d6b20_force_lifecycle_event_rls.py` | `d3d862cfbb14476c73ab1171ae54d07def1de51158405f901bc4b316109dcba1` |
| `tests/integration/persistence/test_postgres_lifecycle_rls_migration.py` | `cbb7fd200cec66b116200ff6e9b5d5ade5ec0ec41520d842072d8e22f11e4470` |
| `tests/integration/persistence/test_postgres_outbox.py` | `a9ded6ba9ad55fea1693f026afb60d841b9d3eef1555c6622d626f8a3d7299bf` |
| `tests/integration/persistence/test_postgres_recovery_consumption.py` | `8daae8b6514f27938621434efc6253a4698cf060ebdf3ca0b06c5a15df9eb847` |

Historical failed attempts remain part of the evidence trail and are not represented as final
passes: an early lifecycle run was all-skipped because its required enable flag was absent; an
initial test harness collection-count parser rejected valid pytest output; an early inventory
expected 265 rather than 266 until the added normalization test was reconciled; and the HOME runtime
check initially rejected the mountinfo `size=65536k` representation before the approved
container-local 64 MiB tmpfs configuration was verified. An earlier lock observation timed out;
the corrected test retained its original five-second deadline and passed in the accepted run. No
retry was counted as the first successful result without preserving the earlier failure evidence.

The final image has a recorded derivative-build/source-manifest chain and owner acceptance. Earlier
runner attempts had a missing or initially unavailable authorization record; they are not used as
the final accepted runner identity. The owner explicitly accepted the documented BuildKit
metadata-resolver isolation limitation. Therefore this record does not claim that the builder's
metadata resolver was independently proven to have no external network access. The disposable
PostgreSQL runner itself had no published database port and used only synthetic credentials.

PERS-S01-F accepts the migration/test candidate **at isolated security-regression scope only**. At
this documentation checkpoint the candidate source files remain uncommitted at HEAD
`01b9813e8ac5c3e441742f17f74b3674fd0c676b`; this report does not imply the migration is in the
committed baseline or applied to `ent3_dev`. The known `ent3_outbox_dispatcher` role/login
compatibility discrepancy remains unresolved. Permanent database role/ACL/HBA provisioning,
encrypted backup and independently validated restoration, retained restore evidence, DB-A14,
operational application/worker integration, and deployment/runtime authorization remain blocked.
The accepted recovery and age-key custody dependencies, storage gates STOR-07–12, and MNT-I04B
remain pending. Operational backups remain disabled. P01-T03 remains **PARTIAL — ACCEPTANCE
PENDING**.
