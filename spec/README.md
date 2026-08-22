# Project Delivery Harness

<!-- manage-project-harness:v2 -->

`spec/` is this project's version-controlled state for governed delivery. It
contains active specifications, dependency-aware tasks, generated execution
plans, verification evidence, the unapproved limitations backlog, and immutable
archives. Reusable procedure and deterministic automation live in
[`$manage-project-harness`](../.agents/skills/manage-project-harness/SKILL.md).

## Rules

1. Capture unapproved limitations in `backlog.md` without implementation plans.
2. Create and agree a track `SPEC.md` before adding tasks.
3. Classify architecture impact before approving a track; governing ADRs must
   be Accepted before production implementation.
4. Treat `SPEC.md` as the source of truth and keep task traceability current.
5. Declare task dependencies, work areas, concurrency class, and role before
   execution; keep the generated plan in the track `README.md`.
6. Complete a task only after recording verification evidence or a concrete
   not-applicable rationale.
7. Keep only active tracks in this root and archive completed, paused, or
   superseded tracks as whole directories.
8. Do not infer permission to commit or push from task completion.

## Current State

Read `spec-state.json` before making structural changes. Use the
`$manage-project-harness` helper to maintain numbering, architecture gates,
dependency waves, task readiness, and structural consistency. A separate
`PLAN.md` is not part of this workflow.
