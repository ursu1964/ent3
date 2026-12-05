# P01-T01 — Requirements and Source Evidence Baseline

- Project: ENT3
- Task: P01-T01
- Repository root: `/home/user/projects/ent3`
- Branch at assessment: `main`
- Status: **PARTIAL — CONDITIONALLY ACCEPTED**
- Evidence date: 2026-12-05
- Scope: requirements reconciliation and engineering assessment only; no runtime implementation

P01-T01 is conditionally accepted. T01-D01 through T01-D11 retain their approved, conditional,
in-principle, or design-only statuses recorded below. T01-D12 remains pending until the complete
earlier specification is preserved and reconciled. Exact retention periods, numeric resource limits,
production objectives and producer event-schema details remain mandatory at their specified gates.

## 1. Authority and evidence boundary

This document uses the owner-approved P00-R01/P00-R02 decisions and the P01-T01 task definition
currently present in `07_IMPLEMENTATION_BACKLOG.md` as authoritative inputs. The user's
P01-T01 execution-authorization message refers to a complete specification “supplied below”, but
the message contains no specification text after that instruction. The only complete task definition
available locally is the P01-T01 entry in `07_IMPLEMENTATION_BACKLOG.md`. It is not represented as a
verbatim copy of the missing execution prompt. The source prompt therefore remains **UNAVAILABLE**;
its preservation requirement is not satisfied by this derived baseline.

The owner has now approved the MVP task scope, single-tenant model, identity/authorization direction,
restricted local-provider policy and read-only initial posture. A detailed product requirements
catalogue, complete data taxonomy, numeric workload/resource limits, production objectives, exact
retention periods, concrete identity-provider decision, secrets-manager decision, production sandbox
and deployment target remain unavailable or unselected. Architecture direction is not evidence that
a corresponding capability is implemented.

Authority classes used here:

- **OWNER-APPROVED:** Explicit owner decisions DR-01 through DR-10 and AR-01 through AR-06.
- **APPROVED DIRECTION:** P00-R01/P00-R02 principles and architecture decisions; they guide design
  but do not claim implementation or authorize a later task.
- **PREFERRED CANDIDATE:** Technology named by the owner for evaluation; not a final selection.
- **UNVERIFIED:** Required fact/target has no authoritative source or measured evidence.
- **PROPOSED CONTRACT:** A concrete design proposal for owner review, not an accepted specification.

The register at `DEFERRED_ACCEPTANCE_REGISTER.md` was not modified. DA-001 remains **OPEN**,
DA-002 remains **DEFERRED**, and DA-003 remains **DEFERRED**.

## 2. Scope and approved planning inputs

The distinctions and roadmap in the following records remain authoritative and are not restated as
new decisions here:

- Verified assets, proposed foundational/advanced capabilities, deferred SF3 work, and excluded
  activities: `p00_r01_reconciliation/P00-R01_PROJECT_SCOPE.md`, “Reconciled scope”.
- All 20 approved long-term capability proposals and their phase/security/evidence dependencies:
  `p00_r01_reconciliation/P00-R01_CAPABILITY_REGISTER.md`, “Capability matrix”.
- P00-R through P11 boundaries and P01-T01 through P01-T10 task identifiers:
  `p00_r01_reconciliation/P00-R01_PHASE_RECONCILIATION.md`, “Phase map” and “Existing P01 task
  preservation and phase placement”.
- DR-01 through DR-10, risk tiers and accountability: `p00_r01_reconciliation/P00-R01_DECISION_REQUESTS.md`,
  “Decisions” and “DR-06 risk tiers and authorization rule”.
- AR-01 through AR-06: `P00-R02_COMPLETION_RECORD.md`, “Architectural refinements verification”.
- Requirements trace IDs and task/gate links: `11_REQUIREMENTS_TRACEABILITY_MATRIX.md`.

P01-T01 does not reopen those approved decisions. It records the product facts and bounded design
inputs needed to implement them. It does not authorize P01-T02 or any implementation.

## 3. Product and operating requirements intake

