---
description: Rules for integrating Wanger AI with Wanger Platform
---

# Wanger Platform integration contract

Read `docs/contracts/WANGER_PLATFORM_INTEGRATION.md` and `contracts/wanger-platform.compatibility.yaml` first.

## Ownership

Wanger Platform owns Wanger ID, canonical user IDs, OIDC, product/client registration, service credentials, plans, entitlements, limits, credits, the append-only credit ledger, and shared product services.

Wanger AI owns only AI-domain data and behavior: model adapters, prompts, memory, RAG, agents, tools, MCP, evaluation, and AI execution telemetry.

Never duplicate Platform-owned tables, endpoints, identity flows, plan catalogs, credit balances, or shared-service modules.

## Identity

- User sign-in is delegated to Platform OIDC.
- Use authorization code with PKCE for interactive user sign-in.
- Use service credentials issued for the registered Wanger AI product for backend-to-backend calls.
- Never confuse a user access token with a product API key or client-credentials token.
- Resolve issuer, authorization endpoint, token endpoint, JWKS URI, supported algorithms, and claims from the Platform's published discovery document and verified implementation.
- The inspected Platform design uses ES256, ten-minute access tokens, and refresh-token rotation. Do not hardcode claim names or assume a token format beyond verified contract details.
- The Platform user UUID is the canonical external subject identifier. Store it as an opaque external ID; do not create a database foreign key into Platform's database.
- Do not link identities by an unverified email address.

## Credits and entitlements

- Platform is the only authority for balances, plans, entitlements, and credit transactions.
- Check entitlement before gated work using the documented Platform API.
- Consume/refund credits using the documented Platform APIs and idempotency keys.
- Persist the Platform transaction identifier for reconciliation, not a second balance.
- If the Platform billing API is unavailable, do not invent a balance or silently allow unbounded paid AI work. Apply an explicit fail-closed policy for credit-metered operations while preserving independently available free/local features.
- Keep technical model usage (provider, model, tokens, latency, estimated provider cost) separate from Platform credits. Never equate provider cost with user credits unless an explicit pricing policy says so.

## API compatibility

- The current inspected Platform OpenAPI baseline is 3.1.0 / API 0.1.0; see the YAML compatibility manifest for its blob SHA.
- The Platform's error envelope is `error.code`, `error.message`, `error.request_id`, and optional `error.details`. Program against `code`, not human-readable message text.
- Lists use `limit` and `cursor`.
- Mutating credit, usage, and message operations require idempotency keys.
- The documented credit/entitlement endpoints include `POST /v1/credits/consume`, `POST /v1/credits/refund`, `POST /v1/entitlements/check`, and `POST /v1/usage`. Verify schemas against the live OpenAPI before use.
- Do not invent OAuth scopes, webhook event names, event delivery guarantees, or request claims.
- Never access Platform database tables directly.
- No production URL is hardcoded; use explicit environment configuration.

## Failure handling

- Set connect/read/overall timeouts.
- Propagate correlation/request IDs safely.
- Retry only when the operation is idempotent and the retry policy allows it.
- Treat Platform downtime according to the documented degraded-mode policy.
- Do not make notifications, analytics, or support outages block core AI execution unless the feature explicitly depends on them.
