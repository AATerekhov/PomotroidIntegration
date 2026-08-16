# Task 01.01: Define Timer State Validation Contract

<!-- manage-spec-workflow:v1 -->

## Context

`TimerState` is untrusted protocol input. A pure validation boundary is needed
before any state can become the Agent's local baseline.

## Goal

Define and implement a deterministic validation contract for `TimerState`.

## Scope

- Introduce a focused validation result that reports acceptance or the failed
  invariant without exposing sensitive data.
- Validate required round-type strings, duration bounds, work-round counts,
  and `IsRunning`/`IsPaused` compatibility defined in R3–R4.
- Add unit tests for valid input and every invalid invariant.

## Out Of Scope

- WebSocket receive loops and `getState` dispatch.
- Baseline storage, lifecycle-event detection, delivery, or persistence.
- Enforcing an allow-list of Pomotroid round types before real protocol samples
  confirm it.

## Requirements

R2, R3, R4, and R5 from the parent specification.

## Acceptance Criteria

- Valid representative states are accepted.
- Zero total duration, elapsed duration beyond total, inconsistent round counts,
  incompatible flags, and blank round-type values are rejected individually.
- The validation function is side-effect free and requires no live WebSocket.

## Technical Decisions / Assumptions

- Keep raw wire types and validation in `Pomotroid.Agent`.
- Use clear invariant identifiers suitable for structured warning logs.

## Verification

Implemented in `Pomotroid.Agent.Services.TimerStateValidation`.

`dotnet test PomotroidIntegration.sln --no-build --no-restore` passed: 11
tests, 0 failures (2026-08-16). The tests cover a representative valid state,
each duration/count/flag invariant, and empty or whitespace round-type values.

## Traceability

Parent: [SPEC.md](SPEC.md) — R2–R5, AC2, AC3, and constraints on Agent-only,
deterministic validation.
