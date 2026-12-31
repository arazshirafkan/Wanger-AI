# Contract change checklist

Use this checklist whenever Wanger AI or Wanger Platform changes an API or integration contract.

## Before changing a contract

- [ ] Identify the owning repository and domain owner.
- [ ] Confirm that the proposed field/operation is not already present under another name.
- [ ] Read the current published OpenAPI contract from the owning repository's default branch.
- [ ] Identify consumers and affected SDKs.
- [ ] Classify the change as additive, behavior-changing, or breaking.
- [ ] Record the compatibility and migration strategy.
- [ ] Define authentication, authorization, tenant scope, idempotency, pagination, errors, and rate-limit behavior.
- [ ] Define data ownership, retention, deletion, and audit requirements where applicable.

## Wanger Platform changes

- [ ] Platform remains the owner of identity, OIDC, product credentials, plans, entitlements, credits, and shared services.
- [ ] Do not add AI-domain logic to Platform merely because Wanger AI consumes it.
- [ ] Do not add a Platform endpoint for a capability that belongs inside Wanger AI.
- [ ] Update Platform's OpenAPI and compatibility tests in the Platform repository through its own approved workflow.
- [ ] Update Wanger AI's compatibility manifest and consumer tests only after the Platform contract is published.
- [ ] Never modify the Platform repository from a Wanger AI task without separate authorization.

## Wanger AI changes

- [ ] Keep AI-specific schemas and endpoints in Wanger AI.
- [ ] Do not expose Platform internal identifiers or implementation details beyond the documented contract.
- [ ] Version public API changes.
- [ ] Generate or validate SDK types from the Wanger AI OpenAPI source; do not hand-maintain duplicate schemas.
- [ ] Add contract tests for success, authorization failure, validation failure, timeout, upstream failure, and idempotent retry.
- [ ] Update examples and migration notes.

## Compatibility policy

- Additive optional fields and new endpoints may remain within a compatible API version.
- Removing fields, changing meaning, tightening validation, or changing authorization semantics may be breaking even if the JSON schema appears similar.
- Breaking changes require a new major API version and a documented migration window.
- Never update a pinned baseline silently.
