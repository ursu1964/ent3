# P01-T04-D — API and Task Lifecycle Contract

- Project: ENT3
- Task: P01-T04-D
- Approved source baseline: `b8d8416fb6fb1839e0eb39792ac5f78f58214261`
- Status: **APPLICATION ARCHITECTURE AND DEVELOPMENT SETTINGS APPROVED; IMPLEMENTATION AND OPERATIONAL USE NOT AUTHORIZED**
- Companion specification: [`P01-T04.md`](../../specifications/ai_factory_vnext/P01-T04.md)
- Identity contract: [`28_P01_T04_IDENTITY_AUTHENTICATION_CONTRACT.md`](28_P01_T04_IDENTITY_AUTHENTICATION_CONTRACT.md)
- Decision status: APP-D01–D15 approved at design level. T04-D01–D14 and ID-D01–D17 are preserved unchanged.

## 1. Purpose and status boundary

This report consolidates the approved P01-T04 application contract: the versioned task API, strict
MVP schemas, task and worker lifecycle, cancellation, idempotency, results, HTTP behavior, pagination,
resource budgets, authority checks, persistence invariants, and future acceptance evidence. It
records design decisions; it does not claim that these API endpoints, transitions, limits, or
protections are implemented, tested, deployed, or operationally accepted.

Architecture is Option A: a modular application API with a distinct P01-T05 worker execution
boundary. Initial API exposure is loopback-only isolated development and requires its own separate
authorization. External state-changing actions and untrusted tool execution remain disabled. The
five task classes remain the approved read-only MVP classes, subject to the source-version and data
eligibility constraints in this contract.

Design approval is not implementation, installation, identity-provider deployment, database,
migration, service activation, network exposure, operational backup, or runtime authorization.

## 2. Scope and preserved requirements

The contract preserves:

- T04-D01–D14 and ID-D01–D17 without renumbering or duplicate decisions.
- DA-001 **OPEN**, DA-002 **DEFERRED**, DA-003 **DEFERRED**, T01-D12 pending, and T03-D13 exact
  event-schema approval pending.
- P01-T01’s five read-only MVP task classes and approved development retention constraints.
- P01-T02’s human/workload distinction, trusted process-local principal, default-deny policy, and
  identity/revocation freshness requirements.
- P01-T03’s tenant isolation, event/outbox/audit provenance and retention invariants.
- P01-T05 as the distinct owner of dispatch, execution, retry, worker cancellation and cleanup.

Operational blockers remain: P01-T03 is **PARTIAL — ACCEPTANCE PENDING**; MNT-I04B is pending;
STOR-07–12 remain deferred; operational backups remain disabled; and encrypted backup plus isolated
restoration must be accepted before permanent database role, ACL, HBA or operational migration
changes. No claim is made that operational G2 has passed. Separately authorized isolated persistence
development and migration tests may proceed without operational G2 acceptance, using disposable
infrastructure and synthetic data only.

## 3. API contract

### 3.1 Versioned endpoints and operation identifiers

The API version is `v1`. The version is included in request-digest canonicalization, cursor binding,
audit evidence and compatibility decisions. Tenant and project scope are explicit path parameters
and must match current authoritative membership.

| Method and path | Stable operation ID | Contract |
|---|---|---|
| `POST /v1/tenants/{tenant_id}/projects/{project_id}/tasks` | `task.submit` | Strict task creation, idempotency and `202` acceptance. |
| `GET /v1/tenants/{tenant_id}/projects/{project_id}/tasks` | `task.list` | Authorized keyset-paginated task listing. |
| `GET /v1/tenants/{tenant_id}/projects/{project_id}/tasks/{task_id}` | `task.read` | Lifecycle and availability metadata; never embeds result content. |
| `PUT /v1/tenants/{tenant_id}/projects/{project_id}/tasks/{task_id}/cancellation` | `task.cancel` | Durable cancellation intent or provably pre-dispatch cancellation. |
| `GET /v1/tenants/{tenant_id}/projects/{project_id}/tasks/{task_id}/result` | `task.result.read` | Authorized, available and unexpired result within strict bounds. |

These are API/policy operation identifiers. They require an explicit mapping to policy authorization;
they do not silently reuse unrelated document actions. Loopback-only isolated development remains
subject to separate exposure authorization. No network exposure or activation is authorized here.

### 3.2 Common request and response rules

Requests use UTF-8 JSON, reject duplicate object keys and unknown fields, and use closed schemas with
no caller-controlled tenant, project, classification, policy decision, provider, model, approval,
execution limit or worker identity. Classification and policy are resolved from trusted server-side
state. Resource references must resolve in the route scope.

Submission body has exactly:

```json
{
  "schema_version": "1.0",
  "task_type": "one of the five task types below",
  "input": "the closed schema for that type"
}
```

Submission response schema:

```json
{
  "task_id": "UUID",
  "task_status": "submitted | queued | running | outcome_unknown | succeeded | failed | cancelled",
  "status_url": "relative URL under the same tenant/project scope",
  "result_url": "relative URL under the same tenant/project scope",
  "created_at": "RFC 3339 UTC timestamp"
}
```

Task status response schema:

```json
{
  "task_id": "UUID",
  "task_status": "submitted | queued | running | outcome_unknown | succeeded | failed | cancelled",
  "execution_status": "null or created | planning | running | outcome_unknown | succeeded | failed | cancelled",
  "result_status": "not_ready | available | unavailable | expired | withheld",
  "result_verification": "not_evaluated | verified | rejected | inconclusive | not_applicable",
  "effect_verification": "not_applicable | unverified | verified | rejected",
  "created_at": "RFC 3339 UTC timestamp",
  "updated_at": "RFC 3339 UTC timestamp",
  "terminal_at": "null or RFC 3339 UTC timestamp"
}
```

