# Research for Tracks 02 and 03: Lifecycle Events and the Agent Outbox

## Document Status

| Field | Value |
|---|---|
| Date | 2026-08-29 |
| Status | Research input for the subsequent design |
| Scope | Track 03 `lifecycle-events-contracts`, followed by Track 02 `agent-sqlite-outbox` |
| Out of scope | Production-code changes, SPEC/ADR status changes, task creation, and HTTP API approval |
| Verified source version | Pomotroid v1.7.1, commit `870de1d46ca75e62eede3ad968c43997568ed299` |

This document records verified facts, identified conflicts, and recommended
inputs for the design. It does not replace the
[ARD](../docs/ARD.md), [ADRs](../docs/adr/README.md), or requirements in the
[SPEC workflow](../spec/README.md), and it does not authorize implementation
of either Draft track.

## Conclusion

The two tracks can be delivered as one package only in this sequence:

1. correct and implement Track 03;
2. define and obtain architectural approval for the Server ingestion and
   acknowledgement contract;
3. accept ADR 0008 and only then implement Track 02.

Track 02 formally depends on an Implemented Track 03. Starting both tracks at
the same time would violate the dependency gate. In addition, Track 02 cannot
close its own acknowledgement gate as currently scoped: HTTP API design is in
its Non-Goals, and Server ingestion does not yet have a separate track.

SQLite with EF Core is suitable for the narrow local outbox if migrations run
before the WebSocket listener starts, canonical event bytes are stored once,
and storage failures stop processing explicitly instead of allowing execution
to continue with possible silent event loss.

Two mismatches between the current Agent and Pomotroid v1.7.1 must be corrected
before the design:

- `previous_round_type` is legitimately empty for the first round of a
  session, while the current `TimerStateValidator` requires a non-empty value;
- a paused snapshot has `is_running = false`, `is_paused = true`, and
  `elapsed_secs > 0`, while the current validator requires a paused timer to
  be running.

These mismatches block correct Track 03 synchronization and must enter its
scope before the SPEC is approved.

## Research Questions

This research addresses the following questions:

- which messages and values Pomotroid actually produces;
- which transitions can be proven and which cannot be inferred from the wire
  protocol;
- what the minimum transport-neutral event contract should contain;
- where the atomic boundary between Track 03 and Track 02 belongs;
- which data the SQLite outbox requires;
- how acknowledgement, retry, and terminal failures should be classified;
- who applies EF Core migrations and when;
- how disk-full, corruption, locking, and cancellation should behave;
- which decisions still require SPEC or ADR changes before implementation.

## Verified Inputs

### Repository State

- The Agent can connect, request `getState`, validate a snapshot, and retain a
  connection-scoped baseline.
- Lifecycle messages are currently only logged.
- `Pomotroid.Contracts` contains no event DTOs.
- The Server is a skeleton without ingestion or persistence.
- Tracks 03 and 02 are Draft and contain no tasks.
- Track 02 depends on Track 03 and is governed by the Proposed
  [ADR 0008](../docs/adr/0008-use-sqlite-ef-core-agent-outbox.md).

### Actual Pomotroid Protocol

