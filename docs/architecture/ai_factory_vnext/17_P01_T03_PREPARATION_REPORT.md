# P01-T03 — Focused Persistence Preparation Report

- Project: ENT3
- Workspace: `/home/user/projects/ent3`
- Preparation evidence date: 2026-12-05; checkpoint addendum: 2026-12-06
- Repository baseline: `main`, security checkpoint `08f3d82`; working tree was clean before this preparation
- Status: **PERSISTENCE FOUNDATION PARTIALLY IMPLEMENTED; POSTGRESQL ACCEPTANCE INCOMPLETE; RUNTIME ACTIVATION BLOCKED**

## 1. Executive outcome

The focused persistence design and execution specification are prepared in
[`docs/specifications/ai_factory_vnext/P01-T03.md`](../../specifications/ai_factory_vnext/P01-T03.md).
The design follows the approved modular-monolith, single-relational-store and transactional-outbox
directions. It recommends PostgreSQL 18.7 with rootless Docker Compose for development and names
SQLAlchemy 2.1.10, Psycopg 3.3.9 and Alembic 1.20.1 as version candidates. These are recommendations,
not finalized selections.

The controlled implementation authorization was used to add the SQLAlchemy models, configuration,
unit of work, repositories, typed event adapter, approval-store adapter, Alembic revisions and
integration boundary tests. Exact dependencies SQLAlchemy 2.1.10, Psycopg 3.3.9 and Alembic 1.20.1
were installed in the existing Python 3.12 uv environment and locked. Rootful Docker settings were
not changed. The owner installed rootless prerequisites and loaded `nf_tables`; rootless Docker remains active in the
user session and systemd linger remains disabled. Under the deployment authorization, the approved
PostgreSQL 18.7 image was pulled by digest, a restricted bootstrap secret was provisioned, and only
the dedicated PostgreSQL service was started. PostgreSQL 18.7 is healthy on loopback port 55432;
the 4 GiB memory and 4 CPU quota are verified from the live container cgroup. A synthetic marker
survived a controlled container restart on the same named volume, and the temporary verification
schema was removed. This is not backup/restore or application persistence acceptance. Section 10
supersedes earlier preparation-time statements below that the image, secret, container, database, or
live cgroup limits were absent or pending. P01-T04/P01-T05 were not started; SF3 was not accessed;
Ollama was not invoked; no commit or push was made.

## 2. Source review and preserved status

Reviewed the approved architecture decisions, P01-T01 requirements baseline and technology
assessment, P01-T02 identity/authorization contract and completion report, traceability matrix, P01-T03
backlog definition, current Python approval/audit contracts, `pyproject.toml`, `uv.lock`, and repository
state. The security implementation has a persistence-neutral `ApprovalStore.validate_and_consume`
contract, typed outcomes, immediate pre-action `revalidate()` usage and minimized
`SecurityAuditEvent` serialization. The memory store proves local state transitions only.

P01-T02 evidence reconciliation is accepted by the project owner. Retain its disposition **PARTIAL —
LOCAL IMPLEMENTATION CONDITIONALLY ACCEPTED; INTEGRATION ACCEPTANCE PENDING** and preserve all runtime
integration obligations; this preparation does not repeat that security review.

| Security record | Repository evidence found | Preparation disposition |
|---|---|---|
| SEC-001 | Resolved at the application contract boundary; process-local trusted-issuance registry limitation remains explicit. | Preserve. Database identity/revocation integration remains open. |
| SEC-002 | Resolved for typed decision and audit serialization; allow-listed serialization, bounded identifiers and credential-pattern checks are present. | Preserve. Persist only validated minimized audit fields. |
| SEC-003 | Partially resolved: atomic store/service contract and synchronized memory double exist; durable transaction/concurrency guarantee remains open. | Preserve the contract and require PG-A04–PG-A11 evidence. |
| SEC-004 | Resolved: independent resource and principal tenant/project mismatch tests exist. | Preserve; add database isolation proof PG-A03. |
| SEC-005 | **RESOLVED for local policy contract and regression scope.** `test_sec005_contradictory_l3_configuration_cannot_authorize_state_change` passes; normal contradictory construction raises and a `model_copy` validation bypass still gets `STATE_CHANGING_DISABLED`. | State-changing runtime remains disabled; no effect boundary executed. |
| SEC-A01–SEC-A14 | Exact owner-supplied criteria are mapped individually in the P01-T02 completion report. All pass at their recorded local scope; SEC-A06/A07 explicitly leave PostgreSQL guarantees open. | No criterion is inferred from the aggregate count. Do not treat local passes as integration or production evidence. |

`rtk uv run --no-sync pytest -q` was run against the existing Python 3.12 `.venv`: **84 passed in
0.12s**. `--no-sync` prevented dependency synchronization/installation. This supersedes the earlier
81-test snapshot in the checkpoint report. Ruff lint/format, mypy and offline lock checks also passed;
details are recorded in the P01-T02 completion addendum.

The project owner has accepted the reconciled P01-T02 evidence. Retain the disposition **PARTIAL —
LOCAL IMPLEMENTATION CONDITIONALLY ACCEPTED; INTEGRATION ACCEPTANCE PENDING**. No further P01-T02
security review is part of this design-decision update.

Preserved without edits: DA-001 **OPEN**, DA-002 **DEFERRED**, DA-003 **DEFERRED**, and T01-D12
**SPECIFICATION PRESERVATION PENDING**. P01-T02 integration acceptance obligations also remain open.

## 3. Initial environment assessment and setup results

Initial checks used read-only commands on 2026-12-05; no `.env` files were read. Approved setup actions
and their verification are recorded in Sections 8 and 9.