No payload, token, internal path, provider diagnostic, SQL error, secret, or cross-scope existence
detail is included in these responses.

### 3.3 Exact MVP input and output schemas

The following are the approved design schemas. Each request must include the required immutable
`version_id` field for every resource. The server verifies that the version is authorized and resolves
it to the immutable source representation and content digest during submission. A mutable `current`
alias is not accepted by these schemas; supporting alias resolution would require a separately
versioned contract. Subsequent execution and evidence use the exact persisted immutable binding.

Common types:

```text
ResourceVersion = {
  resource_id: UUID,
  version_id: UUID,              # immutable source version
  content_sha256: lowercase 64-hex digest # server-resolved and persisted
}
EvidenceRef = {
  resource_id: UUID,
  version_id: UUID,
  content_sha256: lowercase 64-hex digest,
  start_byte: integer,           # zero-based, inclusive
  end_byte: integer              # exclusive; start_byte < end_byte <= source byte length
}
```

The digest is server-resolved evidence, not a caller assertion. Evidence offsets refer to the exact
version’s UTF-8 byte representation. A displayed line range, where supplied, is derived from that
same content, is one-based and inclusive, and is not interchangeable with byte offsets.

| Task type | Exact `input` fields | Exact successful `result` fields |
|---|---|---|
| `document_analysis` | `{source: {resource_id: UUID, version_id: UUID}, question: string}` | `{answer: string, evidence: EvidenceRef[]}` |
| `summarization` | `{source: {resource_id: UUID, version_id: UUID}, style: "concise" \| "detailed" \| "bullet_points"}` | `{summary: string, evidence: EvidenceRef[]}` |
| `structured_extraction` | `{source: {resource_id: UUID, version_id: UUID}, fields: [{name: string, value_type: "string" \| "number" \| "boolean" \| "date"}]}` | `{fields: [{name: string, status: "found" \| "not_found" \| "ambiguous", value: string \| number \| boolean \| null, evidence: EvidenceRef[]}]}` |
| `reasoning` | `{sources: [{resource_id: UUID, version_id: UUID}], question: string}` | `{answer: string, evidence: EvidenceRef[]}`; no chain-of-thought field |
| `source_code_analysis` | `{repository_id: UUID, revision: immutable Git commit ID, paths: string[], question: string}` | `{findings: [{path: string, start_line: integer, end_line: integer, severity: "info" \| "low" \| "medium" \| "high", summary: string, evidence: string}]}` |

Extraction `date` values use RFC 3339 full-date `YYYY-MM-DD`; numbers are finite JSON numbers.
Field names are unique and 1–64 UTF-8 bytes; there are 1–50 extraction fields. Each scalar
extraction value is at most 4,096 UTF-8 bytes when serialized. Questions are at most 4,000 UTF-8
bytes. A request may refer to at most 20 resources and source-code analysis at most 20 paths; each
path is at most 512 bytes, repository-relative, normalized, and contains no absolute prefix or
traversal component. The repository revision is a full immutable commit identifier, not a branch or
mutable tag. Evidence ranges must be nonempty and within the immutable source length. Unknown,
duplicate or cross-scope fields/references are rejected.

No task may select a model/provider. External providers remain disabled; local model use is limited
to synthetic or explicitly approved non-sensitive data under existing policy. State-changing task
classes and untrusted tool/code execution remain denied.

## 4. Lifecycle, dispatch and reconciliation

### 4.1 Task transition matrix

`outcome_unknown` is explicitly selected as a task-level reconciliation state. It is not a synonym
for failure and is not terminal. Existing persistence constraints do not currently include this task
state; implementation requires an additive, compatibility-reviewed migration.

| From → To | Actor | Required guard/evidence |
|---|---|---|
| absent → `submitted` | API | Fresh authorization; immutable source binding; task, audit, event and outbox transaction succeeds. |
| `submitted` → `queued` | Scheduler/dispatcher | Durable queue intent; state/event version updated atomically. |
| `submitted`/`queued` → `cancelled` | API | Serialized race proves no dispatch claim exists; cancellation commits before claim. |
| `submitted`/`queued` → `failed` | Scheduler/dispatcher | Known pre-execution terminal failure with reason evidence. |
| `queued` → `running` | Worker | Claim, acceptance, fresh policy/authority checks and execution start are durably recorded. |
| `running` → `succeeded` | Worker | Execution completed. A result reference may be recorded if one exists; task completion does not require a result, result reference, or result availability and does not imply correctness or effect verification. |
| `running` → `failed` | Worker | Failure is known, not merely inferred from timeout or missing acknowledgment. |
| `running` → `cancelled` | Worker | Stop is confirmed and the outcome is known. Cancellation intent alone is insufficient. |
| `running` → `outcome_unknown` | Worker/reconciler | Execution may have occurred but evidence cannot establish the outcome. |
| `queued` → `cancelled` | Worker | A dispatch claim/acceptance exists, but worker evidence proves invocation did not occur and cancellation won; corresponding `created`/`planning` execution is cancelled under the same guard. |
| `queued` → `outcome_unknown` | Worker/reconciler | A claim/acceptance exists and invocation may have occurred, but evidence is insufficient; corresponding `created`/`planning` execution becomes `outcome_unknown` only when invocation cannot be ruled out. |
| `outcome_unknown` → `succeeded`/`failed`/`cancelled` | Reconciler | Independent evidence resolves the outcome; record source, time, actor and decision. |
| terminal → any different state | None | Prohibited. Corrections require a new explicit recovery/audit operation, never silent reopening. |

