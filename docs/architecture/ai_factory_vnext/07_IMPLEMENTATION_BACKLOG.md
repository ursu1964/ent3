# ENT3 Proposed Implementation Backlog

- Task: `P00-T06`
- Project: `ENT3`
- Status: **P00-R02 RESTRICTED CONSOLIDATION ACTIVE; P01 NOT STARTED OR AUTHORIZED BY THIS TASK**
- Source: P00-T00 through P00-T05 baseline documents
- Estimates: relative T-shirt complexity, not calendar commitments

## Planning assumptions and blockers

ENT3 has no verified application source modules, framework, dependency set, database, queue, model
integration, test harness, or deployment configuration. “Existing modules affected” therefore
means none; all module names below are proposed boundaries, not files that already exist. Keep
logical modules co-located until independent deployment, scale, or security needs justify separation.

P00-T02 DA-001 is **OPEN** and DA-002/A04 is **DEFERRED**. P01-T01 is authorized to reconcile
independent ENT3 requirements; unavailable authoritative source requirements must be marked
**UNVERIFIED**, not invented. DA-002 closes only after the actual runtime evidence gate in
P01-T10. SF3 capability comparison is **DEFERRED** under DA-003. Independent ENT3 work may proceed;
SF3 reuse, migration, and compatibility decisions remain blocked. No SF3 access is permitted.

## Traceability and evidence conventions

Requirement identifiers are defined in `11_REQUIREMENTS_TRACEABILITY_MATRIX.md`; they are project
trace IDs, not claims that missing source specifications were recovered. Source references identify
the available P00 assessment/specification documents and the user's P00-T06 approval. Original
authoritative specifications for P00-T00 through P00-T04 are not present in the workspace; where a
task depends on their exact normative text, the criterion is **UNVERIFIED** pending recovery. The
P00-T02 R01–R15/A01–A10 set remains provisional under DA-001.

P01-T01 through P01-T10 retain their identifiers and scope. P01-T01 remains authorized by the prior
P00-T06 conditional approval; this P00-R02 authorization neither executes nor supersedes that task.
P01-T02 through P01-T10 remain gated and require applicable P01-T01 outputs, technology/security
gates, and their separately required task authorization.

Every task must produce the evidence listed below before its acceptance criteria can pass. A design
proposal, diagram, fixture, host tool, or simulated execution is not implementation evidence.

Complexity guide: **S** = bounded documentation/interface work; **M** = one subsystem with focused
tests; **L** = multi-module integration or security boundary; **XL** = end-to-end rollout with
operational evidence. Estimates must be recalibrated after use cases, stack, deployment, and SLOs are
approved.

## Proposed task sequence

### P01-T01 — Requirements and source evidence reconciliation

- **Objective:** Establish an approved, traceable ENT3 product and engineering requirements baseline
  before implementation choices are locked.
- **Requirement IDs:** REQ-01, REQ-10, REQ-12, REQ-13, REQ-16, REQ-19 through REQ-29.
- **Source specifications:** User-supplied P01-T01 scope in the P00-T06 Conditional Architecture
  Approval; P00-T00 through P00-T05 baseline documents; `P00-T05.md`. Original authoritative
  P00-T00 through P00-T04 specifications are unavailable here; exact source criteria are
  **UNVERIFIED**. P00-T02 remains provisional under DA-001.
- **Acceptance gates:** G0, G1 design inputs, G6 target inputs.
- **Existing source modules affected:** None found in ENT3.
- **New modules required:** None; update approved architecture/specification records only.
- **Dependencies:** Approved P00-T06 architecture direction and this P00-R02 consolidation output;
  P01-T01 authorization was granted by the prior P00-T06 conditional approval. DA-001 recovery is
  not a prerequisite to independent requirements reconciliation. SF3 comparison is excluded and
  remains DA-003; do not inspect SF3.