| Area | Current evidence and authority | P01-T01 outcome |
|---|---|---|
| Product objectives and measurable business outcomes | **PARTIALLY DEFINED — T01-D01 APPROVED** — MVP is a governed AI task execution platform for the approved task set; detailed business measures remain UNVERIFIED. | Preserve MVP scope and obtain measurable outcomes before performance/product acceptance. |
| Intended users, actors and workload identities | **PARTIALLY DEFINED — T01-D03 APPROVED** — human and workload identity are required; role/claim inventories and ownership are not fully specified. | Define requester, workload and approver contexts and their permitted actions in T02 without inventing organizational roles. |
| Functional requirements | **PARTIALLY DEFINED — T01-D01/T01-D05 APPROVED** — document analysis, summarization, structured extraction, reasoning over authorized data and read-only source-code analysis; read-only tasks initially. Detailed inputs, outputs and task-specific acceptance remain to be specified. | Derive bounded task contracts; state-changing task classes remain disabled until separately approved effect-verification contracts exist. |
| Non-functional requirements | **PARTIALLY DEFINED — T01-D10 APPROVED IN PRINCIPLE** — development workloads must be bounded before runtime activation; production SLO values remain UNVERIFIED. | Approve explicit development resource/execution limits before runtime and production targets before sizing or production acceptance. |
| Data inventory and classification | **PARTIALLY DEFINED — T01-D04/D07 APPROVED** — development inference is restricted to synthetic or explicitly approved non-sensitive data; minimization, redaction and access controls are approved in principle. Full taxonomy and processing/residency rules remain open. | Classify task, prompt, output, source, telemetry, audit, credential and model data before storage/provider use. |
| Tenant model | **APPROVED — T01-D02** — single-tenant initial deployment with explicit tenant and project context. | Preserve those contexts in policy and records; validate isolation and scope enforcement. |
| Authentication and authorization | **APPROVED DIRECTION — T01-D03** — OIDC-compatible human/workload identity, centralized default-deny authorization, scoped approvals, expiry, revocation and revalidation. Concrete provider, claims and policy rules remain to be designed. | Define actor/action/resource contract and fail-closed behavior in T02; no concrete IdP selected. |
| Expected workload | **PARTIALLY DEFINED — T01-D10 APPROVED IN PRINCIPLE** — initial workload is bounded development use; numerical volume, burst, concurrency and duration remain UNVERIFIED. | Establish concrete limits before runtime activation and representative workload before performance assessment. |
| Model-provider requirements | **APPROVED FOR RESTRICTED DEVELOPMENT — T01-D04** — local Ollama only, using synthetic or explicitly approved non-sensitive data; external providers disabled. No ENT3 integration is verified. | Validate model identity, client/server compatibility, data policy, budgets and failure behavior before T06 integration. |
| Resource budgets | **PARTIALLY DEFINED — T01-D10 APPROVED IN PRINCIPLE** — explicit development resource and execution limits are mandatory before runtime activation; numeric values are unresolved. | Owner must set measurable CPU, memory/GPU, time, usage and concurrency limits and exhaustion behavior before activation. |
| Performance objectives | **UNVERIFIED** — no latency/throughput objectives or representative benchmarks. | Owner approves objective and percentile/window/workload, or explicitly leaves it open with a blocking gate before performance acceptance. |
| Availability and recovery | **PARTIALLY DEFINED** — AR-04 requires P01 retry, cancellation, cleanup, backup and recovery; production availability/RTO/RPO remain UNVERIFIED. | Design foundational behavior in P01; approve recovery targets and demonstrate restore before production acceptance. |
| Retention, deletion and backup | **APPROVED IN PRINCIPLE — T01-D07** — data-class-specific retention, payload minimization, redaction and access controls; exact periods and legal-hold rules remain unresolved. | Set periods and deletion rules before persistence/telemetry acceptance. |
| Security boundaries | **APPROVED DIRECTION — T01-D03/D06** — default deny, OIDC-compatible identity, scoped approval/revalidation; threat model must be documented. Untrusted tool execution is prohibited until isolation is independently validated. | Document boundaries and failure modes in T02; pass isolation validation before enabling untrusted tools in T08. |
| Result/effect acceptance | **APPROVED — T01-D05** — read-only tasks initially; state-changing task classes require separately approved effect-verification contracts. | Define result and effect evidence by task class; do not enable state changes without approved source-of-truth checks. |
| Requirements ownership | **APPROVED — T01-D09** — project owner retains final accountability. | Keep owner as final approver; no assistant or unapproved delegate may approve consequential decisions. |

