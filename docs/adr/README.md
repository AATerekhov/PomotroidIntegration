# Architecture Decision Records

This directory records consequential architectural choices for
PomotroidIntegration. An ADR explains why a choice was made and which
constraints follow from it. `docs/ARD.md` is the canonical architecture
reference; `spec/` defines agreed delivery scope; neither replaces the decision
history kept here.

## Decision and implementation states

Each ADR has two independent fields:

- `Status` describes the decision lifecycle: `Proposed`, `Accepted`,
  `Deprecated`, or `Superseded`.
- `Implementation` describes repository reality: `Planned`, `Partially
  implemented`, or `Implemented`.

An Accepted ADR is binding even when its implementation remains Planned.
Conversely, a Proposed ADR may document serious design work without authorizing
implementation. Approval of a specification does not silently accept or
supersede an ADR.

## Process

1. Copy `template.md` to the next zero-padded number and a short kebab-case
   title, for example `0009-authenticate-agent-requests.md`.
2. Record the context, one explicit decision, its consequences, considered
   alternatives, verification expectations, and related documents.
3. Keep the status `Proposed` until the decision is agreed.
4. Change it to `Accepted` when agreed; update the index below in the same
   change.
5. After acceptance, do not rewrite the decision or its historical rationale.
   Correct typos and update implementation state or links when needed. Replace
   a changed decision with a new ADR and cross-link both records.

Create an ADR for changes to component ownership, cross-process contracts,
delivery guarantees, persistence or migration ownership, security boundaries,
deployment topology, CI/release strategy, or consequential infrastructure.
Local refactors and reversible implementation details normally do not need one.

## Index

| ADR | Status | Implementation |
|---|---|---|
| [0001: Use architecture decision records](0001-use-architecture-decision-records.md) | Accepted | Implemented |
| [0002: Split the Windows Agent and Ubuntu Server](0002-split-windows-agent-and-ubuntu-server.md) | Accepted | Partially implemented |
| [0003: Use domain events as the integration boundary](0003-use-domain-events-as-integration-boundary.md) | Accepted | Partially implemented |
| [0004: Use at-least-once delivery](0004-use-at-least-once-delivery.md) | Accepted | Planned |
| [0005: Use built-in .NET dependency injection](0005-use-built-in-dotnet-dependency-injection.md) | Accepted | Implemented |
| [0006: Use PostgreSQL and EF Core on the Server](0006-use-postgresql-and-ef-core-on-server.md) | Accepted | Planned |
| [0007: Use dual-platform CI and manual delivery](0007-use-dual-platform-ci-and-manual-delivery.md) | Accepted | Planned |
| [0008: Use an EF Core and SQLite Agent outbox](0008-use-sqlite-ef-core-agent-outbox.md) | Proposed | Planned |

ADRs 0002-0007 codify decisions that predate this directory. Their dates point
to the repository documentation in which each decision was first established.