- **Implementation scope:** Establish product objectives; intended users and actors; functional and
  non-functional requirements; data classifications; tenant model; authentication and authorization
  requirements; expected workload; model-provider requirements; resource budgets; performance and
  availability objectives; retention; backup and recovery; security boundaries; measurable
  acceptance criteria; and requirement-to-source/task/gate traceability. The project owner is
  provisionally accountable for product, architecture, security, infrastructure, data governance,
  and acceptance decisions until dedicated owners are assigned. Resolve or explicitly bound each
  requirement affecting a technology or security choice before the dependent P01 task may proceed.
  Define the shared versioned event envelope, event/correlation/causation/trace identifiers,
  timestamp semantics, and
  instrumentation contract early, so P01-T02 through P01-T08 use the same contract. Reconcile only
  authorized source evidence; keep unavailable criteria UNVERIFIED.
- **Security requirements:** No credentials or sensitive source data in design docs; document
  provenance and authorization for each supplied inventory; include risk-tier and human-approval
  requirements in the authorization model.
- **Test requirements:** Traceability review from original requirements to proposed components and
  acceptance gates; path and scope review.
- **Technology selection prerequisites:** Document compatibility and selection gates for the
  preferred stack; do not install dependencies or make final identity-provider, secrets-manager,
  production-sandbox, or production-hosting selections in this task.
- **Evidence requirements:** Approved requirements baseline; source register with authority/status;
  workload and data-classification records; event/instrumentation contract; traceability matrix;
  decision log identifying resolved and UNVERIFIED items.
- **Acceptance criteria:** All P01-T01 scope areas are addressed; each requirement has source,
  authority/status, owner or decision path, acceptance evidence, and downstream trace; unavailable
  authoritative requirements are UNVERIFIED; event contracts are versioned and usable by all
  producers; no unsupported SF3 claims.
- **Estimated complexity:** **M**.
- **Rollback strategy:** Revert the documentation decision set; no runtime/data changes.

### P01-T02 — Identity, authorization, and policy contracts

- **Objective:** Define caller/workload identity, risk-tiered action authorization, policy enforcement,
  revocation, and audit before task or data access is exposed.
- **Requirement IDs:** REQ-05, REQ-17, REQ-20, REQ-21, REQ-26.
- **Source specifications:** P00-T03 `03_SECURITY_BASELINE.md`; P00-T06 approved ADR-006/ADR-007
  directions; P01-T01 approved requirements. Exact original P00-T03 specification is unavailable;
  normative source criteria are **UNVERIFIED**.
- **Acceptance gates:** G1; G3 before model/tool actions.
- **Existing source modules affected:** None found in ENT3.
- **New modules required:** Proposed identity adapter, policy interface, authorization context, and
  decision/audit contract; initially may be modules in the application process.
- **Dependencies:** P01-T01; architecture/security decisions approved.
- **Technology selection prerequisites:** Validate Python 3.12/FastAPI integration and OIDC adapter
  protocol needs. Concrete identity provider, policy product, and secrets manager remain unselected.
- **Implementation scope:** Actor, tenant, project, task, action, resource, policy version, risk tier,
  approval, expiry/revocation, and failure semantics; specify middleware/ports without selecting a
  vendor prematurely. Provide human authorization and audit as foundational P01 behavior.
- **Security requirements:** Least privilege, default deny, tenant scope at every boundary, no
  ambient secrets, deny on missing identity/policy, auditable decisions; risk classification never
  grants authority. L4 is denied. Consequential actions require explicit human authorization until
  their action class has approved policy, evidence, limits, and revocation.
- **Test requirements:** Positive and negative authorization tests; cross-tenant denial; expired and
  revoked credentials; unavailable policy service fails closed; L0–L4 enforcement and approval
  workflow tests, including no autonomous privilege expansion.
- **Acceptance criteria:** Every protected operation has an identified enforcement point and
  decision record; unauthorized/L4 actions cannot proceed; consequential actions enforce human
  authorization unless an approved action-class policy explicitly governs them.
- **Evidence requirements:** Approved identity/policy/risk-tier contract, threat-model mapping,
  policy/approval test results, fail-closed and revocation evidence, audit schema, and reviewer
  attribution.
- **Estimated complexity:** **L**.
- **Rollback strategy:** Disable the new protected API/runtime surface; retain deny-by-default
  behavior; revert policy schema only before production data depends on it.

### P01-T03 — Primary persistence, task schema, and transactional event outbox

- **Objective:** Establish a durable source of task/result state and reliable event publication
  without adding a separate graph database by default.
