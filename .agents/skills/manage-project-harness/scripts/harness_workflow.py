#!/usr/bin/env python3
"""Maintain a dependency-aware, architecture-gated repository harness."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from urllib.parse import unquote


SCHEMA_VERSION = 4
LOCK_TIMEOUT_SECONDS = 10.0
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
ADR_STATUSES = {"proposed", "accepted", "deprecated", "superseded"}
ADR_REQUIRED_HEADINGS = {
    "Context",
    "Consequences",
    "Alternatives considered",
    "Verification",
    "Related documents",
}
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
ARCHIVE_TRACK_RE = re.compile(
    r"archive/(\d{4}-\d{2}-\d{2})-track-(\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)"
)
TASK_FILE_RE = re.compile(r"(\d{3})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md")
NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
LANG_RE = re.compile(r"[a-z]{2}(?:-[A-Z]{2})?")
ADR_FILE_RE = re.compile(r"(\d{4})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md")
MARKDOWN_FENCE_OPEN_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")
MARKDOWN_INDENTED_CODE_RE = re.compile(r"^(?: {4,}| {0,3}\t)")
INLINE_MARKDOWN_LINK_RE = re.compile(r"!?\[[^\]\r\n]*\]\(([^)\r\n]+)\)")
REFERENCE_MARKDOWN_LINK_RE = re.compile(
    r"""^[ ]{0,3}\[(?!\^)[^\]\r\n]+\]:(
        [ \t]*(?:\r?\n[ \t]+)?
        (?:<[^>\r\n]+>|[^\s<>\r\n]+)
        (?:(?:[ \t]+|\r?\n[ \t]+)(?:"[^"\r\n]*"|'[^'\r\n]*'|\([^\)\r\n]*\)))?
        [ \t]*
    )\r?$""",
    re.MULTILINE | re.VERBOSE,
)
MARKDOWN_LINK_PATTERNS = (INLINE_MARKDOWN_LINK_RE, REFERENCE_MARKDOWN_LINK_RE)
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


def state_lock_path(root: Path) -> Path:
    identity = os.path.normcase(str(root.resolve())).encode("utf-8")
    digest = hashlib.sha256(identity).hexdigest()
    lock_root = Path(tempfile.gettempdir()) / "manage-project-harness-locks"
    lock_root.mkdir(parents=True, exist_ok=True)
    return lock_root / f"{digest}.lock"


def try_lock_file(handle: object) -> bool:
    handle.seek(0)
    if os.name == "nt":
        import msvcrt

        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    import fcntl

    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def unlock_file(handle: object) -> None:
    handle.seek(0)
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        return

    import fcntl

    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


@contextmanager
def workflow_lock(root: Path, timeout: float = LOCK_TIMEOUT_SECONDS):
    lock_path = state_lock_path(root)
    with lock_path.open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"\0")
            handle.flush()
            os.fsync(handle.fileno())
        deadline = time.monotonic() + timeout
        while not try_lock_file(handle):
            if time.monotonic() >= deadline:
                fail(
                    "Timed out waiting for another harness operation "
                    f"after {timeout:g} seconds: {root}"
                )
            time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))
        try:
            yield
        finally:
            unlock_file(handle)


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


def require_integer_schema_version(state: dict) -> int:
    version = state.get("schemaVersion")
    if type(version) is not int:
        fail("schemaVersion must be an integer")
    return version


def serialized_state(state: dict) -> bytes:
    return (json.dumps(state, indent=2, ensure_ascii=False).rstrip() + "\n").encode("utf-8")


def atomic_write_state(path: Path, contents: bytes) -> None:
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        if os.name != "nt":
            directory_descriptor = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_descriptor)
            finally:
                os.close(directory_descriptor)
    finally:
        temporary.unlink(missing_ok=True)


def create_state(root: Path, state: dict) -> None:
    path = state_path(root)
    if path.exists():
        fail(f"Refusing to overwrite existing workflow state: {path}")
    if (
        type(state.get("schemaVersion")) is not int
        or state.get("schemaVersion") != SCHEMA_VERSION
        or type(state.get("revision")) is not int
        or state.get("revision") != 0
    ):
        fail("New workflow state must use the current schema with revision 0")
    atomic_write_state(path, serialized_state(state))


def save_migrated_state(root: Path, state: dict, expected_bytes: bytes) -> None:
    path = state_path(root)
    try:
        current_bytes = path.read_bytes()
    except OSError as exc:
        fail(f"Cannot compare workflow state before migration: {exc}")
    if current_bytes != expected_bytes:
        fail("Workflow state changed during migration; reload it and retry")
    if (
        type(state.get("schemaVersion")) is not int
        or state.get("schemaVersion") != SCHEMA_VERSION
        or type(state.get("revision")) is not int
        or state.get("revision") != 0
    ):
        fail("Migrated workflow state must use the current schema with revision 0")
    atomic_write_state(path, serialized_state(state))


def save_state(root: Path, state: dict) -> None:
    expected_revision = state.get("revision")
    if type(expected_revision) is not int or expected_revision < 0:
        fail("Workflow state revision is missing or invalid")
    persisted = load_state(root)
    current_revision = persisted.get("revision")
    if current_revision != expected_revision:
        fail(
            "Workflow state revision changed; reload it and retry "
            f"(expected {expected_revision}, found {current_revision})"
        )
    state["revision"] = expected_revision + 1
    try:
        atomic_write_state(state_path(root), serialized_state(state))
    except Exception:
        state["revision"] = expected_revision
        raise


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


def adr_status(text: str) -> str | None:
    match = re.search(r"^- Status:\s*([^\n]+?)\s*$", text, re.MULTILINE | re.IGNORECASE)
    if match:
        return match.group(1).strip().strip(".*").lower()
    body = section_body(text, "Status")
    return body.splitlines()[0].strip().strip(".*").lower() if body else None


def masked_markdown_code(text: str) -> str:
    def mask(line: str) -> str:
        return "".join(character if character in "\r\n" else " " for character in line)

    result: list[str] = []
    fence_character: str | None = None
    fence_length = 0
    for line in text.splitlines(keepends=True):
        if fence_character is not None:
            result.append(mask(line))
            closing = re.fullmatch(
                rf"[ ]{{0,3}}{re.escape(fence_character)}{{{fence_length},}}[ \t]*",
                line.rstrip("\r\n"),
            )
            if closing is not None:
                fence_character = None
                fence_length = 0
            continue
        opening = MARKDOWN_FENCE_OPEN_RE.match(line)
        if opening is not None:
            fence = opening.group(1)
            fence_character = fence[0]
            fence_length = len(fence)
            result.append(mask(line))
            continue
        result.append(mask(line) if MARKDOWN_INDENTED_CODE_RE.match(line) else line)
    return "".join(result)


def local_markdown_links(path: Path) -> list[tuple[str, Path]]:
    links: list[tuple[str, Path]] = []
    text = masked_markdown_code(read_text(path))
    for pattern in MARKDOWN_LINK_PATTERNS:
        for match in pattern.finditer(text):
            parts = markdown_destination_parts(match.group(1))
            if parts is None:
                continue
            _, raw_target, _, _ = parts
            target = unquote(raw_target).split("#", 1)[0]
            if (
                not target
                or "{{" in target
                or re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE)
            ):
                continue
            links.append((target, (path.parent / target).resolve()))
    return links


def path_is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def archive_path(path: Path, source: Path, destination: Path) -> Path:
    return destination / path.relative_to(source) if path_is_within(path, source) else path


def language_mirror_directories(root: Path, state: dict) -> list[Path]:
    directories: list[Path] = []
    root = root.resolve()
    tracks = state.get("activeTracks", []) + state.get("archivedTracks", [])
    for track in tracks:
        if not isinstance(track, dict) or not isinstance(track.get("path"), str):
            continue
        track_dir = (root / track["path"]).resolve()
        if not path_is_within(track_dir, root) or not track_dir.is_dir():
            continue
        directories.extend(
            child
            for child in track_dir.iterdir()
            if child.is_dir() and LANG_RE.fullmatch(child.name)
        )
    return sorted(directories)


def markdown_destination_parts(value: str) -> tuple[str, str, str, bool] | None:
    start = len(value) - len(value.lstrip())
    if start == len(value):
        return None
    if value[start] == "<":
        end = value.find(">", start + 1)
        if end < 0:
            return None
        return value[:start], value[start + 1:end], value[end + 1:], True
    match = re.match(r"\S+", value[start:])
    if match is None:
        return None
    end = start + match.end()
    return value[:start], value[start:end], value[end:], False


def rebase_archive_links(text: str, path: Path, source: Path, destination: Path) -> str:
    future_path = archive_path(path, source, destination)

    def replace(match: re.Match[str]) -> str:
        parts = markdown_destination_parts(match.group(1))
        if parts is None:
            return match.group(0)
        prefix, raw_target, suffix, wrapped = parts
        target_path, separator, fragment = raw_target.partition("#")
        decoded_target = unquote(target_path)
        if (
            not decoded_target
            or "{{" in decoded_target
            or re.match(r"^[a-z][a-z0-9+.-]*:", decoded_target, re.IGNORECASE)
            or Path(decoded_target).is_absolute()
        ):
            return match.group(0)
        resolved_target = (path.parent / decoded_target).resolve()
        source_moves = path_is_within(path, source)
        target_moves = path_is_within(resolved_target, source)
        if source_moves == target_moves:
            return match.group(0)
        future_target = archive_path(resolved_target, source, destination)
        relative_target = os.path.relpath(future_target, future_path.parent).replace("\\", "/")
        rewritten_target = relative_target + (separator + fragment if separator else "")
        token = (
            f"<{rewritten_target}>"
            if wrapped or any(character.isspace() for character in rewritten_target)
            else rewritten_target
        )
        rewritten_destination = prefix + token + suffix
        group_start = match.start(1) - match.start(0)
        group_end = match.end(1) - match.start(0)
        return match.group(0)[:group_start] + rewritten_destination + match.group(0)[group_end:]

    for pattern in MARKDOWN_LINK_PATTERNS:
        matches = list(pattern.finditer(masked_markdown_code(text)))
        for match in reversed(matches):
            text = text[:match.start()] + replace(match) + text[match.end():]
    return text


def archive_link_updates(
    project: Path,
    source: Path,
    destination: Path,
) -> list[tuple[Path, Path, bytes, bytes]]:
    updates: list[tuple[Path, Path, bytes, bytes]] = []
    for markdown in project.rglob("*.md"):
        if ".git" in markdown.parts:
            continue
        original = markdown.read_bytes()
        text = original.decode("utf-8")
        rewritten = rebase_archive_links(text, markdown.resolve(), source, destination)
        if rewritten != text:
            updates.append((
                markdown,
                archive_path(markdown.resolve(), source, destination),
                original,
                rewritten.encode("utf-8"),
            ))
    return updates


def rollback_archive(
    root: Path,
    source: Path,
    destination: Path,
    original_state: bytes,
    updates: list[tuple[Path, Path, bytes, bytes]],
) -> list[str]:
    errors: list[str] = []
    for original_path, written_path, original, _ in updates:
        restore_path = written_path if written_path.exists() else original_path
        try:
            restore_path.write_bytes(original)
        except OSError as exc:
            errors.append(f"cannot restore {restore_path}: {exc}")
    try:
        if destination.exists() and not source.exists():
            shutil.move(str(destination), str(source))
        elif destination.exists() and source.exists():
            errors.append(f"both archive source and destination exist: {source}, {destination}")
        elif not source.exists():
            errors.append(f"archive source cannot be restored: {source}")
    except OSError as exc:
        errors.append(f"cannot restore archive directory {source}: {exc}")
    try:
        atomic_write_state(state_path(root), original_state)
    except OSError as exc:
        errors.append(f"cannot restore workflow state: {exc}")
    if not errors:
        try:
            validate_v2(root, load_state(root))
        except (HarnessError, OSError) as exc:
            errors.append(f"restored harness is invalid: {exc}")
    return errors


def document_harness_errors(project: Path, state: dict) -> list[str]:
    errors: list[str] = []
    harness = state.get("harness", {})
    architecture_value = harness.get("architecture")
    adr_root_value = harness.get("adrRoot")
    if not isinstance(architecture_value, str) or not isinstance(adr_root_value, str):
        return errors
    architecture_path = (project / architecture_value).resolve()
    adr_root = (project / adr_root_value).resolve()

    for markdown in project.rglob("*.md"):
        if ".git" in markdown.parts:
            continue
        for target, resolved in local_markdown_links(markdown):
            if not resolved.exists():
                relative = markdown.relative_to(project)
                errors.append(f"broken Markdown link in {relative}: {target}")

    retired = harness.get("retiredArchitectureDocuments", [])
    if not isinstance(retired, list) or any(not isinstance(value, str) for value in retired):
        errors.append("harness.retiredArchitectureDocuments must be a string list")
    else:
        for value in retired:
            if (project / value).exists():
                errors.append(f"retired architecture document exists: {value}")

    if not adr_root.is_dir():
        return errors
    index_path = adr_root / "README.md"
    index_text = read_text(index_path) if index_path.is_file() else ""
    records = sorted(path for path in adr_root.glob("*.md") if ADR_FILE_RE.fullmatch(path.name))
    for record in records:
        text = read_text(record)
        match = ADR_FILE_RE.fullmatch(record.name)
        number = match.group(1) if match else ""
        if not re.search(rf"^# ADR {re.escape(number)}:\s+\S", text, re.MULTILINE):
            errors.append(f"ADR title does not match filename: {record.relative_to(project)}")
        status = adr_status(text)
        if status not in ADR_STATUSES:
            errors.append(f"ADR status is missing or invalid: {record.relative_to(project)}")
        date_match = re.search(r"^- Date:\s*([^\n]+?)\s*$", text, re.MULTILINE)
        try:
            date.fromisoformat(date_match.group(1).strip() if date_match else "")
        except ValueError:
            errors.append(f"ADR date is missing or invalid: {record.relative_to(project)}")
        record_headings = set(headings(record))
        missing = sorted(ADR_REQUIRED_HEADINGS - record_headings)
        if missing:
            errors.append(f"ADR headings are missing in {record.name}: {missing}")
        if not ({"Decision", "Proposed decision"} & record_headings):
            errors.append(f"ADR decision heading is missing: {record.name}")
        if re.search(r"^- Implementation\s*:", text, re.MULTILINE | re.IGNORECASE):
            errors.append(f"mutable Implementation metadata is forbidden in ADR: {record.name}")
        if any(heading.lower().startswith("implementation") for heading in record_headings):
            errors.append(f"mutable Implementation section is forbidden in ADR: {record.name}")
        if index_text.count(f"({record.name})") != 1:
            errors.append(f"ADR index must link exactly once to {record.name}")

    architecture_links = {resolved for _, resolved in local_markdown_links(architecture_path)} if architecture_path.is_file() else set()
    if records and (adr_root / "README.md").resolve() not in architecture_links:
        errors.append("ARD must link to the ADR index")
    governing_records = {
        (project / record).resolve()
        for track in state.get("activeTracks", [])
        for record in track.get("architecture", {}).get("records", [])
        if isinstance(record, str)
    }
    for record in governing_records:
        if record not in architecture_links:
            errors.append(f"ARD must link to governing ADR: {record.relative_to(project)}")

    for track in state.get("activeTracks", []):
        spec = project / state["root"] / track["path"] / "SPEC.md"
        if not spec.is_file():
            continue
        if track.get("status") != "draft" or specification_is_complete(spec):
            spec_links = {resolved for _, resolved in local_markdown_links(spec)}
            if architecture_path not in spec_links:
                errors.append(f"active SPEC must link to the ARD: {spec.relative_to(project)}")
    return errors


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


def track_prerequisite_errors(state: dict, track: dict) -> list[str]:
    statuses = {
        item.get("track"): item.get("status")
        for item in state.get("activeTracks", []) + state.get("archivedTracks", [])
    }
    return [
        f"prerequisite track {number:02d} is not Implemented"
        for number in track.get("dependsOnTracks", [])
        if statuses.get(number) != "implemented"
    ]


def track_dependency_cycle(state: dict) -> list[int] | None:
    graph: dict[int, list[int]] = {}
    for track in state.get("activeTracks", []):
        number = track.get("track")
        prerequisites = track.get("dependsOnTracks", [])
        if type(number) is int:
            graph[number] = (
                [value for value in prerequisites if type(value) is int]
                if isinstance(prerequisites, list)
                else []
            )
    visiting: set[int] = set()
    visited: set[int] = set()
    stack: list[int] = []

    def visit(number: int) -> list[int] | None:
        if number in visiting:
            start = stack.index(number)
            return stack[start:] + [number]
        if number in visited:
            return None
        visiting.add(number)
        stack.append(number)
        for prerequisite in graph.get(number, []):
            if prerequisite in graph:
                cycle = visit(prerequisite)
                if cycle:
                    return cycle
        stack.pop()
        visiting.remove(number)
        visited.add(number)
        return None

    for number in graph:
        cycle = visit(number)
        if cycle:
            return cycle
    return None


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
        status = adr_status(read_text(path))
        if status != "accepted":
            errors.append(f"governing ADR is not Accepted: {record}")
    return errors


def canonical_work_area(value: str) -> str:
    if not isinstance(value, str):
        fail("Work area must be a string")
    normalized = value.strip().replace("\\", "/")
    if not normalized:
        fail("Work area must not be empty")
    if normalized.startswith("/") or ":" in normalized:
        fail(f"Work area must be repository-relative: {value!r}")
    if any(ord(character) < 32 for character in normalized):
        fail(f"Work area contains control characters: {value!r}")
    parts: list[str] = []
    for part in normalized.split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            fail(f"Work area must not contain '..': {value!r}")
        if part != part.strip():
            fail(f"Work area segments must not have surrounding whitespace: {value!r}")
        parts.append(part)
    if not parts:
        fail(f"Work area does not identify a repository scope: {value!r}")
    result = "/".join(parts)
    return "repository" if result.casefold() == "repository" else result


def normalized_area(value: str) -> str:
    try:
        return canonical_work_area(value).casefold()
    except HarnessError:
        return "repository"


def areas_overlap(left: str, right: str) -> bool:
    left = normalized_area(left)
    right = normalized_area(right)
    if "repository" in {left, right}:
        return True
    return left == right or left.startswith(right + "/") or right.startswith(left + "/")


def task_classification_errors(role: object, concurrency: object) -> list[str]:
    errors: list[str] = []
    if role == "integration" and concurrency != "integration":
        errors.append("role integration requires concurrency integration")
    if concurrency == "integration" and role != "integration":
        errors.append("concurrency integration requires role integration")
    if concurrency == "research" and role != "research":
        errors.append("concurrency research requires role research")
    return errors


def requires_integration_owner(task: dict) -> bool:
    return task.get("concurrency") == "integration"


def task_work_areas(task: dict) -> list[str]:
    work_areas = task.get("workAreas")
    if not isinstance(work_areas, list) or not work_areas:
        return ["repository"]
    try:
        canonical = [canonical_work_area(value) for value in work_areas]
    except HarnessError:
        return ["repository"]
    if canonical != work_areas or len({value.casefold() for value in canonical}) != len(canonical):
        return ["repository"]
    return canonical


def tasks_conflict(left: dict, right: dict) -> bool:
    if requires_integration_owner(left) or requires_integration_owner(right):
        return True
    return any(
        areas_overlap(a, b)
        for a in task_work_areas(left)
        for b in task_work_areas(right)
    )


def task_reference(track: dict, task: dict) -> str:
    track_number = track.get("track")
    task_number = task.get("task")
    track_label = f"{track_number:02d}" if type(track_number) is int else str(track_number)
    task_label = f"{task_number:02d}" if type(task_number) is int else str(task_number)
    return f"{track_label}.{task_label}/{task.get('path', 'unknown-task')}"


def active_in_progress_tasks(state: dict) -> list[tuple[dict, dict]]:
    return [
        (track, task)
        for track in state.get("activeTracks", [])
        for task in track.get("tasks", [])
        if task.get("status") == "in-progress"
    ]


def in_progress_conflicts(state: dict, track: dict, task: dict) -> list[str]:
    return [
        task_reference(other_track, other)
        for other_track, other in active_in_progress_tasks(state)
        if other is not task and tasks_conflict(task, other)
    ]


def execution_state_errors(state: dict) -> list[str]:
    errors: list[str] = []
    in_progress = active_in_progress_tasks(state)
    for track, task in in_progress:
        owner = task.get("owner")
        if requires_integration_owner(task) and (
            not isinstance(owner, str) or not owner.strip()
        ):
            errors.append(
                "in-progress integration task requires an owner: "
                f"{task_reference(track, task)}"
            )
    for index, (left_track, left) in enumerate(in_progress):
        for right_track, right in in_progress[index + 1:]:
            if tasks_conflict(left, right):
                errors.append(
                    "in-progress tasks conflict: "
                    f"{task_reference(left_track, left)} and "
                    f"{task_reference(right_track, right)}"
                )
    return errors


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
    integration = any(requires_integration_owner(task) for task in track["tasks"])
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


def write_plan(track_dir: Path, track: dict, waves: list[list[int]]) -> None:
    replacement = f"{PLAN_START}\n{plan_text(track, waves)}\n{PLAN_END}"
    path = track_dir / "README.md"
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


def sync_task_list(track_dir: Path, track: dict) -> None:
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
    path = track_dir / "README.md"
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


def document_status_matches(path: Path, status: str) -> bool:
    text = read_text(path)
    if STATUS_MARKER not in text:
        return False
    status_text = text.split(STATUS_MARKER, 1)[1]
    first_line = next(
        (line.strip() for line in status_text.splitlines() if line.strip()),
        "",
    )
    label = STATUS_LABELS[status]
    return first_line in {
        f"**{label}.**",
        f"Track status: **{label}**.",
    }


def archived_track_errors(root: Path, track: dict) -> list[str]:
    errors: list[str] = []
    relative_path = track.get("path")
    if not isinstance(relative_path, str):
        return [f"archived track path is missing or invalid: {relative_path}"]
    match = ARCHIVE_TRACK_RE.fullmatch(relative_path.replace("\\", "/"))
    if not match:
        return [f"invalid archived track path: {relative_path}"]
    archived_at, track_number, track_name = match.groups()
    try:
        date.fromisoformat(archived_at)
    except ValueError:
        errors.append(f"invalid archive date in path: {relative_path}")
    if track.get("archivedAt") != archived_at:
        errors.append(f"archivedAt does not match archive path: {relative_path}")
    if track.get("track") != int(track_number) or track.get("name") != track_name:
        errors.append(f"invalid archived track identity: {relative_path}")
    status = track.get("status")
    if status not in {"implemented", "paused", "superseded"}:
        errors.append(f"archived track has non-terminal status: {relative_path}")

    track_dir = root / relative_path
    if not track_dir.is_dir():
        errors.append(f"archived track is missing: {relative_path}")
        return errors
    readme = track_dir / "README.md"
    spec = track_dir / "SPEC.md"
    if not readme.is_file() or not spec.is_file():
        errors.append(f"README.md or SPEC.md missing in archived track: {relative_path}")
        return errors
    missing_spec = [heading for heading in SPEC_HEADINGS if heading not in headings(spec)]
    if missing_spec:
        errors.append(f"{relative_path}/SPEC.md missing headings: {missing_spec}")
    if status in STATUS_LABELS:
        for document in [readme, spec]:
            if not document_status_matches(document, status):
                errors.append(f"archived status marker mismatch: {document}")

    tasks = track.get("tasks", [])
    if not isinstance(tasks, list):
        errors.append(f"archived tasks must be a list: {relative_path}")
        return errors
    task_numbers = [task.get("task") for task in tasks if isinstance(task, dict)]
    task_paths = [task.get("path") for task in tasks if isinstance(task, dict)]
    if len(tasks) != len(task_numbers):
        errors.append(f"archived task entry is not an object: {relative_path}")
    if len(task_numbers) != len(set(task_numbers)):
        errors.append(f"duplicate archived task numbers: {relative_path}")
    if len(task_paths) != len(set(task_paths)):
        errors.append(f"duplicate archived task paths: {relative_path}")
    if track.get("lastTask") != max(
        [number for number in task_numbers if type(number) is int], default=0
    ):
        errors.append(f"lastTask mismatch in archived track: {relative_path}")
    disk_tasks = sorted(path.name for path in track_dir.glob("[0-9][0-9][0-9]-*.md"))
    state_tasks = sorted(path for path in task_paths if isinstance(path, str))
    if disk_tasks != state_tasks:
        errors.append(
            f"archived task file mismatch in {relative_path}: "
            f"state={state_tasks}, disk={disk_tasks}"
        )

    readme_text = read_text(readme)
    for task in tasks:
        if not isinstance(task, dict):
            continue
        number = task.get("task")
        task_path = task.get("path")
        task_match = TASK_FILE_RE.fullmatch(task_path) if isinstance(task_path, str) else None
        if type(number) is not int or not task_match or int(task_match.group(1)) != number:
            errors.append(f"invalid archived task identity: {relative_path}/{task_path}")
            continue
        if task.get("status") not in TASK_STATUSES:
            errors.append(f"invalid archived task status: {relative_path}/{task_path}")
        if (
            status in {"implemented", "paused", "superseded"}
            and task.get("status") == "in-progress"
        ):
            errors.append(
                f"terminal archived track has in-progress task: {relative_path}/{task_path}"
            )
        path = track_dir / task_path
        if not path.is_file():
            errors.append(f"archived task file is missing: {path}")
            continue
        text = read_text(path)
        required_headings = (
            TASK_HEADINGS if MARKER_V2 in text else [heading for heading in TASK_HEADINGS if heading != "Execution"]
        )
        missing = [heading for heading in required_headings if heading not in headings(path)]
        if missing:
            errors.append(f"{task_path} missing archived task headings: {missing}")
        if task.get("status") == "complete" and not verification_is_meaningful(path):
            errors.append(f"completed archived task lacks verification evidence: {path}")
        checkbox = "x" if task.get("status") == "complete" else " "
        if f"- [{checkbox}] `{task_path}`" not in readme_text:
            errors.append(f"archived README checkbox mismatch: {relative_path}/{task_path}")
    if status == "implemented" and (
        not tasks or any(task.get("status") != "complete" for task in tasks if isinstance(task, dict))
    ):
        errors.append(f"Implemented archived track is not fully complete: {relative_path}")
    return errors


def validate_v2(root: Path, state: dict) -> None:
    project = root.parent
    errors: list[str] = []
    schema_version = state.get("schemaVersion")
    if type(schema_version) is not int or schema_version != SCHEMA_VERSION:
        errors.append(f"schemaVersion must be integer {SCHEMA_VERSION}")
    revision = state.get("revision")
    if type(revision) is not int or revision < 0:
        errors.append("revision must be a non-negative integer")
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

    if "canonicalLanguage" in state or "mirrorLanguages" in state:
        errors.append("language metadata is unsupported; tracks contain English root documents only")
    for mirror in language_mirror_directories(root, state):
        errors.append(
            "language mirror directory is unsupported: "
            f"{mirror.relative_to(root.resolve())}"
        )

    active = state.get("activeTracks", [])
    archived = state.get("archivedTracks", [])
    known_track_numbers = {track.get("track") for track in active + archived}
    numbers = [track.get("track") for track in active]
    if len(numbers) != len(set(numbers)):
        errors.append("active track numbers are not unique")
    all_numbers = [track.get("track") for track in active + archived]
    if len(all_numbers) != len(set(all_numbers)):
        errors.append("track numbers are not unique across active and archived tracks")
    archived_paths = [track.get("path") for track in archived]
    if len(archived_paths) != len(set(archived_paths)):
        errors.append("archived track paths are not unique")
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
        prerequisites = track.get("dependsOnTracks", [])
        valid_prerequisites = (
            isinstance(prerequisites, list)
            and all(type(number) is int for number in prerequisites)
        )
        if not valid_prerequisites:
            errors.append(f"dependsOnTracks must be an integer list in {track['path']}")
        else:
            if len(prerequisites) != len(set(prerequisites)):
                errors.append(f"duplicate track prerequisites in {track['path']}")
            if track.get("track") in prerequisites:
                errors.append(f"track depends on itself: {track['path']}")
            unknown_prerequisites = set(prerequisites) - known_track_numbers
            if unknown_prerequisites:
                errors.append(
                    f"unknown track prerequisites in {track['path']}: {sorted(unknown_prerequisites)}"
                )
            if status in {"approved", "implemented"}:
                errors.extend(
                    f"{track['path']}: {message}"
                    for message in track_prerequisite_errors(state, track)
                )
        readme = track_dir / "README.md"
        spec = track_dir / "SPEC.md"
        if not readme.is_file() or not spec.is_file():
            errors.append(f"README.md or SPEC.md missing in {track['path']}")
            continue
        readme_text = read_text(readme)
        if MARKER_V2 not in readme_text or PLAN_START not in readme_text or PLAN_END not in readme_text:
            errors.append(f"v2 markers are missing in {track['path']}/README.md")
        if status in STATUS_LABELS:
            for document in [readme, spec]:
                if not document_status_matches(document, status):
                    errors.append(f"active status marker mismatch: {document}")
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
            errors.extend(
                f"{task.get('path')}: {message}"
                for message in task_classification_errors(
                    task.get("role"), task.get("concurrency")
                )
            )
            if status == "research" and task.get("role") != "research":
                errors.append(f"Research track contains non-research task: {task.get('path')}")
            work_areas = task.get("workAreas")
            if not isinstance(work_areas, list) or not work_areas:
                errors.append(f"workAreas must be a non-empty string list: {task.get('path')}")
            else:
                canonical_work_areas: list[str] = []
                for value in work_areas:
                    try:
                        canonical = canonical_work_area(value)
                    except HarnessError as exc:
                        errors.append(f"invalid workArea in {task.get('path')}: {exc}")
                        continue
                    canonical_work_areas.append(canonical)
                    if canonical != value:
                        errors.append(
                            f"workArea is not canonical in {task.get('path')}: "
                            f"{value!r} should be {canonical!r}"
                        )
                if len({value.casefold() for value in canonical_work_areas}) != len(canonical_work_areas):
                    errors.append(f"duplicate canonical workAreas in {task.get('path')}")
            if (
                status in {"implemented", "paused", "superseded"}
                and task.get("status") == "in-progress"
            ):
                errors.append(
                    f"terminal active track has in-progress task: "
                    f"{track['path']}/{task.get('path')}"
                )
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
    errors.extend(execution_state_errors(state))

    all_track_numbers = [track.get("track", 0) for track in active + state.get("archivedTracks", [])]
    if state.get("nextTrack") != max(all_track_numbers, default=0) + 1:
        errors.append("nextTrack is not one greater than the highest known track")
    cycle = track_dependency_cycle(state)
    if cycle:
        errors.append("track dependency cycle: " + " -> ".join(f"{number:02d}" for number in cycle))
    for archived_track in archived:
        errors.extend(archived_track_errors(root, archived_track))
    backlog_text = read_text(root / "backlog.md") if (root / "backlog.md").is_file() else ""
    backlog_ids = re.findall(r"^## (BL-\d{3})\b", backlog_text, re.MULTILINE)
    if len(backlog_ids) != len(set(backlog_ids)):
        errors.append("backlog IDs are not unique")
    errors.extend(document_harness_errors(project, state))
    if errors:
        fail("Harness validation failed:\n- " + "\n- ".join(errors))


def command_init(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    if root.exists():
        fail(f"Workflow root already exists: {root}")
    root.mkdir(parents=True)
    (root / "archive").mkdir()
    write_new(root / "README.md", render_template("spec-README.md"))
    write_new(root / "backlog.md", render_template("backlog.md"))
    state = {
        "schemaVersion": SCHEMA_VERSION,
        "revision": 0,
        "root": args.root,
        "archiveRoot": "archive",
        "harness": {
            "agents": "AGENTS.md",
            "architecture": "docs/ARD.md",
            "adrRoot": "docs/adr",
            "retiredArchitectureDocuments": [],
        },
        "nextTrack": 1,
        "activeTracks": [],
        "archivedTracks": [],
    }
    create_state(root, state)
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
    try:
        original_state = state_path(root).read_bytes()
    except OSError as exc:
        fail(f"Cannot read workflow state before migration: {exc}")
    state = load_state(root)
    source_version = require_integer_schema_version(state)
    if source_version == SCHEMA_VERSION:
        print(f"Already schema v{SCHEMA_VERSION}: {root}")
        return
    if source_version not in {1, 2, 3}:
        fail("Only schema versions 1, 2, and 3 can be migrated")
    mirrors_on_disk = language_mirror_directories(root, state)
    if mirrors_on_disk:
        relative = ", ".join(str(path.relative_to(root.resolve())) for path in mirrors_on_disk)
        fail(f"language mirror directory is unsupported: {relative}")
    mirrors = state.get("mirrorLanguages", [])
    if mirrors:
        fail(
            "Migration cannot discard maintained mirror documents; remove mirror "
            "directories and clear mirrorLanguages explicitly before retrying"
        )
    canonical_language = state.get("canonicalLanguage")
    if canonical_language not in {None, "en"}:
        fail("Migration supports only an English canonical harness")
    state.pop("canonicalLanguage", None)
    state.pop("mirrorLanguages", None)
    if source_version in {2, 3}:
        state["schemaVersion"] = SCHEMA_VERSION
        state["revision"] = 0
        validate_v2(root, state)
        save_migrated_state(root, state, original_state)
        validate_v2(root, state)
        print(f"Migrated harness schema v{source_version} -> v{SCHEMA_VERSION}: {root}")
        return
    if not (project / "AGENTS.md").exists():
        write_new(project / "AGENTS.md", render_template("AGENTS.md"))
    if not (project / "docs" / "ARD.md").exists():
        write_new(project / "docs" / "ARD.md", render_template("ARD.md", PROJECT=project.name))
    if not (project / "docs" / "adr" / "README.md").exists():
        write_new(project / "docs" / "adr" / "README.md", render_template("adr-README.md"))
    if not (project / "docs" / "adr" / "template.md").exists():
        write_new(project / "docs" / "adr" / "template.md", render_template("adr.md", NUMBER="NNNN", TITLE="Title"))
    state["schemaVersion"] = SCHEMA_VERSION
    state["revision"] = 0
    state["harness"] = {
        "agents": "AGENTS.md",
        "architecture": "docs/ARD.md",
        "adrRoot": "docs/adr",
        "retiredArchitectureDocuments": [],
    }
    for path in [root / "README.md", root / "backlog.md"]:
        if path.is_file():
            text = read_text(path).replace(MARKER_V1, MARKER_V2, 1)
            text = text.replace("manage-spec-workflow", "$manage-project-harness")
            write_text(path, text)
    for track in state.get("activeTracks", []):
        track.setdefault("dependsOnTracks", [])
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
            add_v2_marker(track_dir / filename)
        ensure_plan_section(track_dir / "README.md")
        for task in track.get("tasks", []):
            path = track_dir / task["path"]
            add_v2_marker(path)
            add_execution_section(path, task)
        refresh_readiness(track)
        waves = compute_waves(track, 1) if track.get("tasks") else []
        track["plan"].update({
            "generated": bool(track.get("tasks")),
            "recommendedConcurrency": max([len(wave) for wave in waves], default=1),
            "waves": waves,
        })
        sync_task_list(track_dir, track)
        write_plan(track_dir, track, waves)
    validate_v2(root, state)
    save_migrated_state(root, state, original_state)
    validate_v2(root, state)
    print(f"Migrated harness schema v1 -> v{SCHEMA_VERSION}: {root}")


def command_validate(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    source_version = require_integer_schema_version(state)
    if source_version in {1, 2, 3}:
        fail(f"Legacy harness schema v{source_version}; run `migrate` before `validate`")
    validate_v2(root, state)
    print(f"Valid harness: {root}")


def command_inspect(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    source_version = require_integer_schema_version(state)
    if source_version in {1, 2, 3}:
        fail(f"Legacy harness schema v{source_version}; run `migrate` before `inspect`")
    validate_v2(root, state)
    print(f"Harness schema: v{state['schemaVersion']}")
    print(f"State revision: {state['revision']}")
    print(f"Active tracks: {len(state.get('activeTracks', []))}")
    for track in state.get("activeTracks", []):
        architecture = track.get("architecture", {})
        plan = track.get("plan", {})
        prerequisites = ",".join(f"{value:02d}" for value in track.get("dependsOnTracks", [])) or "none"
        print(
            f"- Track {track['track']:02d} [{track['status']}]: {track['title']} | "
            f"prerequisites={prerequisites} | "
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
    dependencies = sorted(set(args.depends_on_track or []))
    known_tracks = {
        track.get("track")
        for track in state.get("activeTracks", []) + state.get("archivedTracks", [])
    }
    unknown_dependencies = set(dependencies) - known_tracks
    if unknown_dependencies:
        fail(
            "Unknown track prerequisites: "
            + ", ".join(f"{value:02d}" for value in sorted(unknown_dependencies))
        )
    number = int(state["nextTrack"])
    dirname = f"track-{number:02d}-{args.name}"
    track_dir = root / dirname
    if track_dir.exists():
        fail(f"Track directory already exists: {track_dir}")
    track_dir.mkdir()
    values = {"TRACK_PAD": f"{number:02d}", "TITLE": args.title}
    write_new(track_dir / "README.md", render_template("track-README.md", **values))
    write_new(track_dir / "SPEC.md", render_template("SPEC.md", TITLE=args.title))
    state["activeTracks"].append({
        "track": number,
        "name": args.name,
        "title": args.title,
        "path": dirname,
        "status": "draft",
        "dependsOnTracks": dependencies,
        "architecture": {"impact": "review-required", "records": []},
        "plan": {"generated": False, "availableAgents": 1, "recommendedConcurrency": 1, "waves": []},
        "lastTask": 0,
        "tasks": [],
    })
    state["nextTrack"] = number + 1
    save_state(root, state)
    validate_v2(root, state)
    print(f"Created Draft track {number:02d}: {track_dir}")


def command_set_track_dependencies(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    dependencies = sorted(set(args.depends_on_track or []))
    if args.track in dependencies:
        fail("A track cannot depend on itself")
    known_tracks = {
        item.get("track")
        for item in state.get("activeTracks", []) + state.get("archivedTracks", [])
    }
    unknown_dependencies = set(dependencies) - known_tracks
    if unknown_dependencies:
        fail(
            "Unknown track prerequisites: "
            + ", ".join(f"{value:02d}" for value in sorted(unknown_dependencies))
        )
    previous = track.get("dependsOnTracks", [])
    track["dependsOnTracks"] = dependencies
    cycle = track_dependency_cycle(state)
    prerequisite_errors = (
        track_prerequisite_errors(state, track)
        if track.get("status") in {"approved", "implemented"}
        else []
    )
    if cycle or prerequisite_errors:
        track["dependsOnTracks"] = previous
        if cycle:
            fail("Track dependency cycle: " + " -> ".join(f"{number:02d}" for number in cycle))
        fail("Track prerequisite gate failed:\n- " + "\n- ".join(prerequisite_errors))
    save_state(root, state)
    validate_v2(root, state)
    print(
        f"Track {args.track:02d} prerequisites: "
        + (", ".join(f"{value:02d}" for value in dependencies) or "none")
    )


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
    if target in {"implemented", "paused", "superseded"}:
        in_progress = [
            task.get("path", "unknown-task")
            for task in track.get("tasks", [])
            if task.get("status") == "in-progress"
        ]
        if in_progress:
            fail(
                "Cannot close a track while tasks are in progress; block or complete: "
                + ", ".join(in_progress)
            )
    track_dir = root / track["path"]
    if target in TASK_ALLOWED and not specification_is_complete(track_dir / "SPEC.md"):
        fail("Research or Approved status requires a substantive specification")
    if target in {"approved", "implemented"}:
        prerequisite_errors = track_prerequisite_errors(state, track)
        if prerequisite_errors:
            fail("Track prerequisite gate failed:\n- " + "\n- ".join(prerequisite_errors))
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
    set_status_in_file(track_dir / "SPEC.md", f"**{label}.**")
    set_status_in_file(track_dir / "README.md", f"Track status: **{label}**.")
    track["status"] = target
    save_state(root, state)
    validate_v2(root, state)
    print(f"Track {args.track:02d} status: {target}")


def replan_track(root: Path, track: dict, available_agents: int | None = None) -> list[list[int]]:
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
    sync_task_list(track_dir, track)
    write_plan(track_dir, track, waves)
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
    work_areas: list[str] = []
    seen_work_areas: set[str] = set()
    for value in args.work_area or ["repository"]:
        canonical = canonical_work_area(value)
        key = canonical.casefold()
        if key not in seen_work_areas:
            seen_work_areas.add(key)
            work_areas.append(canonical)
    concurrency = args.concurrency
    classification_errors = task_classification_errors(args.role, concurrency)
    if classification_errors:
        fail("Invalid role/concurrency combination:\n- " + "\n- ".join(classification_errors))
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
    track["lastTask"] = number
    track["tasks"].append(task)
    replan_track(root, track)
    save_state(root, state)
    validate_v2(root, state)
    print(f"Created task {args.track:02d}.{number:02d}: {filename}")


def command_plan_track(args: argparse.Namespace) -> None:
    project = project_path(args.project)
    root = workflow_root(project, args.root)
    state = load_state(root)
    validate_v2(root, state)
    track = find_track(state, args.track)
    waves = replan_track(root, track, args.available_agents)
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
    if track.get("status") not in TASK_ALLOWED:
        fail("Tasks may be started only in Research or Approved tracks")
    task = find_task(track, args.task)
    refresh_readiness(track)
    if task.get("status") != "ready":
        fail(f"Task is not ready; current status: {task.get('status')}")
    owner = args.owner.strip() if isinstance(args.owner, str) else str(task.get("owner", "")).strip()
    if requires_integration_owner(task) and not owner:
        fail("An integration task requires a non-empty --owner")
    conflicts = in_progress_conflicts(state, track, task)
    if conflicts:
        fail("Task conflicts with in-progress work: " + ", ".join(conflicts))
    task["status"] = "in-progress"
    if owner:
        task["owner"] = owner
    replan_track(root, track)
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
    replan_track(root, track)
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
    replan_track(root, track)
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
    replan_track(root, track)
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
    spec = track_dir / "SPEC.md"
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
    in_progress = [
        task.get("path", "unknown-task")
        for task in track.get("tasks", [])
        if task.get("status") == "in-progress"
    ]
    if in_progress:
        fail("Archive cannot contain in-progress tasks: " + ", ".join(in_progress))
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
    next_state = copy.deepcopy(state)
    next_track = find_track(next_state, args.track)
    next_state["activeTracks"] = [
        item for item in next_state["activeTracks"] if item["track"] != args.track
    ]
    archived = copy.deepcopy(next_track)
    archived.update({"path": destination_rel, "archivedAt": archive_date})
    next_state["archivedTracks"].append(archived)
    original_state = state_path(root).read_bytes()
    source = source.resolve()
    destination = destination.resolve()
    updates = archive_link_updates(project, source, destination)
    try:
        shutil.move(str(source), str(destination))
        for _, written_path, _, rewritten in updates:
            written_path.write_bytes(rewritten)
        validate_v2(root, next_state)
        save_state(root, next_state)
        persisted_state = load_state(root)
        validate_v2(root, persisted_state)
    except (HarnessError, OSError, shutil.Error) as exc:
        rollback_errors = rollback_archive(
            root,
            source,
            destination,
            original_state,
            updates,
        )
        if rollback_errors:
            fail(
                f"Archive failed: {exc}\nRollback was incomplete:\n- "
                + "\n- ".join(rollback_errors)
            )
        fail(f"Archive failed and was rolled back: {exc}")
    print(f"Archived track {args.track:02d}: {destination}")


def add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("project", help="Project directory containing the harness root")
    parser.add_argument("--root", default="spec", help="Harness root directory name (default: spec)")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    commands = result.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="Initialize a repository harness")
    add_common(init)
    init.set_defaults(func=command_init)

    migrate = commands.add_parser(
        "migrate", help="Migrate schema v1, v2, or v3 to v4 without rewriting archives"
    )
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
    new_track.add_argument(
        "--depends-on-track",
        action="append",
        type=int,
        help="Prerequisite track number; repeat as needed",
    )
    new_track.set_defaults(func=command_new_track)

    dependencies = commands.add_parser(
        "set-track-dependencies",
        help="Replace an active track's prerequisite track list",
    )
    add_common(dependencies)
    dependencies.add_argument("track", type=int)
    dependencies.add_argument(
        "--depends-on-track",
        action="append",
        type=int,
        help="Prerequisite track number; repeat as needed",
    )
    dependencies.set_defaults(func=command_set_track_dependencies)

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
        project = project_path(args.project)
        root = workflow_root(project, args.root)
        with workflow_lock(root):
            args.func(args)
        return 0
    except HarnessError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
