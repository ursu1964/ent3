# ENT3 Observability and Event Infrastructure Baseline

- Task: `P00-T05`
- Assessment date: 2026-12-05
- Repository root: `/home/user/projects/ent3`
- Branch: `main`
- Specification source: user-provided P00-T05 task specification
- Assessment type: read-only architecture and workspace evidence review
- Classification: **VERIFIED EXISTING**, **MISSING**, **PROPOSED**, **UNVERIFIED**

## Executive assessment

ENT3 has no application runtime or configured observability and event infrastructure in the
workspace. No application logging, metrics, tracing, event emission or storage, message queue,
database, incident schema, runtime dependency graph, correlation identifier contract, execution
history, retention policy, runtime data access policy, or monitoring dashboard was found.

**The current architecture cannot support a temporal event graph without adopting persistence
infrastructure.** ENT3 has no existing database or event store to reuse. A future primary application
database could hold normalized event records and causal links without adding a separate graph
database, if that database is selected and approved for the application. This is a design option,
not an existing capability.

No telemetry components were implemented, no services were configured, and no execution evidence
was fabricated. Host-level telemetry mentioned in P00-T04 is not attributable to an ENT3 execution
and is not reusable as application observability.

## Scope, evidence, and deferred acceptance dependencies

The P00-T05 specification was supplied in the task request and is preserved at
[`docs/specifications/ai_factory_vnext/P00-T05.md`](../../specifications/ai_factory_vnext/P00-T05.md).
The assessment uses the ENT3 workspace and these existing architecture documents as evidence:

- `docs/architecture/ai_factory_vnext/00_ENGINEERING_BASELINE.md`
- `docs/architecture/ai_factory_vnext/01_ARCHITECTURE_INVENTORY.md`
- `docs/architecture/ai_factory_vnext/02_AGENT_EXECUTION_BASELINE.md`
- `docs/architecture/ai_factory_vnext/03_SECURITY_BASELINE.md`
- `docs/architecture/ai_factory_vnext/04_INFERENCE_ARCHITECTURE.md`
- `docs/architecture/ai_factory_vnext/DEFERRED_ACCEPTANCE_REGISTER.md`

P00-T03 and P00-T04 are left unchanged and are treated as PASS per the user's direction. This is a
read-only consistency check, not a re-execution or re-acceptance of those tasks.

P00-T05's architecture assessment does not require successful completion of P00-T02 A04: there is
no existing execution path to inspect, and the absence of one can be assessed from repository
evidence. This task neither closes nor waives the deferred obligations in
`DEFERRED_ACCEPTANCE_REGISTER.md`:

- **DA-001** remains **OPEN** until the original P00-T02 specification is recovered and reconciled.
- **DA-002 / A04** remains **DEFERRED** until an actual ENT3 runtime execution is captured and passes
  its evidence gate.

The proposed event fields and future architecture below do not constitute an A04 execution trace.

## Current event flow

The current state has no ENT3 task or telemetry producers and no event path. Missing labels are not
implemented components.

```mermaid
flowchart LR
    Caller[Potential task caller]
    API[Task submission API: MISSING]
    Runtime[Orchestrator, worker and agent runtime: MISSING]
    Provider[Model and tool integrations: MISSING]
    Emitter[Structured event and telemetry emitters: MISSING]
    Queue[Message queue or event bus: MISSING]
    Store[Event/database persistence: MISSING]
    Views[Historical queries, dashboards and incident views: MISSING]

    Caller -. no task endpoint .-> API
    API -. no runtime handoff .-> Runtime
    Runtime -. no integrations .-> Provider
    Runtime -. no event emission .-> Emitter
    Provider -. no invocation records .-> Emitter
    Emitter -. no event transport .-> Queue
    Queue -. no configured persistence .-> Store
    Store -. no historical query path .-> Views
```

This is an absence map, not a running flow or a record of an execution.

## Telemetry and event infrastructure gap matrix

“Missing” means no corresponding ENT3 implementation or configuration is present in the inspected
workspace. It does not assert that no external service exists; external infrastructure not
connected to ENT3 is **UNVERIFIED**.

