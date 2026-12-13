# P01-T04-E — Authorization and Persistence Contract

- Project: ENT3
- Task: P01-T04-E — Authorization and Persistence Architecture
- Status: **AUTH-D01–AUTH-D15, PERS-C03-D01–D12, PERS-E1 architecture, PERS-E2-D01–D09, CORE-D01–D08 and PERS-E3-D01–D09 approved at architecture level; IMP-01–IMP-08 approved as implementation backlog; implementation and operational acceptance pending**
- Baseline: `5aaacb382adc1065c401429133c2165eb60dabef`
- Related contracts: `P01-T02.md`, `P01-T03.md`, `P01-T04.md`, Reports 15, 19, 28 and 29
- Scope: PERS-C02 authorization policy matrix, PERS-C03 immutable source binding, and their persistence/audit boundaries
- Evidence date: 2026-12-10

## 1. Purpose and authority boundary

This report formalizes the owner-approved PERS-C02 authorization design for the five P01-T04 task
API operations. It reconciles the T02 identity, risk, policy, approval and audit foundation with the
T03 persistence contracts and T04 identity and API/task-lifecycle contracts. The cited specifications
remain canonical for their requirements and acceptance definitions; this report records the
approved PERS-C02 and PERS-C03 applications of those contracts.

AUTH-D01–AUTH-D15 and PERS-C03-D01–D12 are owner-approved architectural directions. Their approval
authorizes no source implementation, dependency change, API exposure, identity/source-provider
deployment, database migration, permanent database provisioning, service activation, worker
integration or production operation. P01-T04-E remains in progress. PERS-E1 architecture and
PERS-E2/PERS-E3 are owner-approved at architecture level in §§15–17. CORE-D01–D08 are owner-approved
subject to their established corrections and dependencies, but exact schema acceptance remains
pending. IMP-01–IMP-08 are approved backlog packages, not implementation or operational
authorization.

The repository contains no earlier numbered PERS-C02–PERS-C13 findings register. AUTH-D01–AUTH-D15
and PERS-C03-D01–D12 are decision identifiers assigned to these proposals and their approvals; they
are not presented as recovered historical findings. PERS-C01, lifecycle-event RLS remediation, is
resolved at isolated security-regression scope as documented in Report 19, PERS-S01-F, against
committed baseline `5aaacb382adc1065c401429133c2165eb60dabef`. Permanent migration and operational
acceptance remain pending.

## 2. Authorization invariants

Every protected operation requires all applicable checks; no single check grants permission:

1. Authenticate a human or workload using its distinct, approved credential profile. Identity is
   not authorization.
2. Resolve a stable issuer-qualified principal and current, authoritative tenant/project membership.
   Caller-provided scope, token claims alone, and task ownership alone do not grant access.
3. Match an explicit, current policy permission for the exact API operation and any underlying
   data/model action. Missing, duplicate, contradictory, stale, unavailable or unsupported policy
   evidence denies.
4. Confirm route scope, persisted task ownership, typed resource scope, immutable source version,
   source ACL, current result/retention state, and any exact approval required by that operation.
5. Revalidate at mutation commit or protected disclosure. External authority checks and database
   commit/disclosure are not distributed-atomic; this contract does not promise instantaneous
   revocation.
6. Produce the required durable audit evidence before protected response disclosure and atomically
   with successful mutations. If required audit evidence cannot be committed, do not disclose or
   acknowledge success.

The initial MVP disables cross-principal delegation, administrative override and team-wide sharing.
Task management through the API is separate from internal worker dispatch/execution authority.
Worker credentials cannot call task-management operations merely because they are authorized to
execute a specific assigned task.

## 3. Actor eligibility and ownership

The only API actor kinds are `human` and `workload`. Both are eligible to call an operation only
when a distinct current policy rule grants that operation to that principal kind and scope. This is
eligibility, not a blanket grant.

The authenticated stable principal is persisted as the task submitter. For initial list, status,
cancellation and result access, the requested task must have that same principal as submitter.
Ownership is an additional row-binding check; it never substitutes for `task.list`, `task.read`,
`task.cancel` or `task.result.read`. No cross-principal delegation, administrator override or
team-wide task access is available in this MVP. A future exception needs a separately reviewed
policy, authority source, audit contract and owner approval.

Internal workers use a separate workload identity, audience, task-assignment authority and policy
path under P01-T05. A worker does not inherit the submitting human's credential or API permissions.
Worker claim, execution, cancellation delivery and reconciliation do not use the five task
management operations as an authorization shortcut.

## 4. API authorization matrix

The five versioned operations and their API permission identifiers remain those in Report 29.
Each identifier is a distinct policy action. One operation's grant does not imply another's.

| Operation | Human eligibility | API workload eligibility | Worker eligibility | Required authorization and scope | Audit/disclosure behavior |
|---|---|---|---|---|---|
| `POST /v1/tenants/{tenant_id}/projects/{project_id}/tasks` — `task.submit` | Eligible only under an explicit `task.submit` grant for this task class and scope. | Eligible only under an independent API-client `task.submit` grant for this class and scope. | Not through the task API. | Current membership; exact route/resource scope; source ACL; immutable source version; `task.submit` plus every underlying task-class action in §5; current policy and limits. Persist the authenticated principal as submitter. | Successful task, audit, event, outbox and idempotency writes commit atomically. Audit denial. Replay response requires fresh authorization and audit before release. |
| `GET /v1/tenants/{tenant_id}/projects/{project_id}/tasks` — `task.list` | Eligible only under explicit `task.list`. | Eligible only under independent API-client `task.list`. | Not through the task API. | Current membership and `task.list`; require explicit authorization for each returned task in addition to filtering by same-principal submitter binding and route scope. No team listing. | Commit durable authorization/disclosure audit before returning the page. On audit failure, return no task data. |
| `GET /v1/tenants/{tenant_id}/projects/{project_id}/tasks/{task_id}` — `task.read` | Eligible only under explicit `task.read`. | Eligible only under independent API-client `task.read`. | Not through the task API. | Current membership, `task.read`, persisted ownership and scope, and authorization for every returned status field. Return lifecycle/availability metadata only; no result content. | Audit before returning protected metadata. Conceal absent, cross-scope and unauthorized task existence consistently. |
| `PUT /v1/tenants/{tenant_id}/projects/{project_id}/tasks/{task_id}/cancellation` — `task.cancel` | Eligible only under explicit `task.cancel`. | Eligible only under independent API-client `task.cancel`. | Not through the task API; P01-T05 handles delivery and confirmation. | Current membership, `task.cancel`, ownership, route scope and valid task state. Pre-dispatch cancellation must serialize against dispatch; post-claim cancellation records one durable intent. Cancellation cannot authorize or reverse an external effect. | Audit denial. Commit successful cancellation state/intent, audit, event and outbox atomically. Audit/commit failure means no success acknowledgement. |
| `GET /v1/tenants/{tenant_id}/projects/{project_id}/tasks/{task_id}/result` — `task.result.read` | Eligible only under explicit `task.result.read`. | Eligible only under independent API-client `task.result.read`. | Not through the task API. | Current membership, `task.result.read`, ownership, mandatory current source ACL authorization, retention/hold state, result availability, integrity and verification conditions. Reauthorize at disclosure. | Durable audit before first byte and revalidation at the approved stream boundary in §9. Audit failure yields no result bytes. |

For all operations, a valid identity, active membership or matching `submitter_id` alone is
insufficient. A row is returned only after both operation permission and the required scope/owner
checks succeed. Cross-scope, absent and unauthorized resources use the contract's concealed response
where existence disclosure is disallowed.

## 5. Task-class and typed-resource action composition

Submission requires the distinct `task.submit` permission **and** every listed underlying action.
Model use additionally requires `inference.invoke`; a client cannot select a provider or model.
External providers and untrusted tool execution remain disabled. Unsupported task/resource
combinations, mutable aliases, mismatched source types, cross-scope resources and unavailable ACL
evidence are denied.

| MVP task class | Accepted typed resource and binding | Required underlying actions in addition to `task.submit` |
|---|---|---|
| `document_analysis` | Versioned document, with server-validated `resource_id` and immutable `version_id` | `document.read`; `inference.invoke` when model execution is used |
| `summarization` | Versioned document | `document.read`, `document.summarize`; `inference.invoke` when model execution is used |
| `structured_extraction` | Versioned document | `document.read`, `document.extract`; `inference.invoke` when model execution is used |
| `reasoning` | **Documents only**; every input is an immutable document version | `document.read` for every document; `inference.invoke` when model execution is used |
| `source_code_analysis` | Repository at the exact immutable revision and permitted repository-relative paths | `source.read`; `inference.invoke` when model execution is used |

