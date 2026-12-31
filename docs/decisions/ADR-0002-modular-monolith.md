# ADR-0002: Start Wanger AI as a modular monolith

- **Status:** Accepted for initial implementation
- **Date:** 2026-12-31

## Context

Wanger AI is an early-stage platform with a small development team and no verified production traffic. Premature microservices would add deployment, networking, observability, security, and cost burdens before the domain boundaries are proven.

## Decision

Start with one deployable application and clearly separated internal modules. Keep ports/adapters around external providers and Wanger Platform integration. Extract a module into a separate service only when measured scaling, security isolation, reliability, or independent release requirements justify it.

## Initial logical modules

- core and configuration
- model gateway
- prompt management
- memory and retrieval
- RAG ingestion and retrieval
- agent runtime
- tool registry and MCP
- evaluation
- security and authorization adapters
- observability and technical usage

These are logical boundaries, not a mandate to create empty packages immediately.

## Consequences

- One local development environment.
- Easier end-to-end testing and low operational cost.
- Internal module boundaries must be enforced through tests and code review.
- External provider integrations remain replaceable.
- Distributed infrastructure is deferred until evidence requires it.

## Rejected alternatives

- Microservices for every capability from day one.
- Kubernetes, Kafka, or a second database without a demonstrated requirement.