### 4.2 Dispatch state and evidence

Dispatch is separate from task, execution, outbox and action-attempt states.

| Dispatch phase | Meaning | Required evidence |
|---|---|---|
| `unclaimed` | No worker owns the task. | No claim record. |
| `claimed` | A dispatcher has reserved it. | Durable claim lease, unique claim ID and monotonically increasing fencing generation. |
| `accepted` | A named worker acknowledged the claim. | Worker identity, claim ID and fencing generation persisted. |
| `pre_invocation` | Worker passed its final checks and is about to invoke work. | Durable marker written before the invocation boundary. It is not proof that invocation occurred. |
| `invocation_observed` | Invocation was actually observed/acknowledged by the operation boundary. | Provider/operation evidence, when available. Absence of this marker is not proof of no invocation. |
| `released` | Claim ended without invocation. | Worker proves no invocation occurred; lease expiry alone is insufficient. |

Outbox `leased` or `published` never proves claim, acceptance or start. An expired claim cannot be
reissued while the previous worker may still act. Fencing generations protect only state/resources
that validate the generation. They cannot stop a stale worker from affecting a non-cooperating
external system. Do not claim fencing protects such systems.

### 4.3 Post-claim/pre-invocation edges

After claim, cancellation is a durable request. Before invocation, the worker may confirm
`cancelled` only if it can prove no operation started. A known non-invoking failure becomes
`failed` if cancellation did not win; if cancellation won, it becomes `cancelled`. If the worker
crashes, disconnects, or cannot establish whether invocation occurred, the task becomes
`outcome_unknown`. No claim-expiry, missing marker or lost acknowledgment implies non-execution.

After invocation, cancellation remains a request until the worker confirms stop and a known outcome.
A known terminal error may be `failed`; an uncertain result is `outcome_unknown`. Unknown outcomes
block automatic retries that could duplicate an operation. In this read-only MVP, duplicate inference
or disclosure can still be harmful even though external state-changing tasks are disabled.

### 4.4 Execution transition matrix

| From → To | Guard |
|---|---|
| absent → `created` | Durable task linkage and attempt identity. |
| `created` → `planning` | Worker has accepted a valid claim. |
| `planning` → `running` | Fresh identity/policy validation and durable start boundary before invocation. |
| `created`/`planning` → `cancelled` | Pre-claim or post-claim evidence proves invocation did not occur and cancellation won. |
| `created`/`planning` → `failed` | Known pre-invocation failure and cancellation did not win. |
| `created`/`planning` → `outcome_unknown` | Claim/acceptance exists and invocation may have occurred, but reliable evidence cannot establish whether it did. |
| `running` → `succeeded` | Known completion. |
| `running` → `failed` | Known failure. |
| `running` → `cancelled` | Stop and outcome known. |
| `running` → `outcome_unknown` | Operation may have happened but outcome is not established. |
| `outcome_unknown` → resolved state | Independent reconciliation evidence. |
| terminal → different terminal state | Prohibited. |

### 4.5 Action-attempt transition matrix

| From → To | Guard |
|---|---|
| absent → `proposed` | Attempt has scoped request digest and immutable resource versions. |
| `proposed` → `authorized`/`denied` | Fresh identity and policy decision; record policy version. |
| `authorized` → `started` | Revalidate at protected-operation boundary; persist start before invocation. |
| `authorized` → `cancelled` | Prove invocation did not begin. |
| `started` → `succeeded`/`failed`/`cancelled`/`outcome_unknown` | Evidence supports the selected outcome. |
| `outcome_unknown` → `reconciled` | Independent evidence and resolved outcome are recorded. |
| terminal → different state | Prohibited. |

## 5. Idempotency, tombstones and restoration

### 5.1 Namespace and key grammar

Submission idempotency uses an exact namespace:

```text
(tenant_id, project_id, stable_principal_id, operation_id, API_version, epoch)
```

The key is separate from the request digest. Its exact grammar is:

```regex
^e(0|[1-9][0-9]{0,18})\.([A-Za-z0-9_-]{43})$
```

The second component is the canonical unpadded base64url encoding of exactly 32 random bytes. Reject
padding, whitespace, alternate encoding, control characters, malformed epochs and retired epochs.
The complete key is at most 64 ASCII characters. A key is neither authorization nor a secret.

### 5.2 Digests and HMAC rotation

Maintain distinct values:

1. Namespace tuple above.
2. Key lookup digest: `HMAC-SHA-256(K_epoch, canonical_namespace || raw_random_key)`.
3. Request digest: versioned `SHA-256(canonical validated request)`, including operation, API/schema
   version, scope, task class and immutable source version/content digests, but excluding credential,
   token and idempotency-key bytes.

Store digest-key version with each lookup record. During rotation, lookup checks every digest-key
version still retained for a live epoch. Retain each HMAC key through that epoch’s tombstone window;
destroy it only after associated records have expired and all holds/unresolved outcomes are released.
Key loss before then makes safe duplicate detection impossible and must fail closed.

### 5.3 Retry, conflicts and ambiguous commit

- Same namespace/key and same request digest: return the original task reference and its originally
  persisted immutable source bindings after fresh authorization. Do not resolve mutable aliases or
  recapture source versions during replay.
- Same namespace/key with another digest: `409 idempotency_conflict`; do not disclose the prior
  request or result.
