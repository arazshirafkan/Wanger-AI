# Wanger AI

**Independent AI infrastructure for the Wanger ecosystem.**

Wanger AI is being designed as a provider-agnostic, secure, modular AI platform. Its scope includes model routing, prompts, memory, RAG, agents, tools/MCP, evaluation, and AI technical telemetry.

It is deliberately separate from [Wanger Platform](https://github.com/arazshirafkan/Wanger-platform), which remains the system of record for Wanger ID/OIDC, canonical user identity, product registration and credentials, plans, entitlements, credits, and shared product services.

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

This repository currently contains architecture, Claude Code rules, ownership boundaries, and an initial Platform API compatibility baseline. It does **not** yet contain an implemented AI runtime or production integration.

The Platform compatibility baseline was inspected from `arazshirafkan/Wanger-platform/contracts/openapi.json` on 2026-12-31. Always re-fetch the authoritative contract before implementing an integration.
