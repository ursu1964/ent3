# ENT3 Target Architecture Proposal

- Task: `P00-T06`
- Project: `ENT3`
- Assessment date: 2026-12-05
- Repository root: `/home/user/projects/ent3`
- Architecture status: **APPROVED DIRECTION — CONDITIONAL ACCEPTANCE**
- P00-T06 status: **PARTIAL — CONDITIONALLY ACCEPTED**
- Technology status: **PREFERRED CANDIDATES — VALIDATION AND GATES REQUIRED**
- Evidence: P00-T00 through P00-T05 baselines and deferred acceptance register

## Executive proposal

ENT3 is a greenfield application workspace: the reviewed P00 baselines identify no application
modules, APIs, workers, agent runtime, provider adapter, database, queue, observability platform,
deployment configuration, or test harness. The existing reusable assets are repository and
architecture documentation only. Consequently, this proposal favors a small number of deployable
units with explicit logical boundaries, rather than mapping each of seven logical layers to a new
service.

Start with an API/application process divided into modules, one primary relational persistence
boundary (PostgreSQL preferred subject to validation), a transactional outbox, and a dedicated
Python worker process. The worker may be a separate process/deployment unit while remaining part of
the modular-monolith architecture; it does not imply one microservice per logical layer. Treat the
model provider as an adapter behind an ENT3-owned contract. Run tools or generated code only through
a separately constrained, killable execution boundary. Add a separate message broker or specialized
graph database only when approved workload requirements demonstrate a need. These are approved
architectural directions; preferred
technologies below remain subject to documented validation and acceptance gates.

This proposal is ENT3-only. SF3 components, reuse candidates, and compatibility are **UNVERIFIED**
because SF3 access is prohibited. DA-003 records the deferred comparison. Independent ENT3
implementation may proceed within the approved scope; SF3 reuse, migration, and compatibility work
remain blocked until an explicitly authorized, evidence-based comparison is completed. No SF3
inventory or compatibility claim is fabricated.

## Preferred technology stack and selection gates

The following are preferred technologies, not installed dependencies or verified integrations.
P01-T01 must reconcile product, workload, data, and operating requirements. Each technology is
selected only after the applicable compatibility, security, and acceptance gate is documented.

| Area | Preferred technology | Rationale and alternatives | Compatibility, risks, and selection gate |
| --- | --- | --- | --- |
| Runtime/API/contracts | Python 3.12, FastAPI, Pydantic | Typed HTTP contracts and validation in one Python application. Alternatives include another supported Python framework or runtime if requirements warrant it. | Verify Python/library support, typing, ASGI lifecycle, and API/schema compatibility. Gate: P01-T01, T02, and T04. |
| Persistence | PostgreSQL, SQLAlchemy 2.x, Alembic, Psycopg 3 | One relational source of truth for task state, result references, event envelopes, causal links, and transactional outbox. | Verify driver/ORM compatibility, transaction semantics, migrations, indexes/query needs, pooling, backup/restore, and supported PostgreSQL version. Gate: P01-T03. |
| Dispatch | PostgreSQL transactional outbox and dedicated Python worker | Keeps task state and dispatch intent transactionally aligned without an initial broker. Alternative: broker if measured needs justify it. | Requires leases, idempotency, backpressure, bounded polling, retries, and dead-letter/operator handling. Gate: T03 invariants and T05 workload/recovery validation. |
| HTTP/provider client | HTTPX | Candidate client for model and service calls. | Verify timeout/cancellation behavior, connection limits, TLS, proxy policy, and provider API compatibility. Gate: P01-T06. |
| Inference | Ollama initially for development; vLLM as a future provider | Exercises the provider abstraction locally; vLLM remains a future serving option. A managed provider remains an alternative after data/cost review. | Ollama is not integrated and is not a production dependency. Validate endpoint security, model identity, data classification, usage contract, resource budgets, and failure semantics. Gate: P01-T06; vLLM also needs capacity and operations review. |
| Identity and authorization | OpenID Connect-compatible identity adapter; centralized authorization policy module | Separates identity protocol integration from ENT3 policy and allows provider replacement. | No concrete identity provider or policy product selected. Validate issuer/audience, token lifecycle, workload identity, tenant claims, fail-closed behavior, audit, and revocation. Gate: P01-T02. |
| Tool isolation | Rootless container-based isolation, subject to security validation | Candidate per-task process/filesystem/network/resource boundary. Alternative: stronger dedicated sandbox if the threat model or testing rejects containers. | Rootless containers alone do not prove isolation. Validate runtime/kernel threat model, mounts, egress, seccomp/capabilities, quotas, secrets, cleanup, and escape resistance. No production sandbox selected. Gate: P01-T08/G3. |
| Telemetry | OpenTelemetry, Prometheus, Grafana, Structlog | OTel for traces/context propagation; Prometheus for metrics; Grafana for views; Structlog for structured logs. | Define semantic conventions, cardinality, redaction, tenant access, retention, exporter boundaries, and event-store relationship. Gate: P01-T09/G4. Not installed or configured. |
| Quality/tooling | Pytest, Ruff, mypy, uv | Proposed testing, lint, type-checking, and dependency/environment management. | Pin and lock resolution; review platform support, reproducible builds, test isolation, type coverage, and CI integration. Gate: P01-T01 and P01-T10. Not installed by this task. |
| Local composition/CI | Docker Compose, GitHub Actions | Candidate local developer composition and repository CI. | Compose is for local development/testing, not proof of production isolation. Verify repository permissions, secret handling, protected branches, reproducibility, and runner trust. Gate: P01-T01. No configuration is present or changed. |

