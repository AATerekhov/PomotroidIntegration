# ADR 0008: Use an EF Core and SQLite Agent outbox

- Status: Proposed
- Date: 2026-08-22
- Implementation: Planned

## Context

ADR 0004 requires durable buffering before the Agent can claim reliable
at-least-once delivery. The buffer must survive Agent restarts and network
outages while remaining a local transport concern rather than a business data
store. The existing Agent data root provides a deterministic per-user location.

Adding Entity Framework Core to the Agent would be a narrow exception to the
current persistence boundary. The active outbox specification is Draft and
still leaves acknowledgement semantics, migration ownership, delivered-record
retention, storage exhaustion, and SQLite failure handling unresolved.

## Proposed decision

Use a file-based SQLite database accessed through Entity Framework Core for the
Agent's durable delivery outbox. Store the database directly under the resolved
`POMOTROID_DATA_DIRECTORY`, which defaults to
`%APPDATA%\com.splode.pomotroid\agent`.

Scope EF Core to a focused Agent outbox module registered through
`AddPomotroidOutbox`. Persist the stable event ID and canonical serialized
payload before sending, and reuse them unchanged for every retry. Do not store
raw Pomotroid snapshots, baselines, credentials, authorization headers,
analytics, or Server business data.

This proposal does not authorize implementation while the ADR is Proposed or
the specification remains Draft.

## Consequences

### Positive

- SQLite provides durable machine-local storage without a separate service.
- EF Core provides typed access and source-controlled migrations shared by
  production and integration-test paths.
- The module remains a replaceable delivery concern with a bounded scope.

### Negative

- The thin Agent gains EF Core, SQLite, migrations, cleanup, and disk-failure
  operational concerns.
- Startup and deployment must define who applies migrations safely.
- Retention and corruption/storage-exhaustion behavior require explicit policy
  and tests.

## Alternatives considered

- **In-memory queue:** cannot survive process or machine interruption.
- **Ad hoc JSON files:** reduces dependencies but requires custom atomicity,
  concurrency, recovery, retention, and schema-evolution behavior.
- **Direct HTTP delivery without an outbox:** cannot satisfy the accepted
  at-least-once model across restart and outage scenarios.
- **Server-hosted queue only:** cannot protect events before they leave the
  workstation.

## Acceptance conditions

Before changing this ADR to Accepted, the associated specification must define:

- the exact positive Server acknowledgement and retryable/permanent outcomes;
- automatic versus operator-owned migration application;
- delivered-record retention and cleanup bounds;
- disk-full, database-unavailable, and corruption behavior;
- verification for restart recovery, duplicate enqueue, cancellation, and
  ambiguous delivery outcomes.

## Verification

- The specification workflow reports the outbox track as Approved before
  implementation tasks are added.
- SQLite integration tests use temporary files and real EF Core migrations.
- Tests prove immutable payload/ID retry, duplicate enqueue, restart recovery,
  bounded retry, cancellation safety, and retention behavior.
- Agent and Contracts remain free of Server business persistence.

## Related documents

- [ADR 0004](0004-use-at-least-once-delivery.md)
- [ADR 0006](0006-use-postgresql-and-ef-core-on-server.md)
- [Draft outbox specification](../../spec/track-02-agent-sqlite-outbox/SPEC.md)
- [Architecture reference](../ARD.md)
