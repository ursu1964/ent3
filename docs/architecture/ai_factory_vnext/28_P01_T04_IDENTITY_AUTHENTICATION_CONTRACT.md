# P01-T04 Identity and Authentication Security Contract

- Project: ENT3
- Task: P01-T04-C
- Baseline: `309c87882c6bd8283a59f8288fea6ca5dc49870e`
- Status: **ARCHITECTURAL CONTRACT ACCEPTED; IMPLEMENTATION AND OPERATIONAL DEPLOYMENT NOT AUTHORIZED**
- Related specification: `docs/specifications/ai_factory_vnext/P01-T04.md`
- Decision status: ID-D01–D17 and ID-C01–C25 are accepted at design level. T04-D01–D14 remain unchanged.

## 1. Purpose and boundary

This report records the detailed identity and authentication contract for the P01-T04 resource
server. It supplements P01-T04; it does not replace or repeat its task/API specification. The approved
design separates human and workload token profiles, token verification, identity and membership
authority, and process-local trusted-principal issuance.

This approval is architectural only. It authorizes no source changes, dependency selection or
installation, provider deployment, identity/key provisioning, API exposure, operational database
work, service activation, or runtime use. A later implementation task must have separate explicit
authorization and preserve the gates recorded in Section 11.

## 2. Provider assessment and authentication profiles

### 2.1 Provider direction

Keycloak is the preferred future candidate for evaluation, not a selected or deployed identity
provider. The evaluation must establish support for separate human and workload clients, exact API
audiences, stable issuer/subject values, PKCE S256, workload `private_key_jwt`, RS256 JWT access
tokens, JWKS discovery and overlapping key rotation, token and identity revocation, and suitable
administrative/audit controls. Authentik and ZITADEL remain comparison candidates.

| Candidate | Assessment for ENT3 | Evaluation point |
|---|---|---|
| Keycloak | Preferred candidate for the first future evaluation; provides OIDC/OAuth clients and service-account support. | PKCE and client-profile protections must be explicitly configured and tested; provider capability alone does not enforce the ENT3 token profile. |
| Authentik | Viable comparison candidate with authorization-code, PKCE, and client-credentials support. | Verify asymmetric access-token signing and public JWKS configuration; do not accept an HMAC profile as a substitute for the approved RS256 contract. |
| ZITADEL | Viable comparison candidate with documented PKCE and workload private-key client-authentication options. | Verify exact RFC 9068 claims, audience/profile separation, revocation behavior, and selected JWT/opaque mode. |

Selection criteria are exact issuer and audience behavior; separate human/workload client registration
and grant controls; stable subject/client identifiers; PKCE S256 enforcement; workload
`private_key_jwt`; RFC 9068 `typ` and claims; RS256 signing and public JWKS; planned overlap/rotation;
token and identity revocation/freshness; administrative separation and audit; metadata endpoint
control; and supportability in the eventual isolated development environment. Provider selection
requires comparative evidence and separate deployment authorization.

### 2.2 Human profile

The human authentication client uses OIDC Authorization Code with PKCE S256, transaction-specific
`state` and `nonce`, exact redirect URI matching, issuer/mix-up protection, and secure transaction
binding. The authorization server issues an OAuth access token for the ENT3 API audience. The API
accepts that access token only; an OIDC ID token is for authentication claims about the end user to
the relying party and is not an API bearer credential. Client/BFF implementation and testing are
separate from resource-server adapter testing.

The resource server recognizes the human profile only when the exact configured issuer and the
token's `client_id` match a human-client allowlist. It derives `PrincipalKind.HUMAN` from this trusted
configuration, not a token-supplied kind claim.

### 2.3 Workload profile

Workloads use OAuth client credentials with `private_key_jwt` client authentication at the token
endpoint. Each workload has an independent client registration, key lifecycle, audience, and narrow
scope allowlist. The resource server recognizes the workload profile only through the configured
issuer and a disjoint workload-client allowlist, then derives `PrincipalKind.WORKLOAD` itself.

Client assertion signing and access-token signing are independent cryptographic roles. The API
verifies only the authorization server's access-token signature. A workload assertion, client key,
or access-token header cannot establish API signing trust. No shared or human/workload-reused
credentials are permitted.

