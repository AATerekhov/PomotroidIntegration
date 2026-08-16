# PomotroidIntegration Agent Guide

## Purpose and architecture

PomotroidIntegration connects the external Pomotroid desktop timer to server-side persistence and integrations. The system is split because Pomotroid exposes state only at `ws://127.0.0.1:1314/ws` on its Windows host:

- `Pomotroid.Agent`: .NET 10 Worker Service on Windows. Reads local Pomotroid state, derives meaningful lifecycle events, assigns stable event IDs, and sends events to the server over outbound HTTPS. It should eventually retry and buffer events durably.
- `Pomotroid.Contracts`: .NET 10 class library with transport-neutral shared contracts and event DTOs. Keep it free of infrastructure and business-application dependencies.
- `Pomotroid.Server`: .NET 10 ASP.NET Core application on Ubuntu 24.04. Authenticates and deduplicates incoming events, persists data, owns business logic, and hosts Notion and future integrations.
- Test projects mirror Agent and Server responsibilities.

Delivery is designed as at-least-once from Agent with idempotent processing on Server. Raw Pomotroid state is an input model; stable domain events are the integration boundary. Pomotroid itself and its source code are external and must not be modified in this repository.

## Architectural boundaries

- Keep the Windows Agent thin. Do not put Notion logic, analytics, database business rules, Telegram, or other server-side integrations there.
- Do not send every timer tick. Emit only meaningful lifecycle transitions.
- Put shared wire contracts in Contracts, not infrastructure implementations or service-specific business logic.
- Keep secrets and environment-specific values out of source control. Commit only safe defaults and examples.
- Prefer simple solutions until measured requirements justify complexity. Inspect existing code before adding abstractions, packages, or architectural layers.
- Do not change these boundaries without recording the reason in documentation.

## Engineering conventions

- Use the current .NET 10 target, nullable reference types, implicit usings where appropriate, and standard .NET naming and formatting.
- Use the built-in `Microsoft.Extensions.DependencyInjection` container in Agent and Server. Express module composition through focused `Add{ModuleName}` extension methods on `IServiceCollection`. Keep Contracts independent of IoC packages. Do not introduce another container provider without a documented, concrete requirement.
- Keep service registration in the composition root and module registration methods. Do not call `BuildServiceProvider` while registering services, inject `IServiceProvider` into business code, or use service location when constructor injection is possible.
- Keep types focused and dependencies directed inward. Prefer platform/BCL features; add a package only for a concrete need and document consequential choices.
- Use async APIs for I/O. Accept and propagate `CancellationToken` through asynchronous call chains; workers must stop promptly and gracefully. Avoid blocking async work with `.Result`, `.Wait()`, or unnecessary `Task.Run`.
- Use structured `ILogger` messages with useful event IDs and operational context. Do not log secrets, credentials, authorization headers, or unnecessarily sensitive payloads. Avoid noisy per-tick informational logs.
- Bind configuration through standard .NET configuration. Use environment variables, user secrets, or deployment secret stores for credentials. Never commit secrets, `.env` files, local settings, tokens, or production connection strings.
- Add deterministic unit tests for transition detection and business rules. Add integration tests at network, persistence, and authentication boundaries. Test cancellation, retries, duplicate delivery, reconnects, and malformed input where relevant.
- Design Agent-to-Server delivery for transient failure and at-least-once semantics. Event IDs must be stable across retries; Server processing must be idempotent. Do not claim durable delivery until a durable outbox exists.

## Instructions for future Codex sessions

Before changing code, read this file, `README.md`, `docs/architecture.md`, the solution/project files, and nearby tests. Confirm the target component and preserve its boundary. Make the smallest coherent change, avoid speculative infrastructure, update documentation when behavior or architecture changes, and run the relevant build and tests. Clearly distinguish implemented behavior from planned behavior in docs and handoffs.
