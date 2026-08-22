# ADR 0002: Split the Windows Agent and Ubuntu Server

- Status: Accepted
- Date: 2026-08-08
- Implementation: Partially implemented

## Context

Pomotroid exposes timer state only through
`ws://127.0.0.1:1314/ws` on the Windows workstation. A remote Ubuntu service
cannot reach this loopback endpoint. Persistence, integrations, and application
logic should not depend on a desktop session or require inbound access to the
workstation.

## Decision

Run `Pomotroid.Agent` beside Pomotroid on Windows and run
`Pomotroid.Server` on Ubuntu 24.04. The Agent observes local state and sends
meaningful events to the Server through outbound authenticated HTTPS. The
Server is the system of record and owns authentication, deduplication, business
persistence, application logic, and external integrations.

Do not expose the Pomotroid loopback WebSocket to the network and do not modify
the external Pomotroid application in this repository.

## Consequences

### Positive

- The loopback-only source can be observed without opening inbound workstation
  access.
- Persistence and integrations can run independently of the Windows session.
- Agent compromise and complexity are limited by keeping business concerns on
  the Server.

### Negative

- The system has two deployable processes and a network delivery boundary.
- Disconnections, version compatibility, authentication, retries, and
  deduplication must be designed explicitly.

## Alternatives considered

- **Run everything on Windows:** couples persistence and integrations to a
  workstation and desktop availability.
- **Connect Ubuntu directly to Pomotroid:** impossible without changing the
  loopback exposure and security posture.
- **Modify Pomotroid:** makes this repository depend on an external project's
  source and release lifecycle.

## Verification

- Agent functionality has no Server business or integration dependency.
- Server functionality does not connect to the local Pomotroid WebSocket.
- Deployment documentation produces separate Windows Agent and Ubuntu Server
  artifacts.

## Related documents

- [Architecture reference](../ARD.md)
- [ADR 0007](0007-use-dual-platform-ci-and-manual-delivery.md)
