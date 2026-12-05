# P01-T01 — Requirements Reconciliation and Engineering Assessment

- Project: ENT3
- Task: P01-T01
- Repository root: `/home/user/projects/ent3`
- Branch: `main`
- Baseline commit: `4292dc5`
- Status: **PARTIAL — CONDITIONALLY ACCEPTED**
- Execution mode: requirements reconciliation and engineering assessment only
- Evidence date: 2026-12-05

## 1. Executive summary

P01-T01 has recorded the project owner's explicit decisions T01-D01 through T01-D12. T01-D01–D06
and T01-D09 are approved; T01-D07 and T01-D10 are approved in principle; T01-D08 is conditionally
approved; T01-D11 is approved for detailed design; T01-D12 remains pending specification
preservation. The previously blocking product/tenant/identity/provider/effect/threat decisions for
P01-T02 design are resolved. Exact retention periods, numeric development limits, production targets,
event schema approval before producer implementation, and source-specification preservation remain
open.

The project owner has now conditionally accepted P01-T01 as **PARTIAL — CONDITIONALLY ACCEPTED**.
T01-D12 remains pending until the complete earlier specification is preserved and reconciled; exact
retention periods, numeric resource limits, production objectives and event-schema details remain
mandatory at their respective implementation gates.

The P01-T01 baseline preserves the approved MVP: document analysis, summarization, structured
extraction, reasoning over authorized data and read-only source-code analysis; read-only tasks only
at first. Local Ollama is approved only for restricted development with synthetic or explicitly
approved non-sensitive data; external providers are disabled. Untrusted tool execution is prohibited
until isolation is independently validated. The proposed event-envelope v1.0 direction is approved
for detailed design, not producer implementation.

The execution flow remains proposed, not implemented. It includes submission authentication and
authorization, boundary revalidation, durable dispatch, a bounded planning/context/inference/policy/
approval/tool/observation loop, result/effect verification, evidence persistence, correlated audit,
cleanup and credential revocation where applicable. No dependencies, runtime services or application
code were added.

The complete execution-authorization text received from the owner is preserved at
`docs/specifications/ai_factory_vnext/P01-T01.md`. The message references a complete specification
“supplied below” but contains no separate extended specification after that line. The available
P01-T01 task definition in the implementation backlog is cited there. A separate original normative
specification cannot be claimed recovered; this gap remains open.

## 2. Scope and source reconciliation

| Source | Authority / use | Result |
|---|---|---|
| P00-R01 scope, capability, principle, phase and decision records | Owner-approved project scope and portfolio; planning direction, not implementation evidence. | Preserved by reference; no duplicate portfolio or roadmap created. |
| P00-R02 completion/consolidation records and accepted ADR/requirements records | Approved consolidation and DR/AR inputs. | Used as authoritative inputs; no concrete conflict required reopening a P00 decision. |
| `07_IMPLEMENTATION_BACKLOG.md`, P01-T01 entry | Available task objective, IDs, scope, gates and acceptance/evidence requirements. | Used as the executable task definition available in the repository. |
| `11_REQUIREMENTS_TRACEABILITY_MATRIX.md` | Project trace IDs and source/task/gate mapping. | Retained as canonical identifier catalogue; P01-T01 detail linked in the new baseline. |
| `DEFERRED_ACCEPTANCE_REGISTER.md` | Persistent deferred obligations. | Read-only; DA-001 OPEN, DA-002 DEFERRED, DA-003 DEFERRED. |
| Host commands and package metadata | Point-in-time development-machine observation. | Recorded in technology assessment; not treated as ENT3 integration or production evidence. |
| P01-T01 original separate execution specification | Owner decision T01-D12 states the complete earlier specification is available in the project-owner conversation and will be supplied separately. | **SPECIFICATION PRESERVATION PENDING**. Current authorization/refinements are preserved; the separate complete specification has not yet been received. |

Original P00-T00 through P00-T04 authoritative specifications remain unavailable where noted by
the existing matrix and DA-001. Their assessments were not promoted to original normative text.