- **Requirement IDs:** REQ-03, REQ-04, REQ-10, REQ-12, REQ-14, REQ-17, REQ-21, REQ-26, REQ-28.
- **Source specifications:** P00-T00 `00_ENGINEERING_BASELINE.md`; P00-T01
  `01_ARCHITECTURE_INVENTORY.md`; P00-T05 `05_OBSERVABILITY_BASELINE.md` and `P00-T05.md`;
  approved ADR-003/ADR-004/ADR-005; P01-T01 requirements. Original P00-T00/P00-T01 specifications
  are unavailable; exact source criteria are **UNVERIFIED**.
- **Acceptance gates:** G1, G2, G4.
- **Existing source modules affected:** None; no ENT3 database or repository layer exists.
- **New modules required:** Proposed persistence ports/repositories, versioned schema migrations,
  event/outbox records, and backup/restore procedures.
- **Dependencies:** P01-T01 event/data contract and P01-T02 authorization contract; PostgreSQL
  selection must pass P01-T01/P01-T03 compatibility and recovery review.
- **Technology selection prerequisites:** Validate Python 3.12, SQLAlchemy 2.x, Alembic, Psycopg 3,
  supported PostgreSQL release, transaction isolation, connection pooling, and migration/backup
  tooling. PostgreSQL is preferred, not yet validated or deployed.
- **Implementation scope:** Task, attempt, result reference, event envelope, causal-edge/outbox
  identifiers, tenant scope, indexes, migration and archival behavior. Implement the approved
  PostgreSQL transactional outbox and dedicated-worker direction after compatibility and workload
  gates pass; document any proposed deviation for approval.
- **Security requirements:** Tenant-qualified access, encryption policy, secret/payload minimization,
  access auditing, least-privilege DB identities, retention/deletion controls.
- **Test requirements:** Migration forward/rollback tests, transaction/outbox consistency, tenant
  isolation, corruption/duplicate handling, backup/restore rehearsal.
- **Acceptance criteria:** Versioned schema has ownership and lifecycle semantics; event/task writes
  meet delivery invariants; rollback and restore are demonstrated in a non-production environment.
- **Evidence requirements:** Compatibility record, migration/transaction tests, schema review,
  tenant-access tests, outbox delivery evidence, restore rehearsal, and rollback record.
- **Estimated complexity:** **L**.
- **Rollback strategy:** Revert application to a compatible schema version; use reversible migrations
  or a forward-fix for destructive changes; restore from verified backup if data integrity fails.

### P01-T04 — Modular application API and task state machine

- **Objective:** Provide the first authenticated task submission/status/result contract and
  deterministic lifecycle transitions.
- **Requirement IDs:** REQ-02, REQ-03, REQ-05, REQ-10, REQ-15, REQ-21, REQ-26, REQ-27, REQ-28.
- **Source specifications:** P00-T02 `02_AGENT_EXECUTION_BASELINE.md` (provisional criteria under
  DA-001); approved ADR-001/ADR-005; P01-T01 requirements. Original P00-T02 specification is
  unavailable; task-specific normative criteria are **UNVERIFIED**.
- **Acceptance gates:** G1, G2, G3.
- **Existing source modules affected:** None found in ENT3.
- **New modules required:** Proposed API, domain/task state machine, request validation, application
  use cases, and composition root; keep these in one deployable initially.
- **Dependencies:** P01-T01, P01-T02, and P01-T03.
- **Technology selection prerequisites:** Validate Python 3.12, FastAPI, Pydantic, and API schema
  compatibility; final framework selection remains gated.
- **Implementation scope:** Create/inspect/cancel task operations, idempotency key, task and attempt
  IDs, deadline/budget fields, state transitions, error contract, and result retrieval. Define
  expected task effects and capture basic result/side-effect verification evidence, including
  observed outcome, expected-versus-observed discrepancy, source, and verification status.
- **Security requirements:** Authenticate/authorize every endpoint; tenant-scoped IDs and reads;
  input size/schema validation; safe error responses; rate and resource limits.
- **Test requirements:** Contract tests, transition/property tests, duplicate submissions,
  cancellation races, authorization negatives, persistence integration, and tests for success,
  no-op, partial, missing, and out-of-scope task effects.
