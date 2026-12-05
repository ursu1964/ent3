# ENT3 Proposed Architecture Risk Register

- Task: `P00-T06`
- Project: `ENT3`
- Assessment date: 2026-12-05
- Status: **PROPOSED REGISTER — OWNER ASSIGNMENT REQUIRED**

Likelihood and impact are qualitative design-stage assessments, not measured production statistics.
No active production deployment or workload has been verified in ENT3.

| ID | Risk / cause | Likelihood | Impact | Mitigation / trigger | Owner | Status |
| --- | --- | --- | --- | --- | --- | --- |
| AR-01 | SF3 compatibility, reusable components, and migration needs are unknown because SF3 access is prohibited and no authorized inventory is available (DA-003). | **Unknown** | **High** | Keep SF3 claims out of independent ENT3 work. Obtain an explicitly authorized component/interface/data inventory before any SF3-dependent design or code. Do not infer absence or compatibility. | Architecture lead | **DEFERRED — blocks SF3 reuse/migration/compatibility claims only** |
| AR-02 | Original P00-T02 requirement set is unavailable (DA-001), so authoritative baseline compliance cannot be claimed. | **High** | **High** | P01-T01 may reconcile independent ENT3 requirements; mark unavailable source-derived criteria UNVERIFIED. Recover and reconcile the original spec before claiming full P00-T02 compliance or finalizing its acceptance mapping. | Program lead | **OPEN — not a blocker to independent P01-T01** |
| AR-03 | No current runtime exists to produce the real execution trace required by A04 (DA-002). | **Certain until implementation** | **High at runtime acceptance** | Preserve as deferred; implement runtime and evidence pipeline, then require a real correlated execution before final runtime acceptance. | Runtime lead | **DEFERRED** |
| AR-04 | Missing identity, authorization, tenant scope, and policy enforcement could permit unauthorized tasks, cross-tenant access, or privileged actions. | **High before controls** | **Critical** | Establish centralized default-deny policy, L0–L4 classification, explicit human authorization for consequential actions until action-class policies/evidence/limits/revocation are approved, audit and revocation. L4 is denied; classification grants no authority. Test negative access and enforcement at API, dispatch, model, tools, storage, and telemetry. | Security lead | **OPEN — gate before protected data/actions** |
| AR-05 | Untrusted model output or tools could access host files/network or leave active processes and credentials. | **High before tool runtime** | **Critical** | Per-task killable isolation, allowlisted actions, resource limits, scoped secrets, hard timeout, independent authorization, and cleanup tests. | Runtime/security lead | **OPEN — gate before tool execution** |
| AR-06 | No database, queue, result store, or event persistence exists; a design choice made without workload requirements may create expensive rework or unreliable execution. | **Medium** | **High** | Define task volume, consistency, recovery, retention, query, and availability requirements before selection; prefer one primary store and outbox initially where suitable. | Data/platform lead | **OPEN** |
| AR-07 | Database-backed dispatch may cause contention; a broker may add operational burden without need. | **Medium** | **Medium/High** | Benchmark representative workload after requirements; use bounded polling/backpressure; introduce broker only when measured limits or SLOs require it. | Platform lead | **OPEN** |
| AR-08 | Incomplete event correlation or clocks could make temporal/causal analysis misleading. | **High without schema** | **High** | Versioned event contract, task/attempt/correlation/causation IDs, UTC event and observed times, source/sequence metadata, schema validation, and completeness dashboards. | Observability lead | **OPEN** |
| AR-09 | Sensitive prompts, credentials, tenant data, or policy details could leak through logs/events/dashboards or overly broad queries. | **Medium** | **Critical** | Data minimization/redaction; tenant-scoped least-privilege queries; access audit; retention/deletion; security review before telemetry storage. | Security/privacy lead | **OPEN** |
| AR-10 | Missing retention, archival, backup, and deletion policy could violate obligations or make evidence unavailable. | **Medium** | **High** | Determine data class, retention, legal hold, archival, recovery-point/time objectives, and deletion policy before production collection. | Data governance lead | **OPEN** |
| AR-11 | No baseline tests, SLOs, benchmarks, or resource measurements exist; capacity and performance choices may be speculative. | **High** | **Medium/High** | Establish workload profiles and SLOs; instrument queue wait, model latency, CPU/memory/GPU, tokens/cost; benchmark before scaling decisions. | Engineering lead | **OPEN** |
| AR-12 | Managed model usage can incur variable spend/data-processing risk; self-hosting adds hardware, operations, upgrades, and availability cost. | **Medium** | **High** | Compare total cost, privacy/residency, latency, throughput, model governance, and operational ownership; enforce budgets before provider rollout. | Product/platform lead | **OPEN** |
| AR-13 | Splitting all logical layers into services can add network failure modes, deployment cost, and operational load without scaling benefit. | **Medium** | **Medium** | Begin with module boundaries in a small number of deployables; split only on measured isolation, reliability, or scale requirements. | Architecture lead | **MITIGATE BY DESIGN** |
| AR-14 | Greenfield ENT3 does not eliminate compatibility risk if later data or workflows must interoperate with SF3 or other systems. | **Unknown** | **High** | Keep contracts versioned; make cross-system migration separate; require mapping, reconciliation, dry runs, dual-read/write decision, and rollback before cutover. | Integration lead | **OPEN** |
| AR-15 | Approved architectural direction or preferred technologies may be mistaken for installed, selected, or verified infrastructure. | **Medium** | **High** | Distinguish approved principles, preferred candidates, final technology selections, and runtime evidence; enforce per-task gates. | Program lead | **OPEN** |
| AR-16 | Preferred stack components may have incompatible versions, lifecycle support, operational characteristics, or integration behavior. | **Medium** | **High** | For each selection, record supported versions, compatibility tests, support lifecycle, security review, alternatives, and rollback before dependent implementation. | Architecture/platform lead | **OPEN — gate before dependent implementation** |
| AR-17 | Rootless container isolation may not meet the threat model or prevent escape, egress, resource abuse, or credential exposure. | **Medium** | **Critical** | Treat rootless containers as a candidate only; require threat-model review and independent isolation, egress, mount, quota, credential, and cleanup tests before enabling tools. | Security/runtime lead | **OPEN — blocks tool execution** |
| AR-18 | Missing authoritative P00-T00 through P00-T04 specifications make some baseline-derived requirement authority uncertain. | **High** | **High** | Maintain source provenance and mark affected requirements UNVERIFIED; do not infer acceptance language. Recover source material where available and preserve DA-001. | Program lead | **OPEN** |
| AR-19 | Task completion may be reported despite missing, partial, unintended, or unverified side effects. | **Medium** | **High** | P01 must record expected and observed effects, evidence provenance, verification result, and discrepancies. Verification cannot authorize repair or another consequential action. Extend verification only with approved acceptance rules. | Product/runtime lead | **OPEN — basic verification required in P01** |
| AR-20 | Risk labels or adaptive decisions may be mistaken for permission, allowing unauthorized consequential actions or weakening baseline controls. | **Medium** | **Critical** | Enforce authorization independently of classification; deny L4; require explicit human authorization until action-class policies, evidence, limits, and revocation are approved. Adaptive controls may only tighten, pause, request approval, revoke, or terminate. Test invariant preservation and audit decisions. | Security/governance lead | **OPEN — gate before consequential actions or adaptive control** |

## Release-blocking risks

Do not expose protected APIs or data before AR-04 is mitigated. Do not enable tools/generated code
before AR-05 and AR-17 pass. Do not claim temporal causality before AR-08 evidence is complete. Do
not close DA-001 or DA-002 by documentation alone. AR-01/DA-003 block SF3-specific reuse, migration,
and compatibility claims; they do not prevent independent ENT3 implementation.

## Cost and performance uncertainty

No ENT3 workload, cost, latency, capacity, or availability measurements exist. Infrastructure
estimates are therefore qualitative. Potential added costs include database writes/indexes and
retention, worker isolation/startup, model inference, telemetry ingestion/storage, backups, and
on-call operations. Avoid a broker, graph database, or one-service-per-layer topology until a
measured requirement justifies its recurring cost.

## Review cadence

Assign an accountable owner and review trigger for each risk during P01-T01. Reassess after data
classification, provider choice, deployment target, first vertical slice, threat-model review, and
load/operational measurements change. Risk closure requires evidence, not a status-only edit.