- Concurrent same-key submissions serialize to one durable task.
- If a commit acknowledgment is ambiguous, return sanitized `503`/`504`; resolve by namespace and
  digest before writing. Caller retries use the same key and epoch. Never blindly issue a new key.
- Historical responses and result access always require current authorization; possession of a key
  alone reveals nothing.

### 5.4 Epoch lifetime, rotation and restore

Normal epoch lifetime is **30 days**. Accept submissions only in the independently authoritative
current epoch. Retire the prior epoch permanently at rollover. Retain ordinary tombstones until
**90 days after epoch retirement**, then purge. Thus ordinary retention is bounded to at most 120
days. Unresolved outcomes and approved retention holds are exceptions and remain retained until
resolved/released.

The existing independent recovery-generation authority may detect rollback by comparing restored
database state with an independently verified generation high-water mark. Do not overload recovery
generation as the routine 30-day idempotency epoch; recovery state and API-key rotation have different
semantics. A separately authenticated monotonic idempotency-epoch authority is required, with the
recovery authority providing a rollback floor only if its reviewed interface supports it.

After any database restore, invalidate the pre-restore active epoch, including keys for submissions
lost in the restore. Before API or worker traffic resumes, independently advance the epoch beyond
the pre-restore epoch, persist/verify the advance outside the restored database, and reject any
restored epoch below the independent high-water mark. If the external authority is unavailable,
contradictory, or cannot prove advancement, remain unavailable. Never reactivate an old epoch or
infer safe advancement from restored database rows alone.

### 5.5 Cancellation PUT retries

Cancellation is a naturally idempotent `PUT`, not task-submission idempotency. It does not accept or
reuse the submission `Idempotency-Key`. Persist one durable cancellation intent per task, independent
of dispatch generation. A later dispatch generation inherits the same intent; generation changes
never clear it or create a second intent. Repeated authorized calls read and return the current
cancellation state without duplicating intent or events. The request body is empty. A future reason
field requires its own versioned contract; it cannot change an existing intent on retry.

## 6. Independent outcomes, results and effects

Maintain separate state dimensions:

- **Task outcome:** `submitted`, `queued`, `running`, `outcome_unknown`, `succeeded`, `failed`,
  `cancelled`.
- **Execution outcome:** `created`, `planning`, `running`, `outcome_unknown`, `succeeded`, `failed`,
  `cancelled`.
- **Result availability:** `not_ready`, `available`, `unavailable`, `expired`, `withheld`.
- **Result verification:** `not_evaluated`, `verified`, `rejected`, `inconclusive`,
  `not_applicable`.
- **Effect verification:** `not_applicable`, `unverified`, `verified`, `rejected`.

Execution success does not imply result availability or correctness. A result can be available and
rejected. Correctness does not prove an external effect. In the approved read-only MVP, effect
verification is `not_applicable`.

Result verification requires schema validity, task/scope binding, integrity digest, provenance and
task-class acceptance criteria. Evidence references must resolve to authorized immutable source
versions and valid offsets. Extraction output must match declared fields and value types. Model
self-assessment is not verification. Store the verifier/version and evidence reference where
verification is performed.

Task status never embeds result bytes. Every retrieval rechecks current caller, tenant/project,
membership, resource authorization, relevant policy, authority freshness and retention state.
Return only a result that is available, verified or explicitly allowed as unverified under an
approved contract, and unexpired. The approved MVP contract requires verification before a result
is labeled `verified`; it does not claim that all results are verified.

## 7. HTTP schemas, errors and retry semantics

All JSON objects are strict. Error responses use `application/problem+json`:

```json
{
  "type": "stable problem type URI",
  "title": "safe short title",
  "status": 409,
  "code": "stable_machine_code",
  "request_id": "opaque correlation ID"
}
```

Do not include SQL, stack traces, token claims, credentials, internal paths, provider details, source
payloads, or unauthorized resource identifiers.

| Condition | Status and response behavior |
|---|---|
| New submission | `202`; `Location`; exact submission response schema in §3.2. |
| Same-key/same-digest retry | `200`; same task reference, after current authorization. |
| Same key/different digest | `409 idempotency_conflict`. |
| Malformed JSON/header | `400`; unsupported media type `415`. |
| Request exceeds body limit | `413`. |
| Schema or semantic validation failure | `422`, field errors bounded and sanitized. |
| Missing/invalid authentication | `401`. |
| Authenticated denial | `403` only where existence disclosure is allowed; otherwise `404`. |
| Missing, cross-scope or unauthorized task/resource | Concealed `404` with indistinguishable safe response. |
| Cancellation before dispatch proven | `200`, `cancellation_status="cancelled"`. |
| Cancellation after claim | `202`, `cancellation_status="requested"`. |
| Repeated cancellation PUT while intent is pending | `202`, current `requested` state; no duplicate intent. |
| Repeated cancellation PUT after intent resolves | `200`, current cancellation/task state; no duplicate intent. |
| Cancellation on terminal task | `200`, `cancellation_status="already_terminal"`; no mutation. |
| Result still pending | `202`, `{ "status":"pending", "retry_after_seconds":n }`. |
| Terminal result unavailable, expired, withheld or missing | `410`, generic `{ "code":"result_unavailable" }` after authorization; otherwise concealed `404`. |
| Rate/quota exceeded | `429`, bounded `Retry-After`. |
| Authority/policy/persistence unavailable | `503`; fail closed. |
| Ambiguous submission commit/deadline | Sanitized `503`/`504`; retry only with the same submission key/epoch. |
| Ambiguous cancellation PUT/deadline | Sanitized `503`/`504`; retry the same `PUT` to the same task cancellation resource. Do not send a submission key. |

