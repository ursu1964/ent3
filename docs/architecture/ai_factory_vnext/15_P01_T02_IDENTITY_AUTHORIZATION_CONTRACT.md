# P01-T02 — Identity, Authorization and Policy Contract

- Project: ENT3
- Task: P01-T02 — Identity, Authorization and Policy Contracts
- Status: **PARTIAL — DESIGN ACCEPTED; CORE CONTRACT IMPLEMENTATION COMPLETE; INTEGRATION ACCEPTANCE PENDING**
- Repository root: `/home/user/projects/ent3`
- Branch: `main`
- Source specification: [`P01-T02.md`](../../specifications/ai_factory_vnext/P01-T02.md)
- Authorization record: [`P01-T02_AUTHORIZATION_RECORD.md`](../../specifications/ai_factory_vnext/P01-T02_AUTHORIZATION_RECORD.md)
- Evidence date: 2026-12-05

## 1. Purpose and evidence boundary

This document defines the approved ENT3 identity, authorization, approval, risk-policy and audit
contracts required before protected task or data access. Core typed contracts and an in-process
default-deny evaluator are implemented under `src/ent3/security/`; unit and schema contract tests
are under `tests/`. ENT3 still has no verified identity provider, authentication API, persistent
policy or approval service, secrets manager, authorization database, enforcement middleware or
authoritative audit store. Test doubles and local test results do not establish those integrations.

The contract implements approved owner decisions T01-D01 through T01-D06 and T01-D09, while
respecting T01-D07, T01-D08, T01-D10 and T01-D11 gates. T01-D12 remains pending. It preserves DR-06
L0–L4 and does not change any approved P00 architecture decisions.

## 2. Identity contract

### 2.1 Principal types and identifiers

| Principal | Identity meaning | Authority boundary |
|---|---|---|
| Human | An authenticated person acting directly, requesting a task, reviewing evidence or approving an action. | Human identity does not automatically grant approval authority; the policy must authorize the specific approver for the specific scope. |
| Workload | An authenticated ENT3 API, worker or other registered service acting for a bounded system purpose. | Workload authority is limited to the service identity and task delegation explicitly granted by policy. It cannot inherit a human's unbounded permissions. |

Every principal identifier is issuer-qualified: `(issuer, subject, principal_type)`. The internal
principal reference is stable and opaque. Do not use display name, email address, model output,
tenant/project strings or risk tier as an identity or permission proof. Human and workload
credentials, token audiences and authorization rules are distinct. A worker may act only on a
persisted task within its assigned execution authority; it does not inherit the submitter's token.

### 2.2 OIDC-compatible adapter requirements

The adapter contract is protocol-neutral behind an OIDC-compatible boundary; no concrete identity
provider is selected. Before treating a credential as an authenticated principal, a future
implementation must:

1. Validate the token signature against a trusted issuer key set and a locally approved algorithm
   allowlist; reject unsigned, unsupported or algorithm-confused tokens.
2. Match `iss` against an explicit issuer allowlist and `aud` against the intended ENT3 API or
   workload audience. Do not accept a token merely because its signature is valid.
3. Validate `exp`, `nbf` and other required temporal claims with a documented clock-skew policy;
   reject expired and not-yet-valid credentials.
4. Validate token type and required claims for the principal type. Human and workload claims are not
   interchangeable.
5. Support key rotation and issuer metadata changes without accepting untrusted key sources;
   record which issuer/key version validated the identity when available.
6. Resolve revocation/disablement according to the future provider contract. A local token's
   unexpired `exp` does not override a known revoked or disabled identity.
7. Map identity claims to an opaque principal record. Claims identify attributes; centralized policy
   decides authority.

Concrete issuer, algorithm list, key-refresh intervals, workload credential mechanism, clock-skew
value and provider revocation interface remain implementation decisions subject to compatibility and
security review. The design must not assume a particular OIDC vendor.

### 2.3 Context required for protected operations

An authorization request must include:

- `principal_id`, `principal_type`, issuer and validated credential state;
- explicit `tenant_id` and `project_id` (single-tenant initial deployment does not permit implicit
  or omitted scope);
- `action`, `resource_type`, `resource_id` and operation parameters needed for policy evaluation;
- `task_id` and `attempt_id` where associated with execution;
- requested data classification and provider/tool identity where relevant;
- risk tier, policy version/context, approval reference and delegation context where applicable;
- correlation/causation/trace identifiers where available.

