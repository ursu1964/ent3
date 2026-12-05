# ENT3 Model Inference and Orchestration Assessment

- Task: `P00-T04` (adapted to ENT3)
- Assessment date: 2026-12-05
- Repository root: `/home/user/projects/ent3`
- Scope: current model inference, orchestration, planning, and secure execution boundaries
- Method: read-only repository inspection followed by creation of this assessment document

## Executive assessment

The current ENT3 repository contains no implemented application, agent, orchestration, planning,
model-serving, or inference components to assess. The workspace contains the README, project rules,
and P00-T00 through P00-T04 architecture documents; Git history contains only the initial repository
commit. No provider adapter, inference endpoint, runtime dependency manifest, or model configuration
was found in ENT3.

**vLLM is not integrated in ENT3.** No ENT3 vLLM package, service, configuration, client, API route,
or deployment was found, and a `vllm` executable was not available on the host. A read-only check
found an Ollama service and installed model files on the host. Those are **AVAILABLE EXTERNAL
INFRASTRUCTURE**, not ENT3 inference integration: no ENT3 provider adapter, endpoint, configuration,
or orchestration path connects to them. At the check time Ollama reported no loaded models. A host
GPU was present, but its utilization cannot be attributed to ENT3 or Ollama. An existing ENT3
inference request path, routing policy, token/cost telemetry, retry behavior, output validation,
batching, or concurrency management cannot be traced.

The integration options below are design alternatives only. No packages were installed, no model
configuration was changed, and no inference implementation was added.

## Repository evidence and current components

| Component | Current finding | Evidence/source location | Reuse assessment |
| --- | --- | --- | --- |
| Application/API | No application entry point or API service found. | No application source files present in inspected workspace. | No implementation to reuse. |
| Agent orchestration | No agents, worker queue, workflow engine, or orchestration service found. | No source files or dependency manifests present. | No implementation to reuse. |
| Planning engine | No planner, task decomposition, or context-selection component found. | No source files present. | No implementation to reuse. |
| Model provider/client | No LLM SDK, HTTP client contract, provider adapter, or model configuration found. | No source files or dependency manifests present. | No implementation to reuse. |
| Local model serving | No model service is configured or integrated by ENT3. A host Ollama service and local model files are available externally. | No runtime/deployment manifests present; read-only host CLI checks in P00-T04. | Host models are candidates for later integration, not reusable ENT3 application components. |
| Persistence/telemetry | No inference persistence, traces, metrics, token accounting, or cost accounting found. | No application or infrastructure source files present. | Not present. |
| Secure execution | No tool gateway, sandbox, container runtime, or task isolation found. | No runtime/deployment manifests present. | Not present. |
| Project conventions | ENT3 project root and workspace restrictions are documented. | `.continue/rules/project-context.md`; `README.md`. | Reuse as development constraints, not as inference functionality. |

The working tree already contained a staged addition of `.continue/rules/project-context.md` before
this assessment. It was preserved. No other project implementation was present in the inspected
file inventory.

## Existing inference sequence

No inference sequence is implemented or verifiable in the current repository. The following
diagram records that evidence boundary; it is not a running flow.

```mermaid
flowchart LR
    Request[Inference request] --> Missing[No ENT3 API or orchestrator found]
    Missing -. no verified connection .-> Provider[No provider or serving backend found]
    Provider -. no verified connection .-> Result[No output validation or persistence found]
```

No model inference request or response was generated during this assessment. Host model inventory and
system telemetry were queried read-only; they are not ENT3 inference telemetry or a benchmark.

## Inference capability inventory

