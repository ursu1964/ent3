# ENT3 Agent Execution Baseline

- Task: `P00-T02` (adapted to ENT3)
- Assessment date: 2026-12-05
- Repository root: `/home/user/projects/ent3`
- Assessment type: source-based lifecycle assessment; no agent or application code is present
- Original P00-T02 specification: **NOT FOUND** in the ENT3 workspace or reachable Git history
- Classification vocabulary: **VERIFIED EXISTING**, **AVAILABLE EXTERNAL INFRASTRUCTURE**,
  **PROPOSED**, **MISSING**, **NOT APPLICABLE**, **UNVERIFIED**

## Executive finding

No ENT3 agent execution infrastructure exists in the inspected workspace. There is no application
entry point, API, scheduler, job queue, worker, agent factory/registry, model client, tool gateway,
runtime sandbox, result store, or lifecycle telemetry. Consequently, this baseline cannot trace a
real execution from task submission to final result. No execution trace is fabricated.

Host availability of Docker and Ollama does not establish an ENT3 agent runtime. P00-T04 later
confirmed that the host Ollama service responds and has installed model files; `ollama ps` showed
no loaded model at that check time. No ENT3 application calls that service. The Docker executable is
available, but its daemon state was not established. Neither tool is wired to application code or
project configuration. No process-, container-, or externally executed ENT3 agent was found.

The lifecycle and acceptance IDs below are retained from the pre-existing assessment document.
Because the authoritative P00-T02 specification is not present in the workspace or Git history,
their correspondence to the original task is **UNVERIFIED**. The findings still distinguish the
observed current state from proposed controls.

## Verification dimensions

| Dimension | Status | Evidence and meaning |
| --- | --- | --- |
| Documentation completeness | **PASS against provisional criteria** | The document covers R01–R15, runtime classifications, lifecycle/sequence diagrams, interfaces, security boundaries, gaps, reuse, and deferred validation needs. The IDs are not authoritative until the original specification is supplied. |
| Original specification verification | **UNVERIFIED** | The authoritative P00-T02 specification is not available in the ENT3 workspace or reachable Git history. R01–R15 and A01–A10 remain provisional. |
| Existing infrastructure verification | **VERIFIED** | Workspace inspection found no ENT3 task submission, scheduler/queue, worker, agent runtime, provider integration, lifecycle manager, result store, retry manager, telemetry, or runtime security/isolation implementation. |
| Proposed architectural capabilities | **PROPOSED** | Proposed lifecycle and security controls are future requirements only; they are not current infrastructure. |
| Runtime implementation status | **MISSING** | No ENT3 agent execution path exists. External Ollama model files do not create an ENT3 agent/runtime integration. |
| Runtime acceptance verification | **A04 DEFERRED — BLOCKED BY RUNTIME IMPLEMENTATION** | No actual runtime trace can be produced until the prerequisites below are implemented and observed. This proposed A04 status does not change the overall P00-T02 status. |

## Current lifecycle diagram

The diagram represents verified absence of a task-to-agent path. Labels ending in “missing” are not
implemented ENT3 components.

```mermaid
flowchart LR
    Caller[Potential task caller] -. no API route .-> API[Application/API: MISSING]
    API -. no job contract .-> Queue[Scheduler/job queue: MISSING]
    Queue -. no worker .-> Worker[Agent worker: MISSING]
    Worker -. no registry or runtime .-> Agent[Agent identity/execution: MISSING]
    Agent -. no inference/tool interface .-> Backend[Model/tool backend: MISSING]
    Backend -. no validation or persistence .-> Result[Result/evidence: MISSING]
```

There is no current transition, state machine, or termination handler to validate.

## Lifecycle control inventory

R01–R15 are the control IDs used by the existing assessment. They are not verified as original
specification identifiers until the authoritative task specification is available. The coverage
statuses below describe whether this document records evidence for each control; the infrastructure
status separately describes whether ENT3 implements it.

