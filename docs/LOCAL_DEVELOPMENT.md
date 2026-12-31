# Local development

Needs Python 3.13, uv 0.11 and PostgreSQL 16. Nothing else: no account, no key, no paid service.

## Database

Either `docker compose up -d`, or with a PostgreSQL of your own:

```sql
CREATE ROLE wanger_ai LOGIN PASSWORD 'wanger_ai';
CREATE DATABASE wanger_ai OWNER wanger_ai;
CREATE DATABASE wanger_ai_test OWNER wanger_ai;  -- tests empty this one
```

With Compose, create the test database once: `docker compose exec database createdb -U wanger_ai wanger_ai_test`.

## Commands

| Command | Effect |
|---|---|
| `uv run wanger-ai serve --port 8000` | API on 127.0.0.1 only |
| `uv run wanger-ai migrate` | Newest migration. The API never migrates by itself; `/ready` says so if it is needed |
| `uv run wanger-ai check-migrations` | Fails if models and migrations disagree |
| `uv run wanger-ai recover` | Settles user operations that a crash or outage left open. Run it every few minutes |
| `uv run wanger-ai evaluate summarize-basic` | Regression cases; exit code 1 below `--min-pass-rate` |
| `uv run wanger-ai openapi contracts/openapi.json` | Writes the public contract |

## Configuration

Environment variables only, validated at the start. An error names the variable and never its value.

| Variable | Default | Meaning |
|---|---|---|
| `WAI_ENVIRONMENT` | required | `development` or `test`. `staging` and `production` are refused |
| `WAI_DATABASE_URL` | required | PostgreSQL URL |
| `WAI_LOG_LEVEL` | `INFO` | |
| `WAI_REQUEST_MAX_BYTES` | `262144` | Larger bodies get 413 |
| `WAI_PROVIDERS` | `["mock"]` | JSON list of `mock`, `openai_compatible`, `anthropic` |
| `WAI_DEFAULT_MODEL` | `mock/text-1` | `<provider>/<model>` |
| `WAI_PROVIDER_TIMEOUT_SECONDS`, `WAI_PROVIDER_MAX_CONCURRENCY` | `30`, `8` | |
| `WAI_OPENAI_COMPATIBLE_BASE_URL`, `_MODELS`, `_API_KEY` | – | Loopback address, JSON list, optional key |
| `WAI_ANTHROPIC_BASE_URL`, `_MODELS`, `_API_KEY` | – | Same |
| `WAI_PLATFORM_MODE` | `disabled` | `disabled` refuses every call, `mock` uses fixtures, `http` a local Platform |
| `WAI_PLATFORM_URL`, `_ISSUER`, `_CLIENT_ID`, `_CLIENT_SECRET`, `_API_KEY`, `_WEBHOOK_SECRET` | – | All required for `http` |
| `WAI_CONSUMERS` | `{}` | JSON object: OAuth client id to product name. Others are refused |
| `WAI_PLATFORM_TIMEOUT_SECONDS` | `5` | For each whole request |
| `WAI_GENERATION_FEATURE` | `ai.generation` | Platform feature that is checked and charged |
| `WAI_GENERATION_CREDITS` | `0` | Credits per user generation. 0: not billed. The founder sets prices |
| `WAI_SERVICE_REQUESTS_PER_MINUTE`, `WAI_USER_REQUESTS_PER_MINUTE` | `600`, `60` | Per process |

## Migrations

Change a `models.py`, then write a new file in `src/wanger_ai/migrations/versions/`. Never edit one that was shared.
`check-migrations` compares both. Each module has its own schema and no foreign key into another.

## Checks

The same as in CI:

```bash
uv sync --locked
uv run ruff format --check && uv run ruff check
uv run mypy
uv run lint-imports
uv run pytest --cov
uv run wanger-ai check-migrations
uv run pip-audit --skip-editable
```

Tests use `WAI_TEST_DATABASE_URL` (default: `wanger_ai_test` on 127.0.0.1:5432) and **empty it**. A connection to
another machine fails the test. `tests/security` uses mock identities: it proves our rules, not production security.
