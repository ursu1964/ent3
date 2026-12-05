# ENT3 Security and Isolation Baseline

- Task: `P00-T03` (adapted to ENT3)
- Assessment date: 2026-12-05
- Repository root: `/home/user/projects/ent3`
- Assessment type: preliminary threat model and read-only workspace security review
- Classification vocabulary: **VERIFIED EXISTING**, **AVAILABLE EXTERNAL INFRASTRUCTURE**,
  **PROPOSED**, **MISSING**, **NOT APPLICABLE**, **UNVERIFIED**
- Secret handling: no credentials or secret values are included

## Executive assessment

ENT3 is a greenfield repository with no application, API, agent, model, persistence, deployment, or
runtime security implementation. The only verified security-related control is the workspace rule
that confines development to the ENT3 repository. That rule is not an application authentication,
authorization, tenant-isolation, or sandbox control.

The host provides `gitleaks` and `docker` executables, but no ENT3 scan configuration, scan report,
deployment, or container policy exists. Gitleaks was not run. No prior scan/remediation result is
present in the ENT3 workspace; therefore, there is no evidence to mark a secret finding resolved or
to claim that ENT3 is secret-free.

All security controls needed by a future agentic system are requirements, not present-day ENT3
capabilities. This assessment does not certify external infrastructure or any production
environment.

## Evidence scope and status meanings

The complete ENT3 workspace inventory and local Git state were inspected. Repository evidence is
limited to `README.md`, `.continue/rules/project-context.md`, and the P00-T00 through P00-T04
architecture documents. No application source, deployment configuration, dependency manifest,
secret file, scan artifact, or test suite exists.

- **VERIFIED EXISTING** — directly evidenced in ENT3 files/configuration.
- **AVAILABLE EXTERNAL INFRASTRUCTURE** — host tool executable observed, without verified ENT3
  integration or service state.
- **PROPOSED** — recommended control for a future implementation.
- **MISSING** — required behavior/component has no implementation in ENT3.
- **NOT APPLICABLE** — no corresponding runtime exists yet; control becomes applicable before that
  capability is enabled.
- **UNVERIFIED** — evidence is insufficient to establish the state.

## Security control assessment

| Area | ENT3 status | Verified evidence and limitations |
| --- | --- | --- |
| **1. Authentication** | **MISSING** for application runtime; **PROPOSED** before API exposure | No API or identity provider integration exists. Workspace access and Git remote configuration are not application authentication. |
| **2. Authorization** | **MISSING**; **PROPOSED** | No role, capability, policy decision, or resource authorization code exists. |
| **3. Tenant isolation** | **MISSING**; **PROPOSED** | No tenant model, scoped storage, repository boundary, or database policy exists. There is no database in the workspace. |
| **4. Agent permissions** | **NOT APPLICABLE** to current runtime; **MISSING** as a capability | No agents, workloads, assignments, identities, or permission manifests exist. Least-privilege agent authority must be designed before agents are enabled. |
| **5. Tool permissions** | **NOT APPLICABLE** to current runtime; **MISSING** as a capability | No tool registry, gateway, handler, or invocation path exists. No tool action can be authorized or audited by ENT3 today. |
| **6. Sandbox isolation** | **MISSING**; host Docker is **AVAILABLE EXTERNAL INFRASTRUCTURE** only | No ENT3 container image, runtime policy, or sandbox integration exists. Docker daemon presence/configuration and containment are **UNVERIFIED**. |
| **7. Network restrictions** | **MISSING**; external runtime policy **UNVERIFIED** | No ENT3 service or workload network policy exists. No default-deny egress or destination allowlist is configured in the repository. |
| **8. Filesystem restrictions** | **MISSING** for runtime; workspace boundary **VERIFIED EXISTING** as an instruction only | The project rule identifies ENT3 as the authoritative workspace and prohibits outside-project changes. It does not enforce runtime filesystem isolation. No container mounts or file-access policy exist. |
| **9. Secrets handling** | **MISSING** for application; external tool **AVAILABLE EXTERNAL INFRASTRUCTURE**; scan state **UNVERIFIED** | No secret provider, credential injection, redaction layer, `.env` configuration, or application code is present. `gitleaks` is available on the host but no ENT3 scan was run and no Gitleaks result/remediation evidence exists. |
| **10. Resource limits** | **MISSING**; **PROPOSED** before workloads | No process, container, memory, CPU, GPU, disk, token, or cost limits are configured for ENT3 workloads. |
| **11. Audit logging** | **MISSING**; **PROPOSED** | No application audit events, decision records, security log policy, or tamper-evident store exists. Git history is not a runtime audit log. |
| **12. Security policy enforcement** | **MISSING** for runtime; workspace constraint **VERIFIED EXISTING** | The workspace rule directs development behavior. No policy engine or enforcement point for application requests, models, tools, or execution exists. |
| **13. Untrusted input processing** | **NOT APPLICABLE** to current runtime; **MISSING** as a capability | No request, repository ingestion, retrieval, model, or tool input path exists. Future inputs require schemas, size limits, provenance, scope checks, and safe parsing. |
| **14. Prompt injection boundaries** | **NOT APPLICABLE** to current runtime; **MISSING** as a capability | No model or prompt construction exists. Future prompt separation must not substitute for external authorization and action validation. |
| **15. Supply-chain controls** | **MISSING** for project; host scanner tools **AVAILABLE EXTERNAL INFRASTRUCTURE** | No dependency manifest, lockfile, image, build pipeline, SBOM, signature, provenance record, or vulnerability result exists. No dependency or image audit can currently be tied to ENT3. |

