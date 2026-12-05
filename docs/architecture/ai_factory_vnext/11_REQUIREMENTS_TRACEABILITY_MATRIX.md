# ENT3 Requirements Traceability Matrix — P00-T06 / P01

- Project: `ENT3`
- Architecture status: **APPROVED DIRECTION — CONDITIONAL ACCEPTANCE**
- P01 authorization: **P01-T01 accepted conditionally; P01-T02 implementation authorized; P01-T03 not authorized**
- Matrix status: **WORKING TRACEABILITY BASELINE — P01-T01 MUST VALIDATE**
- Last updated: 2026-12-05

## Authority and status rules

The `REQ-*` identifiers below are ENT3 project trace identifiers. They are not represented as
original P00 requirement identifiers. Sources are classified as follows:

- **APPROVED:** Explicit direction or scope approved in the user's P00-T06 Conditional Architecture
  Approval.
- **BASELINE FINDING:** Evidence recorded in a P00 architecture assessment; it describes current
  ENT3 state or a proposed target, not necessarily an authoritative original requirement.
- **SPEC AVAILABLE:** The complete supplied P00-T05 task specification is preserved at
  `docs/specifications/ai_factory_vnext/P00-T05.md`.
- **UNVERIFIED:** The authoritative source specification or evidence needed to establish the
  requirement is unavailable. Do not infer its normative wording or mark it PASS.

P00-T02 R01–R15 and A01–A10 remain provisional under DA-001. The exact authoritative original
specifications for P00-T00 through P00-T04 are not present in the local specifications directory;
baseline assessments are not substitutes for those original specifications. P01-T01 is authorized
to reconcile independent ENT3 requirements while DA-001 remains OPEN. It must preserve **UNVERIFIED**
status for missing authoritative source criteria.

## Traceability matrix

