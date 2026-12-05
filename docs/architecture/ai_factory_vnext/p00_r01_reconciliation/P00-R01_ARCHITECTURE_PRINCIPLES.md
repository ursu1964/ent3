# P00-R01 — Architecture Principle Reconciliation

- Status: **P00-R02 OWNER DECISIONS RECORDED — NO IMPLEMENTATION AUTHORIZATION**
- Evidence: P00 baseline documents, current P00-T06 ADR register, and prior explicit P00-T06 approval
- Classification is about principle maturity, not implementation status.

## Status meanings

- **Verified existing practice:** visible in ENT3 repository/runtime evidence today.
- **Previously approved:** explicitly approved as a direction by the project owner in the P00-T06
  Conditional Architecture Approval and recorded in ADR-001 through ADR-008.
- **Owner-approved in P00-R02:** refinement explicitly approved in the ENT3 P00-R01 Owner Decisions
  and P00-R02 Authorization.
- **Proposed for approval:** a P00-R01 recommendation that has not been approved by this task.
- **Contradicted by evidence:** current ENT3 evidence conflicts with the principle.
- **Unresolved:** intent or implementation detail needs a separate owner decision.

No production architecture principle is a verified existing runtime practice. The verified practice
is maintaining repository/workspace boundaries and architecture documentation; those do not prove
runtime enforcement.

## Principle matrix

