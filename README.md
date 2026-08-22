# PomotroidIntegration

PomotroidIntegration is a .NET 10 system that turns local
[Pomotroid](https://github.com/Splode/pomotroid) timer observations into stable
events for reliable server-side persistence and integrations.

> **Current status:** the Agent connects to Pomotroid, dispatches typed protocol
> messages, requests and validates a connection-scoped `getState` baseline, and
> writes rolling logs. Lifecycle transition detection, shared domain events,
> stable event IDs, remote delivery, durable buffering, Server persistence,
> authentication, and external integrations are not implemented.

## Components

- `Pomotroid.Agent` — Windows Worker Service running beside the loopback-only
  Pomotroid WebSocket.
- `Pomotroid.Contracts` — shared-contract class-library skeleton.
- `Pomotroid.Server` — Ubuntu-targeted ASP.NET Core application skeleton and
  future system of record.
- `Pomotroid.Agent.Tests` — deterministic tests for state validation and
  baseline connection lifecycle.

The complete current and target architecture is in
[docs/ARD.md](docs/ARD.md). Architectural rationale is preserved in the
[ADR index](docs/adr/README.md).

## Documentation harness

| Document | Purpose |
|---|---|
| [AGENTS.md](AGENTS.md) | Operating instructions for coding agents |
| [docs/ARD.md](docs/ARD.md) | Canonical architecture reference and implementation state |
| [docs/adr](docs/adr/README.md) | Immutable architecture decision records |
| [.agents/skills/manage-project-harness](.agents/skills/manage-project-harness/SKILL.md) | Version-controlled lifecycle, gates, planning, and validation workflow |
| [spec/README.md](spec/README.md) | Active tracks, execution plans, task state, and verification evidence |
| `README.md` | Human entry point, setup, and current status |

Architecture overviews, component diagrams, persistence boundaries, and
delivery strategy belong in the ARD rather than separate Markdown files.

## Local development

### Prerequisites

- .NET 10 SDK;
- Windows and a running Pomotroid instance for live Agent integration;
- Ubuntu 24.04 or an equivalent environment for future Server validation.

The existing Agent tests do not require Pomotroid or credentials.

### Configuration

`POMOTROID_WEBSOCKET_ENDPOINT` overrides the default
`ws://127.0.0.1:1314/ws` endpoint.

`POMOTROID_DATA_DIRECTORY` overrides the Agent data root, which defaults to
`%APPDATA%\com.splode.pomotroid\agent`. Rolling logs are written below its
`logs\` directory, roll daily and at 10 MiB, and are retained for 14 days.

The proposed SQLite outbox is not approved or implemented. Its unresolved
requirements are tracked in
[track 02](spec/track-02-agent-sqlite-outbox/SPEC.md).

### Build and test

```powershell
dotnet restore
dotnet build PomotroidIntegration.sln
dotnet test tests/Pomotroid.Agent.Tests/Pomotroid.Agent.Tests.csproj
```

## Repository structure

```text
PomotroidIntegration/
|-- src/
|   |-- Pomotroid.Agent/
|   |-- Pomotroid.Contracts/
|   `-- Pomotroid.Server/
|-- tests/
|   `-- Pomotroid.Agent.Tests/
|-- docs/
|   |-- ARD.md
|   `-- adr/
|-- .agents/
|   `-- skills/manage-project-harness/
|-- spec/
|-- AGENTS.md
`-- README.md
```

Never commit secrets or expose the Pomotroid loopback endpoint. Do not describe
delivery as durable until the accepted reliability requirements in the ARD are
implemented and verified.
