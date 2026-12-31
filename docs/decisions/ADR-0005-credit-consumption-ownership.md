# ADR-0005: Wanger AI orchestrates AI credit consumption, the Platform owns it

- **Status:** Accepted. Implemented in v0.1 for development and test. Real consumption needs separate authorisation. No
  price is set: the default is 0, which means not billed.
- **Date:** 2026-12-31 · **Extends:** ADR-0003 · Labels as in ADR-0004.

## Context

ADR-0003 lets Wanger AI consume credits and the integration map lets products do so. Together they could charge a person
twice. The Platform has consume and refund, but no reservation. [T]

## Ownership

| Platform, sole authority | Wanger AI |
|---|---|
| Balance, ledger, history | None of these, not even a cached balance; the `balance` in answers is discarded |
| Whether a consumption or refund happens | Requests it and records the answer |
| Plans and entitlements | Asks |
| – | Operation state, technical usage, provider cost |

## Decision

1. For one AI operation **only Wanger AI** requests consumption or refund. The product does not charge for it again.
2. Charging needs both verified contexts of ADR-0004. Service identity alone can never charge a person.
3. Order: record the operation, check entitlement, consume, call the model, record usage, refund if needed.
4. Keys derive from the operation: `ai:<operation>:consume`, `ai:<operation>:refund`. A retry reuses the key. The
   Platform returns the same transaction for a repeated consume. [T]
5. Each operation keeps a reference record: operation id, request id, `client_id`, `sub`, feature, requested amount,
   transaction ids, state. The keys follow from the operation id. It is for tracing and reconciliation and never decides what a user
   may spend.
6. After a crash `wanger-ai recover` repeats consume or refund, never the model call. The Platform checks membership
   before it looks at the key, so a refusal other than `insufficient_credits` does not prove that nothing was charged;
   such an operation stays open.
7. If identity, entitlement or consumption cannot be confirmed, no paid model call is made.
8. A provider spending cap is a technical safety limit, not a balance or plan. It is not built yet; paid providers are
   impossible to configure until it is.

## Security requirements

| Requirement | Rule | Status |
|---|---|---|
| Least privilege | Runtime key: `entitlements:read`, `credits:consume`. Separate key for webhooks. `users:read` and `usage:write` only when a feature needs them. Never `users:link` | Scopes exist [R]; no key exists |
| Isolation | The key belongs to `ai`; no product receives it. Another product cannot refund an AI transaction | [T] |
| Storage, rotation | Secret store; API keys can overlap during rotation, unlike client secrets | [R] |
| Compromise | A stolen key can spend the credits of every member of `ai`. Revoke at once, then reconcile by transaction id | Response plan open |
| Replay | A repeated request with the same key charges once. A stolen credential with new keys is **not** stopped | [T] for repetition |
| Abuse detection | Platform alert on unusual credit use; limits per user and operation in Wanger AI | Alert [R]; request limits [W] |
| Audit | Operation, request and transaction ids joined; no token, key or prompt | [W] |
| Failure | Fail closed | [W] |

Rate limits and alerts reduce damage. They do not make a stolen key safe.

## Proposed policy, awaiting the founder

- A fixed number of credits per operation type, set by the founder, not derived from tokens.
- Provider failure before useful output: full refund. Cancelled by the caller after output started: no refund.
- No "charge the maximum, refund the rest": a refund can extend credit expiry. [R]

## Unverified assumptions

- Costs reported through `PUT /v1/costs` are enough for the Platform's cost alert in real use. [A]
- Fixed prices cover provider cost. No price has been measured. [A]

## Consequences

- Products do not charge for AI operations. `docs/INTEGRATION_MAP.md` says so.

## Rejected alternatives

- Products charge and Wanger AI trusts them: missing or double charges go unnoticed.
- A local wallet or cached balance: second source of truth.
- Charging after the model call: paid work without cover.
