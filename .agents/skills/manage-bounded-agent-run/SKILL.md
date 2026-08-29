---
name: manage-bounded-agent-run
description: Manage one bounded coding-agent execution session with explicit budgets, stop conditions, repeated-failure detection, an optional machine-readable run ledger, and a concise runtime summary. Use when the user or repository requests bounded execution, attempts repeat without progress, or an incomplete run needs a resumable handoff. This skill does not manage project lifecycle state or provide hard token, cost, or tool-call enforcement.
---

# Manage Bounded Agent Run

Keep one coding session finite, observable, and easy to resume. Codex remains
the host/orchestrator; this skill supplies execution policy inside the existing
agent loop.

## Establish the run contract

Before substantial execution, identify from the request and repository:

- the intended outcome and in-scope files or components;
- the verification that would demonstrate success;
- any user- or repository-defined time, token, cost, or attempt budget;
- actions that require separate approval.

Honor declared budgets. Do not invent precise token or cost measurements when
the host does not expose them, and do not describe an instruction-level limit
as hard runtime enforcement. If no numeric timebox is provided, work in a
bounded inspect-change-verify cycle and apply the stop rules below.

## Maintain a run ledger when requested

When the host supplies a ledger path or durable run state is explicitly
requested, read [references/run-ledger.md](references/run-ledger.md) and use
`scripts/run_ledger.py`. The host owns the path and persistence policy; never
invent a repository-local location. If no path is supplied, continue with the
policy-only loop and state that no durable ledger was written when a resumable
handoff is required.

Initialize the ledger before substantial execution, then keep it aligned with
the loop:

- run `attempt` before each material execution attempt and resolve it once
  through `failure` or `checkpoint` before another attempt or terminal stop;
- run `checkpoint` only for observable progress or new diagnostic evidence,
  with a redacted evidence summary and next useful action;
- run `failure` with an opaque normalized SHA-256 fingerprint after the active
  attempt fails;
- run `verify` for each relevant check, using only redacted labels and result
  summaries;
- run `stop` exactly once with the first applicable stop reason.

Every mutation after initialization requires the current `revision`. Treat a
revision or lock conflict as new evidence about concurrent ownership; do not
silently overwrite it. On resume, run `validate` or `status`, retain the same
`runId`, and continue from the recorded revision. A terminal ledger is
immutable.

The helper rejects objectively inconsistent terminal states: `SUCCESS`
requires recorded verification whose latest result per check is not failed,
`REPEATED_FAILURE` requires three consecutive failed attempts, and
`TIMEBOX_EXCEEDED` requires an exhausted declared time or attempt budget.
Reasoned stop conditions such as `NO_PROGRESS` remain policy judgments.

## Run the bounded loop

1. Inspect current repository state and preserve unrelated changes.
2. Take the smallest action likely to produce either progress or new evidence.
3. Verify the observable result.
4. Classify the outcome as success, progress, new information, or repeated
   failure.
5. Continue only while the run remains in scope, has a useful next action, and
   has not met a stop condition.

Repository progress means a material state change such as a relevant file
change, a newly passing or differently failing check, a resolved uncertainty,
or new diagnostic evidence. Rephrasing the same plan is not progress.

## Detect repeated failure

Treat a failure as the same failure only when all of these remain materially
unchanged:

- operation or tool;
- normalized inputs and target;
- error or result fingerprint;
- relevant repository and environment state.

After a failure, diagnose it and change one material factor before retrying.
Stop with `REPEATED_FAILURE` after three consecutive instances of the same
failure without progress. A retry after changed code, configuration,
permissions, dependencies, or diagnostic evidence starts a new sequence.

When a ledger is active, record the changed state as a checkpoint before the
retry. If `failure` reports `repeatedFailureThresholdReached: true`, stop with
`REPEATED_FAILURE`; do not use another attempt to confirm the same failure.

Do not bypass approvals, weaken verification, or broaden scope merely to avoid
the stop condition.

## Stop conditions

Stop the bounded loop when the first applicable condition is reached:

- `SUCCESS`: requested outcome is implemented and required verification passes.
- `TIMEBOX_EXCEEDED`: a declared time or run budget is exhausted.
- `REPEATED_FAILURE`: the same failure occurs three consecutive times without
  progress.
- `NO_PROGRESS`: available actions no longer produce new state or evidence.
- `APPROVAL_REQUIRED`: the next useful action requires authority not yet given.
- `SCOPE_CHANGE_REQUIRED`: completion needs a material expansion or different
  objective.
- `ENVIRONMENT_BLOCKED`: the environment cannot perform the required action and
  no in-scope alternative remains.
- `AMBIGUOUS_INTENT`: a consequential choice cannot be inferred safely.

Stopping is a controlled outcome, not task completion. Preserve recoverable
state and do not mutate external project workflow state unless the current
request also authorizes and satisfies that workflow.

## Report the run

Provide a runtime summary when the user requests one, when the run stops short
of success, or when the work is long or risky enough that a resumable handoff
is useful. Keep it concise:

- outcome and stop reason;
- completed changes;
- verification run and results;
- budget information that was actually observable;
- repeated-failure count and fingerprint, when relevant;
- remaining blocker or next useful action.

For an ordinary successful short task, the normal completion response is
sufficient; do not add a ceremonial runtime report.

## Optional project-harness integration

This skill is self-contained and does not require `$manage-project-harness`.
When that skill is available and the repository already uses its workflow, it
may manage backlog, specification, architecture, task state, evidence, and
archival while this skill manages only the bounds and stopping behavior of the
current execution session. Use both only when the request calls for both
workflows, and keep their state transitions separate.

Never infer permission to commit, push, deploy, contact external services, or
mutate project workflow state from starting or ending a bounded run.