| ID | Expected analysis | Existing ENT3 evidence | Infrastructure status | Documentation status | Remaining gap / corrective action |
| --- | --- | --- | --- | --- | --- |
| **R01 Agent creation** | Establish how agents are instantiated and their lifetime. | No agent class, factory, runtime, or process launcher in the workspace inventory. | **MISSING** | **PASS** — absence documented. | Implement and review an approved agent factory before claiming creation behavior. |
| **R02 Agent identity** | Establish identity binding, credentials, and attribution. | No workload identity, actor binding, or agent credential code found. | **MISSING** | **PASS** — absence documented. | Define workload identity, delegation, scope, expiry, and revocation before agent execution. |
| **R03 Agent registration** | Establish registration, profiles, versions, and configuration. | No agent registry or configuration store found. | **MISSING** | **PASS** — absence documented. | Define an approved registry/version contract before registering agents. |
| **R04 Task assignment** | Establish task ownership and assignment flow. | No API, queue, assignment contract, or task record found. | **MISSING** | **PASS** — absence documented. | Define identity-bound task assignment and scope enforcement. |
| **R05 Task decomposition** | Establish parent/child task planning and bounds. | No planner or subtask graph found. | **MISSING** | **PASS** — absence documented. | Define validated decomposition contracts and per-child scope/budget before use. |
| **R06 Execution scheduling** | Establish scheduler, durable job, worker, lease, and dispatch. | No scheduler, durable queue, dispatcher, or worker found. | **MISSING** | **PASS** — absence documented. | Implement an approved scheduling path with idempotency and recovery before tracing execution. |
| **R07 Tool invocation** | Establish tool discovery, authorization, invocation, and evidence. | No tool registry, authorization gateway, handler, or invocation interface found. | **MISSING** | **PASS** — absence documented. | Mediate all tool calls through an approved authorization and evidence boundary. |
| **R08 Runtime isolation** | Classify process/container/external isolation. | No ENT3 agent process, container, or sandbox. Host Docker CLI is available; daemon state is unverified. | **MISSING** in ENT3; Docker is **AVAILABLE EXTERNAL INFRASTRUCTURE** at CLI level. | **PASS** — distinction documented. | Select and verify a killable isolation boundary before executing untrusted work. |
| **R09 Resource allocation** | Establish per-agent CPU, memory, GPU, process, disk, token, and cost limits. | No agent resource policy or runtime configuration found. | **MISSING** | **PASS** — absence documented. | Define enforceable per-task and per-tenant limits before workload execution. |
| **R10 Timeout handling** | Establish deadlines and hard termination behavior. | No task, model, tool, or runtime deadline found. | **MISSING** | **PASS** — absence documented. | Implement bounded deadlines and test that timeout terminates the actual workload. |
| **R11 Retry handling** | Establish retry classes, attempts, idempotency, and backoff. | No retry policy or attempt record found. | **MISSING** | **PASS** — absence documented. | Define bounded retry/idempotency behavior before queueing work. |
| **R12 Failure recovery** | Establish checkpoint, lease recovery, compensation, and operator path. | No checkpointing, lease, compensation, or recovery mechanism found. | **MISSING** | **PASS** — absence documented. | Define recovery invariants and test worker-loss/failure cases. |
| **R13 Result validation** | Establish output, artifact, policy, and approval validation. | No output schema, validator, artifact store, or approval gate found. | **MISSING** | **PASS** — absence documented. | Define result contracts and validate before persistence or downstream action. |
| **R14 Agent termination** | Establish cancellation, stop, process-kill, and terminal state. | No cancellation signal, stop operation, process kill, or lifecycle state found. | **MISSING** | **PASS** — absence documented. | Implement and test cooperative cancellation plus a hard termination mechanism. |
| **R15 Resource cleanup** | Establish workspace, volume, process, credential, and artifact cleanup. | No execution workspace or cleanup lifecycle found. | **MISSING** | **PASS** — absence documented. | Verify teardown and credential revocation on success, failure, timeout, and cancellation. |

## Execution sequence and trace status

There is no real ENT3 request-to-result sequence to trace. This sequence diagram records where the
required path is absent; the caller/API messages are proposed placeholders, not actual interfaces.