No concrete identity provider, secrets manager, production sandbox, or production hosting platform
is selected. Selection requires explicit requirements and review; no component above is represented
as implemented.

## Evidence and acceptance dependencies

- P00-T00 and P00-T01 report no application or infrastructure source modules in ENT3.
- P00-T02 reports no agent execution path. DA-001 (original P00-T02 specification verification)
  remains **OPEN**; DA-002/A04 (real execution trace) remains **DEFERRED**.
- P00-T03 finds application authentication, authorization, tenant isolation, tool mediation,
  sandboxing, audit, and resource controls missing.
- P00-T04 finds no ENT3 model provider or inference path; host Ollama/GPU observations are external
  and not attributable to ENT3.
- P00-T05 finds no ENT3 queue, database, event storage, metrics, tracing, runtime logs, history,
  retention policy, or dashboards.

These documents are architecture evidence, not proof of runtime behavior. DA-001 must be reconciled
before claiming complete P00-T02 specification compliance. DA-002 remains an eventual runtime
acceptance gate; this proposal does not satisfy it.

## Capability comparison and reuse disposition

| Capability | Verified ENT3 state | Target | ENT3 reuse disposition | SF3 comparison |
| --- | --- | --- | --- | --- |
| API/application modules | None found. | Authenticated API and modular application boundary. | **MISSING**; create only after contracts and security design. | **UNVERIFIED**; SF3 not accessed. |
| Task lifecycle/orchestration | No task records, planner, scheduler, or agent. | Durable, bounded task state machine and orchestration. | **MISSING**; no ENT3 module to extend. | **UNVERIFIED**. |
| Worker/agent execution | No worker, agent factory, identity, or runtime. | At-least-once dispatch with idempotent handlers and killable task execution. | **MISSING**; design the runtime boundary before enabling work. | **UNVERIFIED**. |
| Model inference | No provider interface or ENT3 integration. Host Ollama is external. | Provider-neutral adapter, explicit routing and usage/error contract. | **MISSING**; host tools are not application components. | **UNVERIFIED**. |
| Tool/code execution | No tool gateway or sandbox. | Independently authorized, isolated, resource-bounded execution. | **MISSING**; do not run tools from the application process. | **UNVERIFIED**. |
| Persistence | No database, migrations, or repository layer. | One approved primary data store for tasks, results, policy references, and event records. | **MISSING**; select through an approved decision. | **UNVERIFIED**. |
| Eventing/observability | No logging, metrics, tracing, event store, dashboards, or incident schema. | Correlated events, audit evidence, metrics, traces, and operational views. | **MISSING**; no telemetry component to extend. | **UNVERIFIED**. |
| Security controls | Workspace instructions only; no runtime enforcement. | Identity-bound, tenant-scoped, default-deny policy and verifiable isolation. | Workflow rules can be retained; they are not runtime controls. | **UNVERIFIED**. |
| Documentation/Git | Repository, README, workspace rules, P00 baselines. | Continue as architecture and decision record. | **DIRECT REUSE** for documentation and workflow only. | Not applicable. |

No direct reuse, extension, or incompatibility conclusion about SF3 is made. Any legacy-to-ENT3
mapping requires source inventory, API/schema comparison, security-boundary review, data ownership
review, and migration analysis before being added to this architecture.

