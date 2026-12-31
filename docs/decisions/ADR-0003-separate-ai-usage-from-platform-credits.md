# ADR-0003: Separate AI technical usage from Platform credits

- **Status:** Accepted
- **Date:** 2026-12-31

## Context

Wanger AI needs detailed telemetry for model/provider selection, input/output tokens, latency, failures, retries, and provider cost. Wanger Platform already owns shared user credits, plans, entitlements, and the authoritative credit ledger.

These are related but different domains. Duplicating Platform balances inside Wanger AI would create reconciliation bugs and conflicting sources of truth.

## Decision

Wanger AI records technical AI usage and provider-cost metadata. Wanger Platform remains the sole authority for user-facing credits, plans, entitlements, and credit transactions.

Where a Wanger AI operation is credit-metered, Wanger AI checks the relevant Platform entitlement and uses the documented Platform consume/refund operations with idempotency. It stores the Platform transaction reference for reconciliation, not a local balance.

The mapping from AI workload/provider cost to user credits is a separate pricing policy. It must be explicitly defined and approved; it must not be inferred from token counts.

## Consequences

- AI observability can evolve without changing the Platform credit ledger.
- Platform remains the single source of truth for balances.
- Wanger AI must handle Platform timeouts and retry semantics carefully.
- Provider cost and customer billing can differ and must be reported separately.
