# Architecture

This document records the intended component boundaries and reliability model. It is a direction for incremental implementation, not a statement that the components already exist.

## Deployment topology and boundaries

Pomotroid is an external desktop application and exposes state only at `ws://127.0.0.1:1314/ws`. The application components target .NET 10. `Pomotroid.Agent` therefore runs on the same Windows workstation. It makes an outbound HTTPS connection to `Pomotroid.Server`, which runs on an Ubuntu 24.04 VM. No inbound connection to the workstation and no modification of Pomotroid are required.

The Agent owns only edge concerns: local WebSocket connectivity, raw-message
parsing, `getState` baseline acquisition and validation, lifecycle transition
detection, stable event identity, and reliable forwarding. A valid `state`
response is an in-memory observation baseline; it is not a server event and
must not be persisted or forwarded as a timer tick. The implemented baseline is
process-local, is marked unsynchronized on connect and disconnect, and becomes
usable only after a valid `state` response for the current connection. Invalid
protocol input is rejected without replacing the last valid baseline or
stopping the Worker.
The Agent does not own persistence business rules, analytics, Notion behavior,
or other external integrations.

The Server is the system of record and owns authentication, deduplication, persistence, application logic, and integrations. `Pomotroid.Contracts` defines the stable, transport-neutral event boundary shared by both processes without depending on their infrastructure.

## Module composition and IoC

Agent and Server use the built-in `Microsoft.Extensions.DependencyInjection` container. Each functional module groups its registrations in an explicit `Add{ModuleName}` extension method on `IServiceCollection`; the executable project remains the composition root. This keeps module boundaries visible without adding a third-party container or runtime assembly scanning. `Pomotroid.Contracts` has no IoC dependency.

The provider may be reconsidered only when a concrete requirement cannot be met by the built-in container. Business code uses constructor injection and must not use `IServiceProvider` as a service locator.

## Persistence and ORM

`Pomotroid.Server` will use Entity Framework Core with PostgreSQL for persistence and server-side deduplication data. Persistence remains a Server responsibility; `Pomotroid.Agent` and `Pomotroid.Contracts` must not depend on Entity Framework Core. The schema and migration strategy will be selected when server persistence is implemented.

## Agent local files and logging

The Agent needs the locally running Pomotroid WebSocket provider and is operated
alongside that desktop application. Its default local-data root is therefore
its dedicated subdirectory in Pomotroid's Windows roaming application-data
directory, `%APPDATA%\\com.splode.pomotroid\\agent`, rather than the Agent
executable or current working directory. The root may be overridden with
`POMOTROID_DATA_DIRECTORY` for testing or non-standard installs.

The implemented Agent logging module uses Serilog while application services
continue to depend on `Microsoft.Extensions.Logging.ILogger<T>`. Logs are written
to `logs\\pomotroid-integration-<date>.log` beneath the data root, roll daily and
at 10 MiB, and are retained for 14 days. Logs must not contain credentials,
authorization headers, or unnecessarily sensitive protocol payloads.

The durable Agent outbox remains planned. Its future SQLite `.db` file must use
the same Agent data root; it must not be written to the executable or working
directory. This placement does not change the boundary: its contents are only
a delivery buffer, while business persistence remains a Server responsibility.

## Proposed event flow

1. Pomotroid sends frequent raw state snapshots to its local WebSocket.
2. The Agent deserializes a raw Pomotroid state model.
3. The Agent compares observations and emits only meaningful lifecycle events, such as a work round starting, pausing, resuming, or completing. Exact event types will be decided with tests during implementation.
4. Each event receives an ID that remains unchanged across delivery attempts.
5. The Agent sends the event to the Server over authenticated HTTPS.
6. The Server uses the event ID to reject or safely replay duplicates, persists accepted data, then invokes application and integration logic.

Raw state snapshots are source-specific observations, not shared domain events. Keeping that distinction prevents timer ticks and Pomotroid's wire format from becoming the Server's business API.

## Reliability model

The target is **at-least-once delivery plus idempotent server processing**. Network errors and ambiguous acknowledgements mean the Agent may send an event more than once. Stable IDs and a durable server-side deduplication record must make this safe.

Initially, transition logging can be developed without remote delivery. A later Agent milestone will add a lightweight durable outbox backed by a file-based SQLite database. Its database file will be stored in the Agent data directory, `%APPDATA%\\com.splode.pomotroid\\agent` by default. The Agent will persist an event before sending, retain it through process or network failures, and remove or mark it delivered only after acknowledgement. This is planned, not implemented; schema and retention details should wait for concrete requirements.

Cancellation, reconnect behavior, retry backoff, malformed input, duplicate events, and restart recovery must be testable. Retries should be bounded/backed off so outages do not create tight loops or log floods.

## Architectural decision rule

Keep the design simple and inspect existing implementation before adding abstractions. If a future change moves responsibility across these component boundaries or introduces consequential infrastructure, record the reason here or in a focused decision document.
