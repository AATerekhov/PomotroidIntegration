# Specification Workflow

<!-- manage-spec-workflow:v1 -->

`spec/` is this project's control surface for specification-driven delivery. It contains active specifications, their traceable tasks, the unapproved limitations backlog, machine-readable state, and immutable archives.

## Rules

1. Capture unapproved limitations in `backlog.md` without implementation plans.
2. Create and agree a track `SPEC.md` before adding tasks.
3. Treat `SPEC.md` as the source of truth and keep task traceability current.
4. Complete a task only after recording verification evidence or a concrete not-applicable rationale.
5. Keep only active tracks in this root and archive completed, paused, or superseded tracks as whole directories.
6. Do not infer permission to commit or push from task completion.

## Current State

Read `spec-state.json` before making structural changes. Use the `manage-spec-workflow` helper to maintain numbering and validate consistency.
