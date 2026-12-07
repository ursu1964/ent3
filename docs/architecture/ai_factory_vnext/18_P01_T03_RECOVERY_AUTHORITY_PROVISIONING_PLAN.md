# P01-T03 Development Recovery Authority Provisioning Plan

Status: historical proposal (2026-12-05), superseded by Part 4B and OP-02A identity/socket
reconciliation in `19_P01_T03_RECOVERY_AND_BACKUP_APPROVAL_PACKAGES.md`. No permanent OS identity, key, service, or
database recovery role was provisioned. The `recovery_blocked` placeholder has since been replaced
by the controlled consumption implementation and passed isolated PostgreSQL integration; permanent
recovery-authority acceptance is still pending. The paths, commands and key-generation ceremony below
are historical and must not be used for provisioning. Use the Part 4B/OP-02A package's current
interfaces, identity matrix and owner-reviewed staged procedure instead. The commands below remain
historical evidence, not active provisioning instructions.

## Trust boundary

Use a dedicated `ent3-recovery` system identity for a small systemd recovery authority service. The
service is the only process allowed to write recovery state or access the private signing key. The
application process receives no write permission to state, key, generation anchor, or database
recovery metadata. Do not run the recovery service as the current unrestricted login identity.

Proposed paths:

| Path | Owner:group | Mode | Contents |
|---|---|---:|---|
| `/etc/ent3/recovery/` | `root:ent3-recovery` | `0750` | Service configuration and trust policy |
| `/etc/ent3/recovery/ed25519-private.pem` | `ent3-recovery:ent3-recovery` | `0400` | Signing key; must be excluded from DB backups |
| `/etc/ent3/recovery/ed25519-public.pem` | `root:ent3-app` | `0440` | Verification key; no private material |
| `/var/lib/ent3/recovery/state.json` | `ent3-recovery:ent3-app` | `0440` | Current signed state; outside PostgreSQL volume and DB backups |
| `/var/lib/ent3/recovery/generation` | `ent3-recovery:ent3-recovery` | `0600` | Highest generation issued by this local authority |
| `/var/log/ent3/recovery/` | `root:ent3-recovery` | `0750` | Append-only authorization and transition records |

The app may read state only if needed; it cannot change the directory, file, private key or generation
counter. Prefer a narrow Unix socket API that returns state and verification outcome. The socket must
authenticate its peer and expose no state mutation operation to `ent3-app`.

The systemd unit should run as `User=ent3-recovery`, `Group=ent3-recovery`, with
`NoNewPrivileges=yes`, `PrivateTmp=yes`, `ProtectSystem=strict`, `ProtectHome=yes`,
`ReadWritePaths=/var/lib/ent3/recovery /var/log/ent3/recovery`, `RestrictSUIDSGID=yes`,
`LockPersonality=yes`, and `MemoryDenyWriteExecute=yes`. Bind only the explicitly approved Unix socket;
do not listen on TCP. `ent3-app` receives socket read/use permission, not access to state mutation.

## State document and transitions

The provider-neutral `RecoveryState` contract in `src/ent3/persistence/recovery.py` defines format
version, authority ID, current and previous epoch UUIDs, monotonically increasing generation, active
state, transition type, actor ID, backup ID, issue/expiry timestamps, and detached signature. Sign a
canonical UTF-8 JSON serialization with sorted keys and fixed separators; the signature field itself
is excluded from the signed bytes. Reject unknown fields, noncanonical UUIDs/timestamps, missing fields,
expired/future documents, generation rollback, wrong DB epoch, unverified signatures, and unauthorized
transitions.

Allowed sequence: `prepare` records the recovery request and keeps runtime inactive; `rotate_epoch`
creates a fresh epoch linked to the prior epoch and invalidates every pre-restore approval; `activate`
is authorized only after restore checks, invalidation counts, and audit evidence verify; `deactivate`
blocks consumption on any verification failure. Each transition records actor, authorization reference,
backup identity, prior/new epoch, generation, time, reason, and evidence digest in the independent log
and the database recovery audit record. State generation must strictly increase; a lower/equal
generation cannot reactivate a previously observed state.

