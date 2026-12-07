# ENT3 OP-03C-A — Protected Deployment Artifact Preparation

Status: unprivileged artifact preparation and disposable Python 3.12 verification completed on
2026-12-06. No privileged installation, permanent service activation, credential generation, database
provisioning, backup, or restore was performed. Owner approval of the artifact inventory and an
independently authenticated application wheel digest remain required before privileged installation.

## 1. Source checkpoint and build configuration

`HEAD` was `42703f89e20a4aa613b4713305671720b1d35de2`. Source, `pyproject.toml`, and `uv.lock` matched
that checkpoint; the observed uncommitted changes were operational documentation only. The build
source was exported with `git archive` from that commit, so no uncommitted source files entered the
wheel.

| Item | Verified value |
|---|---|
| Package | `ent3` |
| Version | `0.1.0` |
| Python constraint | `>=3.12,<3.13` |
| Verification interpreter | CPython 3.12.3, `/usr/bin/python3.12` |
| Build frontend | uv 0.12.0 |
| Build backend | setuptools 84.2.1, pinned in `pyproject.toml` and `uv.lock` |
| Runtime lock | tracked `uv.lock`, Python `==3.12.*`, versioned distributions with SHA-256 hashes |
| Build user | UID 1000; no root build |

The five declared console scripts are `ent3-generation-anchor`, `ent3-recovery-authority`,
`ent3-recovery-admin`, `ent3-backup-authority`, and `ent3-backup`.

## 2. Build and dependency preparation

All build output is in a user-owned temporary directory under `/tmp/ent3-op03c-a.VKWoYz`; nothing was
installed under `/opt/ent3`. The source was archived from the verified Git checkpoint. Runtime
requirements were exported in locked mode without the project package; runtime and build dependencies
were fetched as binary wheels with pip hash enforcement. The PEP 517 wheel build was offline and used
only the temporary, hash-checked wheelhouse.

| Command | Exit | Result |
|---|---:|---|
| `git archive 42703f89e20a4aa613b4713305671720b1d35de2 | tar -x -C <temporary-source>` | 0 | Checkpoint source only |
| `uv export --project <temporary-source> --locked --no-dev --no-emit-project --format requirements.txt` | 0 | Locked runtime requirements exported |
| `python3.12 -m pip download --isolated --only-binary=:all: --require-hashes -r runtime-requirements.txt` | 0 | Runtime wheelhouse prepared from configured PyPI index |
| `python3.12 -m pip download --isolated --only-binary=:all: --require-hashes -r build-requirements.txt` | 0 | setuptools build wheel prepared with required lock hash |
| `uv build --project <temporary-source> --wheel --offline --no-index --find-links <wheelhouse> --build-constraints build-requirements.txt --require-hashes` | 0 | Application wheel built offline |

The runtime wheelhouse includes the 14 packages selected by the lock for CPython 3.12 on this Linux
platform. The separately locked build dependency is setuptools 84.2.1. The source index was
`https://pypi.org/simple`; lockfile hashes establish artifact consistency with the committed lock,
not maintainer identity or an independent signature. Build dependency provenance is included here;
the build backend wheel was also checked against its `uv.lock` SHA-256 entry.

## 3. Artifact inventory and digest results

Application artifact:

| Filename | Version | Source commit | Compatibility | SHA-256 (locally generated) |
|---|---|---|---|---|
| `ent3-0.1.0-py3-none-any.whl` | `0.1.0` | `42703f89e20a4aa613b4713305671720b1d35de2` | Project requires Python `>=3.12,<3.13`; wheel tag `py3-none-any` | `c778ce6b5d26d6684ab9bdfd251a9590a07c19e416ad5eec0e067c1c79d8bd08` |

| Input | SHA-256 |
|---|---|
| Checkpoint `uv.lock` | `a53a9d370096c5523dede7b352650f88a859d200f8d263e20aecca633c68eb24` |
| Exported runtime requirements | `e091dc6d77352d36b2e01d6a0f8661b31ac29b58fa884e8b670307d16a93b5ac` |
| Hash-constrained build requirements | `4c93afc69adc353f57e47e6ce48d752547f31945d8a977dd27b14fc5739be4d6` |