| ID | Requirement / expected outcome | Source and authority | Status | P01 task(s) | Acceptance evidence |
| --- | --- | --- | --- | --- | --- |
| REQ-01 | Treat ENT3 as greenfield only to the extent verified; do not claim absent or existing runtime components without repository evidence. | P00-T00 `00_ENGINEERING_BASELINE.md`; P00-T01 `01_ARCHITECTURE_INVENTORY.md` (baseline findings). | BASELINE FINDING; exact source criteria UNVERIFIED. | T01, T02–T10 as applicable | Source inventory with paths, evidence date, and classification; no fabricated implementation claims. |
| REQ-02 | Preserve modular boundaries without requiring one service per logical layer. | P00-T06 approved ADR-001. | APPROVED | T01, T04 | Module ownership/dependency map and review showing justified deployment boundaries. |
| REQ-03 | Provide durable task submission, lifecycle, execution, terminal outcome, and result handling. | P00-T02 `02_AGENT_EXECUTION_BASELINE.md` (baseline); DA-001 provisional criteria; P00-T06 approved architecture. | UNVERIFIED as an authoritative P00-T02 requirement; approved as target direction. | T01, T04, T05, T10 | State/lifecycle contract, persistence and recovery tests, and actual task execution evidence at T10. |
| REQ-04 | Use one primary relational persistence boundary with transactional outbox and dedicated worker direction; avoid a separate broker absent demonstrated need. | P00-T06 approved ADR-003/ADR-004 and conditional approval. | APPROVED architectural direction; technology validation pending. | T01, T03, T05 | PostgreSQL compatibility decision, transaction/outbox invariants, delivery and recovery tests. |
| REQ-05 | Authenticate actors/workloads and enforce centralized, tenant-scoped authorization with default-deny behavior. | P00-T03 `03_SECURITY_BASELINE.md` (baseline); approved P00-T06 direction; owner decision T01-D03. | **OWNER-APPROVED direction; P01-T02 PARTIAL implementation:** trusted local issuance, policy contracts and unit tests implemented; original P00-T03 criteria UNVERIFIED; real provider and runtime enforcement pending. | T01, T02, T04, T08, T09 | `src/ent3/security/identity.py`, `principals.py`, `policy.py`, `approvals.py`; 81 local tests; OIDC, durable persistence and execution-boundary evidence still required. |
| REQ-06 | Isolate orchestration policy from model serving behind a provider-neutral inference contract. | P00-T04 `04_INFERENCE_ARCHITECTURE.md`; approved ADR-006. | APPROVED architectural direction; exact original P00-T04 criteria UNVERIFIED. | T01, T06, T07, T09 | Provider contract and adapter tests, normalized errors/usage, correlation, policy-preserving provider replacement. |
| REQ-07 | Use local Ollama only for restricted development inference; external providers disabled; retain vLLM only as a future optional provider without claiming integration. | ENT3 P00-T06 approval; owner decision T01-D04; P00-T04 baseline. | **OWNER-APPROVED FOR RESTRICTED DEVELOPMENT** with synthetic or explicitly approved non-sensitive data; external providers disabled; integration/compatibility pending. | T01, T06, T10; optional P08 | Data-policy enforcement, model identity/version, compatibility/resource review, and integration tests after authorization. |
| REQ-08 | Build bounded, attributable planning/context; model output cannot create privileges or bypass policy. | P00-T02 baseline (DA-001 provisional); approved ADR-005/ADR-006; P01-T01 scope. | UNVERIFIED as authoritative P00-T02 criterion; target requirement to be reconciled in T01. | T01, T07, T09 | Context provenance, scope/budget limits, authorization and adversarial-input test results. |
| REQ-09 | Permit tool/code execution only through policy-controlled isolation, with least privilege, resource limits, cancellation, and cleanup. | P00-T03 baseline; approved ADR-007; owner decision T01-D06. | **OWNER-APPROVED restriction:** untrusted tool execution prohibited until isolation is independently validated; production sandbox unselected and unverified. | T01, T08, T10 | Threat model, independently reviewed isolation/egress tests, resource/credential/cleanup evidence before tool execution. |
| REQ-10 | Define one versioned event envelope and instrumentation contract early; correlate event, task, attempt, cause, trace, timestamps, state, outcome, resources, and policy decisions. | P00-T05 `P00-T05.md`; approved ADR-005; P00-T06 backlog correction. | SPEC AVAILABLE for P00-T05; architecture direction approved; implementation absent. | T01, T03–T10 | T01 contract approval; producer conformance tests; end-to-end ID/time propagation and schema validation. |
| REQ-11 | Record correlated logs, metrics, traces, incidents, and operational views; distinguish telemetry from security/audit evidence. | P00-T05 supplied specification and `05_OBSERVABILITY_BASELINE.md`. | SPEC AVAILABLE for P00-T05; implementation absent. | T01, T09, T10 | Producer inventory, telemetry tests, dashboard/access review, operational readiness evidence. |
| REQ-12 | Define data minimization, redaction, tenant-scoped access, retention, archival/deletion, and backup controls for persisted events and results. | P00-T03/P00-T05 baselines; ADR-005; owner decision T01-D07. | **OWNER-APPROVED IN PRINCIPLE:** data-class-specific retention, payload minimization, redaction and access; exact periods/legal-hold rules remain unresolved. | T01, T02, T03, T07, T09 | Retention schedule, redaction/access/deletion tests, backup/restore evidence. |
| REQ-13 | Establish expected workload, resource budgets, concurrency limits, performance and availability objectives before sizing or scaling. | P00-T06 approval and P01-T01; owner decision T01-D10; P00-T05 baseline. | **OWNER-APPROVED IN PRINCIPLE:** bounded development workload and explicit limits required before runtime activation; production values remain UNVERIFIED. | T01, T03, T05–T10 | Approved development limits before activation; production workload/SLO/resource profile and representative measurements before production acceptance. |
| REQ-14 | Define failure, retry, cancellation, recovery, backup, rollback, and resource cleanup behavior. | P00-T02 baseline (DA-001 provisional); P00-T06 approved ADR-004/ADR-008; P01-T01 scope. | Target direction approved; exact P00-T02 source criterion UNVERIFIED. | T01, T03–T05, T08, T10 | Failure-mode contracts, retry/restore/rollback tests, terminal-state and cleanup evidence. |
| REQ-15 | Establish reproducible quality validation, including unit/contract/integration/security tests and static analysis. | P00-T00 baseline finding; preferred tools in P00-T06 approval. | Preferred toolchain; project test infrastructure absent. | T01–T10 | Approved validation plan, CI evidence, test results tied to selected versions and code revision. |
| REQ-16 | Define reproducible local composition and controlled CI/deployment practices without treating host tools as project integration. | P00-T00/P00-T01 baseline findings; preferred Docker Compose/GitHub Actions in P00-T06 approval. | Preferred technology direction; no project config or CI verified. | T01, T10 | Security/reproducibility review and actual pipeline/deployment evidence after authorization. |
| REQ-17 | Enforce security boundaries across API, identity, persistence, dispatch, models, tools, results, and telemetry. | P00-T03 security baseline; approved ADR-007; P01-T01 security scope. | Architectural direction approved; runtime controls absent. | T01–T10 as applicable | Threat model, authorization/isolation tests, access review, redaction and cleanup evidence. |
| REQ-18 | Satisfy DA-002/A04 only with a real, correlated ENT3 task-submission-to-result execution trace. | P00-T02 assessment and deferred A04 evidence; DA-002. | DEFERRED; original acceptance authority remains provisional under DA-001. | T09, T10 | Actual task ID/submission, dispatch, worker/agent/model/tool records, lifecycle, persisted outcome, correlated logs, security verification, resources, cleanup. No simulation. |
| REQ-19 | Make no SF3 reuse, migration, compatibility, presence, or absence claims without authorized comparison evidence. | User-approved P00-T06 ADR-002 and DA-003. | DEFERRED under DA-003; SF3 access prohibited. | T01 excludes SF3; future explicitly authorized work only | Authorized evidence-based comparison and reviewed capability mapping. Independent ENT3 work is not blocked. |
| REQ-20 | P01-T01 establishes product objectives, actors, functional/non-functional requirements, classifications, tenancy, auth, workload, providers, budgets, performance/availability, retention, recovery, security boundaries, acceptance criteria, and traceability. | User-supplied P00-T06 approval; owner decisions T01-D01–D12. | **PARTIALLY RECONCILED:** MVP scope, tenancy, identity, inference restrictions, read-only posture, governance and principles recorded; exact retention periods, numeric limits/production targets and full source specification remain pending/UNVERIFIED. | T01 | Owner decision record, source-linked requirements and remaining gates in the P01-T01 baseline/completion report. |
| REQ-21 | Evaluate the preferred technology stack with rationale, alternatives, compatibility, risks, and selection gates; do not install or imply adoption during architecture work. | P00-T06 approval; ADR-009; owner decision T01-D08. | Python 3.12 **CONDITIONALLY APPROVED** as preferred baseline pending compatibility; Python 3.14 remains alternative. Ollama **APPROVED FOR RESTRICTED DEVELOPMENT**; remaining selections gated. | T01, T02–T10 as applicable | Per-technology compatibility/security/lifecycle/operations review, tests and owner approval before implementation dependency. |
| REQ-22 | Keep architecture approval, technology preference, authorization to implement, acceptance-gate evidence, and runtime implementation status distinct. | User-supplied P00-T06 approval; acceptance gates; permanent project rules. | APPROVED governance requirement. | T01–T10 | Gate records and evidence review; no PASS based solely on documentation or preferred-stack listing. |
| REQ-23 | P01-T09 verifies instrumentation from every required producer, including API/policy, persistence/outbox, worker, planning/context, inference, tools, results, and cleanup. | User-supplied P00-T06 backlog correction; P00-T05 spec; DA-002 evidence scope. | APPROVED acceptance requirement; runtime evidence pending. | T01, T09, T10 | Producer-by-producer conformance matrix and integrated trace proving complete event/correlation propagation. |
| REQ-24 | Preserve DA-001 OPEN, DA-002 DEFERRED, and DA-003 DEFERRED; never fabricate evidence or mark unverified/deferred criteria PASS. | Deferred acceptance register; user-supplied P00-T06 approval; project rules. | APPROVED persistent constraint. | All tasks | Current register and status reports; source/evidence review; no unapproved register closure. |
| REQ-25 | P00-T06 remains PARTIAL — CONDITIONALLY ACCEPTED; no unconditional PASS claim. | User-supplied P00-T06 Conditional Architecture Approval. | APPROVED status. | Governance / future P00-T06 acceptance | Report architecture approval and outstanding DA-003, technology gates, and implementation evidence separately. |
| REQ-26 | Human authorization, policy enforcement, risk-tier classification, revocation, and audit are foundational P01 capabilities. Risk classification alone grants no authority; L4 is denied. | P00-R02 DR-06/DR-07 and AR-01; owner decision T01-D03; risk-tier rules in `P00-R01_DECISION_REQUESTS.md`. | **OWNER-APPROVED direction:** OIDC-compatible human/workload identity, centralized default deny, scoped approval, expiry, revocation and revalidation; implementation absent. | P01-T01, T02, T04, T08–T10; all later consequential actions | Policy tests prove L0–L4 handling, explicit authorization until a class is approved, and auditable decisions/revocation. |
| REQ-27 | P01 provides basic task-result and side-effect verification with expected/observed outcomes and discrepancy evidence; P08 may extend it. | P00-R02 AR-03; owner decision T01-D05. | **OWNER-APPROVED:** read-only tasks initially; state-changing classes require separate approved effect-verification contracts. | P01-T01, T04, T08–T10; P08 extension | Evidence distinguishes success, no-op, partial, missing and out-of-scope effects; no unapproved repair. State-changing tasks remain disabled until accepted. |
| REQ-28 | Use the approved event taxonomy: observed event, asserted dependency, inferred hypothesis, verified causal relationship, policy decision, state transition, task effect, resource measurement, human authorization, incident, and recovery action. | P00-R02 owner-approved DR-04/AR-06. | OWNER-APPROVED event semantics; producers absent. | P01-T01, T03, T05–T10; P02–P04 | Schema and producer conformance tests preserve type/provenance distinctions; temporal correlation alone is not causal evidence. |
| REQ-29 | Every P00-R and P01–P11 phase requires explicit entry and evidence-based exit gates; phase completion alone does not authorize the next phase. | P00-R02 owner-approved AR-07. | OWNER-APPROVED governance requirement; phase execution not authorized by P00-R02. | P00-R, P01–P11 | Gate record names authorization, prerequisites, evidence, exit reviewer, DA status, and explicit next-phase decision. |