Missing or mismatched tenant/project scope is denied. A task's scope is fixed at accepted submission;
model output, child plans and workload identity cannot widen it.

## 3. Authorization contract

### 3.1 Central default-deny decision

All protected operations pass through the centralized policy interface. The deterministic outcomes
are:

| Outcome | Meaning |
|---|---|
| `ALLOW` | The exact principal, tenant/project, action, resource and context are authorized under the current policy and current limits. |
| `DENY` | The operation is prohibited, out of scope, unauthenticated, stale, revoked, malformed or unsupported. |
| `REQUIRE_HUMAN_APPROVAL` | The action class is policy-eligible but requires an authorized human approval before a fresh execution-boundary check. |

There is no implicit allow, permissive fallback or “unknown means allowed” behavior. Policy service
failure, timeout, invalid response, unavailable policy version, missing required context or audit
failure for an action requiring audit results in denial or safe cancellation.

### 3.2 Action and resource vocabulary

The following are proposed contract actions; exact API names and resource schemas are implementation
details to validate at T04:

| Action class | Resource examples | Initial posture |
|---|---|---|
| `task.submit` | Task type, tenant, project, declared data class | Permit only the approved read-only MVP classes after authentication and policy approval. |
| `task.read`, `task.cancel` | Own task, status, result reference | Require principal, tenant/project and task ownership/scope checks. Cancellation is a control action; it cannot broaden execution. |
| `data.read` | Approved project/source records | Require source ACL, tenant/project scope and data-class policy. Read-only does not mean public. |
| `inference.invoke` | Local Ollama endpoint and exact model identifier | Restricted development only; synthetic or explicitly approved non-sensitive data; provider/model allowlist; external providers denied. |
| `approval.request`, `approval.decide`, `approval.revoke` | Specific task/action approval record | Requester may request; only a policy-authorized human approver may decide/revoke within assigned scope. Exact approver mapping must be configured by a future authorized implementation. |
| `tool.execute` | Tool identity, operation, inputs and isolation profile | Deny untrusted execution until T08 isolation is independently validated. Any permitted read-only connector still requires explicit resource authorization. |
| `state.change` | Target object and requested effect | Deny initially. Enable only after a separately approved action-class policy and effect-verification contract. |
| `admin.policy.change` | Policy version and affected scope | Deny except for separately authorized administrators; every change must be versioned and audited. No admin role is inferred here. |

Unknown action/resource pairs are denied. Exact task types, source systems, policy roles and object
schemas remain subject to T04/T07 and implementation gates.

### 3.3 Decision record and denial reasons

Each decision produces an auditable record with a unique, non-reused `authorization_decision_id` and:

- principal ID/type and issuer reference (never raw token);
- tenant/project, action, resource and task/attempt scope;
- outcome and stable denial/reason code;
- policy ID/version and evaluation timestamp;
- risk tier, applicable limit references and data classification;
- approval ID/status/expiry when applicable;
- revalidation result and enforcement point;
- correlation, causation and trace IDs where available.

Suggested reason-code families include `IDENTITY_MISSING`, `TOKEN_INVALID`, `TOKEN_EXPIRED`,
`ISSUER_DENIED`, `AUDIENCE_MISMATCH`, `PRINCIPAL_REVOKED`, `SCOPE_MISSING`, `TENANT_MISMATCH`,
`PROJECT_MISMATCH`, `ACTION_UNKNOWN`, `RESOURCE_DENIED`, `POLICY_DENY`, `POLICY_UNAVAILABLE`,
`APPROVAL_REQUIRED`, `APPROVAL_EXPIRED`, `APPROVAL_REVOKED`, `APPROVAL_REPLAYED`, `POLICY_CHANGED`,
`DATA_CLASS_DENIED`, `PROVIDER_DENIED`, `TOOL_ISOLATION_REQUIRED`, `STATE_CHANGE_DISABLED`,
`RISK_L4_PROHIBITED`, `LIMIT_EXCEEDED`, and `AUDIT_UNAVAILABLE`. Implementations may refine names
without losing stable, reviewable meaning.

### 3.4 Enforcement and revalidation points