The dependency wheel inventory follows. Each wheel digest was computed locally and matched an allowed
hash in the checkpoint `uv.lock`; all 15 wheel artifacts passed that comparison (14 runtime wheels
plus setuptools for the build). This is reproducibility evidence, not independent authentication.

| Package | Version | Wheel filename | SHA-256 |
|---|---:|---|---|
| `alembic` | `1.20.1` | `alembic-1.20.1-py3-none-any.whl` | `9970712cfb81ea26c8658d378aaa5b8f6ff9146e5bb111d70497c164016cf598` |
| `annotated-types` | `0.8.0` | `annotated_types-0.8.0-py3-none-any.whl` | `f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0` |
| `cffi` | `2.1.1` | `cffi-2.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` | `c1453022f490d2459a11819d83ad1d586e9ff65a12ac3e705ffebd46d3685dcf` |
| `cryptography` | `46.0.7` | `cryptography-46.0.7-cp311-abi3-manylinux_2_34_x86_64.whl` | `42a1e5f98abb6391717978baf9f90dc28a743b7d9be7f0751a6f56a75d14065b` |
| `Mako` | `1.4.3` | `mako-1.4.3-py3-none-any.whl` | `723296007c870bfd6b3f0c3230dba7198096e5269297ebf5e4eff9e7ffa39d4f` |
| `MarkupSafe` | `3.0.4` | `markupsafe-3.0.4-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl` | `8e124f974786f831d6043728e38296969d3579db8896fe004682f5758e613581` |
| `psycopg` | `3.3.9` | `psycopg-3.3.9-py3-none-any.whl` | `d2d7d04a1ce6dab4f5b27316bea3b52585cafa2f2d631e5b09dd69823f5c26f6` |
| `psycopg-binary` | `3.3.9` | `psycopg_binary-3.3.9-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` | `a99f0b9a19ed7a56bf5d6776456b8f15f5364db8853b0f5d184db394a45c391d` |
| `pycparser` | `3.12` | `pycparser-3.12-py3-none-any.whl` | `a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e` |
| `pydantic` | `2.14.4` | `pydantic-2.14.4-py3-none-any.whl` | `653a2ad9f6d8858529c77c72717d0ea991d6c6837fe683246b2f4b2bbfc3fadc` |
| `pydantic_core` | `2.50.5` | `pydantic_core-2.50.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` | `470bbc2495367f60d3ca849a8039e4c164701d10637e7743f4427d92651bdb6d` |
| `setuptools` | `84.2.1` | `setuptools-84.2.1-py3-none-any.whl` | `ca140b45d5325a9478f880e351484f62fef15f336462e449ca0c03c873d589c2` |
| `SQLAlchemy` | `2.1.10` | `sqlalchemy-2.1.10-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl` | `e2a8b2602a100a9c57ce82e9f346360f26348f4da1ec288f7c72b1b08c4e3ca0` |
| `typing_extensions` | `4.16.0` | `typing_extensions-4.16.0-py3-none-any.whl` | `481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8` |
| `typing-inspection` | `0.4.5` | `typing_inspection-0.4.5-py3-none-any.whl` | `bc210535442b39e1bf2805e0c7a17dfd6a4ace760c84c7f7d16245d23a6b1c39` |

The application wheel SHA-256 and inventory file are locally generated and unsigned. Before privileged
installation, an owner must review and approve the inventory and obtain/authenticate the expected
wheel digest through a separate trusted release channel. A checksum stored beside the wheel alone is
not independent release evidence.

## 4. Disposable offline installation and entry points