## Proposed logical architecture

The seven logical responsibilities below are separations of concern, not a requirement for seven
services.

| Logical responsibility | Initial physical placement | Boundary |
| --- | --- | --- |
| API and application use cases | Same deployable as the orchestrator initially. | Authenticated request contract; no direct access to privileged runtime. |
| Identity and policy | In-process policy interface initially; identity provider integration is a separate approved choice. | Authorize caller, tenant, task, resource, and action; default deny. |
| Orchestration and lifecycle | API/application process; durable execution delegated to the dedicated Python worker. | Own state transitions, budgets, deadlines, idempotency, retries, and correlation. |
| Planning and context assembly | Module behind schemas and limits; may be co-located with orchestration. | Produce bounded plans and provenance; model text cannot grant authority. |
| Model provider interface | Adapter module in the application; serving backend may be separately operated. | Provider-neutral request, response, usage, timeout, and error contract. |
| Secure tool execution | Separate killable process/container boundary when execution is enabled. | Explicit mounts/network, scoped credentials, quotas, cancellation, cleanup, no ambient host authority. |
| Persistence and observability | One approved primary store plus application telemetry interfaces; optional broker only if justified. | Tenant-scoped durable state, event/outbox transaction, access audit, retention. |

## Proposed deployment shape

```mermaid
flowchart LR
    Caller[Authenticated caller] --> API[ENT3 API and application modules]
    API --> Policy[Identity and policy interface]
    API --> Orchestrator[Task orchestration and planner modules]
    Orchestrator --> Primary[(Approved primary database)]
    Orchestrator --> Provider[Provider-neutral model adapter]
    Provider --> Model[Approved model-serving backend]
    Orchestrator --> Dispatch[Durable outbox / dispatch mechanism]
    Dispatch --> Worker[Worker boundary when asynchronous execution is required]
    Worker --> Sandbox[Per-task isolated tool runtime]
    API -. correlated events .-> Telemetry[Logs, metrics, traces, audit events]
    Orchestrator -. correlated events .-> Telemetry
    Worker -. correlated events .-> Telemetry
    Sandbox -. action evidence .-> Telemetry
    Primary --> Telemetry
```

This is a target proposal, not current infrastructure. The primary database, worker, dispatch
mechanism, model backend, sandbox, and telemetry services are all **PROPOSED**. Begin with a
transactional outbox and worker polling if it meets reliability and volume requirements; introduce a
separate queue/broker only when throughput, availability, or isolation requirements justify its
operational cost. Do not deploy a distinct service for each logical module by default.

## Core contracts and data ownership

P01-T01 must define and baseline these contracts before P01-T02 through P01-T10 implement runtime
components. Each producer implements the same versioned envelope and instrumentation contract; P01-T09
verifies producer coverage and end-to-end propagation:

1. **Task:** immutable task ID, tenant/project and actor scope, objective/input reference, parent and
   correlation IDs, requested capability, budget/deadline, state, attempts, and terminal outcome.
2. **Agent execution:** agent profile/version, assigned capability, identity, policy version,
   runtime boundary, start/stop reason, resource limits, and cleanup result.
3. **Inference:** provider/model/version, request correlation, bounded parameters, usage, timing,
   error class, cancellation, and data classification. Keep secrets and sensitive prompts out of
   default telemetry.
4. **Tool action:** typed action, authorization decision, target scope, side-effect declaration,
   execution boundary, result reference, and integrity/provenance.
5. **Event envelope:** event ID/type/schema, UTC event and observed timestamps, actor/tenant/task/
   attempt scope, correlation/causation/trace IDs, source component/version, state transition,
   outcome, resource measurement, security decision reference, and retention classification.
6. **Result/artifact:** schema/version, task and attempt association, validation status, content
   reference/hash, access scope, and retention metadata.
7. **Event taxonomy:** observed event, asserted dependency, inferred hypothesis, verified causal
   relationship, policy decision, state transition, task effect, resource measurement, human
   authorization, incident, and recovery action. Preserve provenance, temporal validity, source
   confidence, completeness, correction history, and authorized access. Temporal correlation alone
   is not causal evidence.

## Foundational governance and effect verification