The database compares the signed epoch with its current `restore_epochs` row and checks that every
approval's `issued_restore_epoch` equals the current epoch. The signed state and generation floor must
remain available outside the database volume and its backups. Missing/invalid state, inactive state,
epoch mismatch, stale generation, or unavailable verifier blocks consumption. A synthetic test provider
cannot be selected in runtime configuration.

## Verification mechanism and Ed25519

Ed25519 is a suitable candidate for signing the small canonical state document: OpenSSL documents
Ed25519 one-shot signing and verification. PostgreSQL `pgcrypto` documents hashing, encryption, and PGP
operations, but does not provide a generic detached Ed25519 verification function. Therefore the
database must not trust a boolean supplied by the app process. The selected development direction is
the separately trusted recovery service: it keeps the private key, verifies signed state and the
independent generation anchor, validates trusted principal evidence, then calls the controlled
database transaction using a separate restricted credential. The app cannot execute the successful
consumption operation directly. A PostgreSQL cryptographic extension is not part of this proposal.
See `19_P01_T03_RECOVERY_AND_BACKUP_APPROVAL_PACKAGES.md` for the finalized service/database protocol
and owner-executed provisioning templates.

Do not install an extension or create the service/credential as part of this proposal. Pin key IDs and
public-key rotation records. Never place the private key in PostgreSQL, a DB backup, app-readable
configuration, command-line arguments, or Git.

## Anti-rollback limits and threat model

Separate state from the database volume and backups so a database restore cannot itself roll recovery
state back. A local generation file protects against accidental stale state and ordinary app-user
compromise, but it does not prevent rollback by root, recovery-service compromise, or a full host image
restore. Strong anti-rollback requires an independently administered monotonic anchor (for example,
remote append-only control storage or hardware-backed monotonic state) and a tested recovery process.
Clock rollback also weakens expiry checks; use database time and short state validity. App compromise
must not permit changing epochs or writing evidence, though a compromised app may still cause denial of
service. Root compromise, signing-key theft, or recovery-authority compromise defeats this local trust
boundary and requires key rotation and a new authorized epoch.

## Owner-executed provisioning commands (not executed)

After separate owner approval of identity names, key custody, and the verifier path, the host operator
would run commands equivalent to:

```sh
sudo groupadd --system ent3-app
sudo useradd --system --gid ent3-app --home-dir /var/lib/ent3/app --create-home --shell /usr/sbin/nologin ent3-app
sudo useradd --system --home-dir /var/lib/ent3/recovery --create-home --shell /usr/sbin/nologin ent3-recovery
sudo install -d -o root -g ent3-recovery -m 0750 /etc/ent3/recovery
sudo install -d -o ent3-recovery -g ent3-app -m 0750 /var/lib/ent3/recovery
sudo install -d -o root -g ent3-recovery -m 0750 /var/log/ent3/recovery
sudo openssl genpkey -algorithm ED25519 -out /etc/ent3/recovery/ed25519-private.pem
sudo openssl pkey -in /etc/ent3/recovery/ed25519-private.pem -pubout -out /etc/ent3/recovery/ed25519-public.pem
sudo chown ent3-recovery:ent3-recovery /etc/ent3/recovery/ed25519-private.pem
sudo chmod 0400 /etc/ent3/recovery/ed25519-private.pem
sudo chown root:ent3-app /etc/ent3/recovery/ed25519-public.pem
sudo chmod 0440 /etc/ent3/recovery/ed25519-public.pem
```

These commands are a review template only. Key generation requires separate owner approval. Service
unit installation, enabling, role credential provisioning, public-key pinning, and database function
activation require separate review after the verifier design is selected. Never activate the service
or `ent3_dev` from this document.

## References

- [OpenSSL Ed25519 signature implementation](https://docs.openssl.org/3.4/man7/EVP_SIGNATURE-ED25519/)
- [PostgreSQL 18 `pgcrypto` capabilities](https://www.postgresql.org/docs/18/pgcrypto.html)
