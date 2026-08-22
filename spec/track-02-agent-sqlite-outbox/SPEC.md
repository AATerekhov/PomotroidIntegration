# SPEC: Agent SQLite Durable Outbox Processing

<!-- manage-project-harness:v2 -->

## Status

<!-- workflow-status -->

**Draft.**

## Problem and Context

The Agent will eventually forward lifecycle events from a Windows workstation
to `Pomotroid.Server`. A direct send cannot distinguish a rejected request
from a successful server write whose acknowledgement was lost. Process exits,
network outages, and server unavailability would otherwise lose events or
force unsafe assumptions about delivery.

The project architecture requires at-least-once delivery and server-side
idempotency. The Agent therefore needs a small durable outbox under its
existing application-data root. The user has selected EF Core and SQLite for
this delivery buffer. This is a deliberate, narrowly scoped exception to the
current architecture statement that the Agent has no EF Core dependency; the
architecture documentation must be revised as part of an approved
implementation.

## Goals

- Persist each accepted outbound domain event before attempting remote delivery.
- Recover undelivered records after an Agent restart and process them with
  bounded, cancellation-aware retry behavior.
- Use EF Core with a local SQLite database stored directly in the configured
  `POMOTROID_DATA_DIRECTORY` (default:
  `%APPDATA%\\com.splode.pomotroid\\agent`).
- Preserve event IDs and payload bytes across every retry so the Server can
  deduplicate duplicate deliveries.
- Keep local outbox storage a thin transport concern in `Pomotroid.Agent`.

## Non-Goals

- Defining lifecycle transitions, event types, or stable-event-ID generation.
- Designing the shared event DTOs or the authenticated Server ingestion API.
- Server persistence, Server deduplication, business data, analytics, Notion,
  or other integrations.
- Persisting raw Pomotroid state, WebSocket ticks, timer baselines, secrets,
  authorization headers, or arbitrary protocol payloads.
- Guaranteed exactly-once delivery, distributed transactions, multi-device
  synchronization, or a general-purpose job scheduler.

## Requirements

R1. The Agent shall add EF Core and the SQLite provider only to
`Pomotroid.Agent`; `Pomotroid.Contracts` shall remain transport- and
infrastructure-independent.

R2. The outbox database shall reside at a deterministic filename directly
under the resolved Agent data directory, never in the executable or current
working directory. Startup shall create the data directory and initialize the
schema through the agreed EF Core migration strategy.

R3. The persistent record shall contain, at minimum, a stable event ID, the
contract version or event type needed for correct deserialization, an immutable
serialized payload, creation timestamp, delivery-attempt count, next-attempt
timestamp, and delivery-completion state/timestamp. The stable event ID shall
be unique in the database.

R4. Enqueuing an event shall be asynchronous, accept a `CancellationToken`,
and commit the entire delivery record before returning success. A duplicate
enqueue of the same event ID shall be idempotent and shall not create a second
pending record or overwrite the original immutable payload.

R5. A dedicated hosted outbox processor shall select due, undelivered records
in deterministic oldest-first order, submit the stored event through an
abstraction for the future Server client, and process only a bounded batch per
iteration. It shall not hold an EF Core database context open across HTTP I/O.

R6. The processor shall mark a record delivered only after the agreed positive
Server acknowledgement. It shall retain the stable ID and original payload for
every attempt. Ambiguous outcomes, transient failures, and non-success
responses shall leave the record eligible for a later attempt.

R7. Retry scheduling shall use a configurable bounded exponential backoff with
an upper delay limit and optional small, testable jitter. It shall avoid tight
loops and noisy per-attempt informational logging during a prolonged outage.

R8. The processor and persistence APIs shall propagate shutdown cancellation.
On cancellation, an in-flight record must remain recoverable; shutdown must
not delete an undelivered record merely because delivery was interrupted.

R9. EF Core registrations shall be exposed through a focused
`AddPomotroidOutbox` `IServiceCollection` extension. Services shall use
constructor injection; registration shall not call `BuildServiceProvider` and
business code shall not use service location.

R10. Configuration shall provide safe defaults for database filename, batch
size, polling cadence, and retry bounds. It shall not contain Server URLs,
credentials, or tokens. Operational logs shall include non-sensitive record
identity and attempt context but never payload contents or secrets.

R11. Delivered-record retention and cleanup shall be an explicit decision
before implementation. The initial implementation must either use a bounded,
tested cleanup policy or retain delivered records with a documented operational
limit; it must not silently allow unbounded database growth.

