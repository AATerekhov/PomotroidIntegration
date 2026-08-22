# Architecture Reference Document

## Document control

| Field | Value |
|---|---|
| System | PomotroidIntegration |
| Status | Living reference |
| Last updated | 2026-08-22 |
| Runtime | .NET 10 |
| Supported hosts | Windows Agent, Ubuntu 24.04 Server |

This Architecture Reference Document (ARD) is the canonical source for system
boundaries, architectural requirements, accepted decisions, planned topology,
and implementation status. `AGENTS.md` defines how coding agents operate,
`README.md` is the human entry point, and `spec/` defines approved delivery
tracks. Architectural information must not be duplicated in additional
Markdown files.

## Status vocabulary

- **Implemented** — source code and relevant verification exist.
- **Partially implemented** — only an identified subset exists.
- **Planned** — the direction is accepted but not implemented.
- **Proposed** — the decision is unresolved and does not authorize
  implementation.

## System context

Pomotroid is an external Windows desktop application. It exposes timer state
only through `ws://127.0.0.1:1314/ws`, so a remote service cannot observe it
directly. PomotroidIntegration uses a local Windows Agent to translate source
observations into stable events and a central Ubuntu Server to own durable
business state and integrations. The topology decision is recorded in
[ADR 0002](adr/0002-split-windows-agent-and-ubuntu-server.md).

```mermaid
flowchart LR
    subgraph Windows["Windows workstation"]
        P["Pomotroid\nexternal application"]
        A["Pomotroid.Agent\n.NET 10 Worker"]
        O[("SQLite delivery outbox\nproposed")]
        P -->|"local WebSocket\nimplemented"| A
        A -.->|"durable buffering\nproposed"| O
    end

    C["Pomotroid.Contracts\nshared event contracts\nplanned"]

    subgraph Ubuntu["Ubuntu 24.04 VM"]
        S["Pomotroid.Server\nASP.NET Core skeleton"]
        D[("PostgreSQL\nplanned")]
        N["Notion and future integrations\nplanned"]
        S -.-> D
        S -.-> N
    end

    A -.->|"authenticated HTTPS\nat-least-once, planned"| S
    C -.->|"project reference"| A
    C -.->|"project reference"| S
```

The workstation accepts no inbound Server connection. The Pomotroid loopback
endpoint must not be exposed to the network, and this repository must not
modify Pomotroid source code.

## Current implementation

### Pomotroid.Agent — partially implemented

Implemented behavior:

- typed `ClientWebSocket` transport for the configured local endpoint;
- polymorphic deserialization of modelled Pomotroid messages;
- cancellation-aware hosted listener and reconnect loop;
- one `getState` request after each successful connection;
- deterministic validation of timer-state invariants;
- process-local, connection-scoped baseline synchronization and invalidation;
- structured application logging through `ILogger<T>`;
- rolling Serilog files under the Agent data directory.

Not implemented:

- lifecycle transition detection;
- shared domain events and stable event IDs;
- authenticated Server delivery and acknowledgement handling;
- retry scheduling and durable local buffering.

An accepted `state` response is only an observation baseline. It is not a
domain event, must not be forwarded or persisted as a timer tick, and does not
prove that a transition happened while the Agent was offline. Invalid input
must not replace the last valid baseline or stop the Worker.

### Pomotroid.Contracts — skeleton

The project is referenced by Agent and Server but does not yet contain stable
event DTOs. Raw Pomotroid transport types remain inside the Agent. Contracts
must remain independent of EF Core, HTTP clients, IoC packages, and
integration-specific business logic.

### Pomotroid.Server — skeleton

The project is an ASP.NET Core application with a Contracts reference.
Authentication, ingestion, deduplication, PostgreSQL persistence, business
logic, health behavior, background processing, and external integrations are
not implemented.

### Verification — partially implemented

`Pomotroid.Agent.Tests` covers timer-state invariants, preservation of the last
valid baseline, initial state acquisition, disconnect invalidation, and
reconnect synchronization. There is no Server test project yet.

## Architectural requirements

### AR-001 — Component ownership

- The Agent owns source connectivity, protocol interpretation, observation
  synchronization, transition detection, stable event identity, and outbound
  delivery concerns.