### 2.4 Profile exclusivity

The human and workload client-ID allowlists must be disjoint. Prefer distinct exact audiences for
the two profiles. If provider capability requires one shared API audience, the disjoint client-ID
allowlists and profile-specific scope sets remain mandatory. A token must resolve to exactly one
profile; an unknown or ambiguous profile is denied. Human ID tokens, workload tokens presented as
human, and human tokens presented as workload are rejected.

## 3. Access-token and parser contract

### 3.1 Format and cryptographic profile

The development profile is RFC 9068 JWT access tokens with RS256 only. PyJWT is the approved
development library candidate, subject to a separate implementation dependency review. Cryptographic
verification must use a maintained JOSE library with an explicit one-algorithm allowlist; verification
must never select an algorithm from untrusted input. Opaque-token introspection remains an alternative
only if later evidence shows that provider-side revocation semantics are required and its online
availability dependency is accepted. Profiles must not guess or silently fall back between token
formats.

Require protected-header `alg=RS256`, `typ=at+jwt` or `application/at+jwt`, and a configured-JWKS
`kid`. For the selected profile, the accepted key is RSA, bound to RS256, and usable for signature
verification. Require at least 2,048-bit RSA keys; prefer 3,072-bit keys for new signing keys; reject
keys above the approved 4,096-bit ceiling. Reject `none`, algorithm substitution, unsupported
critical headers, `jku`, `x5u`, private JWK fields, and incompatible key types or uses.

### 3.2 Required claims and timestamps

Require exactly these claims, with `nbf` as the only optional claim:

| Claim | Contract |
|---|---|
| `iss` | Exact configured issuer string. |
| `sub` | Nonempty, bounded, stable issuer-scoped subject. |
| `aud` | Exact configured API audience, represented as a string or a one-element array. |
| `exp` | Required strict JSON integer NumericDate. |
| `iat` | Required strict JSON integer NumericDate. |
| `jti` | Required nonempty, bounded token identifier. |
| `client_id` | Required nonempty client identifier; selects one configured human/workload profile. |
| `scope` | Required nonempty scope set with unique identifiers and exactly one ASCII space between identifiers; malformed separators or unknown/operation-inapplicable scopes deny. |
| `nbf` | Optional strict JSON integer NumericDate, subject to the same timestamp checks. |

NumericDate values must be JSON integers, not booleans, floating point values, strings, or null.
Require `exp > iat`; when `nbf` is present, require `nbf >= iat` and `exp > nbf`. Require
`exp - iat <= 300` seconds. With 30-second skew, reject `iat` or `nbf` later than `now + 30s` and
reject when `exp <= now - 30s`. Skew does not extend the 300-second maximum lifetime.

Scope parsing rejects leading or trailing spaces, repeated spaces, tabs, line breaks, non-ASCII
separators, and duplicate identifiers. Each identifier must match the ASCII OAuth scope-token
character set. Token scopes are authorization inputs only. They neither establish tenant/project
membership nor override policy. The token must not supply authoritative `tenant_id`, `project_ids`,
`kind`, or other membership state. The API resolves current membership independently.

### 3.3 Strict parsing and bounds

| Input | Approved development limit |
|---|---:|
| Compact access token | 8,192 bytes maximum |
| Protected-header JSON | 1,024 bytes maximum; exactly `alg`, `typ`, and `kid` |
| Claims object | At most 9 members; no unknown members |
| JSON nesting | Maximum depth 2 |
| `iss` | 512 UTF-8 bytes maximum |
| `sub` | 256 UTF-8 bytes maximum |
| `client_id` | 128 UTF-8 bytes maximum |
| `jti` | 128 UTF-8 bytes maximum |
| `kid` | 128 UTF-8 bytes maximum |
| `aud` | 256 UTF-8 bytes maximum; one value only |
| `scope` | 1,024 UTF-8 bytes maximum |
| Discovery/JWKS response | 262,144 bytes maximum |
| Keys in one JWKS set | 16 maximum |