For results, `200` body is `{task_id, content_type, size_bytes, sha256,
verification_status, result}` and is subject to byte/deadline limits. Do not return partial data as a
complete successful representation. An expired epoch returns `410 idempotency_epoch_expired`; it
cannot create a task. A malformed epoch returns `400`; a conflict within an active epoch returns
`409`. These errors disclose no prior task state.

## 8. Pagination contract

Use keyset pagination ordered by `(created_at DESC, task_id DESC)`, with page size default **50** and
maximum **100**. `commit_seq` is an insertion-boundary filter, not an ordering key. Do not use offset
pagination.

To exclude transactions that began earlier but commit after page one, allocate `commit_seq` under a
per-tenant/project counter-row lock held through transaction commit. The task row and counter update
commit atomically. On the first page, capture the committed high-water mark from the same database
snapshot; every page filters `commit_seq <= high_water_mark` while ordering and continuing by
`(created_at, task_id)`. A later commit receives a larger value and remains outside the traversal even
if its transaction started earlier. This serializes submission commits per scope; performance must
be measured before implementation.

Cursor is opaque, integrity-protected, at most **4 KiB**, and expires after **15 minutes**. It binds
API version, authenticated principal, tenant/project, filters, order, last key and insertion
high-water mark. Reject tampered, expired, cross-principal/scope/filter cursors. The cursor does not
create a historical snapshot of mutable task status: later pages may show current row state; deleted
or expired rows may be omitted. This is an insertion-bounded traversal, not a full MVCC snapshot.

## 9. Approved API and parser settings

All values in this section are approved development/design settings; they are not claims of
implementation or operational enforcement.

| Setting | Approved value |
|---|---:|
| API version | `v1` |
| Submission body / canonical request | 65,536 bytes (64 KiB) |
| API JSON nesting / object members / array items | 32 levels / 256 members / 100 items |
| API string length | 16,384 UTF-8 bytes maximum |
| Duplicate JSON members | Reject |
| Request content encoding | Identity only; reject compressed requests |
| Total HTTP headers | 16,384 bytes (16 KiB) |
| Header count / individual field | 64 / 8,192 bytes maximum, except Authorization allowance below |
| Authorization header value | 8,199 bytes maximum, permitting 8,192-byte token plus `Bearer ` prefix |
| Access-token compact serialization | 8,192 bytes maximum |
| Idempotency key | 64 ASCII characters maximum; exact grammar in §5.1 |
| Question text | 4,000 UTF-8 bytes maximum |
| Resource references / source paths | 20 maximum each |
| Source path length | 512 bytes maximum |
| Extraction field count / name | 1–50 / 1–64 UTF-8 bytes |
| Serialized extraction scalar | 4,096 bytes maximum |
| Result payload and transmitted representation | 4 MiB maximum each; response compression disabled initially |
| Pagination default / maximum | 50 / 100 items |
| Cursor maximum / lifetime | 4 KiB / 15 minutes |
| Download chunk / per-principal concurrency / total concurrency | 64 KiB / 2 / 8 |
| Submit quotas | 10/minute, burst 5 per principal; 60/minute, burst 10 per tenant; 120/minute, burst 20 global |
| Cancellation quotas | 10/minute per principal; 120/minute per tenant; 300/minute global |
| Task-read quotas | 120/minute per principal; 600/minute per tenant; 1,200/minute global |
| List quotas | 30/minute per principal; 120/minute per tenant; 240/minute global |
| Result-download quotas | 10/minute per principal; 60/minute per tenant; 120/minute global |
| Active tasks | 20 per principal; 100 per tenant |
| Queued tasks | 100 per tenant; 500 global |
| API processes / in-flight requests | 1 initial local-only process / 32 concurrent requests |
| Read / mutation deadline | 10 / 35 seconds from request ingress |
| Download first-byte / idle / total deadline | 5 / 5 / 30 seconds; first-byte and total are absolute from ingress; phase transitions never reset deadlines |
| Identity overall deadline | 5 seconds; connect 1 second; response 2 seconds |
| Token lifetime / clock skew | 300 seconds maximum / 30 seconds |
| Authority freshness | Maximum 60 seconds; stale, absent, contradictory or unavailable evidence fails closed |
| Emergency key-revocation propagation target / disconnected window | 5 seconds / at most 60 seconds |
| JWKS refresh / maximum age / unknown-`kid` cooldown | 300 / 900 / 30 seconds |
| Authentication concurrency | 64 evaluations and 8 outbound issuer requests per process |
| Database per-process SQLAlchemy pool baseline | 5 pooled + 5 overflow, subject to the global allocation below |

The 5-second download first-byte deadline includes authentication and result preparation. All
deadlines use a monotonic clock and do not reset at phase boundaries. The idle timeout advances only
on actual bytes delivered. No response bytes may be sent after applicable authority expires; bytes
already delivered cannot be recalled.

## 10. Rates, quotas and PostgreSQL connection plan

Initial rate and quota values are enforced against principal, tenant and global buckets. The initial
local-only API is a single process, so the global bucket may be colocated only while that topology is
enforced. Multi-process or multi-instance deployment requires a separately approved shared limiter;
process-local counters do not meet aggregate quotas. Quota reservations must be transactional or
otherwise atomic so concurrent submissions cannot exceed active/queued limits. Unknown tasks remain
counted until resolution.

For PostgreSQL `max_connections=30`, the approved planning allocation is:

| Consumer | Maximum connections |
|---|---:|
| API | 10 |
| P01-T05 worker | 8 |
| Recovery service | 2 |
| Backup service | 2 |
| Migration/admin | 2 |
| Monitoring | 2 |
| Emergency/unallocated reserve | 4 |
| **Total** | **30** |