## 3. Decision and invariant preservation

| Input | Treatment |
|---|---|
| DR-01 through DR-10 | Preserved. Scope categories, 20-capability portfolio, P01 task identifiers, causal evidence, adaptive-security constraints, L0–L4 authorization, provisional owner accountability, evidence-based technology gates, DA-003 and P00-R02 scope remain as approved. |
| AR-01 through AR-06 | Preserved. P01 governance/audit; validated minimum isolation before untrusted tools; basic result/effect verification; retry/cancel/cleanup/backup/recovery; initial resource accounting; and causal integrity remain P01 requirements. |
| 20 capabilities and P00-R through P11 | Preserved at their existing canonical records; capability approval remains roadmap scope, not implementation authorization. |
| L0–L4 | Preserved. Risk classification grants no authority; L4 is denied; consequential actions require explicit human authorization until the action class has approved policy, evidence, limits and revocation. |
| DA-001 | **OPEN**; not modified or waived. |
| DA-002 | **DEFERRED**; only actual ENT3 runtime evidence may close it; not modified or waived. |
| DA-003 | **DEFERRED**; no SF3 access or unsupported SF3 claims; not modified or waived. |

### Owner decision matrix

| ID | Status | Recorded decision | Remaining gate |
|---|---|---|---|
| T01-D01 | **APPROVED** | MVP: governed AI task execution for document analysis, summarization, structured extraction, reasoning over authorized data and read-only source-code analysis. | Detailed task acceptance/input/output contracts in T04/T07. |
| T01-D02 | **APPROVED** | Single-tenant initial deployment with explicit tenant and project context. | Enforce/test context in T02–T04. |
| T01-D03 | **APPROVED** | OIDC-compatible human/workload identity; centralized default deny; scoped approvals, expiry, revocation and revalidation. | Define contracts in T02; concrete identity provider remains unselected. |
| T01-D04 | **APPROVED FOR RESTRICTED DEVELOPMENT** | Local Ollama with synthetic or explicitly approved non-sensitive data; external providers disabled. | Validate model/version/API/resource behavior before T06 integration. |
| T01-D05 | **APPROVED** | Read-only tasks initially; state-changing classes require separate approved effect-verification contracts. | State-changing classes remain disabled until their contracts are accepted. |
| T01-D06 | **APPROVED** | Document threat model; prohibit untrusted tool execution until isolation is independently validated. | T02 threat/policy boundary; T08 isolation validation before enabling execution. |
| T01-D07 | **APPROVED IN PRINCIPLE** | Data-class-specific retention, payload minimization, redaction and access controls. | Exact retention periods and legal-hold rules remain unresolved before T03/T09 acceptance. |
| T01-D08 | **CONDITIONALLY APPROVED** | Python 3.12 preferred initial baseline; Python 3.14 remains alternative; do not modify system Python. | Compatibility matrix and dependency/CI validation before runtime lock. |
| T01-D09 | **APPROVED** | Project owner retains final accountability. | Owner remains final approver; no assistant approval. |
| T01-D10 | **APPROVED IN PRINCIPLE** | Bounded development workload; explicit resource and execution limits required before runtime activation; production targets unverified. | Numeric development limits before activation; production targets before sizing/production acceptance. |
| T01-D11 | **APPROVED FOR DETAILED DESIGN** | Retain proposed event-envelope v1.0 direction. | Schema approval required before producer implementation and T09 conformance. |
| T01-D12 | **SPECIFICATION PRESERVATION PENDING** | Complete earlier specification will be supplied separately from the project-owner conversation. | Preserve/reconcile it when received; no authoritative full-spec compliance claim yet. |

The decisions resolve the product scope, tenancy, identity/approval, provider-data restriction,
initial read-only posture and threat-model policy questions previously blocking P01-T02 design.
They do not authorize P01-T02 execution.

## 4. Requirements-area verification

