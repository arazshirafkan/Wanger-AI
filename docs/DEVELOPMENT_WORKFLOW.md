# Development workflow

## Repository rules

- GitHub is the source of truth.
- Keep `main` stable.
- Use focused branches and reviewable pull requests.
- Do not force-push, rewrite shared history, or merge without founder approval.
- Do not modify other Wanger repositories from this project.

## Before implementation

1. Read `CLAUDE.md` and relevant `.claude/rules/`.
2. Read the applicable ADR and contract.
3. Inspect the actual repository state and current tests.
4. Search for existing functionality before adding a new abstraction.
5. Check whether the capability belongs to Wanger Platform or Wanger AI.
6. Write a concise plan for any non-trivial change.

## During implementation

- Make small changes with tests.
- Prefer local mocks and deterministic fixtures.
- Keep external network calls out of unit tests.
- Pin and audit dependencies.
- Update docs and ADRs when architecture changes.
- Never commit secrets or real user data.

## Before completion

Run the checks relevant to the change and report exact commands/results. At minimum, once the application exists, the project should provide documented commands for formatting, linting, type checking, unit tests, integration tests, and contract tests.

## Approval-required operations

Written founder approval is required before paid services, cloud resource creation, subscriptions, production deployments, DNS changes, production database/backup mutations, publishing, releases, force pushes, merges, or changes to another Wanger repository.
