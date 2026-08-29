from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "harness_workflow.py"
SPEC = importlib.util.spec_from_file_location("harness_workflow_execution", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
harness_workflow = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(harness_workflow)


class TaskExecutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.project = Path(self.temporary_directory.name) / "fixture"
        self.project.mkdir()
        self.root = self.project / "spec"
        harness_workflow.command_init(argparse.Namespace(
            project=str(self.project),
            root="spec",
        ))

    def add_research_track(self, name: str) -> int:
        state = harness_workflow.load_state(self.root)
        number = state["nextTrack"]
        harness_workflow.command_new_track(argparse.Namespace(
            project=str(self.project),
            root="spec",
            name=name,
            title=name.replace("-", " ").title(),
            depends_on_track=None,
        ))
        track_dir = self.root / f"track-{number:02d}-{name}"
        spec_path = track_dir / "SPEC.md"
        spec_path.write_text(
            spec_path.read_text(encoding="utf-8").replace("TODO.", "Defined.")
            + "\nArchitecture: [ARD](../../docs/ARD.md).\n",
            encoding="utf-8",
        )
        harness_workflow.command_set_status(argparse.Namespace(
            project=str(self.project),
            root="spec",
            track=number,
            status="research",
        ))
        return number

    def add_research_task(self, name: str, work_area: str = "src/shared") -> int:
        number = self.add_research_track(name)
        self.new_research_task(number, [work_area])
        return number

    def new_research_task(self, track: int, work_areas: list[str]) -> None:
        harness_workflow.command_new_task(argparse.Namespace(
            project=str(self.project),
            root="spec",
            track=track,
            name="shared-change",
            title="Shared Change",
            depends_on=None,
            work_area=work_areas,
            concurrency="research",
            role="research",
        ))

    def start(self, track: int) -> None:
        harness_workflow.command_start_task(argparse.Namespace(
            project=str(self.project),
            root="spec",
            track=track,
            task=1,
            owner=None,
        ))

    def test_cross_track_overlap_blocks_second_start(self) -> None:
        first = self.add_research_task("first-track")
        second = self.add_research_task("second-track")
        self.start(first)

        with self.assertRaisesRegex(
            harness_workflow.HarnessError,
            r"01\.01/001-shared-change\.md",
        ):
            self.start(second)

        state = harness_workflow.load_state(self.root)
        self.assertEqual("in-progress", state["activeTracks"][0]["tasks"][0]["status"])
        self.assertEqual("ready", state["activeTracks"][1]["tasks"][0]["status"])

    def test_validator_rejects_saved_cross_track_conflict(self) -> None:
        first = self.add_research_task("first-track")
        self.add_research_task("second-track")
        self.start(first)
        state = harness_workflow.load_state(self.root)
        state["activeTracks"][1]["tasks"][0]["status"] = "in-progress"
        harness_workflow.save_state(self.root, state)

        with self.assertRaisesRegex(
            harness_workflow.HarnessError,
            "in-progress tasks conflict",
        ):
            harness_workflow.validate_v2(self.root, state)

    def test_equivalent_work_area_forms_are_canonicalized_and_conflict(self) -> None:
        first = self.add_research_task("first-track", "src/shared")
        second = self.add_research_task("second-track", "./src//shared/")
        state = harness_workflow.load_state(self.root)
        self.assertEqual(
            "src/shared",
            state["activeTracks"][1]["tasks"][0]["workAreas"][0],
        )
        self.start(first)

        with self.assertRaisesRegex(harness_workflow.HarnessError, r"01\.01"):
            self.start(second)

    def test_new_task_rejects_absolute_traversal_and_ambiguous_work_areas(self) -> None:
        track = self.add_research_track("invalid-work-areas")
        invalid = [
            "/src/shared",
            "C:/src/shared",
            "C:\\src\\shared",
            "C:src",
            "\\\\server\\share",
            ".",
            "..",
            "src/../shared",
            "src/ shared",
            "src\x00/shared",
        ]
        for work_area in invalid:
            with self.subTest(work_area=work_area):
                with self.assertRaises(harness_workflow.HarnessError):
                    self.new_research_task(track, [work_area])
        state = harness_workflow.load_state(self.root)
        self.assertEqual([], state["activeTracks"][0]["tasks"])
        track_dir = self.root / "track-01-invalid-work-areas"
        self.assertEqual([], list(track_dir.glob("[0-9]*.md")))

    def test_validator_rejects_noncanonical_work_area(self) -> None:
        self.add_research_task("invalid-saved-area")
        state = harness_workflow.load_state(self.root)
        state["activeTracks"][0]["tasks"][0]["workAreas"] = ["./src/shared"]

        with self.assertRaisesRegex(
            harness_workflow.HarnessError,
            "workArea is not canonical",
        ):
            harness_workflow.validate_v2(self.root, state)

    def test_active_status_markers_must_match_state(self) -> None:
        track = self.add_research_track("status-mismatch")
        track_dir = self.root / f"track-{track:02d}-status-mismatch"
        state = harness_workflow.load_state(self.root)
        for filename, replacement in [
            ("README.md", "Track status: **Paused**."),
            ("SPEC.md", "**Paused.**"),
        ]:
            path = track_dir / filename
            original = path.read_text(encoding="utf-8")
            harness_workflow.set_status_in_file(path, replacement)
            altered = path.read_text(encoding="utf-8")
            path.write_text(
                altered.replace(replacement, f"{replacement}\n\n**Research**", 1),
                encoding="utf-8",
            )
            with self.subTest(filename=filename):
                with self.assertRaisesRegex(
                    harness_workflow.HarnessError,
                    "active status marker mismatch",
                ):
                    harness_workflow.validate_v2(self.root, state)
            path.write_text(original, encoding="utf-8")
        harness_workflow.validate_v2(self.root, state)

    def test_terminal_transition_rejects_in_progress_task_without_mutation(self) -> None:
        track = self.add_research_task("terminal-in-progress")
        self.start(track)
        before_state = harness_workflow.state_path(self.root).read_bytes()
        track_dir = self.root / "track-01-terminal-in-progress"
        before_readme = (track_dir / "README.md").read_bytes()
        before_spec = (track_dir / "SPEC.md").read_bytes()

        with self.assertRaisesRegex(
            harness_workflow.HarnessError,
            "Cannot close a track while tasks are in progress",
        ):
            harness_workflow.command_set_status(argparse.Namespace(
                project=str(self.project),
                root="spec",
                track=track,
                status="paused",
            ))

        self.assertEqual(before_state, harness_workflow.state_path(self.root).read_bytes())
        self.assertEqual(before_readme, (track_dir / "README.md").read_bytes())
        self.assertEqual(before_spec, (track_dir / "SPEC.md").read_bytes())

    def test_paused_and_superseded_tracks_cannot_start_tasks(self) -> None:
        for name, status in [("paused-track", "paused"), ("superseded-track", "superseded")]:
            track = self.add_research_task(name, f"src/{name}")
            harness_workflow.command_set_status(argparse.Namespace(
                project=str(self.project),
                root="spec",
                track=track,
                status=status,
            ))
            before = harness_workflow.load_state(self.root)["revision"]
            with self.assertRaisesRegex(
                harness_workflow.HarnessError,
                "only in Research or Approved",
            ):
                self.start(track)
            self.assertEqual(before, harness_workflow.load_state(self.root)["revision"])

    def test_concurrent_cli_starts_are_serialized(self) -> None:
        first = self.add_research_task("first-track")
        second = self.add_research_task("second-track")
        commands = [
            [
                sys.executable,
                "-B",
                str(SCRIPT),
                "start-task",
                str(self.project),
                str(track),
                "1",
            ]
            for track in [first, second]
        ]
        processes = [
            subprocess.Popen(
                command,
                cwd=self.project,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for command in commands
        ]
        results = [process.communicate(timeout=15) for process in processes]
        return_codes = sorted(process.returncode for process in processes)

        self.assertEqual([0, 2], return_codes, results)
        state = harness_workflow.load_state(self.root)
        statuses = [track["tasks"][0]["status"] for track in state["activeTracks"]]
        self.assertEqual(1, statuses.count("in-progress"))
        self.assertEqual(1, statuses.count("ready"))
        harness_workflow.validate_v2(self.root, state)


if __name__ == "__main__":
    unittest.main()