| ID | Investigated area | Existing ENT3 evidence | Status | Missing capability / impact |
| --- | --- | --- | --- | --- |
| OBS-01 | Logging | No application, worker, or structured logging configuration. P00-T03 likewise finds no application audit-event system. | **MISSING** | No attributable execution logs, event schema, redaction policy, or durable log access path. |
| OBS-02 | Metrics | No application metrics library, endpoint, collector, or configured exporter. | **MISSING** | No request, queue, model, tool, outcome, latency, or resource measurements. |
| OBS-03 | Distributed tracing | No tracing SDK, propagation contract, collector, or trace backend. | **MISSING** | No spans joining submission, dispatch, worker, agent, model, tools, and result. |
| OBS-04 | Event emission | No event producer, lifecycle event contract, or domain event handler. | **MISSING** | No reliable record of state changes, security decisions, resource changes, or outcomes. |
| OBS-05 | Event storage | No event store, append-only log, event table, or artifact/event persistence interface. | **MISSING** | No durable history or queryable event graph source. |
| OBS-06 | Message queues | No queue, broker, event bus, consumer, or delivery configuration. | **MISSING** | No asynchronous dispatch, delivery metadata, consumer acknowledgement, or retry history. |
| OBS-07 | Database infrastructure | No database, migrations, connection configuration, or data access layer. | **MISSING** | No existing project database can host event records or causal edges. External databases are **UNVERIFIED** and not integrated. |
| OBS-08 | Incident representation | No incident model, alert schema, incident workflow, or incident record store. | **MISSING** | No link from an incident to affected tasks, events, policy decisions, owners, or resolution. |
| OBS-09 | Dependency tracking | No application dependency manifest, service dependency inventory, runtime dependency graph, or component ownership record. Git history only tracks source changes, not runtime causality. | **MISSING** | No event links to dependency versions, provider/model/tool versions, or downstream components. |
| OBS-10 | Correlation identifiers | No task, workflow, request, trace, message, or correlation ID contract. | **MISSING** | Events cannot be joined reliably across components or attempts. |
| OBS-11 | Execution timestamps | No runtime event timestamps or clock/ordering contract. Git commit timestamps are source-control metadata, not execution time. | **MISSING** | No reliable event time, observed time, ordering, or duration measurements. |
| OBS-12 | Historical execution records | No task history, attempt ledger, execution store, or result history. | **MISSING** | No reconstruction of prior runs, state transitions, failures, retries, or outcomes. |
| OBS-13 | Retention policies | No telemetry or event retention, deletion, archival, or legal-hold policy. | **MISSING** | Storage lifetime, privacy obligations, and historical query horizon are undefined. |
| OBS-14 | Data access controls | No runtime identity, tenant model, event-store authorization, or telemetry access policy. Workspace rules are development instructions only. | **MISSING** | No enforced tenant/project scoping, least-privilege queries, or audit of telemetry reads. |
| OBS-15 | Monitoring dashboards | No dashboard definitions, alert rules, monitoring service configuration, or operational ownership. | **MISSING** in ENT3; external dashboards **UNVERIFIED** | No operational view of service health, execution states, incidents, resource use, or trends. |

## Missing evidence needed for temporal causal intelligence

### Event identity and causality

There is no event envelope or relationship contract. A future record should distinguish at least:

- `event_id`, `event_type`, `schema_version`, `source_component`, and event producer version.
- `event_time` (when the action occurred) and `observed_at` (when the event was recorded), both in
  UTC; a sequence or monotonic duration source where strict ordering is needed.
- `tenant_id`, `project_id`, `workflow_id`, `task_id`, `parent_task_id`, and `attempt_id` where
  applicable.
- `correlation_id`, `causation_id`, `trace_id`, `span_id`, and `message_id` with documented
  propagation rules.
- Explicit relationships for parent/child tasks, dispatch/worker assignment, retry/supersession,
  agent-to-model call, agent-to-tool call, state transition, and result production.

Without stable identifiers and causal edges, matching records by approximate timestamps would not
provide reliable causal reconstruction.

### Outcome and error evidence

No execution outcome or terminal-state schema exists. A future event set must record the state
transition (`from_state`, `to_state`), terminal status (success, failure, cancellation, timeout, or
other defined result), error class and retryability when applicable, retry/attempt number, and
result or artifact reference with integrity metadata. It must distinguish an absent result from a
failed persistence operation.

### Resource measurements

No per-task or per-component resource telemetry exists. A future measurement should identify the
resource, value, unit, measurement interval, source, and task/attempt association. Relevant
measurements may include CPU time, memory peak, GPU allocation/use, process count, disk/network I/O,
queue wait, model tokens, provider usage, and cost. Host snapshots without task attribution are not
execution evidence.

### Security decision evidence

No runtime policy decision or audit event is available. Future security events should include the
actor/workload identity, tenant/project/task scope, action and target, allow/deny/approval result,
policy identifier and version, decision reason code, applicable approval reference, and timestamp.
Record references and outcomes without copying secrets, raw credentials, or sensitive payloads into
telemetry. Event reads also need authorization and access auditing.