R12. The implementation shall update `README.md` and `docs/ARD.md` to
distinguish the implemented local delivery buffer from Server business
persistence and to document the EF Core/SQLite boundary.

## Constraints

- Target .NET 10, nullable reference types, standard .NET DI, async I/O, and
  deterministic tests as required by `AGENTS.md`.
- SQLite is local Agent state and is not a replacement for the Server's future
  PostgreSQL persistence or its idempotent ingestion record.
- The existing `POMOTROID_DATA_DIRECTORY` override remains the sole root for
  the database path, including tests that use a temporary directory.
- Database schema changes must be reproducible from source-controlled EF Core
  migrations; production startup must not rely on `EnsureCreated`.
- The Windows Agent is a single process initially. Any concurrent access or
  multiple-process locking requirement must be explicitly designed before it
  is supported.

## Acceptance Criteria

AC1. Given a temporary Agent data directory, startup creates or migrates a
SQLite outbox database at the documented deterministic path without writing
beside the executable.

AC2. Given a valid outbound event, enqueue returns successfully only after a
record containing the original event ID and payload is committed; recreating
the persistence service from the same database can read it as pending.

AC3. Enqueuing the same event ID twice produces one immutable persistent
record, while two different IDs produce two independently deliverable records.

AC4. The processor submits pending records in deterministic order and marks a
record delivered only after a fake client returns the agreed acknowledgement.

AC5. A fake transient failure or cancellation leaves the record pending with a
scheduled later attempt; restarting the processor from the same database makes
it eligible again when due.

AC6. Retry tests prove the configured bounds prevent a hot retry loop and
attempt counters/timestamps advance predictably without waiting in real time.

AC7. Tests cover database initialization/migrations, duplicate enqueue,
restart recovery, success acknowledgement, ambiguous failure, cancellation,
and the chosen delivered-record retention policy.

AC8. `dotnet build` and the relevant Agent test suite pass, and documentation
accurately describes implemented behavior without claiming delivery guarantees
beyond at-least-once semantics.

## Technical Decisions / Assumptions

- SQLite is selected because the outbox is a small, machine-local durable
  delivery buffer. EF Core is selected for schema migrations, typed persistence
  access, and testable SQLite integration; this exception applies only inside
  the Agent's outbox module.
- The canonical stored payload is serialized once at enqueue time. Retries send
  that stored representation rather than reserializing mutable in-memory data.
- "Successful acknowledgement" is intentionally unresolved until the Server
  ingestion contract exists. The approved implementation must define its exact
  HTTP status/body semantics and classify permanent versus retryable failures.
- Pending selection, retry clock access, random jitter, and remote delivery
  must be injectable or otherwise controllable in tests.
- The first version will use normal EF Core migrations invoked by an explicit,
  documented startup migration step. Whether migration application is automatic
  at service startup or an installer/operator action remains to be agreed.
- A retention duration/count, database-size limit, and behavior when storage is
  exhausted remain open decisions. They must be resolved before this Draft can
  be approved.

## Verification

- Unit tests will exercise immutable record mapping, idempotent enqueue,
  deterministic due-record ordering, retry calculation, and cancellation
  handling with a fake clock and fake Server client.
- Integration tests will use a temporary SQLite file and EF Core migrations to
  verify schema creation, persistence across service recreation, unique event
  IDs, acknowledgement handling, and restart recovery.
- Build and test validation will run on Windows and Ubuntu in accordance with
  the repository CI approach; Agent file-path behavior will be asserted without
  requiring a live Pomotroid process.
- Specification review must resolve the acknowledgement contract, migration
  ownership, retention policy, and disk-full/SQLite-error operator behavior
  before status changes to Approved.

## Traceability

Architecture source: [Architecture Reference Document](../../docs/ARD.md)
(reliability model, persistence boundaries, target flow, and proposed local
durable outbox).

Governing proposal: [ADR 0008 — Use SQLite and EF Core for the Agent
outbox](../../docs/adr/0008-use-sqlite-ef-core-agent-outbox.md).

Prerequisite: [Track 03 — Lifecycle State Machine and Shared Event
Contracts](../track-03-lifecycle-events-contracts/SPEC.md) must be Implemented
before this track may become Approved. The Server acknowledgement contract is
a separate unresolved approval gate and is not satisfied by Track 03.

Product source: user request of 2026-08-16 to implement Agent outbox processing
with EF Core and SQLite.
