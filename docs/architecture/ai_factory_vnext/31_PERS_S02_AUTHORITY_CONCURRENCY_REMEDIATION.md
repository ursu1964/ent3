# PERS-S02 — Authority Concurrency Remediation Design

- Project: ENT3
- Status: **REMEDIATION ARCHITECTURE APPROVED IN PRINCIPLE; IMPLEMENTATION AND ISOLATED REPRODUCTION PENDING**
- Severity: **HIGH — provisional; isolated baseline reproduction pending**
- Scope: Approval authorization consistency under concurrent identity, membership, policy and approver-authority mutation.
- Authority: The owner selected Option A and approved PERS-S02-D01–D11, S02-C01–C06, S02-F01–F03, and a five-second absolute recovery-client deadline.
- Related contracts: P01-T02, P01-T03, P01-T04, Reports 19, 29 and 30.

## 1. Decision and boundary

This report records an owner-approved remediation direction for the source-level PERS-S02 authority-consistency defect. It does not claim that the defect has been reproduced in PostgreSQL, that remediation is implemented, that acceptance tests have passed, or that approval-dependent operations are enabled.

The selected approach serializes authority mutations and approval decisions on transaction advisory lock `484821117083`. Controlled functions mutate identity and authorization records; direct DML paths are removed. Approval granting and consumption both validate current authority while serialized against those mutations. The recovery path continues validating anchored state and fails closed on failure.

Approval-dependent operations remain disabled until separately authorized implementation, isolated acceptance and applicable operational gates are complete. Existing accepted evidence outside this concurrency scope remains valid. This report does not reopen unrelated security criteria.

## 2. Source-level defect evidence

### 2.1 Relations and mutation paths

The affected relations are `principals`, `principal_memberships`, `policy_versions` and `approver_authority`.

The committed grant in `migrations/versions/2273b491df51_secure_persistence_roles_and_row_.py` gives `ent3_identity_sync` `SELECT, INSERT, UPDATE` on those relations. This is table-level DML; no narrower column limit removes the update capability. `ent3_app` has select access but no direct DML grant on these four relations in that migration. RLS scopes the sync role but does not serialize its writes against approval reads.

Current repository mutation paths are ordinary ORM operations:

- `PrincipalRepository.record_verified_identity` updates an existing principal; `mark_unavailable` changes source state: `src/ent3/persistence/repositories.py`, lines 91–129.
- `MembershipRepository.add_or_revoke` updates membership state and revision: lines 132–168.
- `PolicyVersionRepository.add_immutable` inserts versions but exposes no deactivation operation: lines 171–194.
- `ApproverAuthorityRepository.add` inserts authority rows: lines 197–228. No repository revocation method was found, but the database role has direct update privilege.

The policy-version repository’s insert-only behavior does not make the relation immutable at the database boundary: `ent3_identity_sync` has `UPDATE` privilege, and no policy immutability trigger was found in the committed migration sources.

### 2.2 Existing serialization and the gap

`RecoveryDatabase._consume_locked` begins a transaction, obtains recovery state, validates the anchor, verifies signed identity, sets scope, calls `consume_approval`, and commits: `src/ent3/persistence/recovery_database.py`, lines 380–444.

The existing lock order for protected approval/recovery operations is:

1. Transaction advisory lock `484821117083`.
2. Current recovery epoch read; recovery transition paths may lock transition/current-epoch rows.
3. Approval row `FOR UPDATE` for consumption or approval revocation.
4. Current principal, membership, policy and authority evidence reads.
5. Action-attempt and approval updates; consumption/transition/audit inserts.

`consume_approval` takes the advisory lock and locks the approval row, then reads requester and approver principals, memberships, policy version and approver authority without row locks: `migrations/versions/8d3f0b2a1c74_atomic_recovery_approval_consumption.py`, lines 396–416 and 523–588. It later updates the action attempt and approval and writes consumption/audit evidence.

`transition_approval` takes the advisory lock for `approved → revoked` before locking the approval row, but its `pending → approved` path does not take that lock. Its authority checks are reads: `migrations/versions/4a9d2c7e6f10_restrict_recovery_operations.py`, lines 164–194.

Recovery transition application takes the same advisory lock before locking recovery transition and current-epoch records and before invalidating approvals in stable order: `migrations/versions/ad4c2b9e6f10_controlled_recovery_transitions.py`, lines 314–329 and 386–400. This serializes recovery and approval-row revocation with consumption, but not direct identity-sync updates.