- **Acceptance criteria:** API behavior is documented and tested; state transitions are legal and
  auditable; cross-tenant access is denied; task records are durable; expected and observed effects
  and discrepancies have attributable evidence. This is basic verification, not the advanced P08
  verification capability.
- **Evidence requirements:** OpenAPI/contract review, state-transition and authorization results,
  correlated event propagation, persistence evidence, and expected-versus-observed task-effect
  records with source/provenance.
- **Estimated complexity:** **L**.
- **Rollback strategy:** Disable routes or roll back the application release while preserving
  backward-compatible data; do not delete accepted task records.

### P01-T05 — Durable dispatch, worker lifecycle, retries, and cancellation

- **Objective:** Execute accepted tasks reliably with bounded retries, lease ownership, recovery,
  and terminal evidence.
- **Requirement IDs:** REQ-03, REQ-04, REQ-10, REQ-13, REQ-14, REQ-17, REQ-18, REQ-21, REQ-26, REQ-27, REQ-28.
- **Source specifications:** P00-T02 `02_AGENT_EXECUTION_BASELINE.md` (provisional under DA-001);
  P00-T05 `05_OBSERVABILITY_BASELINE.md`; approved ADR-004/ADR-005; P01-T01 requirements. Exact
  original P00-T02 source criteria are **UNVERIFIED**.
- **Acceptance gates:** G2, G3, G4; final end-to-end evidence at G5.
- **Existing source modules affected:** None found in ENT3.
- **New modules required:** Proposed scheduler/dispatcher, worker entry point, lease/idempotency
  handling, retry policy, cancellation and cleanup coordinator. Queue technology remains a decision.
- **Dependencies:** P01-T03 and P01-T04; P01-T02 identity/policy contract.
- **Technology selection prerequisites:** Validate PostgreSQL outbox polling and dedicated Python
  worker behavior against workload, recovery, concurrency, and operational requirements. A separate
  broker is a gated alternative, not selected.
- **Implementation scope:** Start with the approved transactional outbox plus dedicated worker;
  add a broker only with a documented need and approval. Implement leases,
  duplicate delivery safety, deadlines, retry classes, backoff, dead-letter/operator handling.
- **Security requirements:** Bind workload identity and scope to jobs; authenticate producer/consumer;
  avoid cross-tenant dispatch; kill work on deadline/cancel; revoke credentials and clean resources.
- **Test requirements:** Duplicate delivery, worker crash/restart, lease expiry, retry exhaustion,
  cancellation and cleanup failure tests; concurrency and queue backpressure tests.
- **Acceptance criteria:** No task silently disappears; terminal status is durable; retries are
  bounded/idempotent; cancellation stops the workload; cleanup failures are surfaced.
- **Evidence requirements:** Delivery/lease/recovery test results, lifecycle records using the T01
  event contract, workload/backpressure results, and operational recovery procedure.
- **Estimated complexity:** **XL**.
- **Rollback strategy:** Stop dispatch and drain/pause workers; preserve queued records; revert to
  previous worker version with compatible job schema; do not drop unprocessed jobs.

### P01-T06 — Provider-neutral inference adapter

- **Objective:** Add controlled model inference without coupling task policy to a specific provider.
- **Requirement IDs:** REQ-06, REQ-07, REQ-10, REQ-13, REQ-15, REQ-17, REQ-21, REQ-26, REQ-28.
- **Source specifications:** P00-T04 `04_INFERENCE_ARCHITECTURE.md`; approved ADR-006; P01-T01
  model-provider requirements. Original P00-T04 specification is unavailable; exact normative
  criteria are **UNVERIFIED**.
- **Acceptance gates:** G1, G3, G4.
- **Existing source modules affected:** None found; host Ollama is not an ENT3 integration.
- **New modules required:** Proposed inference contract, provider adapter, configuration/credential
  boundary, usage/error normalization, and fake provider for tests.
- **Dependencies:** P01-T01, P01-T02, P01-T04; serving/provider selection approved.
- **Technology selection prerequisites:** Validate HTTPX and the provider contract. Ollama is the
  preferred initial development provider only after endpoint/model/security checks. vLLM is future
  scope requiring a separate compatibility, capacity, and operations gate. No concrete production
  provider is selected.
