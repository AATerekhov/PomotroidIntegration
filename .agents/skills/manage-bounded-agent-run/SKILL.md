---
name: manage-bounded-agent-run
description: Manage one bounded coding-agent execution session with an explicit timebox, stop conditions, repeated-failure detection, and a concise runtime summary. Use when the user or repository requests bounded execution, attempts repeat without progress, or an incomplete run needs a structured handoff. This skill does not manage project lifecycle state or provide hard token, cost, or tool-call enforcement.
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
state and do not perform project-harness status transitions unless the current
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

## Relationship to the project harness

`$manage-project-harness` owns repository-level backlog, SPEC, ARD, ADR, task
state, dependencies, evidence, and archival. This skill owns only the bounds
and stopping behavior of the current execution session. Use both when an
approved project task also needs bounded execution, while keeping their state
transitions separate.

Never infer permission to commit, push, deploy, contact external services, or
mutate project workflow state from starting or ending a bounded run.
