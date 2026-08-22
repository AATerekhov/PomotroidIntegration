# Document Contract

## Repository sources of truth

| Source | Owns | Must not own |
|---|---|---|
| `AGENTS.md` | Project operating rules, read order, guardrails, verification commands | Full architecture rationale or feature plans |
| `README.md` | Human entry point, current public status, setup | Agent workflow details or duplicated architecture |
| ARD | Current and target architecture, boundaries, implementation state, verification matrix | Historical rationale copied from ADRs |
| ADR | One consequential decision, its context, consequences, and status | Mutable project status or task progress |
| `SPEC.md` | Feature scope, requirements, constraints, acceptance criteria | Execution ownership or Git state |
| Task file | Bounded work, dependencies, exclusions, verification evidence | New requirements outside its parent SPEC |
| Track `README.md` | Task index, execution waves, concurrency, integration guardrails | Requirements duplicated from SPEC |
| Code and tests | Current observable implementation | Planned claims not yet implemented |

ADR records contain decision status and historical rationale only. Mutable
implementation state belongs in the ARD. The validator rejects an
`Implementation` metadata field or section in a numbered ADR.

## Precedence and conflicts

Code and tests establish current behavior. Accepted ADRs constrain architectural
direction. An Approved SPEC authorizes only its stated implementation scope.
Draft and Research tracks do not authorize production implementation.

When sources disagree, do not silently choose one. Reconcile the conflict in
the same authorized change or request a decision when intent cannot be safely
inferred.

## Portability boundary

The skill contains reusable procedure, validation, and templates. Repository
documents contain project-specific facts and remain reviewable in Git. Never
move a live ARD, ADR, SPEC, task, or workflow state into the skill directory.
