---
description: Wanger AI architecture and module-boundary rules
---

# Architecture rules

- Modular monolith first. A separate process or service requires an ADR explaining the operational need.
- Keep domain types and use cases independent from transport, persistence, and vendor SDKs.
- Use explicit ports/interfaces for providers, storage, embeddings, tool execution, and Platform integration.
- Provider SDKs belong only in provider adapters. Do not leak vendor request/response types into public Wanger AI contracts.
- Keep module dependencies acyclic and documented.
- No direct cross-module database access or cross-module foreign keys.
- No empty modules, speculative abstractions, or frameworks introduced only for fashion.
- Every persisted entity needs an owner, lifecycle, retention policy, and migration strategy.
- Every external call needs a timeout, bounded retry policy, error mapping, and observability.
- Non-idempotent work must not be retried blindly.
- Any architectural exception must be documented in an ADR before implementation.