Document-only reasoning is the approved restrictive MVP decision (AUTH-R01). Repository reasoning,
mixed document/repository reasoning, arbitrary URLs, untyped resources and mutable branch/tag aliases
are denied unless separately approved. The server resolves and persists the immutable source
binding; an idempotent replay preserves it and does not resolve an alias again.

The T02 action vocabulary currently supplies `document.read`, `document.summarize`,
`document.extract`, `source.read` and `inference.invoke`, all with L0 inherent risk in the existing
contract. The API permission identifiers above remain separate actions and require implementation
mapping. Each applicable action must return an explicit allow. Partial action sets do not authorize a
task.

## 6. Risk and explicit approval

Risk is a classification of an operation and its data/action context, not a permission. Effective
risk is no lower than the inherent action risk and must account for source/result classification and
the active policy. L0 read-only actions may be authorized only within existing scope and data
permission. L1–L3 remain unavailable unless the exact action class has separately approved policy,
limits and evidence and obtains an exact-scope human approval when required. L4 is denied regardless
of requester or approval. External providers, state-changing task classes and untrusted tool/code
execution remain denied under the approved MVP.

Authorized cancellation of an approved read-only task is L0 **internal lifecycle control**, distinct
from an external state change (AUTH-C04 and AUTH-D08). The `task.cancel` permission is still
required, and cancellation does not prove a worker stopped or an external effect was reversed.

Submission authorization and execution approval consumption are separate (AUTH-R02):

- Submission evaluates `task.submit`, class actions, source ACL, scope, current policy and limits.
- Submission never consumes an execution approval. No task-management endpoint creates or decides
  approvals.
- Approval-dependent operations remain unavailable until a separately approved authority path
  exists. A valid approval may be checked and bound without consuming it, if that approved path
  supports such validation; otherwise the operation is denied.
- At the protected execution boundary, revalidate the exact action, task, resource, source version,
  policy version, scope, limits, approver authority, expiry, revocation and approval revision. Consume
  a single-use approval atomically with the protected T03 persistence/evidence operation.
- An identical idempotent submission replay returns only the original task and immutable bindings
  after fresh authorization and durable audit. It does not create another permit, resolve new source
  versions or consume execution approval again. A conflicting request digest is denied as specified
  in Report 29.

## 7. Independent authorities and fail-closed freshness

Identity, tenant/project membership, policy, source ACL, ownership and approval are distinct
authority inputs. No authority substitutes for another.

| Authority | Source and accepted evidence | Freshness/revision/revocation rule | Failure behavior |
|---|---|---|---|
| Identity | T04's validated, mutually exclusive human/workload profile and trusted process-local principal issuance | Validate issuer, audience, token type, signature/key and temporal claims. Apply approved 300-second maximum token life, 30-second clock skew and no more than 60-second applicable authority freshness. Token, signing-key and principal revocation are independent streams. Emergency key propagation target is 5 seconds; disconnected acceptance is at most 60 seconds. | Missing, invalid, expired, revoked, contradictory, stale or unavailable evidence denies. Do not treat token claims as permission or membership. |
| Membership | Authoritative principal-to-tenant/project membership provider; a persisted membership row is only a synchronized snapshot | Require authenticated source evidence and monotonic authority revision, with the approved 60-second freshness limit. Detect stale/replayed snapshots. | Missing, revoked, stale, contradictory or unavailable membership denies. Provider and synchronization operator remain implementation dependencies. |
| Policy | Trusted current policy authority; immutable policy version/content digest may be represented in T03 persistence | Require the current active policy version at the operation boundary and revalidate before mutation/disclosure. No numeric policy lease is approved here. | Missing active policy, ambiguous rule, invalid revision, unavailable authority or failed revalidation denies. No implicit fallback. |
| Source ACL | Authoritative document/repository ACL for exact resource and immutable source version | Check independently from project membership. Record source revision where supported. The provider, revision semantics and freshness lease remain to be selected. | Unsupported type, missing permission, stale/unknown ACL revision, revocation or unavailable source authority denies. |
| Ownership | Immutable persisted task submitter and tenant/project/task binding | Read from the authoritative task record in the same authorization transaction; validate row version/scope. Initial ownership is not transferable. | Missing/conflicting row, wrong principal or scope, or unavailable persistence denies. Membership/policy revocation can remove access without changing ownership. |
| Approval | Durable T03 approval, approver authority, transition and consumption evidence | Match principal, task/action/attempt, resource, scope, limits and policy version. Evaluate expiry with database time; recheck current approver authority/revocation; consume once atomically at execution. | Missing, stale, expired, revoked, replayed, mismatched or unavailable approval denies. Approval-dependent operations stay disabled without an approved authority path. |

External authority validation cannot be atomically committed with the PostgreSQL mutation or
disclosure. Revalidation at the decision boundary narrows, but cannot eliminate, the race in which an
external authority changes between validation and database commit or response delivery. This design
does not claim instantaneous revocation, serializability across authorities, or distributed
atomicity (AUTH-R03). A stronger linearization guarantee would require a separately designed
protocol or co-transactional authority source.

## 8. Audit requirements

Audit distinguishes authorization decision, mutation, disclosure preparation and observed delivery.
It is minimized: never store raw tokens, credentials, private keys, unredacted prompts, source
payloads or result bytes in the security audit record.

### 8.1 Durable audit before every protected response

Before sending any protected response bytes, persist a durable authorization/disclosure audit
record for the response path. This includes new submission acknowledgements, same-key idempotent
replay responses, each pagination response, task status, cancellation responses and result streams.
The record identifies the stable actor when known, operation, scope/resource/task, decision and
policy version, outcome/reason, correlation, timestamp and applicable approval reference without
embedding protected payloads.

If the authorization/disclosure audit cannot be committed, disclose no protected metadata or result
bytes and return an observable, sanitized operational failure. Prepare bounded responses before
committing their disclosure audit so the application can avoid beginning a response it cannot audit.

### 8.2 Mutations and denials

Successful submission and cancellation mutations commit required authorization audit atomically
with task state, lifecycle event and outbox intent. Audit or persistence failure rolls back the
mutation and prevents success acknowledgement.

A denial remains a denial even if denial-audit persistence fails. Return no protected data and emit
only an observable, sanitized operational failure. Do not allow audit failure to produce an allow or
reveal whether a protected resource exists.

### 8.3 Delivery evidence

An authorization allow and a durable pre-disclosure audit row prove the decision and that the
application prepared a disclosure. Neither proves that a remote client received the bytes. Record
observed response-write/delivery outcome separately where supported: prepared, write started,
completed as observed by the server, partial/aborted, or connection lost. This is not a receipt
acknowledgement from the client. A database commit and network delivery cannot share one atomic
transaction.

The exact event envelope and any additional event fields remain subject to T03-D13 approval. This
report does not infer schema approval from existing event producers or tests.

## 9. Protected result-stream boundary

Preserve the approved Report 29 result-stream revalidation boundary exactly: authorize immediately
before the first response byte, then revalidate **at least every 64 KiB chunk and before sending the
next chunk**. If revalidation fails, stop further application-level response writes and do not pass
another chunk to the server/transport. Data already handed to the server or transport may be
buffered or delivered and cannot be recalled. Stop on revocation, authority lease expiry, unavailable
authority or request deadline. This boundary does not promise instantaneous revocation or recall of
buffered bytes.

The approved result and transmitted-representation limit remains 4 MiB each, with response
compression disabled initially. The first-byte deadline includes authentication and preparation;
deadlines do not reset. The 64 KiB chunk is also the required maximum interval between disclosure
revalidation checks, not a larger streaming authorization window.

## 10. AUTH-C and AUTH-R closure record