| Area | ENT3 status | Finding / required design decision |
| --- | --- | --- |
| **1. LLM providers** | **Missing** | No provider adapter, SDK dependency, endpoint, or provider selection configuration was found. Define a provider-neutral request/response contract before choosing a serving vendor. |
| **2. Local model execution** | **Missing in ENT3; external models available** | A host Ollama service responded to read-only CLI queries and has the model files listed below; `ollama ps` showed no model loaded at the check time. ENT3 has no provider client or runtime configuration. Decide whether and how to integrate external serving. |
| **3. vLLM integration** | **Missing** | No vLLM integration or host `vllm` executable was found. No installation or configuration change was made. It could be introduced as an independently deployed serving backend behind a stable inference interface. |
| **4. Inference API contracts** | **Missing** | No API or internal contract exists for model identity, messages/context, generation parameters, deadlines, structured output, usage, errors, or correlation. Define these before coupling orchestration to a backend. |
| **5. Model routing** | **Missing** | No model registry, routing policy, task-to-model mapping, fallback, data residency, or classification-aware routing exists. The orchestrator should own policy and route selection; the serving backend should execute the selected model. |
| **6. Prompt construction** | **Missing** | No system/task prompt templates, policy/data separation, versioning, or prompt provenance was found. Assign prompt assembly to a planning/orchestration layer with explicit trust labels and version evidence. |
| **7. Context management** | **Missing** | No context builder, retrieval path, token-budget allocator, or context provenance is present. Context selection belongs with planning; tenant checks and data-access authorization must happen before context is supplied. |
| **8. Token accounting** | **Missing** | No prompt/completion usage capture or token budget enforcement exists. Require per-request usage, model/version, estimated/actual tokens, and attribution to task/tenant. |
| **9. Request batching** | **Missing** | No batch scheduling exists. Dynamic batching may be a serving-backend responsibility when supported; the orchestrator should preserve request-level deadlines, cancellation, and tenant fairness. |
| **10. Concurrency management** | **Missing** | No request queue, semaphore, worker pool, admission control, or backpressure is implemented. Define concurrency quotas and overload responses at both orchestration and serving boundaries. |
| **11. Inference retries** | **Missing** | No retry policy exists. Define retryable failure classes, bounded attempts, jitter, idempotency, deadlines, and provider failover in the orchestration layer; avoid retries for invalid requests or unsafe side effects. |
| **12. Model output validation** | **Missing** | No schema validation, refusal/error handling, safety check, or output provenance is present. Validate structured responses in the orchestrator/planner before they can trigger tool or execution actions. |
| **13. Inference telemetry** | **Missing** | No latency, queue depth, token usage, error, timeout, model/version, or trace telemetry was found. Capture request-level metrics without logging prompts, secrets, or sensitive outputs by default. |
| **14. Model execution cost** | **Missing** | No provider pricing metadata, cost estimation, budget, or attribution exists. Keep policy and cost decisions in the orchestrator; obtain usage and model identifiers from the backend. |
| **15. GPU and memory utilization** | **Missing in ENT3; external host snapshot available** | No ENT3 GPU deployment, resource telemetry, scheduling policy, or memory budget exists. A point-in-time host query reported an NVIDIA RTX A4500 Laptop GPU with 16,384 MiB total, 5,766 MiB used, and 42% utilization; process attribution is unknown. Ollama reported no loaded model. This is not an ENT3 capacity measurement. |

### Read-only external Ollama inventory

`ollama list` reported these installed host model files. Their presence does not mean ENT3 uses them.

| Installed host model tag | Reported size |
| --- | ---: |
| `gpt-oss:20b` | 13 GB |
| `gpt-oss-safeguard:latest` | 13 GB |
| `bhavingajjar/deepseek-v2-16b-laravel-coder:latest` | 8.9 GB |
| `qwen3:1.7b` | 1.4 GB |
| `deepseek-r1:8b` | 5.2 GB |
| `deepseek-r1:14b` | 9.0 GB |
| `qwen3-14b-8k:latest` | 9.3 GB |
| `nomic-embed-text:latest` | 274 MB |
| `qwen2.5-coder:14b` | 9.0 GB |
| `qwen3:14b` | 9.3 GB |
| `local-fast-coder:latest` | 4.7 GB |
| `deepseek-codex:14b` | 9.0 GB |
| `qwen3.6:27b` | 17 GB |
| `gemma3:12b` | 8.1 GB |

This inventory is a host snapshot on 2026-12-05, not a deployment manifest or persistent guarantee.
The `ollama ps` check returned no loaded models. The GPU query was a single system-level sample;
its usage may belong to unrelated processes and must not be used as ENT3 throughput or capacity
evidence.

## Integration boundaries and responsibility split

| Responsibility | Owning layer | Boundary and expected contract |
| --- | --- | --- |
| Model weights, model loading/unloading, GPU scheduling, batching, KV cache, inference kernels, serving health, GPU/memory telemetry | **Model-serving backend** | Accept normalized inference requests and return output, model/version, usage, timing, and bounded error metadata. Expose a health/readiness contract. Do not own ENT3 task authorization or planning policy. |
| Task lifecycle, identity/tenant scope, model selection, deadlines, admission/backpressure, retry/fallback, cost budgets, correlation, inference telemetry | **ENT3 orchestrator** | Call provider-neutral inference interface; bind each request to authorized task context and enforce policy before/after model calls. |
| Task decomposition, objective interpretation, prompt/template assembly, context selection, plan/output schemas, uncertainty and confidence representation | **Planning engine** | Supply a bounded plan and explicit data provenance to the orchestrator. Never grant permissions based solely on model-generated text. |
| Credential mediation, network egress, tool authorization, filesystem boundaries, code/tool process isolation, resource limits, cancellation, cleanup, execution evidence | **Secure execution runtime** | Receive only approved, scoped actions. Keep secrets outside prompts and generated code. Enforce independent policy and hard termination controls. |