The wheel and runtime requirements were installed into a disposable unprivileged CPython 3.12 venv
using `uv pip sync --python <venv>/bin/python --offline --no-index --find-links <wheelhouse>
--require-hashes --strict runtime-requirements.txt`, followed by offline installation of the wheel
with `uv pip install --python <venv>/bin/python --offline --no-index --no-deps <wheel>`. The first
isolated test environment passed `uv pip check`. Verification was repeated in a fresh venv after
clearing inherited Conda variables.

`python -I` reported the installed `ent3` import beneath the disposable venv's
`lib/python3.12/site-packages`; the writable checkout did not appear in `sys.path`, and `CONDA_PREFIX`
was unset. `uv pip check` exited 0 with all installed dependencies consistent. All five commands
below exited 0 with `--help`; no operational service was started:

| Executable | Result |
|---|---|
| `ent3-generation-anchor --help` | PASS, exit 0 |
| `ent3-recovery-authority --help` | PASS, exit 0 |
| `ent3-recovery-admin --help` | PASS, exit 0 |
| `ent3-backup-authority --help` | PASS, exit 0 |
| `ent3-backup --help` | PASS, exit 0 |

An initial disposable-install attempt used `uv sync --python` in the archived source directory; uv
created a `.venv` there, so that attempt did not target the intended venv and its dependency check
failed. The temporary source archive and that venv were removed. The successful verification above
used a fresh explicit venv and `uv pip sync`; no project-checkout file or permanent host path was
changed.

## 5. OP-03B directory evidence and backup limitation

The owner reports all 17 approved persistent directories were manually created and verified. Exact
expected paths, ownership, and modes remain in the canonical directory block and filesystem matrix
in report 20. The verified `/opt/ent3` parent is `root:root` 0755. The verified
`/srv/ent3-backups/postgres` destination is `ent3-backup:ent3-backup` 0700. On 2026-12-06 the `/`
filesystem was `/dev/nvme1n1p2`, ext4, with approximately 2.6 TB available; it is the same physical
storage failure domain as PostgreSQL data and the Git checkout. The owner reports no symbolic links
in the provisioned trees. The unprivileged cross-check independently inspected accessible paths but
could not traverse the two mode-0700 leaves under protected parents; it did not use sudo. Directory
metadata alone does not establish effective service isolation; the unit sandbox, credentials,
supplementary groups, executable permissions, and actual service-identity write checks remain gates.

Conditional development use of `/srv/ent3-backups/postgres` remains limited to the initial encrypted
development backup and isolated restoration drill. Recheck free bytes and inodes before each run;
define an owner-approved reserve, record set sizes after publication, and monitor growth against
retention. Encrypted payloads do not protect against full physical disk or host loss. Independent
backup storage is required for disaster recovery.

## 6. Prepared protected installation procedure (not executed)

Owner approval and an authenticated expected digest are prerequisites. Transfer the reviewed bundle
into `/var/cache/ent3/releases/RELEASE` through an approved channel and have an administrator establish
root ownership and non-writable modes before running these commands. The bundle contains only the
wheelhouse, hash-locked `runtime-requirements.txt`, application wheel, and owner-approved
`approved-SHA256SUMS`; do not run an installer script from it. These commands use the system Python
and pip modules, no network, and explicit paths. Their contents are proposed commands only; no `sudo`
command below was executed.

