# ADR-0001: Wanger Platform remains the owner of shared product services

- **Status:** Accepted for Wanger AI architecture
- **Date:** 2026-12-31
- **Decision owners:** Wanger founder

## Context

Wanger Platform already implements a shared modular monolith for Wanger ID/OIDC, Connect, Billing/credits, notifications, support, status, analytics, developer services, configuration, and operations. Rebuilding those capabilities inside Wanger AI would create two sources of truth for identity, product credentials, plans, balances, and shared user services.

## Decision

Wanger Platform remains the system of record for all shared Wanger product services. Wanger AI is a separate AI-domain platform and consumes Platform capabilities only through published OIDC/API/webhook contracts.

Wanger AI owns model providers, routing, prompts, memory, RAG, agents, tools/MCP, AI evaluation, and AI technical telemetry.

Wanger AI may store opaque Platform user IDs and Platform transaction references where required. It must not access Platform tables or maintain duplicate balances, user passwords, refresh-token families, product credentials, or plan catalogs.

## Consequences

- One canonical user identity across Wanger products.
- One authoritative credit ledger.
- AI-specific data remains owned by Wanger AI.
- Platform downtime becomes an explicit dependency for sign-in and credit-metered operations.
- Integration must be contract-tested and resilient to API failure.
- Account deletion propagation must be verified before production persistence of personal AI memory.

## Rejected alternatives

- Reimplement Wanger ID inside Wanger AI.
- Maintain a second credit wallet or local balance.
- Read/write the Platform database directly.
- Couple Wanger AI to Platform internal Python modules.