```mermaid
sequenceDiagram
    actor Caller
    participant API as ENT3 API (missing)
    participant Queue as Task queue (missing)
    participant Worker as Agent worker (missing)
    participant Runtime as Isolated runtime (missing)
    participant Store as Result store (missing)
    Caller->>API: Proposed task submission (no current endpoint)
    Note over API,Store: No current ENT3 execution component or stored execution evidence exists
    API-->>Caller: No implemented execution response to trace
```

| Trace element | Verified current evidence |
| --- | --- |
| Task submission endpoint | None. |
| Task record/assignment | None. |
| Queue or scheduler handoff | None. |
| Worker/agent execution | None. |
| Model or tool invocation | None. |
| Result validation/persistence | None. |
| Final result/monitoring/termination | None. |

The pre-existing A04 entry describes an acceptance criterion requiring at least one real execution
path. It remains **PROVISIONAL** because the authoritative specification was not supplied. Its
current proposed status is **DEFERRED — BLOCKED BY RUNTIME IMPLEMENTATION**. This criterion is not
waived: a documented absence finding cannot substitute for an actual trace.

### A04 missing prerequisites

An actual task-submission-to-result trace depends on all of the following ENT3 infrastructure, none
of which is currently implemented:

1. Task submission interface.
2. Task scheduler or durable queue.
3. Execution worker and dispatch mechanism.
4. Agent runtime and identity/assignment binding.
5. Model provider integration.
6. Execution lifecycle management, including state transitions and cancellation/termination.
7. Result persistence and retrieval.
8. Error handling, bounded retries, and recovery management.
9. Correlated execution telemetry and logs.
10. Security, authorization, tenant scope, and runtime isolation controls.

Host Ollama availability and installed model files do not satisfy the model-provider integration
prerequisite because no ENT3 client or orchestration path invokes them.

### Deferred A04 validation evidence

When an approved ENT3 runtime exists, A04 must be verified from one real execution and correlated
runtime evidence. The evidence package must contain:

- Unique task identifier.
- Task submission record.
- Scheduling or dispatch record.
- Worker execution record.
- Agent invocation and bound agent identity/version.
- Model invocation record, including provider/model identity and correlation.
- Tool execution records, where applicable, including authorization decision and result.
- Observed lifecycle state transitions with timestamps.
- Persisted result and retrieval evidence.
- Terminal completion or failure status and error classification, if failed.
- Correlated execution logs across submission, worker, agent, model, tools, and result.
- Security-boundary verification for identity, scope, network/filesystem isolation, and resource
  limits relevant to that execution.
- Resource cleanup and termination evidence, including cleanup failures if any.

The future trace must come from the actual ENT3 runtime, not a diagram, a direct host model CLI call,
a synthetic record, or a simulated execution. A verification gate should reject missing correlation,
unverified isolation, absent terminal state, or unproven cleanup.

## Persistent, ephemeral, and external execution classification

| Execution type | Finding | Classification |
| --- | --- | --- |
| Persistent agent | No continuously running or persistent agent process found. | **MISSING** |
| Ephemeral agent | No per-request or per-task agent lifecycle found. | **MISSING** |
| Process-isolated agent | No agent process launcher or process boundary found. | **MISSING** |
| Container-isolated agent | No container image, runtime policy, or execution configuration found. | **MISSING**; Docker executable itself is **AVAILABLE EXTERNAL INFRASTRUCTURE**. |
| Externally executed agent | No external agent service or integration endpoint configured. | **MISSING** |
| Host model/tool runtime | Ollama responded in the later P00-T04 check; installed host models were listed, but no model was loaded then. Docker CLI is available; Docker daemon state remains unverified. Neither is integrated as an ENT3 agent runtime. | Ollama/model files: **AVAILABLE EXTERNAL INFRASTRUCTURE**; Docker CLI: **AVAILABLE EXTERNAL INFRASTRUCTURE**; agent integration **MISSING**. |

No `Agent` lifecycle (persistent or ephemeral) is currently implemented. This is different from
having external host tools installed.

## Existing runtime interfaces

- **Public task/agent APIs:** none.
- **Internal orchestration/worker interfaces:** none.
- **Agent identity, registration, and assignment interfaces:** none.
- **Model/tool invocation interfaces:** none.
- **Execution, validation, cancellation, and cleanup interfaces:** none.
- **Persistence or event interfaces:** none.