| Finding | Formal disposition |
|---|---|
| AUTH-C01 | Human and workload eligibility is operation-specific and requires an explicit grant. |
| AUTH-C02 | Initial cross-principal delegation, administrative override and team-wide sharing are disabled; worker execution authority is separate. |
| AUTH-C03 | Each task class has exact typed-resource and underlying-action composition in §5; unsupported combinations deny. |
| AUTH-C04 | Authorized read-only cancellation is L0 internal lifecycle control, separate from external state change. |
| AUTH-C05 | Approval-required operations remain unavailable until a separately approved authority path exists; task endpoints do not create or decide approval. |
| AUTH-C06 | Identity, membership, policy, source ACL, ownership and approval have separate evidence and failure rules in §7. |
| AUTH-C07 | Durable audit-before-disclosure, atomic mutation audit, denial behavior and delivery distinction are in §8. |
| AUTH-C08 | Retention holds prevent deletion only and never grant disclosure permission. |
| AUTH-R01 | Reasoning is document-only in the restrictive MVP; repository or mixed-resource reasoning denies absent separate approval. |
| AUTH-R02 | Submission does not consume execution approval; single-use consumption remains atomic at execution, with revalidation and historical replay rules. |
| AUTH-R03 | External-authority/database and authority/delivery consistency limits are explicit; no instantaneous revocation or distributed atomicity is claimed. |
| AUTH-R04 | Durable audit-before-disclosure applies to submission, replay, pagination, status, cancellation and result streaming; denial-audit failure remains an observable sanitized denial. |

These corrections are closed in the approved design. Closure does not establish implementation,
operational acceptance or test results.

## 11. AUTH-D01–AUTH-D15 owner-approved decision register

The owner selected Option A and explicitly approved all fifteen architectural directions:

| Decision | Approved direction |
|---|---|
| AUTH-D01 — Actor eligibility | Human and API-workload callers are independently eligible only when explicit operation/task-class policy permits; worker credentials are not task-management API authority. |
| AUTH-D02 — Task ownership | Persisted same-principal task ownership is an additional access condition and never grants permission by itself. |
| AUTH-D03 — Delegation restrictions | Initial MVP disables cross-principal delegation, administrative override and team-wide sharing. |
| AUTH-D04 — Worker separation | Worker execution/dispatch authority is separate from task-management API permissions and credentials. |
| AUTH-D05 — API permissions | The five API operations use separate `task.submit`, `task.list`, `task.read`, `task.cancel` and `task.result.read` policy permissions. |
| AUTH-D06 — Typed action composition | Submission requires the operation grant plus every applicable typed-resource/data/model action; unsupported combinations deny. |
| AUTH-D07 — Reasoning scope | MVP reasoning is document-only; repository and mixed-resource reasoning are denied absent separate approval. |
| AUTH-D08 — Cancellation risk | Authorized cancellation of an approved read-only task is L0 internal lifecycle control, distinct from external state change. |
| AUTH-D09 — Approval boundary | Approval-dependent operations are unavailable until a separately approved authority path exists; submission never consumes execution approval; execution consumes single-use approval atomically after revalidation. |
| AUTH-D10 — Independent authorities | Identity, membership, policy, source ACL and approval authorities remain distinct and fail closed on stale, revoked, contradictory or unavailable evidence. |
| AUTH-D11 — Immutable ownership | Persisted submitter/task/scope binding is the owner authority for the initial model; ownership transfer is disabled. |
| AUTH-D12 — Disclosure audit | Commit durable audit before every protected response path, including replay, pages, status, cancellation and results. |
| AUTH-D13 — Mutation and denial audit | Mutations and required audit commit atomically; denials remain denied and observable with sanitized failure if denial audit is unavailable. |
| AUTH-D14 — Delivery evidence | Authorization/pre-disclosure audit is not proof of client receipt; delivery outcome is separate and cannot be made atomic with the database decision. |
| AUTH-D15 — Retention holds | Holds prevent deletion only; they grant no authorization or disclosure rights. |

## 12. Implementation gaps and remaining design details

The current source has an in-process default-deny T02 `PolicyEngine`, trusted-principal issuance,
tenant/project and resource checks, L0–L4 classifications, approval outcomes and a revalidation
interface. Persistence contains task submitter/scope records, memberships, policy versions,
approvals, audit records, and the isolated PERS-S01 RLS remediation. These capabilities do not
implement this API matrix.

The following implementation and integration gaps remain:

- No HTTP API middleware/routes enforce the five operation permissions.
- The T02 action enum does not yet include all five T04 operation IDs; policy rules do not yet encode
  the approved actor-kind/operation/task-class matrix.
- Authoritative identity/membership/policy/source-ACL adapters, their revisions and freshness
  enforcement, and production revocation integration are absent. The approved PERS-C03 source
  binding architecture does not provide these adapters or make their evidence operational.
- No approved operational approval path is available to enable approval-dependent operations.
- Task ownership, immutable source ACL checks, transaction-bound policy revalidation, and the
  complete audit-before-disclosure path are not integrated in an API.
- Audit persistence and delivery observations require review against exact T03-D13 event-schema
  provenance; do not add fields or claim event approval without its approval record.
- Worker dispatch, execution, cancellation delivery, fencing, result production and reconciliation
  remain P01-T05 work and require separate authorization.
- Isolated PERS-S01 acceptance does not provision or migrate permanent databases and does not satisfy
  operational G2.

Remaining choices are limited to implementation facts that do not reopen AUTH-D01–AUTH-D15:
select concrete authoritative membership, policy and source-ACL providers; define their revision
formats and source-specific freshness leases; select an operational audit store and delivery
observation mechanism; and integrate an approval authority before enabling any approval-dependent
operation. Each must preserve the approved matrix and receive its required implementation and
operational authorization.

## 13. PERS-C01–PERS-C13 and operational acceptance status

| Finding/status | Disposition |
|---|---|
| PERS-C01 | **Resolved at isolated security-regression scope** by PERS-S01-A–G. The committed evidence baseline is `5aaacb382adc1065c401429133c2165eb60dabef`. This does not constitute permanent database/deployment acceptance. |
| PERS-C02 | **Closed at architecture level** by this report and owner-approved AUTH-D01–AUTH-D15. Implementation remains pending. |
| PERS-C03 | **Closed at architecture level** by this report and owner-approved PERS-C03-D01–D12. Implementation and operational acceptance remain pending. This is a proposed continuation item, not a recovered historical finding. |
| PERS-C04/05/08/09 | **Consolidated in PERS-E1; relational architecture direction owner-approved. CORE-D01–D08 are approved subject to corrections and dependencies; exact schema acceptance, implementation and acceptance remain pending.** |
| PERS-C06/07/11 | **Consolidated in PERS-E2; PERS-E2-D01–D09 owner-approved at architecture level in §15.** Implementation and operational acceptance remain pending. |
| PERS-C10/12/13 | **PERS-E3-D01–D09 owner-approved at architecture level in §17.** Role/grant implementation, audit-schema acceptance, migration and operational acceptance remain pending. |

Operational blockers remain: permanent database role/ACL/HBA provisioning and migration;
`ent3_outbox_dispatcher` role/login compatibility; storage stages STOR-07–STOR-12 and MNT-I04B;
owner-controlled age-key custody; encrypted pre-migration backup and independently validated
restoration with retained evidence; DB-A14; operational identity, membership, policy, source-ACL,
approval and audit integration; worker/API integration; deployment and service activation
authorization. `ent3_dev` remains outside this isolated acceptance. Operational backups remain
disabled. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**. P01-T04-E is not complete, and no
implementation, API exposure or runtime authorization is implied.

DA-001, DA-002 and DA-003 remain open as recorded in `DEFERRED_ACCEPTANCE_REGISTER.md`: the
original P00-T02 specification is unavailable; the real end-to-end runtime trace remains deferred;
and SF3 capability comparison remains deferred and unauthorized.

## 14. PERS-C03 — approved immutable source-version binding architecture

PERS-C03 is a proposed continuation-register item, not a recovered historical finding. The owner
selected Option A and approved PERS-C03-D01–D12. This section records that architecture approval;
it does not approve implementation, provider deployment, API exposure, migration, worker execution
or operational use. The historical PERS-C02–PERS-C13 register provenance limitation remains.

### 14.1 Approved source-binding directions and SRC-C01–C07 closure