## P01-T01 reconciliation intake

P01-T01 requirements reconciliation and engineering assessment has been performed under the explicit
owner authorization. The detailed, source-bounded baseline, proposed bounded execution flow and
event/instrumentation contract, host assessment, technology review and owner decisions are recorded in
[`12_P01_T01_REQUIREMENTS_BASELINE.md`](12_P01_T01_REQUIREMENTS_BASELINE.md),
[`13_P01_T01_TECHNOLOGY_ASSESSMENT.md`](13_P01_T01_TECHNOLOGY_ASSESSMENT.md), and
[`14_P01_T01_COMPLETION_REPORT.md`](14_P01_T01_COMPLETION_REPORT.md). This matrix remains the
canonical trace-ID catalogue. The owner has now approved T01-D01 through T01-D06 and T01-D09, with
T01-D07/T01-D10 approved in principle, T01-D08 conditionally approved, T01-D11 approved for detailed
design, and T01-D12 pending specification preservation. Exact retention periods, development limits,
production objectives and the complete earlier task specification remain unresolved. The table below
reflects those dispositions without inventing values.

| P01-T01 subject | Current evidence/status | Required outcome in P01-T01 |
| --- | --- | --- |
| Product objectives | **PARTIALLY DEFINED — T01-D01 APPROVED** — governed AI task execution MVP; quantified business outcomes remain UNVERIFIED. | Product objectives and measurable outcome criteria. |
| Intended users and actors | **PARTIALLY DEFINED — T01-D03 APPROVED** — human/workload identities approved; detailed actor/claim inventory remains. | Actor/workload identity contexts, owners and trust levels. |
| Functional requirements | **PARTIALLY DEFINED — T01-D01/D05 APPROVED** — five MVP task classes, read-only initially; task-level inputs/outputs and acceptance criteria remain. | Source-linked task contracts; state-changing classes need separate effect verification. |
| Non-functional requirements | **PARTIALLY DEFINED — T01-D10 APPROVED IN PRINCIPLE** — bounded development use required; production targets remain UNVERIFIED. | Development limits before runtime; measurable production targets before sizing/production. |
| Data classifications | **PARTIALLY DEFINED — T01-D04/D07** — local inference restricted to synthetic/approved non-sensitive data; minimization/redaction/access approved in principle. Full taxonomy remains. | Data inventory, allowed processing/residency and access rules. |
| Tenant model | **APPROVED — T01-D02** — single-tenant initial deployment with explicit tenant/project context. | Enforce context and validate isolation. |
| Authentication and authorization | **APPROVED DIRECTION — T01-D03** — OIDC-compatible human/workload identity, centralized default deny, scoped approval, expiry, revocation and revalidation. Concrete provider/claims remain. | T02 actor/action policy contract and failure behavior. |
| Expected workload | **PARTIALLY DEFINED — T01-D10** — bounded development workload; numeric rates/concurrency/duration remain UNVERIFIED. | Concrete development limits and representative workload profile. |
| Model-provider requirements | **APPROVED FOR RESTRICTED DEVELOPMENT — T01-D04** — local Ollama only with synthetic/approved non-sensitive data; external providers disabled. | Validate model/version/API/resource behavior before T06 integration. |
| Resource budgets | **APPROVED IN PRINCIPLE — T01-D10** — explicit development limits required before runtime; numeric values unresolved. | Owner-approved units, values, enforcement and exhaustion behavior. |
| Performance objectives | **UNVERIFIED** — production latency/throughput targets not supplied. | Workload-specific objectives and evidence plan. |
| Availability objectives | **UNVERIFIED** — production availability, RTO and RPO values not supplied; AR-04 P01 recovery mechanisms remain required. | Recovery objectives and restore validation before production. |
| Retention requirements | **APPROVED IN PRINCIPLE — T01-D07** — class-specific retention, minimization, redaction and access controls; durations unresolved. | Retention/deletion/legal-hold policy before persistence/telemetry acceptance. |
| Backup and recovery | **UNVERIFIED** — backup/restore is a required design area; no objectives or procedures exist. | Backup scope, RPO/RTO, restore testing, ownership, and rollback criteria. |
| Security boundaries | **APPROVED DIRECTION — T01-D03/D06** — default deny and identity controls; threat model must be documented; untrusted tools prohibited until isolation is independently validated. | Threat model, controls, tests and denial conditions; isolation evidence before T08 execution. |
| Acceptance criteria | **PARTIALLY DEFINED** — P00-T05 source specification and P00-T06 approvals are available; P00-T00–T04 original specs are unavailable and P00-T02 remains provisional. | Measurable criteria linked to source authority and evidence; missing authoritative criteria marked UNVERIFIED. |
| Requirement traceability | **UPDATED** — owner decision statuses and residual unknowns recorded in P01-T01 baseline and completion report. | Maintain source, authority, acceptance evidence, owner, task and gate mappings; do not treat project trace IDs as original source IDs. |

