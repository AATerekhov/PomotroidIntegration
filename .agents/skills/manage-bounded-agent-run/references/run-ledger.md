# Run ledger contract

Use the ledger only when the host supplies an explicit path. Keep runtime
ledgers and their `.lock` sidecars outside version-controlled work unless the
host has a separate persistence policy. The ledger records observations; it
does not enforce budgets, grant permissions, or change project workflow state.

The machine-readable contract is
[run-ledger.schema.json](run-ledger.schema.json). `revision` is incremented on
every write and is used for optimistic concurrency. `activeAttempt` and
`lastAttemptOutcome` ensure that one attempt produces at most one failure
result. `progressRevision` changes only after `checkpoint`, which means
observable progress or new evidence.

## Helper interface

Run the helper with Python 3:

```text
python scripts/run_ledger.py init --path <path> --expected-revision -1 --run-id <opaque-id> [--task-ref <ref>] [--timebox-seconds <n>] [--attempt-limit <n>]
python scripts/run_ledger.py attempt --path <path> --expected-revision <n>
python scripts/run_ledger.py checkpoint --path <path> --expected-revision <n> --evidence-summary <redacted-evidence> --next-action <redacted-next-action>
python scripts/run_ledger.py failure --path <path> --expected-revision <n> --fingerprint sha256:<hex>
python scripts/run_ledger.py verify --path <path> --expected-revision <n> --check <label> --outcome <PASSED|FAILED|NOT_APPLICABLE> --summary <redacted-result>
python scripts/run_ledger.py stop --path <path> --expected-revision <n> --reason <STOP_REASON> --summary <redacted-summary>
python scripts/run_ledger.py validate --path <path>
python scripts/run_ledger.py status --path <path>
```

All commands emit compact JSON. Mutation commands fail rather than overwrite
when the expected revision is stale, another writer holds the sidecar lock, or
the ledger is terminal. `status` reports observed elapsed time and whether the
declared timebox or attempt limit has been reached; the host still decides and
records the applicable stop reason.

## Attempt lifecycle

`attempt` opens one attempt, increments `attemptCount`, and records its number
in `activeAttempt`. A second `attempt` is rejected until the current one is
resolved. `failure` requires and closes the active attempt, so repeated calls
cannot manufacture a repeated-failure sequence. `checkpoint` also closes an
active attempt as progress; it may be used without an active attempt when new
diagnostic evidence or a material change needs to be recorded before retry.

The ledger invariant is
`consecutiveRepeatedFailures <= attemptCount`. Once the repeated-failure
threshold is reached, another attempt or checkpoint is rejected and the next
mutation must be terminal `REPEATED_FAILURE`.

## Failure fingerprints

The host computes the fingerprint before calling `failure`. Normalize a small
object containing the operation or tool, normalized non-secret inputs and
target, stable error category or result, and relevant environment revision.
Serialize it with stable key ordering and compact separators, hash the UTF-8
bytes with SHA-256, and pass only `sha256:<lowercase-hex>` to the helper.

The same fingerprint increments `consecutiveRepeatedFailures`. A different
fingerprint starts the count at one. `checkpoint` resets the count to zero but
retains `lastFailureFingerprint` for audit. A count of three sets
`repeatedFailureThresholdReached` in command output; policy must then record
`REPEATED_FAILURE` rather than retry.

## Checkpoint history

Each checkpoint stores the resulting ledger revision, UTC timestamp, concise
redacted evidence, and the next useful action. The helper retains the latest 50
events and discards older entries while keeping the monotonic
`progressRevision`. `status` returns the latest checkpoint so a restarted host
can resume without reconstructing intent from prose outside the ledger.

## Resume and terminal state

After a restart, call `validate` or `status`, use the recorded `runId` and
`revision`, and continue with the next appropriate mutation. Never reinitialize
an existing path. `stop` sets `stopReason`, `stoppedAtUtc`, and `summary`
together. A stopped ledger is immutable.

The helper enforces objective preconditions before writing a terminal state:

- `SUCCESS` requires at least one verification entry and no failed latest
  result for any check;
- `REPEATED_FAILURE` requires three consecutive failures and a failed latest
  attempt;
- `TIMEBOX_EXCEEDED` requires the declared timebox or attempt budget to be
  exhausted;
- every stop requires that no attempt remains active.

Other stop reasons depend on host or agent judgment and cannot be derived from
the ledger alone.

## Sensitive data

Use opaque identifiers and short redacted text. Never store credentials,
tokens, passwords, authorization headers, complete authenticated or
capability-bearing URLs, private connection or configuration payloads, raw
exception dumps, or sensitive local paths. Prefer a stable check name such as
`release-build` over a raw command line. The helper restricts the shape of the
ledger but cannot prove that free-text values were redacted.
