# Wanger ecosystem ownership and boundaries

**Status:** Initial architecture baseline, derived from the inspected Wanger Platform repository on 2026-12-31. Revalidate before implementation.

## 1. System map

```text
Wanger Products
      |
      | user identity / product service auth / shared account services
      v
Wanger Platform  <---- authoritative shared-services system
      |
      | Platform contract only (OIDC + documented HTTPS API + approved events)
      v
Wanger AI  <------- AI-specific infrastructure system
      |
      +-- Model Gateway and provider adapters
      +-- Prompt registry and versioning
      +-- Memory and knowledge stores
      +-- RAG and retrieval evaluation
      +-- Agent runtime and execution state
      +-- Tool registry and MCP integration
      +-- AI evaluation / benchmarks
      +-- AI technical telemetry
      |
      v
Wanger product SDKs / APIs
```

## 2. Ownership matrix

| Capability | System of record | Wanger AI responsibility |
|---|---|---|
| User account and canonical user ID | Wanger Platform / Wanger ID | Consume verified identity; no local password/account system |
| Interactive sign-in and OIDC | Wanger Platform | OIDC client / token verifier integration |
| Product registration and product credentials | Wanger Platform / Connect | Use credentials issued for Wanger AI |
| Shared plans and entitlements | Wanger Platform / Billing | Check entitlement; do not own plan catalog |
| Credits and credit ledger | Wanger Platform / Billing | Request consume/refund; retain transaction reference only |
| Shared notifications and support | Wanger Platform | Integrate when needed; no competing shared inbox |
| Model provider credentials and adapters | Wanger AI | Own secure provider configuration and adapters |
| Model routing and capability metadata | Wanger AI | Own |
| Prompt templates and versions | Wanger AI | Own |
| AI conversation execution context | Wanger AI | Own with explicit user/product/workspace scope |
| Long-term AI memory and knowledge | Wanger AI | Own with provenance, retention, export, deletion |
| Agent definitions and runs | Wanger AI | Own |
| AI tools and MCP connectors | Wanger AI | Own registry, policy, execution boundary |
| AI quality datasets and evaluation runs | Wanger AI | Own |
| Technical token/latency/provider-cost telemetry | Wanger AI | Own; separate from user credit balance |
| Public product catalog and ecosystem analytics | Wanger Platform | Consume only where useful |

## 3. Identity and tenant model

- Platform's user UUID is the canonical external user identifier.
- Store Platform IDs as opaque external identifiers; do not create foreign keys into Platform tables.
- Wanger AI may create its own AI workspaces/projects and membership model only where required by AI-domain collaboration. Such IDs are local to Wanger AI and must not be represented as Platform organizations unless the Platform contract explicitly adds that concept.
- Every memory, document, conversation, agent run, tool credential, and evaluation artifact must have an explicit ownership/scope model.
- A product integration must identify both the registered calling product and the verified user context where applicable.
- Never trust a client-provided user identifier as proof of identity. A Telegram id is such an identifier.
- Background services and bots act for themselves. They must not impersonate a user.
- A valid token says who somebody is. Whether they may do something is a separate decision.

## 4. Data separation

Wanger Platform stores shared account and product-service data. Wanger AI stores AI-domain content and operational state.

Wanger AI must not copy:
- Platform user profile records beyond the minimum cached claims required.
- Password hashes, refresh-token families, OIDC signing keys, or Platform API key hashes.
- Plans, balances, credit lots, or the authoritative credit ledger.
- Platform support tickets, notification inbox, or shared product registry.

Wanger AI may store:
- Provider/model configuration references (not exposed secrets).
- AI request metadata and technical usage.
- Prompt versions.
- User-owned memory and source documents.
- Agent definitions, runs, and tool execution audit records.
- Retrieval indexes and evaluation datasets.

All AI-domain user data needs a deletion/export/retention policy before production use.

## 5. Dependency direction

Allowed:
- Wanger AI -> Wanger Platform public OIDC discovery/JWKS and published API contracts.
- Wanger products -> Wanger AI public API/SDK for AI capabilities.
- Wanger AI internal modules -> documented public interfaces of other AI modules.

Forbidden:
- Wanger AI -> Platform database.
- Wanger Platform -> Wanger AI private database.
- Wanger AI copying Platform implementation code or business rules.
- Product code bypassing Wanger AI to read its internal database.
- Circular runtime dependencies between Platform and AI.

## 6. Integration lifecycle

1. Register Wanger AI as a product/client in Platform through the authorized owner workflow.
2. Obtain a product-specific service credential and only the scopes actually supported by Platform.
3. Configure Platform issuer/base URL through environment configuration.
4. Verify OIDC discovery, JWKS, issuer, audience, algorithm, expiry, and required claims.
5. Generate contract tests from the pinned Platform OpenAPI baseline.
6. Integrate entitlement/credit operations through the published API.
7. Add contract-drift checks before upgrading the baseline.
8. Add account deletion/export event handling only after event payloads and delivery guarantees are verified.
9. Test Platform unavailability and idempotent recovery before production use.

## 7. Explicit non-goals for the first release

- Rebuilding Wanger ID.
- Rebuilding billing, payment processing, subscriptions, plans, or credits.
- Building a general Wanger-wide notification/support/status platform.
- Microservices, Kubernetes, Kafka, or a multi-database architecture without measured need.
- Training a frontier-scale foundation model from scratch.
- Unrestricted autonomous agents or arbitrary code execution.