P01 includes human authorization, centralized policy enforcement, revocation, and auditable
decisions. Use the approved L0–L4 risk classification: L0 read-only analysis within existing
authorization; L1 reversible low-impact operations; L2 application/configuration changes; L3
security/infrastructure/financial/production changes; and L4 prohibited or unauthorized operations.
L4 is denied. A risk classification does not grant authority. Consequential actions require explicit
human authorization until the action class has approved policy, evidence, limits, and revocation
mechanisms. Adaptive security may tighten, pause, request approval, revoke, or terminate; it may not
autonomously expand privilege or weaken mandatory controls.

P01 also establishes basic task-result and side-effect verification by comparing declared expected
effects with observed outcomes and recording provenance and discrepancies. Verification does not
authorize corrective action. P08 may extend this foundation with richer verification and policy-
constrained optimization. Minimum validated isolation is a prerequisite to enabling untrusted tool
execution; a rootless container candidate alone is not proof of isolation. P01-T01 must resolve or
explicitly bound the requirements that affect technology and security decisions before dependent
implementation gates are approved.

The task store owns authoritative task state. Events provide an append-oriented history and causal
links, not an independent authorization source. Model-generated content and event payloads are
untrusted input; authorize each action at the policy/runtime boundary.

## Security architecture requirements

- Bind authenticated actor, tenant, project, task, agent, and policy version across API, queue,
  model, tools, persistence, results, and telemetry.
- Use least privilege, expiring scoped credentials, explicit approval gates for sensitive actions,
  and revocation on every terminal path.
- Deny actions if identity, policy, tenant scope, or required isolation is unavailable.
- Isolate untrusted tool/code execution; do not expose host mounts, Docker socket, ambient secrets,
  or unrestricted network access. Apply resource quotas and hard termination.
- Validate task plans, model outputs, result schemas, tool arguments, and side effects before
  persistence or downstream execution.
- Redact secrets and minimize sensitive payloads in logs/events; authorize and audit telemetry reads.
- Make cleanup, cancellation, and audit evidence part of task completion, not best-effort follow-up.

## Migration, performance, and economic implications

### Migration

ENT3 has no verified application schema, task history, or runtime data migration to preserve.
Accordingly, initial ENT3 implementation is a greenfield schema rollout with versioned, reversible
migrations. Existing architecture documents and Git history are not application data. Any future
external-system or SF3 migration is **UNVERIFIED** and must not be estimated or designed against
unseen schemas. Require an approved source inventory, field mapping, data classification, ownership
and consent review, reconciliation plan, dry run, backfill, cutover, and rollback before such work.

### Performance

- Co-located modules reduce network hops and service overhead, but require explicit concurrency
  limits and profiling to prevent shared-process contention.
- Durable task state and outbox writes add database I/O; batching and indexes must follow measured
  workloads. No current benchmark or SLO exists.
- Worker isolation improves containment and independent scaling but adds startup, scheduling, and
  resource overhead. Reuse warm workers only if isolation and credential teardown remain proven.
- Synchronous model calls simplify the first vertical slice but increase request latency; bounded
  asynchronous execution may be needed for long-running tasks.
- Event capture and audit increase write volume. Define sampling only for non-security telemetry;
  required security and lifecycle evidence must not be silently sampled away.
- No numeric throughput, latency, or capacity estimate is justified by current ENT3 evidence.

### Economic tradeoffs

- A modular monolith and one database minimize initial deployment and support costs while preserving
  boundaries in code.
- A broker, separate orchestration services, and a graph database add operations, monitoring,
  backup, access-control, and staffing costs; adopt them only for demonstrated requirements.
- Managed model APIs reduce model-serving operations but introduce variable usage charges, provider
  dependency, and data-processing review. Self-hosted models shift cost to hardware, availability,
  upgrades, and on-call operations. No provider choice or cost estimate is made here.
- Strong isolation, audit retention, and high availability consume compute and storage; tune limits
  and retention against approved risk and workload requirements, not by weakening baseline controls.

## Approval and implementation scope

The independent ENT3 architectural direction in ADR-001 through ADR-008 is approved, including one
primary relational store and the transactional-outbox/dedicated-worker direction. PostgreSQL is the
preferred candidate and remains subject to selection gates. P01-T01 is authorized as the first
requirements and design task. P01-T02 through
P01-T10 are not authorized by this approval.

DA-001 remains OPEN; source-derived requirements whose authoritative specifications are unavailable
must be marked **UNVERIFIED**. DA-002 remains DEFERRED until real runtime evidence is reviewed.
DA-003 is DEFERRED: it blocks SF3 reuse, migration, and compatibility claims, but does not block
independent ENT3 implementation. No SF3 access or unsupported SF3 claim is permitted.