The allocation is a plan, not currently enforced. Before operation, bound service process counts,
per-role connection limits and pool overflow so their maxima cannot exceed it; verify PostgreSQL
reserved-connection settings. Existing pool defaults of 5+5 are per process and cannot be multiplied
across replicas without recalculation. The API process must cap concurrent DB writes at 8 and total
API pool connections at 10. If enforcement cannot be demonstrated, do not claim the global budget
or enable more processes.

## 11. Authority, policy and disclosure boundaries

Each protected operation revalidates the process-local trusted principal, token-specific revocation,
signing-key revocation, principal status, tenant/project membership and policy at the exact scope.
No bearer token claim or earlier authorization substitutes for current membership. Missing, stale,
contradictory or unavailable required evidence denies the operation.

For mutation, resolve fresh authority and policy, bind the decision and revisions to the transaction,
then recheck all applicable freshness immediately before commit. External authority state cannot be
locked atomically with the database transaction; revocation may still arrive between final check and
commit. Preserve the approved **5-second emergency propagation target** and **60-second disconnected
acceptance limit**. This is a bounded residual race, not instantaneous revocation.

For result disclosure, authorize immediately before sending, then revalidate at least every 64 KiB
chunk and before the next chunk. If revalidation fails, stop further application-level response
writes and do not pass another chunk to the server/transport. Data already handed to the server or
transport may be buffered or delivered and cannot be recalled. Stop on revocation, lease expiry,
unavailable authority or deadline. The absolute first-byte deadline begins at request ingress,
includes authentication/preparation, and never resets. Do not imply a stronger guarantee.

P01-T05 must independently revalidate authority and policy at claim and immediately before execution
or a protected operation. The API’s historical principal is not a worker authorization.

## 12. Atomic persistence, audit, events and outbox

For a successful mutation, task/cancellation state, required audit evidence, lifecycle event and
outbox intent commit atomically in one scoped unit of work. Failure of any required write rolls back
the mutation and the API does not report success. Denials remain denied if their audit write fails;
required-audit unavailability blocks protected disclosure and is surfaced only as a sanitized
dependency failure.

Keep the current `task.submitted` envelope as compatibility evidence only. T03-D13 exact event
schema approval remains pending; no field, event type or producer behavior is approved merely
because it exists in code or tests. Preserve event approval provenance and tenant/project RLS
scoping. Diagnostic logs, metrics and traces are not substitutes for audit evidence. Never persist
credentials, access tokens, raw secrets or unredacted sensitive payloads in event/audit data.

## 13. Persistence compatibility and implementation prerequisites

Current source evidence distinguishes implementation baseline from this approved target. Existing
models include Task states `submitted`, `queued`, `running`, `succeeded`, `failed`, `cancelled`;
Execution includes `outcome_unknown`; ActionAttempt includes `outcome_unknown` and `reconciled`;
outbox delivery states describe publication, not worker execution. The existing task repository
implements canonical-digest idempotency and task/event/outbox atomic creation. There are no complete
API routes or lifecycle transition services in the approved baseline.

Implementation will require compatibility-reviewed additive persistence for:

1. Task-level `outcome_unknown` and evidence-backed reconciliation.
2. Immutable source-version identifiers/content digests on task inputs and evidence.
3. Durable claim, acceptance, pre-invocation, observed-invocation and fencing generations.
4. Durable cancellation intent and worker acknowledgment.
5. Separate result availability, verification and effect-verification metadata.
6. Versioned idempotency namespaces, HMAC key versions, epoch authority/high-water and tombstones.
7. Commit-ordered per-scope insertion sequence for a reliable pagination boundary.
8. Atomic general API audit records compatible with existing approval-transition audit constraints.
9. API operation-to-policy mapping and status/result authorization.

Migrations must preserve existing task, execution, attempt, event, outbox and audit meanings; no
backfill may invent source versions, worker acceptance, execution, correctness, effect or approval
provenance. Additive migration and compatibility tests require separate authorization. Operational
migration remains blocked by the accepted backup/restoration gate.

## 14. Approved P01-T03 retention constraints

These are existing development/database retention constraints, not new API promises:

| Data | Retention target | Constraint |
|---|---:|---|
| Raw task inputs | 7 days from receipt | Active task expiry pauses/fails closed; do not extend silently. |
| Model inputs/outputs | 7 days | Prefer references; expire payload and temporary artifacts. |
| Task results | 30 days from terminal | Do not purge active tasks. |
| Execution metadata | 90 days from terminal | Exclude active executions from purge. |
| Approval records | 180 days from terminal/expiry | Retain pending/valid approvals. |
| Approval-consumption evidence | 180 days from consumption | Preserve replay protection. |
| Security audit | 180 days | Append-only during retention; no credentials/tokens. |
| Lifecycle events | 90 days | Preserve correction/supersession references in-window. |
| Successfully dispatched outbox | 30 days | Preserve event identity and receiver idempotency. |
| Failed/undispatched outbox | Until resolved | No age deletion while unresolved. |
| Development backups | 14 days | Hold-aware; held backups excluded from expiry. |

Idempotency tombstone policy in §5 is an additional approved API design setting. Holds and unresolved
outcomes take precedence over normal tombstone expiry. These settings apply to approved non-sensitive
development only; production retention and legal obligations are unresolved.

## 15. Isolated acceptance tests

These are required future evidence, not tests run or accepted by this report. Use synthetic
identities/data and separately authorized disposable infrastructure; never use `ent3_dev`,
`ent3_test` or persistent PostgreSQL.

