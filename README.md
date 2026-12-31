# Wanger AI

**Independent AI infrastructure for the Wanger ecosystem.**

Wanger AI is being designed as a provider-agnostic, secure, modular AI platform. Version 0.1 has the model gateway, versioned prompts, access rules, technical usage records, the Platform adapter and evaluation. Memory, RAG, agents and tools/MCP are planned and not built.

It is deliberately separate from [Wanger Platform](https://github.com/arazshirafkan/Wanger-platform), which remains the system of record for Wanger ID/OIDC, canonical user identity, product registration and credentials, plans, entitlements, credits, and shared product services.

## Try it

With Python 3.13, [uv](https://docs.astral.sh/uv/) and a local PostgreSQL 16, see [local development](docs/LOCAL_DEVELOPMENT.md):

```bash
uv sync --locked
export WAI_ENVIRONMENT=development WAI_PLATFORM_MODE=mock
export WAI_DATABASE_URL=postgresql://wanger_ai:wanger_ai@127.0.0.1:5432/wanger_ai
uv run wanger-ai migrate
uv run wanger-ai serve
curl -s 127.0.0.1:8000/api/v1/generations -H 'Authorization: Bearer mock-service-a' \
  -H 'Content-Type: application/json' -d '{"messages":[{"role":"user","content":"Hello"}]}'
```

The answer comes from a mock model with a mock identity. No account, key or internet connection is used.

## Guides

[Architecture](docs/ARCHITECTURE.md) · [Local development, configuration, database, tests](docs/LOCAL_DEVELOPMENT.md) ·
[API](docs/API.md) · [Providers and prompts](docs/PROVIDERS_AND_PROMPTS.md) · [Security limits](docs/SECURITY_LIMITS.md)

## Start here

1. [Claude Code project instructions](CLAUDE.md)
2. [System boundaries](docs/architecture/BOUNDARIES.md)
3. [Wanger Platform integration contract](docs/contracts/WANGER_PLATFORM_INTEGRATION.md)
4. [Platform compatibility baseline](contracts/wanger-platform.compatibility.yaml)
5. [Integration map](docs/INTEGRATION_MAP.md)
6. [Development workflow](docs/DEVELOPMENT_WORKFLOW.md)
7. [Architecture decisions](docs/decisions/)

## Core rules

- Modular monolith first; no premature microservices.
- Platform owns identity, shared accounts, product credentials, plans, entitlements, and the authoritative credit ledger.
- Wanger AI owns AI-specific execution and data only.
- No direct database access across repositories.
- No secrets or real user data in Git.
- No paid infrastructure, production deployment, DNS changes, external resource creation, releases, or irreversible Git operations without written founder approval.
- No Iranian AI services.

## Current status

Version 0.1 is a foundation for development and test. It **refuses to start** as staging or production, and it cannot be configured to call a cloud model. The reasons are in [security limits](docs/SECURITY_LIMITS.md).

The Platform compatibility baseline was inspected from `arazshirafkan/Wanger-platform/contracts/openapi.json` on 2026-12-31. Always re-fetch the authoritative contract before implementing an integration.
