# Task Planning

## Decomposition

Create tasks only after the track enters Research or Approved. Each task must
have a bounded deliverable, exclusions, traceability, declared verification,
dependencies, work areas, concurrency class, and role.

Research tracks accept only `research` tasks. Approved tracks may use:

- `implementation` for product changes;
- `verification` for independent or cross-cutting evidence;
- `integration` for final composition and reconciliation;
- `research` for a bounded uncertainty inside the approved scope.

## Dependency and concurrency metadata

- `dependsOn`: earlier task numbers that must be complete before start.
- `workAreas`: repository-relative files, directories, or logical scopes likely
  to be changed. They are global to the repository, not local to a track.
  The helper stores a lexical `/`-separated canonical form, removes benign `.`
  and repeated separators, and rejects absolute paths, `..`, control characters,
  and drive/URI-like values containing `:`.
- `concurrency`: `isolated`, `shared-files`, `integration`, or `research`.
- `role`: `implementation`, `verification`, `integration`, or `research`.

Use `repository` as a conservative work area when the scope is not yet known.
Do not mark work isolated merely to increase concurrency.

Use only these role/concurrency combinations:

| Role | Allowed concurrency |
|---|---|
| `implementation` | `isolated`, `shared-files` |
| `verification` | `isolated`, `shared-files` |
| `integration` | `integration` |
| `research` | `research`, `isolated`, `shared-files` |

`isolated` permits parallel work only when declared work areas do not overlap.
`shared-files` is serialized against overlapping areas. `integration` is
serialized against every in-progress task and requires a recorded owner when
started. `research` is valid only for a research role; production changes are
prohibited by task scope and closeout review rather than inferred from path
names by the helper.

## Execution planning

`plan-track` validates one track's dependency DAG, rejects cycles, prevents
tasks from depending on later tasks, and groups tasks into waves. Tasks with
overlapping work areas are serialized inside that plan. At execution time,
`start-task` and `validate` additionally enforce conflicts across every active
track. Integration tasks are serialized after their dependencies. The
available-agent count is a cap, not a target.

The generated track README plan is the project plan. Do not add `PLAN.md`
unless the repository explicitly adopts a different convention.
