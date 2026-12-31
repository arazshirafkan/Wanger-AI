# Completion report of v0.1

Date: 2026-12-31. Scope: the foundation of [ADR-0006](decisions/ADR-0006-v0-1-guards-and-technology.md).

| Check | Result |
|---|---|
| `uv run pytest --cov` | 259 passed, 0 failed, 0 skipped; coverage 98 % |
| `ruff format --check`, `ruff check`, `mypy` (strict), `lint-imports` | Clean |
| `wanger-ai check-migrations`; down and up again in the tests | No difference |
| `pip-audit --skip-editable` | No known vulnerability |
| The CI commands in a fresh clone, except `pip-audit` | Passed |
| One run against a real Wanger Platform process on the same machine | Passed: identities, entitlement, consume, refund, block, revocation, deletion event, outage. The test is not in this repository, because it needs the Platform's code |
| Twelve deliberate faults in security and credit code | Eleven found at once; the missing test was added and finds the twelfth |

## Not executed

- GitHub Actions: the branch was not pushed.
- `compose.yaml`: no Docker was available. The tests used an installed PostgreSQL 16.
- A real model server or cloud model, load tests and an independent security review.
- Anything on a deployed Platform; there is none.