| Area | Finding | Limitation |
|---|---|---|
| PostgreSQL client | `psql` 16.15 (Ubuntu package build); `pg_isready` is present and `127.0.0.1:5432` returned no response. | Client presence does not imply a server. |
| PostgreSQL binaries/packages | `psql` 16.15 is `/home/user/.local/bin/psql`; `pg_config` 18.4 is `/home/user/miniconda3/bin/pg_config`. `postgres`, `pg_ctl`, `pg_dump`, and `pg_lsclusters` are absent from PATH. `dpkg-query` found no installed PostgreSQL server package; `/etc/postgresql`, `/usr/lib/postgresql`, and `/var/lib/postgresql` are absent. | The client/development-tool versions differ and are not server evidence. |
| PostgreSQL cluster/service | `pg_isready -h 127.0.0.1 -p 5432` returned `no response`; `postgresql.service` is inactive; no Debian cluster utility or cluster directories exist. | No local PostgreSQL cluster is installed or running; no remote endpoints were probed. |
| Docker CLI | Docker Engine client 29.8.0, API 1.56; current context `rootless`. | Rootless context endpoint verified below. |
| Docker contexts/socket | `rootless` context points to `unix:///run/user/1000/docker.sock`. Socket is type `socket`, owner UID 1000, GID 100983, mode `1660`; `docker info` succeeds through it. | Owner identity matches the active user. Group name for GID 100983 is unresolved but not needed for owner access. |
| Rootless Docker support/prerequisites | Owner installed `uidmap` 1:4.13+dfsg1-4ubuntu3.2, `slirp4netns` 1.2.1-1build2, `libslirp0` 4.7.0-1ubuntu3.1, and `libsubid4` 1:4.13+dfsg1-4ubuntu3.2, and loaded `nf_tables`. `dockerd-rootless-setuptool.sh check` passes. `install` created and enabled the user service, started it, created the rootless context, and selected it. | User service is active; systemd linger is `no`. No rootful service was started. |
| Rootful Docker daemon | Docker CE 29.8.0, CLI and containerd are installed. `docker.service` and `docker.socket` units are loaded but **disabled and inactive**; both report `inactive (dead)`. `dockerd --version` is 29.8.0. | No rootful service/socket changes were made. |
| Docker Compose | Compose plugin v5.5.1 is installed; `docker compose --profile postgres config --quiet` and `config --format json` both exit 0. `docker compose ps` works and lists no PostgreSQL container. | Configuration validated without creating or starting a container. |
| Container images | Rootless `docker image ls` returned no local images; `docker ps -a` returned no containers. Registry manifest inspection retrieved metadata only. | No image layers were pulled. |
| Rootless cgroups | Docker reports cgroup v2, `systemd` driver, and security options `name=rootless`, `name=cgroupns`, `name=seccomp,profile=builtin`. User service has `Delegate=yes`; its available controllers are `cpu memory pids`. Daemon reports no CPU-quota or memory-limit warning. | Docker warns `cpuset` and I/O controls are unavailable. No container was created, so effective per-container `cpu.max`/`memory.max` enforcement remains unverified. |
| Storage | Project filesystem: 3.7 TiB total, 985 GiB used, 2.6 TiB available at sample. | Transient host capacity only; no approved DB quota. |
| Python | Active shell `python3` is Conda Python 3.14.7; `/usr/bin/python3.12` is Python 3.12.3; `uv python list --only-installed` also lists Python 3.13.14. | Repository requires Python `>=3.12,<3.13`, so use Python 3.12 for project compatibility validation; do not modify system Python. |
| Python packages | Active Python 3.14 has SQLAlchemy 2.0.51 and Alembic 1.19.1, but no Psycopg/psycopg2. System Python 3.12 has none of the three. | Incidental host distributions are not an ENT3 environment. |
| uv/project lock | uv 0.12.0 matches `required-version`; `uv tree --locked` reads the lock and shows no SQLAlchemy, Psycopg or Alembic dependency. | No install or lock mutation. Python 3.12 packages are not resolved/validated for persistence. |
| Repository | `main` at `08f3d82`; clean before adding these two documentation files. Current `pyproject.toml` targets Python 3.12 only. | No PostgreSQL config, migration, persistence repository or test harness exists. |

## 4. Technology assessment and recommendation

The owner approved PostgreSQL 18, SQLAlchemy 2.x, Psycopg 3, Alembic, Python 3.12, uv, rootless Docker
Compose as the preferred development candidate, and native PostgreSQL as fallback. PostgreSQL 19.0
and its official image tag are also available, but are not the approved direction. Exact package and
image versions remain conditional. The detailed matrix records PostgreSQL 18.7, SQLAlchemy 2.1.10,
Psycopg 3.3.9 and Alembic 1.20.1 as candidates only; validate availability, Python 3.12 wheels,
security advisories, driver/server compatibility, lock reproducibility, migration, transaction,
backup and restore behavior before finalizing.

Rootless Docker is configured, active and selected as the current context. Rootful Docker remains
disabled and inactive. Native PostgreSQL is not installed and has no cluster; no images are cached in
the rootless daemon. The PostgreSQL 18.7 registry manifest was inspected without downloading image
layers, and its index digest matches the prepared Compose pin.

## 5. Proposed design summary

- UUID internal primary keys; composite tenant/project foreign keys; explicit tenant/project context
  in repositories, with reviewed RLS defense in depth.
- Durable task and execution rows with unique submission/attempt keys and `row_version` compare-and-set.
- Immutable policy-version references and transactionally addressable identity/membership/approver
  authority records (authority synchronization source remains undecided).