| Direction | Approved architecture |
|---|---|
| SRC-C01 — Canonical identifiers | Require strict canonical UUID validation and lossless mapping to the T02 `CanonicalIdentifier`. Reject non-round-tripping values; do not hash, truncate, coerce or silently normalize identifiers. The authoritative resource record supplies tenant/project scope, which must match the request scope. |
| SRC-C02 — Repository identity and paths | Require full Git commit identifiers with explicit object-format validation. Accept regular file entries only. Require strict UTF-8 repository-relative paths; reject symlinks, submodules, ambiguous paths, working-tree fallback and unsupported content. Never execute repository code. |
| SRC-C03 — Content integrity | Verify exact byte length and server-computed SHA-256. Context preparation consumes the same verified bytes and performs no unverified second retrieval. |
| SRC-C04 — Source failures | Distinguish permanent deletion, revocation, temporary outage, integrity mismatch and unknown source state. None permits invocation on failure, version substitution or automatic retry authorization. |
| SRC-C05 — Bounded work | Bound external authority calls and database transaction duration. Do not hold database locks during unbounded network operations. External authority checks and database commit/disclosure are not distributed-atomic. |
| SRC-C06 — Typed bindings | Each persisted binding has exactly one valid typed subtype. Exact relational enforcement is deferred to PERS-C04. |
| SRC-C07 — Historical evidence | Preserve only minimized historical binding evidence under the approved retention and hold policies. Bindings do not grant disclosure authority; retention is not indefinite. |

Use provider-neutral source adapters and authoritative immutable content retrieval. The initial MVP
does not create an independent persistent content snapshot. A bounded private transient buffer may
be used to verify a complete input before context preparation, but it must be the same byte sequence
that was verified and consumed. Provider selection, adapter protocols and numeric source-call bounds
remain implementation choices.

### 14.2 Source identity, resolution and integrity

Document identity is `(tenant_id, project_id, resource_id UUID)` with an immutable `version_id UUID`.
Repository identity is `(tenant_id, project_id, repository_id UUID)` with a full Git commit ID and
explicit object format; each requested path is resolved from that commit's tree. Mutable aliases,
branches, tags, URLs and caller-selected storage paths are not immutable references. A Git object ID
is stored separately from SHA-256 over the exact retrieved file bytes.

The trusted adapter resolves the exact resource/version and verifies its authoritative scope and
current ACL. It retrieves bounded bytes, verifies exact length and SHA-256, and hands those same
verified bytes to context preparation. It must not re-fetch after verification. Repository paths
must resolve unambiguously to regular file entries. If a provider cannot prove an exact commit-tree
match or supported content type, the request fails closed. Numeric size/content limits, canonical
Unicode rules and provider-specific object-format support remain to be set during implementation.

### 14.3 Authorization, replay and source-state behavior

Current source ACL authorization is mandatory at submission, execution and protected result
disclosure. At disclosure, it applies to each bound source for the current caller in addition to
task/result authorization. Durable audit-before-disclosure and the approved 64 KiB result-stream
revalidation boundary remain unchanged. Source ACL evidence records the authority and revision/check
time where available; the record is evidence, not an authority substitute. No source-specific
freshness interval is approved by this decision package, and identity freshness limits must not be
reused implicitly.

Idempotent replay preserves the task's original immutable source bindings and never resolves or
substitutes a newer source. Mandatory current authorization, including source ACL authorization for
protected replay disclosure, and durable audit still apply before returning a replay response.
Revocation or unavailable current ACL evidence denies disclosure even if the source reference remains
immutable.

| Source condition | Required behavior |
|---|---|
| Permanent deletion | Do not substitute another version; deny further use and preserve only minimized evidence under retention rules. |
| Revocation | Do not invoke or disclose. |
| Temporary outage | Do not invoke or disclose while current required evidence is unavailable; no automatic retry authorization. |
| Integrity mismatch or modified immutable content | Do not invoke or disclose; record a security/integrity failure. |
| Unknown or ambiguous state | Fail closed; do not infer availability or authorization. |

Any later attempt requires a fresh authorized decision and the same immutable binding; these rules do
not create an automatic retry or a new task. Task/execution outcome mapping and any manual retry or
reconciliation path remain implementation/design dependencies.

### 14.4 Persistence and approved retention

PERS-C03 requires scoped task-source binding records with exactly one valid typed subtype and a
composite relationship to the owning task. The binding must preserve canonical resource/version
identity, verified digest and byte length, and minimized source-authority evidence needed to explain
the decision. It must not persist source payloads as an independent snapshot. Exact tables, SQL types,
constraints, indexes, RLS policies and immutable-row enforcement are the subject of PERS-C04 and are
not approved by this section.

Apply the existing approved non-sensitive development retention targets; do not create a new
retention period here. Raw task inputs/references remain subject to the 7-day-from-receipt ceiling;
minimized source-binding metadata follows the 90-day-from-terminal execution-metadata target while
remaining dependencies are active; task results remain 30 days from terminal state; security audit
180 days; lifecycle events 90 days; and approval/replay evidence follows its existing 180-day and
epoch/tombstone rules. Active-task and hold behavior remains as specified in Report 29 and P01-T03.
Do not retain source-binding evidence indefinitely. Retention holds prevent deletion but do not grant
source or result disclosure permission. Production retention remains unresolved.

### 14.5 PERS-C03-D01–D12 owner-approved decision register

| Decision | Approved direction |
|---|---|
| PERS-C03-D01 — Source authority | Use provider-neutral adapters for authoritative resource identity, scope, immutable resolution and ACL evidence. |
| PERS-C03-D02 — Canonical identifiers | Require strict canonical UUID validation and lossless T02 identifier mapping. |
| PERS-C03-D03 — Immutable references | Use immutable document version UUIDs and full Git commit IDs with explicit object-format validation. |
| PERS-C03-D04 — Content retrieval | Retrieve authoritative immutable content; create no independent persistent snapshot in the initial MVP; consume the same verified bytes. |
| PERS-C03-D05 — Content integrity | Verify exact byte length and server-computed SHA-256 before context preparation. |
| PERS-C03-D06 — Repository paths | Accept strict UTF-8 relative regular-file entries only; reject symlinks, submodules, ambiguous paths, working-tree fallback, unsupported content and code execution. |
| PERS-C03-D07 — Source ACL | Require current source ACL authorization at submission, execution and protected result disclosure. |
| PERS-C03-D08 — Bounded authority checks | Bound external authority work and transaction duration; avoid network operations under database locks and preserve distributed consistency limits. |
| PERS-C03-D09 — Typed persistence | Require exactly one valid typed source-binding subtype; defer exact relational enforcement to PERS-C04. |
| PERS-C03-D10 — Idempotent replay | Preserve original immutable bindings; never substitute versions; require current authorization and durable audit before protected replay disclosure. |
| PERS-C03-D11 — Source-state handling | Distinguish deletion, revocation, outage, integrity mismatch and unknown state; no invocation on failure, substitution or automatic retry authorization. |
| PERS-C03-D12 — Historical evidence | Preserve minimized binding evidence only under approved retention/hold rules; no indefinite retention or disclosure authority from immutable bindings. |

### 14.6 Remaining dependencies and status

PERS-C03 architecture is owner-approved; implementation is not. Remaining work includes selecting
providers and source-ACL revision semantics; specifying strict path/content and numeric bounds;
defining bounded adapter behavior and task outcome mapping; and implementing typed scoped persistence,
RLS, immutability, transaction integration and acceptance tests. PERS-E1/E2 status is recorded in
§13 and their decision registers; PERS-E3 remains an approved architecture with implementation
pending. All permanent database,
backup/restoration, operational identity/source-ACL, worker, deployment and service-activation gates
in §13 remain in force.

## 15. PERS-E2 — approved idempotency, epoch and restoration architecture

PERS-E2 consolidates PERS-C06, PERS-C07 and PERS-C11. The owner selected Option A and approved
PERS-E2-D01–D09, including IDEM-G01–G03. This is architecture approval only: it authorizes no source
implementation, migration, key provisioning, database operation, API activation or operational
reactivation. The approved 30-day epoch and 90-day post-retirement tombstone limits, existing API
key grammar and other P01-T04 contracts remain unchanged.

### 15.1 Namespace and digest construction

Report 29 §5.1 already defines an epoch-bearing key grammar:

```regex
^e(0|[1-9][0-9]{0,18})\.([A-Za-z0-9_-]{43})$
```

The second component is canonical unpadded base64url and decodes to exactly 32 random bytes. The
first component carries the epoch. Therefore IDEM-G01 requires no API amendment: parse the epoch
from this grammar, validate it against the signed admission authority, and bind that same numeric
epoch into the digest namespace. Reject malformed, padded, alternate-encoding, noncanonical or
non-32-byte keys and retired epochs.