```sh
rtk proxy sudo bash -eu <<'SH'
test "$(stat -c '%U:%G:%a' /var/cache/ent3/releases/RELEASE)" = root:root:755
if find /var/cache/ent3/releases/RELEASE -xdev ! -user root -print -quit | grep -q .; then
  printf '%s\n' 'STOP: staged input is not root-owned' >&2
  exit 1
fi
if find /var/cache/ent3/releases/RELEASE -xdev -perm /022 -print -quit | grep -q .; then
  printf '%s\n' 'STOP: staged input is group/other writable' >&2
  exit 1
fi
sha256sum --check --strict /var/cache/ent3/releases/RELEASE/approved-SHA256SUMS
SH
rtk proxy sudo /usr/bin/python3.12 -m venv /opt/ent3/venv
rtk proxy sudo /opt/ent3/venv/bin/python -m pip --isolated install --no-index \
  --find-links /var/cache/ent3/releases/RELEASE/wheelhouse \
  --only-binary=:all: --require-hashes \
  -r /var/cache/ent3/releases/RELEASE/runtime-requirements.txt
rtk proxy sudo /opt/ent3/venv/bin/python -m pip --isolated install --no-index --no-deps \
  /var/cache/ent3/releases/RELEASE/ent3-0.1.0-py3-none-any.whl
rtk proxy sudo /opt/ent3/venv/bin/python -m pip check
rtk proxy sudo /opt/ent3/venv/bin/python -I -c 'import ent3; print(ent3.__file__)'
rtk proxy sudo find /opt/ent3/venv -xdev -perm /022 -print
rtk proxy sudo find /opt/ent3/venv -xdev ! -user root -print
rtk proxy sudo test -x /opt/ent3/venv/bin/ent3-generation-anchor
rtk proxy sudo test -x /opt/ent3/venv/bin/ent3-recovery-authority
rtk proxy sudo test -x /opt/ent3/venv/bin/ent3-recovery-admin
rtk proxy sudo test -x /opt/ent3/venv/bin/ent3-backup-authority
rtk proxy sudo test -x /opt/ent3/venv/bin/ent3-backup
rtk proxy sudo -u ent3-anchor test ! -w /opt/ent3/venv
rtk proxy sudo -u ent3-recovery test ! -w /opt/ent3/venv
rtk proxy sudo -u ent3-backup-authority test ! -w /opt/ent3/venv
rtk proxy sudo -u ent3-backup test ! -w /opt/ent3/venv
```

The staging `find` commands, installed-tree `find` commands, and service identity write checks must
produce no paths/succeed respectively. Separately verify the isolated import path is inside the venv
and outside the project checkout, and record installed package versions and hashes. A failed check
blocks unit installation and activation. No executable installation script from a user-writable
location is run as root.

## 7. Remaining blockers and preserved state

* Owner review and approval of the inventory and the independently authenticated wheel digest.
* A protected root-owned transfer/staging bundle; no artifact has been staged in `/var/cache`.
* Privileged installation into `/opt/ent3/venv` and post-install service-identity write checks.
* Unit installation/verification against the installed executable targets and later separate service
  activation approval.
* Credential/key ceremonies, database role provisioning, runtime migration/activation, and backup/
  restoration acceptance remain separate work.

No source or canonical definitions were changed. INF-A, PG-A, DB-A, DA-001, DA-002, DA-003, and
T01-D12 are preserved. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**. No commit or push was made.

## OP-03C-B re-audit (2026-12-06)

The accepted application wheel and 15 dependency/build wheels still exist and their digests match
the OP-03C-A inventory; all dependency/build wheel hashes still match checkpoint `uv.lock`. The
known uv-generated `dist/.gitignore` marker is not a deployment artifact. Python 3.12.3, pip 24.0,
venv/ensurepip, and systemd-analyze 255.4 are available.

A second unprivileged offline build from the same commit and setuptools build wheel exited 0. Its
wheel SHA-256 is `f0fa6fc7b2073b092105076804aead973ad13cbd925c09241a7e71de4f23a18d` versus the accepted
wheel digest `c778ce6b5d26d6684ab9bdfd251a9590a07c19e416ad5eec0e067c1c79d8bd08`. All 37 archive
member names and uncompressed bytes matched; five dist-info entries had differing ZIP timestamps.
Byte-for-byte reproducibility is not demonstrated. The second wheel remains separate and did not
replace the accepted wheel.

The owner accepted the original wheel digest for local development installation and accepted
content-level reproducibility while retaining the byte-level and publisher-attestation limitations.
No privileged command was executed, and `/opt/ent3/releases` and `/opt/ent3/venv` remain absent.
Post-install executable and unit verification remain pending.

## OP-03C-B final command correction (2026-12-06)

