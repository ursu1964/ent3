# P01-T01 — Preferred Technology and Development Environment Assessment

- Project: ENT3
- Status: **ASSESSMENT ONLY — PYTHON 3.12 CONDITIONALLY PREFERRED; LOCAL OLLAMA RESTRICTED TO APPROVED DEVELOPMENT DATA; NO DEPENDENCIES INSTALLED**
- Evidence date: 2026-12-05
- Repository root: `/home/user/projects/ent3`

## 1. Selection authority and method

DR-08 approves individual evidence-based technology evaluation. ADR-009 and the stack in the P00-T06
approval are **preferred candidates**, not final selections. This assessment considers compatibility,
security, support lifecycle, operations, testability, performance uncertainty and rollback. It is not
a deployment plan, security certification, benchmark or implementation claim.

External support and compatibility facts below were checked against linked project/vendor
documentation on the evidence date; they must be rechecked at the actual selection gate because
software support and GPU wheel matrices change. No dependencies were installed and no service was
started.

## 2. Read-only workstation and repository evidence

Observed in the ENT3 development environment on 2026-12-05:

| Area | Observation | Boundary / implication |
|---|---|---|
| Repository | Root `/home/user/projects/ent3`; branch `main`; HEAD `4292dc5`; clean before P01-T01 edits. No application manifests, Dockerfile/Compose config, GitHub workflow, runtime modules or test suite were found by the scoped repository file search. | Repository documentation and host tools are not project integration. Working-tree state is point-in-time. |
| OS/architecture | Ubuntu 24.04-based Linux host, x86_64; kernel `7.0.0-44-generic`. | Supports the intended Linux-first development assessment; not a deployment platform approval. |
| CPU | Intel Core i9-12950HX; 16 physical cores / 24 logical CPUs. | Host capacity only; does not establish production sizing or application throughput. |
| Memory/storage | 62 GiB RAM (48 GiB available at sample); 3.7 TiB filesystem, 2.6 TiB free at sample; 8 GiB swap. | Available values change. Not an approved execution budget or retention capacity. |
| GPU | `nvidia-smi` reports NVIDIA RTX A4500 Laptop GPU, 16,384 MiB VRAM, driver 595.99.02, CUDA compatibility 13.2. At sample: 5,719 MiB in use and 23% utilization, with listed desktop/browser processes. | No inference workload was run. Do not infer free capacity, model fit or tokens/sec from this snapshot. Exact compute capability and sustained thermals were not independently validated. |
| Python | `python3` is 3.14.7; `/usr/bin/python3.12` is 3.12.3 and Python 3.13 is also on PATH. The active `python3` environment includes Pydantic 2.13.4, SQLAlchemy 2.0.51, Alembic 1.19.1, HTTPX 0.28.1; FastAPI and Psycopg are absent there. Python 3.12 environment has none of the checked preferred libraries installed. | Host packages are incidental, not an ENT3 dependency set. T01-D08 conditionally prefers Python 3.12 pending compatibility validation; no project runtime is selected or configured. |
| Developer tools | Git 2.43.0; Docker 29.8.0; Compose v5.5.1; uv 0.12.0. | Executables are available; no project config, CI, containers, or use of these tools as ENT3 services was observed. |
| Inference tools | Ollama CLI reports 0.40.2 and prints warning `client version is 0.32.5`; read-only `ollama list` successfully returned a local model inventory; `nvidia-smi` sees the GPU. | The local Ollama command/service responded, but its version mismatch is unresolved. No inference, performance, security configuration or ENT3 adapter was verified. Do not treat host availability as project integration. |
| Database client | `psql` 16.15 is on PATH. `postgres` and `pg_dump` were not found on PATH. | This is not evidence of a running PostgreSQL server or ENT3 database. A PATH check does not prove system-wide absence. |
| Test/style/type tooling | `pytest`, `ruff` and `mypy` executables and distributions were not found in the checked active Python environments. | No test harness or quality gate is installed in the project; no tests were run. |
| Observability libraries | Checked active Python environments did not contain OpenTelemetry API, Prometheus client or Structlog. | No telemetry instrumentation/service/dashboard is verified in ENT3. |
| Repository cleanliness | Before edits: `## main...origin/main`; no staged paths. | Existing user changes were absent at baseline. Final status is reported separately. |

This inventory used read-only host version, PATH, package metadata, filesystem and GPU queries. It
does not inspect or configure external infrastructure. GPU utilization, RAM and disk are transient.

The read-only Ollama model inventory at the assessment check contained:
`gpt-oss:20b`, `gpt-oss-safeguard:latest`,
`bhavingajjar/deepseek-v2-16b-laravel-coder:latest`, `qwen3:1.7b`, `deepseek-r1:8b`,
`deepseek-r1:14b`, `qwen3-14b-8k:latest`, `nomic-embed-text:latest`, `qwen2.5-coder:14b`,
`qwen3:14b`, `local-fast-coder:latest`, `deepseek-codex:14b`, `qwen3.6:27b`, and `gemma3:12b`.
This verifies only that these local model entries were listed; no model was invoked or qualified.

## 3. Preferred stack assessment

