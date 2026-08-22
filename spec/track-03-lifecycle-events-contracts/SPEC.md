# SPEC: Lifecycle State Machine and Shared Event Contracts

<!-- manage-project-harness:v2 -->

## Status

<!-- workflow-status -->

**Draft.**

## Problem and Context

The Agent currently validates Pomotroid timer state and maintains a
connection-scoped baseline, but lifecycle protocol messages are only logged.
`Pomotroid.Contracts` is still an empty skeleton. Without a deterministic
state machine and stable shared contracts, the Agent cannot distinguish a
meaningful lifecycle transition from an initial or reconnect baseline, and the
outbox in Track 02 has no immutable event to persist.

Raw Pomotroid messages are source observations owned by the Agent. They must
not become the cross-process contract and a `getState` response must not create
a synthetic event for activity that may have happened while disconnected.

## Goals

- Define the supported timer lifecycle and deterministic transition rules.
- Convert only accepted, synchronized transitions into transport-neutral
  domain events.
- Add a versioned event envelope and event payload DTOs to
  `Pomotroid.Contracts` for use by Agent and Server.
- Assign each accepted event a stable identity and timestamp exactly once
  before it is handed to delivery infrastructure.
- Preserve the existing reconnect-baseline and invalid-input safety rules.

## Non-Goals

- Durable buffering, retry scheduling, EF Core, SQLite, or Track 02 outbox
  processing.
- HTTP request/response and positive-acknowledgement semantics.
- Server authentication, ingestion, deduplication, PostgreSQL persistence, or
  application integrations.
- Reconstructing or emitting lifecycle events for an offline interval.
- Forwarding elapsed-time ticks, raw WebSocket messages, or complete Pomotroid
  state snapshots to the Server.

## Requirements

R1. The Agent shall own a deterministic lifecycle state machine whose inputs
are supported Pomotroid observations. Shared contracts shall not reference
Agent message types or Pomotroid serialization details.

R2. The state machine shall suppress event generation until the current
WebSocket connection has a valid synchronized baseline. Initial state
acquisition and reacquisition after reconnect shall update the baseline but
shall emit no domain event.

R3. Invalid, contradictory, duplicate, or out-of-order observations shall not
replace the last valid state or emit a domain event. The behavior shall be
explicit for start, pause, resume, reset, and round-change observations.

R4. A valid transition shall update lifecycle state and emit at most one
corresponding event. Repeating an observation that describes the already-known
state shall be idempotently suppressed.

R5. The initial event taxonomy shall represent timer started, paused, resumed,
reset, and round changed semantics without exposing raw Pomotroid DTOs. Every
payload shall contain only data justified by the transition and required by a
future Server consumer.

R6. `Pomotroid.Contracts` shall define a transport-neutral event envelope with
at least a stable event ID, event type, contract version, occurrence timestamp,
and typed payload. Contract types shall not depend on HTTP, EF Core, IoC,
logging, or Agent infrastructure packages.

R7. Event identity and occurrence time shall be assigned once when the Agent
accepts the transition. Injectable ID and UTC-clock abstractions, or an
equivalent deterministic boundary, shall make tests independent of wall-clock
time and random values.

R8. An emitted envelope and payload shall be immutable after creation. Later
delivery layers must be able to serialize and retry the same event identity
and logical payload without re-reading mutable timer state.

R9. Disconnect shall invalidate synchronization while preserving no authority
to infer missed transitions. The first valid state after reconnect becomes a
new baseline and produces no event, even when it differs from the prior
connection's last state.

R10. Lifecycle processing shall be integrated through focused Agent service
registration and constructor injection. It shall remain independent of Server
business rules and shall not add a delivery or persistence dependency.

R11. Structured logs may describe accepted or suppressed transition kinds and
non-sensitive event IDs. They shall not log every elapsed-time update or dump
arbitrary protocol/event payloads.

R12. The implementation shall update `docs/ARD.md` and `README.md` to describe
the event boundary and actual implementation status without claiming durable
or remote delivery.

## Constraints

- Target .NET 10 with nullable reference types and the built-in DI container.
- Keep raw protocol models in `Pomotroid.Agent` and shared wire contracts in
  `Pomotroid.Contracts`.
- Preserve async/cancellation rules for any I/O-facing integration, although
  the pure transition function itself should not perform I/O.
- Treat round-type strings received from Pomotroid as untrusted source values;
  validate or map them before placing any value in a stable shared contract.
- Contract evolution must be backward-aware: a semantic change requires a new
  version or event type rather than silently reinterpreting stored payloads.

## Acceptance Criteria

AC1. A representative valid baseline synchronizes lifecycle state and emits no
event; an identical assertion holds for the first valid state after reconnect.

AC2. Table-driven unit tests cover every allowed start, pause, resume, reset,
and round-change transition and assert the exact emitted event type and
payload.

AC3. Duplicate, invalid, contradictory, unsynchronized, and out-of-order input
tests emit no event and preserve the last valid state according to the defined
transition table.

AC4. Every emitted event has the injected ID and UTC timestamp, an explicit
contract version and event type, and an immutable payload containing no Agent
protocol type.

AC5. Serialization round-trip tests in `Pomotroid.Contracts` preserve the
envelope discriminator/version and every supported payload without depending
on Agent infrastructure.

AC6. Agent integration tests prove lifecycle messages pass through the state
machine, reconnect invalidates synchronization, and no elapsed-time tick or
baseline is forwarded as an event.

AC7. Two independent accepted transitions receive different IDs, while the
same created event instance retains an unchanged ID and payload when handed to
a fake downstream sink more than once.

AC8. `dotnet build` and the relevant Agent and Contracts tests pass on the
repository-supported platforms, and documentation reports lifecycle contracts
as implemented while delivery remains planned.

## Technical Decisions / Assumptions

- The state machine is a pure Agent-domain component. It returns zero or one
  event for an observation and does not perform persistence, HTTP, or retries.
- Pomotroid lifecycle message names inform the first event taxonomy but do not
  define its wire shape; shared event names and fields express application
  semantics.
- Stable means the generated event identity does not change after acceptance
  or during retries. It does not require deriving the ID deterministically from
  raw mutable state.
- Event occurrence time is the Agent's acceptance time in UTC until a trusted
  source timestamp exists.
- The exact supported round-type vocabulary, reset payload, and whether an
  installation/source identifier belongs in the envelope remain review items
  that must be settled before this Draft becomes Approved.

## Verification

- Unit tests will exercise the complete transition table with injected IDs and
  time, including suppression and baseline/reconnect behavior.
- Contract tests will verify immutability, version/discriminator stability, and
  serialization round trips for every event payload.
- Agent integration tests will route typed Pomotroid messages through the real
  processor and a recording event sink without a live Pomotroid or Server.
- Architecture checks will confirm `Pomotroid.Contracts` has no Agent or
  infrastructure dependency and no raw protocol DTO crossed the boundary.
- Specification review must resolve the remaining event vocabulary, payload,
  source identity, and sequencing questions before approval.

## Traceability

- Architecture source: [Architecture Reference Document](../../docs/ARD.md),
  especially AR-001 through AR-004 and the target event-delivery flow.
- Governing decision: [ADR 0003 — Use domain events as the integration
  boundary](../../docs/adr/0003-use-domain-events-as-integration-boundary.md).
- Reliability constraint: [ADR 0004 — Use at-least-once
  delivery](../../docs/adr/0004-use-at-least-once-delivery.md).
- Prerequisite consumer: [Track 02 — Agent SQLite Durable Outbox
  Processing](../track-02-agent-sqlite-outbox/SPEC.md).