- **Implementation scope:** Request/response schema, model/version identity, deadlines, cancellation,
  usage, retryable errors, routing policy, health checks, and data classification restrictions.
- **Security requirements:** Scoped credentials outside prompts/logs, endpoint allowlist, TLS/auth as
  required, data residency policy, output treated as untrusted, fail closed on policy violation.
- **Test requirements:** Fake-provider contract tests, timeout/cancel tests, malformed output,
  provider outage, usage attribution, secret redaction, and failover policy tests.
- **Acceptance criteria:** Provider can be replaced without changing task domain; calls are
  correlated and budgeted; outputs are schema-validated before tool/action use.
- **Evidence requirements:** Provider compatibility record, contract/failure tests, resource/usage
  attribution, redaction checks, and propagated correlation identifiers.
- **Estimated complexity:** **L**.
- **Rollback strategy:** Disable provider routing and retain task failure/queue semantics; return to
  fake/offline mode without deleting task history.

### P01-T07 — Bounded planning and context assembly

- **Objective:** Convert objectives into validated, scoped plans and provenance-aware context.
- **Requirement IDs:** REQ-08, REQ-10, REQ-12, REQ-13, REQ-17, REQ-26, REQ-28.
- **Source specifications:** P00-T02 `02_AGENT_EXECUTION_BASELINE.md` (provisional under DA-001);
  P00-T03 `03_SECURITY_BASELINE.md`; approved ADR-005/ADR-006; P01-T01 requirements. Original
  P00-T02/P00-T03 source criteria are **UNVERIFIED**.
- **Acceptance gates:** G1, G3, G4.
- **Existing source modules affected:** None found in ENT3.
- **New modules required:** Proposed planner interface, task decomposition schema, context builder,
  token/budget allocator, and provenance references; co-locate with orchestration initially.
- **Dependencies:** P01-T01, P01-T02, P01-T04, and P01-T06.
- **Technology selection prerequisites:** Validate Pydantic/schema handling and the selected
  inference contract; context/retrieval backend remains unselected and requires a separate data and
  authorization review.
- **Implementation scope:** Parent/child task contract, scope inheritance, limits, context source
  references, prompt/version provenance, structured output validation, uncertainty/error handling.
- **Security requirements:** Tenant authorization before retrieval; untrusted input labeling;
  prompt-injection defense through external authorization; no model-generated privilege grants.
- **Test requirements:** Schema/property tests, budget-limit tests, cross-tenant retrieval negatives,
  adversarial input tests, deterministic fake-model tests.
- **Acceptance criteria:** Plans are bounded, attributable, schema-valid, and cannot expand
  permissions; context references are authorized and traceable.
- **Evidence requirements:** Versioned prompt/context provenance, authorization and tenant tests,
  budget-limit tests, adversarial-input results, and event propagation using the T01 contract.
- **Estimated complexity:** **L**.
- **Rollback strategy:** Disable decomposition and use a bounded single-task path; preserve task and
  context provenance records.

### P01-T08 — Isolated tool and code execution boundary

- **Objective:** Execute approved tool actions without granting the application or model ambient host
  authority.
- **Requirement IDs:** REQ-09, REQ-10, REQ-13, REQ-14, REQ-17, REQ-26, REQ-27, REQ-28.
- **Source specifications:** P00-T03 `03_SECURITY_BASELINE.md`; P00-T02
  `02_AGENT_EXECUTION_BASELINE.md` (provisional under DA-001); approved ADR-007; P01-T01 threat and
  security requirements. Original P00-T02/P00-T03 specifications are **UNVERIFIED**.
- **Acceptance gates:** G1, G3, G4.
- **Existing source modules affected:** None found; Docker CLI availability is not an adopted
  runtime.
- **New modules required:** Proposed tool registry/gateway, action schema, sandbox launcher, scoped
  secret broker, resource policy, cancellation and teardown handler.
- **Dependencies:** P01-T01, P01-T02, P01-T04, P01-T05; threat model and isolation choice approved.
- **Technology selection prerequisites:** Rootless container isolation is a preferred candidate,
  not an accepted production sandbox. Validate runtime/kernel risks, egress/filesystem boundaries,
  resource controls, and cleanup. No production sandbox or secrets manager is selected.
