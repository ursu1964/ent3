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

## OP-03C-R2C — reproducible 0.2.0 artifact build (2026-12-07)

The owner accepted byte-for-byte reproducibility. Two unprivileged offline builds were made from
separate `git archive` extractions of approved commit
`e62c84e2ac22b74f6a5df96660f1db52e16032f2`, using CPython 3.12.3, uv 0.12.0, setuptools 84.2.1,
the committed locked dependency inputs, and
`SOURCE_DATE_EPOCH=1796605234 TZ=UTC LC_ALL=C PYTHONHASHSEED=0`. Both 96,542-byte wheels have
SHA-256 `570bda900ea809a610439d0e82474c5cd6901b6b97691e03109bd05f61a72253`. Archive member bytes,
ordering, metadata and timestamps were identical. Both candidate wheels remain at their separate
build paths under `/tmp/ent3-op03c-r2c-20261207/build-{1,2}/dist/`.

The full runtime and build-only dependency inventory, filenames, versions, sizes and lock hashes are
recorded in `/tmp/ent3-op03c-r2c-20261207/ARTIFACT_INVENTORY.md`. The active Linux CPython 3.12
runtime set is 14 wheels; the source wheelhouse also contains the separately locked setuptools
build wheel. Runtime requirements SHA-256 is
`92a1d88367abcc1a6c4e72816e8b1ed6cfd48331bd4db3f19d00119e73a4c8dc`; build requirements SHA-256
is `4c93afc69adc353f57e47e6ce48d752547f31945d8a977dd27b14fc5739be4d6`; wheel inventory SHA-256
is `581e8d23569dab535436a68114db1b083bde4a071c06fae606fc03d8e1329b10`. These local digests are
checked against the accepted inventory and committed lock hashes; they are not publisher signatures.

Disposable offline installation, dependency consistency, isolated import location, version/provenance
and five `--help` checks passed. The R2C acceptance remains artifact-preparation evidence only; no
protected artifact was installed. Operational backup execution remains disabled by the committed
fail-closed implementation guard.

## OP-03C-R2D — protected staging and installation preparation (2026-12-07)

The approved candidate is build 1 at
`/tmp/ent3-op03c-r2c-20261207/build-1/dist/ent3-0.2.0-py3-none-any.whl`, size 96,542 bytes,
SHA-256 `570bda900ea809a610439d0e82474c5cd6901b6b97691e03109bd05f61a72253`. Build 2 remains
preserved for comparison with the same digest. The standard release build record retains the
approved commit-derived `SOURCE_DATE_EPOCH=1796605234` and UTC/locale/hash-seed controls.

Owner-readable, unprivileged-prepared R2D files are available for review:

| File | Path | Size | Mode | SHA-256 |
|---|---|---:|---:|---|
| Root-controlled stage wrapper | `/tmp/ent3-stage-release-0.2.0.sh` | 2,094 bytes | 0600 | `73a7ce2387ad2d513b5ff3010cff8f075c744f67e52685c01e43cacb9e0fbc23` |
| Descriptor-copy helper | `/tmp/ent3-release-copy-0.2.0.py` | 23,082 bytes | 0600 | `d1fb6c9741e0c9e7bad4885d0a17df02201219e32880e828499b3326eb126549` |
| Offline versioned installer | `/tmp/ent3-install-release-0.2.0.sh` | 8,443 bytes | 0600 | `487e9d52d8f5174cb56ced790a0b4cb2bebbb415988e42eee815c1865e8a13a3` |

The two Bash scripts pass `bash -n`; the helper passes Python AST parsing. Its isolated unprivileged
self-test passed eight positive/negative checks: descriptor copy and digest, no-overwrite, symlink
input rejection, traversal rejection, digest mismatch and partial-file cleanup, symlink-parent
rejection, base ACL acceptance, and named ACL rejection. An assembled temporary release passed
checksum-manifest verification for all 22 staged payload files; a modified wheel was rejected by the
same manifest. No privileged staging or installation test was run.

R2D-R1 replaces root pathname copying from user-writable `/tmp` with a root-controlled Python helper
using `openat`-style directory descriptors, `O_NOFOLLOW`, regular-file checks, `O_EXCL` destination
creation and streaming SHA-256 verification. It stages the approved wheel, runtime and build
requirements, all runtime/build wheels, `uv.lock`, wheel inventory, full artifact inventory, fixed
source commit marker and a pinned `SHA256SUMS` manifest. The helper validates protected parent
ownership/modes/ACLs and staged file ownership/modes/hashes. The installer verifies the complete
staged tree and ACLs before using a trusted release working directory and isolated Python commands.
It verifies the system interpreter path and venv symlink targets before pip uses the venv. Any partial
release or venv remains for inspection; no script overwrites or cleans versioned state.

