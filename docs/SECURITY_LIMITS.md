# Security limits of v0.1

No independent security review has taken place. This version is for development and test.

## What is enforced

- Without a verified service identity nothing under `/api/v1` answers. If identity or billing cannot be checked, the call
  is refused.
- Service and user are two tokens and two types. Both must belong to the same client, and the Platform is asked for each
  request whether they are still active.
- Only a verified user can be charged, once per idempotency key.
- Prompts, answers, tokens and keys are not logged or stored. Errors never repeat input.
- Model and Platform addresses must be on this machine. Redirects and proxies are off.

## Why staging and production are refused

| Gap | Needed |
|---|---|
| A stolen pair of tokens can be used until it expires, about ten minutes | Sender-constrained tokens at the Platform, or the founder's written acceptance |
| Bots cannot prove a user | Delegation at the Platform. Until then: no user operations and no credits for them |
| Tried only with a local copy of the Platform | A deployed Platform, registration of the product `ai`, its own credentials |
| No spending limit for providers, and a lost usage record is only logged | Both before the first paid call |
| Rate limits count per process and restart with it | A shared limit before a second process |
| No retention job, backups or alerts | An operations plan |

The guards are in `core/config.py`. Removing one needs an ADR and the founder's approval.

## Known smaller limits

- Whoever holds a product's secret and a user's token can act for that user. The product must protect both.
- Text inside a prompt can influence a model. The application gives a model no tools and no rights, so the effect is
  limited to its answer.
- An operation whose consumption the Platform refuses to confirm, for example of a blocked person, stays open and needs
  a person to look at it.