| P01-T01 area | Status | Evidence |
|---|---|---|
| Product objectives, users/actors, functional scope | **PARTIALLY DEFINED — OWNER APPROVED** | MVP scope and task types recorded under T01-D01; detailed actor claims and task acceptance criteria remain for T02/T04/T07. |
| Non-functional requirements/workload | **PARTIALLY DEFINED — APPROVED IN PRINCIPLE** | Bounded development workload and pre-activation limits recorded under T01-D10; numeric limits and production objectives remain open. |
| Data classifications and tenant model | **PARTIALLY DEFINED** | Single-tenant with explicit context approved (T01-D02); development inference restricted to synthetic/approved non-sensitive data (T01-D04); full classification/retention taxonomy remains. |
| Authentication/authorization | **OWNER APPROVED DIRECTION** | T01-D03 approves OIDC-compatible human/workload identity, centralized default deny, scoped approval, expiry, revocation and revalidation; T02 must define contracts and tests. |
| Model-provider requirements | **RESTRICTED DEVELOPMENT APPROVED** | T01-D04 permits local Ollama only with synthetic/explicitly approved non-sensitive data; external providers disabled; no ENT3 inference integration verified. |
| Resource budgets/performance/availability | **PARTIAL** | Bounded development and limits before activation approved in principle; production SLO/RTO/RPO and numeric limits remain unverified. |
| Retention, backup and recovery | **APPROVED IN PRINCIPLE / TARGETS OPEN** | T01-D07 approves class-specific retention/minimization/redaction/access; exact periods remain open; AR-04 recovery mechanisms remain foundational. |
| Security boundaries | **OWNER APPROVED DIRECTION** | T01-D06 requires a documented threat model and prohibits untrusted tools until independent isolation validation; validation is not yet performed. |
| Acceptance criteria and traceability | **PARTIAL** | Owner decisions are recorded in baseline and this report; exact P01-T01 source preservation remains pending under T01-D12. |
| Event envelope and instrumentation | **APPROVED FOR DETAILED DESIGN** | T01-D11 retains proposed v1.0 direction; field/schema approval remains mandatory before producer implementation and T09 conformance. |
| Technology assessment | **COMPLETE AS ASSESSMENT; SELECTIONS PENDING** | Candidate-by-candidate findings and selection gates in `13_P01_T01_TECHNOLOGY_ASSESSMENT.md`; no final technology or installation. |
| DA-001/2/3 | **PRESERVED** | Current register inspected read-only; exact statuses remain as above. |

### Proposed execution-flow acceptance check

| Required design element | Evidence | Status |
|---|---|---|
| Authentication and authorization at task submission | Baseline Section 4.1, first invariant; Mermaid flow submission → authentication → authorization. | **PASS — documented as proposed architecture** |
| Authorization revalidation at consequential execution boundaries | Baseline Section 4.1, boundary revalidation invariant and flow. | **PASS — documented as proposed architecture** |
| Durable task persistence, transactional outbox and dedicated worker | Baseline flow and Section 4.1 second invariant. | **PASS — documented as proposed architecture** |
| Iterative planning, context construction, inference, policy/authorization check, conditional human approval, isolated tool execution, observation/evaluation, continue-or-terminate | Baseline Mermaid loop and bounded-loop invariant; the owner-provided sequence is preserved in `docs/specifications/ai_factory_vnext/P01-T01.md`. | **PASS — documented in the requested order as proposed architecture** |
| Explicit human approval where required | Baseline flow and Section 4.1 approval invariant; L0–L4 authority preserved. | **PASS — documented as proposed architecture** |
| Bounded budgets, timeouts and cancellation | Baseline flow, Section 4.1 bounded execution invariant; numeric limits remain UNVERIFIED. | **PASS — design requirement recorded; values unverified** |
| Task-result and authorized-effect verification | Baseline flow and verification invariant; effect domains/source of truth remain an owner decision. | **PASS — documented as proposed architecture** |
| Persistence of results and supporting evidence | Baseline terminal paths and flow. | **PASS — documented as proposed architecture** |
| Correlated lifecycle events and audit records | Baseline flow, instrumentation contract and producer requirements. Runtime correlation is not implemented. | **PASS — contract proposed; runtime evidence absent** |
| Resource cleanup and credential revocation where applicable, followed by verified terminal status | Baseline flow persists result/evidence, cleans resources/revokes scoped credentials, then persists cleanup outcome and terminal status. Runtime cleanup is not implemented. | **PASS — documented as proposed architecture** |
| Loop remains bounded by approved policy, resource limits and task scope | Baseline bounded-loop invariant; model output cannot expand authority. | **PASS — documented as proposed architecture** |