The scripts and helper have not been executed with privilege. They do not change `/opt/ent3/venv`,
`/opt/ent3/releases/0.1.0`, service units, activation links, databases or storage. Effective service
identity checks are prepared using `/usr/bin/setpriv` with explicit UIDs, GIDs and supplementary
groups; no `sudo -G` identity simulation is used.

R2D-R1 adds a root-controlled, no-replace transfer plan for the scripts/helper: unprivileged `cat`
streams bytes to `sudo tee` in the protected tools directory; root verifies each independently
pinned digest, then publishes each with `ln -T` so an existing final name cannot be overwritten.
The staging and installer wrappers verify the protected helper digest before execution. Protected
parents and staged files require base ACLs only, exact root ownership and exact modes. The installer
checks root-controlled interpreter path ownership, modes and ACLs before running Python, then checks
the created venv interpreter links resolve only to `/usr/bin/python3.12` (or remain inside the venv).

R2D-R1 provenance pins: manifest SHA-256
`049f2527e4fd783d1567c567f89eb79682686a4e2f38b50969057b4586ef1510`; `uv.lock` SHA-256
`7ae59fa1e28f66e29ce29dc34def2666245d8ddf1cfa6fbd69eb1664aba7acbd`; artifact inventory SHA-256
`39b027dad8742c6c38dd5457b62022359f1dd3378a2f46330f0af4f06c799803`; source marker SHA-256
`15c1e222481126fd24f60f1bbf9233ab82b70aa6f34c4368661dd03269f979fc`. The manifest covers the
application wheel, lock and requirements files, inventory, source marker and all 15 runtime/build
wheels. Its own digest is pinned independently in the root helper and installer.

The verified setpriv invocation model is `/usr/bin/setpriv --reuid=UID --regid=GID --groups=GIDS
--no-new-privs --inh-caps=-all --ambient-caps=-all --bounding-set=-all -- COMMAND`. The intended
identity tuples are anchor `995:982` groups `978`; recovery `994:981` groups `978,977`; backup
`993:980` group `976`; backup authority `992:979` group `976`; and owner recovery-admin `1000:1000`
group `977`. The host setpriv help confirms these options; identity-switched commands remain
unexecuted pending the owner's privileged execution.

Proposed versioned destinations are `/opt/ent3/releases/0.2.0` and
`/opt/ent3/releases/0.2.0/venv`. Protected script transfer, staging and installation commands, plus
effective identity checks, are provided in the OP-03C-R2D review response. They have not been
executed. Post-install review must check all five `--help` commands: generation anchor as
`ent3-anchor` with GID 978 supplementary; recovery authority as `ent3-recovery` with GIDs 978,977;
recovery admin as owner UID 1000 with GID 977; backup authority as `ent3-backup-authority` with GID
976; and backup as `ent3-backup` with GID 976. All four service identities must also fail effective
write checks against the new release and venv. These checks do not activate any service.

Rollback remains non-destructive: retain the existing 0.1.0 release and `/opt/ent3/venv`; do not
switch units or symlinks in this preparation. Any later activation requires separate approval. If
that activation is authorized and fails, revert the separately reviewed service configuration to
its recorded 0.1.0 executable paths; do not remove either release automatically. No privileged
staging or installation was performed. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

### OP-03C-R2D-R2 — unprivileged source export and negative-test correction (2026-12-07)

REL-C08 and REL-C09 are resolved in the preparation artifacts below. This addendum supersedes the R2D-R1 helper mechanism and the earlier self-test count for review of the corrected procedures; the historical R2D-R1 results remain recorded as historical results.

