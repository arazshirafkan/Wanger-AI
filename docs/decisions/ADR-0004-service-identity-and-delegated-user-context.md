# ADR-0004: Service identity and delegated user context are separate

- **Status:** Accepted. Implemented in v0.1 for development and test. The interim profile must not be enabled in
  production: it does not meet the replay requirement, so the application refuses to start there.
- **Date:** 2026-12-31
- **Evidence:** `Wanger-platform@c167047`

Labels: **[T]** the Platform has it, tested on a throw-away local copy, never on a deployment · **[R]** read in the
Platform's code · **[P]** proposed, needs a Platform change · **[W]** built in Wanger AI v0.1 · **[A]** unverified assumption.

## Context

Two different questions: *which product backend is calling* and *for which person may it act*. One user token
cannot answer both.

- A product's own token or key also works at the Platform; passing it on passes on its rights. [T]
- A service token has only the audience `wanger-platform`. [T]
- There is no token exchange and no AI scope. [T] There is no sender-constrained token (DPoP, mTLS). [R]
- `ai` cannot see a user who is only a member of `bots`. [T]

## Decision

1. Two contexts, two Platform-issued tokens, two types in code. Neither can be converted into the other.

| | Service identity | Delegated user context |
|---|---|---|
| Identifies | The calling product backend | The person it acts for |
| Required | Always | Every operation that is billed or touches user data |
| Transport | `Authorization: Bearer` | `Wanger-User-Context` header |
| Alone it allows | Operations without a user, if policy allows | Nothing |

2. A user id, Telegram id or name in a body, query or plain header is never proof. The API has no such field.
3. Wanger AI issues no credential, never creates or completes a user context, and stores no product secret.
4. Only standards are used: OAuth 2.0, OpenID Connect, JWT access tokens (RFC 9068), introspection (RFC 7662), token
   exchange (RFC 8693), DPoP (RFC 9449). The second header only carries a token; it is not a new protocol.
5. Product backends call Wanger AI. Browsers do not in v0.1.

## Interim profile: candidate, Platform configuration only

One **confidential client per consumer under the product `ai`**, with only `openid` and `config:read`. The latter exists
only because the Platform issues no service token without a scope; it grants no AI right. The user signs in through the
same client with authorization code and PKCE.

It covers products with interactive sign-in. It does not cover bots.

## Security requirements

| Requirement | Rule | Status |
|---|---|---|
| Credential isolation | One client and secret per product; no shared secret. An unknown `client_id` is refused | Separate clients [T]; allowlist [W] |
| Least privilege | Consumers: `openid`, `config:read`. Wanger AI: see ADR-0005. Never `users:link` | A consumer token cannot consume credits [T]; AI-specific scope [P] |
| Issuer | Exact match with the configured issuer; keys only from its JWKS; ES256 fixed; `typ=at+jwt` | Claims present [T]; check [W] |
| Audience, user | Must contain `product:ai` | [T] claim; check [W] |
| Audience, service | Interim: `wanger-platform` **and** `product=ai` **and** no `sid` **and** known `client_id` | Weak: no audience of its own. `aud=product:ai` only is [P]; the Platform refuses such a token at its own API [T] |
| Scope | Interim user token has only `openid`, so the right to use AI comes from policy, not the token | `ai:invoke` [P] |
| Expiry | `exp` required, ten minutes today, leeway at most five seconds | [T] lifetime; check [W] |
| Revocation | Introspect both tokens before a billed operation | [W] |
| Service-to-user binding | `client_id` of both tokens must be equal | Claims match for one client [T]; check [W] |
| Replay protection | Idempotency stops a second charge, **not** a second use of a stolen token pair | Not met today. DPoP and single-use `jti` [P] |
| Rate limiting, abuse | Per service and per user; ability to disable a consumer. Alerts are open | Platform: 600 requests a minute per service, in memory [R]. Wanger AI: [W] |
| Secrets | Hosting secret store or environment; never in Git, logs, errors or images | [W] |
| Rotation | Planned change plus emergency disable | Disable the client; introspection notices at once [T] |
| Audit | Request id, `client_id`, operation and reason of a refusal. Never the token. `jti` and upstream request id are open | Partly [W] |
| Failure | Missing, invalid, unverifiable or mismatched identity is refused. No fallback to service-only | Deny by default [W] |

**Rate limiting does not solve credential compromise.** It only slows and exposes misuse. The answers are isolation,
short lifetimes, sender-constrained tokens, revocation and rotation.

## Telegram bots and background products

Until the Platform officially supports delegation, they use service identity only, for operations without a user,
without user data and without credits. Anything else is refused with `user_context_required`. No simulated delegation, no
Telegram id as proof, no paid AI. An official extension
of the Platform is needed.

`users:link` stays forbidden: Wanger AI has no need to register people.

## Unverified assumptions

- Every consumer can keep a client secret on a server. [A]
- Introspection adds acceptable latency on the chosen hosting. [A]
- The deployed Platform will behave like the local copy. It is not deployed yet. [A]

## Consequences

- The mock verifier works only in development and test and must be switched on explicitly.
- Production authentication needs separate authorisation and the replay gap closed or its risk accepted in writing.

## Rejected alternatives

| Alternative | Reason |
|---|---|
| Forward the product's own token or `wk_` key | Wanger AI could act as that product |
| Keys issued by, or product public keys registered in, Wanger AI | Second authority for product credentials |
| One user token for both questions | Merges the contexts; useless for bots |
| Bot states or signs who the user is | Self-asserted; one stolen secret reaches every user |
| Own signature or nonce scheme | Standards exist |
