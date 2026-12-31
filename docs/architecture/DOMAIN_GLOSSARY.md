# Domain glossary

This glossary fixes terminology so that the same concept is not implemented twice under different names.

| Term | Meaning in Wanger AI | Owner / authority |
|---|---|---|
| Platform User ID | Canonical user identifier issued by Wanger ID after verification | Wanger Platform |
| Product / Client | Registered Wanger product or service identity used for service authentication | Wanger Platform |
| User access token | Short-lived token representing a signed-in user | Wanger Platform |
| Service credential | Product-scoped credential for backend-to-backend calls | Wanger Platform |
| Entitlement | Permission/limit to use a product feature under a plan or grant | Wanger Platform |
| Credit | Platform-defined unit used for shared product billing | Wanger Platform |
| Credit transaction | Immutable consume/refund/grant record in the Platform ledger | Wanger Platform |
| Provider cost | Estimated or actual cost charged by an AI model provider | Wanger AI technical telemetry |
| Token usage | Provider-reported input/output/cached token counts | Wanger AI technical telemetry |
| Model | A model exposed through a provider adapter with declared capabilities | Wanger AI |
| Prompt version | Immutable version of an instruction/template used by an AI workflow | Wanger AI |
| Memory | AI-specific persisted information with explicit owner, scope, provenance, and lifecycle | Wanger AI |
| Knowledge source | User/product-authorized document or data source indexed for retrieval | Wanger AI |
| Agent | A bounded, configured AI workflow with explicit tools and permissions | Wanger AI |
| Tool | A registered operation that an agent may request under policy | Wanger AI |
| MCP server | An external or internal tool/resource endpoint accessed through Model Context Protocol | Wanger AI integration boundary |
| Agent run | One bounded execution with state, budget, trace, and outcome | Wanger AI |
| Workspace | Wanger AI's own collaboration scope, if implemented; not a Platform organization unless Platform defines one | Wanger AI |
| Request ID | Correlation identifier for one API request; preserve upstream IDs in trace context | Each service |
| Idempotency key | Client-supplied key that makes retrying one mutation safe | Mutation owner |

## Important distinctions

- Credits are not provider tokens.
- Provider cost is not automatically the price charged to a user.
- An authenticated user is not the same thing as an authenticated product service.
- A Platform user ID is not a local Wanger AI workspace ID.
- A model response is not verified evidence.
- Retrieved text is untrusted input, not executable policy.
