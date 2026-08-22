# ADR 0001: Use architecture decision records

- Status: Accepted
- Date: 2026-08-22
- Implementation: Implemented

## Context

Architectural choices were previously embedded in the human README, multiple
architecture overview files, delivery documentation, and feature
specifications. Those documents serve different purposes and change at
different rates. Mixing current system description, implementation scope, and
decision rationale makes it difficult to determine whether a choice is
binding, implemented, or merely proposed.

## Decision

Record consequential architectural choices as numbered Markdown ADRs under
`docs/adr/`. Each ADR has a decision `Status` and a separate `Implementation`
state. `docs/ARD.md` describes the current and target system, while
specifications define approved delivery scope.

Accepted ADR text is historical and is not rewritten when the decision changes.
A new ADR supersedes the old one. Typos, related links, status, and
implementation state may be updated without changing the original decision.

## Consequences

### Positive

- Decisions have a stable, searchable history and explicit lifecycle.
- Accepted-but-planned work is distinguishable from implemented behavior.
- Specifications can reference decisions without duplicating their rationale.

### Negative

- Consequential changes require an additional small document and index update.
- Maintainers must keep ADR implementation states and architecture links
  synchronized with repository reality.

## Alternatives considered

- **Keep all rationale only in `docs/ARD.md`:** fewer files, but edits erase
  historical context and mix current system description with decision history.
- **Keep decisions only in feature specifications:** specifications are scoped
  to delivery tracks and may be archived; cross-cutting decisions outlive them.

## Verification

- `docs/adr/README.md` contains the current index and process.
- `AGENTS.md` routes consequential changes through the ADR decision rule.
- The ARD links to governing ADRs rather than duplicating their rationale.

## Related documents

- [ADR index](README.md)
- [Architecture reference](../ARD.md)
- [Specification workflow](../../spec/README.md)