## Persistence architecture assessment

### Existing architecture

No persistence architecture exists in ENT3: there is no database, event store, message broker, or
storage interface. Consequently, the current architecture **cannot** support a durable temporal
event graph, with or without a specialized graph database. This finding is limited to ENT3 evidence;
it does not assert the absence of unrelated external services.

Git is not a suitable runtime event store. Commits represent source changes, not task state, runtime
causality, operational measurements, or security decisions. The P00-T04 host GPU sample and Ollama
inventory are point-in-time host observations without task correlation, and cannot supply missing
execution history.

### Proposed future persistence shape — not implemented

If a primary application database is selected in a future approved architecture, it could also hold
the temporal event graph without adding a separate graph database:

1. Append event envelopes with immutable IDs, event/observed times, actor and tenant scope, and
   schema version.
2. Store causal edges (for example `caused_by`, `parent_of`, `dispatched_as`, `retried_as`, and
   `produced`) as indexed identifiers, either on events or in a related edge table.
3. Index queries by tenant, task, attempt, correlation/trace ID, event time, and event type; enforce
   tenant and role authorization at the query boundary.
4. Define retention, archival, deletion, integrity, backup, and access-audit behavior before
   collecting production telemetry.
5. Derive dashboard and incident views from the same authorized event history, with summary metrics
   separated from sensitive payloads.

A relational store can represent the graph through event and edge records; a graph-specific database
is not an architectural prerequisite. However, ENT3 currently has no primary database to reuse. Any
future database or event persistence choice is a new architectural dependency and requires its own
approval. No database or telemetry component is proposed as already available.

## Event flow recommendation — future state

The following is a proposed design boundary, not a depiction of current infrastructure:

```mermaid
flowchart LR
    API[Task API] --> Orch[Orchestrator and lifecycle]
    Orch --> Worker[Worker and agent runtime]
    Worker --> Provider[Model and authorized tools]
    API -. emits .-> Envelope[Validated event envelope]
    Orch -. emits .-> Envelope
    Worker -. emits .-> Envelope
    Provider -. invocation and outcome events .-> Envelope
    Envelope --> Bus[Optional transport or durable outbox]
    Bus --> Store[Approved primary database: event and causal-edge records]
    Store --> Query[Authorized temporal queries]
    Query --> Views[Operational dashboards and incident views]
```

An event outbox or equivalent delivery mechanism would be needed if event capture must remain
consistent with transactional task/result writes. This is a future design consideration, not an
existing queue or persistence feature.

## Reuse recommendations

| Existing asset | Reuse recommendation | Limitation |
| --- | --- | --- |
| P00-T02 lifecycle inventory and deferred A04 evidence list | Use as candidate lifecycle event categories and future trace acceptance inputs. | Provisional with respect to the unavailable original P00-T02 specification; not actual runtime events. |
| P00-T03 security baseline | Use proposed identity, tenant isolation, tool mediation, redaction, audit, and isolation requirements when designing telemetry access and security events. | It describes requirements; it does not implement enforcement or audit storage. |
| P00-T04 inference responsibility split | Use model/provider, usage, and execution boundary concepts when defining event producers and ownership. | No inference adapter, telemetry, or model integration exists in ENT3. |
| Existing Git repository and architecture documents | Keep architecture decisions, schema proposals, and reviews versioned here. | Git is not execution history, event persistence, monitoring, or an operational dashboard. |
| Host Ollama/GPU observations in P00-T04 | Retain only as explicitly external, point-in-time host context where useful. | Not correlated to ENT3 tasks and not reusable as runtime telemetry or causal evidence. |

No existing runtime telemetry, queue, database, incident system, or dashboard is available for
component reuse. Prefer a single approved primary persistence layer with indexed causal relations if
that meets future workload, retention, access-control, and query requirements; do not introduce a
specialized graph database solely because the data is graph-shaped.

## P00-T05 requirement-by-requirement acceptance matrix

The assessment coverage column verifies that each supplied investigation area was examined and
documented. The ENT3 capability column is a separate finding; **MISSING** infrastructure does not
mean that the assessment item was skipped or that the infrastructure exists.

