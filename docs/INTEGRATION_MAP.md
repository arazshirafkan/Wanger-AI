# Wanger ecosystem integration map

This map prevents Wanger AI from absorbing capabilities already owned elsewhere.

| Consumer / system | Integrates with Wanger AI for | Continues to use Wanger Platform for |
|---|---|---|
| Wanger Architect | AI architecture assistance, retrieval, agent workflows, AI evaluation | Wanger ID, product credentials, plans, entitlements, credits, shared support/notifications |
| Wanger Academy Engine | AI-assisted educational content workflows, model routing, RAG, evaluation | Shared identity where adopted, product credentials, plans/credits if enabled |
| Wanger Developer Platform | AI infrastructure APIs and SDKs | Shared developer account/product registration and billing services |
| Other Wanger products | Only AI capabilities they explicitly integrate | Their existing product data and Platform-owned shared services |

## Integration principles

- Products call Wanger AI through its public API/SDK; they do not access its internal database.
- Wanger AI calls Wanger Platform through its public contracts; it does not access Platform's database.
- Product-specific business data stays in the product that owns it.
- AI memory is opt-in and scoped; it is not a hidden copy of product databases.
- For an AI operation only Wanger AI asks the Platform to consume or refund credits; the product does not charge for it again (ADR-0005).
- Platform identity does not imply that Wanger AI automatically receives every product's data.
- Sensitive products must not send sensitive domain data to AI unless a separate explicit product/legal/security decision authorizes it.
- Offline-capable products must preserve their documented offline behavior; Wanger AI availability must not become an accidental hard dependency for unrelated features.

## Initial integration order (proposal, not authorization)

1. Build and test Wanger AI locally with mock providers.
2. Define its own public API and SDK contracts.
3. Register Wanger AI in Platform through the owner-approved workflow.
4. Add Platform OIDC/service-auth adapter using verified contract details.
5. Add entitlement and credit calls with idempotency and failure tests.
6. Pilot one non-sensitive Wanger product before broader rollout.

No product integration or Platform repository change is authorized by this document.