One conflicting schedule is therefore possible: consumption acquires the advisory lock and approval row, reads active authority, then `ent3_identity_sync` updates and commits that authority row without the advisory lock. Consumption can subsequently commit its action attempt and approval based on the earlier read. The same schedule applies to principal, membership and policy evidence. This classification rests on the permitted concurrent DML path and function ordering, not solely on the absence of `FOR UPDATE`.

### 2.3 Privilege and function-boundary verification limits

Migration `e9c4a71d6b20_force_lifecycle_event_rls.py` contains checks for role memberships/attributes, some effective table and column privileges, and owner/forced-RLS state. Its detailed effective-privilege checks target lifecycle-event access; its protected-table inventory includes the four affected authority relations. It does not prove the live privilege graph for all affected tables, columns and function overloads.

The committed migrations revoke `PUBLIC` privileges on the schema and explicitly revoke `PUBLIC` execution on several sensitive functions. The recovery migrations enumerate/revoke historical `consume_approval` overloads before granting the intended signature. `transition_approval` remains an approved alternate approval-grant/revocation path and must follow the same lock protocol.

No live catalog was queried for this design task. Before implementation acceptance, inspect actual table/column ACLs, `PUBLIC` grants, grant options, transitive role memberships and role flags, table/function ownership, RLS policies and bypass attributes, every overload, `SECURITY DEFINER` settings, and all callable paths capable of mutating the four relations.

## 3. Approved remediation architecture

### 3.1 Shared serialization and controlled mutation

Every authority mutation and every approval decision that validates authority acquires transaction advisory lock `484821117083` before touching a protected row and holds it through commit or rollback. The protocol covers approval granting and consumption, not only approval revocation.

Provide controlled functions for principal synchronization/revocation/unavailability, membership activation/revocation, policy-version registration and controlled deactivation, and approver-authority grant/refresh/revocation/unavailability. Each function validates scope and expected revisions, performs its mutation, and appends the required audit evidence in one transaction.

Revoke direct `INSERT`/`UPDATE` grants from `ent3_identity_sync` on the four relations and grant only `EXECUTE` on exact controlled-function signatures. Preserve `ent3_app` read-only access. No caller may acquire a protected row lock and then request the shared advisory lock.

### 3.2 Restricted `SECURITY DEFINER` boundary

Own the new functions with a dedicated non-login `ent3_authority_mutator` role. It is not a table owner, is not superuser, has no `BYPASSRLS`, has `NOINHERIT`, and loses schema `CREATE` after function installation. Grant it only required select and column-level mutation privileges and scoped RLS policies.

Each function uses `SECURITY DEFINER`, `SET search_path = pg_catalog`, `SET row_security = on`, fully qualified object names, no dynamic SQL, strict argument/scope validation and an explicit caller-role check. Revoke execute from `PUBLIC` and all other roles, then grant the exact signatures to the synchronization service. The owner role does not receive login credentials. Preserve protected-table ownership by `ent3_migrator` and forced RLS.

### 3.3 External revisions and replay

Keep external authority revision separate from the local database row version. Store a canonical monotonic `source_revision_order bigint`, source’s opaque revision token, canonical evidence digest, and local `row_version`/revision.

- Higher external revision: accept and increment the local version.
- Same revision and identical canonical digest: identical replay; no state change or local-version increment.
- Same revision with different digest: conflict, no mutation and fail closed.
- Lower revision: stale update, no mutation and fail closed.
- Missing or incomparable revision: reject synchronization; do not order opaque tokens lexically.

An external source that cannot provide an ordered revision must supply a separately reviewed monotonic sequence. Approval grant and consumption always validate the current serialized authority state; an existing approval does not grandfather a revoked or stale authority.

### 3.4 Atomic audit evidence

Authority mutation is not an approval transition. Do not insert `approval_transitions` or fabricate an `approval_id` to represent an identity, membership, policy or authority change.

Record successful mutations in an approved security-audit profile or a separately approved append-only authority-mutation evidence relation. Evidence identifies actor/service, scope, target, mutation, old/new local revisions, external source revision/order, evidence digest, outcome and time, without raw claims, credentials or tokens. Audit failure rolls back the mutation.

Whether a dedicated evidence relation and its retention are allowed depends on PERS-C12. New lifecycle-event/outbox profiles or fields depend on T03-D13. Neither approval is inferred here. Keep the affected mutation path disabled until its atomic audit representation is approved.

