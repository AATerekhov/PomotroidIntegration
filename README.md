# PomotroidIntegration

PomotroidIntegration is a .NET 10 integration that will turn local [Pomotroid](https://github.com/Splode/pomotroid) timer state into reliable server-side events for persistence, Notion, and future services.

> **Status:** the .NET 10 solution and the Agent, Contracts, and Server project skeletons exist. Agent connects through a typed Pomotroid WebSocket client, requests and validates an in-memory `getState` baseline after every connection, dispatches received messages by type, and writes operational logs to the Pomotroid application-data folder; lifecycle transition detection, delivery, persistence, authentication, and external integrations are not implemented.

## The problem

Pomotroid publishes its live timer state through a WebSocket at `ws://127.0.0.1:1314/ws`. Because that endpoint listens on loopback, an application on a remote Ubuntu VM cannot connect to it. A small Agent must run on the same Windows workstation, translate frequent raw state updates into meaningful events, and send those events to a central Server.

The Windows component stays deliberately thin. Centralizing persistence, business rules, and external integrations on the Ubuntu VM makes them easier to operate, secure, extend, and back up without coupling them to a particular desktop session.

## Architecture

```mermaid
flowchart LR
    subgraph Windows["Windows workstation"]
        P["Pomotroid\nexternal application"]
        A["Pomotroid.Agent\n.NET 10 Worker Service"]
        P -->|"WebSocket\nlocalhost:1314/ws"| A
    end

    C["Pomotroid.Contracts\nshared event DTOs"]

    subgraph Ubuntu["Ubuntu 24.04 VM"]
        S["Pomotroid.Server\n.NET 10 / ASP.NET Core"]
        D[("Persistence\nplanned")]
        N["Notion integration\nplanned"]
        S --> D
        S --> N
    end

    A -->|"Outbound HTTPS\nplanned"| S
    C -.->|"referenced by"| A
    C -.->|"referenced by"| S
```

- **Pomotroid.Agent** — .NET 10 Windows Worker Service with a registered `ClientWebSocket`-based Pomotroid client and rolling file logging. State observation, lifecycle transition detection, stable event IDs, and eventual retry through a durable local outbox remain planned. It must not send every timer tick.
- **Pomotroid.Contracts** — .NET 10 class library skeleton for transport-neutral shared event contracts. It must contain neither infrastructure nor integration-specific business logic.
- **Pomotroid.Server** — .NET 10 ASP.NET Core application skeleton for Ubuntu 24.04. It is planned to authenticate Agent requests, deduplicate and persist events in PostgreSQL through Entity Framework Core, run business logic, and own Notion and future integrations.

Agent and Server use the built-in `Microsoft.Extensions.DependencyInjection` container. Functional modules expose focused `Add{ModuleName}` extension methods on `IServiceCollection`; Contracts remains independent of the IoC container.

### Dependency-injection convention

Keep a DI module's public contracts (for example, `I…` interfaces) at the
module root. Put concrete implementations registered with DI in that module's
`Implementation/` subdirectory and matching `.Implementation` namespace.
Register those abstractions and implementations only in the module's focused
`Add{ModuleName}` extension method or the application composition root. Do not
use service location or construct a `ServiceProvider` during registration.

More detail is in [docs/architecture.md](docs/architecture.md). The selected GitHub Actions and manual delivery approach is recorded in [docs/ci-and-delivery.md](docs/ci-and-delivery.md).

## Planned milestones

1. **Repository context and project skeletons (current):** .NET 10 solution, Agent, Contracts, Server, documentation, and safe ignore rules.
2. **Local observation:** Pomotroid -> `ClientWebSocket` -> Agent -> deserialize and validate `getState` baseline -> later log meaningful transitions. No Server or Notion work is required for this milestone.
3. **Shared event boundary:** define stable event contracts and transition behavior with tests.
4. **Server ingestion:** authenticated HTTPS API, deduplication, persistence, and idempotent processing.
5. **Reliable delivery:** Agent retry policy and lightweight durable local outbox backed by a file-based SQLite database in Pomotroid's application-data directory.
6. **Integrations:** Notion first; other server-side integrations only as requirements emerge.

Milestone 2 is **partially implemented**: the typed WebSocket transport, message-listening loop, type-specific protocol-message dispatch, and validated process-local `getState` baseline exist. Lifecycle transition detection and transition logging do not. Milestones 3-6 are **not implemented**.

## Local development

### Prerequisites

- .NET 10 SDK
- Windows for running the future Agent against Pomotroid
- Pomotroid with its local WebSocket enabled/running for Agent integration work
- Ubuntu 24.04, a VM/container equivalent, or cross-platform local hosting for future Server validation

No credentials are needed for the current Agent logging and local-observation state.

### Agent configuration

The Agent reads its `POMOTROID_WEBSOCKET_ENDPOINT` setting from
`appsettings.json`; it defaults to `ws://127.0.0.1:1314/ws`. The same environment
variable overrides the file setting when a different local Pomotroid WebSocket
endpoint is needed.

### Agent local data and logging

The Agent is coupled to a locally installed Pomotroid WebSocket provider, so its
local operational files default to its dedicated subdirectory in Pomotroid's
user data directory: `%APPDATA%\\com.splode.pomotroid\\agent`. Set
`POMOTROID_DATA_DIRECTORY` to override that root.

The implemented Serilog file sink writes logs to
`%APPDATA%\\com.splode.pomotroid\\agent\\logs\\pomotroid-integration-<date>.log`.
It rolls daily and when a file reaches 10 MiB, and retains files for 14 days.
Application code continues to use `ILogger<T>`; only the composition root depends
on Serilog.

The future durable outbox database is not implemented. When it is added, its
`.db` file must be stored directly under this same Agent directory (by default,
`%APPDATA%\\com.splode.pomotroid\\agent`) and not in the Agent executable or
working directory.

### Build and test

```powershell
dotnet restore
dotnet build
dotnet test
```

The Agent test project validates timer-state invariants and the `getState` baseline lifecycle with a fake WebSocket client; it does not require a running Pomotroid process.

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
|   |-- architecture.md
|   `-- ci-and-delivery.md
|-- AGENTS.md
`-- README.md
```

The `src/` projects and the focused Agent test project are present. Server tests are planned.

## Security and reliability principles

- Never commit secrets. Use environment variables, .NET user secrets, or the deployment platform's secret store.
- Use HTTPS for Agent-to-Server traffic and authenticate every Agent request.
- Do not expose the Pomotroid loopback WebSocket to the network.
- Do not log tokens, credentials, authorization headers, or sensitive configuration.
- Target at-least-once delivery with stable event IDs and server-side idempotency; duplicates are expected and must be safe.
- Do not describe events as durably delivered until local outbox persistence is implemented and verified.

## Future integrations

Notion is the first planned server-side integration. Telegram and other consumers may be added later, but integrations belong on the Server and are not yet implemented.