The released
[Pomotroid v1.7.1](https://github.com/Splode/pomotroid/releases/tag/v1.7.1)
contains the following WebSocket messages. Sources:
[WebSocket implementation](https://github.com/Splode/pomotroid/blob/v1.7.1/src-tauri/src/websocket/mod.rs),
[timer implementation](https://github.com/Splode/pomotroid/blob/v1.7.1/src-tauri/src/timer/mod.rs), and
[round sequence](https://github.com/Splode/pomotroid/blob/v1.7.1/src-tauri/src/timer/sequence.rs).

| Wire type | Payload | Proven meaning |
|---|---|---|
| `state` | Full `TimerSnapshot` | Direct response to the current client's `getState`; this is a baseline, not an event |
| `started` | `total_secs` | Idle transitioned to Running for the current round |
| `paused` | `elapsed_secs` | Running transitioned to Paused |
| `resumed` | `elapsed_secs` | Paused transitioned to Running |
| `reset` | None | The timer was reset to idle; the reason and new full snapshot are not supplied |
| `roundChange` | Full `TimerSnapshot` | The current round changed; the message does not say whether the prior round completed or was skipped |
| `error` | `message` | A Pomotroid protocol error, not a lifecycle transition |

The supported `round_type` vocabulary is closed to `work`, `short-break`, and
`long-break`. `previous_round_type` is empty on the first round and after a
full sequence reset. `session_work_count` starts at 1 and increases whenever
the sequence enters Work.

The upstream README does not list every broadcast message, so release source
and its tests should be treated as the compatibility source rather than the
README table alone. The Pomotroid protocol has no version handshake. The Agent
must therefore document v1.7.1 as the verified version, retain captured JSON
fixtures, and safely ignore unknown additive message types.

### Observable Protocol Limitations

- Missed transitions cannot be recovered after a disconnect. A new
  `getState` establishes only a baseline.
- `roundChange` is identical for natural completion and a skip. The domain
  event cannot be called `RoundCompleted` and cannot contain
  `completed = true`.
- `reset` is used for at least a full reset and a restart of the current
  round; its wire payload does not distinguish the reasons.
- The `reset` event contains no post-reset snapshot. It must trigger another
  `getState`, but that response must not create a second domain event.
- Pomotroid does not send elapsed ticks over WebSocket. The Agent must not
  synthesize them or infer exact elapsed time between lifecycle events.
- `roundChange` is sent before the next round is optionally auto-started. A
  valid sequence can therefore be `roundChange`, followed by `started`.

## Track 03: Recommended Model

### Normalized Lifecycle State

The state machine should remain local to the Agent:

```text
Unsynchronized
Idle(round context)
Running(round context, last observed elapsed)
Paused(round context, elapsed at pause)
AwaitingBaselineAfterReset
```

`AwaitingBaselineAfterReset` is semantically unsynchronized, but the separate
name distinguishes an expected `state` after an accepted reset from initial
connection synchronization. The baseline should be tied to the current
WebSocket connection generation so a late response from a previous connection
cannot synchronize a new one.

### Full-Snapshot Validation

Before Track 03 is approved, snapshot validation should use these invariants:

- `round_type` belongs to the closed vocabulary;
- `previous_round_type` is empty or belongs to the same vocabulary;
- `total_secs > 0`;
- `elapsed_secs <= total_secs`;
- `work_rounds_total >= 1`;
- `1 <= work_round_number <= work_rounds_total`;
- `session_work_count >= 1`;
- Running: `is_running = true`, `is_paused = false`;
- Paused: `is_running = false`, `is_paused = true`, `elapsed_secs > 0`;
- Idle: both flags are false and `elapsed_secs = 0`.

A snapshot with `is_running = false`, `is_paused = false`, and non-zero elapsed
time does not match the v1.7.1 implementation and should be rejected. The wire
DTO should be separate from normalized `RoundContext` so raw strings do not
cross into Contracts.

### Transition Table

| Current state | Input | Acceptance condition | New state | Domain event |
|---|---|---|---|---|
| Unsynchronized | Valid `state` | A response is expected for the current connection generation | Phase derived from snapshot | None |
| Any synchronized state | Unsolicited `state` | No baseline request is outstanding | Unchanged | None |
| Idle | `started(total)` | `total` matches the current round context | Running | `TimerStartedV1` |
| Running | `paused(elapsed)` | Elapsed does not decrease and does not exceed total | Paused | `TimerPausedV1` |
| Paused | `resumed(elapsed)` | Elapsed equals the retained pause elapsed | Running | `TimerResumedV1` |
| Running, Paused, or non-initial Idle | `reset` | Reset changes observable state | AwaitingBaselineAfterReset | `TimerResetV1`, then `getState` |
| Initial Idle | `reset` | State is already initial Work, round 1, elapsed 0 | AwaitingBaselineAfterReset | None, then `getState` |
| Any synchronized state | Valid `roundChange(snapshot)` | New round signature differs and `previous_round_type` agrees with the current round | Idle from snapshot | `TimerRoundChangedV1` |
| Any state | Duplicate, contradictory, or out-of-order input | Transition condition is not met | Unchanged | None |
| Any state | Disconnect | Always | Unsynchronized | None |

The new-round signature must contain at least `round_type`,
`work_round_number`, and `session_work_count`. A valid `work -> work`
transition is possible when breaks are disabled, so comparing only
`round_type` is insufficient.

State and event should be calculated by a pure function as a candidate result.
The orchestrator should accept the next state only after the event has been
successfully handed to the configured sink. Track 03 can use a recording sink;
after Track 02, the sink implementation becomes durable enqueue.

### Event Contract v1

Recommended envelope:

| Field | Type | Rule |
|---|---|---|
| `eventId` | UUID | Generated once when the transition is accepted |
| `eventType` | Stable string | `timer.started`, `timer.paused`, `timer.resumed`, `timer.reset`, or `timer.round-changed` |
| `contractVersion` | Integer | Initial value 1; an existing value is never reinterpreted |
| `occurredAtUtc` | UTC timestamp | Agent acceptance time for the source transition |
| `payload` | Typed immutable DTO | Contains only fields specific to the transition |

.NET 10 can use the built-in UUID v7 support through
[`Guid.CreateVersion7`](https://learn.microsoft.com/en-us/dotnet/api/system.guid.createversion7?view=net-10.0)
and an injected
[`TimeProvider`](https://learn.microsoft.com/en-us/dotnet/api/system.timeprovider?view=net-10.0).
Unit tests should use a separate `IEventIdGenerator`, because a fake clock does
not need to control the random bits of a UUID.

Recommended payloads:

| Event | Fields |
|---|---|
| `TimerStartedV1` | `roundType`, `totalSeconds`, `workRoundNumber`, `sessionWorkCount` |
| `TimerPausedV1` | `roundType`, `elapsedSeconds`, `workRoundNumber` |
| `TimerResumedV1` | `roundType`, `elapsedSeconds`, `workRoundNumber` |
| `TimerResetV1` | `previousRoundType`, `elapsedSeconds`, `previousWorkRoundNumber` |
| `TimerRoundChangedV1` | `previousRoundType`, `roundType`, `totalSeconds`, `workRoundNumber`, `workRoundsTotal`, `sessionWorkCount` |

`TimerRoundChangedV1` does not contain `completed` or `skipped`, because the
protocol does not prove either value. `TimerResetV1` does not contain a
`reason`, because the reason is unknown.

Installation or source identity should not be included in the v1 domain
envelope. The authenticated Server endpoint should associate the event with
the Agent identity in its ingestion record. This keeps Contracts
transport-neutral and prevents credentials or mutable deployment identity
from entering the canonical payload.

Contracts should be immutable records without HTTP, EF Core, logging, or DI
dependencies. Polymorphic JSON configuration must be explicit and covered by
round-trip fixtures for every `eventType` and `contractVersion`.

### Track 03 to Track 02 Boundary

The sink interface belongs to the Agent rather than Contracts:

```text
ValueTask EnqueueAsync(DomainEventEnvelope envelope, CancellationToken token)
```

Track 03 creates the immutable event once. Track 02 serializes it once with
fixed serializer options and stores the resulting UTF-8 bytes. A retry never
serializes a mutable object again.

If enqueue does not complete, the state transition cannot be considered
durable. For a persistent storage error, the Agent must stop lifecycle
processing and terminate with an explicit error. Continuing to read the
WebSocket after a failed enqueue would create unprovable event loss.

## Track 02: Recommended Model

### Module Boundaries

The outbox remains inside `Pomotroid.Agent` and exposes:

- `IOutgoingEventSink` for durable enqueue;
- `OutboxDbContext` and EF Core migrations;
- `IOutboxDeliveryClient` with a transport-independent outcome;
- one hosted processor;
- `AddPomotroidOutbox` without `BuildServiceProvider`.

The hosted singleton must not retain a scoped `DbContext`.
`IDbContextFactory<OutboxDbContext>` is suitable for each short database
operation. The selection context is disposed before HTTP I/O; a new context
records the delivery result.

### Minimum Record Schema

| Field | Purpose |
|---|---|
| `OutboxId` | SQLite integer primary key for stable tie-break ordering |
| `EventId` | Unique event UUID |
| `EventType` | Stable discriminator |
| `ContractVersion` | Contract version |
| `PayloadBytes` | Immutable canonical UTF-8 JSON |
| `PayloadSha256` | Detects a duplicate ID with a different payload |
| `OccurredAtUtcMs` | Event occurrence as Unix milliseconds |
| `CreatedAtUtcMs` | Durable enqueue time |
| `AttemptCount` | Number of started delivery attempts |
| `NextAttemptAtUtcMs` | Earliest time for the next attempt |
| `LastAttemptAtUtcMs` | Most recent attempt, nullable |
| `State` | `Pending`, `Delivered`, or `DeadLetter` |
| `CompletedAtUtcMs` | Delivery or dead-letter time, nullable |
| `LastFailureCode` | Short bounded machine code without payloads or secrets |

The SQLite provider cannot perform server-side ordering or comparison for
`DateTimeOffset`; Microsoft recommends UTC `DateTime`. Integer Unix
milliseconds are preferable here for unambiguous queue ordering and simple
indexes. See the official
[EF Core SQLite limitations](https://learn.microsoft.com/en-us/ef/core/providers/sqlite/limitations).

Indexes:

- unique `EventId`;
- `(State, NextAttemptAtUtcMs, CreatedAtUtcMs, OutboxId)` for due selection;
- `(State, CompletedAtUtcMs)` for cleanup.

A duplicate enqueue with the same `EventId` and hash is an idempotent no-op.
The same `EventId` with a different hash is an invariant violation and must
fail without overwriting the original record.

### Processor and Retry

Recommended algorithm for one iteration:

1. select no more than `BatchSize` due Pending records ordered by
   `NextAttemptAtUtcMs`, `CreatedAtUtcMs`, and `OutboxId`;
2. materialize the records and dispose the DbContext;
3. send sequentially so the first version does not introduce leases or
   multi-worker coordination;
4. after each outcome, open a new DbContext and atomically record Delivered,
   DeadLetter, or a new retry schedule;
5. finish the iteration and wait through `TimeProvider` with cancellation.

A crash after the Server commits but before the Agent records Delivered will
produce a duplicate PUT after restart. This is the expected at-least-once
scenario.

Backoff:

```text
delay = min(MaxDelay, InitialDelay * 2^(AttemptCount - 1)) + bounded jitter
```

The exponent must use saturating arithmetic, and jitter must come from a
separate testable abstraction. Recommended design defaults are an initial
delay of 2 seconds, a maximum delay of 15 minutes, a batch size of 20, an idle
poll interval of 5 seconds, and 0-20% jitter. The values should remain bounded
configuration options.

### Acknowledgement Contract

Neither Track 02 nor the existing ADRs own the Server ingestion API. The
following form is a recommended input to a separate Server contract decision,
not an accepted decision.

```text
PUT /api/v1/events/{eventId}
Content-Type: application/json

<exact stored PayloadBytes>
```

PUT is selected as an idempotent resource operation. Under
[RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html), creating a resource
through PUT corresponds to 201, while replacing or confirming an existing
resource can return 200.

Positive receipt:

```json
{
  "eventId": "0198...",
  "disposition": "accepted"
}
```

For a byte-identical duplicate:

```json
{
  "eventId": "0198...",
  "disposition": "duplicate"
}
```

The Agent marks a record Delivered only for:

- `201 Created` with matching `eventId` and `accepted`;
- `200 OK` with matching `eventId` and `duplicate`.

`202 Accepted` and `204 No Content` are not sufficient positive receipts: the
former does not prove a durable idempotency record, while the latter does not
allow the Agent to verify the ID. Any malformed or mismatched 2xx response is
ambiguous and retryable.

Recommended outcome classification:

| Outcome | Local action |
|---|---|
| Timeout, connection failure, cancellation, malformed or mismatched success | Pending and retry |
| 408, 425, 429, or 5xx | Pending and retry; honor bounded `Retry-After` for 429/503 |
| 401 or 403 | Pending, retry at maximum delay, degraded health; do not dead-letter the event |
| 404 or 405 | Pending, retry at maximum delay, report deployment mismatch |
| 400, 413, 415, or 422 | DeadLetter as an event-specific permanent failure |
| 409 for the same ID with different payload | DeadLetter and a high-severity invariant alert |

The Server can use
[RFC 9457 Problem Details](https://www.rfc-editor.org/rfc/rfc9457.html) for
machine-readable permanent errors, but the Agent must not parse the
human-readable `detail` field to decide an outcome.

Track 02 R6 currently says every non-success remains retryable, while the SPEC
also requires permanent-outcome classification. This conflict must be resolved
before approval: permanent event-specific failures should enter an explicit
DeadLetter state, or a poison event will retry forever.

### Migration and Startup Ownership

For the local per-user SQLite database, the Agent should own automatic runtime
migration:

1. resolve `POMOTROID_DATA_DIRECTORY` and create the directory;
2. build the host;
3. call `MigrateAsync` before starting hosted services;
4. start the listener and processor after migration succeeds;
5. if migration fails, stop startup without `EnsureCreated` and without
   deleting the database.

This choice fits the single-process desktop topology and the absence of a
separate operator on each workstation. EF Core permits runtime migration for
applications that accept the startup trade-offs and requires that it not be
mixed with `EnsureCreated`; see
[Applying Migrations](https://learn.microsoft.com/en-us/ef/core/managing-schemas/migrations/applying).

Migrations and the model snapshot must remain in source control. CI should
check for pending model changes and create a new temporary SQLite file only
through real migrations.

Multiple Agent processes against one database are unsupported. `BUSY` or an
abandoned migration lock must not be bypassed by creating a new database.
Startup should fail with diagnostics after a short bounded busy timeout.

### Retention and Size

Recommended initial policy:

- retain Delivered records for 30 days;
- run cleanup no more than once per day and delete no more than 500 rows per
  transaction;
- never delete Pending records automatically;
- never delete DeadLetter records automatically until an explicit operator
  workflow exists;
- do not run automatic `VACUUM` in the hosted processing path;
- use a soft operational threshold of 100,000 non-delivered records or
  256 MiB of database files; reaching it places the Agent in a storage-fault
  state without deleting undelivered events.

Retention bounds delivered history but cannot safely bound growth during a
long Server outage. The quota is therefore a stop-and-alert boundary rather
than a policy for dropping old Pending records. The design must confirm the
specific defaults and transfer them to the Track 02 SPEC.

### Storage Failures

SQLite distinguishes `BUSY`, `LOCKED`, `FULL`, `IOERR`, `CORRUPT`, `CANTOPEN`,
`READONLY`, and other result codes; see the official
[SQLite result-code reference](https://www.sqlite.org/rescode.html).

| Failure | Recommended behavior |
|---|---|
| `BUSY` or `LOCKED` | Short bounded local retry; stop processing or startup if it persists |
| `FULL`, `IOERR`, `READONLY`, or `CANTOPEN` | Stop accepting transitions, preserve the database, and terminate the host with an error |
| `CORRUPT` or `NOTADB` | Do not delete or recreate automatically; stop the host and require operator recovery |
| Cancellation before commit | Roll back the transaction; the record is not considered enqueued |
| Cancellation during HTTP | Keep the record Pending; treat the outcome as ambiguous |
| Cleanup failure | Do not affect Pending delivery; retry no earlier than the next cleanup interval |

Fail-closed behavior cannot recover a transition that Pomotroid emits while
local storage itself is unavailable. Documentation must limit the durable
guarantee to events whose enqueue commit has completed. Automatically deleting
or recreating a damaged database would cause the more dangerous silent loss of
events that had already been committed locally.

## Changes Required Before Design Approval

| Source | Identified gap | Required action |
|---|---|---|
| Track 03 SPEC | Open vocabulary and incorrect assumed baseline invariants | Fix the v1.7.1 vocabulary and paused/previous-round rules |
| Track 03 SPEC | Reset and roundChange allow unsupported interpretations | Prohibit reset-reason and completion/skipped inference |
| Track 03 SPEC | Source identity is unresolved | Record the absence of identity in envelope v1 and bind identity during Server ingestion |
| Track 03 design | No atomic state/sink boundary | Adopt candidate transition and commit state only after sink success |
| Track 02 SPEC | HTTP acknowledgement is a Non-Goal but blocks approval | Create a separate Server ingestion contract track or explicitly expand scope with an ADR |
| Track 02 SPEC R6 | Every non-success is retryable, conflicting with permanent outcomes | Introduce DeadLetter and an outcome matrix |
| ADR 0008 | Proposed acceptance conditions are unresolved | Review the ADR after acknowledgement, migration, retention, and failure policies are approved |
| Track 02 SPEC | No concrete retention or size bounds | Approve the 30-day/500-row defaults and quota, or replace them with another explicit decision |
| Harness | Both tracks are Draft and have no tasks | Do not create implementation tasks before the appropriate Research or Approved transitions |

## Recommended Delivery Sequence

### Wave A: Prepare Track 03

- Add the protocol corrections and close open questions in the SPEC.
- Prepare the state-machine, event-DTO, and sink-boundary design.
- Complete architecture review under ADR 0003 and ADR 0004.
- Move Track 03 to Approved, create dependency-safe tasks, and implement it.
- Verify baseline, reconnect, transition-table, and serialization behavior.
- Move Track 03 to Implemented.

### Wave B: Resolve the Server Acknowledgement Gate

- Create a separate track for the minimal authenticated ingestion and
  deduplication contract, or explicitly change an existing track's scope
  through the harness.
- Record the PUT receipt and outcome matrix in a SPEC.
- Create or link an ADR if the concrete cross-process contract is not fully
  governed by ADR 0003 and ADR 0004.
- The complete Server business layer is not required, but the positive receipt
  must mean a durable Server idempotency record rather than in-memory
  acceptance.

### Wave C: Prepare and Implement Track 02

- Add migration ownership, retention, storage-failure, and DeadLetter policy
  to the SPEC.
- Accept ADR 0008.
- After Track 03 is Implemented, move Track 02 to Approved.
- Implement the outbox with a fake delivery client, then verify it against
  contract fixtures. The real authenticated HTTP client can remain a separate
  task or track if that boundary is preserved in the scope.

## Verification Plan for the Future Design

### Track 03

- Captured v1.7.1 JSON fixtures for every message type.
- Initial and reconnect baselines create no events.
- A complete table-driven transition matrix, including Work-to-Work
  roundChange.
- An empty first `previous_round_type` is accepted.
- A paused baseline with `false/true/elapsed > 0` is accepted.
- Duplicate, out-of-order, and contradictory messages do not change state.
- Reset creates at most one event and requires a new baseline.
- RoundChange never claims completion or skip status.
- UUID and time are deterministic through fakes; Contracts serialization is
  stable.

### Track 02

- A temporary file is created only in the configured data directory.
- The schema is created through real migrations, never `EnsureCreated`.
- Duplicate ID with the same hash is a no-op; duplicate ID with another hash
  is an error.
- Restart recovery and deterministic oldest-first tie-break ordering.
- No DbContext remains open during fake HTTP I/O.
- Accepted, duplicate, ambiguous, retryable, and permanent outcomes.
- The crash window after remote acceptance is modeled as a duplicate retry.
- Fake time proves backoff bounds without real delays.
- Cancellation leaves the record Pending.
- Cleanup honors age and batch limits and does not delete Pending or
  DeadLetter records.
- Simulated `FULL`, `BUSY`, and corruption produce fail-closed behavior.

## Decisions the Design Must Approve

The recommendations in this research are ready to serve as the default
proposal, but approval requires explicit decisions on these points:

1. Whether the supported Pomotroid version is exactly v1.7.1 or a compatible
   range.
2. Event names and v1 payload fields.
3. Exclusion of source identity from the domain envelope.
4. The candidate-transition and commit-after-sink-success boundary.
5. A separate Server ingestion contract track and the exact positive receipt.
6. DeadLetter semantics and HTTP-outcome classification.
7. Automatic startup `MigrateAsync`.
8. Thirty-day retention, a cleanup batch of 500, and storage thresholds.
9. Fail-closed behavior without automatic database recreation.

Until these decisions are made, Tracks 02 and 03 are not ready for packaged
implementation even if production code could technically be started.