- Contracts owns only stable, transport-neutral DTOs shared across the process
  boundary.
- The Server owns Agent authentication, ingestion, deduplication, authoritative
  business persistence, application logic, and integrations.
- Notion, Telegram, analytics, and Server database business rules must not be
  placed in the Agent.

### AR-002 — Dependency direction

```text
Pomotroid.Agent  ──> Pomotroid.Contracts <── Pomotroid.Server
```

- Agent and Server must not reference each other.
- Contracts must not reference either executable project or infrastructure
  packages.
- Test projects may reference only the components they verify.

### AR-003 — Event boundary

Decision record: [ADR 0003](adr/0003-use-domain-events-as-integration-boundary.md).

- Pomotroid messages and timer snapshots are source observations, not shared
  domain contracts.
- The Agent must emit only meaningful lifecycle transitions, never every timer
  tick.
- Shared events must carry stable identity and a version or type sufficient for
  compatible processing.
- A baseline acquisition must not itself emit an event.

### AR-004 — Reliability

Decision record: [ADR 0004](adr/0004-use-at-least-once-delivery.md).

- The delivery model is at-least-once with idempotent Server processing.
- Event IDs and canonical payload bytes must remain unchanged across retries.
- The Server must make duplicate ingestion safe before invoking side effects.
- Retry behavior must be bounded, cancellation-aware, and backed off.
- Exactly-once delivery is not a supported claim.
- Durable delivery must not be claimed until restart, outage, ambiguous
  acknowledgement, cancellation, and duplicate-delivery tests pass.

### AR-005 — Composition

Decision record:
[ADR 0005](adr/0005-use-built-in-dotnet-dependency-injection.md).

- Agent and Server use `Microsoft.Extensions.DependencyInjection`.
- Executable projects are composition roots.
- Functional modules expose focused `Add{ModuleName}` registration methods.
- Business code uses constructor injection.
- Registration must not call `BuildServiceProvider` or introduce service
  location.

### AR-006 — Asynchronous execution

- I/O APIs must be asynchronous and accept a `CancellationToken` where
  cancellation is meaningful.
- Hosted services must stop promptly and leave durable work recoverable.
- `.Result`, `.Wait()`, unnecessary `Task.Run`, hot loops, and noisy per-tick
  informational logging are prohibited.

### AR-007 — Configuration and secrets

- Environment-specific configuration uses standard .NET configuration.
- Credentials use environment variables, user secrets, or protected deployment
  secret stores.
- Tokens, authorization headers, private keys, production connection strings,
  `.env` files, and real private infrastructure identifiers must not be
  committed or logged.
- Public examples must contain unmistakably synthetic values.

## Data and persistence

### Server persistence — accepted, planned

The Server will use PostgreSQL with Entity Framework Core for authoritative
business state, accepted event IDs, and deduplication records. Schema changes
must use source-controlled migrations. PostgreSQL provisioning, backup,
migration ownership, and operational monitoring must be defined before the
first deployable Server release. See
[ADR 0006](adr/0006-use-postgresql-and-ef-core-on-server.md).

Contracts must not depend on EF Core. Agent business persistence is prohibited.

### Agent delivery outbox — proposed

The current proposal is a file-based SQLite outbox accessed through EF Core and
registered as a focused Agent module. Its database would live directly under
the resolved Agent data directory and would contain stable event identity,
canonical payload bytes, attempt scheduling, and delivery state only. See
[ADR 0008](adr/0008-use-sqlite-ef-core-agent-outbox.md).

The proposal remains blocked from implementation while [Track 02](../spec/track-02-agent-sqlite-outbox/SPEC.md)
is Draft. Track 02 formally depends on [Track 03](../spec/track-03-lifecycle-events-contracts/SPEC.md),
which must first implement the lifecycle state machine and shared event
contracts. That dependency does not resolve the separate Server
acknowledgement gate. Before Track 02 approval, the project must define:

- the exact positive Server acknowledgement;
- retryable and permanent outcomes;
- migration application ownership;
- delivered-record retention and cleanup;
- disk-full, corruption, and database-unavailable behavior.

Raw Pomotroid state, baselines, credentials, authorization headers, analytics,
and Server business data must never be stored in the outbox.