- **Implementation scope:** Allowlisted actions, per-task workspaces, network/filesystem boundaries,
  non-root identity, quotas, hard timeout, evidence capture, artifact validation, teardown, and
  expected/observed side-effect records. This minimum validated isolation is required before any
  untrusted tool/code execution; P06 extends the lifecycle.
- **Security requirements:** Default-deny network, no Docker socket/host credentials, explicit
  read/write mounts, short-lived credentials, independent authorization at execution time.
- **Test requirements:** Escape/egress/mount denial tests, resource-limit enforcement, cancellation,
  credential revocation, teardown on success/failure/timeout, malicious tool output handling.
- **Acceptance criteria:** Unauthorized actions are denied; workload is killable; isolation controls
  are independently verified before enabling execution; cleanup and action-effect evidence is
  recorded for every terminal path. Rootless container use alone is not proof of isolation.
- **Evidence requirements:** Threat-model review, independent isolation/egress tests, credential
  lifecycle tests, resource-limit evidence, cleanup records, and event propagation using the T01
  instrumentation contract.
- **Estimated complexity:** **XL**.
- **Rollback strategy:** Disable tool execution and revoke active credentials; preserve audit records;
  terminate active sandboxes and verify cleanup before rollback completion.

### P01-T09 — Correlated observability, audit, and incident records

- **Objective:** Record lifecycle, outcomes, security decisions, resource measures, and operational
  signals for diagnosis and temporal causal analysis.
- **Requirement IDs:** REQ-10, REQ-11, REQ-12, REQ-13, REQ-17, REQ-18, REQ-21, REQ-26, REQ-27, REQ-28.
- **Source specifications:** P00-T05 `05_OBSERVABILITY_BASELINE.md` and `P00-T05.md`; P00-T02
  `02_AGENT_EXECUTION_BASELINE.md` provisional criteria/DA-002; approved ADR-005; P01-T01 event and
  instrumentation contract. DA-001 makes exact P00-T02 criteria **UNVERIFIED**.
- **Acceptance gates:** G4; G5 evidence completeness.
- **Existing source modules affected:** None found; P00-T05 identifies no telemetry or storage to
  extend.
- **New modules required:** Proposed event envelope, log/metric/trace adapters, audit writer,
  retention/access policy, incident representation, and authorized query/dashboard interfaces.
- **Dependencies:** P01-T01 event envelope/instrumentation contract; P01-T02 authorization; P01-T03
  persistence/outbox; P01-T04 API/lifecycle; P01-T05 dispatch/worker; P01-T06 provider; P01-T07
  planning/context; P01-T08 tool/sandbox. T09 may begin schema and adapter design earlier, but
  acceptance requires all producers.
- **Technology selection prerequisites:** Validate OpenTelemetry, Prometheus, Grafana, and Structlog
  interoperability, privacy/cardinality controls, export/access boundaries, and persistence mapping.
  These remain preferred candidates, not installed or selected components.
- **Implementation scope:** Stable event/correlation/causation IDs, timestamps, state/outcome,
  provider/tool versions, resource measurements, policy/human-authorization decisions, task effects,
  result references, redaction, retention, and query views. Use the event taxonomy from P01-T01:
  observed event, asserted dependency, inferred hypothesis, verified causal relationship, policy
  decision, state transition, task effect, resource measurement, human authorization, incident, and
  recovery action. Prefer the approved primary database/outbox first.
- **Security requirements:** Tenant-scoped event access, secret/payload redaction, integrity and
  access audit, retention/deletion controls, least-privilege dashboards.
- **Test requirements:** Correlation propagation, redaction tests, tenant query denial, event/outbox
  delivery, schema evolution, retention/deletion, and audit integrity tests.
- **Acceptance criteria:** A task can be reconstructed across submission, dispatch, worker, agent,
  model/tool, policy/human authorization, expected and observed effects, result, and cleanup; every
  required producer is instrumented against the shared T01 taxonomy/contract; observed events,
  asserted dependencies, hypotheses, and verified causal relationships remain distinct; missing/late
  telemetry is visible and not misrepresented.
