from __future__ import annotations

import argparse
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "harness_workflow.py"
SPEC = importlib.util.spec_from_file_location("harness_workflow_state", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
harness_workflow = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(harness_workflow)


class StateSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.project = Path(self.temporary_directory.name) / "fixture"
        self.project.mkdir()
        self.root = self.project / "spec"
        harness_workflow.command_init(argparse.Namespace(
            project=str(self.project),
            root="spec",
            language="en",
            mirror_language=None,
        ))

    def test_state_revision_changes_only_after_successful_state_mutation(self) -> None:
        self.assertEqual(0, harness_workflow.load_state(self.root)["revision"])
        harness_workflow.command_new_track(argparse.Namespace(
            project=str(self.project),
            root="spec",
            name="revision-track",
            title="Revision Track",
            depends_on_track=None,
        ))
        self.assertEqual(1, harness_workflow.load_state(self.root)["revision"])

        harness_workflow.command_validate(argparse.Namespace(
            project=str(self.project), root="spec"
        ))
        harness_workflow.command_inspect(argparse.Namespace(
            project=str(self.project), root="spec"
        ))
        harness_workflow.command_migrate(argparse.Namespace(
            project=str(self.project), root="spec"
        ))
        self.assertEqual(1, harness_workflow.load_state(self.root)["revision"])

        with self.assertRaisesRegex(harness_workflow.HarnessError, "kebab-case"):
            harness_workflow.command_new_track(argparse.Namespace(
                project=str(self.project),
                root="spec",
                name="INVALID",
                title="Invalid",
                depends_on_track=None,
            ))
        self.assertEqual(1, harness_workflow.load_state(self.root)["revision"])

    def test_stale_revision_does_not_overwrite_state(self) -> None:
        stale = harness_workflow.load_state(self.root)
        current = harness_workflow.load_state(self.root)
        current["nextTrack"] = 2
        harness_workflow.save_state(self.root, current)
        persisted = harness_workflow.state_path(self.root).read_bytes()

        stale["nextTrack"] = 3
        with self.assertRaisesRegex(
            harness_workflow.HarnessError,
            "revision changed",
        ):
            harness_workflow.save_state(self.root, stale)

        self.assertEqual(persisted, harness_workflow.state_path(self.root).read_bytes())

    def test_atomic_replace_failure_preserves_state_and_cleans_temp_file(self) -> None:
        state = harness_workflow.load_state(self.root)
        original = harness_workflow.state_path(self.root).read_bytes()
        state["nextTrack"] = 2

        with mock.patch.object(
            harness_workflow.os,
            "replace",
            side_effect=OSError("simulated replace failure"),
        ):
            with self.assertRaisesRegex(OSError, "simulated replace failure"):
                harness_workflow.save_state(self.root, state)

        self.assertEqual(0, state["revision"])
        self.assertEqual(original, harness_workflow.state_path(self.root).read_bytes())
        self.assertEqual([], list(self.root.glob(".spec-state.json.*.tmp")))

    def test_lock_timeout_does_not_mutate_state(self) -> None:
        original = harness_workflow.state_path(self.root).read_bytes()
        with harness_workflow.workflow_lock(self.root):
            with self.assertRaisesRegex(
                harness_workflow.HarnessError,
                "Timed out waiting",
            ):
                with harness_workflow.workflow_lock(self.root, timeout=0.05):
                    self.fail("Nested lock unexpectedly succeeded")
        self.assertEqual(original, harness_workflow.state_path(self.root).read_bytes())

    def test_migrate_v1_and_v2_to_v3_without_rewriting_archives(self) -> None:
        for source_version in [1, 2]:
            with self.subTest(source_version=source_version):
                with tempfile.TemporaryDirectory() as temporary_directory:
                    project = Path(temporary_directory) / "fixture"
                    project.mkdir()
                    root = project / "spec"
                    harness_workflow.command_init(argparse.Namespace(
                        project=str(project),
                        root="spec",
                        language="en",
                        mirror_language=None,
                    ))
                    state = harness_workflow.load_state(root)
                    state["schemaVersion"] = source_version
                    state.pop("revision")
                    state_path = harness_workflow.state_path(root)
                    state_path.write_bytes(harness_workflow.serialized_state(state))
                    archive_sentinel = root / "archive" / "legacy-snapshot.bin"
                    archive_sentinel.write_bytes(b"legacy archive bytes\x00\xff")
                    archive_contents = {
                        path.name: path.read_bytes()
                        for path in (root / "archive").iterdir()
                        if path.is_file()
                    }

                    harness_workflow.command_migrate(argparse.Namespace(
                        project=str(project), root="spec"
                    ))

                    migrated = harness_workflow.load_state(root)
                    self.assertEqual(3, migrated["schemaVersion"])
                    self.assertEqual(0, migrated["revision"])
                    self.assertEqual(
                        archive_contents,
                        {
                            path.name: path.read_bytes()
                            for path in (root / "archive").iterdir()
                            if path.is_file()
                        },
                    )
                    harness_workflow.validate_v2(root, migrated)


if __name__ == "__main__":
    unittest.main()
