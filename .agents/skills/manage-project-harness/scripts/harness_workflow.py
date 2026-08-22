#!/usr/bin/env python3
"""Maintain a dependency-aware, architecture-gated repository harness."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path


SCHEMA_VERSION = 2
MARKER_V1 = "<!-- manage-spec-workflow:v1 -->"
MARKER_V2 = "<!-- manage-project-harness:v2 -->"
STATUS_MARKER = "<!-- workflow-status -->"
TASK_LIST_MARKER = "<!-- workflow-task-list -->"
PLAN_START = "<!-- harness-execution-plan:start -->"
PLAN_END = "<!-- harness-execution-plan:end -->"
STATUSES = {"draft", "research", "approved", "implemented", "paused", "superseded"}
TASK_ALLOWED = {"research", "approved"}
ARCHITECTURE_IMPACTS = {"review-required", "none", "ard", "adr"}
TASK_STATUSES = {"open", "ready", "in-progress", "blocked", "complete"}
CONCURRENCY_CLASSES = {"isolated", "shared-files", "integration", "research"}
TASK_ROLES = {"implementation", "verification", "integration", "research"}
STATUS_LABELS = {
    "draft": "Draft",
    "research": "Research",
    "approved": "Approved",
    "implemented": "Implemented",
    "paused": "Paused",
    "superseded": "Superseded",
}
SPEC_HEADINGS = [
    "Status",
    "Problem and Context",
    "Goals",
    "Non-Goals",
    "Requirements",
    "Constraints",
    "Acceptance Criteria",
    "Technical Decisions / Assumptions",
    "Verification",
    "Traceability",
]
TASK_HEADINGS = [
    "Context",
    "Goal",
    "Scope",
    "Out Of Scope",
    "Requirements",
    "Acceptance Criteria",
    "Technical Decisions / Assumptions",
    "Execution",
    "Verification",
    "Traceability",
]
TRACK_RE = re.compile(r"track-(\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)")
NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
LANG_RE = re.compile(r"[a-z]{2}(?:-[A-Z]{2})?")
TEMPLATES = Path(__file__).resolve().parent.parent / "assets" / "templates"


class HarnessError(RuntimeError):
    pass


def fail(message: str) -> None:
    raise HarnessError(message)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.write_text(text.rstrip() + "\n", encoding="utf-8")


def write_new(path: Path, text: str) -> None:
    if path.exists():
        fail(f"Refusing to overwrite existing path: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, text)


def render_template(name: str, **values: object) -> str:
    text = read_text(TEMPLATES / name)
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    unresolved = re.findall(r"{{[A-Z0-9_]+}}", text)
    if unresolved:
        fail(f"Unresolved template values in {name}: {sorted(set(unresolved))}")
    return text


def project_path(value: str) -> Path:
    return Path(value).resolve()


def workflow_root(project: Path, root_name: str) -> Path:
    return project / root_name


def state_path(root: Path) -> Path:
    return root / "spec-state.json"


def load_state(root: Path) -> dict:
    path = state_path(root)
    if not path.is_file():
        fail(f"Workflow state is missing: {path}")
    try:
        state = json.loads(read_text(path))
    except (json.JSONDecodeError, OSError) as exc:
        fail(f"Cannot read workflow state: {exc}")
    if not isinstance(state, dict):
        fail("Workflow state must be a JSON object")
    return state


def save_state(root: Path, state: dict) -> None:
    write_text(state_path(root), json.dumps(state, indent=2, ensure_ascii=False))


def headings(path: Path) -> list[str]:
    return re.findall(r"^## (.+?)\s*$", read_text(path), re.MULTILINE)


def section_body(text: str, heading: str) -> str:
    match = re.search(
        rf"^## {re.escape(heading)}\s*$\n(.*?)(?=^## |\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    return match.group(1).strip() if match else ""


def body_is_meaningful(body: str) -> bool:
    meaningful: list[str] = []
    for line in body.splitlines():
        stripped = re.sub(r"<!--.*?-->", "", line).strip().strip("-*` ")
        if not stripped or stripped.lower() in {"todo.", "todo", "tbd", "none", "n/a"}:
            continue
        if stripped.lower().startswith("todo:"):
            continue
        meaningful.append(stripped)
    return bool(meaningful)


def specification_is_complete(path: Path) -> bool:
    text = read_text(path)
    return all(body_is_meaningful(section_body(text, heading)) for heading in SPEC_HEADINGS[1:])


def verification_is_meaningful(path: Path) -> bool:
    return body_is_meaningful(section_body(read_text(path), "Verification"))


def find_track(state: dict, number: int) -> dict:
    track = next((item for item in state.get("activeTracks", []) if item.get("track") == number), None)
    if track is None:
        fail(f"Active track {number:02d} was not found")
    return track


def find_task(track: dict, number: int) -> dict:
    task = next((item for item in track.get("tasks", []) if item.get("task") == number), None)
    if task is None:
        fail(f"Task {track['track']:02d}.{number:02d} was not found")
    return task


def mirror_paths(track_dir: Path, state: dict, filename: str) -> list[Path]:
    return [track_dir / language / filename for language in state.get("mirrorLanguages", [])]


def set_status_in_file(path: Path, replacement: str) -> None:
    text = read_text(path)
    if STATUS_MARKER not in text:
        fail(f"Status marker is missing: {path}")
    pattern = re.compile(rf"({re.escape(STATUS_MARKER)}\s*\n)(?:\s*\n)?(?:\*\*[^\n]+\*\*|Track status: \*\*[^\n]+\*\*\.)")
    updated, count = pattern.subn(rf"\1{replacement}", text, count=1)
    if count != 1:
        fail(f"Cannot update workflow status in {path}")
    write_text(path, updated)


def architecture_gate_errors(project: Path, track: dict) -> list[str]:
    architecture = track.get("architecture", {})
    impact = architecture.get("impact")
    records = architecture.get("records", [])
    errors: list[str] = []
    if impact not in ARCHITECTURE_IMPACTS:
        return ["architecture impact is missing or invalid"]
    if impact == "review-required":
        errors.append("architecture impact still requires review")
    if impact != "adr" and records:
        errors.append("ADR records are allowed only when architecture impact is adr")
    if impact == "adr" and not records:
        errors.append("ADR impact requires at least one governing record")
    for record in records:
        path = project / record
        if not path.is_file():
            errors.append(f"governing ADR is missing: {record}")
            continue
        status = section_body(read_text(path), "Status")
        if not re.search(r"\bAccepted\b", status, re.IGNORECASE):
            errors.append(f"governing ADR is not Accepted: {record}")
    return errors


def normalized_area(value: str) -> str:
    return value.replace("\\", "/").strip().strip("/").lower() or "repository"


def areas_overlap(left: str, right: str) -> bool:
    left = normalized_area(left)
    right = normalized_area(right)
    if "repository" in {left, right}:
        return True
    return left == right or left.startswith(right + "/") or right.startswith(left + "/")


def tasks_conflict(left: dict, right: dict) -> bool:
    if "integration" in {left.get("concurrency"), right.get("concurrency")}:
        return True
    return any(
        areas_overlap(a, b)
        for a in left.get("workAreas", ["repository"])
        for b in right.get("workAreas", ["repository"])
    )


def compute_waves(track: dict, available_agents: int) -> list[list[int]]:
    if available_agents < 1:
        fail("Available agents must be at least 1")
    tasks = {task["task"]: task for task in track.get("tasks", [])}
    remaining = set(tasks)
    scheduled: set[int] = set()
    waves: list[list[int]] = []
    while remaining:
        candidates = sorted(
            number for number in remaining
            if set(tasks[number].get("dependsOn", [])) <= scheduled
        )
        if not candidates:
            fail(f"Task dependency cycle in track {track['track']:02d}")
        wave: list[int] = []
        for number in candidates:
            if len(wave) >= available_agents:
                break
            if all(not tasks_conflict(tasks[number], tasks[other]) for other in wave):
                wave.append(number)
        if not wave:
            wave = [candidates[0]]
        waves.append(wave)
        remaining.difference_update(wave)
        scheduled.update(wave)
    return waves


def refresh_readiness(track: dict) -> None:
    complete = {task["task"] for task in track.get("tasks", []) if task.get("status") == "complete"}
    for task in track.get("tasks", []):
        if task.get("status") in {"in-progress", "blocked", "complete"}:
            continue
        task["status"] = "ready" if set(task.get("dependsOn", [])) <= complete else "open"


def plan_text(track: dict, waves: list[list[int]]) -> str:
    by_number = {task["task"]: task for task in track.get("tasks", [])}
    if not waves:
        return "Planning is unavailable until tasks exist."
    lines: list[str] = []
    for index, wave in enumerate(waves, start=1):
        labels = [f"`{by_number[number]['path']}`" for number in wave]
        lines.append(f"- Wave {index}: " + ", ".join(labels))
    peak = max(len(wave) for wave in waves)
    ready = [f"`{task['path']}`" for task in track["tasks"] if task.get("status") == "ready"]
    blocked = [f"`{task['path']}`" for task in track["tasks"] if task.get("status") == "blocked"]
    integration = any(task.get("role") == "integration" for task in track["tasks"])
    lines.extend([
        f"- Recommended peak concurrency: **{peak}**.",
        f"- Integration owner required: **{'yes' if integration else 'no'}**.",
        "- Ready now: " + (", ".join(ready) if ready else "none") + ".",
        "- Blocked: " + (", ".join(blocked) if blocked else "none") + ".",
    ])
    return "\n".join(lines)


def ensure_plan_section(path: Path) -> None:
    text = read_text(path)
    if PLAN_START in text and PLAN_END in text:
        return
    section = f"## Execution Plan\n\n{PLAN_START}\nPlanning is unavailable until tasks exist.\n{PLAN_END}\n\n"
    if "## Execution Notes" in text:
        text = text.replace("## Execution Notes", section + "## Execution Notes", 1)
    else:
        text = text.rstrip() + "\n\n" + section
    write_text(path, text)


def write_plan(track_dir: Path, state: dict, track: dict, waves: list[list[int]]) -> None:
    replacement = f"{PLAN_START}\n{plan_text(track, waves)}\n{PLAN_END}"
    for path in [track_dir / "README.md", *mirror_paths(track_dir, state, "README.md")]:
        ensure_plan_section(path)
        text = read_text(path)
        updated, count = re.subn(
            rf"{re.escape(PLAN_START)}.*?{re.escape(PLAN_END)}",
            replacement,
            text,
            count=1,
            flags=re.DOTALL,
        )
        if count != 1:
            fail(f"Cannot update execution plan in {path}")
        write_text(path, updated)


def sync_task_list(track_dir: Path, state: dict, track: dict) -> None:
    lines = [
        f"- [{'x' if task.get('status') == 'complete' else ' '}] `{task['path']}`"
        for task in track.get("tasks", [])
    ]
    if lines:
        body = "\n\n".join(lines)
    elif track.get("status") == "draft":
        body = "No tasks may be added while this specification is Draft."
    else:
        body = "No tasks yet."
    replacement = f"{TASK_LIST_MARKER}\n\n{body}\n"
    for path in [track_dir / "README.md", *mirror_paths(track_dir, state, "README.md")]:
        text = read_text(path)
        updated, count = re.subn(
            rf"{re.escape(TASK_LIST_MARKER)}.*?(?=\n## Execution Plan)",
            replacement,
            text,
            count=1,
            flags=re.DOTALL,
        )
        if count != 1:
            fail(f"Cannot synchronize task list in {path}")
        write_text(path, updated)


def validate_v2(root: Path, state: dict) -> None:
    project = root.parent
    errors: list[str] = []
    if state.get("schemaVersion") != SCHEMA_VERSION:
        errors.append(f"schemaVersion must be {SCHEMA_VERSION}")
    if state.get("root") != root.name:
        errors.append("state root does not match directory name")
    if state.get("archiveRoot") != "archive" or not (root / "archive").is_dir():
        errors.append("archive/ is missing or archiveRoot is invalid")
    if not (root / "README.md").is_file() or MARKER_V2 not in read_text(root / "README.md"):
        errors.append("workflow README is missing the v2 marker")
    if not (root / "backlog.md").is_file():
        errors.append("backlog.md is missing")
    harness = state.get("harness", {})
    for key in ["agents", "architecture", "adrRoot"]:
        value = harness.get(key)
        if not isinstance(value, str) or not (project / value).exists():
            errors.append(f"harness.{key} path is missing or invalid")

    mirrors = state.get("mirrorLanguages", [])
    if len(mirrors) != len(set(mirrors)) or any(not LANG_RE.fullmatch(value) for value in mirrors):
        errors.append("mirrorLanguages contains duplicates or invalid codes")
    if state.get("canonicalLanguage") in mirrors:
        errors.append("canonicalLanguage is also configured as a mirror")

    active = state.get("activeTracks", [])
    numbers = [track.get("track") for track in active]
    if len(numbers) != len(set(numbers)):
        errors.append("active track numbers are not unique")
    expected_dirs = {track.get("path") for track in active}
    actual_dirs = {path.name for path in root.iterdir() if path.is_dir() and TRACK_RE.fullmatch(path.name)}
    if expected_dirs != actual_dirs:
        errors.append(f"active track directory mismatch: state={sorted(expected_dirs)}, disk={sorted(actual_dirs)}")

    for track in active:
        track_dir = root / str(track.get("path", ""))
        match = TRACK_RE.fullmatch(str(track.get("path", "")))
        if not match or int(match.group(1)) != track.get("track") or match.group(2) != track.get("name"):
            errors.append(f"invalid track identity: {track}")
            continue
        status = track.get("status")
        if status not in STATUSES:
            errors.append(f"invalid status for {track['path']}")
        readme = track_dir / "README.md"
        spec = track_dir / "SPEC.md"
        if not readme.is_file() or not spec.is_file():
            errors.append(f"README.md or SPEC.md missing in {track['path']}")
            continue
        readme_text = read_text(readme)
        if MARKER_V2 not in readme_text or PLAN_START not in readme_text or PLAN_END not in readme_text:
            errors.append(f"v2 markers are missing in {track['path']}/README.md")
        missing_spec = [heading for heading in SPEC_HEADINGS if heading not in headings(spec)]
        if missing_spec:
            errors.append(f"{track['path']}/SPEC.md missing headings: {missing_spec}")
        if status in TASK_ALLOWED | {"implemented"} and not specification_is_complete(spec):
            errors.append(f"agreed specification contains empty or placeholder sections: {track['path']}")
        if status in {"approved", "implemented"}:
            errors.extend(f"{track['path']}: {message}" for message in architecture_gate_errors(project, track))
        architecture = track.get("architecture", {})
        impact = architecture.get("impact")
        records = architecture.get("records", [])
        if impact not in ARCHITECTURE_IMPACTS:
            errors.append(f"invalid architecture impact in {track['path']}")
        if not isinstance(records, list):
            errors.append(f"architecture records must be a list in {track['path']}")
        else:
            if impact == "adr" and not records:
                errors.append(f"ADR impact requires governing records in {track['path']}")
            if impact != "adr" and records:
                errors.append(f"only ADR impact may declare records in {track['path']}")
            for record in records:
                if not isinstance(record, str) or not (project / record).is_file():
                    errors.append(f"governing ADR is missing in {track['path']}: {record}")

        tasks = track.get("tasks", [])
        if status == "draft" and tasks:
            errors.append(f"Draft track contains tasks: {track['path']}")
        task_numbers = [task.get("task") for task in tasks]
        if len(task_numbers) != len(set(task_numbers)):
            errors.append(f"duplicate task numbers in {track['path']}")
        if track.get("lastTask") != max([number or 0 for number in task_numbers], default=0):
            errors.append(f"lastTask mismatch in {track['path']}")
        disk_tasks = sorted(path.name for path in track_dir.glob("[0-9][0-9][0-9]-*.md"))
        state_tasks = sorted(str(task.get("path")) for task in tasks)
        if disk_tasks != state_tasks:
            errors.append(f"task file mismatch in {track['path']}")
        known = set(task_numbers)
        tasks_by_number = {task.get("task"): task for task in tasks}
        for task in tasks:
            path = track_dir / str(task.get("path", ""))
            if not path.is_file():
                errors.append(f"task file is missing: {path}")
                continue
            missing = [heading for heading in TASK_HEADINGS if heading not in headings(path)]
            if missing:
                errors.append(f"{task['path']} missing headings: {missing}")
            execution = section_body(read_text(path), "Execution")
            dependency_paths = [
                f"`{tasks_by_number[number]['path']}`"
                for number in task.get("dependsOn", [])
                if number in tasks_by_number
            ]
            expected_execution = [
                "- Depends on: " + (", ".join(dependency_paths) or "none"),
                "- Work areas: " + ", ".join(f"`{value}`" for value in task.get("workAreas", [])),
                f"- Concurrency: `{task.get('concurrency')}`",
                f"- Suggested role: `{task.get('role')}`",
            ]
            if any(line not in execution for line in expected_execution):
                errors.append(f"task Execution metadata is stale: {task.get('path')}")
            if task.get("status") not in TASK_STATUSES:
                errors.append(f"invalid task status: {task.get('path')}")
            if task.get("concurrency") not in CONCURRENCY_CLASSES:
                errors.append(f"invalid concurrency class: {task.get('path')}")
            if task.get("role") not in TASK_ROLES:
                errors.append(f"invalid task role: {task.get('path')}")
            if status == "research" and task.get("role") != "research":
                errors.append(f"Research track contains non-research task: {task.get('path')}")
            work_areas = task.get("workAreas")
            if not isinstance(work_areas, list) or not work_areas or any(not isinstance(value, str) or not value.strip() for value in work_areas):
                errors.append(f"workAreas must be a non-empty string list: {task.get('path')}")
            dependencies = task.get("dependsOn")
            if not isinstance(dependencies, list) or any(not isinstance(value, int) for value in dependencies):
                errors.append(f"dependsOn must be an integer list: {task.get('path')}")
            else:
                missing_dependencies = set(dependencies) - known
                if missing_dependencies:
                    errors.append(f"unknown dependencies for {task.get('path')}: {sorted(missing_dependencies)}")
                if any(value >= task.get("task", 0) for value in dependencies):
                    errors.append(f"task depends on itself or a later task: {task.get('path')}")
            if task.get("status") == "complete" and not verification_is_meaningful(path):
                errors.append(f"completed task lacks verification evidence: {path}")
            checkbox = "x" if task.get("status") == "complete" else " "
            if f"- [{checkbox}] `{task.get('path')}`" not in readme_text:
                errors.append(f"README checkbox mismatch for {track['path']}/{task.get('path')}")
        if status == "implemented" and (not tasks or any(task.get("status") != "complete" for task in tasks)):
            errors.append(f"Implemented track is not fully complete: {track['path']}")
        try:
            computed = compute_waves(track, int(track.get("plan", {}).get("availableAgents", 1))) if tasks else []
            stored = track.get("plan", {}).get("waves", [])
            if track.get("plan", {}).get("generated") and stored != computed:
                errors.append(f"stored execution plan is stale: {track['path']}")
        except (HarnessError, TypeError, ValueError) as exc:
            errors.append(str(exc))
        expected_names = {"README.md", "SPEC.md", *state_tasks}
        for language in mirrors:
            lang_dir = track_dir / language
            actual_names = {path.name for path in lang_dir.glob("*.md")} if lang_dir.is_dir() else set()
            if actual_names != expected_names:
                errors.append(f"mirror topology mismatch in {track['path']}/{language}")
            elif any(headings(lang_dir / name) != headings(track_dir / name) for name in expected_names):
                errors.append(f"mirror heading mismatch in {track['path']}/{language}")

    all_track_numbers = [track.get("track", 0) for track in active + state.get("archivedTracks", [])]
    if state.get("nextTrack") != max(all_track_numbers, default=0) + 1:
        errors.append("nextTrack is not one greater than the highest known track")
    for archived in state.get("archivedTracks", []):
        if not (root / archived.get("path", "")).is_dir():
            errors.append(f"archived track is missing: {archived.get('path')}")
    backlog_text = read_text(root / "backlog.md") if (root / "backlog.md").is_file() else ""
    backlog_ids = re.findall(r"^## (BL-\d{3})\b", backlog_text, re.MULTILINE)
    if len(backlog_ids) != len(set(backlog_ids)):
        errors.append("backlog IDs are not unique")
    if errors:
        fail("Harness validation failed:\n- " + "\n- ".join(errors))


def command_init(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    if root.exists():
        fail(f"Workflow root already exists: {root}")
    root.mkdir(parents=True)
    (root / "archive").mkdir()
    mirrors = list(dict.fromkeys(args.mirror_language or []))
    if args.language in mirrors:
        fail("Canonical language cannot also be a mirror")
    write_new(root / "README.md", render_template("spec-README.md"))
    write_new(root / "backlog.md", render_template("backlog.md"))
    state = {
        "schemaVersion": SCHEMA_VERSION,
        "root": args.root,
        "canonicalLanguage": args.language,
        "mirrorLanguages": mirrors,
        "archiveRoot": "archive",
        "harness": {"agents": "AGENTS.md", "architecture": "docs/ARD.md", "adrRoot": "docs/adr"},
        "nextTrack": 1,
        "activeTracks": [],
        "archivedTracks": [],
    }
    save_state(root, state)
    if not (project / "AGENTS.md").exists():
        write_new(project / "AGENTS.md", render_template("AGENTS.md"))
    if not (project / "docs" / "ARD.md").exists():
        write_new(project / "docs" / "ARD.md", render_template("ARD.md", PROJECT=project.name))
    if not (project / "docs" / "adr" / "README.md").exists():
        write_new(project / "docs" / "adr" / "README.md", render_template("adr-README.md"))
    if not (project / "docs" / "adr" / "template.md").exists():
        write_new(project / "docs" / "adr" / "template.md", render_template("adr.md", NUMBER="NNNN", TITLE="Title"))
    validate_v2(root, state)
    print(f"Initialized harness: {root}")


def add_v2_marker(path: Path) -> None:
    text = read_text(path)
    if MARKER_V2 in text:
        return
    if MARKER_V1 in text:
        write_text(path, text.replace(MARKER_V1, MARKER_V2, 1))
        return
    first_line, separator, rest = text.partition("\n")
    suffix = "\n\n" + rest.lstrip("\n") if separator else "\n"
    write_text(path, first_line + "\n\n" + MARKER_V2 + suffix)


def add_execution_section(path: Path, task: dict) -> None:
    text = read_text(path)
    if "## Execution" in text:
        return
    dependencies = task.get("dependsOn", [])
    dependency_text = ", ".join(f"`{value:03d}`" for value in dependencies) or "none"
    work_area_text = ", ".join(f"`{value}`" for value in task.get("workAreas", ["repository"]))
    section = (
        "## Execution\n\n"
        "<!-- harness-task-execution:start -->\n"
        f"- Depends on: {dependency_text}\n"
        f"- Work areas: {work_area_text}\n"
        f"- Concurrency: `{task.get('concurrency', 'shared-files')}`\n"
        f"- Suggested role: `{task.get('role', 'implementation')}`\n"
        "<!-- harness-task-execution:end -->\n\n"
    )
    if "## Verification" not in text:
        fail(f"Cannot add Execution section before missing Verification heading: {path}")
    write_text(path, text.replace("## Verification", section + "## Verification", 1))


def command_migrate(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    if state.get("schemaVersion") == SCHEMA_VERSION:
        print(f"Already schema v{SCHEMA_VERSION}: {root}")
        return
    if state.get("schemaVersion") != 1:
        fail("Only schema version 1 can be migrated")
    if not (project / "AGENTS.md").exists():
        write_new(project / "AGENTS.md", render_template("AGENTS.md"))
    if not (project / "docs" / "ARD.md").exists():
        write_new(project / "docs" / "ARD.md", render_template("ARD.md", PROJECT=project.name))
    if not (project / "docs" / "adr" / "README.md").exists():
        write_new(project / "docs" / "adr" / "README.md", render_template("adr-README.md"))
    if not (project / "docs" / "adr" / "template.md").exists():
        write_new(project / "docs" / "adr" / "template.md", render_template("adr.md", NUMBER="NNNN", TITLE="Title"))
    state["schemaVersion"] = SCHEMA_VERSION
    state["harness"] = {"agents": "AGENTS.md", "architecture": "docs/ARD.md", "adrRoot": "docs/adr"}
    for path in [root / "README.md", root / "backlog.md"]:
        if path.is_file():
            text = read_text(path).replace(MARKER_V1, MARKER_V2, 1)
            text = text.replace("manage-spec-workflow", "$manage-project-harness")
            write_text(path, text)
    for track in state.get("activeTracks", []):
        track["architecture"] = {"impact": "review-required", "records": []}
        track["plan"] = {"generated": False, "availableAgents": 1, "recommendedConcurrency": 1, "waves": []}
        role = "research" if track.get("status") == "research" else "implementation"
        for task in track.get("tasks", []):
            task.update({
                "dependsOn": [],
                "workAreas": ["repository"],
                "concurrency": "shared-files",
                "role": role,
            })
            if task.get("status") != "complete":
                task["status"] = "open"
        track_dir = root / track["path"]
        for filename in ["README.md", "SPEC.md"]:
            for path in [track_dir / filename, *mirror_paths(track_dir, state, filename)]:
                add_v2_marker(path)
        for path in [track_dir / "README.md", *mirror_paths(track_dir, state, "README.md")]:
            ensure_plan_section(path)
        for task in track.get("tasks", []):
            for path in [track_dir / task["path"], *mirror_paths(track_dir, state, task["path"])]:
                add_v2_marker(path)
                add_execution_section(path, task)
        refresh_readiness(track)
        waves = compute_waves(track, 1) if track.get("tasks") else []
        track["plan"].update({
            "generated": bool(track.get("tasks")),
            "recommendedConcurrency": max([len(wave) for wave in waves], default=1),
            "waves": waves,
        })
        sync_task_list(track_dir, state, track)
        write_plan(track_dir, state, track, waves)
    save_state(root, state)
    validate_v2(root, state)
    print(f"Migrated harness schema v1 -> v{SCHEMA_VERSION}: {root}")


def command_validate(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    print(f"Valid harness: {root}")


def command_inspect(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    print(f"Harness schema: v{state['schemaVersion']}")
    print(f"Active tracks: {len(state.get('activeTracks', []))}")
    for track in state.get("activeTracks", []):
        architecture = track.get("architecture", {})
        plan = track.get("plan", {})
        print(
            f"- Track {track['track']:02d} [{track['status']}]: {track['title']} | "
            f"architecture={architecture.get('impact')} | tasks={len(track.get('tasks', []))} | "
            f"peak={plan.get('recommendedConcurrency', 1)}"
        )
        for task in track.get("tasks", []):
            dependencies = ",".join(f"{value:03d}" for value in task.get("dependsOn", [])) or "none"
            print(
                f"  - {task['task']:03d} [{task['status']}] {task['path']} | "
                f"depends={dependencies} | role={task.get('role')}"
            )
    print(f"Archived tracks: {len(state.get('archivedTracks', []))}")


def command_add_backlog(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    path = root / "backlog.md"
    text = read_text(path)
    numbers = [int(value) for value in re.findall(r"^## BL-(\d{3})\b", text, re.MULTILINE)]
    number = max(numbers, default=0) + 1
    entry = (
        f"## BL-{number:03d} - {args.title.strip()}\n\n"
        f"- **Limitation:** {args.limitation.strip()}\n"
        f"- **Risk:** {args.risk.strip()}\n"
        f"- **Decision needed:** {args.decision.strip()}\n"
    )
    write_text(path, text.rstrip() + "\n\n" + entry)
    validate_v2(root, state)
    print(f"Added BL-{number:03d}")


def command_new_track(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    if not NAME_RE.fullmatch(args.name):
        fail("Track name must be lowercase kebab-case")
    number = int(state["nextTrack"])
    dirname = f"track-{number:02d}-{args.name}"
    track_dir = root / dirname
    if track_dir.exists():
        fail(f"Track directory already exists: {track_dir}")
    track_dir.mkdir()
    values = {"TRACK_PAD": f"{number:02d}", "TITLE": args.title}
    write_new(track_dir / "README.md", render_template("track-README.md", **values))
    write_new(track_dir / "SPEC.md", render_template("SPEC.md", TITLE=args.title))
    for language in state.get("mirrorLanguages", []):
        lang_dir = track_dir / language
        lang_dir.mkdir()
        write_new(lang_dir / "README.md", render_template("track-README.md", **values))
        write_new(lang_dir / "SPEC.md", render_template("SPEC.md", TITLE=args.title))
    state["activeTracks"].append({
        "track": number,
        "name": args.name,
        "title": args.title,
        "path": dirname,
        "status": "draft",
        "architecture": {"impact": "review-required", "records": []},
        "plan": {"generated": False, "availableAgents": 1, "recommendedConcurrency": 1, "waves": []},
        "lastTask": 0,
        "tasks": [],
    })
    state["nextTrack"] = number + 1
    save_state(root, state)
    validate_v2(root, state)
    print(f"Created Draft track {number:02d}: {track_dir}")


def command_set_architecture(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    records = list(dict.fromkeys(args.record or []))
    if args.impact == "adr" and not records:
        fail("ADR impact requires at least one --record path")
    if args.impact != "adr" and records:
        fail("--record is valid only with impact adr")
    for record in records:
        if not (project / record).is_file():
            fail(f"Governing ADR does not exist: {record}")
    track["architecture"] = {"impact": args.impact, "records": records}
    save_state(root, state)
    validate_v2(root, state)
    print(f"Track {args.track:02d} architecture impact: {args.impact}")


def command_set_status(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    target = args.status
    current = track.get("status")
    transitions = {
        "draft": {"research", "approved", "paused", "superseded"},
        "research": {"approved", "paused", "superseded"},
        "approved": {"implemented", "paused", "superseded"},
        "implemented": set(),
        "paused": set(),
        "superseded": set(),
    }
    if target == current:
        print(f"Track {args.track:02d} already has status: {target}")
        return
    if target not in transitions.get(current, set()):
        fail(f"Unsupported status transition: {current} -> {target}")
    track_dir = root / track["path"]
    if target in TASK_ALLOWED and not specification_is_complete(track_dir / "SPEC.md"):
        fail("Research or Approved status requires a substantive specification")
    if target == "approved":
        gate_errors = architecture_gate_errors(project, track)
        if gate_errors:
            fail("Architecture gate failed:\n- " + "\n- ".join(gate_errors))
    if target == "implemented":
        if not track.get("tasks"):
            fail("An implemented track must contain at least one task")
        incomplete = [task["path"] for task in track["tasks"] if task.get("status") != "complete"]
        if incomplete:
            fail("Cannot mark implemented; incomplete tasks: " + ", ".join(incomplete))
        gate_errors = architecture_gate_errors(project, track)
        if gate_errors:
            fail("Architecture gate failed:\n- " + "\n- ".join(gate_errors))
    label = STATUS_LABELS[target]
    for path in [track_dir / "SPEC.md", *mirror_paths(track_dir, state, "SPEC.md")]:
        set_status_in_file(path, f"**{label}.**")
    for path in [track_dir / "README.md", *mirror_paths(track_dir, state, "README.md")]:
        set_status_in_file(path, f"Track status: **{label}**.")
    track["status"] = target
    save_state(root, state)
    validate_v2(root, state)
    print(f"Track {args.track:02d} status: {target}")


def replan_track(root: Path, state: dict, track: dict, available_agents: int | None = None) -> list[list[int]]:
    if available_agents is None:
        available_agents = int(track.get("plan", {}).get("availableAgents", 1))
    refresh_readiness(track)
    waves = compute_waves(track, available_agents) if track.get("tasks") else []
    peak = max([len(wave) for wave in waves], default=1)
    track["plan"] = {
        "generated": bool(track.get("tasks")),
        "availableAgents": available_agents,
        "recommendedConcurrency": peak,
        "waves": waves,
    }
    track_dir = root / track["path"]
    sync_task_list(track_dir, state, track)
    write_plan(track_dir, state, track, waves)
    return waves


def command_new_task(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    if track.get("status") not in TASK_ALLOWED:
        fail("Tasks may be added only to Research or Approved tracks")
    if track.get("status") == "research" and args.role != "research":
        fail("Research tracks accept only tasks with role research")
    if not NAME_RE.fullmatch(args.name):
        fail("Task name must be lowercase kebab-case")
    dependencies = sorted(set(args.depends_on or []))
    known = {task["task"] for task in track.get("tasks", [])}
    if set(dependencies) - known:
        fail("Unknown task dependencies: " + ", ".join(f"{value:03d}" for value in set(dependencies) - known))
    number = int(track.get("lastTask", 0)) + 1
    if any(value >= number for value in dependencies):
        fail("A task may depend only on earlier tasks")
    work_areas = list(dict.fromkeys(value.strip() for value in (args.work_area or ["repository"]) if value.strip()))
    if not work_areas:
        fail("At least one non-empty work area is required")
    concurrency = args.concurrency
    if args.role == "integration" and concurrency != "integration":
        fail("An integration task must use concurrency class integration")
    if args.role == "research" and concurrency not in {"research", "isolated", "shared-files"}:
        fail("A research task cannot use integration concurrency")
    filename = f"{number:03d}-{args.name}.md"
    task = {
        "task": number,
        "path": filename,
        "status": "open",
        "dependsOn": dependencies,
        "workAreas": work_areas,
        "concurrency": concurrency,
        "role": args.role,
    }
    by_number = {item["task"]: item for item in track.get("tasks", [])}
    depends_text = ", ".join(f"`{by_number[value]['path']}`" for value in dependencies) or "none"
    work_area_text = ", ".join(f"`{value}`" for value in work_areas)
    values = {
        "TRACK_PAD": f"{args.track:02d}",
        "TASK_PAD": f"{number:02d}",
        "TITLE": args.title,
        "DEPENDS_ON": depends_text,
        "WORK_AREAS": work_area_text,
        "CONCURRENCY": concurrency,
        "ROLE": args.role,
    }
    track_dir = root / track["path"]
    write_new(track_dir / filename, render_template("task.md", **values))
    for language in state.get("mirrorLanguages", []):
        write_new(track_dir / language / filename, render_template("task.md", **values))
    track["lastTask"] = number
    track["tasks"].append(task)
    replan_track(root, state, track)
    save_state(root, state)
    validate_v2(root, state)
    print(f"Created task {args.track:02d}.{number:02d}: {filename}")


def command_plan_track(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    waves = replan_track(root, state, track, args.available_agents)
    save_state(root, state)
    validate_v2(root, state)
    if not waves:
        print(f"Track {args.track:02d} has no tasks to plan")
        return
    print(f"Planned track {args.track:02d}: {len(waves)} waves, peak concurrency {max(len(wave) for wave in waves)}")


def command_start_task(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    task = find_task(track, args.task)
    refresh_readiness(track)
    if task.get("status") != "ready":
        fail(f"Task is not ready; current status: {task.get('status')}")
    task["status"] = "in-progress"
    if args.owner:
        task["owner"] = args.owner.strip()
    replan_track(root, state, track)
    save_state(root, state)
    validate_v2(root, state)
    print(f"Started task {args.track:02d}.{args.task:02d}")


def command_block_task(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    task = find_task(track, args.task)
    if task.get("status") not in {"ready", "in-progress"}:
        fail(f"Only ready or in-progress tasks can be blocked; current status: {task.get('status')}")
    task["status"] = "blocked"
    task["blockedReason"] = args.reason.strip()
    replan_track(root, state, track)
    save_state(root, state)
    validate_v2(root, state)
    print(f"Blocked task {args.track:02d}.{args.task:02d}: {args.reason.strip()}")


def command_unblock_task(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    task = find_task(track, args.task)
    if task.get("status") != "blocked":
        fail(f"Task is not blocked; current status: {task.get('status')}")
    task["status"] = "open"
    task.pop("blockedReason", None)
    replan_track(root, state, track)
    save_state(root, state)
    validate_v2(root, state)
    print(f"Unblocked task {args.track:02d}.{args.task:02d}")


def command_complete_task(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    task = find_task(track, args.task)
    if task.get("status") != "in-progress":
        fail(f"Only an in-progress task can be completed; current status: {task.get('status')}")
    path = root / track["path"] / task["path"]
    if not verification_is_meaningful(path):
        fail("Record verification evidence or `Not applicable: <reason>` before completion")
    task["status"] = "complete"
    task.pop("owner", None)
    task.pop("blockedReason", None)
    replan_track(root, state, track)
    save_state(root, state)
    validate_v2(root, state)
    print(f"Completed task {args.track:02d}.{args.task:02d}")


def command_promote_backlog(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    if track.get("status") not in TASK_ALLOWED:
        fail("Backlog promotion requires a Research or Approved track")
    path = root / "backlog.md"
    text = read_text(path)
    item = args.item.upper()
    if not re.fullmatch(r"BL-\d{3}", item):
        fail("Backlog item must look like BL-001")
    pattern = re.compile(rf"^## {re.escape(item)}\b.*?(?=^## BL-\d{{3}}\b|\Z)", re.MULTILINE | re.DOTALL)
    if not pattern.search(text):
        fail(f"Backlog item was not found: {item}")
    write_text(path, pattern.sub("", text, count=1).rstrip())
    track_dir = root / track["path"]
    for spec in [track_dir / "SPEC.md", *mirror_paths(track_dir, state, "SPEC.md")]:
        contents = read_text(spec)
        body = section_body(contents, "Traceability")
        replacement = f"- Promoted from {item}." if not body_is_meaningful(body) else body.rstrip() + f"\n- Promoted from {item}."
        contents = contents.replace(f"## Traceability\n\n{body}", f"## Traceability\n\n{replacement}", 1)
        write_text(spec, contents)
    validate_v2(root, state)
    print(f"Promoted {item} into track {args.track:02d}")


def command_archive_track(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    if track.get("status") not in {"implemented", "paused", "superseded"}:
        fail("Archive only Implemented, Paused, or Superseded tracks")
    archive_date = args.date or date.today().isoformat()
    try:
        date.fromisoformat(archive_date)
    except ValueError:
        fail("--date must use YYYY-MM-DD")
    source = root / track["path"]
    destination_rel = f"{state['archiveRoot']}/{archive_date}-{track['path']}"
    destination = root / destination_rel
    if destination.exists():
        fail(f"Archive destination already exists: {destination}")
    shutil.move(str(source), str(destination))
    state["activeTracks"] = [item for item in state["activeTracks"] if item["track"] != args.track]
    archived = dict(track)
    archived.update({"path": destination_rel, "archivedAt": archive_date})
    state["archivedTracks"].append(archived)
    save_state(root, state)
    validate_v2(root, state)
    print(f"Archived track {args.track:02d}: {destination}")


def add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("project", help="Project directory containing the harness root")
    parser.add_argument("--root", default="spec", help="Harness root directory name (default: spec)")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    commands = result.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="Initialize a repository harness")
    add_common(init)
    init.add_argument("--language", default="en", help="Canonical language code")
    init.add_argument("--mirror-language", action="append", help="Optional maintained mirror language")
    init.set_defaults(func=command_init)

    migrate = commands.add_parser("migrate", help="Migrate schema v1 to v2 without rewriting archives")
    add_common(migrate)
    migrate.set_defaults(func=command_migrate)

    validate_parser = commands.add_parser("validate", help="Validate harness consistency")
    add_common(validate_parser)
    validate_parser.set_defaults(func=command_validate)

    inspect = commands.add_parser("inspect", help="Show validated workflow state and task readiness")
    add_common(inspect)
    inspect.set_defaults(func=command_inspect)

    backlog = commands.add_parser("add-backlog", help="Capture an unapproved limitation")
    add_common(backlog)
    backlog.add_argument("--title", required=True)
    backlog.add_argument("--limitation", required=True)
    backlog.add_argument("--risk", required=True)
    backlog.add_argument("--decision", required=True)
    backlog.set_defaults(func=command_add_backlog)

    new_track = commands.add_parser("new-track", help="Create a Draft track")
    add_common(new_track)
    new_track.add_argument("--name", required=True, help="Lowercase kebab-case name")
    new_track.add_argument("--title", required=True)
    new_track.set_defaults(func=command_new_track)

    architecture = commands.add_parser("set-architecture", help="Classify a track architecture gate")
    add_common(architecture)
    architecture.add_argument("track", type=int)
    architecture.add_argument("impact", choices=sorted(ARCHITECTURE_IMPACTS - {"review-required"}))
    architecture.add_argument("--record", action="append", help="Repository-relative governing ADR path")
    architecture.set_defaults(func=command_set_architecture)

    status = commands.add_parser("set-status", help="Change an active track status")
    add_common(status)
    status.add_argument("track", type=int)
    status.add_argument("status", choices=sorted(STATUSES))
    status.set_defaults(func=command_set_status)

    new_task = commands.add_parser("new-task", help="Add a dependency-aware task")
    add_common(new_task)
    new_task.add_argument("track", type=int)
    new_task.add_argument("--name", required=True, help="Lowercase kebab-case name")
    new_task.add_argument("--title", required=True)
    new_task.add_argument("--depends-on", action="append", type=int, help="Earlier task number; repeat as needed")
    new_task.add_argument("--work-area", action="append", help="Repository-relative work area; repeat as needed")
    new_task.add_argument("--concurrency", choices=sorted(CONCURRENCY_CLASSES), default="shared-files")
    new_task.add_argument("--role", choices=sorted(TASK_ROLES), default="implementation")
    new_task.set_defaults(func=command_new_task)

    plan = commands.add_parser("plan-track", help="Generate dependency-safe execution waves")
    add_common(plan)
    plan.add_argument("track", type=int)
    plan.add_argument("--available-agents", type=int, default=1)
    plan.set_defaults(func=command_plan_track)

    start = commands.add_parser("start-task", help="Mark a ready task in progress")
    add_common(start)
    start.add_argument("track", type=int)
    start.add_argument("task", type=int)
    start.add_argument("--owner", help="Optional coordination owner")
    start.set_defaults(func=command_start_task)

    block = commands.add_parser("block-task", help="Block a ready or in-progress task")
    add_common(block)
    block.add_argument("track", type=int)
    block.add_argument("task", type=int)
    block.add_argument("--reason", required=True)
    block.set_defaults(func=command_block_task)

    unblock = commands.add_parser("unblock-task", help="Return a blocked task to dependency evaluation")
    add_common(unblock)
    unblock.add_argument("track", type=int)
    unblock.add_argument("task", type=int)
    unblock.set_defaults(func=command_unblock_task)

    complete = commands.add_parser("complete-task", help="Complete an in-progress verified task")
    add_common(complete)
    complete.add_argument("track", type=int)
    complete.add_argument("task", type=int)
    complete.set_defaults(func=command_complete_task)

    promote = commands.add_parser("promote-backlog", help="Move an agreed backlog item into traceability")
    add_common(promote)
    promote.add_argument("item", help="Backlog ID such as BL-001")
    promote.add_argument("track", type=int)
    promote.set_defaults(func=command_promote_backlog)

    archive = commands.add_parser("archive-track", help="Archive a terminal track")
    add_common(archive)
    archive.add_argument("track", type=int)
    archive.add_argument("--date", help="Archive date in YYYY-MM-DD; defaults to today")
    archive.set_defaults(func=command_archive_track)
    return result


def main() -> int:
    try:
        args = parser().parse_args()
        args.func(args)
        return 0
    except HarnessError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
