# PomotroidIntegration Agent Guide

## Start here

This file is the repository harness for coding agents. Keep it short and
operational. Architecture belongs in `docs/ARD.md`; architectural rationale
belongs in `docs/adr/`; feature scope and acceptance criteria belong in
`spec/`.

Before changing files, read in this order:

1. `AGENTS.md`.
2. `README.md` for current public status and local setup.
3. `docs/ARD.md` for boundaries, requirements, implementation state, and
   verification expectations.
4. Relevant Accepted records from `docs/adr/`.
5. `spec/spec-state.json` and the relevant active `SPEC.md` or task files.
6. `.agents/skills/manage-project-harness/SKILL.md` when the request changes
   backlog, tracks, task state, execution planning, architecture gates, or
   workflow structure.
7. `.agents/skills/manage-bounded-agent-run/SKILL.md` when the request defines
   a timebox or stop conditions, repeated attempts are failing without new
   information, or a bounded runtime summary is required.
8. Affected project files, source, and nearby tests.

If these sources disagree, do not guess. Reconcile the conflict in the same
change or request a decision when intent is unclear. Code and tests establish
current behavior; Accepted ADRs constrain architectural direction; an Approved
SPEC authorizes its stated delivery scope. A Draft or Research SPEC does not
authorize production implementation and cannot silently override an Accepted
ADR.

## Repository map

```text
src/                 product source
tests/               component tests
docs/ARD.md           canonical architecture reference
docs/adr/             immutable architecture decision records
spec/                 specification workflow and traceable tasks
.agents/skills/       version-controlled repository workflow
README.md             human entry point and current status
```

Do not create additional architecture overview, component-communication,
delivery-strategy, or decision-summary Markdown files. Update `docs/ARD.md` and
add or supersede a focused ADR instead.

## Skill routing

- Use `$manage-project-harness` for repository-level delivery state: backlog,
  SPECs, architecture gates, dependency planning, task transitions,
  verification evidence, and archival.
- Use `$manage-bounded-agent-run` to bound one execution session: apply a
  declared timebox, evaluate stop conditions, detect the same failure without
  repository progress, and report a concise runtime summary when needed.
- The skills may be used together. Codex remains the host/orchestrator; the
  bounded-run skill is an execution policy, not a second agent loop.
- Ending a bounded run does not by itself complete, block, or otherwise mutate
  a project-harness task. Apply project task transitions separately and only
  when their evidence and authorization rules are satisfied.

## Hard guardrails

- Preserve the Agent / Contracts / Server ownership and dependency direction
  defined in `docs/ARD.md`.
- Keep raw Pomotroid wire models in the Agent. A `getState` response is a local
  observation baseline, not a shared event.
- Emit meaningful lifecycle transitions only; never forward every timer tick.
- Keep Contracts transport-neutral and free of infrastructure packages.
- Keep Server business persistence and external integrations out of the Agent.
- Preserve stable event IDs across retries. The target is at-least-once delivery
  with idempotent Server processing, never an exactly-once claim.
- Do not implement the SQLite outbox while its ADR is Proposed or track 02 is
  Draft.
- Use .NET 10, nullable reference types, standard .NET DI, constructor
  injection, async I/O, and propagated cancellation.
- Do not call `BuildServiceProvider` during registration, use service location,
  block async work, or introduce unnecessary `Task.Run`.
- Never commit or log secrets, tokens, authorization headers, private keys,
  production connection strings, `.env` files, or sensitive payloads.

## Work loop

### Inspect

1. Run `git status --short` and preserve unrelated user changes.
2. Identify the affected component and governing ARD requirements/ADRs.
3. Confirm specification status when work belongs to a track.
4. Inspect existing implementation and tests before adding abstractions or
   packages.

### Change

- Make the smallest coherent change.
- Preserve dependency direction and component ownership.
- Add deterministic tests with behavior changes.
- Update `README.md` only when human-facing status or setup changes.
- Update `docs/ARD.md` when architecture or implementation state changes.
- Add an ADR for a consequential choice; supersede rather than rewrite an
  Accepted record.
- Use `$manage-project-harness` for structural changes under `spec/`, track
  planning, task state, and architecture gates.
- Use `$manage-bounded-agent-run` when execution has an explicit runtime bound,
  repeated failures need a stopping rule, or the user asks for a runtime
  summary.
- Keep dependency waves and recommended agent concurrency in the track
  `README.md`; do not create a separate `PLAN.md`.

### Verify

| Scope | Minimum verification |
|---|---|
| Documentation | `git diff --check` and relative-link validation |
| Agent | `dotnet build PomotroidIntegration.sln` and `dotnet test tests/Pomotroid.Agent.Tests/Pomotroid.Agent.Tests.csproj` |
| Contracts | Solution build and tests for every affected implemented consumer |
| Server | Solution build and relevant Server tests; add a test project with the first testable behavior |
| Harness structure | `python -B .agents/skills/manage-project-harness/scripts/harness_workflow.py validate .` |

Broaden verification for cross-component, persistence, authentication, or
delivery changes. Report failed or skipped checks and their impact.

## Architecture change rule

Create or supersede an ADR when changing:

- component ownership or dependency direction;
- a cross-process contract;
- delivery guarantees, acknowledgement semantics, or idempotency;
- persistence technology, schema ownership, or migration ownership;
- authentication, secrets, or trust boundaries;
- supported platforms, deployment topology, CI, or release strategy;
- a consequential infrastructure dependency or cross-cutting pattern.

Local refactors, isolated fixes, test additions, and reversible implementation
details normally require only code/tests and, if status changes, an ARD update.

## Completion

Before handing work back:

- inspect the final diff;
- confirm only intended files changed;
- run scope-appropriate verification;
- synchronize tests, README status, ARD state, ADR links, and SPEC traceability
  where relevant;
- distinguish implemented, planned, and proposed behavior;
- do not infer permission to commit, push, deploy, or contact external services.
