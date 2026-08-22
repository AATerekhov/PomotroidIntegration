# ADR 0005: Use built-in .NET dependency injection

- Status: Accepted
- Date: 2026-08-08
- Implementation: Implemented

## Context

Agent and Server need visible composition boundaries and testable constructor
dependencies. The project does not have requirements for a third-party IoC
container, runtime assembly scanning, or service location. Contracts must not
acquire an infrastructure dependency merely to share DTOs.

## Decision

Use `Microsoft.Extensions.DependencyInjection` in the executable projects.
Each functional module exposes focused `Add{ModuleName}` extension methods on
`IServiceCollection`, while `Program.cs` remains the application composition
root. Business code uses constructor injection.

Do not call `BuildServiceProvider` during registration, inject
`IServiceProvider` as a service locator, or add an IoC dependency to
`Pomotroid.Contracts`.

## Consequences

### Positive

- Composition remains explicit and uses the standard .NET hosting model.
- Modules can expose narrow registration surfaces without another container.
- Contracts stay transport- and infrastructure-independent.

### Negative

- Registrations must be maintained explicitly.
- Features unique to third-party containers are unavailable unless this
  decision is revisited for a concrete requirement.

## Alternatives considered

- **Third-party container:** adds dependency and concepts without a current
  capability gap.
- **Manual construction everywhere:** workable for small pure objects, but
  awkward for hosted services, logging, options, and application composition.
- **Service locator:** hides dependencies and weakens testability.

## Verification

- Executable composition roots call focused module registration methods.
- Business services receive dependencies through constructors.
- Searches find no registration-time `BuildServiceProvider` and no Contracts
  dependency on DI packages.

## Related documents

- [Agent composition root](../../src/Pomotroid.Agent/Program.cs)
- [Server composition root](../../src/Pomotroid.Server/Program.cs)
- [Architecture reference](../ARD.md)