No control is rated effective for an ENT3 application runtime because no application runtime exists.
No control is rated configurable because there is no ENT3 service configuration to configure.

## Gitleaks and secret-scan evidence

The local executable check found `gitleaks` available. The ENT3 repository contains no Gitleaks
configuration, baseline, SARIF/report artifact, CI scan workflow, finding register, remediation
record, or documented result. No scan was run during this task. The custom repository secret-scan
command expected by earlier architecture assumptions is also absent: ENT3 has no Makefile, scan
script, or dependency manifest.

This establishes **no available ENT3 remediation evidence**, not that a prior finding is resolved or
that no secret is present in any external system or Git history unavailable in the local repository.
The only commit in the current Git history is the initial README commit; the staged project rules and
untracked documentation are not committed. Do not copy secret material into a finding report. If a
future scan identifies a value, record the rule, file and line, owner, rotation/revocation evidence,
and disposition with the matched value redacted.

## Preliminary threat model

### Assets

**Current verified assets:** the ENT3 repository, Git index/worktree, README, workspace rules, and
architecture documents.

**Future protected assets:** tenant/project data, source repositories, agent identity and authority,
model/provider credentials, prompts and context, task plans, tool inputs/outputs, generated code,
execution workspaces, audit evidence, and availability of model and application services.

### Trust boundaries

```mermaid
flowchart LR
    User[Workspace user] -->|Git/editor access| Repo[ENT3 repository]
    Repo --> Rules[Workspace rules]
    Repo --> Docs[Architecture documents]
    Repo -. no runtime boundary implemented .-> API[Future API and identity boundary]
    API -. proposed .-> Orch[Future orchestrator and policy boundary]
    Orch -. proposed .-> Model[Future model-serving boundary]
    Orch -. proposed .-> Sandbox[Future isolated tool/code runtime]
    Sandbox -. proposed .-> Data[Future tenant-scoped data and artifacts]
```

Only the user-to-repository development boundary is evidenced. The other boundaries are proposed
and do not currently exist.

### Threat actors

- A person or process with unauthorized access to the repository or Git remote.
- A future unauthenticated or low-privilege API caller attempting unauthorized access or execution.
- A malicious tenant user seeking cross-tenant information or side effects.
- A prompt-injection author placing hostile instructions in user content, documents, retrieved
  context, repository files, or tool output.
- A compromised or malicious model, agent, tool, dependency, image, CI action, host, or operator.
- An insider attempting to misuse credentials or alter approvals and audit evidence.

These are threat-model subjects for the future system, not evidence that these attack surfaces
currently exist in ENT3.

### Attack surfaces and abuse scenarios

| Scenario | Current exposure | Required mitigation before the capability exists |
| --- | --- | --- |
| Unauthorized task submission or result access | No application endpoint exists. | Authenticate caller and authorize each operation against tenant, project, resource, and action. |
| Cross-tenant data access | No tenant data store exists. | Bind tenant context to identity, job, model context, persistence, artifacts, and telemetry; enforce at every access boundary. |
| Prompt injection leads to tool execution | No model/tool execution exists. | Treat prompt/context as untrusted; enforce tool and execution permissions outside the model; validate each action. |
| Malicious tool/code accesses host or network | No tool/code runtime exists. Host Docker CLI availability alone is not protection. | Use ephemeral isolated workers, default-deny egress, explicit mounts, scoped credentials, quotas, hard deadlines, and verified cleanup. |
| Secret appears in prompt, logs, or generated output | No application secret flow exists; no scan evidence exists. | Use a secret manager and short-lived scoped references; redact logs; block secret transfer to prompts and artifacts; scan code and history. |
| Compromised dependency/image | No project dependencies or images exist. | Pin and verify dependencies/images; record SBOM and provenance; scan vulnerabilities; require signed artifacts and expiring exceptions. |
| Audit event altered or omitted | No application audit system exists. | Emit attributable security decisions and lifecycle events; externally anchor/sign high-value evidence and restrict retention access. |
| Resource exhaustion or runaway agent | No agent/model workload exists. | Apply per-tenant and per-task quotas, queue admission, deadlines, cancellation, and killable runtime isolation. |

### Existing mitigations and residual risk

- **Existing:** workspace instructions name ENT3 as the authoritative project root and forbid
  changes outside it. This reduces project-path confusion during development but is not a deployed
  security control.
