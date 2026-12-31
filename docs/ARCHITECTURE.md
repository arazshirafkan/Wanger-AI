# Architecture of v0.1

One process, one PostgreSQL database, seven modules. Ownership towards the Platform: [boundaries](architecture/BOUNDARIES.md).

```text
cli ─ main                         builds everything
  inference      evaluation        use cases
  platform                         credits, token verification, webhooks (HTTP and mock)
  access  gateway  prompts  usage
  core                             settings, database, errors, logging, HTTP layer
```

A layer may import only from layers below it. Modules of one row do not know each other, and a module uses another only
through its `api.py`. `domain.py` files import no framework. import-linter and `tests/unit/test_architecture.py` enforce
all three rules.

| Module | Owns |
|---|---|
| `access` | Service identity and user context as two types; the decision who may call; rate limits |
| `platform` | The only code that talks to Wanger Platform; table `platform.received_events` |
| `gateway` | Provider-neutral request, answer and errors; the adapters |
| `prompts` | Versioned prompts in files, with checksums |
| `usage` | Technical record of each model call; table `usage.generation_records` |
| `inference` | The public generation API and its operation states; table `inference.operations` |
| `evaluation` | Regression cases against a model |

## A generation

1. The size limit, then both identities. Any doubt is a refusal.
2. Without a user: the model is called and usage is recorded.
3. With a user: the operation is recorded first. The same idempotency key never runs twice.
4. If a price is set: check entitlement, consume, call the model, refund if it failed ([ADR-0005](decisions/ADR-0005-credit-consumption-ownership.md)).

```text
charging ─► running ─► succeeded
   │           ├─────► failed            nothing was charged
   ▼           └─────► refund_pending ─► refunded
rejected
```

Each change names the state it expects, so a late answer and the recovery cannot both win. Recovery repeats a
consumption with its own key, which charges nothing twice, and refunds it. It never calls a model. An operation it cannot settle
stays open and is logged as an error.

## Data

| Table | Personal data | Kept |
|---|---|---|
| `inference.operations` | Platform user id, transaction ids | Until deleted by hand; `user.deleted` empties the user id |
| `usage.generation_records` | None | Until deleted by hand |
| `platform.received_events` | None | Until deleted by hand |

Prompts and answers are never stored or logged. Automatic retention is not built.