The root staging helper no longer opens any artifact source under `/tmp`. It starts the separately reviewed exporter through `/usr/bin/setpriv`, explicitly switching to UID:GID `1000:1000`, clearing supplementary groups, dropping capabilities and setting `NoNewPrivileges`. The exporter opens the approved source tree and files by directory descriptors with `O_NOFOLLOW`; it requires regular files, checks each pinned size and SHA-256, and writes a framed stream. The root receiver accepts only the 23 independently pinned files, checks each declared size before creating the destination, enforces the 20,000,000-byte aggregate ceiling and transfer timeout, streams SHA-256 verification into root-controlled `O_EXCL|O_NOFOLLOW` destinations, rejects truncated/oversized/trailing data and nonzero exporter exit, and removes only an incomplete current file. A failed stage leaves the versioned partial release for inspection; the procedure never overwrites or cleans that release automatically. The approved application wheel remains pinned to SHA-256 `570bda900ea809a610439d0e82474c5cd6901b6b97691e03109bd05f61a72253`.

| Review artifact | Path | Size | Mode | SHA-256 |
|---|---|---:|---:|---|
| Sanitized staging wrapper | `/tmp/ent3-stage-release-0.2.0.sh` | 2,094 bytes | 0600 | `d099cc4facfc477d6b8d579a0c0d6bb1c0846f04dea58d018dcf63028f8aa89c` |
| Root descriptor receiver/verifier | `/tmp/ent3-release-copy-0.2.0.py` | 29,684 bytes | 0600 | `d11c81c2f652aa00df153b9efb0ddf853ecae7b02ce191bcefc7b48fb425240a` |
| Unprivileged source exporter | `/tmp/ent3-export-release-0.2.0.py` | 7,693 bytes | 0600 | `d8033517bf37615edcfc41723ba45244b8f8ceaf372aadbec2a6fbf25c44f53f` |
| Offline versioned installer | `/tmp/ent3-install-release-0.2.0.sh` | 8,443 bytes | 0600 | `bcd213af5d3ee634ac1ad0fe39ad1942c6678a62ef9509df1f6fa7d90823478f` |

The wrapper and installer pin the corrected root-helper SHA-256. The exporter is not a privileged input: it runs only as UID 1000 and its output is treated as untrusted until the root receiver verifies the pinned framing, per-file sizes and digests. The SHA256 manifest, source commit, `uv.lock`, artifact inventory, requirements, application wheel, runtime wheels and build wheel are included in the 23-file stream. The root receiver independently pins their values; the wheel remains independently pinned to the approved digest above.

Validation performed without sudo or privileged staging:

- `bash -n` passed for both shell scripts (exit 0).
- Python AST parsing passed for the receiver and exporter.
- The corrected receiver self-test passed 13 isolated checks: valid bounded copy/digest, no-overwrite, oversized frame rejection, truncated payload rejection and partial cleanup, incorrect digest rejection and partial cleanup, trailing data rejection, truncated header rejection, detection of unexpected success, symlink rejection, path traversal rejection, symlink-parent traversal rejection, base ACL acceptance and named ACL rejection. Each negative case uses an exception-assertion helper with `try/except/else`; unexpected success raises an assertion and cannot be mistaken for the expected rejection.
- Unprivileged end-to-end exporter/receiver stream integration passed for all 23 files and 17,905,987 bytes. Every received file matched its pinned size and SHA-256; exporter exit status was 0. The integration wrote only to a disposable temporary directory.
- The final helper digest pinned by both shell scripts matches the receiver file. The approved application wheel digest remains unchanged.
- `git diff --check` passed. ShellCheck is not installed. No privileged command, staging, installation, service activation, database operation or storage operation was performed.

Manual review/execution sequence remains gated and has not been run: first transfer the three protected tools into a new root-owned `/root/ent3-release-tools` directory with no-overwrite temporary-file handling and verify their listed hashes; leave the exporter at its fixed UID-1000-readable `/tmp` path; then execute the stage wrapper under a sanitized root environment; only after reviewing the completed staged inventory may the separate offline installer be run. Any failure leaves the existing 0.1.0 release and shared `/opt/ent3/venv` untouched. Operational backup execution remains disabled. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

### OP-03C-R2D-R3 / OP-03C-R2F — ACL correction and final verification preparation (2026-12-07)

REL-C12 corrected the ACL parser to compare normalized tuple records. Direct isolated `verify_no_named_acl()` checks now accept a base ACL and reject named, mask, and default ACL entries. The receiver self-test passed 17 checks. The corrected helper SHA-256 is `37ba49ea1395e68cadeeb437f3f21409b30bd035402aeed0edd98e091b820b81` (30,579 bytes); the dependent staging wrapper is `56f980b2b18d64d2d39ecd63c11d10e644b34537e5a28b349abe1f12d823291d` (2,094 bytes), and the installer is `59af1b00710c9d94401941924ebadab8ffbd62beabc6b72aae5f8ed12a8eb984` (8,443 bytes). The unprivileged transfer script is 9,633 bytes with SHA-256 `4cabf933e09c16c4f2fad435d023c35bc3fe4649e5f69b203d6181d4d5a391a8`. All dependent pins were checked. The accepted 0.2.0 wheel remains SHA-256 `570bda900ea809a610439d0e82474c5cd6901b6b97691e03109bd05f61a72253`.

