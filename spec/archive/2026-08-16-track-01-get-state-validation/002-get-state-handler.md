# Task 01.02: Implement GetState Baseline Handler

<!-- manage-spec-workflow:v1 -->

## Context

After a local WebSocket connection, the Agent needs an authoritative state
snapshot. The snapshot is useful only when it passes Task 01.01 validation.

## Goal

Implement a focused handler that receives `StateMessage`, validates it, and
updates the current in-memory baseline only on success.

## Scope

- Add a local baseline holder/handler with constructor-injected validator and
  logger.
- Route a `StateMessage` to the handler.
- Retain the most recent accepted state in memory.
- Emit a structured warning for rejected state without replacing the baseline.
- Define `ITimerStateBaseline` with the current accepted `TimerState`, an
  `IsSynchronized` indicator, and explicit `BeginConnection`/`Invalidate`
  lifecycle operations; register its process-local implementation as a
  singleton.

## Out Of Scope

- Sending `getState` and reconnect orchestration in the Worker.
- Domain-event emission, server delivery, persistence, or logging timer ticks.

## Requirements

R2, R5, R6, R7, R8, and R9 from the parent specification.

## Acceptance Criteria

- A valid state becomes the baseline and has no outbound or domain-event side
  effect.
- A rejected state leaves a prior valid baseline unchanged and is distinguishable
  in structured logs.
- Unexpected protocol messages are not misclassified as validation failures.
- A baseline service is synchronized only after accepting a valid state for the
  current connection.

## Technical Decisions / Assumptions

- The baseline is process-local and intentionally lost on Agent restart.
- The handler mutates `ITimerStateBaseline`; `Worker` neither owns a duplicate
  state field nor uses static state.
- Keep transport ownership in `IPomotroidWebSocketClient`; the handler does not
  open, close, or retry connections.

## Verification

Implemented with the singleton `ITimerStateBaseline` and `IStateMessageHandler`
services registered by `AddPomotroidMessageListening`.

`dotnet build PomotroidIntegration.sln --no-restore` passed with 0 warnings and
0 errors; `dotnet test PomotroidIntegration.sln --no-build --no-restore` passed:
11 tests, 0 failures (2026-08-16).

## Traceability

Parent: [SPEC.md](SPEC.md) — R2, R5–R9, AC2, AC4, AC6, and Agent boundary
constraints. Depends on `001-state-validation-contract.md`.