Authentication and authorization are required at task submission, task/result/source access, and
before every model/provider request that can receive protected data. For consequential actions, the
execution worker must revalidate immediately before dispatch/execution: principal/workload status,
tenant/project and task scope, current policy/version, action/resource, budgets, approval scope/expiry,
and revocation status. If policy changed after approval, the old approval is invalid; require a new
decision and approval. Any unavailable or stale evidence fails closed.

Cancellation or revocation before dispatch prevents execution. If received during execution, stop at
the earliest safe boundary, deny subsequent actions, revoke scoped credentials where applicable,
perform cleanup, and record the actual terminal outcome. Do not report a cancellation as completed
until the runtime can verify the stop and cleanup; that is future implementation evidence.

## 4. Human approval lifecycle

### 4.1 Lifecycle states

`REQUESTED → APPROVED → CONSUMED` is the successful path. Alternatives are `REJECTED`, `CANCELLED`,
`EXPIRED` or `REVOKED`. A terminal approval state cannot be reopened; a new request gets a new ID.

1. The policy evaluator identifies an action that may be considered for approval and returns
   `REQUIRE_HUMAN_APPROVAL`; it does not execute the action.
2. The approval request binds a unique approval ID to requester, authorized approver scope, tenant,
   project, task/attempt, exact action class, resource, bounded parameters/limits, policy version,
   request time and expiry.
3. A human with explicit policy authority reviews the request and its evidence. The requester or
   workload cannot impersonate the approver; no approver role is inferred from identity attributes.
4. Approval or rejection is authenticated, attributed, timestamped and audited. Rejection or
   cancellation denies the action. Expiry/revocation also denies it.
5. Before execution, consume the approval against that exact action instance and revalidate current
   identity, policy, scope, limits and revocation. A changed policy version invalidates the approval
   and requires reevaluation.
6. By default, approval is single-action-instance and non-replayable. Repeating an action requires a
   new approval unless a separately approved bounded batch contract explicitly says otherwise.

Approval is not a bearer credential and cannot be copied to another task, project, tenant, action or
resource. A policy decision remains necessary after approval. L4 cannot be approved.

### 4.2 Approval evidence

Record approval ID/state, requester principal, approver principal, tenant/project, task/attempt,
action/resource, scope/limits, policy version, approval/rejection/revocation timestamps, expiry,
rationale reference where required, consumption/replay result, and correlated decision/event IDs.
Do not store raw authentication tokens or unnecessary prompt/source payloads. Retention period remains
subject to T01-D07 and must be approved before durable production audit implementation.

## 5. Risk and policy decision matrix

| Tier | Approved meaning | Initial policy posture | Human approval / conditions |
|---|---|---|---|
| **L0** | Read-only analysis within existing authorization. | The only initial task posture. Still require identity, tenant/project, data-source and provider checks. | Approval only where the specific data/action policy requires it; L0 does not imply access to all data. |
| **L1** | Reversible, low-impact operations. | Disabled for initial MVP because T01-D05 approves read-only tasks only. | Explicit human approval until that action class has separately approved policy, evidence, limits and revocation. |
| **L2** | Application/configuration changes. | Disabled; no state-changing tasks initially. | Same requirement, plus approved effect-verification contract and action-class authorization. |
| **L3** | Security, infrastructure, financial or production changes. | Disabled and outside the initial MVP. | Explicit human approval and any separately approved stronger review; requires action-class evidence, limits and revocation. |
| **L4** | Prohibited or unauthorized. | **Always deny.** | Human request or approval cannot make it permissible. |

Risk classification labels impact; it never grants permissions. Adaptive decisions may tighten,
pause, require approval, revoke access or terminate execution, but cannot autonomously expand privilege
or weaken mandatory baseline controls.

## 6. Provider and tool policy

| Boundary | Contract decision | Required enforcement |
|---|---|---|
| Provider | Only local Ollama is eligible for restricted development. All external providers are disabled. | Provider adapter rejects non-local/unapproved endpoints; policy decision records provider identity. Validate endpoint binding and credentials at T06. |
| Model | Require an explicit model-ID allowlist; default deny unknown IDs. Installed model inventory is not an approval list. | Project owner must approve exact model IDs and versions before inference integration. Record model ID/version; no dynamic model substitution. |
| Data | Only synthetic or explicitly approved non-sensitive data may be used for restricted development inference. | Deny unknown/unclassified or unapproved data. Apply minimization/redaction before provider invocation. Full classification remains a T03/T06 gate. |
| External services | External inference providers remain disabled. | No fallback routing to an external provider on local failure. Deny and record the failure. |
| Task effects | Read-only MVP only. State-changing classes remain disabled until a separate effect-verification contract and authorization are approved. | Deny write/mutation actions regardless of a model plan or human approval under the initial scope. |
| Tools | Untrusted tool/code execution remains disabled until independent T08 isolation validation. | Deny shell/code execution and any unvalidated tool boundary. A future read-only connector still requires resource authorization and data-scope checks. |

