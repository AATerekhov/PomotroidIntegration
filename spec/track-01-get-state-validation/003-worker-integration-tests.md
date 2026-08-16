# Task 01.03: Integrate Worker and Verify Baseline Handling

<!-- manage-spec-workflow:v1 -->

## Context

The Worker owns the local connection lifecycle. It must request the baseline
after connecting while keeping disconnect, cancellation, and unexpected
messages safe and observable.

## Goal

Integrate the handler into the Worker observation sequence and verify the
`getState` baseline flow with a fake WebSocket client.

## Scope

- After each successful connection, send exactly one `GetStateMessage` before
  relying on subsequent timer messages.
- Receive and route the matching `StateMessage` to Task 01.02's handler.
- Mark the baseline connection lifecycle at successful connection and
  disconnect, so state from an earlier session cannot drive transitions after a
  reconnect.
- Add focused tests for connection/request/valid state, rejected state,
  disconnect, unexpected message, and cancellation behavior.
- Ensure the Worker stops promptly and avoids tight reconnect/logging loops.

## Out Of Scope

- Durable retry/outbox behavior or any server communication.
- Lifecycle transitions beyond retaining a valid observation baseline.
- Modifying the Pomotroid WebSocket protocol.

## Requirements

R1 and R5–R9 from the parent specification.

## Acceptance Criteria

- Tests prove one `getState` request per successful connection.
- A valid response establishes the baseline; an invalid response does not
  replace it or terminate the Worker.
- Disconnects, unexpected messages, and cancellation remain distinct paths.
- After disconnect/reconnect the baseline remains unsynchronized until a new
  valid `state` response is accepted.
- No server/database/integration dependency is added.

## Technical Decisions / Assumptions

- Use a fake `IPomotroidWebSocketClient`; no live Pomotroid instance is needed
  for automated tests.
- Keep async calls cancellation-aware and do not block with `.Result` or
  `.Wait()`.

## Verification

Before completion: run focused Agent tests, then `dotnet build` and `dotnet
test`; record exact commands and results here.

## Traceability

Parent: [SPEC.md](SPEC.md) — R1, R5–R9, AC1, AC4–AC6. Depends on
`001-state-validation-contract.md` and `002-get-state-handler.md`.