Unknown values are deliberately not filled with industry defaults. An unavailable value is not a zero,
an implied target, or an approval to choose one during implementation.

## 4. Proposed task execution architecture

The following is a **PROPOSED logical execution flow**, derived from the approved modular-monolith,
PostgreSQL transactional-outbox, dedicated-worker, provider-neutral inference, policy-controlled
isolation and foundational-verification directions. It is not a description of a running ENT3
system. The repository has no verified task API, identity/policy runtime, database, outbox, worker,
agent runtime, Ollama adapter, tool sandbox, result verifier or telemetry integration.

```mermaid
flowchart TD
    S[Task submission request] --> A[Authenticate actor/workload]
    A --> P[Authorize task submission]
    P -->|Denied| D[Persist correlated denial and audit evidence]
    P -->|Allowed| DB[(Persist task + transactional outbox atomically)]
    DB --> W[Dedicated worker claims durable task]
    W --> B[Start bounded attempt<br/>scope, budgets, deadline, cancellation]
    B --> PLAN
    subgraph LOOP[Bounded agent execution loop]
        PLAN[Planning] --> CTX[Context construction]
        CTX --> INF[Provider-neutral model inference<br/>Ollama is preferred, not integrated]
        INF --> POLICY[Policy and authorization check]
        POLICY -->|Deny, stale identity or revoked| STOP[Terminate loop]
        POLICY -->|Human approval required| HUMAN[Obtain scoped, expiring human approval]
        HUMAN -->|Denied or expired| STOP
        HUMAN -->|Approved| FINALCHECK[Revalidate authorization at action boundary]
        POLICY -->|No tool action required| OBS[Observation and evaluation]
        POLICY -->|Tool action permitted by policy| FINALCHECK
        FINALCHECK -->|Denied, stale or revoked| STOP
        FINALCHECK -->|Allowed| TOOL[Isolated tool execution, if needed]
        TOOL --> OBS
        OBS -->|Continue within scope and budgets| PLAN
        OBS -->|Complete, cancelled, timed out or bounded stop| STOP
        B -->|Timeout, cancellation or budget exhausted| STOP
    end
    STOP --> VERIFY[Verify task result and authorized effects]
    VERIFY --> SAVE[Persist result, verification evidence and correlated events]
    SAVE --> CLEAN[Clean resources and revoke scoped credentials where applicable]
    CLEAN --> TERMINAL[Persist cleanup outcome and verified terminal status]
    D --> TERMINAL
```

### 4.1 Flow invariants

- Authenticate the submitting human or workload and authorize task submission before accepting work.
  A successful submission decision is not blanket authorization for every later action.
- Store accepted task state and its dispatch intent/outbox record in one database transaction. A
  dedicated worker claims durable work; retries and duplicate delivery must be idempotent and
  recorded, not silently hidden.
- Check policy and authorization within every bounded agent-loop iteration. Immediately before each
  consequential action, revalidate caller/workload identity, current policy, task scope, resource
  limits, approval scope/expiry, and revocation state. Fail closed if policy or identity evidence is
  unavailable or stale, including if approval expired while waiting.
- Obtain explicit human approval for consequential actions unless the individual action class has
  an approved pre-authorization policy, evidence requirements, limits and revocation mechanism.
  Approval is scoped, attributable, time-bound, and can be denied or revoked. L4 remains prohibited;
  risk tier alone grants no authority.
- Planning, context construction, inference, policy checks, any required human approval, isolated
  tool execution and observation/evaluation form an iterative loop. A tool call may be skipped when
  the authorized action does not need a tool. Each iteration remains inside approved policies,
  resource limits and task scope. Model output cannot change policy, create authority, expand scope or
  approve its own actions.
- Enforce bounded plan depth/steps, inference and tool-call counts, wall-clock deadline, per-task
  resource/usage budgets, timeouts, cancellation and backpressure. Exact limit values remain
  **UNVERIFIED** until the project owner approves the workload and budgets. Timeout, cancellation,
  budget exhaustion, policy denial and revocation lead to explicit terminal or paused states and
  cleanup; they do not permit continued execution outside the budget.