The runtime requirements file was re-exported from the same locked checkpoint. After excluding its
two path-specific autogenerated comment lines, the export body matched; all 15 requirement records
are exact version pins with hashes present in `uv.lock`. It contains no remote direct references,
nested requirement directives, editable entries, or index overrides. Its recorded SHA-256 is
`e091dc6d77352d36b2e01d6a0f8661b31ac29b58fa884e8b670307d16a93b5ac`; the owner-run staging block
checks that fixed digest before copying. The pip installation block uses `--no-index`,
`--only-binary=:all:`, `--require-hashes`, `--isolated`, an explicit system Python 3.12 executable,
and a sanitized environment. It executes no code from the writable checkout.

Corrected direct-sudo staging, installation, post-install verification, and non-destructive failure
instructions are provided in the OP-03C-B final command correction. Writable-mode checks exclude
symbolic links; the venv interpreter links are checked separately against `/usr/bin/python3.12` and
root-controlled targets. Effective write-denial checks model the configured service UIDs and exact
supplementary GIDs, and account for ACLs. The checksum failure command changes to the release
directory before checking relative manifest entries. Shell syntax and documentation whitespace
checks passed. No sudo command was executed and no privileged state changed.

## OP-03C-R2A — version metadata and producer provenance (2026-12-07)

Starting source baseline: `c678e6ce58f0f145f519f4323460c02c8c477603`. The application version is
`0.2.0`. `src/ent3/version.py` is the single source used by ENT3 event producers; `pyproject.toml`
and the root `ent3` package entry in `uv.lock` carry matching `0.2.0` packaging metadata. A unit
test asserts all three agree. The project keeps a static PEP 621 version because the locked `uv`
workflow requires a statically resolvable root package version; changing it to setuptools dynamic
metadata caused `uv lock --check` to consider the lock stale. No dependency or build-system version
was changed.

The security-audit envelope and task-submission event producers now read `__version__` from the
shared module. A unit test verifies security-audit envelope provenance, and the PostgreSQL outbox
integration test now asserts task-submission event provenance. Event schema names, schema versions,
and validation rules are unchanged. Existing persisted event rows are not rewritten; the new version
applies only to events emitted by the 0.2.0 source.

Validation on this source tree: all unit and contract tests passed (**200 passed**); Ruff passed;
mypy passed for 34 source files; `uv lock --check` passed; `git diff --check` passed. The PostgreSQL
outbox integration file collected **4 tests** without execution. Database integration tests were not
run because this task prohibited database changes and those tests require a controlled database
fixture; the earlier accepted isolated regression baseline remains **230 passed, 0 skipped, 0 failed**
from MNT-I04A-R2 and was not rerun here.

No artifact was built, installed, or activated. The protected 0.1.0 wheel remains at
`/opt/ent3/releases/0.1.0/ent3-0.1.0-py3-none-any.whl` with SHA-256
`c778ce6b5d26d6684ab9bdfd251a9590a07c19e416ad5eec0e067c1c79d8bd08`; `/opt/ent3/venv` and the
release directory remain root-owned and unchanged. The local working tree's unrelated `lib` and
`python3.12` artifacts remain untouched. Operational backups remain disabled; P01-T03 remains
**PARTIAL — ACCEPTANCE PENDING**.

## OP-03C-R2B — isolated PostgreSQL regression validation (2026-12-07)

Validation used the current 0.2.0 source at approved baseline `c678e6ce58f0f145f519f4323460c02c8c477603` plus the authorized R2A changes. Pytest collected **232 tests**, two more than the accepted MNT-I04A-R2 inventory of 230: the new `tests/unit/test_version.py` adds two metadata/producer-version consistency tests. The outbox producer assertion was added to an existing integration test and adds no test case. The final complete run passed **232 passed, 0 skipped, 0 failed** in 17.14 seconds. The earlier 230/0/0 result remains historical evidence and was not rewritten.

