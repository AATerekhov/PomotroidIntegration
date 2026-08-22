# ADR 0007: Use dual-platform CI and manual delivery

- Status: Accepted
- Date: 2026-08-09
- Implementation: Planned

## Context

The Agent operates on Windows beside Pomotroid, while the Server targets Ubuntu
24.04. Building on only one operating system would leave the other supported
environment unverified. The project does not yet have deployment frequency or
operational requirements that justify containers or automatic deployment.

No GitHub Actions workflow or committed `global.json` currently implements this
decision.

## Decision

Use GitHub Actions with separately named Windows and Ubuntu jobs that restore,
build, and run the applicable .NET 10 tests. Produce platform-specific release
artifacts for `win-x64` Agent and `linux-x64` Server releases.

Stop automation after publishing release artifacts. Operators install and
verify explicit versions manually on the target machines. Do not introduce
Docker or automatic deployment until a concrete operational requirement
justifies a superseding decision.

## Consequences

### Positive

- Both supported operating systems remain visible in pull-request evidence.
- Manual deployment limits early operational complexity and accidental rollout.
- Release artifacts provide repeatable inputs for installation and rollback.

### Negative

- Installation, health verification, and rollback initially require operator
  actions.
- Platform-specific failures can lengthen CI.
- The repository must later document service installation and secure runtime
  configuration on both systems.

## Alternatives considered

- **Ubuntu-only CI:** does not validate the Agent's primary platform.
- **Windows-only CI:** does not validate the Server's primary platform.
- **Docker and automated deployment now:** adds infrastructure before the first
  deployable Server and delivery path exist.

## Verification

- CI contains independent Windows and Ubuntu required jobs.
- The repository pins the intended .NET 10 SDK feature band.
- Release output includes checksummed Windows Agent and Ubuntu Server artifacts.
- Delivery documentation records manual installation and rollback evidence.

## Related documents

- [Architecture reference](../ARD.md)
- [ADR 0002](0002-split-windows-agent-and-ubuntu-server.md)