### 3.5 Recovery deadline and failure behavior

Use the approved **five-second absolute end-to-end recovery-client deadline** across connect, send, receive/framing and parsing. Proposed phase caps are connect 1 second, send 1 second, receive 2 seconds and bounded parsing 1 second; each phase is limited by the remaining monotonic deadline. Enforce the response-size bound before parsing and check the deadline before and after parsing.

Preserve online anchored-state validation while the recovery advisory lock is held. On timeout, malformed response, stale/contradictory epoch or anchor failure, abort and roll back; transaction end releases the lock. Never fall back to cached recovery state or authorize approval-dependent operations on timeout.

The current Unix-socket client in `src/ent3/persistence/recovery_authority.py`, lines 252–264, does not set a client timeout; the server handler timeout at lines 267–278 is not an end-to-end client bound.

## 4. Decision register provenance

### 4.1 PERS-S02-D01–D11 — meanings preserved

| Decision | Original meaning retained in this report |
|---|---|
| PERS-S02-D01 | Scope the affected authority tables and mutation paths. |
| PERS-S02-D02 | Reuse the shared transaction advisory lock as the initial serialization protocol. |
| PERS-S02-D03 | Route authority changes through controlled mutation functions. |
| PERS-S02-D04 | Remove direct mutation bypasses and restrict function execution. |
| PERS-S02-D05 | Preserve approval-consumption, approval-transition and recovery lock ordering. |
| PERS-S02-D06 | Preserve immutable policy identity and controlled lifecycle changes. |
| PERS-S02-D07 | Commit legitimate mutation audit evidence atomically. |
| PERS-S02-D08 | Bound recovery-client work while preserving anchored validation and fail-closed behavior. |
| PERS-S02-D09 | Separate baseline defect reproduction from post-remediation regression. |
| PERS-S02-D10 | Extend targeted acceptance criteria without reopening unrelated evidence. |
| PERS-S02-D11 | Manage global-lock contention and deadlock risk through one lock-first protocol. |

### 4.2 S02-C01–C06 and S02-F01–F03

S02-C01–C06 are incorporated in §§2–3. The owner approved these additional refinements without renumbering them or treating them as CORE-D items:

| Refinement | Approved requirement |
|---|---|
| **S02-F01 — Recovery-safe authority high-water** | Preserve independently protected authority revision high-water state across restart, deletion and database restoration. Restore reconciliation must detect missing local state, replay authenticated evidence, and never lower independently advanced principal, membership, approver-authority, policy or identity-revocation revisions. |
| **S02-F02 — Independent operation bounds** | Enforce independent finite bounds for advisory-lock acquisition, total database transaction duration, and recovery-client operations. Each deadline is measured separately and cannot be reset by phase changes. Recovery-client work retains the approved five-second absolute end-to-end bound across connect, send, receive/framing and parsing. Lock and transaction numeric budgets must be configured and acceptance-verified independently; they are not inferred from the five-second client bound. Timeout aborts/rolls back and fails closed. |
| **S02-F03 — Baseline reproduction fidelity** | Reproduce the baseline defect using the original authorization decisions, effective privileges, role identity, function paths and locking behavior. Do not elevate the test role, grant new access, remove/alter locks, or substitute a test-only mutation path. Deterministic barriers may pause execution at observation points but must not change authorization, privilege or lock semantics. |

The baseline procedure in §6.1 is subject to S02-F03.

## 5. Acceptance impact

Add PERS-S02-scoped acceptance addenda; do not renumber canonical P01-T03 criteria:

- **PG-A05-S02:** authority, membership, principal and policy mutation races against approval granting and consumption, both transaction orders.
- **PG-A09-S02:** stale, revoked, conflicting and unavailable current authority evidence denies even when an approval was previously granted.
- **PG-A10-S02:** authority mutation, its audit evidence and local revision commit or roll back atomically.
- **PG-A01-S02:** verify exact grants, inherited memberships, column privileges, `PUBLIC` ACLs, ownership, forced RLS, function attributes/owners and all mutation-capable overloads.
- **PG-A02-S02:** audit failure and controlled-function failure leave no partial authority mutation.

Existing PG-A05 evidence covers approval-row revocation/consumption serialization, not concurrent authority-table mutation. Existing sequential stale-authority checks remain valid within their scope. No tests were run for this report.

## 6. Separate isolated plans