These statuses verify that the requested architecture is represented in the proposal. They do not
claim runtime implementation, producer conformance, authorization tests, isolation validation or
cleanup evidence; those remain gated implementation work.

### Acceptance against the available P01-T01 backlog criteria

| Criterion from `07_IMPLEMENTATION_BACKLOG.md` | Status | Reason |
|---|---|---|
| All P01-T01 scope areas are addressed. | **PARTIAL** | Every area is addressed with evidence/status, but multiple substantive inputs are unverified and require owner decisions. |
| Each requirement has source, authority/status, owner or decision path, acceptance evidence and downstream trace. | **PARTIAL** | Canonical REQ IDs/task/gates remain in the traceability matrix and decisions identify owners; this initial baseline records acceptance evidence at area/contract level. Detailed product criteria cannot be supplied absent product facts and approval. |
| Unavailable authoritative requirements remain UNVERIFIED. | **PASS** | DA-001 and missing product/source facts are explicitly marked. |
| Event contracts are versioned and usable by all producers. | **PARTIAL** | Owner approved the v1.0 direction for detailed design; exact schema approval, shared implementation and producer conformance tests remain required before producers/T09. |
| No unsupported SF3 claims. | **PASS** | No SF3 was accessed; DA-003 preserved; no SF3 capability claims are made. |

P01-T01 remains PARTIAL because the complete earlier specification is pending under T01-D12 and
numeric development limits, exact retention periods and production objectives are still open. The
flow and event contract pass only as proposed design; runtime and producer evidence remain future
implementation gates, not claims satisfied by this assessment.

## 5. Technology assessment result

T01-D08 conditionally approves Python 3.12 as the preferred initial baseline, subject to compatibility
validation and without modifying system Python. T01-D04 approves local Ollama only for restricted
development using synthetic or explicitly approved non-sensitive data; external providers remain
disabled. The read-only model inventory returned 14 entries, but no inference or ENT3 integration was
tested. Docker/Compose clients are present, but Docker daemon access was unavailable. PostgreSQL,
FastAPI/Pydantic and the other ADR-009 technologies remain subject to individual compatibility and
security gates. Detailed inventory and limits are in
`13_P01_T01_TECHNOLOGY_ASSESSMENT.md`.

## 6. P01-T02 readiness and owner decisions

T01-D01 through T01-D06 and T01-D09 resolve the previously blocking owner inputs for P01-T02
identity/policy contract design. The project owner has separately authorized T02 **design only**;
the identity/policy contract and completion report are recorded in the P01-T02 artifacts. Runtime
implementation remains unauthorized. Untrusted tools, state-changing task classes and external
providers remain prohibited under the approved initial scope.

T01-D07's exact retention periods remain a gate for persistence/telemetry acceptance in T03/T09.
T01-D10 numeric development limits are required before runtime activation; production SLO/RTO/RPO
remain gates for sizing and production. T01-D11 schema approval is required before event producers
and T09 conformance. T01-D08 compatibility validation is required before dependency locking. T01-D12
remains a provenance/acceptance gap, not a blocker to independent T02 design if the task is separately
authorized.

### Remaining implementation gates P01-T02 through P01-T10

