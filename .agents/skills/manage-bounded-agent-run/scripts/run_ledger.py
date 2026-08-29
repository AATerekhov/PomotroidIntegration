#!/usr/bin/env python3
"""Create and safely update a bounded-agent run ledger."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator


SCHEMA_VERSION = 1
REPEATED_FAILURE_LIMIT = 3
CHECKPOINT_HISTORY_LIMIT = 50
DEFAULT_LOCK_TIMEOUT_SECONDS = 5.0
RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
FINGERPRINT_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
VERIFICATION_OUTCOMES = {"PASSED", "FAILED", "NOT_APPLICABLE"}
ATTEMPT_OUTCOMES = {"IN_PROGRESS", "FAILED", "PROGRESS"}
STOP_REASONS = {
    "SUCCESS",
    "TIMEBOX_EXCEEDED",
    "REPEATED_FAILURE",
    "NO_PROGRESS",
    "APPROVAL_REQUIRED",
    "SCOPE_CHANGE_REQUIRED",
    "ENVIRONMENT_BLOCKED",
    "AMBIGUOUS_INTENT",
}
TOP_LEVEL_FIELDS = {
    "schemaVersion",
    "revision",
    "runId",
    "taskRef",
    "startedAtUtc",
    "lastCheckpointAtUtc",
    "stoppedAtUtc",
    "declaredBudget",
    "attemptCount",
    "activeAttempt",
    "lastAttemptOutcome",
    "progressRevision",
    "checkpoints",
    "lastFailureFingerprint",
    "consecutiveRepeatedFailures",
    "verification",
    "stopReason",
    "summary",
}
VERIFICATION_FIELDS = {"check", "outcome", "summary", "recordedAtUtc"}
CHECKPOINT_FIELDS = {
    "revision",
    "recordedAtUtc",
    "evidenceSummary",
    "nextAction",
}


class LedgerError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def parse_utc_timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise LedgerError("INVALID_LEDGER", f"{field} must be a UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise LedgerError(
            "INVALID_LEDGER", f"{field} must be an ISO-8601 timestamp"
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise LedgerError("INVALID_LEDGER", f"{field} must include a UTC offset")
    if parsed.utcoffset().total_seconds() != 0:
        raise LedgerError("INVALID_LEDGER", f"{field} must be normalized to UTC")
    return parsed


def require_exact_fields(value: dict, expected: set[str], field: str) -> None:
    actual = set(value)
    if actual != expected:
        missing = sorted(expected - actual)
        unknown = sorted(actual - expected)
        details = []
        if missing:
            details.append(f"missing={missing}")
        if unknown:
            details.append(f"unknown={unknown}")
        raise LedgerError(
            "INVALID_LEDGER", f"{field} has invalid fields ({', '.join(details)})"
        )


def require_integer(value: object, field: str, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise LedgerError(
            "INVALID_LEDGER", f"{field} must be an integer >= {minimum}"
        )
    return value


def require_text(value: object, field: str, maximum: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise LedgerError(
            "INVALID_LEDGER", f"{field} must be non-empty and <= {maximum} characters"
        )
    return value


def validate_ledger(ledger: object) -> dict:
    if not isinstance(ledger, dict):
        raise LedgerError("INVALID_LEDGER", "ledger must be a JSON object")
    require_exact_fields(ledger, TOP_LEVEL_FIELDS, "ledger")

    if ledger["schemaVersion"] != SCHEMA_VERSION:
        raise LedgerError("INVALID_LEDGER", "unsupported schemaVersion")
    revision = require_integer(ledger["revision"], "revision", 0)
    progress_revision = require_integer(
        ledger["progressRevision"], "progressRevision", 0
    )
    if progress_revision > revision:
        raise LedgerError(
            "INVALID_LEDGER", "progressRevision cannot exceed revision"
        )

    run_id = ledger["runId"]
    if not isinstance(run_id, str) or not RUN_ID_RE.fullmatch(run_id):
        raise LedgerError("INVALID_LEDGER", "runId is not a valid opaque identifier")
    task_ref = ledger["taskRef"]
    if task_ref is not None:
        require_text(task_ref, "taskRef", 512)

    started = parse_utc_timestamp(ledger["startedAtUtc"], "startedAtUtc")
    checkpoint = parse_utc_timestamp(
        ledger["lastCheckpointAtUtc"], "lastCheckpointAtUtc"
    )
    if checkpoint < started:
        raise LedgerError(
            "INVALID_LEDGER", "lastCheckpointAtUtc cannot precede startedAtUtc"
        )

    budget = ledger["declaredBudget"]
    if not isinstance(budget, dict):
        raise LedgerError("INVALID_LEDGER", "declaredBudget must be an object")
    require_exact_fields(
        budget, {"timeboxSeconds", "attemptLimit"}, "declaredBudget"
    )
    for name in ("timeboxSeconds", "attemptLimit"):
        if budget[name] is not None:
            require_integer(budget[name], f"declaredBudget.{name}", 1)

    attempt_count = require_integer(ledger["attemptCount"], "attemptCount", 0)
    active_attempt = ledger["activeAttempt"]
    if active_attempt is not None:
        require_integer(active_attempt, "activeAttempt", 1)
        if active_attempt != attempt_count:
            raise LedgerError(
                "INVALID_LEDGER", "activeAttempt must identify the latest attempt"
            )
    last_attempt_outcome = ledger["lastAttemptOutcome"]
    if last_attempt_outcome is not None and (
        not isinstance(last_attempt_outcome, str)
        or last_attempt_outcome not in ATTEMPT_OUTCOMES
    ):
        raise LedgerError("INVALID_LEDGER", "lastAttemptOutcome is invalid")
    if active_attempt is not None and last_attempt_outcome != "IN_PROGRESS":
        raise LedgerError(
            "INVALID_LEDGER", "active attempt must have outcome IN_PROGRESS"
        )
    if active_attempt is None and last_attempt_outcome == "IN_PROGRESS":
        raise LedgerError(
            "INVALID_LEDGER", "IN_PROGRESS outcome requires activeAttempt"
        )
    if attempt_count == 0 and last_attempt_outcome is not None:
        raise LedgerError(
            "INVALID_LEDGER", "attempt outcome requires at least one attempt"
        )

    checkpoints = ledger["checkpoints"]
    if not isinstance(checkpoints, list):
        raise LedgerError("INVALID_LEDGER", "checkpoints must be an array")
    if len(checkpoints) > CHECKPOINT_HISTORY_LIMIT:
        raise LedgerError(
            "INVALID_LEDGER",
            f"checkpoints cannot contain more than {CHECKPOINT_HISTORY_LIMIT} items",
        )
    previous_checkpoint_revision = -1
    for index, item in enumerate(checkpoints):
        field = f"checkpoints[{index}]"
        if not isinstance(item, dict):
            raise LedgerError("INVALID_LEDGER", f"{field} must be an object")
        require_exact_fields(item, CHECKPOINT_FIELDS, field)
        event_revision = require_integer(
            item["revision"], f"{field}.revision", 1
        )
        if event_revision <= previous_checkpoint_revision or event_revision > revision:
            raise LedgerError(
                "INVALID_LEDGER",
                f"{field}.revision must increase and not exceed ledger revision",
            )
        previous_checkpoint_revision = event_revision
        parse_utc_timestamp(item["recordedAtUtc"], f"{field}.recordedAtUtc")
        require_text(item["evidenceSummary"], f"{field}.evidenceSummary", 2048)
        require_text(item["nextAction"], f"{field}.nextAction", 2048)
    expected_checkpoint_count = min(progress_revision, CHECKPOINT_HISTORY_LIMIT)
    if len(checkpoints) != expected_checkpoint_count:
        raise LedgerError(
            "INVALID_LEDGER",
            "checkpoint history length does not match progressRevision",
        )
    if progress_revision == 0:
        if checkpoint != started:
            raise LedgerError(
                "INVALID_LEDGER",
                "initial lastCheckpointAtUtc must equal startedAtUtc",
            )
    elif checkpoints[-1]["recordedAtUtc"] != ledger["lastCheckpointAtUtc"]:
        raise LedgerError(
            "INVALID_LEDGER",
            "lastCheckpointAtUtc must match the latest checkpoint event",
        )

    fingerprint = ledger["lastFailureFingerprint"]
    if fingerprint is not None and (
        not isinstance(fingerprint, str)
        or not FINGERPRINT_RE.fullmatch(fingerprint)
    ):
        raise LedgerError(
            "INVALID_LEDGER",
            "lastFailureFingerprint must be null or sha256:<lowercase-hex>",
        )
    repeated = require_integer(
        ledger["consecutiveRepeatedFailures"],
        "consecutiveRepeatedFailures",
        0,
    )
    if repeated > 0 and fingerprint is None:
        raise LedgerError(
            "INVALID_LEDGER",
            "a repeated-failure count requires lastFailureFingerprint",
        )
    if repeated > attempt_count:
        raise LedgerError(
            "INVALID_LEDGER",
            "consecutiveRepeatedFailures cannot exceed attemptCount",
        )

    verification = ledger["verification"]
    if not isinstance(verification, list):
        raise LedgerError("INVALID_LEDGER", "verification must be an array")
    for index, item in enumerate(verification):
        field = f"verification[{index}]"
        if not isinstance(item, dict):
            raise LedgerError("INVALID_LEDGER", f"{field} must be an object")
        require_exact_fields(item, VERIFICATION_FIELDS, field)
        require_text(item["check"], f"{field}.check", 256)
        if item["outcome"] not in VERIFICATION_OUTCOMES:
            raise LedgerError("INVALID_LEDGER", f"{field}.outcome is invalid")
        require_text(item["summary"], f"{field}.summary", 2048)
        parse_utc_timestamp(item["recordedAtUtc"], f"{field}.recordedAtUtc")

    stop_reason = ledger["stopReason"]
    stopped_at = ledger["stoppedAtUtc"]
    summary = ledger["summary"]
    if stop_reason is None:
        if stopped_at is not None or summary is not None:
            raise LedgerError(
                "INVALID_LEDGER",
                "non-terminal ledger must have null stoppedAtUtc and summary",
            )
    else:
        if stop_reason not in STOP_REASONS:
            raise LedgerError("INVALID_LEDGER", "stopReason is invalid")
        stopped = parse_utc_timestamp(stopped_at, "stoppedAtUtc")
        if stopped < started:
            raise LedgerError(
                "INVALID_LEDGER", "stoppedAtUtc cannot precede startedAtUtc"
            )
        require_text(summary, "summary", 4096)
        if active_attempt is not None:
            raise LedgerError(
                "INVALID_LEDGER", "terminal ledger cannot have an active attempt"
            )
        if repeated >= REPEATED_FAILURE_LIMIT and stop_reason != "REPEATED_FAILURE":
            raise LedgerError(
                "INVALID_LEDGER",
                "repeated-failure threshold requires REPEATED_FAILURE stop",
            )
        if stop_reason == "SUCCESS":
            latest_verification = {
                item["check"]: item["outcome"] for item in verification
            }
            if not latest_verification or any(
                outcome == "FAILED"
                for outcome in latest_verification.values()
            ):
                raise LedgerError(
                    "INVALID_LEDGER",
                    "SUCCESS requires non-empty verification with no latest failure",
                )
        elif stop_reason == "REPEATED_FAILURE":
            if (
                repeated < REPEATED_FAILURE_LIMIT
                or last_attempt_outcome != "FAILED"
            ):
                raise LedgerError(
                    "INVALID_LEDGER",
                    "REPEATED_FAILURE requires three consecutive failed attempts",
                )
        elif stop_reason == "TIMEBOX_EXCEEDED":
            elapsed_at_stop = max(0, int((stopped - started).total_seconds()))
            timebox_exhausted = (
                budget["timeboxSeconds"] is not None
                and elapsed_at_stop >= budget["timeboxSeconds"]
            )
            attempts_exhausted = (
                budget["attemptLimit"] is not None
                and attempt_count >= budget["attemptLimit"]
            )
            if not timebox_exhausted and not attempts_exhausted:
                raise LedgerError(
                    "INVALID_LEDGER",
                    "TIMEBOX_EXCEEDED requires an exhausted declared run budget",
                )
    return ledger


def load_ledger(path: Path) -> dict:
    if not path.is_file():
        raise LedgerError("NOT_FOUND", "ledger does not exist")
    try:
        ledger = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise LedgerError("INVALID_JSON", "ledger is not valid JSON") from exc
    except OSError as exc:
        raise LedgerError("IO_ERROR", "ledger could not be read") from exc
    return validate_ledger(ledger)


def atomic_write(path: Path, ledger: dict) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(ledger, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except OSError as exc:
        raise LedgerError("IO_ERROR", "ledger could not be written atomically") from exc
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def lock_path_for(path: Path) -> Path:
    return Path(f"{path}.lock")


def try_lock(stream: object) -> None:
    stream.seek(0)
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def unlock(stream: object) -> None:
    stream.seek(0)
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


@contextmanager
def ledger_lock(path: Path, timeout_seconds: float) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    sidecar = lock_path_for(path)
    try:
        stream = sidecar.open("a+b")
        if sidecar.stat().st_size == 0:
            stream.write(b"\0")
            stream.flush()
    except OSError as exc:
        raise LedgerError("LOCK_ERROR", "ledger lock could not be opened") from exc

    deadline = time.monotonic() + timeout_seconds
    acquired = False
    try:
        while not acquired:
            try:
                try_lock(stream)
                acquired = True
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise LedgerError(
                        "LOCK_CONFLICT", "another writer holds the ledger lock"
                    ) from exc
                time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))
        yield
    finally:
        if acquired:
            try:
                unlock(stream)
            except OSError:
                pass
        stream.close()


def status_payload(ledger: dict) -> dict:
    started = parse_utc_timestamp(ledger["startedAtUtc"], "startedAtUtc")
    end = (
        parse_utc_timestamp(ledger["stoppedAtUtc"], "stoppedAtUtc")
        if ledger["stoppedAtUtc"] is not None
        else datetime.now(timezone.utc)
    )
    elapsed_seconds = max(0, int((end - started).total_seconds()))
    budget = ledger["declaredBudget"]
    timebox = budget["timeboxSeconds"]
    attempt_limit = budget["attemptLimit"]
    timebox_exceeded = timebox is not None and elapsed_seconds >= timebox
    attempt_limit_reached = (
        attempt_limit is not None and ledger["attemptCount"] >= attempt_limit
    )
    return {
        "ok": True,
        "runId": ledger["runId"],
        "revision": ledger["revision"],
        "attemptCount": ledger["attemptCount"],
        "activeAttempt": ledger["activeAttempt"],
        "lastAttemptOutcome": ledger["lastAttemptOutcome"],
        "progressRevision": ledger["progressRevision"],
        "lastCheckpoint": (
            ledger["checkpoints"][-1] if ledger["checkpoints"] else None
        ),
        "consecutiveRepeatedFailures": ledger[
            "consecutiveRepeatedFailures"
        ],
        "repeatedFailureThresholdReached": (
            ledger["consecutiveRepeatedFailures"] >= REPEATED_FAILURE_LIMIT
        ),
        "stopReason": ledger["stopReason"],
        "elapsedSeconds": elapsed_seconds,
        "budget": {
            "timeboxExceeded": timebox_exceeded,
            "attemptLimitReached": attempt_limit_reached,
            "exhausted": timebox_exceeded or attempt_limit_reached,
        },
    }


def mutate(
    path: Path,
    expected_revision: int,
    timeout_seconds: float,
    update: Callable[[dict], None],
    allow_repeated_failure_stop: bool = False,
) -> dict:
    with ledger_lock(path, timeout_seconds):
        ledger = load_ledger(path)
        if ledger["revision"] != expected_revision:
            raise LedgerError(
                "REVISION_CONFLICT",
                f"expected revision {expected_revision}, current revision is "
                f"{ledger['revision']}",
            )
        if ledger["stopReason"] is not None:
            raise LedgerError("TERMINAL_LEDGER", "terminal ledger is immutable")
        if (
            ledger["consecutiveRepeatedFailures"]
            >= REPEATED_FAILURE_LIMIT
            and not allow_repeated_failure_stop
        ):
            raise LedgerError(
                "STOP_REQUIRED",
                "repeated-failure threshold requires terminal stop",
            )
        update(ledger)
        ledger["revision"] += 1
        validate_ledger(ledger)
        atomic_write(path, ledger)
    return ledger


def command_init(args: argparse.Namespace) -> dict:
    path = Path(args.path)
    if args.expected_revision != -1:
        raise LedgerError(
            "REVISION_CONFLICT", "init requires expected revision -1"
        )
    with ledger_lock(path, args.lock_timeout_seconds):
        if path.exists():
            raise LedgerError("ALREADY_EXISTS", "ledger already exists")
        now = utc_now()
        ledger = {
            "schemaVersion": SCHEMA_VERSION,
            "revision": 0,
            "runId": args.run_id,
            "taskRef": args.task_ref,
            "startedAtUtc": now,
            "lastCheckpointAtUtc": now,
            "stoppedAtUtc": None,
            "declaredBudget": {
                "timeboxSeconds": args.timebox_seconds,
                "attemptLimit": args.attempt_limit,
            },
            "attemptCount": 0,
            "activeAttempt": None,
            "lastAttemptOutcome": None,
            "progressRevision": 0,
            "checkpoints": [],
            "lastFailureFingerprint": None,
            "consecutiveRepeatedFailures": 0,
            "verification": [],
            "stopReason": None,
            "summary": None,
        }
        validate_ledger(ledger)
        atomic_write(path, ledger)
    return status_payload(ledger)


def command_attempt(args: argparse.Namespace) -> dict:
    def update(ledger: dict) -> None:
        if ledger["activeAttempt"] is not None:
            raise LedgerError(
                "ATTEMPT_IN_PROGRESS",
                "resolve the active attempt before starting another",
            )
        if (
            ledger["consecutiveRepeatedFailures"]
            >= REPEATED_FAILURE_LIMIT
        ):
            raise LedgerError(
                "STOP_REQUIRED",
                "repeated-failure threshold requires terminal stop",
            )
        ledger["attemptCount"] += 1
        ledger["activeAttempt"] = ledger["attemptCount"]
        ledger["lastAttemptOutcome"] = "IN_PROGRESS"

    ledger = mutate(
        Path(args.path),
        args.expected_revision,
        args.lock_timeout_seconds,
        update,
    )
    return status_payload(ledger)


def command_checkpoint(args: argparse.Namespace) -> dict:
    def update(ledger: dict) -> None:
        if (
            ledger["consecutiveRepeatedFailures"]
            >= REPEATED_FAILURE_LIMIT
        ):
            raise LedgerError(
                "STOP_REQUIRED",
                "repeated-failure threshold requires terminal stop",
            )
        now = utc_now()
        ledger["lastCheckpointAtUtc"] = now
        ledger["progressRevision"] += 1
        ledger["consecutiveRepeatedFailures"] = 0
        if ledger["activeAttempt"] is not None:
            ledger["activeAttempt"] = None
            ledger["lastAttemptOutcome"] = "PROGRESS"
        ledger["checkpoints"].append(
            {
                "revision": ledger["revision"] + 1,
                "recordedAtUtc": now,
                "evidenceSummary": args.evidence_summary,
                "nextAction": args.next_action,
            }
        )
        if len(ledger["checkpoints"]) > CHECKPOINT_HISTORY_LIMIT:
            del ledger["checkpoints"][:-CHECKPOINT_HISTORY_LIMIT]

    ledger = mutate(
        Path(args.path),
        args.expected_revision,
        args.lock_timeout_seconds,
        update,
    )
    return status_payload(ledger)


def command_failure(args: argparse.Namespace) -> dict:
    if not FINGERPRINT_RE.fullmatch(args.fingerprint):
        raise LedgerError(
            "INVALID_ARGUMENT",
            "fingerprint must be sha256:<64 lowercase hexadecimal characters>",
        )

    def update(ledger: dict) -> None:
        if (
            ledger["activeAttempt"] is None
            or ledger["lastAttemptOutcome"] != "IN_PROGRESS"
        ):
            raise LedgerError(
                "NO_ACTIVE_ATTEMPT",
                "failure requires a new unresolved attempt",
            )
        if (
            ledger["lastFailureFingerprint"] == args.fingerprint
            and ledger["consecutiveRepeatedFailures"] > 0
        ):
            ledger["consecutiveRepeatedFailures"] += 1
        else:
            ledger["consecutiveRepeatedFailures"] = 1
        ledger["lastFailureFingerprint"] = args.fingerprint
        ledger["activeAttempt"] = None
        ledger["lastAttemptOutcome"] = "FAILED"

    ledger = mutate(
        Path(args.path),
        args.expected_revision,
        args.lock_timeout_seconds,
        update,
    )
    return status_payload(ledger)


def command_verify(args: argparse.Namespace) -> dict:
    def update(ledger: dict) -> None:
        ledger["verification"].append(
            {
                "check": args.check,
                "outcome": args.outcome,
                "summary": args.summary,
                "recordedAtUtc": utc_now(),
            }
        )

    ledger = mutate(
        Path(args.path),
        args.expected_revision,
        args.lock_timeout_seconds,
        update,
    )
    payload = status_payload(ledger)
    payload["verificationCount"] = len(ledger["verification"])
    return payload


def command_stop(args: argparse.Namespace) -> dict:
    def update(ledger: dict) -> None:
        if ledger["activeAttempt"] is not None:
            raise LedgerError(
                "STOP_PRECONDITION_FAILED",
                "resolve the active attempt before stopping",
            )
        if (
            ledger["consecutiveRepeatedFailures"]
            >= REPEATED_FAILURE_LIMIT
            and args.reason != "REPEATED_FAILURE"
        ):
            raise LedgerError(
                "STOP_PRECONDITION_FAILED",
                "repeated-failure threshold requires REPEATED_FAILURE stop",
            )
        if args.reason == "SUCCESS":
            latest_verification = {
                item["check"]: item["outcome"]
                for item in ledger["verification"]
            }
            if not latest_verification or any(
                outcome == "FAILED"
                for outcome in latest_verification.values()
            ):
                raise LedgerError(
                    "STOP_PRECONDITION_FAILED",
                    "SUCCESS requires non-empty verification with no latest failure",
                )
        elif args.reason == "REPEATED_FAILURE":
            if (
                ledger["consecutiveRepeatedFailures"]
                < REPEATED_FAILURE_LIMIT
                or ledger["lastAttemptOutcome"] != "FAILED"
            ):
                raise LedgerError(
                    "STOP_PRECONDITION_FAILED",
                    "REPEATED_FAILURE requires three consecutive failed attempts",
                )
        elif args.reason == "TIMEBOX_EXCEEDED":
            if not status_payload(ledger)["budget"]["exhausted"]:
                raise LedgerError(
                    "STOP_PRECONDITION_FAILED",
                    "TIMEBOX_EXCEEDED requires an exhausted declared run budget",
                )
        ledger["stopReason"] = args.reason
        ledger["stoppedAtUtc"] = utc_now()
        ledger["summary"] = args.summary

    ledger = mutate(
        Path(args.path),
        args.expected_revision,
        args.lock_timeout_seconds,
        update,
        allow_repeated_failure_stop=True,
    )
    return status_payload(ledger)


def command_validate(args: argparse.Namespace) -> dict:
    ledger = load_ledger(Path(args.path))
    return {
        "ok": True,
        "valid": True,
        "runId": ledger["runId"],
        "revision": ledger["revision"],
        "stopReason": ledger["stopReason"],
    }


def command_status(args: argparse.Namespace) -> dict:
    return status_payload(load_ledger(Path(args.path)))


def positive_integer(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("value must be >= 1")
    return parsed


def nonnegative_float(value: str) -> float:
    parsed = float(value)
    if parsed < 0:
        raise argparse.ArgumentTypeError("value must be >= 0")
    return parsed


def add_path(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--path", required=True)


def add_mutation_options(parser: argparse.ArgumentParser) -> None:
    add_path(parser)
    parser.add_argument("--expected-revision", required=True, type=int)
    parser.add_argument(
        "--lock-timeout-seconds",
        type=nonnegative_float,
        default=DEFAULT_LOCK_TIMEOUT_SECONDS,
        help=argparse.SUPPRESS,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create and safely update a bounded-agent run ledger."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init = subparsers.add_parser("init", help="create a new ledger")
    add_mutation_options(init)
    init.add_argument("--run-id", required=True)
    init.add_argument("--task-ref")
    init.add_argument("--timebox-seconds", type=positive_integer)
    init.add_argument("--attempt-limit", type=positive_integer)
    init.set_defaults(handler=command_init)

    attempt = subparsers.add_parser("attempt", help="record an execution attempt")
    add_mutation_options(attempt)
    attempt.set_defaults(handler=command_attempt)

    checkpoint = subparsers.add_parser(
        "checkpoint", help="record observable progress or new evidence"
    )
    add_mutation_options(checkpoint)
    checkpoint.add_argument("--evidence-summary", required=True)
    checkpoint.add_argument("--next-action", required=True)
    checkpoint.set_defaults(handler=command_checkpoint)

    failure = subparsers.add_parser("failure", help="record a failed attempt")
    add_mutation_options(failure)
    failure.add_argument("--fingerprint", required=True)
    failure.set_defaults(handler=command_failure)

    verify = subparsers.add_parser("verify", help="record a verification result")
    add_mutation_options(verify)
    verify.add_argument("--check", required=True)
    verify.add_argument(
        "--outcome", required=True, choices=sorted(VERIFICATION_OUTCOMES)
    )
    verify.add_argument("--summary", required=True)
    verify.set_defaults(handler=command_verify)

    stop = subparsers.add_parser("stop", help="finalize the ledger")
    add_mutation_options(stop)
    stop.add_argument("--reason", required=True, choices=sorted(STOP_REASONS))
    stop.add_argument("--summary", required=True)
    stop.set_defaults(handler=command_stop)

    validate = subparsers.add_parser("validate", help="validate an existing ledger")
    add_path(validate)
    validate.set_defaults(handler=command_validate)

    status = subparsers.add_parser("status", help="show observable run status")
    add_path(status)
    status.set_defaults(handler=command_status)
    return parser


def emit(payload: dict, stream: object = sys.stdout) -> None:
    print(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        file=stream,
    )


def main() -> int:
    parser = build_parser()
    try:
        args = parser.parse_args()
        emit(args.handler(args))
        return 0
    except LedgerError as exc:
        emit(
            {"ok": False, "error": {"code": exc.code, "message": str(exc)}},
            sys.stderr,
        )
        return 2
    except OSError:
        emit(
            {
                "ok": False,
                "error": {
                    "code": "IO_ERROR",
                    "message": "an operating-system error occurred",
                },
            },
            sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
