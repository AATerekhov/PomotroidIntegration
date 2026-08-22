# ADR 0003: Use domain events as the integration boundary

- Status: Accepted
- Date: 2026-08-08
- Implementation: Partially implemented

## Context

Pomotroid emits source-specific protocol messages and frequent timer state.
Forwarding raw snapshots would couple the Server to Pomotroid's wire format,
create per-tick traffic, and make source observations indistinguishable from
meaningful lifecycle changes.

The current Agent implements typed Pomotroid wire models and a validated
connection baseline. Stable shared event contracts and transition detection
have not yet been implemented.

## Decision

Keep Pomotroid protocol models inside `Pomotroid.Agent`. The Agent compares
validated observations and emits only meaningful lifecycle events. Stable,
transport-neutral event DTOs shared by Agent and Server belong in
`Pomotroid.Contracts`.

A `getState` response initializes or refreshes an in-memory observation
baseline. It is not a domain event and must not be persisted or sent as a timer
tick.

## Consequences

### Positive

- The Server API is stable independently of Pomotroid's raw protocol.
- Network and persistence load is based on meaningful events, not timer ticks.
- Transition rules can be deterministic and tested before delivery exists.

### Negative

- The Agent must maintain a synchronized baseline and explicit transition
  rules.
- Contract evolution and event version compatibility require deliberate
  design.

## Alternatives considered

- **Forward every raw snapshot:** simple transport, but high coupling, noise,
  and ambiguous business semantics.
- **Interpret raw messages on the Server:** impossible without forwarding
  source-specific observations and moves edge state reconstruction centrally.

## Verification

- Raw message types remain under `Pomotroid.Agent` and are absent from
  `Pomotroid.Contracts`.
- Tests prove that baseline acquisition produces no outbound event.
- Transition tests cover emitted and suppressed lifecycle changes when event
  generation is implemented.

## Related documents

- [Architecture reference](../ARD.md)
- [ADR 0004](0004-use-at-least-once-delivery.md)
- [Implemented baseline specification](../../spec/archive/2026-08-16-track-01-get-state-validation/SPEC.md)