The owner reports that protected staging and offline installation completed successfully at `/opt/ent3/releases/0.2.0` and `/opt/ent3/releases/0.2.0/venv`. This is owner-reported completion, not independently observed verification evidence. OP-03C-R2F verification remains pending until the owner records read-only evidence for: (1) release and venv ownership, modes, exact base ACLs, symlink targets, and all artifact digests; (2) installed ENT3 and dependency versions plus `pip check` and isolated import location; (3) effective write denial for anchor `995:982` groups `978`, recovery `994:981` groups `978,977`, backup `993:980` group `976`, and backup authority `992:979` group `976`; (4) all five CLI `--help` checks under their intended identities, including recovery-admin as owner UID 1000 with supplementary GID 977; (5) continued 0.1.0 release wheel/version and shared `/opt/ent3/venv` metadata; (6) protected rollback-tool inventory; and (7) unchanged systemd unit states, activation symlinks, and backup scheduling. The exact owner-run read-only procedure is provided in the OP-03C-R2F response. Do not treat the reported installation as complete OP-03C-R2F acceptance until those outputs are reviewed.

No privileged verification was performed for this addendum. No unit was installed, loaded, enabled, or started here; no database or backup operation was performed. Operational backup execution remains disabled and P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## OP-03C-R2F — owner-reported final operational verification and acceptance (2026-12-07)

The owner reports that consolidated read-only operational verification completed successfully. OP-03C-R2A through OP-03C-R2F are recorded **COMPLETE** for the 0.2.0 release preparation and protected installation work. This final evidence supersedes the earlier R2F-pending statements above. The full verifier reviewed for execution was `/tmp/ent3-op03c-r2f-verify.sh`, SHA-256 `f91a20195247115101b0041882884721b9492d345110ac7fad1527ae0e90dee7`.

The approved 96,542-byte application wheel `ent3-0.2.0-py3-none-any.whl` has SHA-256 `570bda900ea809a610439d0e82474c5cd6901b6b97691e03109bd05f61a72253` and source commit `e62c84e2ac22b74f6a5df96660f1db52e16032f2`. Its two independent unprivileged offline builds from that committed source were byte-for-byte reproducible, using commit-derived `SOURCE_DATE_EPOCH=1796605234`, UTC, `LC_ALL=C`, and `PYTHONHASHSEED=0`. The accepted source provenance, locked dependency inventory, wheel hashes, metadata and archive comparisons remain recorded in R2C above. The accepted full regression result is **232 passed, 0 skipped, 0 failed**; it is the R2B result and was not rerun for this report update.

Protected staging and offline installation were verified at `/opt/ent3/releases/0.2.0` and `/opt/ent3/releases/0.2.0/venv`. The owner reports successful checks of the installed distribution inventory and approved dependency versions, including pip; dependency consistency; release and artifact ownership, modes, ACLs and hashes; exact interpreter symlink targets and protected interpreter paths; and absence of special file types in the release tree. REL-C01–REL-C12 installation findings are recorded resolved, including bounded unprivileged artifact transfer, protected no-overwrite publication, digest/size validation, ACL validation and offline hash-locked installation.

The owner reports that all four intended service identities passed effective release-tree write-denial checks with their approved supplementary groups, and all five CLI `--help` checks passed under their intended identities. Owner UID 1000 was checked using `setpriv --init-groups`; the initialized supplementary group inventory matched account data after excluding primary GID 1000 and included required GID 977. VER-C01–VER-C07 verification corrections are recorded resolved, covering exact distribution inventory, interpreter symlink and ancestor validation, special-file rejection, owner group initialization, shell isolation, rollback path/hash verification, and successful unfiltered systemd queries with internal ENT3-name matching.

The owner reports that the REL-C12 protected tools and rollback copies passed their pinned digest, size, ownership, mode and ACL checks. The rollback directory checked was `/root/ent3-release-tools-rollback-r2d-r2`. The final systemd and activation-link checks found no ENT3 service activation; no service was activated by this work. Release activation remains **DEFERRED**. Operational backup execution remains **DISABLED**.