Use HMAC-SHA-256 with a format-versioned, domain-separated, length-delimited encoding. The exact
field order is:

```text
"ENT3\0IDEM\0KEY-LOOKUP\0"
|| uint16be(format_version = 1)
|| TLV(tenant_uuid, 16 raw bytes)
|| TLV(project_uuid, 16 raw bytes)
|| TLV(principal_issuer, complete canonical UTF-8 bytes)
|| TLV(principal_subject, complete canonical UTF-8 bytes)
|| TLV(operation_id, canonical ASCII bytes)
|| TLV(api_version, uint16be)
|| TLV(epoch, uint64be)
|| TLV(decoded_random_key, exactly 32 bytes)
```

Each TLV is `uint8 tag || uint32be length || value`; tags are fixed, unique and ordered as listed.
The principal is the complete issuer-qualified stable principal; do not strip the issuer, shorten
the subject, normalize Unicode, or use an unqualified local username. The parsed key epoch must
equal the encoded epoch. Select the HMAC key through key-version metadata; its version is recorded
with each alias. Use separate domains and encodings for request digests and authority evidence.
Persist request-schema and submission-digest versions. The request digest is over the canonical
validated request and immutable source bindings, excluding credentials and idempotency-key bytes.

### 15.2 Key lifecycle and cross-version uniqueness

Key states are distinct:

| State | Permitted use |
|---|---|
| `active` | Create identities and calculate/resolve aliases. Exactly the authorized active keyset is used for new submissions. |
| `retained` | No longer active for keyset issuance; remains available to resolve existing aliases and calculate overlap aliases while dependent identities remain. Any key required for lookup or reconciliation MUST remain in this state. |
| `retired` | Cannot admit or resolve requests. Enter this state only after all applicable lookup, reconciliation, live/tombstone, legacy, hold, unresolved-outcome and epoch dependencies are cleared. |
| `destroyed` | Key material is irrecoverable. Any required key loss fails closed; never treat lookup failure as a new identity. |

Serialize keyset revisions and epoch admission through the writer-fencing protocol in §15.3. During
rotation, preserve an active-key overlap and derive aliases for each active/retained key version
while the submitted raw key is transiently available. Enforce uniqueness across all such aliases
under the scoped idempotency identity lock. Never claim that a stored HMAC digest can be rekeyed
without the raw key. Retire a key only after no live identity, unexpired tombstone, legacy record,
hold, unresolved outcome, epoch, or recovery/mirror reconciliation depends on it.

### 15.3 Admission closure, writer drain and serialized advancement

Use transaction advisory lock `484821117083` as the shared authority/idempotency fence. It is the
first database lock acquired by every participating path. No code may take a row lock and then
request this advisory lock, or upgrade a transaction-held shared lock to exclusive.

1. Before opening the task-mutation transaction, obtain a bounded, authenticated admission permit
   for the exact epoch and keyset revision. No external authority request runs while a task
   transaction holds database locks.
2. The task transaction first takes
   `pg_advisory_xact_lock_shared(484821117083)`, verifies the permit signature/expiry and exact
   match with the local epoch/keyset mirror, and only then takes scoped idempotency, quota, task and
   sequence row locks. A stale permit fails closed.
3. Advancement first closes admission at the independent authority, preventing new permits for the
   old epoch/keyset. It then obtains
   `pg_advisory_xact_lock(484821117083)`. This exclusive lock drains all shared-fence writers and
   serializes with PERS-S02 authority mutation, approval grant and consumption, which use the same
   lock exclusively.
4. While holding the exclusive fence, advance the independent authority monotonically using a
   bounded call within the transaction deadline, persist and authenticate the new local mirror,
   and commit. If the external call is ambiguous, times out, or the database transaction fails,
   roll back local work and leave admission closed. Reconcile from the external high-water state;
   never decrement or compensate the external revision.
5. Reopen admission only after the external authority and committed local mirror agree. Transactions
   queued behind advancement revalidate against the new mirror and reject old permits. Restart
   always begins closed until the same reconciliation succeeds.

No path takes the shared fence and later tries to upgrade it. A transaction requiring authority
mutation or epoch/keyset advancement acquires the exclusive fence as its first database lock.
Use transaction/statement deadlines and abort on expiry; transaction end releases the advisory
lock. Read-only API authority decisions use the shared fence; PERS-S02 authority mutations, approval
grant/consumption and any operation that may mutate authority take the exclusive fence from the
start. No transaction upgrades shared to exclusive. Existing five-second absolute recovery-client
deadline remains unchanged.

### 15.4 Independent authorities, high-water evidence and restore

The idempotency epoch authority is independent of recovery generation but may use the protected
generation-anchor architecture with a separate logical stream. Keep a monotonic, signed epoch
high-water mark and an append-only registry of active and permanently retired epoch IDs outside the
database restore domain. Retired IDs are never deleted; requests using them are rejected even after
their ordinary tombstones are purged.

PERS-S02 authority uses independently protected high-water streams for principal, membership edge,
approver authority, policy authority and approved identity revocation. Each authenticated record
binds stream, subject, external ordered revision, canonical evidence digest and resulting state.
Deletion/revocation is represented by signed tombstone evidence; missing rows or missing snapshot
entries do not mean deletion. External revision is separate from local row version.

Reconciliation authenticates a complete bounded manifest/snapshot, verifies its signed root and
high-water cursor, checks every subject and deletion tombstone, and may reconstruct missing local
state from authenticated canonical evidence. Higher revisions advance; identical revision and
digest is an idempotent replay and can reconstruct absent local state; conflicting same-revision
evidence or stale revisions fail closed. No approval-dependent or otherwise authority-dependent
operation, including read-only API access, proceeds before relevant authority reconciliation.

After restore, keep admission and protected traffic closed; reconcile epoch, keyset and authority
streams; advance epoch monotonically beyond all observed restored/external values; commit local
mirrors; and require explicit operational reactivation. Crash after external advancement is handled
by reading the higher external state and rolling local state forward. Never roll back independently
advanced authority state. If evidence, key material, signature, high-water ordering or reconciliation
is unavailable or contradictory, remain closed.

### 15.5 Identity resolution, quotas and live/tombstone retention

Charge request-rate quota in a separate transaction and commit it before the task-mutation
transaction. Admitted requests are charged including replays. Later identity conflicts, capacity
rejection, task-transaction rollback or process failure do not refund an admitted request charge.
After that committed charge, the task transaction takes locks in this order: shared authority
fence; read/validate epoch and keyset mirror; scoped project/namespace identity lock; alias lookup
across active/retained key versions; replay or conflict resolution; then, only for a new identity,
scoped task-capacity reservation, task row, project commit-sequence counter, live idempotency row,
aliases and atomic audit/event/outbox writes. An idempotent replay does not reserve task capacity.

Keep live idempotency records and tombstones separate. Live rows reference their same-tenant/project
task by composite FK. On tombstoning, remove task/payload references and request digest; retain only
scoped identity, epoch, required HMAC aliases, retirement/expiry times and minimized audit linkage.
Tombstones have no task FK and their task reference is null. Tenant/project composite FKs, forced
RLS and controlled mutation paths apply to identity, alias, live and tombstone relations. Ordinary
expiry is not purge authorization. Purge additionally requires no hold, unresolved outcome, live
dependency or key/epoch/reconciliation dependency. Retired epoch rejection survives tombstone purge
through the independent permanent epoch registry.

### 15.6 PERS-E2-D01–D09 approved decision register

| Decision | Preserved meaning and approved direction |
|---|---|
| **PERS-E2-D01 — Namespace and digests** | Complete scoped, issuer-qualified namespace; versioned, domain-separated HMAC encoding and separate request digest. |
| **PERS-E2-D02 — HMAC custody and rotation** | Protected key custody, explicit key states, serialized keyset changes, dependency-aware retirement and fail-closed key loss. |
| **PERS-E2-D03 — Cross-version uniqueness** | Overlap and alias calculation across active/retained key versions; no historical rekeying claim without raw input. |
| **PERS-E2-D04 — Epoch authority** | Independent monotonic epoch authority and permanent retired-epoch registry. |
| **PERS-E2-D05 — Restore advancement** | Admission closure, writer drain, monotonic external advancement, local mirror reconciliation, fail-closed restart and explicit reactivation. |
| **PERS-E2-D06 — Live/tombstone transition** | Separate live and tombstone records; remove task and payload references when tombstoning. |
| **PERS-E2-D07 — Retention dependencies** | Distinguish ordinary expiry from purge eligibility; preserve holds, unresolved outcomes and key/epoch dependencies. |
| **PERS-E2-D08 — Legacy retirement** | Separately retire legacy raw-key records under dependency checks; never persist raw keys for new API v1 submissions. |
| **PERS-E2-D09 — Acceptance boundary** | Require separately authorized isolated compatibility, security, concurrency, recovery, restore and reactivation acceptance before operation. |

