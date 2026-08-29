from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "run_ledger.py"
SCHEMA = SKILL_ROOT / "references" / "run-ledger.schema.json"
SPEC = importlib.util.spec_from_file_location("run_ledger_under_test", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
RUN_LEDGER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUN_LEDGER)


class RunLedgerCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.ledger = Path(self.temporary.name) / "run.json"

    def run_cli(
        self, *arguments: str, expected_exit: int = 0
    ) -> tuple[dict, subprocess.CompletedProcess[str]]:
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        completed = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *arguments],
            capture_output=True,
            check=False,
            encoding="utf-8",
            env=environment,
        )
        self.assertEqual(
            expected_exit,
            completed.returncode,
            msg=f"stdout={completed.stdout}\nstderr={completed.stderr}",
        )
        output = completed.stdout if completed.returncode == 0 else completed.stderr
        return json.loads(output), completed

    def init(self, *extra: str, path: Path | None = None) -> dict:
        target = path or self.ledger
        payload, _ = self.run_cli(
            "init",
            "--path",
            str(target),
            "--expected-revision",
            "-1",
            "--run-id",
            f"run-{target.stem}",
            *extra,
        )
        return payload

    def load(self, path: Path | None = None) -> dict:
        return json.loads((path or self.ledger).read_text(encoding="utf-8"))

    def checkpoint(
        self,
        revision: int,
        evidence: str = "Observable evidence recorded",
        next_action: str = "Continue with the bounded run",
        *,
        path: Path | None = None,
        expected_exit: int = 0,
    ) -> dict:
        target = path or self.ledger
        payload, _ = self.run_cli(
            "checkpoint",
            "--path",
            str(target),
            "--expected-revision",
            str(revision),
            "--evidence-summary",
            evidence,
            "--next-action",
            next_action,
            expected_exit=expected_exit,
        )
        return payload

    def test_successful_run_records_verification_and_is_immutable(self) -> None:
        self.init("--task-ref", "track-01/task-01")
        self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "0",
        )
        first, _ = self.run_cli(
            "verify",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "1",
            "--check",
            "unit-tests",
            "--outcome",
            "PASSED",
            "--summary",
            "12 tests passed",
        )
        self.assertEqual(1, first["verificationCount"])
        second, _ = self.run_cli(
            "verify",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "2",
            "--check",
            "release-build",
            "--outcome",
            "PASSED",
            "--summary",
            "Build completed",
        )
        self.assertEqual(2, second["verificationCount"])
        checkpoint = self.checkpoint(
            3,
            evidence="Implementation and checks completed",
            next_action="Record successful terminal state",
        )
        self.assertIsNone(checkpoint["activeAttempt"])
        self.assertEqual("PROGRESS", checkpoint["lastAttemptOutcome"])
        stopped, _ = self.run_cli(
            "stop",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "4",
            "--reason",
            "SUCCESS",
            "--summary",
            "Requested outcome verified",
        )
        self.assertEqual("SUCCESS", stopped["stopReason"])
        ledger = self.load()
        self.assertEqual(5, ledger["revision"])
        self.assertEqual(2, len(ledger["verification"]))
        self.assertEqual(1, len(ledger["checkpoints"]))
        error, _ = self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "5",
            expected_exit=2,
        )
        self.assertEqual("TERMINAL_LEDGER", error["error"]["code"])

    def test_status_observes_timebox_and_attempt_limit(self) -> None:
        self.init("--attempt-limit", "2")
        self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "0",
        )
        self.checkpoint(1)
        self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "2",
        )
        status, _ = self.run_cli("status", "--path", str(self.ledger))
        self.assertFalse(status["budget"]["timeboxExceeded"])
        self.assertTrue(status["budget"]["attemptLimitReached"])
        self.assertTrue(status["budget"]["exhausted"])
        self.assertEqual(2, status["activeAttempt"])

    def test_repeated_failures_change_and_reset_sequences(self) -> None:
        self.init()
        fingerprint_a = "sha256:" + ("a" * 64)
        fingerprint_b = "sha256:" + ("b" * 64)
        revision = 0
        for expected_count in (1, 2):
            self.run_cli(
                "attempt",
                "--path",
                str(self.ledger),
                "--expected-revision",
                str(revision),
            )
            revision += 1
            payload, _ = self.run_cli(
                "failure",
                "--path",
                str(self.ledger),
                "--expected-revision",
                str(revision),
                "--fingerprint",
                fingerprint_a,
            )
            revision += 1
            self.assertEqual(
                expected_count, payload["consecutiveRepeatedFailures"]
            )
        checkpoint = self.checkpoint(
            revision,
            evidence="Configuration changed",
            next_action="Retry with changed configuration",
        )
        revision += 1
        self.assertEqual(0, checkpoint["consecutiveRepeatedFailures"])
        self.assertEqual(1, checkpoint["progressRevision"])

        self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            str(revision),
        )
        revision += 1
        same_after_progress, _ = self.run_cli(
            "failure",
            "--path",
            str(self.ledger),
            "--expected-revision",
            str(revision),
            "--fingerprint",
            fingerprint_a,
        )
        revision += 1
        self.assertEqual(
            1, same_after_progress["consecutiveRepeatedFailures"]
        )
        self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            str(revision),
        )
        revision += 1
        changed, _ = self.run_cli(
            "failure",
            "--path",
            str(self.ledger),
            "--expected-revision",
            str(revision),
            "--fingerprint",
            fingerprint_b,
        )
        self.assertEqual(1, changed["consecutiveRepeatedFailures"])
        self.assertEqual(fingerprint_b, self.load()["lastFailureFingerprint"])

    def test_resume_and_stale_revision_conflict(self) -> None:
        self.init()
        self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "0",
        )
        validated, _ = self.run_cli("validate", "--path", str(self.ledger))
        self.assertEqual(1, validated["revision"])
        status, _ = self.run_cli("status", "--path", str(self.ledger))
        self.assertEqual("run-run", status["runId"])
        self.assertEqual(1, status["activeAttempt"])
        self.assertEqual("IN_PROGRESS", status["lastAttemptOutcome"])
        error, _ = self.run_cli(
            "checkpoint",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "0",
            "--evidence-summary",
            "New evidence",
            "--next-action",
            "Continue",
            expected_exit=2,
        )
        self.assertEqual("REVISION_CONFLICT", error["error"]["code"])
        self.assertEqual(1, self.load()["revision"])
        checkpoint = self.checkpoint(
            1,
            evidence="Inspected current state",
            next_action="Run verification",
        )
        self.assertEqual(
            "Run verification", checkpoint["lastCheckpoint"]["nextAction"]
        )

    def test_lock_conflict_does_not_write(self) -> None:
        self.init()
        with RUN_LEDGER.ledger_lock(self.ledger, 1.0):
            error, _ = self.run_cli(
                "attempt",
                "--path",
                str(self.ledger),
                "--expected-revision",
                "0",
                "--lock-timeout-seconds",
                "0.05",
                expected_exit=2,
            )
        self.assertEqual("LOCK_CONFLICT", error["error"]["code"])
        self.assertEqual(0, self.load()["revision"])

    def test_schema_stop_reasons_and_strict_fields(self) -> None:
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        schema_reasons = set(schema["properties"]["stopReason"]["enum"])
        self.assertEqual({None, *RUN_LEDGER.STOP_REASONS}, schema_reasons)
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(
            RUN_LEDGER.TOP_LEVEL_FIELDS, set(schema["required"])
        )
        self.assertEqual(
            RUN_LEDGER.TOP_LEVEL_FIELDS, set(schema["properties"])
        )
        self.assertEqual(
            RUN_LEDGER.CHECKPOINT_HISTORY_LIMIT,
            schema["properties"]["checkpoints"]["maxItems"],
        )

        self.init()
        ledger = self.load()
        ledger["unexpected"] = True
        self.ledger.write_text(
            json.dumps(ledger, indent=2) + "\n", encoding="utf-8"
        )
        error, _ = self.run_cli(
            "validate", "--path", str(self.ledger), expected_exit=2
        )
        self.assertEqual("INVALID_LEDGER", error["error"]["code"])

    def test_failure_requires_one_new_unresolved_attempt(self) -> None:
        self.init()
        error, _ = self.run_cli(
            "failure",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "0",
            "--fingerprint",
            "sha256:" + ("a" * 64),
            expected_exit=2,
        )
        self.assertEqual("NO_ACTIVE_ATTEMPT", error["error"]["code"])
        self.assertEqual(0, self.load()["revision"])
        self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "0",
        )
        error, _ = self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "1",
            expected_exit=2,
        )
        self.assertEqual("ATTEMPT_IN_PROGRESS", error["error"]["code"])
        self.run_cli(
            "failure",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "1",
            "--fingerprint",
            "sha256:" + ("a" * 64),
        )
        error, _ = self.run_cli(
            "failure",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "2",
            "--fingerprint",
            "sha256:" + ("a" * 64),
            expected_exit=2,
        )
        self.assertEqual("NO_ACTIVE_ATTEMPT", error["error"]["code"])
        ledger = self.load()
        self.assertEqual(1, ledger["attemptCount"])
        self.assertEqual(1, ledger["consecutiveRepeatedFailures"])
        ledger["attemptCount"] = 0
        ledger["lastAttemptOutcome"] = None
        self.ledger.write_text(
            json.dumps(ledger, indent=2) + "\n", encoding="utf-8"
        )
        error, _ = self.run_cli(
            "validate", "--path", str(self.ledger), expected_exit=2
        )
        self.assertEqual("INVALID_LEDGER", error["error"]["code"])

    def test_objective_stop_reasons_require_observed_state(self) -> None:
        for index, reason in enumerate(
            ("SUCCESS", "REPEATED_FAILURE", "TIMEBOX_EXCEEDED")
        ):
            with self.subTest(reason=reason):
                path = Path(self.temporary.name) / f"invalid-stop-{index}.json"
                self.init(path=path)
                error, _ = self.run_cli(
                    "stop",
                    "--path",
                    str(path),
                    "--expected-revision",
                    "0",
                    "--reason",
                    reason,
                    "--summary",
                    "Invalid terminal result",
                    expected_exit=2,
                )
                self.assertEqual(
                    "STOP_PRECONDITION_FAILED", error["error"]["code"]
                )
                self.assertIsNone(self.load(path)["stopReason"])

        active_path = Path(self.temporary.name) / "active-stop.json"
        self.init(path=active_path)
        self.run_cli(
            "attempt",
            "--path",
            str(active_path),
            "--expected-revision",
            "0",
        )
        error, _ = self.run_cli(
            "stop",
            "--path",
            str(active_path),
            "--expected-revision",
            "1",
            "--reason",
            "NO_PROGRESS",
            "--summary",
            "Attempt still active",
            expected_exit=2,
        )
        self.assertEqual("STOP_PRECONDITION_FAILED", error["error"]["code"])

    def test_success_uses_latest_verification_result(self) -> None:
        self.init()
        self.run_cli(
            "verify",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "0",
            "--check",
            "unit-tests",
            "--outcome",
            "FAILED",
            "--summary",
            "Initial check failed",
        )
        error, _ = self.run_cli(
            "stop",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "1",
            "--reason",
            "SUCCESS",
            "--summary",
            "Not yet successful",
            expected_exit=2,
        )
        self.assertEqual("STOP_PRECONDITION_FAILED", error["error"]["code"])
        self.run_cli(
            "verify",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "1",
            "--check",
            "unit-tests",
            "--outcome",
            "PASSED",
            "--summary",
            "Rerun passed",
        )
        stopped, _ = self.run_cli(
            "stop",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "2",
            "--reason",
            "SUCCESS",
            "--summary",
            "Latest verification passed",
        )
        self.assertEqual("SUCCESS", stopped["stopReason"])

    def test_repeated_failure_stop_requires_three_attempts(self) -> None:
        self.init()
        fingerprint = "sha256:" + ("c" * 64)
        revision = 0
        for expected_count in (1, 2, 3):
            self.run_cli(
                "attempt",
                "--path",
                str(self.ledger),
                "--expected-revision",
                str(revision),
            )
            revision += 1
            payload, _ = self.run_cli(
                "failure",
                "--path",
                str(self.ledger),
                "--expected-revision",
                str(revision),
                "--fingerprint",
                fingerprint,
            )
            revision += 1
            self.assertEqual(
                expected_count, payload["consecutiveRepeatedFailures"]
            )
        self.assertTrue(payload["repeatedFailureThresholdReached"])
        error = self.checkpoint(revision, expected_exit=2)
        self.assertEqual("STOP_REQUIRED", error["error"]["code"])
        error, _ = self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            str(revision),
            expected_exit=2,
        )
        self.assertEqual("STOP_REQUIRED", error["error"]["code"])
        error, _ = self.run_cli(
            "verify",
            "--path",
            str(self.ledger),
            "--expected-revision",
            str(revision),
            "--check",
            "diagnostic",
            "--outcome",
            "FAILED",
            "--summary",
            "Threshold already reached",
            expected_exit=2,
        )
        self.assertEqual("STOP_REQUIRED", error["error"]["code"])
        stopped, _ = self.run_cli(
            "stop",
            "--path",
            str(self.ledger),
            "--expected-revision",
            str(revision),
            "--reason",
            "REPEATED_FAILURE",
            "--summary",
            "Three identical failures recorded",
        )
        self.assertEqual("REPEATED_FAILURE", stopped["stopReason"])

    def test_timebox_stop_accepts_exhausted_attempt_budget(self) -> None:
        self.init("--attempt-limit", "1")
        self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "0",
        )
        self.run_cli(
            "failure",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "1",
            "--fingerprint",
            "sha256:" + ("d" * 64),
        )
        stopped, _ = self.run_cli(
            "stop",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "2",
            "--reason",
            "TIMEBOX_EXCEEDED",
            "--summary",
            "Declared attempt budget exhausted",
        )
        self.assertEqual("TIMEBOX_EXCEEDED", stopped["stopReason"])

    def test_checkpoint_history_is_bounded_and_resumable(self) -> None:
        self.init()
        revision = 0
        total = RUN_LEDGER.CHECKPOINT_HISTORY_LIMIT + 2
        for index in range(total):
            self.checkpoint(
                revision,
                evidence=f"Evidence {index}",
                next_action=f"Action {index + 1}",
            )
            revision += 1
        ledger = self.load()
        self.assertEqual(total, ledger["progressRevision"])
        self.assertEqual(
            RUN_LEDGER.CHECKPOINT_HISTORY_LIMIT, len(ledger["checkpoints"])
        )
        self.assertEqual(3, ledger["checkpoints"][0]["revision"])
        status, _ = self.run_cli("status", "--path", str(self.ledger))
        self.assertEqual(f"Action {total}", status["lastCheckpoint"]["nextAction"])

    def test_invalid_fingerprint_is_rejected_without_write(self) -> None:
        self.init()
        self.run_cli(
            "attempt",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "0",
        )
        error, _ = self.run_cli(
            "failure",
            "--path",
            str(self.ledger),
            "--expected-revision",
            "1",
            "--fingerprint",
            "not-a-fingerprint",
            expected_exit=2,
        )
        self.assertEqual("INVALID_ARGUMENT", error["error"]["code"])
        ledger = self.load()
        self.assertEqual(1, ledger["revision"])
        self.assertEqual(1, ledger["activeAttempt"])


if __name__ == "__main__":
    unittest.main()