The model-serving backend should not make authorization decisions for ENT3. The planner should not
invoke privileged tools directly. The orchestrator should not treat natural-language output as an
authorized action. The secure runtime should validate each execution request against an explicit
contract and enforce containment independently of model behavior.

## Integration options without installation

The following options can be evaluated before implementation; none is currently present.

1. **OpenAI-compatible serving endpoint:** Run vLLM as a separate service and connect through a
   provider adapter using a stable HTTP contract. This keeps model lifecycle and GPU operations out
   of the ENT3 application process. Confirm API feature compatibility, auth, streaming, structured
   output, cancellation, usage reporting, and model/version identity before selection.
2. **Provider-neutral inference gateway:** Place an internal gateway between orchestration and one
   or more backends. It can centralize endpoint credentials, routing, admission control, budgets,
   telemetry, and failover. It also adds a critical policy and availability dependency that must
   fail closed for protected operations.
3. **Direct provider adapter:** Integrate a backend directly behind an ENT3-owned interface. This is
   simpler for a single backend but increases application coupling and leaves routing, quota, and
   provider credential controls in the application deployment.
4. **Local development backend:** A local serving option can support development, but it should use
   explicit profiles and non-production credentials. It must not silently become the production
   fallback or bypass tenant, network, and output controls.

Selection criteria should include model licensing and residency, API compatibility, GPU capacity,
startup and warmup time, throughput/latency targets, concurrency behavior, cancellation semantics,
usage reporting, authentication, observability, upgrade policy, and operational ownership. No
dependency or runtime installation is justified until these requirements and the deployment target
are agreed.

## Performance and reliability considerations

- **Latency:** Measure queue wait, context assembly, provider connection, time to first token,
  generation, validation, and downstream execution separately. Use end-to-end deadlines, not only
  client socket timeouts.
- **Throughput:** Bound concurrent requests and use backend batching where it improves throughput
  without violating request deadlines or tenant fairness. Apply admission control before queues
  grow without bound.
- **GPU/memory:** Capacity planning must account for model weights, context length, concurrent KV
  cache, batch size, quantization, and warm replicas. Monitor allocator pressure and out-of-memory
  events at the serving layer; do not infer utilization from request counts.
- **Retries:** Retry only transient transport/overload failures, with bounded attempts, exponential
  backoff and jitter, and a shared absolute deadline. Ensure retries do not duplicate downstream
  actions and that provider failover preserves data classification and residency constraints.
- **Context and tokens:** Enforce input/output budgets before provider dispatch. Capture actual
  usage where available and label estimates separately. Avoid retaining raw prompts as telemetry.
- **Cost:** Attribute model/version and usage to tenant, project, task, and workflow. Apply hard
  budgets and escalation policy in orchestration, independent of provider billing dashboards.
- **Output quality and safety:** Validate response schema, size, allowed references, and plan
  constraints. Treat model output as untrusted input to any tool or code execution boundary.
- **Failure handling:** Define behavior for provider outage, GPU exhaustion, malformed output,
  timeout, cancellation, and telemetry failure. Do not silently downgrade to a less constrained
  model or runtime.

## Potential reuse

No existing ENT3 inference or orchestration implementation can be reused because none is present in
the inspected workspace. The usable starting points are the existing Git repository, README,
workspace rules, and architecture documents. Host Ollama and its installed models are external
candidates for a future integration decision, not ENT3 components. No required source component is
assumed to exist outside the workspace.

## Identified gaps and recommended sequence

1. Establish inference use cases, data classifications, tenant boundaries, latency/SLA targets,
   cost limits, deployment environment, and model governance requirements.
2. Define provider-neutral request/response/error/usage contracts, including streaming and
   cancellation semantics.
3. Define orchestrator ownership for identity, routing, budgets, retry/deadline policy, telemetry,
   and provider failover.
4. Specify planner input/output schemas, prompt provenance, context selection, and validation rules.
5. Specify secure runtime controls before allowing model output to invoke tools or execute code.
6. Compare serving options, including vLLM, against capacity, compatibility, security, and
   operational criteria. Do not install or configure a backend until a decision is recorded.
7. Implement one narrow inference path with fake-provider tests first, then a controlled serving
   integration with bounded credentials and observability.

## Validation and limitations

The repository file inventory was checked from `/home/user/projects/ent3` and compared with the
P00-T00 through P00-T03 baselines. No application code, dependency manifest, ENT3 model configuration,
or test infrastructure was present. Read-only host checks found 14 Ollama model files, no loaded
Ollama model, no `vllm` executable, and one GPU utilization snapshot. This document is a baseline of
repository and host evidence, not a deployment assessment or inference benchmark. No dependencies
were installed, model configuration changed, inference request sent, tests run, or project code
executed.