The existing README and project rules are documentation/workspace artifacts, not runtime
interfaces. No agent-related source location exists to cite.

## Security boundaries

### Verified existing

- ENT3 has workspace rules defining its project root and prohibiting work outside that project.
  This constrains development workflow only; it does not secure an application runtime.
- No task payload, model request, tool call, credential, file mount, network connection, or execution
  container is present to inspect.

### Missing runtime boundaries

- Caller authentication and task authorization.
- Agent/workload identity and least-privilege assignment.
- Tenant/project-scoped task, storage, and result access.
- Tool mediation and per-action policy checks.
- Per-task process/container isolation, default-deny network, and filesystem allowlists.
- Scoped secret injection, resource quotas, deadlines, cancellation, and reliable teardown.
- Durable audit, attempt history, result provenance, and tamper-evident lifecycle events.

These are proposed requirements, not verified controls.

## Proposed lifecycle requirements

Any future agent implementation should define these contracts before it executes work:

1. Authenticate the caller and bind immutable actor, tenant, project, task, and correlation identity
   to the queued job and running workload.
2. Register versioned agent profiles and capabilities; assign only the minimum permissions required
   for the task, with expiry and revocation.
3. Validate decomposition output and bound each child task to a parent, scope, budget, deadline, and
   result contract.
4. Schedule work durably with idempotency, lease ownership, bounded retries, and recovery semantics.
5. Route every tool action through an authorization gateway; treat model-generated text as
   untrusted input.
6. Execute untrusted tools/code in an ephemeral, killable sandbox with explicit filesystem and
   network access, non-root identity, quotas, and no ambient host credentials.
7. Validate outputs and side effects before persistence or downstream execution. Preserve model,
   prompt, tool, policy, and artifact provenance without logging secrets.
8. On completion, failure, timeout, or cancellation, stop the workload, revoke scoped credentials,
   remove temporary resources, persist terminal evidence, and surface cleanup failures.

## Reusable components

No application or agent execution component can be reused. The Git repository and architecture
documents are reusable project artifacts only. Docker and Ollama executables are possible external
tools, not adopted runtime components. Selecting them requires separate threat, compatibility,
deployment, and operational review.

## Gaps and unresolved acceptance

- All 15 lifecycle controls are missing as implemented ENT3 runtime behavior.
- No runtime interface exists to validate.
- No live execution path exists to trace; this is the specific unresolved provisional A04
  criterion.
- There are no tests or telemetry to establish lifecycle, isolation, retry, result, or cleanup
  behavior.
- No application code was introduced by this documentation task.

## Requirement and acceptance evidence matrix

This matrix transcribes the A01–A10 criteria from the pre-existing assessment document. It separates
documentation coverage from runtime implementation. Since the original P00-T02 specification is
absent from ENT3 and its reachable Git history, the IDs and wording below are provisional and their
status as authoritative original criteria is **UNVERIFIED**. Against the transcribed wording, an
absence finding can satisfy an investigation deliverable, but it does not make the absent runtime
control exist.