- Run tools only after the minimum isolation boundary has passed its security gate. Record the
  requested action, decision, isolated execution, observation, actual effects and cleanup evidence.
- Verify both the task result and authorized effects where applicable against an identified source of
  truth. Verification may report missing, partial, unexpected or out-of-scope effects; it cannot
  trigger an unapproved repair.
- Persist the result and supporting verification evidence, plus correlated lifecycle, authorization,
  human-approval, model/tool and recovery audit records. Use shared task, attempt, correlation,
  causation and trace identifiers where applicable. Record the cleanup outcome before persisting the
  verified terminal status. Do not equate telemetry with an immutable security audit record.
- On every terminal path, clean up execution resources and revoke scoped credentials where
  applicable. Emit cleanup outcome and any residual-resource exception; never claim cleanup without
  evidence.

### 4.2 Existing infrastructure versus proposed architecture

| Element | Verified current status in ENT3 | Proposed role |
|---|---|---|
| Linux workstation, Python interpreters, Docker/Compose and Ollama CLI | Host tools observed; no project integration verified. | Development/test environment candidates only, subject to security and compatibility gates. |
| API, identity/policy enforcement, task database/outbox, worker, agent and provider adapter | No runtime implementation verified. | Logical components in the proposed task path; modular-monolith boundaries with a dedicated worker process where appropriate. |
| Isolated tool runner, result/effect verifier, evidence store and telemetry | No runtime implementation verified. | Mandatory controls and persistence/instrumentation responsibilities to be implemented only under separately authorized P01 tasks. |

The flow does not establish that the components exist, that Ollama is integrated, or that any runtime
acceptance gate has passed. P01-T01 proposes the contracts only.

## 5. Proposed versioned event and instrumentation contract

This is a **PROPOSED CONTRACT** to satisfy the P01-T01 backlog requirement to define a shared
contract early. It is consistent with owner-approved REQ-10/REQ-28 and DR-04/AR-06, but its exact
field set, payload policy and version number require owner review before producer implementation.

### 5.1 Envelope proposal

Contract name: `ent3.event-envelope`, proposed schema version: `1.0`.

Every emitted event should carry, when applicable:

| Field | Meaning / rule |
|---|---|
| `schema_name`, `schema_version` | Stable contract identity and explicit compatibility version. |
| `event_id`, `event_type`, `event_class` | Unique event identity, typed name, and approved semantic class. Classes distinguish observed event, asserted dependency, inferred hypothesis, verified causal relationship, policy decision, state transition, task effect, resource measurement, human authorization, incident and recovery action. |
| `occurred_at`, `observed_at`, `recorded_at` | UTC timestamps: source occurrence time if known, collector observation time, and durable-record time. Unknown occurrence time stays null/unknown, not inferred from ingestion time. |
| `source`, `source_version` | Producer identity and version to establish provenance. |
| `tenant_id`, `actor_id`, `workload_id`, `task_id`, `attempt_id` | Scope and principal references, where applicable; use opaque IDs and avoid personal or secret material. |
| `correlation_id`, `causation_id`, `parent_event_id` | End-to-end workflow correlation; direct causal trigger; and direct parent event. Each relationship has a distinct meaning. |
| `trace_id`, `span_id` | Distributed tracing context where one exists; never substitute for domain/task IDs. |
| `lifecycle_state`, `outcome`, `error_class` | State transition and execution result/error semantics, if relevant. Avoid raw exception content where it could contain sensitive data. |
| `policy_decision_id`, `authorization_id`, `risk_tier` | Policy decision and human authorization references, with L0–L4 value where applicable. These are evidence references, not authority grants. |
| `resource_measurements`, `usage_measurements` | Typed quantity, unit, source and interval for available duration, tokens/model usage, CPU, memory, GPU, storage or cost measurements. Unknown/not collected must be explicit, not zero. |
| `data_classification`, `payload_ref`, `redaction_state` | Classification and governed payload reference; default to minimized payloads and references. No credentials or unredacted secrets. |
| `correction_of`, `supersedes`, `valid_from`, `valid_to` | Append-only correction lineage and temporal validity; corrections do not silently rewrite history. |