- Approval consumption locks current approval and authority rows, validates complete scope and
  revision in one PostgreSQL transaction, then writes usage/state, consumption record, transition and
  minimized audit evidence before one commit.
- Proposed `READ COMMITTED` with consistent `SELECT ... FOR UPDATE` lock ordering, unique replay
  constraints, bounded whole-transaction retry, and explicit ambiguous-commit reconciliation.
- Immediate pre-action revalidation remains mandatory. Database commit and external action cannot
  be one atomic unit; no automatic approval refund after consumption.
- Append-only lifecycle event table plus outbox delivery rows; task, submission event and outbox
  intent commit together. Future workers use leased `SKIP LOCKED` claims and receiver deduplication.
- Owner-supplied DB-S01–DB-S06 schema corrections are now recorded in the P01-T03 specification:
  exact action-attempt binding, fail-closed identity freshness, scoped outbox references, non-reusable
  approval replay behavior, explicit per-table RLS/role coverage, and restore-epoch approval
  invalidation. This is design documentation only; no migration or runtime behavior exists.
- Alembic expand/contract migrations; destructive downgrade limitations and backup-before-destructive
  change rule.
- Initial development retention periods and logical-backup/recovery targets are owner-approved and
  recorded in the execution specification. They are not production retention, backup, SLO, RTO or
  RPO commitments.

## 6. Owner decisions required

1. Select exact SQLAlchemy 2.x, Psycopg 3 and Alembic versions; decide Psycopg binary wheel versus
   system-libpq build after Python 3.12 compatibility/security and reproducibility checks.
2. Approve the complete proposed `ent3.event-envelope` v1.0 schema and compatibility/evolution policy
   in the specification before any event producer is implemented.
3. Approve the DB-S01 detailed action-attempt state machine, canonical request normalization/hash,
   and permitted recovery/correction transitions; implement a backward-compatible P01-T02 contract
   extension only after separate implementation authorization.
4. Select the authoritative identity source and approve synchronization/anti-rollback semantics,
   source-revision ordering, freshness interval, unavailable-state recovery and versioned approver
   authority source. The persisted identity snapshot never authenticates by itself.
5. Approve exact DDL details, including role memberships/grants, global-event relation and dispatcher,
   audit retention/deletion role, restore-epoch external monotonic anchor and recovery operator. DB-S05
   table coverage and required negative cases, and DB-S06 invalidation behavior, are now specified but
   still require exact privilege and recovery-owner approval.
6. Confirm development retention-hold authority/release evidence and bootstrap/application secret
   custody, rotation, and recovery. The secret-file direction and initial retention/recovery targets
   are approved; production policy remains separate.
7. Validate the approved proposed development CPU/memory, connection/pool, timeout, concurrency and
   20 GiB monitoring values under the actual rootless cgroup configuration. These are configuration
   proposals. CPU/memory/connection/timeouts are now verified for the deployed development container;
   this does not establish measured production capacity.

## 7. Preparation-time blockers and readiness (2026-12-05)

**Rootless infrastructure and the authorized PostgreSQL development deployment are complete. P01-T03 persistence implementation is not ready.** Remaining items are:

- Owner review of the proposed event envelope, detailed relational schema/RLS rules and approval
  authority synchronization source remains. The owner supplied and authorized DB-S01–DB-S06 corrections;
  exact event-envelope and relational schema approval (T03-D13/D14) remains pending. Technology
  directions, development retention periods and initial logical-backup/recovery approach are approved;
  the PostgreSQL 18.7 image pin is deployed, while exact Python dependency versions remain conditional.
- PostgreSQL 18.7 was deployed at the approved digest under the deployment authorization. This does
  not approve the application relational schema, migrations, role grants, or RLS policies.
- The bootstrap secret exists at the configured restricted path with directory mode 0700 and file
  mode 0600. It is not the future runtime credential and its value was never displayed or recorded.
- PostgreSQL is reachable and healthy. A supported PostgreSQL integration-test suite and its
  application persistence implementation remain outstanding.
- Persistent, transactionally queryable principal/approver authority and revocation semantics,
  including the authoritative source, revision ordering and freshness interval.
- P01-T02 SEC-003/SEC-A06/A07 database concurrency, atomicity, rollback and durability obligations.
- Effective per-container limits are verified: `cpu.max` is `400000 100000` (4 CPU quota) and
  `memory.max` is `4294967296` bytes (4 GiB). The `cpuset` controller is unavailable; Compose uses
  CPU quota. Production objectives remain unverified.

The specification preserves PG-A01–PG-A15 and cross-references the owner-required DB-A01–DB-A15
identifiers. The repository has no prior DB-A text; their positional crosswalk is explicitly
provisional and no gate passes on mapping alone. P01-T03 is not
accepted until all applicable migration, tenant isolation, approval race, atomic audit, replay,
outbox, restart and backup/restore evidence passes against PostgreSQL. The deployment checks in
Section 10 are infrastructure checks only; no migration, application transaction, concurrency,
RLS, backup, or restore acceptance test has been run.

Owner-supplied DB-S01–DB-S06 are preserved with individual REQ and PG-A mappings in P01-T03 §4.5.
PG-A03 now explicitly covers the RLS negatives from DB-S05; PG-A08 includes action-attempt identity;
PG-A11 covers canonical duplicate/ambiguous-commit replay without a second execution permit; and
PG-A15 includes restore-epoch rotation and pre-restore approval invalidation even when tombstones are
missing. These mappings add detail to existing PG-A criteria and do not replace them. They are
unimplemented integration gates. Action-attempt transitions, identity authority synchronization,
exact role grants/global-event separation and the restore epoch's monotonic external anchor remain
owner decisions.