| Candidate | Rationale and alternatives | Compatibility, security and operations findings | Selection gate / recommendation |
|---|---|---|---|
| **Python 3.12** | Owner-preferred initial baseline; Python 3.14 remains the alternative. | Owner decision T01-D08 is **CONDITIONALLY APPROVED**. Host has Python 3.12.3 and default Python 3.14.7. Python 3.12 is security-only through Oct 2028 ([Python version status](https://devguide.python.org/versions/)); validate package/CI compatibility. Do not modify system Python. | Retain Python 3.12 as conditional preference; validate all direct/transitive dependencies and CI before project lock/runtime. Revisit 3.14 only if compatibility gate fails or owner directs. |
| **FastAPI + Pydantic** | Typed API schemas and runtime validation; alternative ASGI framework or explicit schema library. | Pydantic v2 is the assumed line; no FastAPI package is present in the inspected environments. Validate Python, ASGI lifespan, OpenAPI/schema stability, coercion/strictness, request-size controls and error redaction. Avoid trusting model-generated JSON solely because parsing succeeds. | Keep as preferred pair; gate with contract/schema and security tests before T04 implementation. |
| **PostgreSQL** | One relational source of truth fits task lifecycle, results, events and transactional outbox; alternative broker/database split only if measured requirements justify it. | PostgreSQL major releases receive five years of support ([versioning policy](https://www.postgresql.org/support/versioning/)). `psql` 16.15 is present, but no server or ENT3 DB is evidenced. Version, extensions, backups, tenant enforcement, encryption, connection limits and recovery require decision. | Prefer supported PostgreSQL major after workload, hosting, backup/restore and migration compatibility review. Do not infer an installed server from `psql`. |
| **SQLAlchemy 2.x** | ORM and transaction abstractions; alternative direct Psycopg/SQL for simpler persistence. | The inspected active environment has SQLAlchemy 2.0.51. SQLAlchemy 2.1 docs describe Python >=3.11 support and changes to asyncio dependency behavior ([2.1 migration guide](https://docs.sqlalchemy.org/en/21/changelog/migration_21.html)). Greenfield can evaluate 2.1 versus established 2.0 after dialect/test requirements. | Select a supported minor only after Python/driver integration tests, explicit transaction boundaries and migration test. Prefer minimal ORM use for outbox correctness. |
| **Alembic** | Versioned schema migrations paired with SQLAlchemy. | Host active Python reports Alembic 1.19.1; not part of project. Migration ordering, transactional DDL behavior, tenant schema strategy and downgrade limits must be tested. | Candidate; lock it with SQLAlchemy and test fresh install, upgrade, backup restore and rollback/forward repair before T03. |
| **Psycopg 3** | Current PostgreSQL driver with sync/async options; alternative asyncpg or psycopg2. | Host active environments lack Psycopg. Confirm Python/PostgreSQL support, binary versus pure-Python packaging, pool lifecycle, cancellation and transaction semantics. | Preferred candidate; choose sync/async architecture intentionally and run driver/database compatibility tests at T03. |
| **PostgreSQL transactional outbox + dedicated Python worker** | Durable dispatch intent atomically stored with task state; avoids a separate broker until demonstrated need. | This is an approved architecture direction (ADR-004), not an existing queue/worker. Requires leases, idempotency, backpressure, bounded polling, retry/dead-letter/operator behavior and cancellation. | Retain direction; prove duplicate delivery/restart/recovery under workload before T05. Reconsider a broker only with evidence. |
| **HTTPX** | Shared async/sync HTTP client candidate for provider and service adapters. | HTTPX 0.28.1 exists in host Python environment but not project config. Set explicit connect/read/write/pool timeouts; bound response bodies; validate TLS/proxy behavior; avoid logging sensitive request payloads. | Preferred; pin after provider/API compatibility tests, timeouts, cancellation and redaction review. |
| **Ollama initial development provider** | Local development inference provider; mock provider remains useful for deterministic contract tests. | T01-D04 is **APPROVED FOR RESTRICTED DEVELOPMENT**: local Ollama only, with synthetic or explicitly approved non-sensitive data; external providers disabled. Read-only `ollama list` returned 14 local model entries (inventory in Section 2). CLI reports 0.40.2 with a 0.32.5 client-version warning. No ENT3 adapter or inference was verified. | Use only within the approved data restriction after version/API/resource validation; no external provider or production inference. Keep local model output untrusted. T06 integration remains separately gated. |
| **vLLM future provider** | Optional self-hosted serving when capacity/privacy/economics support it; alternatives include Ollama or managed providers. | No executable/integration verified. Current vLLM docs list Linux and Python 3.11–3.14; NVIDIA binary/CUDA variants change by release ([quickstart](https://docs.vllm.ai/en/stable/getting_started/quickstart/), [GPU installation](https://docs.vllm.ai/en/latest/getting_started/installation/gpu/)). Host has an RTX A4500 Laptop GPU and driver reports CUDA 13.2, but exact support, usable VRAM under load, performance, licensing and ops remain untested. | Keep optional at P08. Require exact release/wheel/CUDA/GPU matrix, model-license, security, capacity, quality, cost and rollback evidence before selection. |
| **OIDC-compatible identity adapter** | Protocol boundary decouples application from identity vendor. | No IdP selected or present. Validate issuer/audience/algorithms, key rotation, audience/scope/tenant mapping, workload identity, revocation, session/token lifetimes and fail-closed behavior. | Approve interface only; choose concrete IdP after user population, deployment, federation and ownership requirements. |
| **Central authorization policy module** | One enforcement contract with default deny, risk tiers and audit; alternative external policy engine only when needs justify. | Must be in P01 (AR-01), enforce L0–L4 and human approvals, avoid ambient privilege, support revocation and policy version evidence. No runtime policy component exists. | Specify policy semantics at T02; product action classes and trust boundaries are blocking inputs. Risk tier alone grants no permission. |
| **Rootless container isolation candidate** | Candidate boundary for tool execution; alternative VM/microVM or dedicated sandbox service. | Docker is available but not evidence of rootless mode, daemon configuration, containment, egress restrictions or resistance to escape. Container isolation alone must not be assumed sufficient for hostile code. | Do not select production sandbox yet. Threat-model, independent isolation/egress/credential/resource/cleanup tests and security review required before enabling untrusted tools in P01-T08. |
| **OpenTelemetry** | Common trace/context propagation and metrics API; alternative vendor SDKs. | Python docs currently mark traces and metrics stable, Python logs in development, Python >=3.10 ([OTel Python status](https://opentelemetry.io/docs/languages/python/)). Avoid treating OTel as the authoritative audit/event store. | Prefer traces/metrics API subject to semantic conventions, redaction/cardinality tests and exporter privacy review; bridge logs only after maturity review. |
| **Prometheus + Grafana** | Prometheus metrics collection and Grafana dashboards; alternatives depend on hosting/retention scale. | Neither service nor integration is present. High-cardinality labels can leak identifiers and harm operations; dashboard access must be tenant/security reviewed. Metrics are not durable task/audit evidence. | Candidate; decide self-hosted/managed and retention/access after operations and data governance requirements. |
| **Structlog** | Structured application logging alongside standard Python logging. | Not installed in checked env. Define redaction allowlist, correlation context, exception safety and separation between operational logs and immutable authorization audit evidence. | Candidate; test fields/redaction/trace correlation and retention policy before T09. |
| **Pytest, Ruff, mypy** | Test, lint and static typing tools from owner preference; alternatives are acceptable only through evidence. | Not found in checked environments/repo. Need tests for unit, contract, integration, security and migrations; static typing does not validate authorization or model output. | Preferred suite; lock versions and make checks reproducible in CI. Gate on critical coverage and failure behavior, not tool installation alone. |
| **uv** | Environment and lockfile manager; available as 0.12.0. | Host tool is not project adoption. Lockfile reproducibility, index trust, hashes, native wheels and CI/local parity must be verified. | Preferred; pin tool version and use reviewed lockfile once baseline runtime is authorized. |
| **Docker Compose** | Local multi-process development/test composition; installed as v5.5.1. | Does not establish production topology or a security sandbox. Secrets, host mounts, network access, image pinning, privilege and developer ergonomics need review. | Preferred local candidate; no project Compose file exists. Gate on reproducibility and safe defaults. |
| **GitHub Actions** | Repository CI candidate; no workflow found in scoped search. | Requires owner review of repository permissions, untrusted PR execution, secret exposure, action pinning, artifacts and runner trust. Hosted CI can access or exfiltrate secrets if misconfigured. | Preferred CI candidate; configure only under separately authorized task and protected workflow/security review. |

No concrete identity provider, secrets manager, production sandbox, production host or external
telemetry service is selected. Ollama is approved only for restricted development use; no production
model provider is selected.

## 4. Compatibility and deployment gates

Before implementation depends on any candidate, record exact versions and pass:

1. Supported Python/OS/CPU/GPU matrix including direct and transitive binary wheels.
2. Security and support lifecycle review, vulnerability response and upgrade path.
3. Reproducible lock/build and clean-environment installation test (only in an authorized future
   implementation task).
4. Contract, transaction, migration, timeout/cancellation, failure/retry and security tests relevant
   to that technology.
5. Representative workload and resource measurements against owner-approved targets; current host
   specifications are not those targets.
6. Data handling, privacy, tenant access, secret, audit and telemetry review.
7. Backup/restore, rollback, migration compatibility and operational ownership.
8. Owner approval at the applicable G0-T / task-specific gate in `10_ACCEPTANCE_GATES.md`.

## 5. Decisions and readiness

Owner decisions T01-D01 through T01-D06 and T01-D09 resolve the previously identified product,
tenant, identity, provider-data, initial-effect and threat-boundary questions for T02 design. T01-D08
conditionally selects Python 3.12 for evaluation; T01-D04 restricts development inference to local
Ollama and synthetic/approved non-sensitive data. T01-D07, T01-D10 and T01-D11 retain downstream
retention, resource/production-target and producer-schema gates. T01-D12 remains pending. These
decisions do not authorize runtime implementation, dependencies, services, P01-T02 execution, or
external-provider use.