The identities of specific approved Ollama models have not been selected by this contract. The
workstation's installed model inventory is not authority to invoke a model.

## 7. Threat model

This is the P01-T02 contract-level threat model. It is not a production assessment: deployment,
identity provider, policy hosting, secrets management and isolation implementation remain unselected.

| Asset / boundary | Adversary or misuse | Mitigations required by contract | Residual risk / evidence still needed |
|---|---|---|---|
| Human/workload credentials and principal records | Forged, expired, wrong-issuer/audience, replayed or revoked identity; credential theft/exposure. | Signature/issuer/audience/time/type validation; issuer-qualified principal IDs; human/workload separation; no token logging; revocation checks; short-lived/scoped credential design at implementation gate. | Provider configuration, key rotation/revocation integration, protected secret storage and penetration tests are not implemented. |
| Tenant/project data and references | Tenant/project substitution, IDOR, unauthorized data access, prompt-injected resource references. | Explicit scope on every request; bind task scope at submission; deny mismatch/missing context; resource-level authorization; propagate ACL/classification into context. | Full data taxonomy, source ACL integrations and cross-tenant implementation tests remain for T03/T04/T07. |
| Policy and action enforcement | Policy bypass, stale policy, fail-open behavior, privilege escalation, risk tier mistaken for permission. | One centralized decision interface; default deny; stable policy version; revalidate immediately before consequential action; L4 always deny; model output never grants authority. | Consistency, availability and propagation properties require implementation tests and operational evidence. |
| Worker/model/tool boundary | Confused deputy; prompt injection; model plans outside scope; unauthorized provider/tool use; untrusted code escape. | Worker authority is task-scoped, not the submitter's token; provider/model allowlist; data-class checks; no external fallback; tools denied until T08 independent isolation gate. | Prompt injection cannot be eliminated by policy alone; connector/sandbox testing and independent review remain necessary. |
| Human approval | Approval replay/substitution, unauthorized approver, scope expansion, expiry while queued, policy change after approval. | Authenticated approver authority; bind approval to exact action instance/task/scope/version/limits; expiry/revocation; single-use consumption; revalidate policy before execution; new approval after policy change. | Approval UX, approver provisioning and atomic one-use consumption require implementation and concurrency tests. |
| API, worker and resource budgets | Resource exhaustion, excessive tasks/inference, denial of service or unbounded loops. | Require approved limits/deadlines/cancellation in policy context; deny if limits absent/exceeded; bounded retries and backpressure. | Numeric limits remain unresolved under T01-D10 and must be set before runtime activation; load tests remain future. |
| Audit/event records | Credential exposure, sensitive payload collection, audit tampering or misleading/incomplete execution evidence. | Record principal/action/resource/decision/reason/policy/time/approval/correlation; redact secrets; distinguish audit from telemetry; represent missing evidence; do not claim execution without producer evidence. | Retention periods and event schema final approval remain open under T01-D07/T01-D11; tamper-resistant storage design is future work. |

## 8. Security audit and event contract

For each authentication, authorization, approval and revalidation event, the proposed evidence fields
are:

- event/decision ID, event type and schema version when available;
- principal ID/type and issuer reference, never raw credentials or access tokens;
- tenant/project, action, resource, task/attempt and data classification where applicable;
- policy ID/version, outcome, stable reason code and evaluation timestamp;
- approval ID, approver principal, approval state/scope/expiry/revocation/consumption where applicable;
- enforcement boundary and revalidation result;
- correlation, causation and trace IDs where available;
- redaction/completeness status and source identity/version.

This contract is compatible in intent with the proposed shared `ent3.event-envelope` v1.0, especially
its principal, action, policy-decision, approval, lifecycle and correlation references. T01-D11
requires detailed schema approval before producers are implemented. This document does not approve
the final producer schema or claim that audit/telemetry exists.