| Principle | Status | Evidence / reconciliation | Required follow-up |
| --- | --- | --- | --- |
| Modular monolith as initial application architecture | **Previously approved** | ADR-001 is approved. No application exists to implement it yet. | Preserve explicit module ownership and evaluate splitting only against measured needs. |
| Explicit module ownership and dependency boundaries | **Previously approved direction; details unresolved** | ADR-001 calls for explicit internal contracts; no modules or automated boundary checks exist. | Define dependency rules, ownership, and enforcement/tests in approved implementation design. |
| Separate worker execution where durable dispatch requires it | **Previously approved** | ADR-004 and conditional approval specify transactional outbox and dedicated worker. No worker exists. | Confirm worker process topology, leases, idempotency, and operations at technology gates. |
| Mandatory isolation for untrusted code and tool execution | **Previously approved direction; implementation unresolved** | ADR-007 requires per-task killable isolation, least privilege, resource limits, and cleanup. Rootless containers remain a candidate, not validated. | Approve threat model and production sandbox only after P01-T01 and security validation. |
| One primary relational persistence system as initial candidate | **Previously approved architectural direction** | ADR-003 approves one primary persistence boundary; PostgreSQL is preferred but not selected until its gate. No DB exists. | Validate PostgreSQL compatibility, recovery, workload, retention, and access controls before selection. |
| Transactional outbox as initial dispatch candidate | **Previously approved direction** | ADR-004 and the conditional approval choose outbox plus dedicated worker as initial direction. No queue or outbox exists. | Validate transactional invariants, polling cost, throughput, retries, and recovery. Broker remains optional and evidence-gated. |
| Provider-neutral inference interfaces | **Previously approved** | ADR-006 is approved; no provider adapter exists. Ollama is preferred for development and vLLM is future, both unintegrated. | Define request, usage, error, timeout, cancellation, routing, and data policy contracts. |
| Policy-controlled access to tools and resources | **Previously approved direction** | ADR-007 puts authorization outside the model and requires explicit policy. No runtime policy module exists. | Establish enforcement points, identity, approvals, and fail-closed behavior before enabling tools. |
| Default-deny authorization | **Previously approved security direction; semantics unresolved** | Current target/security architecture requires deny on absent identity, policy, scope, or isolation. No enforcement exists. | Specify identities, tenant model, policy rules, delegation, exceptions, and audit evidence. |
| Mandatory security invariants | **Previously approved at baseline level; invariant catalogue unresolved** | P00-T03 and ADR-007 propose least privilege, isolation, scoped secrets, limits, and cleanup; these are not implemented. | P01-T01 threat model must name non-negotiable invariants, owners, tests, and denial conditions. |
| Foundational human authorization, policy enforcement, and audit | **Owner-approved in P00-R02** | DR-06 risk tiers and AR-01 require governance in P01; no runtime controls exist. | Implement action classification, explicit human authorization, policy enforcement, revocation, and audit in P01 before consequential actions. |
| Foundational task-result verification and side-effect evidence | **Owner-approved in P00-R02** | AR-03 adds basic verification to P01; no effect-verification implementation exists. | P01 records expected effect, observed result, discrepancies, provenance, and side-effect evidence; P08 may extend verification. |
| Event taxonomy for causal analysis | **Owner-approved in P00-R02** | DR-04/AR-06 distinguish event classes; no event producers or taxonomy exist. | Define observed event, asserted dependency, inferred hypothesis, verified causal relationship, policy decision, state transition, task effect, resource measurement, human authorization, incident, and recovery action. |
| Risk-tiered authorization for consequential actions | **Owner-approved in P00-R02** | DR-06 defines L0–L4; classification alone does not grant authority. | Enforce explicit authorization until each action class has approved policy, evidence, limits, and revocation. L4 is denied. |
| Evidence-backed adaptive decisions | **Owner-approved in P00-R02 with guardrails** | DR-04/DR-05/DR-06 approve evidence distinctions and constrained adaptation; no validated event/causal evidence exists. | Require provenance, temporal validity, confidence, completeness, correction history, human governance, and controls that never expand privilege or weaken invariants. |
| Observability integrated from the beginning | **Previously approved direction; tool selection unresolved** | ADR-005 and P00-R02 event taxonomy decision are approved; P00-T05 records telemetry as missing. OTel/Prometheus/Grafana/Structlog are preferences, not selected. | Define event and instrumentation contract before producers; validate privacy, access, retention, and telemetry failure behavior. |
| Resource and cost attribution integrated from the beginning | **Proposed for approval** | Baselines identify absent task attribution and cost/resource metrics. Preferred stack does not prove measurements. | Set units, source attribution, budgets, cost ownership, and what is measured versus estimated in P01-T01. |
| Incremental implementation and reversible deployment | **Previously approved direction at schema level; deployment approach unresolved** | ADR-008 approves versioned migrations and explicit rollback; acceptance gates require rollback evidence. No deployment system exists. | Define release topology, data migration strategy, backup/restore, rollback, and forward-fix policy. |
| No unnecessary infrastructure components | **Previously approved** | ADR-001/003/004 reject one-service-per-layer and defer broker/graph DB absent demonstrated need. | Revisit only with measured throughput, availability, query, isolation, or organizational evidence. |
| Dedicated worker process within modular-monolith deployment | **Owner-approved in P00-R02** | AR-05 clarifies that a separate worker process does not imply a microservice architecture. | Keep module and data ownership coherent; split into separate services only with evidence and approval. |
| Explicit phase entry and exit gates | **Owner-approved in P00-R02** | AR-07 requires gates for P00-R and every P01–P11 phase. | Each phase requires explicit authorization and evidence-based exit; documentation completion does not authorize the next phase. |

## Reconciliation findings

1. Approved ADRs describe architectural direction; they do not prove implementation or final product
   selection. This is especially important for PostgreSQL, OIDC provider, rootless sandbox,
   telemetry tools, and deployment platform.
2. Existing P01 backlog tasks contain foundational planning, inference, and tool capabilities. The
   proposed P07/P08/P06 phases must add advanced cognitive planning, serving optimization, and
   lifecycle intelligence without duplicating or replacing P01 task identifiers.
3. Adaptive control and security require trustworthy event provenance, uncertainty handling, bounded
   authority, human governance, and rollback. No such controller should be designed as autonomous
   authority before those prerequisites are accepted.
4. The workspace rule against SF3 access is a verified development constraint only. It is not a
   runtime security control and is not evidence about SF3's capabilities.

This matrix records prior P00-T06 approvals and the explicit P00-R02 owner-approved refinements.
It does not claim implementation evidence or authorize P01 or any later phase.
