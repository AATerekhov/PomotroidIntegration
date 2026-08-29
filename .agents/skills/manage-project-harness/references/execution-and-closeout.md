# Execution and Closeout

## Starting work

Run `plan-track`, then start only a task whose state is `ready` and whose track
is Research or Approved. Paused and Superseded tracks cannot start work;
resume through a new track when needed. Reinspect the task, governing
SPEC/ARD/ADRs, affected code, and nearby tests before editing.
An owner is optional coordination metadata for ordinary tasks and is required
for an integration task. A blocked integration task retains its owner when it
returns to Ready unless a new owner is explicitly supplied.

When multiple agents are authorized, dispatch only tasks in the same generated
wave that do not conflict. The helper rejects a start when the candidate
overlaps any in-progress task in any active track; an integration task
conflicts with all active in-progress work. Reuse one integration owner across
the track when continuity matters, but do not treat owner metadata as an
authorization boundary.

## Blocking work

Use `block-task` only for a concrete condition that prevents progress. Record a
concise reason in workflow state and describe the implication to the user. A
blocked task never makes its dependants ready. Re-plan after resolving it.

## Completing work

Before `complete-task`:

1. Keep the change inside task and SPEC scope.
2. Record concrete commands and results, or `Not applicable: <reason>`, in
   `## Verification`.
3. Update relevant human and architecture documentation.
4. Complete the task through the helper, which refreshes readiness and the
   track execution plan.

After all tasks complete, run repository verification, reconcile documented
implementation state, set the track to Implemented, and archive it.

Task completion never authorizes commit, push, PR creation, deployment, or an
external mutation. Perform those only when separately requested.