These decisions preserve Report 29's existing epoch-bearing key grammar and numeric limits. IDEM-G01–G03
are mandatory conditions of the approved architecture. CORE-D01–D08 are now owner-approved at
architecture level subject to their recorded corrections and dependencies; this does not constitute
exact schema acceptance, implementation, or live catalog compatibility. Existing operational
blockers and §13 gates remain in force.

## 16. PERS-E1 — relational core architecture and CORE-D register

PERS-E1 consolidates PERS-C04, PERS-C05, PERS-C08 and PERS-C09. The owner selected Option A and
approved CORE-D01–D08 subject to the established CORE-R01–R10, REL-F01–F03 corrections and their
dependencies. This accepts the relational architecture direction; it does **not** approve an exact
final table/column/type/constraint specification, migration, compatibility claim or live catalog
state. The definitive schema must still be reviewed against committed models and migrations under
CORE-D08/PERS-C13. No historical timestamp or authority evidence may be fabricated to satisfy a
constraint.

The E1 architecture preserves: a discriminated-union source-binding relation with one row per
document or repository file; task-class cardinality and common repository/commit enforcement for
source-code analysis; strict legacy versus new API v1 idempotency separation; scoped composite
foreign keys and forced RLS; controlled lifecycle/result/cancellation/dispatch mutations; immutable
result identity with separately controlled availability and verification; same-task cancellation,
dispatch and execution references; commit-ordered project pagination counters; quota and unresolved
outcome protections; and retention/hold dependencies. REL-F01 requires cancellation dispatch and
execution references to identify the same dispatch/execution relationship. REL-F02 separates
disclosure expiry from physical deletion. REL-F03 requires legacy terminal-timestamp preflight and
forbids invented historical values. PERS-C06/C07/C11 idempotency, epoch and retention details are
completed by E2 in §15.

| Stable decision | Original meaning, preserved | Established corrections/dependencies |
|---|---|---|
| **CORE-D01** | Schema baseline. | CORE-R01 request-schema/submission-digest versions; CORE-R02 terminal timestamp consistency and immutable task ownership; CORE-R08 project commit-sequence relation; CORE-R10 scoped FKs/RLS; REL-F03 timestamp preflight. Exact schema acceptance remains pending. |
| **CORE-D02** | Source-binding union. | CORE-R03 duplicate prevention, Git blob identity, content type and ACL validity; task-class cardinality and common repository/commit. |
| **CORE-D03** | Legacy and API v1 separation. | CORE-R09 live/tombstone split, nullable task reference after tombstoning, epoch-retirement expiry; no raw idempotency-key persistence for new API v1. |
| **CORE-D04** | Transaction lock order. | CORE-R04 unique claim IDs, completed dispatch and unresolved-dispatch uniqueness; CORE-R05 same-task references; CORE-R08 serialized counter allocation; REL-F01 same dispatch/execution relationship. |
| **CORE-D05** | Freshness and abort behavior. | CORE-R03 ACL validity evidence; CORE-R05 cancellation resolution evidence; fail-closed stale/unavailable authority and incomplete outcomes. |
| **CORE-D06** | Quotas and recovery. | CORE-R08 commit sequencing and recovery-safe allocation; CORE-R09 epoch-retirement and unresolved/hold retention; request-rate charge and capacity behavior in E2. |
| **CORE-D07** | Results and verification. | CORE-R06 availability/withholding/expiry/reference removal; CORE-R07 result digest, verifier and criteria binding; REL-F02 disclosure expiry versus physical deletion. |
| **CORE-D08** | Compatibility evidence. | CORE-R02 legacy timestamp preflight; CORE-R10 forced RLS and controlled mutations; committed model/migration evidence before separately authorized live catalog verification. |

CORE-R01–R10 and REL-F01–F03 retain their identifiers and meanings in Report 31. PERS-S02-D01–D11
remain independent. Approval here does not reopen or change them.

## 17. PERS-E3 — privileges, generalized audit and migration acceptance

PERS-E3 consolidates PERS-C10, PERS-C12 and PERS-C13. The owner selected Option A and approved
PERS-E3-D01–D09 and E3-F01–F06 at architecture level. Implementation, migration and operational
acceptance remain pending. The approval authorizes no direct database operation or service
activation.

| Approved refinement | Requirement recorded |
|---|---|
| **E3-F01** | Exact role inventory, including the specialized `ent3_backup` exception and separation of service principals, non-login capability/function-owner roles and migration identity. |
| **E3-F02** | Exact role/table/column/function privilege matrix, including effective privilege, inheritance and function-overload boundaries. |
| **E3-F03** | Legitimate append-only authority-mutation audit schema with atomicity, scope, revision and evidence constraints. |
| **E3-F04** | Compatibility against committed repository models and migration history without claiming live-catalog verification. |
| **E3-F05** | Secure additive migration and grant ordering with no partially open mutation path. |
| **E3-F06** | Explicit security-boundary acceptance tests for RLS, roles, direct DML, definer functions, audit, backup and cross-scope access. |

### 17.1 Role, table, column and function privilege boundary

For all current and future application relations, revoke direct runtime DML and broad `SELECT ON ALL
TABLES` grants. Runtime roles call fixed, scoped operations; read paths expose only necessary
projection columns. Application, identity synchronization, worker, verifier, recovery, outbox,
retention and audit-reader principals do not own protected tables or bypass RLS. `ent3_backup` is
the single specialized read-only `BYPASSRLS` exception defined below. Maintain the existing
separate `ent3_migrator` boundary; it is not a service identity.

| Principal | Relation/column access | Exact capability boundary |
|---|---|---|
| `ent3_app` | No direct table privileges. No blanket table reads. | `EXECUTE` only on exact signatures of `ent3.api_submit_task`, `api_cancel_task`, `api_list_tasks`, `api_read_task`, and `api_prepare_result_disclosure`. |
| `ent3_identity_sync` | No direct writes to tenants, projects, principals, memberships, policy versions or approver authority. | `EXECUTE` only on controlled `ent3.identity_sync_principal`, `identity_sync_membership`, `identity_sync_policy`, and `identity_sync_approver_authority` signatures. |
| `ent3_worker_service` | No direct task/execution/dispatch/result DML. | `EXECUTE` only on `ent3.worker_claim_task`, `worker_accept_claim`, `worker_mark_started`, `worker_finish_attempt`, `worker_acknowledge_cancellation`, and `worker_reconcile_outcome`. |
| `ent3_verifier_service` | No direct table privileges. | `EXECUTE` only on `ent3.verifier_publish_evidence`, bound to immutable result digest, verifier version and criteria version. |
| `ent3_recovery_service` | No direct protected-table DML or capability-role membership. | Exact signatures only: `ent3.lock_recovery_state`, `record_recovery_transition`, `apply_recovery_transition`, `consume_approval`, `reconcile_approval_consumption`, `verify_recovery_transition`, `recovery_activation_ready`. |
| `ent3_outbox_dispatcher` | No direct task/event writes or arbitrary outbox mutation. | `EXECUTE` only on `ent3.outbox_claim` and `outbox_record_delivery`; existing role/login compatibility remains a provisioning blocker. |
| `ent3_retention_service` | No direct deletes or hold writes. | `EXECUTE` only on `ent3.retention_evaluate` and `retention_purge_eligible`; hold creation/release remains a separately authorized function. |
| `ent3_audit_reader` | No direct table privileges. | `EXECUTE` only on scoped, minimized `ent3.audit_read_projection`; no mutation functions. |
| `ent3_backup` | Dedicated `LOGIN`, `NOINHERIT`, **read-only `BYPASSRLS` exception**: `CONNECT` only to the approved backup database, schema `USAGE`, and `SELECT` only on approved dump tables/sequences. No application mutation privileges, sensitive application-function execution, ownership, or runtime/capability-role memberships. | Separate backup capability only, subject to Report 19 backup gates. Verify the effective privilege graph and that its bypass cannot be used for application writes or role assumption. |
| `ent3_migrator` | DDL and object ownership only through controlled migration process. | No API/service login or runtime membership. |

