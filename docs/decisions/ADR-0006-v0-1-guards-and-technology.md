# ADR-0006: Guards and technology of v0.1

- **Status:** Accepted for v0.1
- **Date:** 2026-12-31

## Decisions

1. **Same stack as Wanger Platform:** Python 3.13, FastAPI, Pydantic, SQLAlchemy with psycopg, Alembic, PostgreSQL 16, uv.
   One set of knowledge for two systems. Versions are pinned.
2. **No provider SDK.** Two small HTTP adapters keep dependencies and vendor types out. A paid integration may reconsider.
3. **Staging and production are refused**, and model and Platform addresses must be on this machine. A rule in code is
   stronger than one in a document. [Security limits](../SECURITY_LIMITS.md) lists what must be solved first.
4. **Text is not stored.** So a repeated idempotency key returns the state and not the answer. Storing answers needs
   ownership, retention and deletion rules first.
5. **No automatic retry and no fallback model.** A repeat can cost twice; the caller decides.
6. **Prompts are files in Git**, so that each change is reviewed. A database is needed only once users write prompts.
7. **No Redis, queue, OpenTelemetry, LangChain or LiteLLM.** Nothing measured needs them. Recovery is a command.
8. **No container image** until a deployment is approved.

## Not in v0.1

Streaming, memory, RAG, agents, tools, MCP, training, deployment.
