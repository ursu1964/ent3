# ENT3 Architecture and Implementation Acceptance Gates

- Task: `P00-T06`
- Project: `ENT3`
- Status: **ARCHITECTURAL DIRECTION APPROVED; IMPLEMENTATION GATES OPEN**
- Purpose: define evidence gates for P01 implementation and later runtime acceptance

No gate below is currently passed for an implemented runtime. P00-T00 through P00-T05 provide
baseline documentation, not application test evidence. A deferred or unverified requirement must
not be marked PASS.

## Gate overview

| Gate | When | Required evidence | Decision |
| --- | --- | --- | --- |
| G0 — Architecture and scope approval | Before P01-T01; before each later P01 task | Before T01: approved target architecture/directions and explicit T01 authorization. Before T02–T10: approved T01 requirements, task-specific authorization, applicable technology decisions, DA statuses, and SF3 boundary. | P01-T01 is authorized by the conditional approval. T02–T10 remain gated and require their task-specific authorization. |
| G0-T — Technology selection | Before implementation depends on a preferred technology | Compatibility, support lifecycle, security, operations, test, rollback, and acceptance evidence for the selected technology; unresolved identity provider, secrets manager, production sandbox, and hosting decisions remain explicit. | Architecture/security owner approves the specific technology decision; preferred stack names alone do not pass. |
| G1 — Design and security readiness | Before protected API, persistence, model, or tool implementation is enabled | Threat model; identity/tenant/action contracts; data flow and trust boundaries; migration/rollback plan; retention and access policy; test strategy. | Security and architecture owners approve design. |
| G2 — Persistence and task correctness | Before accepting durable tasks or results | Versioned schema/migrations; tenant access checks; idempotency/state transition tests; backup/restore and rollback evidence; transaction/outbox invariants. | Data and engineering owners approve persistence gate. |
| G3 — Execution and model/tool safety | Before model-triggered actions or tools are enabled | Workload identity; provider controls; output validation; sandbox isolation; quotas, timeout, cancellation, credential revocation, and cleanup tests. | Security owner approves enabled capabilities individually. |
| G4 — Observability and operational readiness | Before pilot or sustained workload | Correlated events/logs/traces; terminal outcomes; resource measurements; security decision evidence; redaction, retention, access controls; alerts/runbooks and recovery exercise. | Operations and security owners approve pilot readiness. |
| G5 — P00-T02 A04 runtime acceptance | Before final agent runtime acceptance | One real correlated end-to-end ENT3 task with all evidence in DA-002/A04, including isolation and cleanup verification. | Close DA-002 only after evidence review; never accept a simulation. |
| G6 — Release/production readiness | Before production exposure | All applicable prior gates; load/capacity and cost evidence against approved SLO/budget; dependency/supply-chain checks; incident response, backup/restore, rollback, and ownership. | Release authority approves production scope. |

## G0 — Architecture and scope approval checklist

- Record the approved conditional direction in `06_TARGET_ARCHITECTURE.md` and ADR-001–ADR-008;
  subsequent changes require documented decision control.
- Evaluate ADR-009 preferred technologies at their task gates; assign accountable owners and do not
  treat preferences as final selections.
- Review prioritization, estimates, dependencies, and rollback plans in `07_IMPLEMENTATION_BACKLOG.md`.
- P01-T01 assigns accountable risk owners and confirms dispositions from `09_RISK_REGISTER.md`.
- Preserve DA-001 OPEN and mark unavailable authoritative requirements **UNVERIFIED**. P01-T01 is
  authorized to reconcile independent ENT3 requirements without resolving DA-001 first.
- Preserve P00-T02 DA-002/A04 as deferred; identify the future implementation and evidence gate.
- Record DA-003 DEFERRED. SF3 reuse, migration, and compatibility remain unverified; this does not
  block independent ENT3 implementation and does not permit SF3 access.
- P01-T01 must establish business use cases, data classification, tenant model,
  latency/availability/recovery objectives, retention, workload/resource budgets, deployment
  assumptions, and operational owners.
- The conditional approval authorizes P01-T01 only. P01-T02 through P01-T10 require their applicable
  gates and separate authorization.

## G1 — Security and design gate

Required before implementation can process protected information or invoke providers/tools:

1. Approved threat model and trust-boundary diagram.
2. Identity, tenant, policy, delegation, approval, and revocation semantics.
   Include the approved L0–L4 risk tiers; L4 must be denied, and classification must not grant
   authority. Consequential actions require explicit human authorization until the action class has
   approved policy, evidence, limits, and revocation mechanisms.
3. Data-flow inventory for task content, context, model requests, tool inputs/outputs, results,
   telemetry, and backups.
4. Secret lifecycle and redaction rules; no raw secrets in prompts, logs, artifacts, or reports.
5. Isolation, egress, filesystem, resource, timeout, cancellation, and cleanup specifications.
6. Versioned API/event/result contracts with correlation, causal relationship, outcome, and error
   semantics. The event taxonomy must distinguish observed events, asserted dependencies, inferred
   hypotheses, verified causal relationships, policy decisions, state transitions, task effects,
   resource measurements, human authorizations, incidents, and recovery actions.
7. Retention, deletion, access audit, incident response, and recovery requirements.
8. Test plan with negative authorization, tenant-isolation, malformed/untrusted input, timeout,
   cancellation, retry, and cleanup cases.

## G2 — Persistence and lifecycle gate

- Every migration is versioned, reviewed, and reversible or has a documented forward-recovery plan.
- Task/result state has explicit ownership, allowed transitions, idempotency, and terminal status.
- Outbox/dispatch records cannot silently diverge from committed task state; duplicate delivery is
  harmless or rejected deterministically.
- Tenant-scoped persistence reads/writes are tested for both allowed and denied cases.
- Backup, restore, retention, deletion, and schema rollback are exercised in a non-production
  environment.
- No production history is fabricated from diagrams, test fixtures, host metrics, or Git commits.

## G3 — Runtime capability gate

Approve capabilities separately. Model inference alone does not imply tool execution permission.
For each enabled capability, verify identity and scope, data classification, policy decision,
budget/deadline, output validation, allowed network/filesystem boundary, and evidence recording.
For task completion, compare expected and observed task effects, record discrepancies and evidence
provenance, and ensure verification itself does not authorize an unapproved repair or follow-on
action.
Tool/code execution additionally requires a killable isolated boundary, explicit mounts, scoped
credentials, resource limits, cancellation, and teardown proof. Any unavailable required control
must deny the action.

## G4 — Observability gate

Verify a task can be reconstructed across submission, state transition, dispatch, worker, agent,
provider/model, authorized tools, result, and cleanup using stable task, attempt, correlation,
causation, trace, and message identifiers. Check event/observed timestamps and clock assumptions,
terminal/error outcome, resource values with units/source, policy decision references, redaction,
tenant access, retention, and dashboard permissions. Missing event delivery or correlation must be
visible as a telemetry fault, not represented as a successful execution.

## G5 — DA-002/A04 final runtime acceptance evidence

The acceptance evidence must be generated by one real ENT3 execution and include:

- Unique task identifier and task submission record.
- Scheduling/dispatch and worker execution records.
- Agent invocation and bound identity/profile version.
- Model invocation with provider/model identity and correlation.
- Tool execution and authorization records where applicable.
- Timestamped lifecycle state transitions.
- Persisted result and retrieval evidence.
- Terminal success/failure/cancellation/timeout status and error classification where applicable.
- Correlated logs/events/traces across the complete execution path.
- Security-boundary verification, relevant resource measurements, and cleanup/termination result.

The evidence reviewer verifies authenticity, correlation, tenant scope, isolation, redaction, and
cleanup. A diagram, synthetic record, direct host Ollama call, or partially correlated test fixture
does not pass the gate. DA-002 remains **DEFERRED** until this review succeeds.

## G6 — Release gate

Before production exposure, attach release-specific evidence for applicable tests, security review,
dependency/image provenance, migration rehearsal, SLO/load and cost limits, deployment rollback,
backup recovery, telemetry/incident ownership, support coverage, and time-bounded exceptions. No
quantitative SLO or capacity target is assumed by this proposal; owners must set and verify them.

## Approval record

Architecture direction approval: **GRANTED conditionally** by the ENT3 P00-T06 Conditional
Architecture Approval. P01-T01 authorization: **GRANTED**. P01-T02 through P01-T10 authorization:
**NOT GRANTED**. No runtime gate is passed by this approval, and no implementation or test evidence
is implied.