Never record raw tokens, passwords, private keys, authorization headers, secrets, or unnecessary
unredacted prompt/source payloads. If required audit evidence cannot be safely persisted, deny or
pause the protected action according to policy; do not silently omit a mandatory decision record.
Exact audit retention periods remain unresolved under T01-D07.

## 9. Positive and negative contract test specifications

These rows were **test specifications only** when the contract was prepared. Executable
implementation coverage and results are recorded in the P01-T02 completion report.

| ID | Test case | Expected contract result |
|---|---|---|
| ID-01 | Valid human identity, allowed read-only task, matching tenant/project and policy | `ALLOW`; decision is attributable and correlated. |
| ID-02 | Valid workload identity executing within its registered purpose and assigned task | `ALLOW` only for exact delegated scope; no human authority inheritance. |
| ID-03 | Missing identity | `DENY`; no task/data/model/tool action. |
| ID-04 | Invalid signature, unsupported algorithm or malformed credential | `DENY`; stable reason; no raw credential in audit. |
| ID-05 | Expired or not-yet-valid credential | `DENY`. |
| ID-06 | Incorrect/untrusted issuer | `DENY`. |
| ID-07 | Incorrect audience | `DENY`. |
| ID-08 | Authenticated principal requests unauthorized action | `DENY`; include action and policy reason without sensitive payload. |
| ID-09 | Principal requests unauthorized resource | `DENY`. |
| ID-10 | Tenant or project missing, changed or mismatched | `DENY`; cross-scope access is not attempted. |
| ID-11 | Consequential action requires approval but none exists | `REQUIRE_HUMAN_APPROVAL`; no execution before approval. |
| ID-12 | Approval expired, rejected, cancelled or revoked | `DENY`; no execution. |
| ID-13 | Approval replayed for same already-consumed action or copied to another action/task/resource | `DENY`; replay evidence recorded. |
| ID-14 | Policy version changes after approval but before execution | Invalidate old approval; reevaluate and require a new approval if still needed. |
| ID-15 | Authorization fails at immediate pre-execution revalidation | `DENY`/safe cancellation before consequential action; no tool/model action follows. |
| ID-16 | Request classifies an action as L4 | `DENY` regardless of requester or purported approval. |
| ID-17 | Unknown/disallowed model or external provider requested | `DENY`; no external fallback. |
| ID-18 | Data class is unknown, disallowed or not explicitly approved for local inference | `DENY` before provider request. |
| ID-19 | Untrusted tool execution requested before T08 isolation acceptance | `DENY`; no process/container/tool starts. |
| ID-20 | Policy service times out, is unavailable or returns invalid/stale response | Fail closed; do not execute. |
| ID-21 | Audit field redaction | Verify raw credential/token and unnecessary sensitive payload are absent; required principal/decision metadata remains. |
| ID-22 | Model output requests privilege expansion or alters approval/policy context | Ignore as authority; policy denies any scope/action not explicitly authorized. |
| ID-23 | Revocation arrives while task is waiting for approval or execution boundary | Invalidate outstanding approval and prevent the next consequential action; cleanup outcome must be recorded by runtime. |
| ID-24 | Human or workload principal is explicitly revoked/disabled while its token is otherwise unexpired | `DENY` at the next required identity/revocation check; stale positive cache cannot override known revocation. |
| ID-25 | Approval is cancelled by requester or an authorized revoker before action consumption | Mark `CANCELLED`/`REVOKED`; deny execution and record actor/time/reason. |
| ID-26 | Approval decision is submitted by a principal without approval authority | `DENY`; do not transition request to `APPROVED`. |

## 10. Requirements traceability

| P01-T02 contract area | Trace IDs | Acceptance evidence |
|---|---|---|
| Human/workload identity and token validation | REQ-05, REQ-17, REQ-20, REQ-26 | Identity contract and issuer/audience/expiry/revocation tests. |
| Tenant/project/action/resource authorization | REQ-05, REQ-17, REQ-20, REQ-26 | Default-deny matrix and cross-scope negative tests. |
| Scoped human approval and revalidation | REQ-17, REQ-22, REQ-26, REQ-29 | Approval lifecycle, replay/policy-change tests and audit evidence contract. |
| L0–L4 and read-only action posture | REQ-20, REQ-22, REQ-26, REQ-27 | Risk/action policy table; L4 denial; state changes disabled. |
| Provider/data/tool policy | REQ-07, REQ-09, REQ-17, REQ-21, REQ-26 | Local Ollama restriction; external/model/data/tool denials; T08 dependency. |
| Audit/event relationship | REQ-10, REQ-11, REQ-17, REQ-23, REQ-28 | Field mapping, redaction rules, correlation IDs; final schema approval remains a T01-D11 gate. |
| Phase and acceptance governance | REQ-22, REQ-29 | Separate authorization, review and evidence gate; no runtime claim. |

