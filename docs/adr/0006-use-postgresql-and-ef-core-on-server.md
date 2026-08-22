# ADR 0006: Use PostgreSQL and EF Core on the Server

- Status: Accepted
- Date: 2026-08-16
- Implementation: Planned

## Context

The Server needs durable business persistence and a durable deduplication
record for Agent event IDs. The data belongs to the central system of record,
must survive desktop unavailability, and will be queried and migrated as the
application evolves.

The current Server is only an ASP.NET Core skeleton and has no persistence
packages, schema, or migrations.

## Decision

Use PostgreSQL as `Pomotroid.Server` persistence and Entity Framework Core as
its ORM and migration mechanism. Server persistence owns accepted event IDs,
business state, and integration-related application data.

Do not add Server persistence concerns to `Pomotroid.Contracts`. This decision
does not authorize Entity Framework Core inside the Agent; a narrowly scoped
local delivery buffer requires its own decision.

## Consequences

### Positive

- Business state and deduplication share a durable Server-controlled database.
- EF Core supplies typed data access and source-controlled schema migrations.
- PostgreSQL fits the Ubuntu-hosted central service and future query needs.

### Negative

- Deployment must provision, secure, migrate, back up, and monitor PostgreSQL.
- EF Core mapping and migration ownership become part of Server operations.
- Database-dependent behavior requires real-provider integration tests.

## Alternatives considered

- **SQLite on the Server:** simpler to start, but less suitable for the planned
  central service and operational growth.
- **Raw SQL only:** offers control but adds mapping and migration work without a
  demonstrated need.
- **Persist business data on the Agent:** violates the system-of-record and
  workstation-independence boundary.

## Verification

- EF Core and the PostgreSQL provider are referenced only by Server persistence
  modules. Any future Agent EF Core reference requires its own Accepted ADR.
- Source-controlled migrations reproduce the schema.
- Integration tests cover migrations, persistence, and duplicate event IDs
  against PostgreSQL or a behaviorally equivalent test environment.

## Related documents

- [Architecture reference](../ARD.md)
- [ADR 0002](0002-split-windows-agent-and-ubuntu-server.md)
- [ADR 0004](0004-use-at-least-once-delivery.md)
- [Proposed ADR 0008](0008-use-sqlite-ef-core-agent-outbox.md)