The protected header has no extension fields. Claims are limited to the required fields and optional
`nbf`. Reject duplicate JSON member names in JWT headers, claims, discovery metadata, and JWKS;
malformed UTF-8, noncanonical or malformed compact encoding, unsupported values, duplicate `kid`
entries, oversized content, and unrecognized fields also fail closed. An RSA JWK must include
`kty`, `kid`, `use`, `alg`, `n`, and `e`; the only permitted optional field is
`key_ops=["verify"]`.

Reject duplicate or conflicting Authorization headers and multiple bearer credentials by inspecting
the raw request-header list before framework normalization. Reject credentials in query parameters,
form bodies, cookies, or alternate headers. The API must not accept caller-asserted identity headers.

## 4. JWKS cache, rotation, and emergency revocation

### 4.1 Normal JWKS refresh and planned rotation — ID-D08

Obtain discovery and JWKS data only from the configured issuer trust path. Cache keys only after
strict parsing and issuer, key-use, algorithm, and duplicate-key validation.

- Refresh at cache age **≥300 seconds**.
- A cached set is usable only while age is **<900 seconds**; at 900 seconds it is stale and unusable
  unless refreshed.
- For an unknown `kid`, allow at most one bounded refresh when **≥30 seconds** have elapsed since the
  previous forced refresh for that issuer. Otherwise reject the token.
- No stale grace is allowed after maximum cache age.

Planned rotation publishes a new key before signing with it and retains the old key through token
expiry and cache convergence. Rotation does not override emergency revocation.

### 4.2 Emergency signing-key revocation — ID-D10

Emergency revocation is independent of normal JWKS refresh and rotation. An authenticated authority
publishes a monotonic update naming issuer and `kid`. Connected healthy API processes should receive
and apply it within a **5-second propagation target**; receipt blocks the key immediately and evicts
its active cached verification material.

A disconnected process may use its last authenticated revocation snapshot only while that snapshot
is **less than 60 seconds old**. At 60 seconds, or without a trustworthy snapshot, it fails closed
and must not authenticate callers. The 60-second disconnected acceptance window is a maximum
residual exposure, not a grace after the process has received a revocation. The 5-second target is a
propagation target, not a guarantee that a disconnected process learns the update.

Recovery from emergency revocation requires separately authorized replacement-key verification,
fresh authority state, and an audited explicit removal of the emergency block. Automatic key
rotation or block removal is not permitted.

## 5. Independent revocation authorities and authenticated snapshots

Maintain four logically independent authority streams:

1. Signing-key revocation: issuer and `kid`.
2. Token revocation: issuer and `jti`.
3. Principal status/revocation: issuer-qualified stable principal identity and identity revision.
4. Tenant/project membership status: stable principal plus tenant/project scope and membership
   revision.

Success from one stream cannot substitute for another. Token, principal, and membership checks are
independent. Each authority stream must provide authenticated state, revisions, source timestamps,
freshness, and a failure path. Missing, stale, unavailable, malformed, contradictory, or revoked
evidence denies access.

Authority snapshots contain a stream identifier, nonnegative signed 64-bit revision, state digest,
authenticated source-generated timestamp, and authenticated `valid_until`. The maximum snapshot
lease is 60 seconds (`valid_until - generated_at <= 60s`). Reject a source timestamp more than the
approved 30-second clock skew into the future and reject an expired validity interval. Future-time
tolerance must not extend the 60-second freshness window: compute remaining freshness as the lesser
of `valid_until - local_wall_time` and `60s - max(0, generated_at - local_wall_time)`, and reject if
that value is not positive. Snapshots must be authenticated by the configured authority channel and
their payload integrity verified. Freshness is based on authenticated source timestamps and
validity—not the local receipt time. Convert the remaining lease once to a monotonic expiry; replay
cannot reset the lease.

Persist each stream's revision high-water mark together atomically with its state digest. Reject
lower revisions. Equal revision is idempotent only for an identical persisted state digest; conflicts
fail closed. Higher full-snapshot revisions may skip numbers; delta streams require contiguous
revisions or a full resynchronization. Revisions never wrap or reset. After restart, fetch a fresh
authenticated snapshot at or above the persisted high-water mark before readiness. If this cannot be
established, authentication remains unavailable.

The approved **60-second maximum freshness** applies to token, principal, membership, and ordinary
revocation authority evidence. Emergency key
revocation retains the separate 5-second propagation target and 60-second disconnected acceptance
boundary above.