The effective grant matrix is therefore: `PUBLIC` receives no schema `CREATE`, table/sequence
privileges or sensitive-function execution; all application service principals above receive no
direct table DML; the listed exact function signatures are the only application capabilities;
non-login function-owner roles receive only required column privileges on relations used by their
functions; and `ent3_backup` alone receives read-only `SELECT` on approved dump relations/sequences
with `BYPASSRLS`. `ent3_backup` receives no `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, table ownership,
sensitive-function `EXECUTE`, or membership in any runtime/capability/function-owner role. No other
principal has `BYPASSRLS`. Function grants never apply to unspecified overloads.

Use dedicated `NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`, non-table-owner function roles. The
proposed complete inventory is: service principals `ent3_app`, `ent3_identity_sync`,
`ent3_worker_service`, `ent3_verifier_service`, `ent3_recovery_service`, `ent3_outbox_dispatcher`,
`ent3_retention_service`, and the isolated `ent3_backup`; migration principal `ent3_migrator`; and
non-login capability/function-owner roles `ent3_api_ops`, `ent3_authority_mutator`,
`ent3_worker_ops`, `ent3_verifier_ops`, `ent3_approval_mutator`, `ent3_audit_writer`,
`ent3_audit_reader`, `ent3_recovery_ops`, `ent3_retention`, `ent3_recovery`,
`ent3_global_event_reader`, and `ent3_global_event_writer`. Existing names are preserved; new
service/function-owner roles are proposed additions. `ent3_backup` is not a member of, and grants
no membership in, any application capability role. Grant each function owner only the columns needed
by its fixed `SECURITY DEFINER` functions: the API mutator may set task
creation fields and approved lifecycle/cancellation fields but cannot change tenant, project,
submitter or immutable source identity; worker functions may update only assigned execution,
dispatch and cancellation-evidence fields; verifier functions may insert verification evidence but
cannot alter immutable result identity; retention functions may remove only eligible payload
references/rows after all hold and unresolved-outcome checks. Authority functions are limited to the
approved revision and state columns for their own scoped authority relation. Exact relation names
and physical column grants are frozen only after the E1 schema is accepted; inventing grants against
unapproved schema names would be unsafe.

Every definer function uses a fixed hardened `search_path`, fully qualified object names,
`row_security = on`, strict caller/scope/revision validation, no dynamic SQL, exact overload ACLs,
and `PUBLIC` execution revoked. Force RLS on all scoped relations. Verify inherited memberships,
role flags, ownership, table/column ACLs, `PUBLIC` grants, default privileges and all callable
function overloads during static and isolated acceptance. Runtime roles cannot `SET ROLE` to a
function owner.

### 17.2 Generalized audit and compatibility

Keep authorization decisions, authority mutations, disclosure preparation and observed delivery as
distinct evidence. Use the existing `security_audit_events` only where its current allowed outcomes,
scope rules and bounded `safe_fields` semantics fit. Do not overload `approval_transitions`, invent
approval IDs, or imply that an audit row proves network receipt.

PERS-S02 authority mutation evidence uses the proposed append-only relation
`authority_mutation_audit` with this exact architecture schema:

| Column | Proposed PostgreSQL type/nullability | Constraint or purpose |
|---|---|---|
| `event_id` | `uuid NOT NULL` | Primary key, generated before mutation. |
| `tenant_id`, `project_id` | `uuid NULL` | Both null or both non-null; scoped project FK when present. |
| `actor_kind` | `text NOT NULL` | Check: `human`, `workload`, or `service`. |
| `actor_principal_id` | `text NULL` | Complete issuer-qualified canonical UTF-8 stable principal when a principal acts. |
| `actor_service` | `text NOT NULL` | Authenticated service identity for sync/system actions; no credential material. |
| `authority_stream` | `text NOT NULL` | Check: `principal`, `membership`, `approver_authority`, `policy`, or `identity_revocation`. |
| `target_id` | `text NOT NULL` | Canonical scoped subject/authority target. |
| `mutation_kind` | `text NOT NULL` | Bounded approved mutation identifier; no free-form claims. |
| `external_revision_order` | `bigint NOT NULL` | Nonnegative monotonic source revision order. |
| `canonical_evidence_digest` | `bytea NOT NULL` | Exactly 32 bytes; authenticates canonical evidence without storing raw claims/tokens. |
| `old_local_row_version` | `bigint NULL` | Nonnegative when present; null only for a first insertion. |
| `new_local_row_version` | `bigint NOT NULL` | Nonnegative local database row version. |
| `outcome` | `text NOT NULL` | Check: `applied` or `identical_replay`; rejected attempts use the existing authorization/security audit path. |
| `correlation_id` | `text NOT NULL` | Bounded request/operation correlation. |
| `event_schema_version` | `smallint NOT NULL DEFAULT 1` | Positive version. |
| `occurred_at`, `recorded_at` | `timestamptz NOT NULL` | Source decision time and database recording time. |

Add a unique key on `(authority_stream, target_id, external_revision_order)`; identical
revision/digest replay is a no-op, while same-revision/different-digest conflicts and rolls back.
Scope pair, FK, digest length, revision/version nonnegative and outcome checks are database
constraints. Enable and force RLS; permit only the controlled authority mutator to insert. Deny
`UPDATE`, `DELETE` and `TRUNCATE`; mutation and audit insert share one transaction, so audit failure
rolls back the authority change. Do not add approval IDs or fabricated approval transitions.

API authorization and protected-disclosure evidence commits before any protected response bytes.
No raw credentials, keys, tokens, source payloads or result bytes enter audit evidence. Delivery
observations are recorded separately. The existing `security_audit_events` relation remains
compatible and is not repurposed for authority state transitions. T03-D13 remains unresolved: no
lifecycle-event/outbox schema, event type or provenance is inferred. If a lifecycle event/outbox
entry is also required, that part requires separate T03-D13 approval. PERS-S02 depends on this
approved atomic mutation-audit schema, not on fabricated event provenance.

### 17.3 Additive migration and acceptance sequence

1. Reconcile `src/ent3/persistence/models.py` and the complete committed `migrations/versions/`
   chain against approved E1/E2 schemas. Specifically preserve approval, recovery, audit, event,
   outbox, retention and role/RLS meanings established by migrations including
   `2273b491df51_secure_persistence_roles_and_row_.py`, `8d3f0b2a1c74_atomic_recovery_approval_consumption.py`,
   `ad4c2b9e6f10_controlled_recovery_transitions.py`, and
   `e9c4a71d6b20_force_lifecycle_event_rls.py`. Document legacy-data and constraint preconditions,
   including terminal timestamps; no fabricated backfill.
2. With protected services disabled, add only approved relations, columns, keys, indexes and
   constraints, including `authority_mutation_audit`; enable and force RLS and install policies
   before granting any service access. Preserve legacy/API v1 and existing approval/recovery
   meanings. Do not rekey historical HMACs without raw input.
3. Create fixed definer functions owned by dedicated non-login roles; fully qualify names, harden
   `search_path`, set `row_security = on`, validate `session_user` and scope, and revoke execution
   from `PUBLIC` and all services while installing them. No dynamic SQL or unreviewed overloads.
4. In the same controlled migration/maintenance boundary, revoke broad direct table/column grants,
   all direct runtime DML, `PUBLIC` rights, inherited bypass paths and default function execution;
   grant only the reviewed column rights to non-login function owners and exact function signatures
   to service principals. Preserve the specialized read-only `ent3_backup` BYPASSRLS grant without
   application mutation, sensitive function execution or role memberships. Keep services disabled
   until post-migration effective-privilege verification succeeds.
5. Connect atomic mutation/disclosure boundaries without inferring T03-D13 event fields; run static
   compatibility review and, after separate authorization, fresh-install and upgrade acceptance in
   a disposable isolated database.
6. Require separate operational preflight before permanent provisioning or production migration.

Acceptance includes role/column/function ACL enumeration; RLS scope and bypass probes; failure
atomicity for mutation plus audit; audit-before-disclosure; PERS-S02 races in both transaction
orders; E2 epoch/keyset fencing and restore; E1 FK/state/sequence/dispatch/result invariants; quota
concurrency; retention holds; and regressions for existing approval, recovery, audit, outbox and
RLS behavior. Explicit security-boundary cases include: API/worker/verifier/sync/recovery/retention
direct DML denied; wrong-scope function calls denied; `PUBLIC` and inherited-role function execution
denied; function-owner login and `SET ROLE` denied; definer search-path injection defeated; forced
RLS effective; audit failure rolls back authority mutation; and `ent3_backup` can read only through
its approved backup capability while application DML, sensitive function execution and runtime
capability membership are denied. No tests or database operations are authorized or performed here.

## 18. Consolidated IMP-01–IMP-08 implementation backlog

All eight packages are owner-approved backlog items. This register defines boundaries and
acceptance; it does not claim implementation completion. Each package still requires its applicable
execution authorization, and operational gates remain separate.

| Package | Deliverables | Dependencies | Acceptance criteria | Authorization boundary |
|---|---|---|---|---|
| **IMP-01 — Request schemas, validation and canonical encoding** | Strict Pydantic request/response DTOs; exact task-class validation; Report 29 key grammar; canonical request bytes/digest versioning; HMAC namespace codec with injected key provider. | Approved T04 contracts, PERS-E2 and CORE-D02 source binding; Pydantic already present. | Reject unknown/duplicate/invalid fields and malformed keys; canonical encoding is deterministic and domain-separated; exactly 32 decoded random bytes; issuer-qualified principal and epoch bound; no raw key logging/persistence; unit tests pass. | No routes, DB, key provisioning, external key custody or API exposure. First bounded package proposal in §19. |
| **IMP-02 — Provider-neutral source interfaces and synthetic adapters** | Typed document/repository interfaces, immutable source/ACL evidence models, content integrity contract, deterministic synthetic adapters. | PERS-C03-D01–D12, IMP-01 typed inputs, CORE-D02; no production provider credentials. | Exact version/commit and Git blob identity preserved; content type/length/digest and ACL evidence validated; duplicate/cross-scope/unsupported source rejected; synthetic adapters deterministic and make no network calls. | No real provider adapters, live credentials, repository code execution, persistent source snapshots or DB writes. First bounded package proposal in §19. |
| **IMP-03 — Task lifecycle domain logic** | Pure task/dispatch/cancellation/result/verification transition services and invariant checks. | E1/CORE-D01–D07 exact schema decision; IMP-01/02; P01-T05 boundary. | All allowed/forbidden edges, terminal immutability, row versions, fences, unresolved outcomes and REL-F01–F03 semantics enforced by domain tests. | No migrations, worker execution or operational dispatch. |
| **IMP-04 — PERS-S02 security remediation** | Controlled authority functions, monotonic external revisions/high-water reconciliation, advisory fencing, mutation audit and bounded recovery client. | PERS-S02-D01–D11, S02-C/F, PERS-C12 audit decision; T03-D13 only for separately proposed lifecycle events. | Baseline defect reproduced separately; both-order remediated tests serialize principal/membership/policy/authority mutation versus grant/consume; stale/conflicting evidence denies; audit rollback; five-second absolute recovery deadline; fail-closed recovery. | Approval-dependent operations remain disabled until isolated acceptance and operational gates. |
| **IMP-05 — Relational models and additive migrations** | ORM models and additive schema/function/RLS/grant migrations for approved E1/E2/E3 relations. | Exact CORE schema acceptance; IMP-03 invariants; IMP-04 controlled mutation/audit compatibility; backup gate before operational migration. | Static compatibility with committed models/history; preflight legacy rows; no fabricated timestamps or provenance; fresh/upgrade isolated migrations pass; constraints and grants match approved spec. | Migration authoring/execution and live catalog access require separate authorization; no operational application here. |
| **IMP-06 — FastAPI routes and authorization integration** | Five T04 routes, identity/policy/source ACL integration, scoped SQL unit-of-work, quotas, durable audit-before-disclosure. | IMP-01–05 as applicable; PERS-S02 for all authority-dependent operations; PERS-C10/C12; FastAPI dependency review (not currently declared in `pyproject.toml`). | Contract HTTP/status/concealment, authorization races, replay/quota behavior, audit ordering and result stream boundaries pass isolated acceptance. | No exposure, deployment, approval-dependent operation or production identity integration before gates. |
| **IMP-07 — Isolated API integration and regression** | Disposable test harness, API/database integration, migration-upgrade and end-to-end regression evidence. | IMP-01–06; authorized isolated PostgreSQL and synthetic authorities/providers. | Full approved contract matrix passes; existing approved security evidence outside affected scope preserved; no `ent3_dev` or persistent DB. | Test/DB execution requires separate authorization; no operational acceptance inferred. |
| **IMP-08 — P01-T05 worker execution integration** | Worker claim/accept/start, fencing, cancellation delivery/ack, result publication/verification handoff, unknown-outcome reconciliation. | IMP-03/05; P01-T05 contracts; IMP-04 current-authority serialization; verifier and outbox roles. | Stale generations cannot publish/select results; cancellation and unknown outcomes follow evidence rules; idempotent worker effects and recovery regressions pass isolated acceptance. | Worker operation, external effects and production credentials remain disabled absent separate approval. |

## 19. First bounded implementation authorization package — IMP-01 and IMP-02

The owner approved IMP-01/02 prioritization and preparation as the first bounded package. This
approval covers the package boundary and proposed inventory only; source implementation requires
separate authorization. The present task remains documentation-only, so no source files or tests are
created or run. Proposed targets are additive and subject to normal implementation review.

| Package | Proposed source files | Proposed unit tests | Dependencies and bounded scope |
|---|---|---|---|
| **IMP-01** | `src/ent3/api/__init__.py`; `src/ent3/api/schemas.py`; `src/ent3/api/canonical.py`; `src/ent3/api/idempotency.py`. | `tests/unit/api/test_schemas.py`; `tests/unit/api/test_canonical.py`; `tests/unit/api/test_idempotency.py`. | Use existing Pydantic 2 and Python stdlib only. Implement DTOs, strict validators, canonical bytes and pure HMAC calculation behind an injected key-provider protocol. Test grammar boundaries, malformed/noncanonical base64url, exactly 32 decoded bytes, issuer-qualified namespace separation, epoch/operation/API-version separation, digest-version stability and request-field rejection. Test HMAC with disposable in-memory test keys only. |
| **IMP-02** | `src/ent3/sources/__init__.py`; `src/ent3/sources/contracts.py`; `src/ent3/sources/models.py`; `src/ent3/sources/synthetic.py`. | `tests/unit/sources/test_models.py`; `tests/unit/sources/test_contracts.py`; `tests/unit/sources/test_synthetic.py`. | Use `typing.Protocol`, existing Pydantic and stdlib hashing. Define bounded document/repository resolution, ACL evidence and immutable content interfaces; synthetic fixtures only. Test regular-file/Git commit/blob identity, content type, size/digest checks, ACL expiry/invalidity, duplicate binding and cross-scope rejection. No network calls or provider credentials. |

Explicit exclusions for this first package: FastAPI routes or dependency changes; database models,
SQL, migrations, direct database access or role changes; persistent idempotency/key material; actual
HMAC key provisioning or rotation; epoch authority/admission fencing; authorization-policy decisions;
real source-provider clients; worker execution; verifier deployment; external effects; staging,
commit, push or service activation. Unit tests listed here are proposed acceptance evidence and have
not been run.

## 20. Preserved security evidence and operational blockers

Report 31 remains unchanged and continues to hold the PERS-S02 source-level defect evidence,
provisional HIGH severity, lock-order analysis, remediation requirements and separate baseline
reproduction/regression plans. Approval of this backlog does not mark the defect reproduced or
remediated. Approval-dependent operations remain disabled.

T03-D13 provenance remains unresolved. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING** and
operational backups remain disabled. Existing blockers remain: permanent database role/ACL/HBA
provisioning and migration; `ent3_outbox_dispatcher` role/login compatibility; STOR-07–STOR-12 and
MNT-I04B; owner-controlled age-key custody; encrypted pre-migration backup and independently
validated restoration; DB-A14; operational identity, membership, policy, source-ACL, approval and
audit integration; worker/API integration; deployment and service-activation authorization. No
implementation, migration, test, database operation, infrastructure change or activation is
claimed by this architecture checkpoint.
