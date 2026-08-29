# Harness Lifecycle

## State model

Use this progression:

```text
backlog -> draft -> research (optional) -> approved -> implemented -> archive
                                           \-> paused/superseded -> archive
```

- `draft`: scope is incomplete or under review; no tasks are allowed.
- `research`: only bounded tasks with role `research` are authorized.
- `approved`: production implementation inside the SPEC scope is authorized.
- `implemented`: every task is complete and verified.
- `paused` and `superseded`: close the active track without claiming delivery.

Human agreement remains required for transitions to Research or Approved. The
helper enforces structural gates but cannot decide that stakeholders agree.

## Operation sequence

1. Read `spec-state.json`. Migrate schema v1, v2, or v3 to v4 before a
   structural mutation, then validate. Validate v4 directly; do not mutate a
   legacy harness during a read-only request.
2. Capture an unapproved limitation in `backlog.md`, or create a Draft track.
3. Complete and review the SPEC.
4. Declare prerequisite tracks, classify architecture impact, and settle
   governing decisions.
5. Enter Research for bounded investigation or Approved for implementation.
   Approval requires every prerequisite track to be Implemented.
6. Create traceable tasks, generate the execution plan, then execute ready work.
7. Record verification per task and complete all tasks.
8. Reconcile README/ARD/ADR implementation state.
9. Mark the track Implemented and archive it as a whole.

`archive-track` preserves local Markdown link targets by rebasing affected
relative links across the move. It validates the prospective archive and the
persisted state as one operation; a detected move, write, save, or validation
failure restores the original directory, documents, and workflow state.

Do not reopen archives. Resume work through a new linked track. Archive edits
are limited to explicit metadata, link, or typo repair.
Before closing or archiving a track, block or complete every `in-progress`
task; terminal snapshots may not claim that work is still executing.

## State safety

Schema v4 state carries a monotonic `revision` and omits language metadata.
Track documents and numbered tasks are English files at the track root; mirror
language directories are not supported. Every state mutation compares
the loaded revision with the persisted revision and writes the next revision by
atomic replacement. All CLI commands hold one cross-process lock for their
entire operation; lock acquisition times out after 10 seconds. Treat a lock
timeout or stale-revision error as a failed command, reload state, and retry.

Archived validation preserves legacy v1 document structure while still
requiring valid identity, terminal status, README/SPEC, exact task-file
membership, and verification evidence for completed tasks.
