# ENT3 Architecture Inventory

- Task: `P00-T01` (adapted to ENT3)
- Inventory date: 2026-12-05
- Repository root: `/home/user/projects/ent3`
- Evidence basis: complete non-Git workspace inventory, Git status/history, and P00-T00 baseline
- Classification vocabulary: **VERIFIED EXISTING**, **AVAILABLE EXTERNAL INFRASTRUCTURE**,
  **PROPOSED**, **MISSING**, **NOT APPLICABLE**, **UNVERIFIED**

## Executive finding

ENT3 is a greenfield repository with documentation and workspace conventions only. No application
entry point, service, API, agent, asynchronous worker, model integration, database, persistence
abstraction, observability stack, or runtime security boundary is implemented. No component-level
dependencies, interfaces, or application state ownership can therefore be verified.

Host command lookup found `docker` and `ollama` executables, but no repository deployment or model
configuration uses them. These are **AVAILABLE EXTERNAL INFRASTRUCTURE** at the executable level;
whether a daemon/service or model is running/installed is **UNVERIFIED** here and does not constitute
an ENT3 integration.

## Verified workspace components

| Component | Responsibility | Source location | Dependencies | Public interfaces | State ownership | Security boundary | Maturity | Potential reuse |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ENT3 Git repository | Versioning and collaboration boundary for project files. | Repository root `/home/user/projects/ent3`; Git metadata is internal to the workspace. | Local Git executable; configured `origin` remote. | Git CLI and remote repository. | Commit history, index, and worktree. Only one initial commit exists; project rules are staged and docs are untracked. | Git credentials/remote trust are external; no application identity or authorization boundary exists. | **VERIFIED EXISTING**, minimal repository. | Project and documentation home. |
| Project README | Identifies the project. | `README.md` | None. | Markdown file. | File in Git worktree. | No runtime boundary. | **VERIFIED EXISTING**, minimal. | Starting point for project-level documentation. |
| Workspace rules | Constrain project root, paths, and development actions. These are assistant/editor instructions, not application controls. | `.continue/rules/project-context.md` | Editor/agent rule loading. | Workspace rule file. | Staged Git index addition and worktree file. | Instructional boundary only; it does not authenticate or constrain deployed software. | **VERIFIED EXISTING**, uncommitted. | Continue as project workflow guidance. |
| Architecture documentation | Records the engineering baseline and inference assessment. | `docs/architecture/ai_factory_vnext/00_ENGINEERING_BASELINE.md`, `docs/architecture/ai_factory_vnext/04_INFERENCE_ARCHITECTURE.md` | Markdown rendering only. | Markdown documents. | Files in worktree; not committed. | No runtime boundary. | **VERIFIED EXISTING**, baseline documentation. | Requirements and design record; findings must be revised when implementation appears. |
| Host Docker executable | Provides a local container CLI if a daemon/runtime is configured. | No ENT3 source/configuration location. | Host installation and Docker daemon. | Local command-line interface. | Host-managed state, outside ENT3 repository. | **AVAILABLE EXTERNAL INFRASTRUCTURE**; daemon exposure, permissions, and configuration **UNVERIFIED**. | Executable availability only. | Candidate runtime tooling after security and deployment decisions. |
| Host Ollama executable | Provides a local model CLI if a service/models are configured. | No ENT3 source/configuration location. | Host installation and Ollama service/model store. | Local command-line interface. | Host-managed model/service state, outside ENT3 repository. | **AVAILABLE EXTERNAL INFRASTRUCTURE**; service/model state and network exposure **UNVERIFIED** pending P00-T04 read-only check. | Executable availability only. | Candidate development or inference backend, subject to explicit approval and isolation. |

No other files or components were present in the complete workspace inventory at this task boundary.

## Application and infrastructure inventory

For each expected architecture area, the table states the verified state and the future discovery
or implementation requirement. A source location is given only when an existing file exists.