## 11. Acceptance criteria verification

| P01-T02 criterion | Implementation evidence | Status |
|---|---|---|
| 1. OIDC-compatible human/workload contracts without an unapproved provider | `identity.py`, `principals.py`; no cryptographic adapter or provider configured. | **PARTIAL — contracts implemented; provider integration pending** |
| 2. Explicit tenant/project context on protected operations | `policy.py`, `resources.py`; scope mismatch unit tests. | **PASS — local contract and unit scope** |
| 3. Central default-deny outcomes and fail-closed behavior | `policy.py`, `decisions.py`; default-deny, inactive-policy and exception tests. | **PASS — local evaluator scope** |
| 4. L0–L4, read-only MVP and disabled state-changing actions | `actions.py`, `governance.py`, `policy.py`; L4 and state-change tests. | **PASS — local contract and unit scope** |
| 5. Scoped, attributable, expiring approval until class pre-authorization | `approvals.py`; lifecycle and replay tests use a test store. Durable atomic consumption and production revocation are unverified. | **PARTIAL — local behavior tested; persistence/concurrency pending** |
| 6. Submission checks and immediate pre-action revalidation | `AuthorizationRevalidator` and `PolicyEngine.revalidate`; no API/worker execution boundary exists. | **PARTIAL — interface/evaluator implemented; runtime boundary integration pending** |
| 7. External providers, state changes and untrusted tools denied | `provider_policy.py`, `governance.py`, `policy.py`; local policy tests only. Ollama was not invoked. | **PASS — contract policy scope; no provider/runtime invocation** |
| 8. Threats, controls, residual risks and audit evidence | Sections 7–8; `audit.py` defines typed, redacted evidence. No persistent authoritative audit store. | **PARTIAL — schema/redaction implemented; storage/integrity pending** |
| 9. Positive/negative tests and traceability specified | Original completion run reported 81 tests; P01-T03 evidence reconciliation reran the current suite with `rtk uv run --no-sync pytest -q`: 84 passed on the existing Python 3.12 `.venv`. | **PASS — 84 local tests; PostgreSQL/provider/runtime integration cases remain pending** |
| 10. Owner review and separate task acceptance recorded | Owner accepted design and explicitly authorized implementation; final implementation acceptance remains open. | **PARTIAL — authorization recorded; final task acceptance pending** |

“PASS” above is limited to the named local contracts and executed unit/schema contract tests. It does
not establish deployed enforcement, a real identity provider, durable approval replay prevention,
provider integration, authoritative audit persistence, production readiness or security
certification. Integration rows remain open until their prerequisites and evidence exist.

## 12. Remaining implementation decisions and gates

- Select a concrete identity provider and workload credential mechanism only after an authorized
  technology review; define exact claim mapping, issuer/audience configuration, key rotation and
  revocation integration.
- Identify approver authority and any required separation-of-duties rules; no organizational roles
  were invented in this contract.
- Approve exact local Ollama model IDs/versions before T06 integration; inventory presence alone is
  not approval. External providers remain disabled.
- Define full data classifications and exact retention/access/deletion periods before T03/T09
  persistence/telemetry acceptance (T01-D07).
- Set explicit development resource/time/concurrency limits before runtime activation; production
  SLO/RTO/RPO remain unverified (T01-D10).
- Approve the event-envelope schema before producer implementation and T09 conformance (T01-D11).
- Validate minimum isolation independently before enabling untrusted tools in T08.
- Keep state-changing tasks disabled until a separate effect-verification and authorization contract
  is approved (T01-D05).
- Preserve T01-D12 and DA-001/DA-002/DA-003 without waiver.

## 13. Implemented package and test layout

The authorized implementation established the owner-supplied flat security module layout:

```text
src/ent3/security/
├── identity.py
├── principals.py
├── actions.py
├── resources.py
├── policy.py
├── decisions.py
├── approvals.py
├── governance.py
├── provider_policy.py
├── audit.py
└── exceptions.py

tests/unit/security/
tests/contracts/
```