Fields may be optional for event types that cannot produce them, but the schema must specify the
condition, reason and completeness state. Producer conformance reports missing required fields;
it must not manufacture values to make an event appear complete.

### 5.2 Causal integrity and timestamps

- An `observed` event records what a named producer observed; it does not assert cause.
- An `asserted_dependency` records a source's explicit assertion and retains the source/provenance.
- An `inferred_hypothesis` is a revisable proposition with evidence references and uncertainty.
- A `verified_causal_relationship` requires reviewed supporting evidence and method; time ordering or
  correlation alone is insufficient.
- `causation_id` points to the direct trigger claimed by the producer. Inferred/verified causal
  conclusions use typed relationship records with provenance rather than overloading event order.
- Clock source/quality and timestamp uncertainty should be recorded where available. UTC normalization
  does not imply synchronized clocks.
- Corrections are appended with provenance, correction reason and supersession link; retain prior
  observations subject to approved retention/deletion policy.

### 5.3 Producer instrumentation contract

The producer set is API/submission, identity/policy/authorization, task persistence/outbox, scheduler
or dispatch, worker, agent/planner/context, model adapter/provider, tool/isolation boundary, result/effect
verifier, telemetry/incident, and cleanup/recovery. Producers must:

1. Use the same schema package/version and event taxonomy.
2. Propagate task, attempt, correlation, causation and trace IDs where applicable.
3. Emit state transitions and terminal success/failure/cancel outcomes with timestamps.
4. Record resource/usage measurements available at that producer and identify their source/unit.
5. Link policy, human authorization, denial, revocation and isolation evidence without leaking secrets.
6. Represent missing, redacted, delayed and corrected data explicitly.
7. Respect tenant access, data classification, retention and payload minimization.
8. Pass schema/conformance tests before integration acceptance; P01-T09 verifies all producers.

The envelope and producer contract are proposals until owner approval. Do not use this document as
evidence that instrumentation exists or that P01-T09 has passed.

## 6. Requirement traceability and acceptance evidence

Project trace IDs and exact source authority remain in
`11_REQUIREMENTS_TRACEABILITY_MATRIX.md`. For P01-T01, the principal links are REQ-01, REQ-10,
REQ-12, REQ-13, REQ-16, REQ-19 through REQ-29, and gate G0. This document elaborates their inputs;
it does not revise the ID catalogue or promote a baseline finding into an original P00 requirement.

P01-T01 evidence required before this baseline can be accepted as owner-approved:

- Owner-approved product objectives, actors, functional scope and measurable outcomes.
- Data inventory/classification, tenant model, provider processing constraints and retention rules.
- Workload profile, resource budgets, performance/availability objectives and recovery targets, or
  explicit owner-approved deferrals with blocking gates.
- Threat/trust-boundary inputs, authorization and human-approval requirements, and effect-verification
  domains.
- Reviewed event taxonomy/envelope/instrumentation contract with source/time/correlation semantics.
- Completed traceability mapping from source/authority to requirement, owner, evidence, task and gate.
- Technology candidate assessment and explicit unresolved decision register.
- Source specification preservation/provenance record; missing original P00-T00 through P00-T04
  criteria and P00-T02 provisional criteria remain marked **UNVERIFIED** under DA-001.

Documentation alone cannot pass runtime or security controls. DA-002/A04 requires a future actual
execution trace with real task submission through persisted result, dispatch/worker/agent/model/tool
records as applicable, lifecycle states, correlated logs, security verification, resources and
cleanup; mocks, simulations and host CLI use do not close it. DA-003 continues to bar SF3-dependent
claims. This P01-T01 work makes no SF3 claim.

## 7. Owner decision register

The following are recorded exactly to the scope approved by the project owner. Recommendations from
the previous review are not approvals and do not supersede these decisions.