| Area | Acceptance evidence |
|---|---|
| Schemas/source versions | All five valid schemas; unknown/duplicate fields; invalid IDs/types/dates; immutable version resolution; source replacement after submission does not alter execution/evidence; invalid offsets and traversal paths reject. |
| State machines | Every allowed/prohibited task, execution, action and dispatch edge; terminal immutability; stale versions; task-level `outcome_unknown` requires evidence-backed resolution. |
| Dispatch/cancellation | Claim/accept/start are distinct; pre-claim cancellation wins atomically; post-claim intent is durable; worker proves pre-invocation cancellation; crash/lease expiry is not proof; fencing blocks stale state writes. |
| Outcomes | Faults before/after invocation, missing acknowledgments and timeouts produce correct known/unknown outcomes; no blind retry; only independent evidence resolves uncertainty. |
| Idempotency | Exact grammar; namespace separation; same/different digest; concurrent submissions; HMAC rotation; key loss; active/retired epochs; bounded tombstone purge; holds; database restore invalidates old epoch; independent epoch advancement is mandatory. |
| HTTP/replay | Exact status/body schemas; cancellation replay does not duplicate intent; ambiguous commit retries use same key; expired epoch rejects; concealment and sanitized errors. |
| Results/effects | Execution success with unavailable result; rejected/inconclusive result; effect state independent; authorization changes between status and retrieval; integrity and source evidence checks. |
| Pagination | Late-committing transaction that began before page one receives a sequence above the captured high-water mark and is excluded; cursor binding, tamper, expiry and scope mismatch. |
| Limits | Header/token boundary at 8,199/8,200 Authorization bytes; aggregate headers 16 KiB; body/parser bounds; quotas; download concurrency/rates/sizes/deadlines; aggregate DB pool maximum. |
| Authority races | Revocation immediately before commit, first byte and each chunk; lease expiry and authority outage deny; absolute ingress deadline is not reset; document residual race. |
| Atomicity/provenance | Fault injection across task/audit/event/outbox writes yields all-or-none mutation; T03-D13 provenance is not inferred; tenant/RLS boundaries hold. |
| Regression/migrations | Existing persistence/idempotency/outbox regressions pass; fresh and upgrade migration tests run only in separately authorized disposable PostgreSQL; isolated success is not operational G2 acceptance. |

## 16. APP-C01–C39 correction history

The following records how the application clarifications were closed. The accepted decisions are in
§17; this history does not create new decision IDs.

| Clarification | Consolidated resolution |
|---|---|
| APP-C01 | Fixed five `/v1` endpoints and stable operation IDs; policy mapping is explicit. |
| APP-C02 | Closed input/output schemas for the five MVP task classes. |
| APP-C03 | Separate complete task, execution, action-attempt and dispatch matrices. |
| APP-C04 | Claim, worker acceptance, pre-invocation and observed invocation are distinct facts. |
| APP-C05 | Durable cancellation intent and atomic pre-claim race handling. |
| APP-C06 | Explicit task/execution `outcome_unknown` and evidence-based reconciliation. |
| APP-C07 | Operation/scope/version namespace and version-bound request digest are separate. |
| APP-C08 | Bounded tombstones, epoch rotation, retired-key rejection and restore invalidation prevent replay after payload deletion. |
| APP-C09 | Result authorization, availability, expiry, response size and deadlines are explicit. |
| APP-C10 | Result correctness is separate from external-effect verification. |
| APP-C11 | Exact HTTP status/error/concealment contracts and safe retries are defined. |
| APP-C12 | Caller-bound keyset cursor and insertion boundary address concurrent commits. |
| APP-C13 | Aggregate rates, quotas, parser limits and connection allocation are explicit. |
| APP-C14 | Fresh authority and policy are checked at commit, disclosure and worker boundaries. |
| APP-C15 | Mutation, audit, event and outbox atomicity preserves event approval provenance. |
| APP-C16 | Exact approved MVP input/output schemas are defined for all five task classes. |
| APP-C17 | Post-claim/pre-invocation cancellation, failure and unknown-outcome edges are explicit. |
| APP-C18 | Pre-invocation markers are not observed execution; fencing has stated limits. |
| APP-C19 | Independent result-verification states and class-specific correctness criteria; success need not imply available result. |
| APP-C20 | Bounded tombstone epochs, rotation, holds and restore-safe invalidation are specified. |
| APP-C21 | Exact cancellation/result HTTP schemas, terminal unavailability and ambiguous mutation semantics. |
| APP-C22 | Commit-ordered sequence prevents late-committing inserts from crossing pagination boundary. |
| APP-C23 | Complete approved numeric limits, quotas, downloads, parser bounds and DB connection allocation. |
| APP-C24 | Authority freshness at commit/disclosure and residual races are explicit. |
| APP-C25 | Separately authorized isolated migration development does not require operational G2 acceptance. |
| APP-C26 | Immutable source versions, evidence byte offsets, extraction types and field/output bounds. |
| APP-C27 | Explicit post-claim/pre-invocation transitions for cancellation, failure and uncertainty. |
| APP-C28 | Recovery-generation authority evaluated as rollback floor, not automatically reused for routine API epochs; unresolved outcomes/holds preserved. |
| APP-C29 | Exact key grammar, namespace/digest separation and HMAC digest-key rotation. |
| APP-C30 | Submission idempotency differs from naturally idempotent cancellation `PUT` retries. |
| APP-C31 | Read/download deadlines and encoded/unencoded response caps reconciled. |
| APP-C32 | Aggregate header limit is 16 KiB while token remains 8 KiB. |
| APP-C33 | Download rates, global quotas, transactional quota accounting and enforceable PostgreSQL reservations. |
| APP-C34 | Commit/revocation and already-buffered disclosure races remain acknowledged limitations. |
| APP-C35 | APP-D01–D15 consolidated without renumbering. |
| APP-C36 | Authorization value may be 8,199 bytes for an 8,192-byte token plus `Bearer `; aggregate remains 16 KiB. |
| APP-C37 | Universal immutable source-version binding applies to all five task classes. |
| APP-C38 | Restore invalidates the pre-restore epoch; independent advancement is required before reactivation. |
| APP-C39 | Five-second download first-byte deadline begins at ingress, includes authentication/preparation, and never resets. |