| Task | Remaining gate before implementation/acceptance |
|---|---|
| P01-T02 | Separate owner authorization; define detailed OIDC actor/workload claims, action/resource policy, L0–L4 mapping, scoped approval/revalidation, fail-closed behavior, audit and threat boundaries. No untrusted tools. |
| P01-T03 | Select PostgreSQL major/hosting; approve exact retention and event persistence schema; define backup/restore and tenant-access controls; set development limits required before runtime. |
| P01-T04 | Approve request/result/task-state contracts and read-only task acceptance cases; ensure tenant/project authorization and result-access checks. |
| P01-T05 | Define durable worker lifecycle, idempotency, retries, cancellation, timeout, cleanup and numeric development budgets before activation. |
| P01-T06 | Keep external providers disabled; validate local Ollama version/API/model identity, data restrictions, resource budgets, timeout/cancellation and provider contract before integrating. |
| P01-T07 | Define authorized context sources and access propagation; enforce read-only scope, data classification and bounded context/resource rules. |
| P01-T08 | Untrusted tool execution remains prohibited until threat model and independent isolation, egress, credential, resource-limit, cancellation and cleanup validation pass; state-changing actions need effect contracts. |
| P01-T09 | Approve event-envelope schema before producers; implement redaction/access/retention; verify every producer's IDs, lifecycle, policy, usage, result and cleanup events. |
| P01-T10 | Requires authorized implementation and actual runtime evidence; DA-002/A04 remains deferred until the real correlated task-submission-to-result trace and required security/resource/cleanup evidence pass. |

All tasks retain their own authorization and acceptance gates. This report does not authorize or start
any of them.

## 7. Files created or modified

Created:

- `docs/specifications/ai_factory_vnext/P01-T01.md` — preserves the received authorization and
  refinements; full earlier specification preservation remains pending under T01-D12.
- `docs/architecture/ai_factory_vnext/12_P01_T01_REQUIREMENTS_BASELINE.md` — source-bounded
  requirements intake, proposed bounded execution flow, versioned event/instrumentation contract,
  deferred obligations and the recorded T01-D01–D12 owner decision outcomes.
- `docs/architecture/ai_factory_vnext/13_P01_T01_TECHNOLOGY_ASSESSMENT.md` — updated conditional
  Python baseline and restricted Ollama decision, plus read-only host/software assessment.
- `docs/architecture/ai_factory_vnext/14_P01_T01_COMPLETION_REPORT.md` — updated decision matrix,
  resolved blocker analysis, remaining P01-T02–T10 gates and final status.
- `docs/specifications/ai_factory_vnext/P01-T02.md` — original proposed execution specification
  preserved; subsequent design-only authorization is separately recorded in
  `P01-T02_AUTHORIZATION_RECORD.md`.

Modified:

- `docs/architecture/ai_factory_vnext/11_REQUIREMENTS_TRACEABILITY_MATRIX.md` — updated requirement
  statuses and intake to reflect owner-approved T01 decisions and remaining unknowns.

No existing P00 decisions, capability register, phase map, deferred register, P01-T01 through
P01-T10 identifiers, P00-T03/P00-T04 deliverables, application code or runtime infrastructure were
modified. No dependency was installed. No commit or push was made.

## 8. Validation, restrictions and final status

- Repository root and branch checked; work remained in `/home/user/projects/ent3` on `main`.
- Host and software evidence was collected with read-only checks. No database/model service was
  started and no inference workload or benchmark was run.
- Existing capability/phase/decision/deferred records were referenced; DA register was not changed.
- No SF3 access, inspection, copying or modification occurred.
- No credentials were included in the assessment.
- No application code, dependencies or runtime services were added.
- No commit or push was performed.
- The complete earlier P01-T01 specification remains pending under T01-D12; no unavailable text is
  represented as recovered.

**Final P01-T01 status: PARTIAL — CONDITIONALLY ACCEPTED.** Exact retention periods, numeric resource
limits, production objectives, event-schema details and T01-D12 specification preservation remain
mandatory at their applicable gates.

**P01-T02 design was explicitly authorized and is reported in `16_P01_T02_COMPLETION_REPORT.md`.**
Runtime implementation remains outside that authorization.
