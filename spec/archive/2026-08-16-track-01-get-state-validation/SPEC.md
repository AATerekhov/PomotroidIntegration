# SPEC: GetState Handler and Timer State Validation


## Status

<!-- workflow-status -->

**Implemented.**

## Problem and Context

Pomotroid exposes its current timer state only through its local WebSocket.
The Agent needs a dedicated handler for the `getState` request/`state` response
exchange so it can obtain an authoritative baseline after connecting or
reconnecting. That raw response is external input and may be incomplete,
inconsistent, malformed, or incompatible with the state combinations expected
by the Agent.

Without explicit validation, later transition detection could treat invalid
input as a real lifecycle transition and emit incorrect events.

## Goals

- Request the current Pomotroid state after a successful local WebSocket
  connection and route the resulting `state` message to a focused handler.
- Validate the received `TimerState` before it is retained or exposed to later
  local observation logic.
- Establish a precise, testable validity contract for the fields currently
  modelled by `TimerState`.
- Treat the accepted state as an observation baseline only; it must not itself
  create a domain event.

## Non-Goals

- Lifecycle transition detection and logging beyond retaining a valid baseline.
- Shared domain-event contracts, stable event IDs, server API calls,
  authentication, persistence, retries, and a durable outbox.
- Changing Pomotroid, its WebSocket protocol, or the configured endpoint.
- Business rules, analytics, Notion, or other external integrations.

## Requirements

R1. The Agent shall send one `getState` message after each successful
connection before relying on incoming state as its local baseline.

R2. The Agent shall handle a `StateMessage` through a dedicated local handler
that returns either an accepted, validated `TimerState` or a validation result
that explains why the state was rejected.

R3. Validation shall reject a state when any duration is impossible
(`TotalSeconds` is zero or `ElapsedSeconds` exceeds `TotalSeconds`), when a
round count is inconsistent (`WorkRoundNumber` exceeds `WorkRoundsTotal`), or
when execution flags conflict (`IsPaused` is true while `IsRunning` is false).

R4. Validation shall reject missing, empty, or whitespace-only `RoundType` and
`PreviousRoundType` values. It shall not infer a round transition merely from
the two values being equal or different; an initial `state` response is a
baseline and may legitimately report the same current and previous round type.
The implementation must document the exact permitted round values once
confirmed against Pomotroid protocol samples.

R5. A rejected state shall not replace the last accepted baseline, produce a
domain event, or terminate the Worker. The Agent shall log a structured,
non-sensitive warning that identifies the invalid field or invariant.

R6. A valid `state` response shall update only the Agent's in-memory baseline.
It shall not be forwarded to the Server or persisted by this track.

R7. WebSocket errors, disconnects, unexpected message types, and cancellation
shall remain distinguishable from state-validation failure.

R8. The in-memory baseline shall be owned by a dedicated, process-local
`ITimerStateBaseline` service rather than a `Worker` field or static state. It
shall expose the latest accepted `TimerState` and whether it is synchronized
for the current WebSocket connection.

R9. At the start of each WebSocket connection and on disconnect, the baseline
shall be marked unsynchronized. Only a valid `state` response received for the
current connection may mark it synchronized. Lifecycle logic shall not compare
or emit events while the baseline is unsynchronized.

## Constraints

- Preserve the existing typed WebSocket client and its cancellation-aware async
  interface; the handler is responsible for interpreting protocol messages,
  not for owning transport connections.
- Keep Pomotroid wire models inside `Pomotroid.Agent`. Do not place raw
  `TimerState` or validation implementation in `Pomotroid.Contracts`.
- Use focused services with constructor injection and register them through an
  `Add{ModuleName}` extension method. Do not use a service locator.
- Validation must be deterministic, side-effect free, and unit-testable without
  a live Pomotroid process.
- State acquired at startup/reconnect is a baseline, not proof that a new timer
  round started while the Agent was offline.

## Acceptance Criteria

AC1. After a successful connection, the Agent issues `getState` and processes
the correlated `state` response before treating later messages as a baseline.

AC2. A valid state is accepted and becomes the current in-memory baseline,
without producing a domain event or outbound request.

AC3. Each invalid invariant in R3 and R4 has a deterministic unit test that
rejects the input and leaves a prior valid baseline unchanged.

AC4. A malformed or unexpected response is logged and does not stop the Worker;
the reconnect/cancellation behavior remains operable.

AC5. The implementation has no dependency on server, database, Notion, or
other integration packages.

AC6. Tests prove that a baseline from a disconnected session is not used after
reconnection until a new valid `state` response synchronizes the current
connection.

## Technical Decisions / Assumptions

- The current typed WebSocket protocol identifies `getState` as the request and
  `state` as its response. Correlation beyond ordered request/response handling
  is not presently available in the wire model.
- Exact allowable Pomotroid round-type tokens are intentionally deferred until
  verified with real protocol samples; this track validates presence and
  internal numeric/flag invariants first.
- The handler retains only the latest valid in-memory baseline.
- `ITimerStateBaseline` is registered as a singleton because it represents the
  current state of the single Agent process. It is not persisted across process
  restarts, and it owns no WebSocket connection or transport retry behavior.
- The service has an explicit connection lifecycle: `BeginConnection` and
  `Invalidate` mark it unsynchronized; accepting a valid state marks it
  synchronized for that connection. The stored last valid state may remain for
  diagnostics, but it is not usable by lifecycle logic while unsynchronized.

## Verification

- Unit tests will cover every accepted/rejected state invariant and the handler
  behavior with an existing baseline.
- Focused Worker/handler tests will use a fake `IPomotroidWebSocketClient` to
  verify the `getState` request and safe handling of responses, disconnects,
  and cancellation.
- The affected solution projects will build and the relevant test project will
  pass before the track can be marked implemented.

## Traceability

Architecture boundary: `docs/ARD.md` (Agent ownership, event boundary, and
implemented local observation flow).

Product source: user request of 2026-08-16 to add a `getState` handler with
timer-state validation.