| Req. | Supplied P00-T05 requirement | Assessment evidence | Assessment coverage | Current ENT3 capability |
| --- | --- | --- | --- | --- |
| 1 | Logging | Gap matrix OBS-01; logging and audit evidence findings. | **COMPLETE** | **MISSING** |
| 2 | Metrics | Gap matrix OBS-02; resource measurement findings. | **COMPLETE** | **MISSING** |
| 3 | Distributed tracing | Gap matrix OBS-03; correlation and propagation gaps. | **COMPLETE** | **MISSING** |
| 4 | Event emission | Gap matrix OBS-04; current and proposed event flows. | **COMPLETE** | **MISSING** |
| 5 | Event storage | Gap matrix OBS-05; persistence architecture assessment. | **COMPLETE** | **MISSING** |
| 6 | Message queues | Gap matrix OBS-06; current and proposed event flows. | **COMPLETE** | **MISSING** |
| 7 | Database infrastructure | Gap matrix OBS-07; explicit no-database reuse determination. | **COMPLETE** | **MISSING** in ENT3; external state **UNVERIFIED** |
| 8 | Incident representation | Gap matrix OBS-08; proposed incident linkage to event history. | **COMPLETE** | **MISSING** |
| 9 | Dependency tracking | Gap matrix OBS-09; dependency/version relationships required for causal records. | **COMPLETE** | **MISSING** |
| 10 | Correlation identifiers | Gap matrix OBS-10; proposed event and trace identifiers. | **COMPLETE** | **MISSING** |
| 11 | Execution timestamps | Gap matrix OBS-11; proposed event/observed times and ordering. | **COMPLETE** | **MISSING** |
| 12 | Historical execution records | Gap matrix OBS-12; event persistence and historical query findings. | **COMPLETE** | **MISSING** |
| 13 | Retention policies | Gap matrix OBS-13; proposed retention, archival, and deletion requirements. | **COMPLETE** | **MISSING** |
| 14 | Data access controls | Gap matrix OBS-14; tenant scoping, authorization, and read-audit requirements. | **COMPLETE** | **MISSING** |
| 15 | Existing monitoring dashboards | Gap matrix OBS-15; existing versus external dashboard status distinguished. | **COMPLETE** | **MISSING** in ENT3; external state **UNVERIFIED** |

### Required deliverables and explicit missing evidence

| Supplied deliverable/check | Evidence in this assessment | Coverage |
| --- | --- | --- |
| Event flow diagram | Current absence map and separately labeled proposed future flow. | **COMPLETE** |
| Persistence architecture | Existing state and proposed persistence shape are explicitly separated. | **COMPLETE** |
| Telemetry gap matrix | OBS-01 through OBS-15 map one-to-one to the supplied investigation list. | **COMPLETE** |
| Reuse recommendations | Reuse table distinguishes existing documents from absent runtime components. | **COMPLETE** |
| Missing event fields | Event identity and causality section. | **COMPLETE** |
| Missing correlation relationships | Causal IDs and explicit parent, dispatch, retry, invocation, transition, and result links. | **COMPLETE** |
| Missing execution outcome data | Outcome and error evidence section. | **COMPLETE** |
| Missing resource measurements | Resource measurements section. | **COMPLETE** |
| Missing security decision evidence | Security decision evidence section. | **COMPLETE** |

## Summary and status

- Current ENT3 logging, metrics, tracing, event emission/storage, queue, database, incident model,
  runtime dependency tracking, correlation IDs, execution timestamps/history, retention, telemetry
  access control, and dashboards: **MISSING** in the inspected project architecture.
- External monitoring or database services not integrated into ENT3: **UNVERIFIED**.
- Current ability to support a temporal causal event graph without adding persistence infrastructure:
  **NO**; there is no existing database or event store to reuse.
- Future use of a selected primary database for event and edge records: **PROPOSED**, not implemented.
- P00-T02 DA-001: remains **OPEN**. P00-T02 DA-002/A04: remains **DEFERRED** and is not satisfied
  by this architecture assessment.
- P00-T05 documentation acceptance against the supplied specification: **PASS**. This status
  applies to the assessment deliverable only; it does not mark missing or unverified infrastructure
  as present.
- No telemetry component was implemented. The acceptance pass created the P00-T05 specification
  copy and assessment only; P00-T03 and P00-T04 remain unchanged. No commit or push was performed.

## Validation record

Working directory and Git root were verified as `/home/user/projects/ent3`, on branch `main`.
The supplied P00-T05 specification was preserved at
`docs/specifications/ai_factory_vnext/P00-T05.md`. Existing P00-T00 through P00-T04 baselines and the
deferred acceptance register were inspected read-only. Their statements about absent application,
observability, persistence, queue, database, security, and inference infrastructure are consistent
with this assessment. Every referenced ENT3 document path exists in the workspace. The supplied
task specification contains no conflicting project path; no other project was accessed. The
working tree had an existing staged modification to `.continue/rules/project-context.md` before this
task; it was preserved. No application code, telemetry, runtime service, database, dependency, or
configuration was added.