| ID | Provisional expected deliverable / acceptance criterion | Existing evidence in this document and ENT3 | Status against provisional wording | Missing content | Corrective action |
| --- | --- | --- | --- | --- | --- |
| **A01** | Investigate all 15 lifecycle concerns (R01–R15). | Requirement inventory above records source evidence and the missing status for each concern. | **PASS** for analysis | Runtime implementation for every lifecycle area remains absent. | No further baseline edit; implement controls only under a separately approved implementation scope. |
| **A02** | Identify whether execution is persistent, ephemeral, process-isolated, container-isolated, or external. | Execution classification table distinguishes absent ENT3 agents from host Docker/Ollama availability. | **PASS** for classification | No ENT3 runtime can be classified as deployed. | Reassess after an ENT3 runtime exists; do not infer isolation from installed executables. |
| **A03** | Include a current lifecycle diagram. | Current lifecycle diagram marks each absent component and missing transition. | **PASS** | No live state machine exists to diagram. | No further baseline edit; replace/extend with source-traced components when implemented. |
| **A04** | Trace at least one real task-submission-to-result execution path. | No application entry point, API, scheduler, queue, worker, agent, or result store exists in the complete ENT3 inventory. The sequence diagram explicitly labels the path as absent. | **DEFERRED — BLOCKED BY RUNTIME IMPLEMENTATION** (proposed) | All actual runtime evidence listed in “Deferred A04 validation evidence.” | Implement prerequisites under a separate approved task, capture a real correlated execution, and pass the future validation gate. Do not waive A04 or treat host Ollama CLI calls as an ENT3 agent path. |
| **A05** | Include an execution sequence diagram. | Sequence diagram locates the missing components and labels the proposed caller/API as placeholders. | **PASS** for diagram deliverable | No current runtime sequence can be shown; the diagram correctly records its absence. The real-path requirement is tracked separately in A04. | Keep the absence map; add a source-traced sequence only after a real run exists. |
| **A06** | Identify existing runtime interfaces. | Runtime interface section reports none; workspace and README are explicitly not runtime interfaces. | **PASS** | There are no interfaces to inspect. | Re-inventory after approved application work exists. |
| **A07** | Identify security boundaries and lifecycle weaknesses. | Security section distinguishes workspace instructions from missing runtime boundaries; lifecycle table records gaps. | **PASS** | Runtime behavior cannot be validated without runtime components. | Reassess controls and tests after implementation; do not claim current enforcement. |
| **A08** | Identify reusable components. | Reuse section lists only repository/docs and labels Docker/Ollama as external candidates. | **PASS** | No application/agent component exists for reuse. | Select external tools only through a separately approved design decision. |
| **A09** | Preserve existing functionality and avoid speculative production code. | No application code, configuration, dependency, or runtime changes were made. | **PASS** | No current runtime functionality exists to preserve. | Continue documentation-only scope until implementation is separately authorized. |
| **A10** | Verify source locations and report findings. | Existing referenced paths are checked in ENT3; absent runtime locations are described as absent, not linked to invented files. | **PASS** | None for current documentation evidence. | Revalidate paths with future code changes. |

**Overall P00-T02 status: PARTIAL — CONDITIONALLY ACCEPTED**, as approved by the user. Documentation
is complete against provisional R01–R15/A01–A10. Original-spec compliance remains **UNVERIFIED**.
A04 is **DEFERRED — BLOCKED BY RUNTIME IMPLEMENTATION**, not PASS and not waived. Outstanding
obligations DA-001 and DA-002 are tracked in
[`DEFERRED_ACCEPTANCE_REGISTER.md`](DEFERRED_ACCEPTANCE_REGISTER.md). No application implementation
was introduced; adding one is outside this documentation verification scope.

## Conditional next-task guidance

P00-T05 may proceed conditionally only if its approved scope is architecture/design work that
records the runtime prerequisites and does not claim that A04 has passed. Any P00-T05 work that
implements runtime infrastructure or attempts the A04 trace requires explicit authorization and
must satisfy the deferred evidence gate. P00-T05 has not been started.

## Validation record

The working directory and Git root were verified as `/home/user/projects/ent3` on branch `main`.
The complete ENT3 workspace inventory (including hidden and ignored files) and reachable Git
history were searched for the original P00-T02 specification; none was found. The existing
P00-T00/P00-T01 baselines and P00-T04 host evidence were reviewed. P00-T03 and P00-T04 were checked
read-only for consistency and not modified. Referenced ENT3 paths
`.continue/rules/project-context.md`, `README.md`,
`docs/architecture/ai_factory_vnext/00_ENGINEERING_BASELINE.md`,
`docs/architecture/ai_factory_vnext/01_ARCHITECTURE_INVENTORY.md`,
`docs/architecture/ai_factory_vnext/03_SECURITY_BASELINE.md`, and
`docs/architecture/ai_factory_vnext/04_INFERENCE_ARCHITECTURE.md` exist in the workspace. P00-T04
host evidence is used only to distinguish external Ollama/Docker availability from ENT3 integration;
no inference request was sent. This document distinguishes absent components from proposed
requirements. No application code, tests, dependencies, project configuration, or runtime services
were modified or executed.