`identity.py` and `principals.py` define identity contracts; `actions.py`, `resources.py`, `policy.py`
and `decisions.py` define authorization; `approvals.py` defines approval records, transitions and a
persistence adapter protocol; `governance.py` and `provider_policy.py` define execution restrictions;
`audit.py` defines minimized evidence; and `exceptions.py` defines contract errors. Tests under
`tests/unit/security/` exercise local behavior and test doubles; `tests/contracts/` checks schema and
serialization boundaries. This layout does not imply provider, persistence or runtime integration.

## 14. Rollback and authorization boundary

The implementation was explicitly authorized by the project owner. Its source, tests, packaging
files and lockfile can be reverted together before downstream tasks depend on them; the project-local
`.venv/` is generated and ignored. No persistent data or services were created, so no data rollback
is implied. P01-T03 remains separately gated and was not started.

## 15. Security remediation record — SEC-001 through SEC-004

This section supersedes earlier implementation snapshots where they conflict with the remediation
evidence below.

### SEC-001 — Trusted identity boundary

**Root cause:** `AuthenticatedPrincipal` was a freely constructible Pydantic model, and policy
eligibility depended on class membership and a caller-selected validation UUID.

**Correction:** `authenticate()` now accepts a successful result only from the configured
`IdentityProvider`, checks validation time and principal validity, then mints a new principal with a
fresh validation ID. An in-process issuance registry binds that ID to a weak reference to the exact
issued object; the caller/provider-supplied ID is discarded. `PolicyEngine` checks that exact
issuance record, expiry and revocation before policy matching. Copies, direct model construction and
serialized reconstruction do not inherit issuance evidence. Explicit revocation invalidates the
issued object in the current process. The test-only provider exists only under `tests/`.

**Trust boundary and limitation:** the configured identity adapter and `authenticate()` call path
are trusted application code. The registry prevents untrusted request data, a selected UUID, or
reconstructed model objects from establishing authentication. It is process-local and is not a
defense against arbitrary malicious Python code executing inside the trusted process; it does not
perform token cryptography, select an identity provider, or provide distributed revocation.

### SEC-002 — Audit-value protection

**Root cause:** decisions and audit records accepted arbitrary strings; key-name redaction did not
inspect credential-like values, and unknown action text was copied into denial evidence.

**Correction:** shared canonical identifiers have an explicit character allowlist, length limit and
credential-pattern checks. Decision and audit actions use the `Action` enum, denial reasons use the
`DenialReason` enum, malformed identifiers cause a structured denial, and safe evidence replaces
invalid correlation values with a fixed sentinel while dropping malformed optional identifiers.
Unknown action strings become `action: null` with `unknown_action`; raw content is never copied.
Audit serialization reconstructs and validates the contract model and emits an explicit field
allowlist. Pattern detection supplements the structural rules and does not truncate values.

### SEC-003 — Atomic approval consumption

**Root cause:** the service fetched an approval, checked fields, then separately invoked
`consume_once`, leaving a stale-snapshot gap.

**Correction:** the store contract now exposes one `validate_and_consume` operation with typed
outcomes. The operation must evaluate current authoritative approval ID, task/execution scope,
requesting principal, tenant/project, action/resource, policy version, status/revocation, expiry,
approver authority, remaining uses and revision before atomically consuming and recording evidence.
Preflight `evaluate()` does not consume an approval; `revalidate()` immediately before the action
boundary invokes the atomic operation. The local memory test double synchronizes the whole operation,
increments revision, tracks remaining uses and rejects repeats. It is test evidence only, not a
durability or database-concurrency guarantee.

### SEC-004 — Resource boundary tests

Regression tests independently vary resource tenant/project from request context and independently
issue trusted principals with mismatched tenant/project scope. Each mismatch is denied, including
requests with otherwise matching policy rules.

### SEC-005 — Contradictory governance configuration

**Root cause:** a contradictory read-only configuration could claim `read_only_tasks_only=True`
while also setting `state_changing_actions_enabled=True` and raising the maximum tier to L3. Normal
Pydantic construction rejects the contradiction, but a copied model can bypass Pydantic validation.

