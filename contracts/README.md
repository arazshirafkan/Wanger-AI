# Contracts directory

This directory contains Wanger AI's contract metadata and compatibility tooling inputs.

- `wanger-platform.compatibility.yaml` records the inspected baseline and the Platform-owned operations Wanger AI may consume.
- The authoritative Platform API schema remains in the separate `arazshirafkan/Wanger-platform` repository at `contracts/openapi.json`.
- Do not copy the entire Platform OpenAPI document here. That would create a stale second source of truth.
- Wanger AI's own public API schema, when implemented, belongs here and must be generated from or validated against the Wanger AI API implementation.
- Contract changes must follow [the contract change checklist](../docs/contracts/CONTRACT_CHANGE_CHECKLIST.md).
