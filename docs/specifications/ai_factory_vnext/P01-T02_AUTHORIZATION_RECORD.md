# ENT3 — P01-T02 Design Authorization Record

- Project: ENT3
- Task: P01-T02 — Identity, Authorization and Policy Contracts
- Workspace: `/home/user/projects/ent3`
- Branch: `main`
- Authorization source: explicit project-owner instruction received 2026-12-05
- Status: **AUTHORIZED FOR DESIGN ONLY — NO RUNTIME IMPLEMENTATION**
- Original proposed specification: [`P01-T02.md`](P01-T02.md), preserved unchanged

## Recorded authorization

The project owner explicitly authorized P01-T02 for identity, authorization, security and policy
contract design, subject to the complete existing specification in `P01-T02.md` and the additional
coverage and restrictions in the authorization instruction.

Authorized work includes design artifacts for:

- human/workload OIDC-compatible identity, principal attribution, token validation, tenant/project
  context and separation of human/workload authority;
- centralized default-deny authorization, action/resource scope, policy versioning, decision IDs,
  denial reasons, failure handling and immediate pre-action revalidation;
- scoped human approval, authorized approver, expiry, revocation, rejection/cancellation, replay
  protection and revalidation after policy changes;
- L0–L4 governance, with risk classification never granting authority and L4 prohibited;
- restricted local Ollama/model/data policy, external-provider denial, read-only posture, disabled
  state changes and disabled untrusted tools pending independent isolation validation;
- threat model, security audit/event contract and documented positive/negative contract tests.

The owner requires preservation of DA-001 **OPEN**, DA-002 **DEFERRED** and DA-003 **DEFERRED**.
SF3 access, external model providers, state-changing task classes and untrusted tool execution remain
prohibited under this authorization. Dependency installation, service configuration, runtime
implementation, commits, pushes and P01-T03 are outside its scope.

## Resulting artifacts

- `docs/architecture/ai_factory_vnext/15_P01_T02_IDENTITY_AUTHORIZATION_CONTRACT.md`
- `docs/architecture/ai_factory_vnext/16_P01_T02_COMPLETION_REPORT.md`

This authorization record is separate from the original draft specification. It does not modify or
replace that draft, and it does not itself constitute acceptance of the resulting design.