**Correction and verified evidence:** `ExecutionConstraints.preserve_read_only_posture` rejects the
normal contradictory constructor. Independently, `PolicyEngine` unconditionally denies every
state-changing action before evaluating the configurable risk range, so a `model_copy(update=...)`
object cannot authorize the action. `test_sec005_contradictory_l3_configuration_cannot_authorize_state_change`
asserts both paths and passed in the 84-test current suite.

**Disposition:** **RESOLVED for the local policy contract and regression-test scope.** This does not
enable state-changing runtime actions; they remain disabled and require their separate approval and
effect-verification gates.

### Remediation verification and disposition

The original 26 security test specification IDs remain present and traceable. New adversarial tests
cover direct construction, fabricated UUIDs, claims objects, serialization reconstruction, expired
and revoked issuance; credential-like/oversized/malformed values, unknown actions and denial-event
serialization; approval stale revision, revocation, expiry, scope/version mismatch, remaining usage
and replay; and principal/resource tenant/project mismatches.

| Finding | Status | Evidence |
|---|---|---|
| SEC-001 — Directly constructed identity could authorize | **RESOLVED for the application contract boundary** | `principals.py`, `identity.py`, `policy.py`; adversarial tests deny direct, copied and reconstructed principals. Process-local limitation is explicit above. |
| SEC-002 — Caller-controlled strings could enter decision/audit evidence | **RESOLVED for typed decision and audit serialization** | `identifiers.py`, `decisions.py`, `audit.py`, `policy.py`; validation and serialization regression tests. |
| SEC-003 — Stale approval snapshot could precede separate consumption | **PARTIALLY RESOLVED — local atomic service/store contract implemented; persistence guarantee OPEN** | `approvals.py`, `policy.py`; atomic in-memory test double and state/revision tests. Real transaction/race behavior remains a P01-T03 gate. |
| SEC-004 — Resource boundary mismatch branches lacked tests | **RESOLVED** | `test_authorization.py`; independent resource and principal scope mismatch tests. |
| SEC-005 — Contradictory L3/read-only settings could authorize state change | **RESOLVED for local policy contract** | `test_sec005_contradictory_l3_configuration_cannot_authorize_state_change`; normal construction rejects the contradiction and a validation-bypassing model copy still receives `STATE_CHANGING_DISABLED`. |

P01-T03 must not accept persistence until real database tests prove concurrent single-use consumption,
revocation-versus-consumption race outcomes, stale-revision rejection, transaction rollback without
partial consumption/evidence, and audit/consumption atomicity. These gates require a persistent
adapter and do not pass through the in-memory test double.

### Current regression evidence and acceptance-ID reconciliation (2026-12-05)

The current committed test suite was executed with `rtk uv run --no-sync pytest -q` using the existing
`.venv` and the Python 3.12 interpreter. Result: **84 passed in 0.12s**. `--no-sync` prevented uv from
installing or synchronizing dependencies. The passing suite includes:

| Verified behavior | Test evidence |
|---|---|
| Trusted issuance is minted by `authenticate()` and provider-supplied validation ID is discarded. | `tests/unit/security/test_identity.py::test_id01_valid_human_identity_is_returned` |
| Direct, reconstructed, copied, and modified security claims cannot authorize. | `tests/unit/security/test_identity.py::test_direct_principal_and_reconstructed_copy_have_no_trusted_issuance`; `tests/unit/security/test_authorization.py::test_fabricated_validation_id_and_reconstruction_cannot_authorize`; `test_modified_security_claim_copies_cannot_authorize` |
| Approval preflight is non-consuming; immediate revalidation consumes once; subsequent replay denies. | `tests/unit/security/test_approvals.py::test_id13_approval_cannot_be_replayed` |
| Contradictory read-only/L3 governance cannot authorize state change, including a validation-bypassing copy. | `tests/unit/security/test_authorization.py::test_sec005_contradictory_l3_configuration_cannot_authorize_state_change` |

The project owner subsequently supplied the authoritative SEC-A01–SEC-A14 criteria. Their exact
criterion-to-source/test/status mapping is recorded in the P01-T02 completion report's evidence
reconciliation table. The mapped local criteria pass at the contract/unit scope stated there; passing
84 tests is not by itself evidence for each criterion. SEC-A06/A07 remain limited to the local
store-contract/memory-double scope; PostgreSQL concurrency, atomicity, rollback and durability remain
open under SEC-003 and are mandatory P01-T03 gates. Provider/runtime integration obligations remain
open as well.
