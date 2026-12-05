# ENT3 Architecture Decision Register

- Task: `P00-T06`
- Project: `ENT3`
- Architectural direction status: **APPROVED — CONDITIONAL ACCEPTANCE**
- Technology status: **PREFERRED — INDIVIDUAL SELECTION GATES REQUIRED**
- Approval source: ENT3 P00-T06 Conditional Architecture Approval

These records distinguish approved architectural principles from preferred technologies and
implementation evidence. They do not assert that infrastructure is installed or runtime behavior is
verified. P01-T01 is authorized; P01-T02 through P01-T10 require their applicable gates and separate
authorization.

## ADR-001 — Use logical boundaries without one service per layer

- **Status:** **APPROVED architectural direction**.
- **Context:** ENT3 has no application source modules. Seven logical capabilities do not imply seven
  deployable services; each service adds deployment, network, observability, security, and on-call
  overhead.
- **Decision:** Begin with a modular-monolith API/application and explicit internal contracts,
  paired with the approved dedicated Python worker process for durable task execution. A separately
  running worker remains compatible with the modular-monolith architecture and does not imply one
  microservice per logical layer. Keep per-task
  untrusted tool/code execution behind a separate isolated sandbox boundary. Keep model serving
  behind a provider interface; its deployment placement remains a separate choice.
- **Alternatives:** One microservice per logical layer; one undifferentiated application.
- **Consequences:** Lower initial operational complexity while preserving module ownership. Requires
  dependency rules and tests to prevent cross-module coupling. Split deployables only with measured
  scaling, security, or availability evidence.

## ADR-002 — SF3 component reuse remains unverified

- **Status:** **APPROVED — comparison DEFERRED (DA-003)**.
- **Context:** P00-T06 requests comparison with existing SF3 capabilities, while ENT3 project rules
  prohibit accessing SF3. No SF3 source inventory or approved compatibility evidence is available in
  ENT3.
- **Decision:** Make no SF3 reuse, extension, incompatibility, schema, or migration claim. Treat
  existing SF3 capabilities as **UNVERIFIED**. Defer comparison under DA-003. Independent ENT3
  implementation may proceed; SF3 reuse, migration, and compatibility work requires an explicitly
  authorized component/interface inventory and security/data mapping.
- **Alternatives:** Guess from legacy names or patterns; inspect SF3 despite the restriction; proceed
  as though SF3 has no capabilities.
- **Consequences:** ENT3 can be implemented independently against verified ENT3 requirements.
  Compatibility-sensitive tasks remain gated until authorized evidence is supplied. This decision
  does not claim SF3 components are absent.

## ADR-003 — Select one primary persistence boundary before adding graph storage

- **Status:** **APPROVED architectural direction; product/data validation gate remains**.
- **Context:** ENT3 has no database, event store, or persistence module. P00-T05 concludes there is
  no existing project database to reuse.
- **Decision:** Select one approved primary application store for task/result state and, if its
  consistency/query requirements fit, append-oriented event and causal-edge records. Do not add a
  separate graph database solely because relationships form a graph.
- **Alternatives:** Specialized graph database from day one; filesystem/Git as runtime history;
  multiple databases for each logical layer.
- **Consequences:** A relational store can represent nodes/edges and reduce operational components.
  Query complexity, write volume, retention, recovery, and access-control needs must be validated;
  revisit only with measured evidence.

## ADR-004 — Start dispatch with durable state/outbox; add a broker by need

- **Status:** **APPROVED architectural direction; reliability/load validation gate remains**.
- **Context:** No queue, broker, scheduler, or worker exists. Durable dispatch is required for
  recoverable task execution, but a separate broker is an additional service and failure domain.
- **Decision:** Use PostgreSQL transactional outbox plus a dedicated Python worker as the preferred
  initial dispatch shape, subject to compatibility, reliability, and workload validation gates.
  Adopt a separate broker only if approved throughput, fan-out, availability, or isolation
  requirements exceed that design's limits.
- **Alternatives:** In-memory queue; external broker immediately; synchronous execution only.
- **Consequences:** Outbox polling keeps initial infrastructure smaller but shares load with the
  primary database. Idempotency, lease recovery, backpressure, and dead-letter handling are required.
  No queue product is selected.

## ADR-005 — Make lifecycle events causal and privacy-aware

- **Status:** **APPROVED architectural direction**.
- **Context:** No current log/event schema has task, causation, trace, outcome, resource, or security
  decision evidence.
- **Decision:** Define versioned event envelopes with event/observed time, event/task/attempt IDs,
  correlation and causation links, source/component version, transitions/outcomes, resource
  measurements, policy-decision references, and retention classification. Keep sensitive payloads
  out of default telemetry. Store causal edges in the approved persistence layer or indexed related
  records.