## 6. Authoritative membership and trusted-principal issuance

The current `IdentityProvider.validate()` returns an `IdentityValidationResult` containing an
`AuthenticatedPrincipal`; `authenticate()` then creates a second process-local trusted principal.
`IdentityClaims` is documented as untrusted but does not carry `client_id`, `jti`, `scope`, or profile
information and currently requires tenant/project scope. These interfaces need an implementation
design update before an adapter is built.

The compatibility target is to validate the access token and uniquely select its profile, resolve
authoritative current membership, then create the principal through the existing trusted issuance
path. Membership must not be copied from untrusted token claims. Principal validity must end at the
earliest of token expiry and every applicable authority freshness lease: token-specific revocation,
signing-key revocation, principal status, and tenant/project membership. No principal is issued if
any required authority evidence is missing, stale, unavailable, or contradictory.

Preserve `AuthenticatedPrincipal` as immutable process-local evidence. Only the exact object issued by
`authenticate()` is trusted by policy. A constructed, copied, serialized, expired, revoked, or
cross-process principal is not trusted. Signed `IdentityEvidence` remains a separate mechanism for
an independently verified process boundary; it is not an API bearer token or a replacement for
local issuance. Test-only signed-evidence trust must remain rejected by runtime construction.

The current local revocation registry is not distributed. Persisted `Principal` and
`PrincipalMembership` records do not become authentication authorities merely by existing;
`PrincipalRepository.record_verified_identity()` explicitly records synchronized state, not caller
authentication. The future synchronization, revision, freshness, and fail-closed interfaces remain
implementation dependencies.

## 7. Network restrictions, deadlines, and failure behavior

Identity endpoint requests use configured HTTPS issuer metadata and JWKS endpoints only. Do not use
token-controlled URLs. Disable redirects; require TLS 1.2 or newer and hostname verification. Use
hostname-only runtime endpoints on port 443, with DNS results checked against explicitly approved
destination CIDRs and the actual connection bound to an approved address while preserving TLS SNI and
hostname validation. Reject loopback, link-local, multicast, unspecified, and metadata-service
addresses in runtime mode. Private network addresses require explicit approved CIDRs. Loopback is
allowed only in isolated test configuration.

Ignore ambient proxy environment variables. Any proxy requires separate explicit approval, fixed
endpoint configuration, and a defined trust policy. DNS resolution, address validation, TLS, redirects,
and proxy behavior must be tested against rebinding and SSRF attempts.

Use a **5-second overall monotonic authentication deadline**, including parsing, key refresh,
revocation, principal, and membership checks. Use the approved **1-second connect timeout**, **2-second
per-request response deadline**, maximum **64 concurrent authentication evaluations per process**,
and maximum **8 outbound identity requests per issuer per process**. There is no unbounded wait queue;
saturation or deadline expiry fails closed without issuing a principal.

Invalid credentials receive a generic denial; missing or inadequate authorization receives a
denial without protected data. Trust-source outages may return a sanitized service-unavailable result,
but no principal is issued and no fallback to stale, unsigned, ambiguous, or test evidence is allowed.
Logs and audit events must not expose bearer tokens, private keys, raw credential material, or
sensitive claim contents.

## 8. Adversarial acceptance tests

Resource-server tests use synthetic issuer keys, fixed time, isolated authority fakes, and no
operational database. Required cases include:

- Human/workload profile acceptance and cross-profile, unknown-client, ambiguous-profile, ID-token,
  and wrong-audience rejection.
- RS256 success; wrong algorithm, `typ`, key type/use/size, issuer, signature, key/issuer binding,
  and token-controlled key URL rejection.
- Missing/wrong-type/out-of-range NumericDate; inconsistent timestamps; exact expiry, skew, and
  maximum-lifetime boundaries; absent or invalid scope.
- Duplicate Authorization headers, duplicate JSON members, malformed encoding, unknown claims or
  headers, duplicate JWKS `kid`, oversized inputs, and key-count/parser-bound violations.
- Planned JWKS rotation overlap, refresh boundaries, unknown-`kid` cooldown, maximum-age expiry,
  endpoint errors, and emergency key revocation.
