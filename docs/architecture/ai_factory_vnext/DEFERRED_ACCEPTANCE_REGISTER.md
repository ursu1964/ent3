# ENT3 Deferred Acceptance Register

- Project: `ENT3`
- Repository root: `/home/user/projects/ent3`
- Branch at creation: `main`
- Register purpose: track outstanding acceptance obligations that remain open or deferred
- Last updated: 2026-12-05

This register records acceptance obligations that are not waived by conditional task progression.
Status labels describe the obligations only; they do not change the overall acceptance status of
their source tasks.

## DA-001 — P00-T02 original specification verification

| Field | Value |
| --- | --- |
| Source task | P00-T02 |
| Status | **OPEN** |
| Priority | **HIGH** |
| Blocker | The original authoritative P00-T02 specification is unavailable. |
| Resolution | Recover the original specification and verify provisional requirements R01–R15 and acceptance criteria A01–A10 against it. |
| Closure condition | All original requirements and acceptance criteria are reconciled with the ENT3 deliverable. |

The current assessment retains R01–R15 and A01–A10 as provisional criteria. Their authoritative
status remains unverified until the original specification is recovered and reviewed.

## DA-002 — P00-T02 A04 runtime execution trace

| Field | Value |
| --- | --- |
| Source task | P00-T02 |
| Acceptance criterion | A04 — trace a real task-submission-to-result execution path |
| Status | **DEFERRED** |
| Priority | **HIGH** |
| Blocker | ENT3 agent execution infrastructure does not exist. |
| Resolution | After the required infrastructure is implemented under an authorized task, execute a real end-to-end ENT3 task and capture its correlated runtime evidence. |
| Required evidence | All runtime evidence defined in the P00-T02 assessment's “Deferred A04 validation evidence” section. |
| Closure condition | A verified task-submission-to-result execution trace based on actual ENT3 runtime evidence. |
| Mandatory validation gate | Before final agent runtime acceptance. |

The A04 evidence must include the task identifier and submission, dispatch, worker and agent
invocations, model invocation, applicable tool records, lifecycle transitions, persisted result,
terminal status, correlated logs, security-boundary verification, and resource cleanup evidence.
Simulated or fabricated executions and direct host model CLI calls do not satisfy this obligation.

## DA-003 — P00-T06 SF3 capability comparison

| Field | Value |
| --- | --- |
| Source task | P00-T06 |
| Status | **DEFERRED** |
| Reason | ENT3 is an independent greenfield project and SF3 access is prohibited. |
| Blocking scope | SF3 reuse, migration, and compatibility claims. |
| Independent ENT3 implementation | **Not blocked**. |
| Resolution | Conduct an explicitly authorized, evidence-based comparison using approved source evidence. No SF3 access is authorized by this register entry. |
| Closure condition | An authorized capability comparison is completed, reviewed, and its evidence and conclusions are recorded without unsupported claims. |

No SF3 capability, absence, reuse candidate, incompatibility, or migration fact may be asserted
without the approved comparison evidence. DA-003 does not authorize access to SF3.

## Status and progression

None of DA-001, DA-002, or DA-003 is waived. P00-T02 is **PARTIAL — CONDITIONALLY ACCEPTED** and
P00-T06 is **PARTIAL — CONDITIONALLY ACCEPTED**. Independent ENT3 requirements/design work may
proceed while these obligations remain tracked. DA-002 must be closed before final agent runtime
acceptance. DA-003 blocks only SF3-dependent claims and work.

P00-T03 and P00-T04 remain **PASS** as directed. This register does not modify or re-evaluate their
deliverables.
