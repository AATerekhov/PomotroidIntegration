# ADR 0004: Use at-least-once delivery

- Status: Accepted
- Date: 2026-08-08
- Implementation: Planned

## Context

An Agent cannot reliably distinguish a failed Server write from a successful
write whose acknowledgement was lost. Network outages, process exits, and
ambiguous HTTP outcomes make duplicate attempts unavoidable if events must not
be silently lost.

No stable event IDs, remote delivery, durable Agent outbox, Server ingestion,
or deduplication are implemented yet.

## Decision

Use at-least-once Agent-to-Server delivery with stable event IDs and idempotent
Server processing. The Agent persists an event before delivery, preserves the
same ID and serialized event across retries, and considers it delivered only
after the defined positive Server acknowledgement. The Server stores enough
identity information to process duplicate deliveries safely.

Exactly-once delivery is not a system guarantee.

## Consequences

### Positive

- Events can survive transient network and process failures once the durable
  components are implemented.
- Ambiguous acknowledgements can be retried without corrupting Server state.

### Negative

- Duplicate requests are normal and every ingestion side effect must be
  idempotent or protected by deduplication.
- Durable buffering, retry scheduling, acknowledgement semantics, retention,
  and recovery add operational complexity.

## Alternatives considered

- **At-most-once direct delivery:** simpler, but loses events on outages or
  ambiguous responses.
- **Exactly-once delivery:** not credible across the local database, HTTP, and
  Server database boundary without substantially more coordination.

## Verification

- Event IDs remain stable across retry and restart tests.
- Server integration tests prove duplicate ingestion is safe.
- Cancellation and ambiguous-failure tests leave events recoverable.
- Documentation never claims exactly-once behavior.

## Related documents

- [Architecture reference](../ARD.md)
- [ADR 0003](0003-use-domain-events-as-integration-boundary.md)
- [Proposed ADR 0008](0008-use-sqlite-ef-core-agent-outbox.md)
- [Draft outbox specification](../../spec/track-02-agent-sqlite-outbox/SPEC.md)
