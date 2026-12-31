# API

The contract is [`contracts/openapi.json`](../contracts/openapi.json). Product backends call it; browsers do not.

| Route | Purpose |
|---|---|
| `GET /health` | The process runs |
| `GET /ready` | The database is reachable and at the expected migration; otherwise 503 |
| `GET /api/v1/models` | Models that are really configured. `mock: true` marks the mock |
| `POST /api/v1/generations` | One answer, not streamed |
| `GET /api/v1/generations/{id}` | State of a user's operation, for that user and service only |
| `POST /api/v1/platform/events` | Signed Platform events; exists only with a webhook secret |

## Headers

| Header | Meaning |
|---|---|
| `Authorization: Bearer <service token>` | Always. Which product is calling |
| `Wanger-User-Context: <user access token>` | For whom. Needed for billed operations. A bad one is refused, never ignored |
| `Idempotency-Key` | Required with a user context: 8 to 120 printable ASCII characters. **Without a user context it has no effect** |
| `X-Correlation-ID` | Optional, 8 to 64 of `A-Za-z0-9._-`. Returned and logged. `X-Request-ID` is always ours |

No field names a person. A user id or Telegram id in the body is refused.

## Generation

```json
{"prompt": {"id": "summarize", "version": 2, "variables": {"text": "…", "sentences": "2"}}}
```

or `{"messages": [{"role": "user", "content": "…"}]}`; optional `model` and `max_output_tokens`. `usage` is null if the
provider reported none. Text is not stored: a repeated key returns 409 with the state, not the text.

## Errors

`{"error": {"code", "message", "request_id", "details"}}`. Program against `code`.

| Status | Codes |
|---|---|
| 400 | `idempotency_key_required` |
| 401 | `unauthenticated`, `invalid_signature` |
| 402, 403 | `insufficient_credits`; `not_entitled`, `user_context_required` |
| 404 | `not_found`, `unknown_model`, `unknown_prompt` |
| 409 | `operation_exists`, `idempotency_key_reused`, `operation_expired` |
| 413, 422 | `request_too_large`; `validation_failed`, `wrong_variables`, `provider_rejected`, `provider_refused` |
| 429 | `rate_limited` |
| 502 to 504 | `provider_*` with `details.retryable`; `identity_unavailable`, `billing_unavailable` |

Wanger AI never repeats a model call by itself. For a new attempt, the caller sends a new idempotency key.