| Component area | Responsibility (target) | Source location | Dependencies | Public/internal interfaces | State ownership | Security boundary | Maturity and classification | Potential reuse |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Application entry point | Start the ENT3 application and compose runtime services. | None present. | None declared. | No entry point. | None. | None. | **MISSING**. | None. |
| API services | Expose authenticated public and internal application contracts. | None present. | None declared. | No HTTP, RPC, or command API. | None. | No request authentication or authorization implementation. | **MISSING**. | None. |
| Domain/application modules | Define business behavior, orchestration use cases, and domain contracts. | None present. | None declared. | No module or service interfaces. | None. | No domain-level permission enforcement. | **MISSING**. | None. |
| Agent identity and registry | Identify/version agents, permissions, configuration, and ownership. | None present. | None declared. | No registry or identity contract. | None. | No agent identity boundary. | **MISSING**. | None. |
| Agent orchestration | Execute agent tasks under a lifecycle and policy. | None present. | None declared. | No orchestrator or runtime interface. | None. | No agent isolation or execution authorization. | **MISSING**. | None. |
| Task planning/decomposition | Turn objectives into scoped, validated task plans. | None present. | None declared. | No planning API or plan schema. | None. | No untrusted-input or plan-approval boundary. | **MISSING**. | None. |
| Asynchronous processing | Queue, schedule, lease, retry, and recover background work. | None present. | No queue/database/broker dependency declared. | No job contract or worker API. | None. | No workload identity, lease, or tenant boundary. | **MISSING**. | None. |
| Model inference | Route requests to local or remote model providers and validate outputs. | None present. | No provider or serving dependency declared. | No inference contract. | No request or usage state. | No model credential, data, or response boundary. | **MISSING**. | None. |
| Persistence | Store application, workflow, task, and audit state. | None present. | No database, migrations, or ORM declared. | No persistence abstraction. | None. | No tenant-qualified storage or backup control. | **MISSING**. | None. |
| Events/messaging | Publish events and support reliable asynchronous communication. | None present. | No event broker declared. | No event schema or messaging API. | None. | No message identity, authorization, or retention boundary. | **MISSING**. | None. |
| Observability | Record traces, metrics, logs, health, and security evidence. | None present. | No telemetry dependency declared. | No telemetry API or dashboard. | None. | No verified redaction, tenant isolation, or access control. | **MISSING**. | None. |
| Security enforcement | Authenticate identities; authorize tenants, agents, tools, and tasks; enforce policy. | No runtime source present. Workspace instructions: `.continue/rules/project-context.md`. | No identity provider, policy engine, secret manager, or KMS dependency declared. | No security API or policy interface. | No decision/audit state. | Workspace instructions do not protect runtime resources. | Application security **MISSING**; workspace rule **VERIFIED EXISTING**. | Reuse the project boundary rule as workflow guidance only. |
| Secure execution runtime | Isolate tool/code execution, resources, network, secrets, and cleanup. | None present. | Host Docker is available but not configured by ENT3. | No runtime contract. | No execution records or cleanup state. | No sandbox or workload boundary. | **MISSING**; Docker executable is **AVAILABLE EXTERNAL INFRASTRUCTURE** only. | Docker may be evaluated later, not treated as adopted. |
| Deployment/configuration | Define reproducible service composition, environments, and rollout. | None present. | No container or deployment manifests. | No deployment interface. | No environment configuration. | No runtime hardening or secret injection policy. | **MISSING**. | None. |
| Test/validation infrastructure | Validate functionality, quality, security, and release readiness. | None present. | No test framework or CI dependencies declared. | No project test or validation commands. | No results/evidence store. | No test-data or pipeline controls. | **MISSING**. | Host tools may be considered after a dependency decision. |

## Existing component diagram

```mermaid
flowchart LR
    Dev[Developer / workspace user] --> Git[ENT3 Git repository]
    Git --> Readme[README]
    Git --> Rules[Workspace rules]
    Git --> Docs[Architecture documents]
    HostDocker[Host Docker executable] -. not configured by ENT3 .-> Git
    HostOllama[Host Ollama executable] -. not configured by ENT3 .-> Git
    Git -. no application runtime .-> Missing[No API, agents, planner, inference, persistence, or workers]
```

Dashed lines denote host tools observed independently of the ENT3 repository. They are not
application dependencies or verified running services.

## Dependency diagram

```mermaid
flowchart TD
    Repo[ENT3 repository]
    Docs[README, workspace rule, architecture docs]
    Repo --> Docs
    App[Application/API] -. missing .-> Repo
    Agent[Agent orchestrator] -. missing .-> App
    Planner[Planning engine] -. missing .-> Agent
    Inference[Model-serving interface] -. missing .-> Agent
    Store[Persistence and messaging] -. missing .-> App
    Security[Identity, policy, sandbox] -. missing .-> App
    Telemetry[Observability] -. missing .-> App
```

This diagram represents missing future components; it is not an implemented dependency graph.

## Public and internal API assessment

- **Public APIs:** none found.
- **Internal service APIs:** none found.
- **Agent/model/tool interfaces:** none found.
- **Persistence/event contracts:** none found.
- **External services:** host Docker and Ollama executables were found by command lookup, but no
  endpoint, service health, model inventory, authentication, or ENT3 integration is established by
  this architecture inventory.

## Target architecture requirements and reuse limits

The original target capabilities remain architectural requirements, not current ENT3 functionality:

1. Establish explicit ownership for durable jobs, agent identity, task planning, model routing, and
   tool/code execution before implementation.
2. Define tenant-scoped API and persistence contracts, identity and authorization interfaces, and
   tamper-evident audit requirements before exposing services.
3. Keep model-serving lifecycle and hardware management behind a provider-neutral inference
   boundary; keep policy and task lifecycle in the ENT3 orchestrator.
4. Require isolated execution, bounded resources, explicit network/filesystem permissions, scoped
   secrets, deadlines, cancellation, and verified cleanup for tools and generated code.
5. Add test, static-analysis, dependency, secret-scanning, and security-validation procedures as
   approved project infrastructure before claiming production readiness.

Current reusable assets are the Git repository, README, workspace rules, and the two architecture
documents. No application component is available for direct reuse. Host Docker/Ollama are candidate
external tools only; adoption requires separate compatibility, security, and deployment review.

## Uncertainties

- Whether Docker or Ollama daemons are running, which models are installed, and what host ports or
  network policies they use is not established by this architecture inventory.
- GitHub account/repository protections and CI settings are not visible in this local checkout.
- No production environment, service identity, secret provider, tenant boundary, or operational
  ownership has been supplied.
- The current minimal tree may be an intentional bootstrap state or an incomplete checkout; no
  additional source is present in the workspace evidence.

## Validation record

The pre-task working directory and Git root were verified as `/home/user/projects/ent3`. The
complete non-Git inventory was checked; only existing files cited above are listed as source paths.
No code, tests, dependencies, configuration, or runtime services were modified or executed.
