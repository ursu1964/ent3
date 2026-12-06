# ENT3 — P01-T02 Security Foundation Implementation Report

- Project: ENT3
- Task: P01-T02 — Identity, Authorization and Policy Contracts
- Workspace: `/home/user/projects/ent3`
- Branch: `main`
- Design status: **ACCEPTED**
- Implementation status: **PARTIAL — CORE CONTRACTS IMPLEMENTED; INTEGRATION ACCEPTANCE PENDING**
- Evidence date: 2026-12-05

## 1. Technology compatibility gate

| Technology | Selected / observed version | Compatibility and evidence | Disposition |
|---|---:|---|---|
| Python | 3.12.3 (`/usr/bin/python3.12`) | Existing interpreter selected without modifying system Python. Fresh `.venv` creation, locked install, tests and checks succeeded. | **SELECTED** for the conditional T01-D08 baseline. |
| uv | 0.12.0 | Existing executable. Created the lock, recreated `.venv`, and synchronized with `--locked`. | **SELECTED** for this development workflow; local uv executable is not installed in the project environment. |
| Pydantic | 2.14.4 | Lock resolved its Python 3.12-compatible wheel and pydantic-core 2.50.5; package imports and all contract tests passed. | **SELECTED**, Pydantic 2.x. |
| pytest | 9.2.0 | Lock resolved and executed under Python 3.12.3; all unit and contract tests passed. | **SELECTED**. |
| Ruff | 0.17.6 | Lock resolved; lint and format checks passed under the project interpreter. | **SELECTED**. |
| mypy | 2.4.1 | Lock resolved; strict source-package type check passed. | **SELECTED**. |
| setuptools build backend | 84.2.1 | Exact build requirement is declared in `pyproject.toml`, included in `uv.lock`, and the isolated editable package build succeeded. | Build prerequisite only; not an ADR-009 application technology selection. |