- **Alternatives:** Unstructured free-text logs only; build a dedicated graph store before measuring
  queries; use timestamps as a substitute for causal IDs.
- **Consequences:** Enables reconstructable executions and adaptive-control inputs if data is
  complete and authorized. Requires schema evolution, redaction, retention, access audit, and
  delivery consistency.

## ADR-006 — Keep orchestration policy separate from model serving

- **Status:** **APPROVED architectural direction; provider selection gate remains**.
- **Context:** No ENT3 model provider or inference path exists; host Ollama is external and not
  integrated.
- **Decision:** Define a provider-neutral inference contract. Keep task identity, tenant policy,
  model selection, budget, retry, and task lifecycle in ENT3 orchestration. Keep weights, inference
  kernels, and serving health in the selected backend.
- **Alternatives:** Couple application code directly to a specific provider; let the model backend
  authorize tasks or tools; treat host CLI availability as integration.
- **Consequences:** Allows backend replacement and separates policy, but requires adapter testing,
  provider capability mapping, data residency review, and explicit cost/latency decisions.

## ADR-007 — Isolate tools and generated code independently of model behavior

- **Status:** **APPROVED architectural direction; implementation/security gate remains**.
- **Context:** No tool gateway, sandbox, workload identity, or cleanup control exists. A host Docker
  executable is not an ENT3 security boundary.
- **Decision:** Require per-task killable isolation, least privilege, explicit filesystem/network
  access, resource limits, scoped secrets, hard deadlines, policy checks, and verified cleanup before
  enabling tool/code execution. P01 must establish centralized policy enforcement, human
  authorization, revocation, audit, and basic task-effect verification. Use risk tiers L0–L4 as
  approved in P00-R02; L4 is denied and classification does not grant authority. Consequential
  actions require explicit human authorization until the action class has approved policy, evidence,
  limits, and revocation. Keep authorization outside the model. Adaptive security may only tighten,
  pause, require approval, revoke access, or terminate; it may not expand privilege or weaken
  mandatory baseline controls.
- **Alternatives:** Run tools in the API process; rely on prompts or post-hoc audit; assume the
  available container CLI is already safe.
- **Consequences:** Higher implementation and runtime cost, but constrains blast radius. No tool
  execution is permitted until all controls and tests pass.

## ADR-008 — Treat migration as greenfield until authorized source evidence exists

- **Status:** **APPROVED architectural direction; SF3 comparison DEFERRED under DA-003**.
- **Context:** ENT3 has no verified application schema or runtime data. SF3 cannot be accessed under
  the current project rules.
- **Decision:** Version ENT3 schema changes with reversible migrations and explicit rollback. Do not
  plan an SF3 data/code migration from assumptions. If migration is later authorized, first obtain
  a source inventory, ownership/classification mapping, reconciliation method, dry run, and cutover/
  rollback plan.
- **Alternatives:** Copy presumed schema or service boundaries; ignore data migration risk.
- **Consequences:** ENT3 can evolve independently now while cross-project migration remains a
  separate gated decision.

## ADR-009 — Use the preferred Python/PostgreSQL stack subject to validation gates

- **Status:** **PREFERRED technology direction; individual selections not yet accepted**.
- **Context:** The ENT3 repository has no application dependencies or runtime. The user supplied a
  preferred stack for evaluation, while product, workload, security, and operational requirements
  are assigned to P01-T01.
- **Decision:** Evaluate Python 3.12, FastAPI, Pydantic, PostgreSQL, SQLAlchemy 2.x, Alembic,
  Psycopg 3, PostgreSQL transactional outbox, a dedicated Python worker, HTTPX, Ollama for initial
  development inference, vLLM as a future provider, an OpenID Connect-compatible identity adapter,
  centralized authorization, rootless container isolation subject to security validation,
  OpenTelemetry, Prometheus, Grafana, Structlog, Pytest, Ruff, mypy, uv, Docker Compose, and GitHub
  Actions as preferred candidates. Record an explicit validation and acceptance result for each
  selection before implementation depends on it.
- **Alternatives:** Other compatible frameworks, relational stores, dispatch systems, providers,
  sandbox technologies, telemetry stacks, and quality tools may be selected if evidence shows the
  preferred candidate does not satisfy requirements.
- **Consequences:** The preferred stack is not installed, configured, or proven compatible in ENT3.
  No identity provider, secrets manager, production sandbox, or production hosting platform is
  selected. Compatibility, security, operational burden, and lifecycle support remain selection
  gates.

## Approval record

ADR-001 through ADR-008 are approved as architectural directions by the ENT3 P00-T06 Conditional
Architecture Approval. ADR-002 comparison is DEFERRED under DA-003. ADR-009 records preferred
technologies for evaluation, not final product selection. P01-T01 is authorized as the first
requirements and design task. P01-T02 through P01-T10 remain gated and unauthorized. Approval does
not establish implementation or test evidence.
