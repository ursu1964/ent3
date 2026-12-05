# P00-R01 — ENT3 Project Scope and Architecture Reconciliation

- Project: ENT3 — Independent Next-Generation AI Factory
- Task: P00-R01
- Repository root: `/home/user/projects/ent3`
- Branch at review: `main`
- Execution mode: architecture reconciliation and documentation
- Status: **OWNER SCOPE DECISIONS APPROVED; P00-R02 RESTRICTED CONSOLIDATION AUTHORIZED**
- Evidence date: 2026-12-05

## Purpose and evidence boundary

This document reconciles the P00 architecture baseline with the requested long-term cognitive
execution direction. It does not assert that proposed capabilities exist, approve new architecture
decisions, satisfy deferred acceptance, or authorize implementation.

The repository file inventory at review time contained `README.md`, workspace rules, and the P00
architecture/specification documents listed in `P00-R01_COMPLETION_REPORT.md`. It contained no
application source, dependency manifest, database migration, runtime configuration, service
definition, test suite, or deployment pipeline. Repository contents were inspected read-only.
Point-in-time host observations in P00-T00/P00-T04 are external infrastructure evidence, not ENT3
integration evidence.

## Reconciled scope

### A. Verified existing ENT3 capabilities

| Capability | Evidence and limit |
| --- | --- |
| Git repository and project boundary | `/home/user/projects/ent3` is the verified root on branch `main`; Git manages source, index, and history. This does not provide application runtime behavior. |
| README | `README.md` identifies the project. It is not a product specification. |
| Workspace rules | `.continue/rules/project-context.md` records repository and execution restrictions. These are development workflow rules, not deployed authentication or filesystem enforcement. |
| Architecture records | P00-T00 through P00-T06 assessment documents, the deferred register, and the P00-T05 source specification are present. They provide evidence and proposals, not running services. |
| Host tools | Older P00 assessments record Docker and Ollama executable/service observations at their assessment time. These are external, time-bound observations. ENT3 has no verified Docker/Ollama configuration or provider integration. |

No application API, identity provider, authorization engine, task scheduler, queue, worker, agent
runtime, tool gateway, sandbox, model adapter, database, event store, telemetry service, dashboard,
CI workflow, or test harness is verified as existing in ENT3.

### B. Proposed ENT3 foundational capabilities

These are proposed target capabilities, not current facts:

- Requirements, data classifications, tenant and actor model, threat model, and measurable service
  objectives.
- Modular-monolith application interfaces with explicit ownership and dependency rules.
- Authenticated API and centralized default-deny authorization.
- One primary relational persistence system, durable task/result state, transactional outbox, and
  dedicated worker, after technology gates pass.
- Provider-neutral inference contract; development Ollama and future vLLM are candidates, not
  integrations.
- Bounded planning/context contracts and policy-controlled isolated tool execution.
- Versioned event envelope, correlation/causation/trace identifiers, consistent timestamps, logs,
  metrics, traces, security decision evidence, resource/cost attribution, retention, access controls,
  and operational views.
- Tests, CI, deployment, backup/restore, rollback, incident response, and operational ownership.

### C. Proposed advanced cognitive capabilities

The 20 capabilities in `P00-R01_CAPABILITY_REGISTER.md` are future proposals. They depend on the
foundational task lifecycle, trusted event data, security policy, and operational evidence. No
cognitive inference, causal graph, adaptive policy, economic optimization, or stability controller
is currently implemented.

### D. Deferred SF3-specific activities

SF3 comparison, reuse, extension, migration, and compatibility remain outside the verified ENT3
scope. No SF3 access, inspection, import, or copy occurred. The current deferred register already
records DA-003 as **DEFERRED** based on the earlier explicit P00-T06 approval. This P00-R01 task
preserves that existing record unchanged. DA-003 blocks SF3-dependent claims and decisions, not
independent ENT3 work. No absence or compatibility claim about SF3 is made.

### E. Outside the P00-R02 authorization

- Production application functionality, runtime components, dependency installation, database or
  infrastructure initialization, and provider or Ollama configuration.
- Execution of P01-T02 through P01-T10 and all later phases under this P00-R02 task. P01-T01
  retains its separate authorization from the earlier P00-T06 conditional approval; this P00-R02
  consolidation does not execute or revoke that authorization.
- Closing DA-001 or DA-002, changing DA-003, or making a technology selection final.
- Production security certification, performance/cost guarantees, or SLA commitments.

## Recorded project-owner decisions

1. **DR-01 APPROVED:** Preserve the scope distinctions defined above.
2. **DR-02 APPROVED:** Retain all 20 capabilities as long-term ENT3 scope; this does not authorize
   implementation of a capability or phase.
3. **DR-03 APPROVED:** Preserve P01-T01 through P01-T10 and let later phases extend rather than
   replace them.
4. **DR-07 APPROVED WITH PROVISIONAL OWNERSHIP:** The project owner remains accountable for product,
   architecture, security, infrastructure, data governance, and acceptance until dedicated owners
   are assigned. Unknown requirements and operating targets remain **UNVERIFIED**.
5. **DR-08 APPROVED:** Evaluate technologies individually against the defined selection gates;
   ADR-009 is not final product selection.
6. **DR-09 ALREADY APPROVED:** DA-003 remains **DEFERRED** and the deferred register is unchanged.
7. **DR-10 APPROVED:** P00-R02 may consolidate approved scope, decisions, dependencies, acceptance
   gates, and engineering readiness. It does not authorize runtime implementation, P01, or final
   technology selection.

DR-04 through DR-06 are recorded in the architecture principles and decision register. P01 remains
unauthorized by P00-R02. The approved scope is a planning baseline, not evidence that any capability
exists or an authorization to implement it.