Official compatibility references: [uv Python support](https://docs.astral.sh/uv/reference/policies/python/),
[Pydantic 2.14.4](https://pypi.org/project/pydantic/2.14.4/),
[pytest 9.2.0](https://pypi.org/project/pytest/9.2.0/),
[Ruff 0.17.6](https://pypi.org/project/ruff/0.17.6/), and
[mypy 2.4.1](https://pypi.org/project/mypy/2.4.1/). [setuptools 84.2.1](https://pypi.org/project/setuptools/84.2.1/)
is pinned for the package build. Python 3.12 is listed as Tier 1 by uv; the
resolved packages advertise Python 3.12 compatibility, and the actual ENT3 environment checks
passed. Python 3.14 was not selected or evaluated as a fallback because Python 3.12 passed this gate.

The project dependency ranges and exact build backend are declared in `pyproject.toml`; exact
resolved versions and artifact hashes are recorded in `uv.lock`. `uv lock --check` passed. A clean project-local environment was
recreated with `uv venv --clear --python /usr/bin/python3.12 .venv`, then populated by
`uv sync --locked --python /usr/bin/python3.12`. `.venv/`, test caches, bytecode, environment files,
credentials, and build artifacts are excluded by `.gitignore`.

## 2. Implemented application structure

```text
src/ent3/
├── __init__.py
└── security/
    ├── __init__.py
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
tests/
├── contracts/
└── unit/security/
```

The flat security module layout follows the owner-supplied proposal. Shared contracts are represented
by focused module-level types; a separate `security/contracts/` runtime package was not added.

## 3. Implemented contracts

- **Identity:** distinct human/workload principal types; issuer-qualified IDs; tenant/project scope;
  time-validity fields; secret-wrapped credential adapter input; explicit provider-validation result;
  failed or expired identities raise a fail-closed contract error. Raw `IdentityClaims` are not
  accepted as authenticated principals. Cryptographic validation and concrete provider integration
  remain adapter responsibilities and were not implemented.
- **Authorization:** typed actions, resources, explicit scope, policy version, UUID decision IDs,
  stable outcomes/reasons and correlation IDs. Rules require explicit principal binding. Unknown
  action/resource, missing or invalid principal/scope, policy failure, L4, disabled state change and
  untrusted tools deny. `revalidate` reevaluates the current in-process policy; no API or worker
  boundary is integrated yet.
- **Approvals:** request/record/scope/transition contracts; human approver authority check; exact
  task, action, resource, tenant, project and policy-version binding; expiry; approve/reject/cancel/
  revoke transitions; and one-time consumption protocol. The repository is an interface; tests use an
  in-memory test double. Durable replay prevention, atomicity and concurrent-use guarantees remain
  unverified.
- **Governance and providers:** L0–L4 risk classification never grants authority; L4 is denied;
  state changes, external providers and untrusted tool execution remain disabled. Local Ollama is a
  candidate only; the default empty model allowlist denies invocation. Synthetic data is permitted;
  non-sensitive data requires a scoped approval-verifier result. Ollama was not invoked.
- **Audit:** typed decision evidence with principal, tenant/project, action/resource, policy version,
  outcome/reason, timestamp, correlation and approval reference; recursive key-based redaction and
  strict rejection of undeclared sensitive fields. No authoritative persistent audit store exists.

## 4. Requirements-to-code traceability

| Requirement | Implementation evidence | Test evidence / remaining scope |
|---|---|---|
| REQ-05, REQ-17, REQ-20, REQ-26 — identity, default-deny authorization and governance | `identity.py`, `principals.py`, `actions.py`, `resources.py`, `policy.py`, `decisions.py`, `governance.py` | Missing/invalid identity, default deny, cross-scope, L4, state-change and policy failure tests pass. Real OIDC/API/worker integration remains pending. |
| REQ-17, REQ-22, REQ-26, REQ-29 — approval, human authority and consequential-action revalidation | `approvals.py`, `policy.py` (`AuthorizationRevalidator`, `revalidate`) | Approval lifecycle/scope/expiry/replay tests use a test store; real boundary wiring and persistent atomicity remain pending. |
| REQ-07, REQ-09, REQ-21, REQ-26 — provider/data/tool restrictions | `provider_policy.py`, `governance.py`, `policy.py` | Provider/model/data/tool restrictions pass unit tests; no provider call or tool process was run. |
| REQ-10, REQ-11, REQ-17, REQ-23, REQ-28 — security event evidence and minimization | `audit.py`, `decisions.py`, `approvals.py` | Typed schema and redaction tests pass; final event-envelope approval and durable audit persistence remain pending. |
| REQ-22 — distinguish design, authorization and implementation evidence | This report and `P01-T02_IMPLEMENTATION_AUTHORIZATION_RECORD.md` | Design acceptance and implementation authorization recorded separately; final implementation acceptance remains pending. |

The canonical matrix remains at `11_REQUIREMENTS_TRACEABILITY_MATRIX.md`; its P01-T02 evidence rows
were updated without changing unrelated requirement ownership or deferred states.

## 5. Original 26 test specifications

All 26 design test IDs have executable local test coverage. Test doubles validate contract behavior;
they do not simulate evidence of real providers, stores, services or deployed controls.

| Test ID | Executable coverage | Result / limitation |
|---|---|---|
| ID-01 | `test_identity.py::test_id01_valid_human_identity_is_returned`; contract serialization test | Passed; provider is a stub. |
| ID-02 | `test_identity.py::test_id02_valid_workload_identity_is_distinct` | Passed; no workload credential integration. |
| ID-03 | `test_identity.py::test_id03_missing_identity_fails_closed`; authorization missing identity test | Passed. |
| ID-04 | `test_identity.py::test_id04_id05_id06_id07_identity_failures_are_denied` | Invalid credential result tested; no cryptographic verifier. |
| ID-05 | Invalid/expired identity cases in `test_identity.py` | Passed; no real token validation. |
| ID-06 | Issuer failure case in `test_identity.py` | Passed as adapter result only. |
| ID-07 | Audience failure case in `test_identity.py` | Passed as adapter result only. |
| ID-08 | Unknown and known-but-unauthorized actions in `test_authorization.py` | Passed. |
| ID-09 | Unauthorized/unknown resource cases in `test_authorization.py` | Passed. |
| ID-10 | Missing, mismatched tenant/project tests in `test_authorization.py` | Passed. |
| ID-11 | `test_approvals.py::test_id11_consequential_action_requires_human_approval` | Passed. |
| ID-12 | Expired, pending, rejected, cancelled and revoked approval tests | Passed with in-memory test store. |
| ID-13 | Replay and exact-scope mismatch tests in `test_approvals.py` | Passed with in-memory test store; not atomicity evidence. |
| ID-14 | Policy-version mismatch test in `test_approvals.py` | Passed. |
| ID-15 | Current-policy revalidation denial test in `test_authorization.py` | Passed locally; not wired to an execution worker. |
| ID-16 | `test_authorization.py::test_id16_l4_is_never_authorized` | Passed. |
| ID-17 | External provider and unapproved model tests in `test_provider_audit_governance.py` | Passed without invoking any provider. |
| ID-18 | Sensitive, unknown, unclassified and approved-non-sensitive data tests in `test_provider_audit_governance.py` | Passed; the approval verifier is a test double. |
| ID-19 | Disabled tool policy and execution-constraint tests | Passed; no tool process started. |
| ID-20 | Provider exception and policy failure/inactive tests | Passed as local fault tests; no remote policy service exists. |
| ID-21 | Redaction and undeclared audit-field rejection tests | Passed. |
| ID-22 | Model-requested privilege expansion/default-deny test | Passed. |
| ID-23 | Revoked approval before next check test | Passed with a test double; runtime notification/cleanup not integrated. |
| ID-24 | Revoked identity adapter-result test | Passed as adapter result; revocation source/cache behavior pending. |
| ID-25 | Cancellation transition and cancellation denial checks | Passed with a test store. |
| ID-26 | Missing and unauthorized approver tests | Passed with a test store; organizational approver policy remains unselected. |

## 6. Initial implementation verification results — pre-remediation baseline

Commands were run from `/home/user/projects/ent3` through the required RTK prefix. Final verification
was performed after recreating `.venv` from Python 3.12.3 and synchronizing the lockfile.

| Command | Exit | Result |
|---|---:|---|
| `rtk uv venv --clear --python /usr/bin/python3.12 .venv` | 0 | Clean local environment created with CPython 3.12.3. |
| `rtk uv sync --locked --python /usr/bin/python3.12` | 0 | Locked project and development dependencies synchronized. |
| `rtk uv lock --check --python /usr/bin/python3.12` | 0 | Manifest and lock are consistent. |
| `rtk uv run --locked ruff check src tests` | 0 | All lint checks passed. |
| `rtk uv run --locked ruff format --check src tests` | 0 | Formatting check passed. |
| `rtk uv run --locked pytest -q` | 0 | **60 passed**. |
| `rtk uv run --locked mypy` | 0 | Strict type check passed for 13 source files. |
| `rtk git diff --check` | 0 | No whitespace errors in tracked diff. |

## 7. Remaining integration and security limitations

- No real OIDC token signature/issuer/audience validation, provider, key rotation, credential
  revocation source or workload credential integration.
- No API submission path or worker-side pre-action authorization revalidation.
- No persistent policy/approval store, database transaction evidence, concurrency/race testing or
  production revocation propagation. An atomic local store contract now exists; its production
  implementation remains a P01-T03 gate.
- No authoritative audit store, event producer, retention enforcement or final event-envelope
  schema approval.
- No provider call, Ollama process, external provider, untrusted tool, state-changing task, database
  or application service was started.
- Threat controls are not independently validated; no production security certification is claimed.
- Exact approver organizational roles/separation-of-duties, data retention periods and runtime
  numerical limits remain unresolved gates.

These are blocking gates for production enforcement, not claims that test doubles provide those
capabilities.

## 8. Files created or modified

Created:

- `.gitignore`, `.python-version`, `pyproject.toml`, `uv.lock`.
- `src/ent3/__init__.py`.
- `src/ent3/security/__init__.py`, `identity.py`, `principals.py`, `actions.py`, `resources.py`,
  `policy.py`, `decisions.py`, `approvals.py`, `governance.py`, `provider_policy.py`, `audit.py`,
  and `exceptions.py`.
- `tests/__init__.py`, `tests/unit/__init__.py`, `tests/unit/security/__init__.py`,
  `tests/unit/security/conftest.py`, `test_identity.py`, `test_authorization.py`,
  `test_approvals.py`, and `test_provider_audit_governance.py`.
- `tests/contracts/__init__.py`, `tests/contracts/test_security_models.py`.
- `docs/specifications/ai_factory_vnext/P01-T02_IMPLEMENTATION_AUTHORIZATION_RECORD.md`.

Modified:

- This report, `15_P01_T02_IDENTITY_AUTHORIZATION_CONTRACT.md`, and
  `11_REQUIREMENTS_TRACEABILITY_MATRIX.md` to record implementation evidence and current status.
- No other existing P00/P01 task deliverable was changed.

`.venv/` is generated and ignored. No tests contain production credentials; test-only credential
strings appear only in isolated unit tests.

## 9. Deferred obligations and preserved gates

- DA-001 remains **OPEN**.
- DA-002 remains **DEFERRED**.
- DA-003 remains **DEFERRED**.
- T01-D12 remains pending; no claim of full P01-T01 specification reconciliation is made.
- Retention periods, numerical resource limits, production objectives, event schema approval and
  separate later-task authorization remain unresolved.

The deferred acceptance register was not modified.

## 10. P01-T03 readiness recommendation

P01-T03 is **NOT STARTED**. Do not treat this implementation as persistence readiness. Before T03,
require final P01-T02 acceptance; separately authorize T03; select and validate PostgreSQL/driver/
migration technologies; resolve retention, tenant isolation, backup/restore and event-schema rules;
and define resource limits. DA-001/DA-002/DA-003 remain unchanged.

**Pre-remediation status snapshot:** PARTIAL — design accepted; local contract implementation and
60 baseline tests passed; runtime integration and final acceptance pending. The remediation status
and final verification below supersede this historical snapshot.

## 11. P01-T02 security remediation — SEC-001 through SEC-005

The independent implementation review identified two local contract defects, one approval-store
contract gap, and missing resource-boundary negative tests. The remediation below records current
code and verification evidence; the earlier 60-test result above is the pre-remediation baseline.

| Finding | Root cause | Corrective implementation | Status |
|---|---|---|---|
| SEC-001 — HIGH — directly constructed principal could authorize | Policy eligibility relied on `AuthenticatedPrincipal` class membership and caller-selected `validation_id`. | `authenticate()` now mints a fresh principal only after the configured identity adapter returns a valid, current result. The in-process issuance registry binds the fresh ID to the exact returned object. Policy requires that record and checks expiry/revocation. Direct, copied and reconstructed models deny. | **RESOLVED at the application contract boundary**; process-local limitation documented in security contract. |
| SEC-002 — MEDIUM — sensitive caller strings could enter decision/audit data | Free-form strings and key-name-only redaction allowed sensitive values through allowed fields. | Bounded canonical identifiers, credential-pattern checks, Action and DenialReason enums, sanitized malformed/unknown inputs, explicit allowlisted audit serialization that revalidates model copies. | **RESOLVED for typed decision and audit serialization**. |
| SEC-003 — MEDIUM — approval checks preceded separate consumption | Read/check and consume could use stale state. | `ApprovalStore.validate_and_consume` returns typed outcomes and is responsible for one transaction over authoritative state, scope, status, version, expiry, revocation, use count and revision. `PolicyEngine.evaluate` does not consume; immediate `revalidate` does. The synchronized memory test double covers state transitions but not database guarantees. | **PARTIALLY RESOLVED — local atomic contract implemented; persistence/concurrency evidence OPEN**. |
| SEC-004 — MEDIUM — resource mismatch tests missing | Shared request fixture synchronized request and resource context. | Added independent resource tenant/project mismatch tests, as well as independently issued principal tenant/project mismatch cases with otherwise matching policy. | **RESOLVED**. |
| SEC-005 — MEDIUM — contradictory read-only governance could be bypassed with a copied L3 configuration | Normal model construction rejects `read_only_tasks_only=True` together with state-change enablement, but Pydantic `model_copy(update=...)` can bypass validators. | `test_sec005_contradictory_l3_configuration_cannot_authorize_state_change` verifies ordinary construction raises and the copied contradictory constraints still receive `STATE_CHANGING_DISABLED` from the policy hard guard. | **RESOLVED for local policy contract and regression-test scope**; state-changing runtime remains disabled. |

### Regression and verification evidence

- The original 26 security test specification IDs remain covered; their existing mapping in Section 5
  is retained. The regression suite adds direct construction, fabricated UUID, unverified claim,
  copy/reconstruction, expiry/revocation, malformed/oversized/sensitive identifier, unknown action,
  denial serialization, atomic approval state/revision/use and independent boundary mismatch cases.
- Original post-remediation run `rtk uv run pytest -v`: **81 passed** at that checkpoint (pre-remediation baseline: 60); this count is historical and is superseded by the current 84-test reconciliation in Section 12.
- Final verification commands and results:

| Command | Exit | Result |
|---|---:|---|
| Historical original run: `rtk uv run pytest -v` | 0 | **81 passed** at that checkpoint; current result is 84 passed in Section 12. |
| `rtk uv run ruff check .` | 0 | All checks passed. |
| `rtk uv run ruff format --check .` | 0 | Formatting check passed. |
| `rtk uv run mypy src` | 0 | Strict source type check passed for 14 source files. |
| `rtk uv lock --check` | 0 | Dependency lock consistent; no dependency changes. |
| `rtk git diff --check` | 0 | No whitespace errors in tracked diff. |

### Mandatory P01-T03 persistence acceptance gates

Do not treat the in-memory store as durable replay or concurrency evidence. Before P01-T03 persistence
acceptance, execute database-backed tests proving: concurrent single-use attempts produce exactly one
consume; revocation racing with consume has a defined fail-closed result; stale revision/state cannot
consume; expiry/scope/policy-version/current approver authority are checked in the same transaction;
rollback leaves neither partial consumption nor partial evidence; and consumption plus audit evidence
commit atomically. Retain immediate pre-action revalidation in P01-T05 runtime wiring.

### Current implementation limitations and preserved status

- No concrete identity provider or cryptographic token verification is implemented. The trust
  registry is process-local and does not defend against malicious Python code executing inside the
  trusted process; it prevents raw/reconstructed caller models from gaining eligibility through the
  normal application contract.
- No database-backed approval store, cross-process revocation, persistent audit store, API/worker
  wiring, provider invocation, or tool execution exists.
- DA-001 remains **OPEN**; DA-002 and DA-003 remain **DEFERRED**; T01-D12 remains pending.
- P01-T03 persistence implementation remains **NOT STARTED**; the authorized preparation is recorded in the P01-T03 specification and readiness report.

Recommended P01-T02 disposition: **PARTIAL — LOCAL SECURITY REMEDIATION COMPLETE; CONDITIONALLY
ACCEPT THE LOCAL CONTRACT SCOPE; PROVIDER, PERSISTENCE, RUNTIME AND FINAL ACCEPTANCE GATES REMAIN
OPEN.** This does not claim production enforcement or atomic database guarantees.

### Remediation files

Modified security implementation: `principals.py`, `identity.py`, `policy.py`, `governance.py`,
`identifiers.py` (new), `decisions.py`, `audit.py`, `resources.py`, and `approvals.py`.
Modified tests: security identity, authorization, approval, provider/audit and model contract tests;
added test-only `tests/unit/security/identity_helpers.py`.
Modified documentation: this report, `15_P01_T02_IDENTITY_AUTHORIZATION_CONTRACT.md`, and
`11_REQUIREMENTS_TRACEABILITY_MATRIX.md`.

## 12. Owner-supplied acceptance reconciliation — 2026-12-05

This addendum supersedes the earlier test-count snapshot for current local regression status while
preserving it as historical evidence. The owner supplied the exact SEC-A01–SEC-A14 criteria in the
P01-T03 readiness reconciliation request. The test suite and local checks were run against the
existing Python 3.12 `.venv`; `uv run --no-sync` prevented dependency synchronization/installation.

| Verification | Command | Result |
|---|---|---|
| Current automated suite | `rtk uv run --no-sync pytest -q` | **84 passed in 0.12s**. |
| Lint | `rtk uv run --no-sync ruff check .` | **All checks passed.** |
| Formatting | `rtk uv run --no-sync ruff format --check .` | **59 files already formatted.** |
| Static types | `rtk uv run --no-sync mypy src` | **No issues in 14 source files.** |
| Locked dependencies | `rtk uv lock --check --offline` | **Resolved 19 packages; lock check completed successfully.** No package was installed. |

The original post-remediation run of 81 tests recorded in Section 11 is a historical checkpoint; the
84-test run above is the current observed suite count. This addendum does not claim PostgreSQL,
identity-provider, API/worker, provider or tool-runtime integration.

### SEC-001–SEC-005 disposition

| Finding | Current disposition | Verified implementation/test evidence | Remaining limitation |
|---|---|---|---|
| SEC-001 — HIGH — trusted identity issuance | **RESOLVED within the local application-contract scope.** | `identity.py` mints an exact-object trusted issuance; `test_id01_valid_human_identity_is_returned`, `test_directly_constructed_principal_cannot_authorize`, `test_fabricated_validation_id_and_reconstruction_cannot_authorize`, and `test_modified_security_claim_copies_cannot_authorize` pass. | No cryptographic OIDC provider, cross-process trust or persistent revocation. This is not production certification. |
| SEC-002 — MEDIUM — audit-value protection | **RESOLVED within typed/minimized local audit serialization.** | `audit.py`, `identifiers.py`, `decisions.py`; audit contract, credential redaction, malformed/oversized and unknown-action tests pass. | No persisted authoritative audit store or full producer coverage. |
| SEC-003 — MEDIUM — atomic approval consumption | **PARTIAL — local atomic store contract verified; database guarantee OPEN.** | `ApprovalStore.validate_and_consume`; `test_id13_approval_cannot_be_replayed`, `test_atomic_consumption_rejects_stale_revision_and_revocation`, `test_atomic_consumption_rejects_scope_policy_and_remaining_use_mismatch`, and `test_atomic_consumption_increments_revision_and_rejects_repeated_use` pass against the synchronized memory double. | PostgreSQL concurrency, revocation race, rollback, persistence, audit atomicity and durable replay tests remain mandatory P01-T03 acceptance gates. |
| SEC-004 — LOW — resource isolation regression tests | **RESOLVED for local policy tests.** | `test_resource_tenant_and_project_mismatches_are_denied`, `test_principal_tenant_and_project_mismatches_are_denied` pass. | Database/RLS isolation remains unverified. |
| SEC-005 — MEDIUM — read-only governance enforcement | **RESOLVED for local policy contract and regression scope.** | `test_sec005_contradictory_l3_configuration_cannot_authorize_state_change` passes: ordinary construction rejects contradictory settings and a `model_copy` bypass is still denied by policy. | State-changing runtime remains disabled; no runtime effect boundary was exercised. |

### SEC-A01–SEC-A14 criterion mapping

“PASS” below is limited to the exact local requirement. Where the criterion names a local contract, a
memory test double, or a documentation result, it does not imply database durability or runtime
integration. SEC-A06/A07 explicitly preserve the SEC-003 persistence gate.

| ID and required result | Status | Source, test and actual evidence | Remaining limitation | Dependent work |
|---|---|---|---|
| SEC-A01 — Directly constructed principal denied. | **PASS — local** | `src/ent3/security/policy.py`; `test_directly_constructed_principal_cannot_authorize`; `test_direct_principal_and_reconstructed_copy_have_no_trusted_issuance` passed in the 84-test run. | No malicious-code-in-process or cryptographic provider claim. | No additional local fix; provider/runtime scope remains outside P01-T02. |
| SEC-A02 — Fabricated validation evidence denied. | **PASS — local** | `src/ent3/security/identity.py`, `src/ent3/security/principals.py`; `test_fabricated_validation_id_and_reconstruction_cannot_authorize`; `test_modified_security_claim_copies_cannot_authorize` passed in the 84-test run. | Trusted issuance registry is process-local. | Persistent/provider trust integration remains a later integration obligation. |
| SEC-A03 — Legitimately validated identity evaluated correctly. | **PASS — local** | `src/ent3/security/identity.py::authenticate()` and `src/ent3/security/policy.py::PolicyEngine`; `test_id01_valid_human_identity_is_returned`; `test_id01_read_only_action_allowed_with_matching_scope` passed in the 84-test run. | Provider is a test stub; no OIDC cryptography/provider integration. | Provider integration is not evidenced by this local acceptance. |
| SEC-A04 — Sensitive audit-value propagation prevented. | **PASS — local** | `src/ent3/security/audit.py`, `src/ent3/security/identifiers.py`; `test_id21_audit_redaction_removes_credentials_and_payloads`; `test_audit_contract_rejects_credentials_and_unnecessary_payloads`; `test_sensitive_unknown_action_and_malformed_correlation_are_not_serialized` passed in the 84-test run. | No persisted audit sink or every-producer telemetry test. | P01-T03 durable audit persistence; later producer coverage. |
| SEC-A05 — Malformed and oversized values handled safely. | **PASS — local** | `src/ent3/security/identifiers.py`, `policy.py`, `audit.py`; `test_oversized_identifier_is_denied_without_propagation`; `test_sensitive_unknown_action_and_malformed_correlation_are_not_serialized`; `tests/contracts/test_security_models.py::test_audit_identifier_fields_reject_sensitive_or_malformed_values` passed in the 84-test run. | Values are checked at the local contract boundary only. | P01-T03 must preserve bounded validation at repository/database boundaries. |
| SEC-A06 — Atomic approval-consumption contract implemented. | **PASS — local contract; database acceptance OPEN** | `src/ent3/security/approvals.py::ApprovalStore.validate_and_consume`; `test_id13_approval_cannot_be_replayed` proves preflight `evaluate()` leaves APPROVED/one use, immediate `revalidate()` consumes once, and replay denies; `test_atomic_consumption_increments_revision_and_rejects_repeated_use` passed in the 84-test run. | Memory double does not prove PostgreSQL transaction isolation, atomic persistence or durability. | P01-T03 SEC-003 / PG-A04–PG-A11 are mandatory; preserve rollback/durability gates. |
| SEC-A07 — Stale approval state rejected. | **PASS — memory-double scope; database acceptance OPEN** | `src/ent3/security/approvals.py`; `test_atomic_consumption_rejects_stale_revision_and_revocation`; typed `STALE_REVISION` result passed in the 84-test run. | PostgreSQL stale-row/race behavior remains SEC-003/P01-T03 gate. | P01-T03 PG-A05–PG-A06 and SEC-003 gates. |
| SEC-A08 — Independent resource-scope tests pass. | **PASS — local** | `src/ent3/security/resources.py`, `policy.py`; `test_resource_tenant_and_project_mismatches_are_denied`; `test_principal_tenant_and_project_mismatches_are_denied` passed in the 84-test run. | No database/RLS scope test yet. | P01-T03 PG-A03 tenant/project database isolation. |
| SEC-A09 — Existing regression tests pass. | **PASS — current suite** | `rtk uv run --no-sync pytest -q`: **84 passed in 0.12s**. | Unit/contract suite only; integration remains pending. | Continue the baseline alongside P01-T03 PG-A01–PG-A15. |
| SEC-A10 — Static analysis and dependency checks pass. | **PASS — current local checks** | `rtk uv run --no-sync ruff check .` passed; `ruff format --check .` found 59 files formatted; `mypy src` passed for 14 source files; `rtk uv lock --check --offline` resolved 19 packages successfully. | No dependency vulnerability audit or PostgreSQL compatibility installation was performed. | Exact persistence dependency security/compatibility/reproducibility gates before authorized lock change. |
| SEC-A11 — Documentation matches implementation. | **PASS — reviewed local scope** | This report and `15_P01_T02_IDENTITY_AUTHORIZATION_CONTRACT.md` record the 84-test evidence, SEC-005, trust-copy behavior, approval preflight behavior and local-vs-database limits. | Database/runtime behavior is explicitly not claimed. | Update docs with every later integration result. |
| SEC-A12 — No unresolved HIGH or CRITICAL finding within reviewed local scope. | **PASS — SEC-001 local finding only** | The identified HIGH issue SEC-001 is resolved at the application contract boundary; direct, reconstructed and modified principals deny in the cited tests in the 84-test run. | Does not claim no production findings, certification, or completion of provider/runtime threat review. | Reassess findings on integration and runtime boundaries. |
| SEC-A13 — Contradictory governance cannot authorize state changes. | **PASS — local** | `src/ent3/security/governance.py`, `src/ent3/security/policy.py`; `test_sec005_contradictory_l3_configuration_cannot_authorize_state_change` passed in the 84-test run. | Runtime state-changing effects remain disabled and unexecuted. | No additional local fix; runtime effect boundary remains later work. |
| SEC-A14 — Mandatory governance restrictions override permissive policy rules. | **PASS — local** | `src/ent3/security/policy.py`; `test_id_state_changing_task_class_is_disabled`, `test_reconstructed_permissive_constraints_cannot_enable_untrusted_tools`, `test_id16_l4_is_never_authorized` passed in the 84-test run. | No API/worker/effect-boundary runtime test. | Keep restrictions enforced at future API/worker/effect boundaries. |

All 14 owner-supplied local criteria are satisfied at the scope stated in the mapping. P01-T02 remains
**PARTIAL — LOCAL IMPLEMENTATION CONDITIONALLY ACCEPTED; INTEGRATION ACCEPTANCE PENDING.** SEC-A06/A07
and SEC-003 still require PostgreSQL proof of concurrent single-use consumption, revocation-vs-
consumption ordering, stale revision, rollback without partial evidence, audit/consumption atomicity,
and durable replay prevention. P01-T02 integration obligations remain open.

## 13. P01-T03 status cross-reference (updated 2026-12-06)

The initial preparation status recorded in this section is historical and is superseded by later
P01-T03 implementation authorization. Current design and preparation evidence is in
`docs/architecture/ai_factory_vnext/17_P01_T03_PREPARATION_REPORT.md`; the current implementation,
acceptance matrix and operational blockers are in
`docs/architecture/ai_factory_vnext/19_P01_T03_RECOVERY_AND_BACKUP_APPROVAL_PACKAGES.md`.
P01-T03 remains **PARTIAL — ACCEPTANCE PENDING** after isolated PostgreSQL integration; permanent
recovery-authority acceptance and DB-A14 backup/restore acceptance remain open. `ent3_dev` remains
unmigrated and runtime activation remains prohibited. DA-001 remains **OPEN**; DA-002/DA-003 remain
**DEFERRED**; T01-D12 remains pending.