### 6.1 Baseline defect reproduction — pre-remediation only

Use a separately authorized disposable PostgreSQL instance at the pre-remediation migration baseline and two independent connections. Preserve the baseline role identities, effective grants, authorization decisions, function path and lock behavior exactly; do not elevate privileges, remove or add locks, or substitute a test-only mutation path. Deterministic test barriers may pause the consumer after authority reads and before transaction completion without changing those semantics. While paused, use the same scoped `ent3_identity_sync` direct update available at baseline to commit a principal, membership, policy or approver-authority change. Resume consumption and record whether it commits after the mutation. Separately pause approval granting after its authority check, commit the authority change on the second connection using the baseline permitted path, and resume the grant.

Capture applied revision, role identity, transaction sequence, lock state, before/after evidence and resulting approval/action/consumption/audit rows. This plan reproduces the baseline behavior; it is not a remediation test. It is not run by this report.

### 6.2 Post-remediation regression — corrected functions only

Against a separately authorized isolated database, use independent connections and explicit transactions to test both orders for authority, membership, principal and policy mutation versus approval granting and consumption. Observe advisory-lock waits from PostgreSQL lock state rather than sleeping.

Mutation-first must make the approval operation wait and then deny on the committed new state. Approval-first must commit its decision/evidence before the mutation proceeds. Also test identical replay, conflicting same-revision evidence, stale revisions, direct-DML denial, unauthorized function execution, audit-failure rollback, recovery interleaving and end-to-end recovery timeout. This plan is not run by this report.

## 7. Corrected CORE-D register — original meanings retained

This register corrects the provenance of CORE-D01–D08. It maps subsequent CORE-R01–R10 and REL-F01–F03 corrections to those original meanings. The corrections were accepted in principle; this report does **not** record additional CORE-D owner approval.

| Stable decision ID | Original meaning | Mapped corrections |
|---|---|---|
| CORE-D01 | Schema baseline. | CORE-R01 request-schema/digest versions; CORE-R02 terminal consistency; CORE-R08 project sequence relation; CORE-R10 scoped FKs/RLS; REL-F03 terminal timestamp preflight. |
| CORE-D02 | Source-binding union. | CORE-R03 duplicate prevention, Git blob identity, content type and ACL validity; task-class cardinality/common commit requirements. |
| CORE-D03 | Legacy and API v1 separation. | CORE-R09 live/tombstone separation, nullable task reference after tombstoning and retirement-based expiry; no raw idempotency key for new API v1 records. |
| CORE-D04 | Transaction lock order. | CORE-R04 dispatch identity/state/uniqueness; CORE-R05 same-task references; CORE-R08 serialized counter allocation; REL-F01 same dispatch/execution relationship. |
| CORE-D05 | Freshness and abort behavior. | CORE-R03 ACL validity evidence; CORE-R05 cancellation resolution evidence; fail-closed behavior for stale/unavailable authority and incomplete outcomes. |
| CORE-D06 | Quotas and recovery. | CORE-R08 commit sequencing and recovery-safe allocation; CORE-R09 epoch-retirement dependency and unresolved/hold retention. |
| CORE-D07 | Results and verification. | CORE-R06 availability/withholding/expiry/reference removal; CORE-R07 digest/verifier/criteria binding; REL-F02 separate disclosure expiry from physical deletion. |
| CORE-D08 | Compatibility evidence. | CORE-R02 legacy timestamp preflight; CORE-R10 forced RLS and controlled mutation; static models/migration review and separately authorized live catalog verification. |

No CORE-D09 or later decision is created by this report. PERS-S02-D01–D11 remain independent. PERS-C06, C07 and C10–C13 remain separately scoped.

## 8. Implementation dependencies and preserved blockers

Implementation depends on separately authorized controlled-function and privilege changes; synchronization adapter support for monotonic external revisions; approved atomic mutation audit evidence; isolated baseline reproduction and post-remediation regression; and effective-privilege catalog verification during authorized isolated acceptance and operational preflight.

This report authorizes documentation only. P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**; operational backups remain disabled. Existing blockers remain, including MNT-I04B, STOR-07–STOR-12, age-key custody, encrypted pre-migration backup and independently validated restoration, DB-A14, permanent database role/ACL/HBA provisioning, `ent3_outbox_dispatcher` compatibility, operational identity/membership/policy/source-ACL/approval/audit integration, worker/API integration, and deployment/service-activation authorization. Approval-dependent operations remain disabled.