- **Evidence requirements:** Producer inventory and integration tests covering API, policy,
  persistence/outbox, worker, planner/context, model, tools, results, and cleanup; end-to-end
  correlation/cause propagation; redaction, tenant-access, retention, and schema-evolution results.
- **Estimated complexity:** **L**.
- **Rollback strategy:** Disable nonessential dashboards/exporters while retaining mandatory security
  and lifecycle evidence; preserve event data and schema compatibility.

### P01-T10 — Vertical slice, operational validation, and DA-002 closure

- **Objective:** Demonstrate one real, authorized task from submission through persisted result and
  verified cleanup; close P00-T02 DA-002 only when its evidence gate passes.
- **Requirement IDs:** REQ-03, REQ-09, REQ-10, REQ-11, REQ-13, REQ-14, REQ-18, REQ-22, REQ-26, REQ-27, REQ-28, REQ-29.
- **Source specifications:** P00-T02 assessment's provisional A04/DA-002 evidence list; P00-T05
  `P00-T05.md`; approved P00-T06 architecture and P01-T01 requirements. DA-001 means original
  P00-T02 acceptance authority remains **UNVERIFIED**.
- **Acceptance gates:** G3, G4, G5, G6 as applicable.
- **Existing source modules affected:** All P01 modules proven by implementation; no existing ENT3
  application modules are available today.
- **New modules required:** Integration harness, operational runbook, evidence bundle, and release
  gate; no new runtime service solely for acceptance.
- **Dependencies:** P01-T04 through P01-T09; architecture and deployment approvals; DA-001
  reconciliation or explicit documented disposition before claiming full P00-T02 compliance.
- **Technology selection prerequisites:** All runtime technologies used in the slice must have
  passed their relevant compatibility, security, and gate reviews; the slice must not rely on an
  unapproved provider, identity service, or sandbox.
- **Implementation scope:** Execute a real end-to-end ENT3 task; capture unique task ID, submission,
  dispatch, worker/agent/model/tool records, lifecycle transitions, expected and observed task
  effects, result verification/discrepancies, persisted outcome, correlated logs, policy and human
  authorization, security-boundary verification, resource measurements, and cleanup.
- **Security requirements:** Use approved non-production scope/data and least privilege; verify
  isolation and credential revocation; redact sensitive evidence.
- **Test requirements:** End-to-end happy path plus failure, timeout, cancellation, retry, denied
  action, provider error, and cleanup failure scenarios; no fabricated execution records.
- **Acceptance criteria:** Evidence satisfies every DA-002 requirement; review confirms actual runtime
  origin and correlation, expected-versus-observed result/effect evidence, and action authorization;
  no missing terminal state, isolation proof, or cleanup evidence; only then mark DA-002 closed.
- **Evidence requirements:** Actual runtime records and artifacts from one real ENT3 task, with a
  unique identifier and complete correlated submission-to-result trace, terminal state,
  policy/provider/tool evidence, security-boundary verification, resource measurements, and cleanup.
  No fabricated or simulated trace.
- **Estimated complexity:** **XL**.
- **Rollback strategy:** Disable the vertical-slice route/worker; stop and clean active workloads;
  retain redacted evidence and task records; restore prior schema/app version compatibly.

## Dependency order

`P01-T01` defines requirements and the shared event/instrumentation contracts. Then the dependency
graph is: T01 → T02 → T03 → T04; after T04, T05 and T06 may proceed in parallel; T07 follows T06;
T08 follows T05; T09 requires T02, T03, T04, T05, T06, T07, and T08 for complete producer
integration; T10 follows integrated acceptance of T04–T09. T09 may draft schemas/adapters earlier,
but cannot pass without every producer. Tool execution cannot be enabled before T08 passes its
security gate. DA-002 remains deferred until T10 produces and verifies actual runtime evidence.

## Backlog governance

P01-T01 is authorized. Do not treat later task definitions as implementation authorization. Preserve
DA-001 OPEN, DA-002 DEFERRED, and DA-003 DEFERRED. SF3 evidence is not required for independent
ENT3 work and remains mandatory before SF3-specific reuse/migration/compatibility claims. Re-estimate
after P01-T01 establishes requirements. Any change in data scope or external integration requires
updated decisions, risks, traceability, and acceptance gates.