## Runtime flows

### Implemented local observation

1. The Agent connects to the configured local Pomotroid WebSocket.
2. It marks its baseline unsynchronized and requests `getState`.
3. It deserializes and validates the response.
4. A valid response synchronizes the current connection baseline.
5. A disconnect invalidates synchronization and starts the reconnect loop.

### Target event delivery

1. The Agent derives a meaningful lifecycle event from synchronized
   observations.
2. It assigns a stable ID and serializes the canonical shared contract.
3. A future durable outbox persists the event before the first send.
4. The Agent sends the stored representation over authenticated HTTPS.
5. The Server authenticates, deduplicates, persists, and returns the defined
   acknowledgement.
6. The Agent records delivery only after the positive acknowledgement.
7. Server-owned application logic and integrations process accepted events.

Steps 1-7 of target delivery are not implemented. Step 3 is additionally
Proposed rather than Accepted.

## Delivery tracks

- [Track 03 — Lifecycle State Machine and Shared Event Contracts](../spec/track-03-lifecycle-events-contracts/SPEC.md)
  is Draft. It owns transition rules, stable event creation, and the shared
  contract boundary; it does not own persistence or remote delivery.
- [Track 02 — Agent SQLite Durable Outbox Processing](../spec/track-02-agent-sqlite-outbox/SPEC.md)
  is Draft and declares Track 03 as a prerequisite. It remains additionally
  blocked on exact Server acknowledgement semantics and the unresolved
  operational decisions listed above.

## Local files and observability

The Agent data root defaults to
`%APPDATA%\com.splode.pomotroid\agent` and may be overridden with
`POMOTROID_DATA_DIRECTORY`. Operational state must not be written beside the
executable or into an arbitrary working directory.

Implemented logs are stored below `logs\`, roll daily and at 10 MiB, and are
retained for 14 days. Application services depend on `ILogger<T>`; direct
Serilog composition remains at the application boundary. Logs must not contain
credentials or unnecessarily sensitive protocol payloads.

## Deployment and delivery

The accepted delivery approach is recorded in
[ADR 0007](adr/0007-use-dual-platform-ci-and-manual-delivery.md):

- GitHub Actions with separate Windows and Ubuntu jobs;
- restore, Release build, and applicable tests on both platforms;
- a committed .NET 10 SDK feature-band pin;
- checksummed `win-x64` Agent and `linux-x64` Server release artifacts;
- manual operator-controlled installation, health verification, and rollback;
- no Docker or automatic deployment until a measured requirement justifies it.

This approach is Planned. The repository does not yet contain its workflows or
`global.json`. Runtime secrets remain on target machines and must not be
embedded in workflows or public artifacts.

## Architecture decision records

Consequential choices and their rationale are preserved as immutable records in
the [ADR index](adr/README.md). Accepted ADRs constrain new work even when their
implementation remains Planned. Proposed ADRs do not authorize implementation.
When a choice changes, add a superseding ADR rather than rewriting an accepted
record.

## Verification matrix

| Change scope | Minimum evidence |
|---|---|
| Documentation only | `git diff --check` and valid relative links |
| Agent | Solution build and `Pomotroid.Agent.Tests` |
| Contracts | Solution build and tests for every affected implemented consumer |
| Server | Solution build and relevant Server tests; create a test project with the first testable behavior |
| Harness structure | `python -B .agents/skills/manage-project-harness/scripts/harness_workflow.py validate .` |
| Persistence | Real-provider integration tests and reproducible migrations |
| Delivery semantics | Retry, restart, cancellation, acknowledgement, and duplicate-ingestion tests |

## Maintenance rules

- Update this ARD when a boundary, architectural requirement, decision status,
  implementation state, topology, persistence choice, security constraint, or
  delivery model changes.
- Update `README.md` only for the human-facing overview, setup, and current
  status.
- Update `AGENTS.md` only for agent operating instructions and verification
  workflow.
- Use `spec/` for approved feature scope, requirements, acceptance criteria,
  tasks, and verification evidence.
- Do not create another architecture overview, component-communication, or
  CI-strategy Markdown file. Extend this document and add or supersede a focused
  ADR when architectural rationale changes.
