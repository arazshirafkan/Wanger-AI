# Wanger Platform integration contract

**Purpose:** Prevent Wanger AI from reimplementing shared Wanger services and define the integration boundary.

**Inspected source:** `arazshirafkan/Wanger-platform`, branch `main`, `contracts/openapi.json`, inspected 2026-12-31.

**Observed contract baseline:** OpenAPI 3.1.0, API version 0.1.0, Git blob SHA `9e83b5d2fac4a924a78ac4f6480fc3337ee240f1`. The Platform repository is authoritative; this document is a consumer guide, not a replacement for its OpenAPI.

## 1. Platform-owned capabilities

The Platform README and architecture documentation describe a single FastAPI modular monolith with these modules:

- Wanger ID / identity: accounts, OIDC sign-in, sessions, roles, consent, export, deletion.
- Connect: product registry, API keys, signed webhooks, API usage.
- Billing: plans, limits, AI credits, append-only ledger, promotions, payment-provider interface.
- Notifications, Support, Status, Analytics, Developer Platform, Config, Operations.

Wanger AI must consume these shared capabilities. It must not create a parallel account database, OIDC provider, product-key registry, plan catalog, entitlement engine, credit ledger, shared support desk, or shared notification inbox.

The Platform repository says payment processing is an interface only and has no active payment provider. Do not assume checkout or payment capability exists.

## 2. Authentication modes

### Human/user context

- Use Platform OIDC.
- Interactive clients use Authorization Code with PKCE.
- Read the issuer, endpoints, supported algorithms, and JWKS URI from the configured Platform discovery document.
- The inspected Platform architecture documents ES256 access tokens with a ten-minute lifetime and rotating refresh tokens. Confirm the live discovery document, implementation, and token claims before relying on these details.
- Verify signature, issuer, audience, expiry, not-before where present, key ID, and the exact required claims.
- Never invent claim names. The canonical user ID must come from the verified Platform subject claim once confirmed against the implementation.
- Never link accounts by an unverified email address.

### Service-to-service context

- The Platform OpenAPI description states that services authenticate with a product API key (`wk_…`) or a client-credentials token.
- Wanger AI must use its own registered product/client credential, with minimum required permissions.
- A user access token is not a substitute for a service credential; a service credential is not a user identity.
- Do not create or request production credentials during local architecture work.

## 3. Verified API surface observed in OpenAPI

The following paths were present in the inspected Platform contract. Their request and response schemas must be re-read from the current OpenAPI at implementation time.

| Purpose | Method and path | Notes |
|---|---|---|
| OIDC discovery | `GET /.well-known/openid-configuration` | Resolve issuer and endpoint metadata |
| Signing keys | `GET /.well-known/jwks.json` | Verify signed tokens |
| Token endpoint | `POST /oauth/token` | Grants `authorization_code`, `refresh_token` and `client_credentials`; form-encoded body. There is no RFC 8693 token exchange |
| Introspection | `POST /oauth/introspect` | Is this token still active; form-encoded, for a confidential client of the same product |
| Current user | `GET /v1/me` | User profile for authenticated user |
| Public products | `GET /v1/products` | Public product catalog |
| Entitlement check | `POST /v1/entitlements/check` | Request schema `CheckIn`; response `EntitlementOut` |
| Credit consume | `POST /v1/credits/consume` | Request schema `ConsumeIn`; response `CreditResult` |
| Credit refund | `POST /v1/credits/refund` | Request schema `RefundIn`; response `CreditResult` |
| Record usage | `POST /v1/usage` | Request schema `UsageIn` |
| User credit view | `GET /v1/users/{user_id}/credits` | Do not use to reconstruct a local authoritative balance |

The Platform OpenAPI also exposes account, notifications, support, analytics, developer, webhook, and administrative routes. Wanger AI should use only the smallest necessary subset.

## 4. Credit and usage semantics

Observed schemas in the inspected OpenAPI:

- `ConsumeIn`: `user_id` (UUID), `amount` (positive integer), `feature`, `idempotency_key`.
- `RefundIn`: `transaction_id`, `idempotency_key`, optional `amount`.
- `CheckIn`: `user_id`, `feature`, optional `quantity`.
- `UsageIn`: `user_id`, `feature`, `idempotency_key`, optional `quantity`.
- `CreditResult`: `transaction_id`, `amount`, `balance`.
- `EntitlementOut`: `allowed`, `feature`, `limit`, `period`, `plan`, `reason`, `remaining`, `resets_at`, `used`.

Rules:

1. Platform is the sole source of truth for balances and credit history.
2. Wanger AI may persist the Platform transaction ID and reconciliation metadata, not a competing balance.
3. Generate a unique idempotency key per logical consume/refund/usage operation and reuse the same key only for a retry of that exact operation.
4. Do not consume credits twice because a worker retried or a client timed out.
5. Do not refund without a known successful consume transaction.
6. Do not equate provider token cost with user credits. Pricing/conversion is a product policy owned by an explicitly approved billing design.
7. Keep technical telemetry (provider, model, input/output tokens, latency, provider cost estimate) separate from Platform billing records.
8. For credit-metered operations, billing unavailability must not silently authorize unlimited paid work. Define and test a fail-closed/degraded-mode policy; free/local features may remain available.

## 5. Error and pagination conventions

The observed OpenAPI description specifies:

- Error envelope: `{"error":{"code":"...","message":"...","request_id":"...","details":{}}}`.
- Program against `error.code`; do not parse human-readable messages.
- Lists use `limit` and `cursor`.
- Mutating credits, usage, and messages require idempotency keys.

Wanger AI should preserve the upstream request ID in its internal trace context and return its own request ID to its caller. Do not leak internal credentials or sensitive upstream details.

## 6. Webhooks and lifecycle events

The Platform documents signed webhooks and account export/deletion capabilities. However, event names, exact payloads, signature headers, retry schedule, replay guarantees, and deletion propagation semantics must be verified against the current implementation and contract before coding a consumer.

The signature and `user.deleted` were verified against the Platform code on 2026-12-31 and are recorded in the compatibility manifest. Do not invent anything beyond that. Until deletion is proven on a deployed Platform, mark cross-product account deletion propagation as an integration blocker for production use of persistent personal memory.

Any Wanger AI deletion/export workflow must be idempotent and cover:
- Memory records and embeddings.
- Uploaded documents and derived chunks.
- Conversation/agent execution records where personal data exists.
- Provider-side stored data, if any provider feature persists content.
- Backups according to a documented retention schedule.

## 7. Contract drift process

Before changing Platform integration:

1. Fetch `arazshirafkan/Wanger-platform/contracts/openapi.json` from `main`.
2. Compare its OpenAPI version, API version, blob SHA, paths, operation IDs, and referenced schemas with `contracts/wanger-platform.compatibility.yaml`.
3. Review any changed request/response schema and security requirements.
4. Update this consumer guide and compatibility manifest.
5. Add/update contract tests and mock fixtures.
6. Do not change Wanger Platform itself from this repository.
7. Record breaking changes and a migration plan before adopting them.

## 8. Not yet confirmed; do not assume

- Production Platform base URL / issuer.
- Registration of Wanger AI at a deployed Platform (planned slug: `ai`) and its credentials.
- Whether Platform supports organization/workspace claims.
- Whether credit reservation/settlement exists; only consume/refund endpoints were observed.
- Production availability, SLA, backup/restore status, and deployment configuration.

These items require source inspection or founder-authorized configuration, not guesses.
