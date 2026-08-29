---
name: manage-project-harness
description: Manage a repository delivery harness spanning AGENTS.md, architecture records, specifications, dependency-aware tasks, execution waves, verification, and archival. Use when initializing or validating the harness; changing backlog, tracks, task state, or architecture gates; planning task order or agent concurrency; executing an approved track; or closing documented work. Do not treat workflow state as permission to commit, push, deploy, or make unrelated changes.
---

# Manage Project Harness

Run repository work through one traceable lifecycle while keeping project facts
in version-controlled repository documents.

## Start safely

1. Read the repository `AGENTS.md` and preserve its project-specific rules.
2. Read `spec/spec-state.json`, then run `scripts/harness_workflow.py validate .`
   before a structural workflow change.
3. Treat `AGENTS.md`, ARD, ADRs, SPECs, tasks, code, and tests according to the
   roles in [document-contract.md](references/document-contract.md).
4. Preserve unrelated user changes and archived tracks.
5. Do not infer authorization for implementation from a Draft or Research
   specification, or for Git/external actions from task completion.

Use the helper for state transitions and generated indexes. Edit substantive
requirements, decisions, implementation, and verification evidence directly.

## Choose the workflow mode

- For backlog, specification, status, and archive operations, read
  [lifecycle.md](references/lifecycle.md).
- When a change can affect system boundaries, dependencies, cross-process
  contracts, persistence, delivery guarantees, security, or deployment, read
  [architecture-gates.md](references/architecture-gates.md).
- Before decomposing or ordering work, read
  [task-planning.md](references/task-planning.md).
- When starting, blocking, completing, integrating, or closing tasks, read
  [execution-and-closeout.md](references/execution-and-closeout.md).

## Core invariants

- `SPEC.md` owns scope, requirements, constraints, and acceptance criteria.
- An Accepted ADR constrains direction; supersede it instead of rewriting it.
- ADRs contain decision state only; mutable implementation state belongs in the
  ARD.
- A track cannot become Approved until its architecture impact is classified
  every governing ADR is Accepted, and every declared prerequisite track is
  Implemented.
- One task lives in one numbered file and has declared dependencies, work
  areas, concurrency class, role, and verification.
- Task role and concurrency must use the supported combinations. Starting work
  is allowed only in Research or Approved and must not conflict with an
  in-progress task in any active track. Integration work requires a recorded
  owner.
- `plan-track` calculates a dependency-safe execution plan; it does not launch
  agents. Delegate only when the user and host policy authorize delegation.
- Complete a task only after its `## Verification` section contains evidence or
  an explicit not-applicable rationale.
- Commit, push, PR, deployment, and external mutations require their own user
  authorization.

## Helper interface

Run:

```text
python .agents/skills/manage-project-harness/scripts/harness_workflow.py --help
```

The helper supports initialization, v1-to-v2 migration, validation, backlog
capture, track creation, inter-track prerequisite management and status
changes, architecture classification, task creation, dependency planning, task
start/block/complete transitions, backlog promotion, and archive operations.

The helper serializes commands with a bounded cross-process lock and protects
state updates with a revision check plus atomic replacement. On a lock timeout
or stale revision, reload the state and retry the whole command.

Always run `validate .` after structural operations. While changing this skill,
also run the Skill Creator `quick_validate.py` and exercise the changed helper
commands in a temporary fixture repository.