## Task-to-requirement and gate map

| P01 task | Trace IDs | Primary gates | Source-authority caveat |
| --- | --- | --- | --- |
| P01-T01 | REQ-01, REQ-10, REQ-12, REQ-13, REQ-16, REQ-19–REQ-29 | G0 | **PARTIAL — CONDITIONALLY ACCEPTED.** T01-D12 preservation pending; exact retention periods, numeric limits, production objectives and event-schema details remain gated. |
| P01-T02 | REQ-05, REQ-17, REQ-20–REQ-22, REQ-26, REQ-28, REQ-29 | G1, G3 | **PARTIAL — local identity, policy, approval and audit remediation implemented; 81 local tests pass.** Real identity-provider, persistent approval/audit, API/worker enforcement, provider and tool integration gates remain open; see P01-T02 completion report. |
| P01-T03 | REQ-03, REQ-04, REQ-10, REQ-12–REQ-14, REQ-17, REQ-21, REQ-26, REQ-28 | G1, G2, G4 | Original P00-T00/P00-T01 specifications unavailable. |
| P01-T04 | REQ-02, REQ-03, REQ-05, REQ-10, REQ-15, REQ-21, REQ-26–REQ-28 | G1–G3 | P00-T02 source criteria provisional under DA-001. |
| P01-T05 | REQ-03, REQ-04, REQ-10, REQ-13, REQ-14, REQ-17, REQ-18, REQ-21, REQ-26–REQ-28 | G2–G5 | P00-T02 source criteria provisional; DA-002 remains deferred. |
| P01-T06 | REQ-06, REQ-07, REQ-10, REQ-13, REQ-15, REQ-17, REQ-21, REQ-26, REQ-28 | G1, G3, G4 | Original P00-T04 specification unavailable; provider integration not present. |
| P01-T07 | REQ-08, REQ-10, REQ-12, REQ-13, REQ-17, REQ-26, REQ-28 | G1, G3, G4 | P00-T02 planning criteria provisional under DA-001. |
| P01-T08 | REQ-09, REQ-10, REQ-13, REQ-14, REQ-17, REQ-26–REQ-28 | G1, G3, G4 | Original P00-T02/P00-T03 specifications unavailable; isolation unimplemented. |
| P01-T09 | REQ-10–REQ-13, REQ-17, REQ-18, REQ-21, REQ-23, REQ-26–REQ-28 | G4, G5 | P00-T05 specification available; DA-002 runtime evidence still required. |
| P01-T10 | REQ-03, REQ-09–REQ-11, REQ-13, REQ-14, REQ-18, REQ-22, REQ-26–REQ-29 | G3–G6 | DA-002 closes only on actual runtime evidence; DA-001 limits authoritative P00-T02 claims. |

## Maintenance rule

P01-T01 owns reconciliation of this matrix. Add or revise trace IDs only with a source, authority
classification, acceptance evidence, and affected-task/gate mapping. Preserve original source text
where available. A derived design choice must not be presented as an authoritative source
requirement. Any unavailable requirement remains **UNVERIFIED** until evidence is supplied and
reviewed.