## 8. Rootless Docker Compose setup and verification

The owner installed the prerequisites manually. `rtk dpkg -s uidmap slirp4netns libslirp0 libsubid4`
exited 0; versions are listed in Section 3. `rtk which newuidmap newgidmap slirp4netns` resolved all
three binaries under `/usr/bin`. `rtk dockerd-rootless-setuptool.sh check` reported
`[INFO] Requirements are satisfied` and exited 0. The earlier sudo attempt in session 54316 had been
cancelled; no subsequent privileged install was run by Codex. The owner also loaded `nf_tables`.

As the regular user, `rtk dockerd-rootless-setuptool.sh install` created
`/home/user/.config/systemd/user/docker.service`, started and enabled the user service, created the
`rootless` CLI context, and selected it. It exited with successful installer output. No systemd linger
was enabled (`loginctl show-user user -p Linger` returned `Linger=no`). Rootful
`docker.service` and `docker.socket` remain inactive and disabled. At the end of rootless setup and
before the later deployment authorization, no image or container had been started. Section 10 records
the subsequent approved deployment. All Docker Engine and Compose checks used the rootless context. Do not enable
rootful Docker, change Docker group membership, or expose PostgreSQL outside loopback. PostgreSQL 18 official images use
`/var/lib/postgresql` as the volume root and `/var/lib/postgresql/18/docker` as `PGDATA`;
`POSTGRES_PASSWORD_FILE` supports a Compose-mounted secret.

### 8.1 Commands requiring project-owner sudo authorization

These owner-executed privileged commands completed in the Ubuntu terminal; Codex did not request or
capture a password and did not invoke `sudo`:

```sh
rtk sudo apt-get install uidmap slirp4netns
# Rootless check requires this module; load it only because check reported it missing.
rtk sudo modprobe nf_tables
```

`apt-get install` added the `uidmap` helpers and rootless user-networking binary `slirp4netns` plus
their dependencies. `modprobe nf_tables` loaded the kernel's nftables module for this boot; it did
not start Docker or change firewall rules. The failed prerequisite check had specifically required
the module. Existing subordinate UID/GID ranges are 65,536 each; they were not changed. No Docker
group, socket permission, or rootful daemon change was made.

### 8.2 User-level rootless Docker setup

As the regular user, after the prerequisite check passed:

```sh
rtk dockerd-rootless-setuptool.sh check
rtk dockerd-rootless-setuptool.sh install
```

The `check` command exited 0. The `install` command succeeded and itself started/enabled the user
service and created/selected the context; no separate start command was needed. Systemd linger remains
disabled, so service lifetime follows the user's systemd session.

### 8.3 Rootless daemon and context verification

Installer output showed `systemctl --user start docker.service` and
`systemctl --user enable docker.service`; it also selected the rootless context. Verification commands:

```sh
rtk docker context show
rtk docker context inspect rootless
rtk stat -c '%u:%g %a %F %n' /run/user/1000/docker.sock
rtk docker info --format '{{json .SecurityOptions}}'
rtk systemctl --user is-active docker.service
rtk systemctl --user is-enabled docker.service
rtk systemctl is-active docker.service docker.socket
rtk systemctl is-enabled docker.service docker.socket
rtk loginctl show-user user -p Linger
```

`rtk docker context show` returned `rootless`; context inspect reports endpoint
`unix:///run/user/1000/docker.sock`. `rtk stat -c '%u:%g %a %F %n'` reports
`1000:100983 1660 socket /run/user/1000/docker.sock`. `rtk docker info` successfully connected and
reported security options `name=seccomp,profile=builtin`, `name=rootless`, and `name=cgroupns`.
`systemctl --user is-active/is-enabled docker.service` returned `active`/`enabled`; system-level
`systemctl is-active docker.service docker.socket` returned `inactive` for both (exit 3), and
`is-enabled` returned `disabled` for both (exit 1). `loginctl` reports `Linger=no`. Do not start or
enable the system-level Docker service or socket.

### 8.4 PostgreSQL image version and digest verification

Registry metadata was inspected without downloading image layers:

```sh
rtk docker buildx imagetools inspect postgres:18.7
```

`rtk docker buildx imagetools inspect postgres:18.7` reported index digest
`sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328`; its `linux/amd64`
manifest digest is `sha256:32f5fdbf4d27ebe0d4552313126a593400f40b21bff207e43617b2305838bce3`.
The index digest matches the `compose.yaml` pin. A repeat metadata query redirected to `/dev/null`
exited 0. A formatting-only attempt using unsupported template field `.Digest` exited 1; the full
inspection output supplied the digest above. The index, not the amd64 child, is pinned with explicit
`platform: linux/amd64`. The exact image was subsequently approved, pulled and deployed; runtime
evidence is in Section 10.

### 8.5 Prepared Compose configuration and validation

The project-local [compose.yaml](../../../compose.yaml) pins PostgreSQL 18.7 to the verified index
digest and sets `platform: linux/amd64`, loopback port `127.0.0.1:55432`, persistent named volume,
external secret-file path, `mem_limit: 4g`, `cpus: 4`, 30 connections, 30-second statement timeout,
5-second lock timeout, and 60-second idle-in-transaction timeout. It is profile-gated as `postgres`.

`rtk docker compose --profile postgres config --quiet` exited 0. The JSON render also exited 0 and
showed `mem_limit: 4294967296`, `cpus: 4`, the loopback binding and named volume. At the end of the
initial preparation, the profile had no running container and the bootstrap secret was absent. The
owner then authorized provisioning and deployment; those preparation-time conditions are superseded
by Section 10. No test image was pulled.