The 0.1.0 wheel and existing shared `/opt/ent3/venv` were checked for continued presence and expected version/functionality. Byte-for-byte preservation of the 0.1.0 environment is **not established**, because no complete pre-upgrade environment inventory was available. This limitation remains explicit; no claim of byte-for-byte environment preservation is made.

This acceptance entry records owner-provided consolidated verification evidence; no privileged verification command was executed as part of this documentation update. No database, service, backup, or storage operation was performed. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**.

## OP-03C-VAL06–VAL08 — ENT3 0.3.0 reproducible artifact and protected deployment acceptance (2026-12-07)

The owner accepted VAL-08 consolidated operational verification. This addendum records the
ENT3 0.3.0 build, minimal deployment set, protected installation, and accepted verification
results. It supplements the historical 0.1.0 and 0.2.0 records above; it does not replace or
rewrite their artifact, regression, or installation evidence.

### VAL-06 — reproducible artifact provenance

The application source was taken only from commit
`f79116811e3bc61c3620c3ce11b284ae471b1bc1` using two independent `git archive` extractions.
The archive SHA-256 was
`84815a9b8b922ce7e5a5928f1579e2d5bcafe4df655f0c7a915a065d93d9cde3` (2,017,280 bytes).
Both unprivileged offline builds used CPython 3.12.3, uv 0.12.0, setuptools 84.2.1,
`SOURCE_DATE_EPOCH=1796655251`, `TZ=UTC`, `LC_ALL=C`, and `PYTHONHASHSEED=0`, with separate
empty uv caches. Both builds exited 0 and produced the 96,958-byte wheel
`ent3-0.3.0-py3-none-any.whl`, SHA-256
`a757e30b926a1ab9d6b4559b02b5819bb691a36f61840cd2bc2cbebb39f04b37`.

The two wheels were byte-for-byte identical. All 39 ZIP members had matching order, contents,
timestamps, compression and inspected metadata; wheel `RECORD` validated the 38 payload
members. Metadata records ENT3 0.3.0, Python `>=3.12,<3.13`, and all five console entry
points. The committed `uv.lock` dependency graph, package versions, sources and hashes match
the previously accepted lock; the root ENT3 version is the release-specific change. The
14 runtime wheels and separate setuptools build wheel matched their lock hashes. These are
local reproducibility and lock-consistency results, not publisher signatures or independent
publisher attestations. Full VAL-06 build evidence and the 43-entry evidence manifest remain
at `/tmp/ent3-val06-f791168/`.

The disposable offline 0.3.0 installation passed `pip check`; its exact inventory was ENT3
0.3.0, 14 runtime dependencies, and pip 24.0, with no unexpected distribution. The import
resolved inside the disposable venv, all five CLI `--help` checks passed, and validation
configuration smoke checks accepted enabled and disabled modes while rejecting nine
missing, contradictory, malformed, duplicate, owner-UID, negative-UID or overlapping-peer
cases. No database was contacted or service started. The accepted VAL-04 regression baseline
remains **258 passed, 0 skipped, 0 failed**; it was not rerun as part of artifact preparation.

### VAL-07 — minimal deployment set and protected installation

The minimal deployment bundle is `/tmp/ent3-val07a-f791168/deployment-inputs`, separate
from the 43-entry build-evidence manifest. It contains exactly 20 files (19 files covered
by `SHA256SUMS` plus that manifest), totaling 17,023,664 bytes, and only the `wheelhouse`
subdirectory. The deployment set includes the application wheel, pinned runtime
requirements, committed `uv.lock`, source marker, 14 runtime wheels, runtime wheel inventory,
and checksum manifest. It excludes the setuptools build-only wheel and build evidence.
The independently pinned manifest SHA-256 is
`dde24772c0463bd3fb667fc47094e3edede24dc09be7e82d3be188fc800328c9`.

The owner accepted the protected installation under
`/opt/ent3/releases/0.3.0`, with its virtual environment at
`/opt/ent3/releases/0.3.0/venv`. Version-specific protected tools are under
`/root/ent3-release-tools-0.3.0`. The existing 0.1.0 and 0.2.0 releases, shared
`/opt/ent3/venv`, 0.2.0 protected tools, and 0.2.0 rollback files were preserved.
No configuration was installed and no release activation was performed.

Final VAL-07 deployment script pins, all owner-owned mode `0600` at preparation time:

| Script | Size | SHA-256 |
|---|---:|---|
| `/tmp/ent3-export-release-0.3.0.py` | 7,560 bytes | `3492e751d839a0f6527c50527f4d45cc7e5e5be53aaa3dd1f16b0a3b08c9da1c` |
| `/tmp/ent3-release-copy-0.3.0.py` | 29,972 bytes | `f4863c1cfec269f6e8b64aa8f2460811f976c0dc07ec8176ae7b7bbb568a0d99` |
| `/tmp/ent3-stage-release-0.3.0.sh` | 2,673 bytes | `7a9168a63f3fd42203f5c2ac025913f3bfe9ccfaf7143dbc7aafc4ddcae2ec45` |
| `/tmp/ent3-install-release-0.3.0.sh` | 9,005 bytes | `9a5bd3fd3c90670c2ac54be054945893ba1da4195717e4615db83fda990258b5` |
| `/tmp/ent3-transfer-release-tools-0.3.0.sh` | 11,706 bytes | `4520e0a238eb2f49261b451b2688a4afe17988651fb7adc418a18f33d81e644d` |
| `/tmp/ent3-op03c-val07a-verify.sh` | 37,255 bytes | `7b9d731aae34b7f553e47bafda4fc1a15d7d56d82ab7118d5927981723c5e3c5` |

VAL-07C-01 independently rechecked all six script sizes, UID:GID ownership `1000:1000`,
mode `0600`, and accepted SHA-256 pins. The deployment manifest digest matched; all 19
manifest entries passed; the exact file set was 20 files and 17,023,664 bytes. All five
unprivileged self-tests passed. The receiver reported 17 isolated positive and adversarial
checks; staging and installation invocation-environment checks passed; the transfer test
verified three pinned tool inputs sequentially and rejected existing destinations without
overwrite; verifier self-tests covered ACLs, owner group normalization, and systemd empty,
matching, unrelated and failed-query cases. No protected destination was created during
VAL-07C-01.

REL-C01–REL-C12 and VER-C01–VER-C07 corrections are retained in the final procedures:
unprivileged descriptor-based source reads and bounded transfer; no-follow traversal and
no-replace publication; pinned sizes and hashes; protected parent and ACL checks; isolated
privileged invocation and trusted working directory; offline binary-only hash-locked
installation; interpreter target checks; exact package inventory and special-file rejection;
initialized owner supplementary groups; rollback integrity; and unfiltered, fail-closed
systemd queries. VAL-DEP-C01–C03 additionally make validation smoke failures require the
expected Pydantic `ValidationError` details, run `pip check` for preserved 0.2.0, and require
checksum gates before owner execution.

### VAL-08 — accepted consolidated operational verification

The owner accepted VAL-08 as the consolidated operational verification for the protected
0.3.0 installation. Its accepted scope covered release and venv ownership, modes, ACLs,
artifact hashes and interpreter links; installed version and exact dependency inventory with
`pip check` and import isolation; effective write denial for all four service identities;
owner UID 1000 supplementary-group initialization; all five CLI help checks under their
intended identities; validation-enabled and validation-disabled configuration smoke tests;
preservation checks for earlier releases and the 0.2.0 protected tools and rollback copies;
and unchanged systemd activation state. These results establish protected installation
verification, not service activation or operational readiness.

The 0.1.0 and 0.2.0 environments retain their respective byte-for-byte limitations. For
0.1.0, the wheel and shared `/opt/ent3/venv` were checked for continued presence and expected
version/functionality, but no complete pre-upgrade environment inventory exists to prove
byte-for-byte preservation. For 0.2.0, its release wheel, versioned venv and `pip check`
were verified; byte-for-byte preservation cannot be established without a complete
pre-upgrade environment inventory. No claim of byte-for-byte preservation is made for
either earlier environment.

### Acceptance status

| Requirement | Status |
|---|---|
| VAL-D08 — T04/T05 task authorization integration | **PARTIAL**; integration remains deferred |
| VAL-D10 — separate versioned protected deployment | **COMPLETE** for the protected 0.3.0 release and accepted consolidated verification |
| Release/service activation | **DEFERRED** pending separate approval |
| Operational backup execution | **DISABLED** |
| P01-T03 | **PARTIAL — ACCEPTANCE PENDING** |

This addendum records the owner's accepted VAL-08 verification. No service activation,
database operation or backup execution is authorized by this documentation update.