- Token-, principal-, membership-, and key-revocation independence; stale/replayed snapshots,
  lower/equal-conflicting revisions, stream gaps, restart high-water enforcement, and outage limits.
- DNS rebinding, disallowed address answers, TLS hostname failures, redirects, proxy injection,
  connection limits, endpoint timeout, concurrency saturation, and aggregate deadline expiry.
- Current membership resolution, tenant/project spoofing, exact process-local issuance, forged or
  copied principal rejection, and separation from signed internal identity evidence.
- Synthetic issuer trust accepted only in test construction and rejected by operational/runtime
  construction; sanitized failure outputs and secret-free logs.

Future OIDC client/BFF tests are separate and cover PKCE S256, transaction `state`/`nonce`, redirect
binding, code injection/replay, issuer mix-up, and session handling. They do not substitute for
resource-server validation tests.

## 9. ID-C01–C25 correction history

| ID | Closed design correction |
|---|---|
| ID-C01 | Human and workload token profiles are mutually exclusive. |
| ID-C02 | Client authentication is separate from authorization-server access-token signing. |
| ID-C03 | Access tokens have exact configured claim, issuer, audience, type, algorithm, and time validation. |
| ID-C04 | Reject ambiguous headers, duplicate JSON members, and incompatible keys. |
| ID-C05 | Emergency signing-key revocation is independent of normal cache/rotation behavior. |
| ID-C06 | Token, principal, and membership revocation use separate authorities. |
| ID-C07 | Reconcile `IdentityProvider`/`IdentityClaims` with verified-claims, membership-resolution, then principal issuance. |
| ID-C08 | Preserve exact-object trusted process-local principal issuance. |
| ID-C09 | Separate resource-server tests from future OIDC client/BFF tests. |
| ID-C10 | Isolate synthetic issuer trust and reject test trust in runtime. |
| ID-C11 | Require strict integer NumericDate and timestamp relationships. |
| ID-C12 | Bound claims, identifiers, keys, counts, and parser input. |
| ID-C13 | Require RSA ≥2,048 bits; prefer 3,072 bits for new keys; maximum 4,096 bits. |
| ID-C14 | Require scope and deny absent or operation-inapplicable scope. |
| ID-C15 | Define distributed emergency revocation, restart, and outage behavior. |
| ID-C16 | Use monotonic authority revisions and reject stale/conflicting updates. |
| ID-C17 | Use monotonic cache timing and explicit expiry boundaries. |
| ID-C18 | Bound aggregate authentication duration and concurrency. |
| ID-C19 | Restrict identity endpoints, DNS/IP destinations, TLS, redirects, and proxy trust. |
| ID-C20 | Reconcile identity interfaces while preserving P01-T02 regression guarantees. |
| ID-C21 | Distinguish the 5-second emergency propagation target from the 60-second disconnected acceptance limit. |
| ID-C22 | Use nonnegative signed 64-bit authority revisions. |
| ID-C23 | Add token-specific revocation as an independent authority stream. |
| ID-C24 | Authenticate source timestamps and prevent snapshot replay from renewing freshness; require fresh state after restart. |
| ID-C25 | Preserve ID-D10 for emergency revocation and ID-D08 for normal JWKS caching/rotation. |

## 10. Approved ID-D01–D17 decision register

These are owner-approved architectural directions and development security settings. They do not
authorize implementation or operational deployment. Preserve all IDs and meanings.