The daemon reports cgroup v2/systemd and no CPU quota or memory limit warning. `Delegate=yes`, and
the Docker service cgroup exposes `cpu memory pids`; the host cgroup filesystem also exposes those
controllers. Docker reports `cpuset` and I/O control support unavailable. The Compose `cpus` value
uses CPU quota, not cpuset. Effective per-container `cpu.max` and `memory.max` were subsequently
verified; see Section 10. The 20 GiB database threshold is a monitoring/stop-write policy, not a
guaranteed volume quota.

### 8.6 Secret generation and delivery

Generate a random bootstrap secret outside the repository, with restrictive directory/file modes;
never put the value in YAML, shell arguments, terminal output, Git, or an `.env` file:

```sh
rtk install -d -m 700 /home/user/.config/ent3/secrets
umask 077
rtk openssl rand -hex 32 > /home/user/.config/ent3/secrets/postgres_bootstrap_password
rtk chmod 600 /home/user/.config/ent3/secrets/postgres_bootstrap_password
```

The file is mounted read-only by Compose secrets. Keep bootstrap, migrator and application credentials
distinct; exact rotation and credential-recovery ownership still require approval. Do not display or
read an existing secret to verify it; verify only owner/mode and presence.

### 8.7 Database role boundary and future role initialization

The disposable development database was initialized under explicit owner authorization; version,
connectivity and server settings are verified in Section 10. The bootstrap account is for
administration only. Future migration/runtime/audit roles require approved schema design and separate
role/grant work. The following is a **role-design template pending grant review**, not an executed
command or approved migration:

```sql
CREATE ROLE ent3_migrator LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE ent3_app LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE ent3_audit_writer NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
GRANT ent3_audit_writer TO ent3_app;
GRANT CONNECT ON DATABASE ent3_dev TO ent3_migrator, ent3_app;
\password ent3_migrator
\password ent3_app
\q
```

Finalize schema ownership, table/sequence grants, audit insert-only grants, retention-role needs,
RLS policies and role memberships only with the reviewed migration. Runtime role must not own tables,
bypass RLS, alter schema or update/delete security evidence. Credentials go into separately protected
files/secret mounts; the bootstrap credential is not an application credential.

### 8.8 PostgreSQL health and persistence verification

Verify service and database readiness, then inspect server and settings:

```sh
rtk docker compose ps
rtk docker compose exec postgres pg_isready -U ent3_bootstrap -d ent3_dev
rtk docker compose exec postgres psql -U ent3_bootstrap -d ent3_dev -c 'SELECT version();'
rtk docker compose exec postgres psql -U ent3_bootstrap -d ent3_dev -c 'SHOW max_connections; SHOW statement_timeout; SHOW lock_timeout; SHOW idle_in_transaction_session_timeout;'
```

Then apply the reviewed Alembic migration using the migration role; verify the migration head,
effective RLS/role policies, and pool cleanup. Run the existing 84-test baseline plus the real
PostgreSQL acceptance suite. Apply test-specific SQLAlchemy pool settings of `pool_size=1` and
`max_overflow=1` per worker: 4 workers then consume at most 8 connections. Keep the server maximum
at 30 and configured timeouts unless a named race/restore test needs a separately documented bounded
override. Test barriers must exercise concurrency rather than serializing tests.

### 8.9 Backup and restore preparation

After owner approval of backup destination, encryption/key custody, and backup-role grants, take a
custom-format logical dump daily while active and before significant migrations. Restrict access,
retain 14 days, record backup ID, server/schema version, timestamp, checksum and storage reference,
and perform mandatory isolated restore verification. The encryption utility/key recipient and exact
off-volume storage location are unresolved, so no complete executable backup command is approved yet.
For restore, use an isolated scratch database, verify Alembic head and scoped counts/checksums plus
approval/outbox/replay invariants, record evidence, then destroy only the scratch copy after review.

### 8.10 Rollback and cleanup

- For a Compose/configuration rollback, stop the project with `rtk docker compose down`. This removes
  project containers/network but preserves the named database volume and secret file. Restore the
  prior reviewed Compose file and pin; restart only after authorization.
- For application/migration rollback, prefer a reviewed forward fix. Restore a verified pre-migration
  logical backup into a new isolated volume/database, validate it, and switch only after review; never
  overwrite the only copy.
- To remove user-level rootless daemon service/context, use `rtk dockerd-rootless-setuptool.sh uninstall`
  after stopping project services; review its effects first. It does not authorize deleting database
  data or secrets.
- `rtk docker compose down --volumes` destroys the named database volume and all unbacked data. It is
  a destructive cleanup action requiring separate explicit owner authorization and verified backup.
  Remove the external secret file only after database cleanup is authorized and retention/hold checks
  pass. These cleanup commands were not executed.

