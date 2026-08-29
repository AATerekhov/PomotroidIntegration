from __future__ import annotations

import argparse
import importlib.util
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "harness_workflow.py"
SPEC = importlib.util.spec_from_file_location("harness_workflow", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
harness_workflow = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(harness_workflow)


class ArchiveTrackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.project = Path(self.temporary_directory.name) / "fixture"
        self.project.mkdir()
        harness_workflow.command_init(argparse.Namespace(
            project=str(self.project),
            root="spec",
        ))
        harness_workflow.command_new_track(argparse.Namespace(
            project=str(self.project),
            root="spec",
            name="archive-links",
            title="Archive Links",
            depends_on_track=None,
        ))
        self.source = self.project / "spec" / "track-01-archive-links"
        self.destination = (
            self.project
            / "spec"
            / "archive"
            / "2026-08-29-track-01-archive-links"
        )
        spec_path = self.source / "SPEC.md"
        spec_path.write_text(
            spec_path.read_text(encoding="utf-8").replace("TODO.", "Defined.")
            + '\nArchive reference: [ARD](<../../docs/ARD.md#architecture> "Architecture").\n'
            + '\nReference archive: [ARD][ard-reference].\n\n'
            + '[ard-reference]: <../../docs/ARD.md#architecture> "Architecture reference"\n',
            encoding="utf-8",
        )
        harness_workflow.command_set_status(argparse.Namespace(
            project=str(self.project),
            root="spec",
            track=1,
            status="research",
        ))
        harness_workflow.command_new_task(argparse.Namespace(
            project=str(self.project),
            root="spec",
            track=1,
            name="archive-content",
            title="Archive Content",
            depends_on=None,
            work_area=["docs/archive"],
            concurrency="research",
            role="research",
        ))
        harness_workflow.command_set_status(argparse.Namespace(
            project=str(self.project),
            root="spec",
            track=1,
            status="paused",
        ))
        ard_path = self.project / "docs" / "ARD.md"
        ard_path.write_text(
            ard_path.read_text(encoding="utf-8")
            + "\nTrack reference: [SPEC](../spec/track-01-archive-links/SPEC.md#status).\n"
            + "\nReference track: [SPEC][track-spec].\n\n"
            + "[track-spec]: ../spec/track-01-archive-links/SPEC.md#status 'Track specification'\n",
            encoding="utf-8",
        )
        harness_workflow.validate_v2(
            self.project / "spec",
            harness_workflow.load_state(self.project / "spec"),
        )

    def test_archive_validation_rejects_missing_task_file(self) -> None:
        harness_workflow.command_archive_track(self.archive_args())
        (self.destination / "001-archive-content.md").unlink()

        with self.assertRaisesRegex(
            harness_workflow.HarnessError,
            "archived task file mismatch",
        ):
            harness_workflow.validate_v2(
                self.project / "spec",
                harness_workflow.load_state(self.project / "spec"),
            )

    def test_archive_validation_rejects_extra_task_file(self) -> None:
        harness_workflow.command_archive_track(self.archive_args())
        source = self.destination / "001-archive-content.md"
        (self.destination / "002-extra.md").write_bytes(source.read_bytes())

        with self.assertRaisesRegex(
            harness_workflow.HarnessError,
            "archived task file mismatch",
        ):
            harness_workflow.validate_v2(
                self.project / "spec",
                harness_workflow.load_state(self.project / "spec"),
            )

    def test_archive_validation_rejects_invalid_task_registration(self) -> None:
        harness_workflow.command_archive_track(self.archive_args())
        state = harness_workflow.load_state(self.project / "spec")
        state["archivedTracks"][0]["tasks"][0]["task"] = 2

        with self.assertRaisesRegex(
            harness_workflow.HarnessError,
            "invalid archived task identity",
        ):
            harness_workflow.validate_v2(self.project / "spec", state)

    def test_archive_validation_accepts_legacy_task_without_execution_section(self) -> None:
        harness_workflow.command_archive_track(self.archive_args())
        task_path = self.destination / "001-archive-content.md"
        text = task_path.read_text(encoding="utf-8")
        text = text.replace(harness_workflow.MARKER_V2, harness_workflow.MARKER_V1)
        text = re.sub(
            r"^## Execution\s*$.*?(?=^## )",
            "",
            text,
            count=1,
            flags=re.MULTILINE | re.DOTALL,
        )
        task_path.write_text(text, encoding="utf-8")
        self.assertNotIn("## Execution", text)

        harness_workflow.validate_v2(
            self.project / "spec",
            harness_workflow.load_state(self.project / "spec"),
        )

    def test_validation_rejects_broken_reference_definition(self) -> None:
        readme = self.source / "README.md"
        readme.write_text(
            readme.read_text(encoding="utf-8")
            + "\n[missing-reference]: ../../docs/does-not-exist.md\n",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(
            harness_workflow.HarnessError,
            "broken Markdown link",
        ):
            harness_workflow.validate_v2(
                self.project / "spec",
                harness_workflow.load_state(self.project / "spec"),
            )

    def test_validation_ignores_links_inside_fenced_and_indented_code(self) -> None:
        readme = self.source / "README.md"
        readme.write_text(
            readme.read_text(encoding="utf-8")
            + "\n```markdown\n"
            + "[fenced-inline](../../docs/missing-fenced-inline.md)\n"
            + "[fenced-reference]: ../../docs/missing-fenced-reference.md\n"
            + "```\n\n"
            + "~~~markdown\n"
            + "[tilde-reference]: ../../docs/missing-tilde-reference.md\n"
            + "~~~\n\n"
            + "    [indented-inline](../../docs/missing-indented-inline.md)\n"
            + "\t[indented-reference]: ../../docs/missing-indented-reference.md\n",
            encoding="utf-8",
        )

        harness_workflow.validate_v2(
            self.project / "spec",
            harness_workflow.load_state(self.project / "spec"),
        )

    def archive_args(self) -> argparse.Namespace:
        return argparse.Namespace(
            project=str(self.project),
            root="spec",
            track=1,
            date="2026-08-29",
        )

    def test_archive_rebases_links_in_both_directions(self) -> None:
        harness_workflow.command_archive_track(self.archive_args())

        self.assertFalse(self.source.exists())
        self.assertTrue(self.destination.is_dir())
        archived_spec = (self.destination / "SPEC.md").read_text(encoding="utf-8")
        self.assertIn(
            '[ARD](<../../../docs/ARD.md#architecture> "Architecture")',
            archived_spec,
        )
        self.assertIn(
            '[ard-reference]: <../../../docs/ARD.md#architecture> "Architecture reference"',
            archived_spec,
        )
        ard = (self.project / "docs" / "ARD.md").read_text(encoding="utf-8")
        self.assertIn(
            "[SPEC](../spec/archive/2026-08-29-track-01-archive-links/SPEC.md#status)",
            ard,
        )
        self.assertIn(
            "[track-spec]: ../spec/archive/2026-08-29-track-01-archive-links/SPEC.md#status 'Track specification'",
            ard,
        )
        state = harness_workflow.load_state(self.project / "spec")
        self.assertEqual([], state["activeTracks"])
        self.assertEqual(
            "archive/2026-08-29-track-01-archive-links",
            state["archivedTracks"][0]["path"],
        )
        harness_workflow.validate_v2(self.project / "spec", state)

    def test_archive_does_not_rebase_links_inside_code_blocks(self) -> None:
        spec_path = self.source / "SPEC.md"
        spec_examples = (
            "\n```markdown\n"
            "[ARD](../../docs/ARD.md#fenced)\n"
            "[ard-code]: ../../docs/ARD.md#reference\n"
            "```\n\n"
            "    [ARD](../../docs/ARD.md#indented)\n"
        )
        spec_path.write_text(
            spec_path.read_text(encoding="utf-8") + spec_examples,
            encoding="utf-8",
        )
        ard_path = self.project / "docs" / "ARD.md"
        ard_examples = (
            "\n~~~markdown\n"
            "[SPEC](../spec/track-01-archive-links/SPEC.md#fenced)\n"
            "[spec-code]: ../spec/track-01-archive-links/SPEC.md#reference\n"
            "~~~\n\n"
            "    [SPEC](../spec/track-01-archive-links/SPEC.md#indented)\n"
        )
        ard_path.write_text(
            ard_path.read_text(encoding="utf-8") + ard_examples,
            encoding="utf-8",
        )

        harness_workflow.command_archive_track(self.archive_args())

        archived_spec = (self.destination / "SPEC.md").read_text(encoding="utf-8")
        archived_ard = ard_path.read_text(encoding="utf-8")
        self.assertIn(spec_examples, archived_spec)
        self.assertIn(ard_examples, archived_ard)

    def test_archived_terminal_track_rejects_in_progress_task(self) -> None:
        harness_workflow.command_archive_track(self.archive_args())
        state = harness_workflow.load_state(self.project / "spec")
        state["archivedTracks"][0]["tasks"][0]["status"] = "in-progress"

        with self.assertRaisesRegex(
            harness_workflow.HarnessError,
            "terminal archived track has in-progress task",
        ):
            harness_workflow.validate_v2(self.project / "spec", state)

    def test_archive_rolls_back_directory_documents_and_state_on_save_failure(self) -> None:
        state_path = self.project / "spec" / "spec-state.json"
        spec_path = self.source / "SPEC.md"
        ard_path = self.project / "docs" / "ARD.md"
        original_state = state_path.read_bytes()
        original_spec = spec_path.read_bytes()
        original_ard = ard_path.read_bytes()

        with mock.patch.object(
            harness_workflow,
            "save_state",
            side_effect=OSError("simulated save failure"),
        ):
            with self.assertRaisesRegex(
                harness_workflow.HarnessError,
                "Archive failed and was rolled back",
            ):
                harness_workflow.command_archive_track(self.archive_args())

        self.assertTrue(self.source.is_dir())
        self.assertFalse(self.destination.exists())
        self.assertEqual(original_state, state_path.read_bytes())
        self.assertEqual(original_spec, spec_path.read_bytes())
        self.assertEqual(original_ard, ard_path.read_bytes())
        harness_workflow.validate_v2(
            self.project / "spec",
            harness_workflow.load_state(self.project / "spec"),
        )


if __name__ == "__main__":
    unittest.main()