- **Available externally:** `gitleaks` and Docker executables are present on the host. Their
  configuration, authority, daemon/service state, and results are not established by ENT3 files.
- **Residual risk:** all application-level controls remain to be designed and implemented. No
  production threat exposure can be quantified from this empty application workspace.

## Risk register

Priority reflects what must be resolved before enabling the corresponding capability; it is not a
claim of active exploitation in the current documentation-only repository.

| ID | Priority | Risk | Evidence/status | Required future disposition |
| --- | --- | --- | --- | --- |
| ENT3-SEC-01 | **Critical before API exposure** | No authentication or authorization boundary exists. | No application/API source or identity configuration; **MISSING**. | Require authenticated, scoped policy decisions and negative authorization tests before exposing APIs. |
| ENT3-SEC-02 | **Critical before multi-tenant data** | No tenant isolation model or storage boundary exists. | No tenant model or database; **MISSING**. | Design tenant identity and enforce isolation in APIs, jobs, persistence, artifacts, and telemetry before storing tenant data. |
| ENT3-SEC-03 | **Critical before agents/tools** | No agent identity, permission model, tool mediation, or sandbox exists. | No agents, tools, or runtime; **MISSING**. | Require least-privilege identities, mediated actions, ephemeral isolation, bounded resources, and verified cleanup. |
| ENT3-SEC-04 | **High before secrets are used** | No approved secret lifecycle or ENT3 scan evidence exists. | No secret provider; Gitleaks is only a host executable; scan/remediation **UNVERIFIED**. | Select secret manager, implement scoped issuance/revocation, and establish redacted secret-scan evidence before introducing credentials. |
| ENT3-SEC-05 | **High before model integration** | No prompt-injection boundary or model-output validation exists. | No model/prompt path; **NOT APPLICABLE** now and **MISSING** for future capability. | Keep authorization outside the model; validate context provenance, output schema, actions, and data egress. |
| ENT3-SEC-06 | **High before dependency/image release** | No dependency, image, SBOM, provenance, signature, or vulnerability controls exist. | No manifests, images, CI, or scan evidence; **MISSING**. | Adopt a supply-chain gate before adding release artifacts and dependencies. |
| ENT3-SEC-07 | **High before production operations** | No audit, incident, monitoring, or recovery evidence exists. | No observability or audit implementation; **MISSING**. | Define tamper-evident decisions, security event coverage, alerts, retention, recovery, and ownership. |
| ENT3-SEC-08 | **Moderate before workload execution** | No resource, network, filesystem, timeout, or cancellation policy exists. | No workloads/deployment config; **MISSING**. | Set hard limits and test termination/cleanup before executing model tools or generated code. |

## Proposed isolation requirements for an adaptive security engine

These requirements are **PROPOSED**; none is implemented in ENT3.

1. **Identity-bound decisions:** Bind authenticated actor/workload identity, tenant, project, task,
   environment, and policy version to each request, job, model call, tool call, and execution.
2. **Default deny:** Deny actions if identity, tenant context, policy, or required security services
   are absent or unavailable. No prompt instruction or audit-only record is a substitute.
3. **Adaptive risk controls:** Reassess policy when data classification, tool, model, tenant,
   environment, or task scope changes. Tighten permissions, require approval, pause, or terminate;
   never silently reduce baseline controls.
4. **Ephemeral execution:** Use per-task killable isolation with non-root identity, read-only base,
   explicit writable workspace, no ambient host mounts or Docker socket, disabled-by-default
   network, CPU/memory/PID/disk limits, hard timeout, and verifiable teardown.
5. **Tool mediation:** Route every tool action through one authorization gateway with strict
   schemas, scope/path/command restrictions, side-effect declarations, output controls, and
   invocation evidence.
6. **Tenant-scoped data:** Revalidate tenant and resource scope at every API, queue, repository,
   model-context, storage, artifact, and telemetry boundary.
7. **Secret isolation:** Keep raw credentials outside prompts, model context, logs, artifacts, and
   generated code. Issue short-lived scoped references only to the boundary that needs them; record
   issuance and revocation without recording values.
8. **Supply-chain admission:** Require pinned and verified dependencies/images, SBOM, provenance,
   signature checks, vulnerability policy, and expiring exception records.
9. **Tamper-evident evidence:** Capture allow/deny decisions, policy version, actor/tenant/task,
   model/tool versions, lifecycle, cleanup outcome, and incident transitions; protect high-value
   records from unilateral rewrite.
10. **Fail-safe recovery:** Define bounded retries, cancellation, revocation, recovery, and operator
    intervention; test that timeout and cleanup failures cannot leave active workloads or access.

## Validation and limitations

The workspace path and Git root were verified as `/home/user/projects/ent3`. Existing ENT3 files
were reviewed without accessing another project. No Gitleaks scan, tests, network probes, container
commands, secret reads, dependency installation, policy change, or application execution was
performed. No credential value is reproduced. All runtime control claims are limited to the
workspace evidence described above.