## 17. Exact APP-D01–D15 approved decision register

All fifteen architectural directions and development settings are owner-approved at design level.
They do not authorize implementation, operational use, activation or exposure.

| ID | Approved direction | Remaining implementation detail/dependency |
|---|---|---|
| **APP-D01 — API routes and operation IDs** | Five versioned `/v1` endpoints and stable operation identifiers in §3.1. | Implement explicit operation-to-policy mapping; no routes are implemented by this approval. |
| **APP-D02 — MVP schemas** | Strict exact input/output schemas for all five read-only task classes; immutable source-version binding for every source. | Schema implementation and compatibility tests remain pending. |
| **APP-D03 — Lifecycle transitions** | Explicit task-level `outcome_unknown`; separate task, execution, action-attempt and dispatch state; terminal states cannot silently reopen. | Additive persistence migration and state-machine implementation pending. |
| **APP-D04 — Dispatch protocol** | Persist separate claim, worker acceptance, pre-invocation, observed invocation and fencing generation. | P01-T05 protocol and enforceable fence targets remain pending. |
| **APP-D05 — Cancellation** | Atomic terminal cancellation only when no claim exists; post-claim durable intent and worker confirmation. | Worker delivery/acknowledgment is P01-T05 and remains unaccepted. |
| **APP-D06 — Unknown outcomes** | No inferred success/failure or automatic retry; independent reconciliation evidence required. | Reconciliation authority and evidence-source implementation remain pending. |
| **APP-D07 — Idempotency namespace and digest** | Exact epoch key grammar; scoped operation namespace; separate HMAC lookup digest and canonical request digest; versioned HMAC keys. | Protected key handling and schema migration remain pending. |
| **APP-D08 — Idempotency retention** | 30-day epochs, retired epoch rejection, 90-day post-retirement tombstones; preserve holds/unresolved records; invalidate epoch after restore. | Independent monotonic epoch authority and recovery integration remain pending. |
| **APP-D09 — Result contract** | Separate availability, integrity and correctness; current authorization for each bounded retrieval; explicit result limits/deadlines. | Result producer/storage and verifier are not implemented. |
| **APP-D10 — Correctness/effect verification** | Correctness and external-effect verification are independent; read-only MVP uses `not_applicable` effect status. | Class-specific verifier evidence remains pending; no state-changing tasks authorized. |
| **APP-D11 — HTTP contract** | Exact endpoint response/error, concealment, cancellation replay and ambiguous mutation semantics in §7. | API runtime and contract tests remain pending. |
| **APP-D12 — Pagination** | 50/100 keyset pagination with 15-minute caller-bound cursor and commit-ordered insertion boundary. | Per-scope serialized counter and performance evidence remain pending. |
| **APP-D13 — API budgets and DB allocation** | Approved limits in §§9–10, aggregate quotas and 30-connection allocation. | Shared enforcement and pool/role/process verification remain prerequisites to operation. |
| **APP-D14 — Authority and policy boundaries** | Fresh checks at every protected API action, before commit/disclosure, per download chunk, and at worker boundaries; fail closed. | Operational authority sources remain pending; residual races in §11 are accepted limitations. |
| **APP-D15 — Audit, event and outbox atomicity** | Successful mutation, audit, event and outbox intent are atomic; event provenance and schema gates remain intact. | General API audit persistence and T03-D13 exact event-schema approval remain pending. |

## 18. Remaining dependencies and authorization gates

1. **Implementation authorization:** Source changes, dependencies, API routes, state transitions,
   migrations, synthetic adapter construction, and tests require their applicable implementation
   authorization. This report does not supply it.
2. **P01-T05:** Worker claim/accept/start, cancellation delivery, retries, fencing, result production
   and outcome reconciliation remain a separate work package and acceptance boundary.
3. **Identity and policy operation:** ID-D01–D17 are design-approved; operational issuer deployment,
   authority streams, keys, membership synchronization and revocation readiness are not authorized
   or accepted here.
4. **Persistence and migration:** Isolated migration development/testing may be separately authorized
   without operational G2 acceptance. Operational migrations and permanent role/ACL/HBA changes
   remain blocked by the accepted encrypted backup and isolated restoration gate.
5. **Event approval:** T03-D13 remains pending; no event-schema approval is inferred.
6. **Operational state:** P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**; MNT-I04B is pending;
   STOR-07–12 remain deferred; operational backups remain disabled.
7. **Exposure and activation:** Loopback-only isolated development still requires separate approval;
   network exposure, service installation/activation and runtime use remain unauthorized.
8. **Requirement provenance:** DA-001 remains open, DA-002/003 remain deferred, and T01-D12 remains
   pending. No original unavailable requirement wording is invented.

No implementation, installation, database access, SF3 access, activation, staging, commit or push was
performed for this report.