| ID | Approved direction | Alternative / rationale retained in the decision |
|---|---|---|
| **ID-D01** | Keycloak is the preferred future evaluation candidate only. | Authentik and ZITADEL remain comparison candidates; provider deployment is not approved. |
| **ID-D02** | Human flow is Authorization Code with PKCE S256; client/BFF tests are separate. | Human client architecture and future implementation remain subject to separate scope. |
| **ID-D03** | Workload flow is client credentials with `private_key_jwt`. | mTLS or workload federation may be reconsidered with deployment evidence; no shared secrets by default. |
| **ID-D04** | Use RFC 9068 JWT access tokens for the approved profile. | Opaque introspection is an alternative only with explicit online availability/revocation rationale. |
| **ID-D05** | PyJWT is the development library candidate; no dependency installation is authorized. | Another maintained JOSE library may be evaluated before implementation. |
| **ID-D06** | Use the exact strict token, claim, key, and parser contract in Sections 3.1–3.3. | Provider-specific extensions require explicit review rather than permissive parsing. |
| **ID-D07** | Use 300-second maximum token life and 30-second clock skew. | Values are approved development settings, not production SLOs. |
| **ID-D08** | Normal JWKS refresh 300s, maximum age 900s, no grace, unknown-`kid` cooldown 30s; planned rotation overlaps keys. | Emergency revocation is expressly governed by ID-D10 instead. |
| **ID-D09** | Keep token, principal, and membership authorities independent; require current authoritative membership. | Each authority's operational source remains a prerequisite. |
| **ID-D10** | Emergency signing-key revocation targets 5-second propagation; disconnected processes may accept from authenticated state for less than 60 seconds, then fail closed. | The target is not a guarantee for disconnected hosts; the 60-second window is residual exposure. |
| **ID-D11** | Token ≤8 KiB; metadata/JWKS ≤256 KiB; max 16 JWKS keys; bounded parser and concurrency settings apply. | Limits are approved development security settings and must be enforced in implementation. |
| **ID-D12** | Overall auth deadline 5s; 1s connect, 2s per-request response; HTTPS/TLS 1.2+, redirects disabled, DNS/IP allowlists, ambient proxies ignored. | Proxy use and destination CIDRs require explicit trust configuration. |
| **ID-D13** | Mandatory scope plus authoritative tenant/project membership resolution; token claims do not grant membership. | Authority implementation and freshness integration remain pending. |
| **ID-D14** | Preserve process-local principal issuance; use signed evidence only across a verified process boundary. | Signed evidence remains distinct from API access tokens. |
| **ID-D15** | Resource-server tests and future OIDC client/BFF tests are separate suites. | One suite cannot substitute for the other's trust-boundary coverage. |
| **ID-D16** | Fail closed on missing, stale, unavailable, contradictory, or ambiguous trust evidence; return sanitized errors. | Availability does not justify fallback to untrusted or stale authorization. |
| **ID-D17** | Use nonnegative signed 64-bit revisions, persisted high-water marks, authenticated source timestamps, replay-resistant freshness, and fresh snapshots before readiness after restart. | Stream-specific persistence and authority authentication must be implemented and separately accepted. |

## 11. Implementation and operational dependencies

### Implementation prerequisites

- Separate implementation authorization; this report is not authorization to modify source or install
  PyJWT or another package.
- Concrete adapter contract separating untrusted token claims, validated profile/identity, resolved
  membership, and process-local principal issuance.
- Implemented, independently testable token, principal, membership, and key-revocation authorities;
  authenticated snapshots; revision high-water persistence; restart and fail-closed readiness rules.
- Reviewed issuer/profile configuration, exact host/CIDR policy, DNS pinning, TLS, cache behavior,
  deadlines, concurrency, secret handling, and audit behavior.
- Full isolated adversarial and P01-T02 regression evidence. No synthetic issuer or test trust may be
  selectable through runtime configuration.
- Separate future OIDC client/BFF scope and tests if a human login client is required.

### Operational dependencies and blockers

- No identity provider is selected, deployed, or configured. Operational issuer signing keys,
  workload client keys, emergency revocation authority, membership source, and trust snapshots do
  not exist as accepted runtime services.
- No API exposure, service activation, operational identity synchronization, or production freshness
  guarantee is authorized.
- T04-D01–D14 remain unchanged. DA-001 is OPEN; DA-002 and DA-003 are DEFERRED; T01-D12 and
  T03-D13 remain pending as recorded in P01-T04.
- P01-T03 remains **PARTIAL — ACCEPTANCE PENDING**. MNT-I04B is pending; STOR-07–12 remain deferred;
  operational backups remain disabled. The accepted backup-first gate requires encrypted backup and
  isolated restoration before permanent database role/ACL/HBA changes or operational migrations.
- P01-T05 remains a separate worker boundary. This identity contract authorizes no dispatch, task
  execution, cancellation delivery, retries, cleanup, external effects, or runtime activation.
- Specification and design acceptance do not satisfy implementation, persistence G2, operational,
  deployment, or activation gates.
