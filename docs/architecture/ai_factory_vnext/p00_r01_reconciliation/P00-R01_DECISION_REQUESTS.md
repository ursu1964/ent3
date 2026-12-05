# P00-R01 — Decisions Requiring Project-Owner Review

- Status: **OWNER DECISIONS RECORDED — P00-R02 RESTRICTED CONSOLIDATION AUTHORIZED**
- Decision source: ENT3 P00-R01 Owner Decisions and P00-R02 Authorization.
- P00-R02 authorizes architecture consolidation only; it does not authorize P01 or runtime work.

## Decisions

| ID | Decision | Recorded status and scope | Consequence / next gate |
| --- | --- | --- | --- |
| DR-01 | Approve the reconciled scope distinctions. | **APPROVED.** Preserve verified assets, foundational and advanced proposals, deferred obligations, and unauthorized activities as separate categories. | Scope recorded; this approval does not authorize implementation. |
| DR-02 | Approve the 20-capability portfolio as long-term ENT3 scope. | **APPROVED.** Retain all capabilities; capability/phase approval does not authorize implementation. | Advanced capabilities remain individually gated. |
| DR-03 | Preserve P01-T01 through P01-T10 as the operational foundation. | **APPROVED.** Keep identifiers; later phases extend rather than replace these tasks. | Any task-scope changes require an authorized backlog update. |
| DR-04 | Approve event/causal evidence rules. | **APPROVED.** Require provenance, temporal validity, source confidence, completeness, correction history, and authorized access; distinguish observed, asserted, inferred, and verified causal claims. Temporal correlation alone is insufficient. | P02/P03 gates require these semantics and evidence. |
| DR-05 | Approve adaptive-security invariants. | **APPROVED.** Controls may tighten, pause, require approval, revoke access, or terminate. No autonomous privilege expansion or weakening of mandatory controls. | Applies to P05; action policies remain gated. |
| DR-06 | Approve risk-tier governance for consequential actions. | **APPROVED WITH RISK-TIER CONTROLS.** L0–L4 definitions and authorization rules are recorded below. Risk classification grants no authority. | Each action still requires authorization and an approved policy/evidence/limit/revocation envelope. |
| DR-07 | Approve provisional requirements ownership. | **APPROVED WITH PROVISIONAL OWNERSHIP.** Project owner is accountable for product, architecture, security, infrastructure, data governance, and acceptance until dedicated owners are assigned. | Unknown requirements/targets remain UNVERIFIED and must be resolved or bounded in P01-T01. |
| DR-08 | Approve individual technology selection gates. | **APPROVED.** Evaluate each candidate for compatibility, security, support lifecycle, operations, testing, performance, and rollback. ADR-009 remains preferred assessment only. | No preferred technology becomes a final selection without its gate and approval. |
| DR-09 | Preserve DA-003 disposition. | **ALREADY APPROVED.** DA-003 remains DEFERRED; no SF3 access or unsupported claims. | Blocks SF3-specific claims only; independent ENT3 work is not blocked. Register left unchanged. |
| DR-10 | Authorize P00-R02. | **APPROVED — RESTRICTED ARCHITECTURE CONSOLIDATION.** Consolidate approved scope, decisions, dependencies, acceptance gates, and engineering readiness. | No runtime implementation, P01 execution, or technology finalization is authorized. |

## DR-06 risk tiers and authorization rule

| Tier | Meaning | Authorization rule |
| --- | --- | --- |
| **L0** | Read-only analysis within existing authorization. | Must remain within the actor's current access; no inferred authority. |
| **L1** | Reversible, low-impact operations. | Must be explicitly allowed by existing policy; human authorization remains required until that action class has approved policy, evidence, limits, and revocation. |
| **L2** | Application and configuration changes. | Explicit human authorization until the action class has approved policy, evidence, limits, and revocation. |
| **L3** | Security, infrastructure, financial, and production changes. | Explicit human authorization; require stronger review/separation of duties where defined by policy. |
| **L4** | Prohibited or unauthorized operations. | Deny; risk classification or human request does not make a prohibited action permissible. |

Every consequential action requires explicit human authorization until its individual action class
has approved policies, evidence, limits, and revocation mechanisms. Risk classification is a
classification, not a grant of authority.

## DR-07 provisional accountability

Until dedicated owners are assigned, the project owner is provisionally accountable for product,
architecture, security, infrastructure, data governance, and acceptance decisions. AI assistants may
propose decisions, perform authorized tasks, and collect evidence; they may not approve consequential
decisions on the owner's behalf. Unknown requirements and operating targets remain **UNVERIFIED**.

## Previously approved decisions retained

The earlier user approval explicitly approved ADR-001 through ADR-008 as architectural directions,
with individual technology selections subject to gates. This P00-R02 owner instruction records DR-01
through DR-08 and DR-10 above and retains DR-09/DA-003. ADR-009 records technology preferences, not
approved final products. P00-R02 does not authorize P01 or runtime implementation.

## Decision recording requirements

This document records the P00-R02 owner decisions as supplied. Preserve decision scope and
constraints; any superseding decision must be explicit and recorded in an authorized follow-up.