Native PostgreSQL is the approved fallback direction. A new native install/service configuration,
role creation and cluster initialization require separate authorization. Docker references: [rootless
mode installation and prerequisites](https://docs.docker.com/engine/security/rootless/), [rootless
cgroup/systemd guidance](https://docs.docker.com/engine/security/rootless/tips/), [Compose
secrets](https://docs.docker.com/compose/how-tos/use-secrets/), [Docker resource
constraints](https://docs.docker.com/engine/containers/resource_constraints), and [PostgreSQL official
image volume/password-file guidance](https://hub.docker.com/_/postgres).

## 9. Proposed initial development and integration-test limits

The workstation has 16 physical / 24 logical CPU cores, 62 GiB RAM (48 GiB available at sample), and
2.6 TiB free on the project filesystem. These are transient observations, not allocated capacity,
performance measurements or production sizing. Owner-approved **proposed initial configuration**:

| Resource | Proposed value | Enforcement/validation |
|---|---:|---|
| PostgreSQL container memory | 4 GiB | Verified live cgroup v2 `memory.max=4294967296`; Docker inspect reports `HostConfig.Memory=4294967296`. |
| PostgreSQL container CPU | 4 logical CPUs | Verified live cgroup v2 `cpu.max=400000 100000` (4 CPU quota); Docker inspect reports `NanoCpus=4000000000`. `cpuset` is unavailable. |
| PostgreSQL `max_connections` | 30 | Verified with `SHOW`; keep total clients below limit. |
| Application SQLAlchemy pool | `pool_size=5`, `max_overflow=5` | Per process; account for replicas/admin/migration clients. |
| Statement timeout | 30 seconds | Verified `SHOW statement_timeout` = `30s`. |
| Lock timeout | 5 seconds | Verified `SHOW lock_timeout` = `5s`; race tests must assert defined timeout handling. |
| Idle-in-transaction timeout | 60 seconds | Verified `SHOW idle_in_transaction_session_timeout` = `1min`. |
| Integration-test concurrency | 4 workers | Test override `pool_size=1`, `max_overflow=1` per worker (maximum 8 test connections). |
| Development DB storage monitoring threshold | 20 GiB | Monitoring/stop-write threshold; not a hard volume quota unless separately verified. |

Rootless CPU/memory enforcement was verified against the live cgroup v2 files for this PostgreSQL
container. The test-specific pool override prevents four workers from each using the full app pool;
use a separately bounded override only for a test whose measured behavior requires it. These values
are proposed and verified development configuration, not measured capacity or production limits.

## 10. PostgreSQL deployment and runtime verification

Before pulling, the existing Compose image reference was checked against the owner-approved index
digest and amd64 manifest digest. The official PostgreSQL 18.7 release announcement and security
page were checked; 18.7 is the current approved minor for this deployment. See the [PostgreSQL 18.7
release announcement](https://www.postgresql.org/about/news/postgresql-187-1712-1616-1520-1425-and-19-rc-2-released-3442/),
[18.7 release notes](https://www.postgresql.org/docs/release/18.7/), and [PostgreSQL 18 security
page](https://www.postgresql.org/support/security/18/).

All Docker commands below used the `rootless` context. The restricted secret was newly generated
because neither the secret directory nor file existed. `rtk install -d -m 700
/home/user/.config/ent3/secrets` exited 0; a 32-byte random credential was written directly to the
configured file without displaying it, and `rtk chmod 600
/home/user/.config/ent3/secrets/postgres_bootstrap_password` exited 0. Host `stat` verified user
ownership, directory mode 0700 and file mode 0600. Container `stat` showed the mounted secret as
read-only, mode 0600 (owner appears as UID 0 inside the container's user namespace). No credential
was placed in Git, command arguments, output, or this report.

| Check | Command / evidence | Result |
|---|---|---|
| Image pin and local pulled identity | `rtk docker image inspect postgres:18.7@sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328 --format '{{json .RepoDigests}} {{.Id}}'` | Exit 0. RepoDigest and image ID both match approved index digest `sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328`; pull completed successfully. Approved amd64 manifest: `sha256:32f5fdbf4d27ebe0d4552313126a593400f40b21bff207e43617b2305838bce3`. |
| Compose validation and deployment | `rtk docker compose --profile postgres config --quiet`; `rtk docker compose --profile postgres pull postgres`; `rtk docker compose --profile postgres up -d postgres` | Validation exit 0; pull completed successfully with exit 0; `up` exit 0. Only `ent3-postgres-1` is running. |
| Container health and server | `rtk docker compose --profile postgres ps`; `rtk docker inspect ent3-postgres-1 ...`; `SELECT version()` | Running and healthy. Server reports `PostgreSQL 18.7 (Debian 18.7-1.pgdg13+5)`, amd64. |
| Database availability/configuration | `pg_isready`; bootstrap `psql` queries | `pg_isready` exit 0. Current database `ent3_dev`; current role `ent3_bootstrap`; max connections 30; statement timeout 30s; lock timeout 5s; idle-in-transaction timeout 1min. Query exit 0. Bootstrap is not the future application runtime identity. |
| Network exposure | Compose `ps` and Docker inspect ports; `rtk nc -vz 127.0.0.1 55432` | Docker reports only `127.0.0.1:55432->5432/tcp`; host TCP check exit 0. No wildcard or external interface binding. |
| Secret delivery | Host/container `stat`; Docker mount inspect | Host directory `user:0700`, file `user:0600`; bind-mounted to `/run/secrets/postgres_bootstrap_password` read-only. Secret contents were not read or recorded. |
| Effective memory limit | Docker inspect and host cgroup `memory.max` for the container scope | `HostConfig.Memory=4294967296`; `memory.max=4294967296` bytes (4 GiB). Read exit 0. |
| Effective CPU limit | Docker inspect and host cgroup `cpu.max` for the container scope | `NanoCpus=4000000000`; `cpu.max=400000 100000`, exactly 4 CPUs. Read exit 0. |
| Cgroup/security mode | `docker info`, `/proc/<container-pid>/cgroup` | cgroup v2/systemd; security options include `rootless`, `cgroupns`, seccomp builtin. Container scope is under user 1000's user service. |
| Persistent volume/restart | Container inspect; marker create; `rtk docker compose --profile postgres restart postgres`; marker query | Named volume `ent3_ent3_pgdata` mounted at `/var/lib/postgresql`. Marker setup and post-restart query both exit 0; marker `restart-ok` survived, service returned healthy on the same volume. Temporary schema was dropped successfully afterward. This is not backup/restore evidence. |
| Rootless/rootful boundaries | `docker context show`, rootful `systemctl is-active/is-enabled`, `loginctl` | Context `rootless`; rootful `docker.service` and `docker.socket` remain inactive and disabled (checks return expected exit 3 and 1); linger remains `no`. Rootless Docker security mode remains active. |

Representative deployment commands and results:

```sh
rtk docker context show                                      # rootless, exit 0
rtk docker compose --profile postgres config --quiet          # exit 0
rtk docker compose --profile postgres pull postgres          # completed, approved digest
rtk docker compose --profile postgres up -d postgres         # exit 0
rtk docker compose --profile postgres ps                     # healthy
rtk docker compose --profile postgres restart postgres       # exit 0
```

The named volume was newly created during `up`; no pre-existing database content was altered.
Only a disposable verification schema was created and dropped. No application role, migration,
application schema, table grant or RLS policy was created. Daily backup and restore verification are
not yet configured; the restart check does not satisfy DB-A14 or canonical PG-A15. INF-A12 is the
separate unrelated-services criterion.

### 10.1 Owner-accepted infrastructure acceptance record

The owner accepted the deployed PostgreSQL infrastructure. The INF identifiers below record the
deployment evidence and do not imply database migration, application persistence, backup/restore, or
production acceptance.

| ID | Infrastructure acceptance item | Status and actual evidence |
|---|---|---|
| INF-A01 | Docker uses rootless context and user-owned socket. | **PASS.** `docker context show` returned `rootless`; endpoint is `unix:///run/user/1000/docker.sock`, owned by UID 1000. Docker reports `rootless`, `cgroupns`, and builtin seccomp. |
| INF-A02 | Rootful Docker remains inactive/disabled; linger remains disabled. | **PASS.** Rootful `docker.service` and `docker.socket` inactive (check exit 3), disabled (check exit 1); `Linger=no`. |
| INF-A03 | Approved digest-pinned PostgreSQL image is used. | **PASS.** Image RepoDigest and image ID match approved index `sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328`; amd64 manifest `sha256:32f5fdbf4d27ebe0d4552313126a593400f40b21bff207e43617b2305838bce3`. |
| INF-A04 | PostgreSQL version and development database are correct. | **PASS.** `version()` reports PostgreSQL 18.7; current database is `ent3_dev`. |
| INF-A05 | Service is healthy and reachable. | **PASS.** Container reports healthy; `pg_isready` and host TCP check to `127.0.0.1:55432` exited 0. |
| INF-A06 | Network exposure is loopback-only. | **PASS.** Docker reports only `127.0.0.1:55432->5432/tcp`; no wildcard binding. |
| INF-A07 | Dedicated persistent volume is mounted and restart persistence works. | **PASS.** `ent3_ent3_pgdata` mounted at `/var/lib/postgresql`; synthetic marker survived controlled restart and temporary schema was removed. This is not backup/restore evidence. |
| INF-A08 | Effective memory limit is 4 GiB. | **PASS.** Docker `HostConfig.Memory=4294967296`; cgroup `memory.max=4294967296`. |
| INF-A09 | Effective CPU quota is 4 CPUs. | **PASS.** Docker `NanoCpus=4000000000`; cgroup `cpu.max=400000 100000`. |
| INF-A10 | Database connection and timeout settings match approved development configuration. | **PASS.** `max_connections=30`, `statement_timeout=30s`, `lock_timeout=5s`, `idle_in_transaction_session_timeout=1min`. |
| INF-A11 | Bootstrap credential is restricted and delivered separately from the future runtime identity. | **PASS.** Host directory 0700, credential file 0600; read-only Compose secret mount. Bootstrap role is `ent3_bootstrap`; no application role was created. Credential contents were not displayed or recorded. |
| INF-A12 | No unrelated services were started during the controlled deployment. | **PASS.** `docker ps` showed only `ent3-postgres-1`; Compose started only the dedicated `postgres` service. |

## 11. Files modified

- Added `compose.yaml` — PostgreSQL 18.7 service pinned to the approved digest; validated and deployed under the explicit authorization.
- Updated `docs/specifications/ai_factory_vnext/P01-T03.md` — owner-approved direction, detailed schema, event envelope, retention and recovery design.
- Updated `docs/architecture/ai_factory_vnext/17_P01_T03_PREPARATION_REPORT.md` — environment diagnosis, setup procedure, resources, decisions and readiness.
- Updated `docs/architecture/ai_factory_vnext/16_P01_T02_COMPLETION_REPORT.md` — actual 84-test evidence and SEC-A01–A14 mapping.
- Updated `docs/architecture/ai_factory_vnext/15_P01_T02_IDENTITY_AUTHORIZATION_CONTRACT.md` — SEC-005 and security acceptance reconciliation.
- Updated `docs/architecture/ai_factory_vnext/11_REQUIREMENTS_TRACEABILITY_MATRIX.md` — current test and owner-decision status.

At the end of the initial preparation phase, no source code, test, dependency metadata, backlog,
deferred register, or system configuration had been changed. The controlled implementation
authorization and actual changes are recorded in Section 12 below, which supersedes that preparation
snapshot. `compose.yaml` remains the infrastructure service configuration. DA-001/002/003 and T01-D12
remain unchanged.

## 12. Controlled implementation execution record — 2026-12-05

### 12.1 Changes completed

- Added exact pinned SQLAlchemy 2.1.10, Psycopg 3.3.9 (binary wheel) and Alembic 1.20.1 to
  `pyproject.toml`; `uv.lock` records resolved versions and hashes. The Python 3.12 `.venv` was
  synchronized. `uv lock --check` passes. The Psycopg binary distribution has no PyPI provenance
  attestation, a supply-chain limitation that remains recorded for owner review.
- Added SQLAlchemy relations, connection settings, transaction-local tenant/project context, a
  commit-owning unit of work, scoped repositories, a registered strict event adapter and PostgreSQL
  approval-store adapter. Existing P01-T02 `ApprovalScope` and `AuthorizationRequest` now carry
  optional execution, action-attempt and idempotency identity while keeping existing unit behavior.
- Provisioned separate `ent3_migrator` and `ent3_app` login roles and NOLOGIN capability roles. The
  app role is non-owner, non-superuser and `NOBYPASSRLS`; direct UPDATE on approvals and direct
  INSERT on approval transition, consumption and security audit tables are denied. Dedicated group
  roles exist for identity sync, approval mutation, audit, retention, recovery and global-event access.
  Credentials remain in owner-restricted files outside Git.
- Applied schema and security-role/RLS migrations to `ent3_test` only. No application migration was
  applied to `ent3_dev`; its application data was not used for tests. The security migration forces
  RLS on scoped relations, adds transaction-context policies, global-event policies, append-only
  triggers and restricted approval transition/consumption functions.
- Three real-PostgreSQL integration checks verify PostgreSQL 18, app-role privileges, missing and
  incorrect context default-deny behavior, transaction-local context reset, and the fail-closed
  recovery gate. These are boundary checks, not the complete PG-A suite.

### 12.2 Verification evidence

- `rtk uv run --locked pytest -q`: **87 passed in 0.21s** (84 existing tests plus 3 PostgreSQL
  boundary checks against `ent3_test`).
- Focused PostgreSQL integration command: **3 passed**; credential value was read only by the test
  process and was not printed.
- `rtk uv run --locked mypy --strict src/ent3`: **Success, no issues in 22 source files**.
- `rtk uv lock --check`: **passed**.
- `rtk uv run --locked ruff format --check`: **passed**.
- `rtk uv run --locked ruff check --output-format concise`: **passed**. `rtk uv run --locked ruff
  format --check`: **passed**. Generated migration files are exempt from E501 because Alembic emits
  long SQL expression literals. `rtk git diff --check` passes.
- Initial schema and security migration application succeeded on `ent3_test` through
  `2273b491df51`. A subsequent autogenerated constraint-name alignment revision,
  `cb543777cb8c`, fails because PostgreSQL foreign keys depend on unique indexes the generated
  revision attempts to replace. `ent3_test` remains at `2273b491df51`; repository migration head is
  not yet a clean fresh-migration path. No migration was run on `ent3_dev`.

### 12.3 Blocking acceptance limitations

- `ent3.consume_approval` currently returns `recovery_blocked` unconditionally. No independently
  protected monotonic recovery epoch source is wired into runtime activation. This intentionally
  prevents approval consumption/runtime authorization from activating; do not treat a database-only
  epoch row as independent evidence.
- `SecurityAuditRepository.append` has not yet been converted to a database-controlled append
  function. Runtime direct INSERT is denied, so authoritative audit persistence is incomplete.
- Approval consumption concurrency, revocation ordering, atomic audit evidence, stale revisions,
  identity/authority freshness, expiry under lock, request-idempotency conflict behavior,
  outbox recovery/leases, correction-cycle enforcement, rollback injection, restart durability and
  backup/restore remain unverified. DB-A14/PG-A15 remain mandatory and pending.
- The migration chain is not yet repeatable to repository head, and the constraint-name alignment
  revision needs hand-reviewed correction. Do not initialize application data or enable a runtime
  against this revision set until fresh-database migration acceptance passes.
- The development `age` backup procedure and owner key-custody approval are incomplete. No permanent
  recovery key, scheduled backup or restore was created or run.
- Runtime activation remains disabled. No P01-T04/P01-T05 work, commit, push, SF3 access or Ollama
  invocation occurred. DA-001, DA-002, DA-003, T01-D12 and all original PG-A/DB-A identifiers remain
  preserved.

## 13. Current P01-T03 checkpoint addendum (2026-12-06)

This addendum supersedes preparation-time implementation and test blockers above. It preserves those
sections as historical evidence of the state at their recorded date. The current repository head is
`ad4c2b9e6f10`. The full automated suite previously ran with **175 passed, zero failed, skipped or
deselected**. Isolated PostgreSQL acceptance covers the persistence migrations, approval consumption,
recovery transition lifecycle, operational recovery daemon and backup software. This is test-only
authority evidence; permanent recovery-authority acceptance remains pending.

`ent3_dev` remains unmigrated. Application runtime activation is prohibited. The same-generation
unauthorized database-and-anchor rollback limitation remains documented. Host `pg_dump`, `pg_restore`,
and `age` are absent; available `psql` is version 16.15, not the required PostgreSQL 18 client.
No actual encrypted backup or restore was performed, so DB-A14 stays pending. Permanent host
identities, keys, credentials and services remain unprovisioned. P01-T03 is
**PARTIAL — ACCEPTANCE PENDING**, not complete. DA-001, DA-002, DA-003, T01-D12, and canonical INF-A,
PG-A and DB-A definitions remain preserved. P01-T04 and P01-T05 have not started.