| ID | Owner decision required | Recorded decision/status | Remaining gate or effect |
|---|---|---|---|
| T01-D01 | What initial product objectives, task classes and prohibited uses define the first ENT3 scope? | **APPROVED.** MVP is a governed AI task execution platform supporting document analysis, summarization, structured extraction, reasoning over authorized data and read-only source-code analysis. | Detailed task contracts and acceptance evidence are specified in T04/T07; no longer blocks T02. |
| T01-D02 | What is the tenant and data-isolation model? | **APPROVED.** Single-tenant initial deployment with explicit tenant and project context. | Enforce and test tenant/project context in T02/T03/T04; no longer blocks T02 design. |
| T01-D03 | What identity and approval semantics are required? | **APPROVED.** OIDC-compatible human and workload identity; centralized default-deny authorization; scoped approvals, expiry, revocation and authorization revalidation. | Concrete IdP remains unselected; define protocol/policy contracts in T02. |
| T01-D04 | Which data can be sent to which model providers, and what are the provider boundaries? | **APPROVED FOR RESTRICTED DEVELOPMENT.** Local Ollama only with synthetic or explicitly approved non-sensitive data; external providers remain disabled. | Validate and enforce this rule before T06 integration; no longer blocks T02 policy design. |
| T01-D05 | Which authorized effects must be verified, and from what source of truth? | **APPROVED.** Read-only tasks initially. State-changing task classes require separately approved effect-verification contracts. | State-changing tasks remain disabled until their per-class effect contract is accepted; no longer blocks T02 for read-only scope. |
| T01-D06 | What threat model and minimum security boundary govern task/tool access? | **APPROVED.** Document the threat model; prohibit untrusted tool execution until isolation has been independently validated. | T02 documents policy/threat boundaries; T08 must pass independent isolation validation before untrusted execution. |
| T01-D07 | What records may be retained, for how long, and who can access/delete them? | **APPROVED IN PRINCIPLE.** Data-class-specific retention, payload minimization, redaction and access controls. Exact retention periods remain unresolved. | Exact periods/legal-hold rules gate persistence and telemetry acceptance in T03/T09; the principle does not block T02 design. |
| T01-D08 | Which Python baseline should implementation target: preferred Python 3.12 or current workstation Python 3.14? | **CONDITIONALLY APPROVED.** Python 3.12 is the preferred initial baseline, subject to compatibility validation; Python 3.14 remains an alternative. Do not modify system Python. | Validate library/CI compatibility before dependency locking; does not block T02 protocol design. |
| T01-D09 | Who owns acceptance and security review beyond provisional project-owner accountability? | **APPROVED.** The project owner retains final accountability. | Owner remains final approver; no longer blocks T02. Delegated reviewers may be added later without changing accountability. |
| T01-D10 | What workload, resource budgets, latency/availability objectives and RTO/RPO apply? | **APPROVED IN PRINCIPLE.** Development workloads are bounded; explicit resource and execution limits are required before runtime activation. Production targets remain unverified. | Numeric development limits gate runtime activation; production SLO/RTO/RPO gate sizing and production acceptance. |
| T01-D11 | Which event-envelope v1 fields, timestamp rules and producer completeness requirements are mandatory? | **APPROVED FOR DETAILED DESIGN.** Retain proposed event-envelope v1.0 direction, subject to schema approval before producer implementation. | Detail/approve schema before producers and T09 conformance; does not block T02 contract drafting if compatible. |
| T01-D12 | What is the approved source of the complete P01-T01 execution specification? | **SPECIFICATION PRESERVATION PENDING.** The complete earlier specification is available in the project-owner conversation and will be supplied separately. | Authoritative specification reconciliation and final P01-T01 acceptance remain pending receipt; independent T02 design may proceed under its own authorization. |

P01-T02 was not authorized by recording these decisions. It requires a separate project-owner
authorization and satisfaction of its entry gates.

## 8. Deferred obligations preserved

| Obligation | Required status | This task's treatment |
|---|---|---|
| DA-001 — original P00-T02 specification verification | **OPEN** | Remains unresolved; P00-T02 R01–R15/A01–A10 remain provisional. |
| DA-002 — P00-T02 A04 real execution trace | **DEFERRED** | Requires implemented ENT3 runtime and actual correlated execution evidence; not passable by this documentation. |
| DA-003 — SF3 capability comparison | **DEFERRED** | SF3 remains inaccessible; only SF3 reuse/migration/compatibility claims are blocked. Independent ENT3 work is not blocked. |