The run followed the accepted MNT-I04A-R2 disposable-cluster procedure, with approved PostgreSQL image digest `sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328` (`linux/amd64`), rootless Docker, loopback-only host port `127.0.0.1:55439`, fresh run-owned volume/network/container, and run token `20261207-4e6172a2`. The isolated server was PostgreSQL 18.7 (`server_version_num=180007`), PGDATA `/var/lib/postgresql/18/docker`, system identifier `7716354247217803307`. Each migration and database-mutating test phase checked the container ID, image, port, PGDATA, and system identifier. Six run-only databases reached migration head `ad4c2b9e6f10`; the upgrade database successfully migrated from `6c2a8b7d4e91` through head. Empty `ent3_dev` and `ent3_test` sentinels existed only inside this separate cluster. Public CONNECT was false throughout, and the final effective CONNECT matrix denied all test roles access to both sentinels and the migration-only databases.

The cluster used a separate rootless Docker bridge with PostgreSQL published only on loopback. The bridge was not configured as internal/no-egress because this rootless Docker setup does not support the required published host port on an internal network; the regression tests did not require external services.

Preliminary setup corrections stayed inside the disposable cluster. The initial core migration hit the PostgreSQL 18 image's default lack of `CREATE` on schema `public` for Alembic's version table; `CREATE` was granted to `ent3_migrator` only in the six run databases during migration and revoked afterward. A preliminary transition run showed the non-superuser bootstrap fixture could not observe lock waits because `pg_read_all_stats` membership had `INHERIT FALSE`; the membership was corrected to `INHERIT TRUE` only in the isolated cluster. After an interrupted test left its temporary trigger function behind, only the run-owned transition database was recreated with zero active sessions and migrated again. The clean transition rerun passed **3/3**. No assertion, skip, production source, or existing database was changed to address these setup findings.

Targeted final results were boundary **6/6**, recovery service **5/5**, recovery transitions **3/3**, recovery consumption **11/11**, and outbox **4/4**; both new version unit tests passed. The full suite then passed **232/0/0**. In the isolated core database, read-only inspection found two emitted `task.submitted` lifecycle events, both with `source_version=0.2.0`. The security-audit envelope unit test also verified the current shared producer version. No migration or test rewrites historical event provenance: every database write in this run was confined to the newly initialized disposable cluster, and existing PostgreSQL database contents were not queried or modified.

Ruff passed; mypy passed with no issues in 34 source files; `uv lock --check` passed; `git diff --check` passed. A parsed comparison of HEAD's `uv.lock` with the working copy, normalizing only the root `ent3` version, was identical: all dependency versions, graph edges, sources, and hashes are unchanged. Static `pyproject.toml` version metadata remains `0.2.0`, consistent with `src/ent3/version.py` and the lock root package.

The run-owned container (`5779fb1cff6ac5f17df27cb6b98fe503621ec98bc2486d56b94759064dd9bc6e`), volume, network, temporary credentials, SQL, and logs were removed. The run container PID `1079448`, PGDATA, and system identifier were checked before stopping. Port 55439 is free. Existing `ent3-postgres-1` remained running with ID `79d2278121d697bbebc6d0b1b76ea2bec081f4b4142454cddc5350b3baf0c85b`, loopback port 55432, and existing volume `ent3_ent3_pgdata`; only container and volume metadata were inspected. No existing database contents or role catalog were queried. The approved installed 0.1.0 release and environment remain unchanged; no artifact was built or installed. Operational backups remain disabled, and P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

### Proposed R2B Git checkpoint

The exact eight-file checkpoint inventory is:

1. `docs/architecture/ai_factory_vnext/21_OP_03C_A_ARTIFACT_PREPARATION_REPORT.md`
2. `pyproject.toml`
3. `src/ent3/persistence/events.py`
4. `src/ent3/persistence/repositories.py`
5. `src/ent3/version.py`
6. `tests/integration/persistence/test_postgres_outbox.py`
7. `tests/unit/test_version.py`
8. `uv.lock`

Proposed commit message: `feat: release ENT3 0.2.0 metadata and event provenance`. No files were staged or committed. Unrelated untracked `lib` and `python3.12` remain excluded and untouched.
