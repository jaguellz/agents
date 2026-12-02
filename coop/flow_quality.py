#!/usr/bin/env python3

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from datetime import datetime, timezone


class SnapshotError(RuntimeError):
    pass


class ValidationError(RuntimeError):
    pass


def run_git(repo: Path, args: list[str]) -> bytes:
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-C", os.fspath(repo), *args],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise SnapshotError(f"git command failed: {args[0]}") from exc
    return result.stdout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decode_path(raw: bytes) -> str:
    return os.fsdecode(raw)


def parse_head(repo: Path, head: str) -> dict[str, dict[str, str]]:
    if not head:
        return {}
    output = run_git(repo, ["ls-tree", "-r", "-z", "--full-tree", head])
    entries = {}
    for record in output.split(b"\0"):
        if not record:
            continue
        header, raw_path = record.split(b"\t", 1)
        mode, kind, digest = header.split(b" ", 2)
        entries[decode_path(raw_path)] = {
            "mode": mode.decode("ascii"),
            "kind": kind.decode("ascii"),
            "digest": digest.decode("ascii"),
        }
    return entries


def parse_index(repo: Path) -> dict[str, dict[str, str]]:
    output = run_git(repo, ["ls-files", "-s", "-z"])
    entries = {}
    for record in output.split(b"\0"):
        if not record:
            continue
        header, raw_path = record.split(b"\t", 1)
        mode, digest, stage = header.split(b" ", 2)
        path = decode_path(raw_path)
        if path in entries or stage != b"0":
            raise SnapshotError("unmerged index is unsupported")
        entries[path] = {
            "mode": mode.decode("ascii"),
            "kind": "symlink" if mode == b"120000" else "file",
            "digest": digest.decode("ascii"),
            "stage": stage.decode("ascii"),
        }
    return entries


def parse_status(repo: Path) -> dict[str, dict[str, str]]:
    output = run_git(
        repo,
        ["status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"],
    )
    statuses = {}
    for record in output.split(b"\0"):
        if not record:
            continue
        if len(record) < 4 or record[2:3] != b" ":
            raise SnapshotError("invalid git status output")
        index_status = chr(record[0])
        worktree_status = chr(record[1])
        path = decode_path(record[3:])
        statuses[path] = {"index": index_status, "worktree": worktree_status}
    return statuses


def worktree_entry(repo: Path, path: Path) -> dict[str, str] | None:
    relative_parts = path.relative_to(repo).parts[:-1]
    parent = repo
    for part in relative_parts:
        parent = parent / part
        try:
            if stat.S_ISLNK(parent.lstat().st_mode):
                raise SnapshotError("worktree path traverses a symlink")
        except FileNotFoundError:
            pass
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    mode = stat.S_IMODE(info.st_mode)
    if stat.S_ISLNK(info.st_mode):
        target = os.fsencode(os.readlink(path))
        return {
            "mode": "120000",
            "kind": "symlink",
            "digest": sha256(target),
        }
    if stat.S_ISREG(info.st_mode):
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
            return {
                "mode": "100755" if mode & stat.S_IXUSR else "100644",
                "kind": "file",
                "digest": digest.hexdigest(),
            }
    return {
        "mode": str(mode),
        "kind": "other",
        "digest": "",
    }


def flow_relative_path(repo: Path, flow: Path) -> str:
    repo_abs = repo.resolve()
    flow_abs = flow.resolve(strict=False)
    try:
        relative = flow_abs.relative_to(repo_abs)
    except ValueError as exc:
        raise SnapshotError("flow path is outside repository") from exc
    return relative.as_posix()


def capture(repo: Path, flow: Path) -> dict:
    head = run_git(repo, ["rev-parse", "HEAD"]).decode("ascii").strip()
    head_tree = run_git(repo, ["rev-parse", "HEAD^{tree}"]).decode("ascii").strip()
    head_entries = parse_head(repo, head)
    index_entries = parse_index(repo)
    statuses = parse_status(repo)
    excluded = flow_relative_path(repo, flow)
    paths = set(head_entries) | set(index_entries) | set(statuses)
    entries = []
    for path in sorted(paths):
        if path == excluded:
            continue
        absolute = repo / Path(path)
        worktree = worktree_entry(repo, absolute)
        entries.append(
            {
                "path": path,
                "status": statuses.get(path, {"index": " ", "worktree": " "}),
                "head": head_entries.get(path),
                "index": index_entries.get(path),
                "worktree": worktree,
            }
        )
    index_manifest = [
        {"path": path, **index_entries[path]}
        for path in sorted(index_entries)
        if path != excluded
    ]
    index_digest = sha256(canonical(index_manifest))
    payload = {
        "head": {"commit": head, "tree": head_tree},
        "index": {"digest": index_digest},
        "entries": entries,
    }
    payload["snapshot_id"] = sha256(canonical(payload))
    payload["excluded_flow"] = os.fspath(flow.resolve(strict=False))
    return payload


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def snapshot(repo: Path, flow: Path) -> dict:
    first = capture(repo, flow)
    second = capture(repo, flow)
    first_without_id = {key: value for key, value in first.items() if key != "snapshot_id"}
    second_without_id = {key: value for key, value in second.items() if key != "snapshot_id"}
    if canonical(first_without_id) != canonical(second_without_id):
        raise SnapshotError("repository changed during snapshot")
    return first


EVENT_START = "<!-- coop-events:v3 -->"
EVENT_END = "<!-- /coop-events:v3 -->"
ACTORS = {"conductor", "analyst", "worker", "reviewer", "supervisor", "operator"}
MODES = {"analyze", "execute", "review", "cycle"}
EVENT_TYPES = {
    "flow.created", "authority.recorded", "snapshot.captured", "issue.opened",
    "issue.updated", "cause.recorded", "attempt.recorded", "action.started",
    "action.finished", "review.recorded", "verification.recorded", "route.recorded",
    "budget.recorded", "supervisor.recorded", "resume.recorded", "terminal.recorded",
    "state.changed", "phase.recorded",
}
def parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        raise ValidationError("missing frontmatter")
    try:
        end = lines.index("---", 1)
    except ValueError as exc:
        raise ValidationError("unterminated frontmatter") from exc
    values = {}
    section = None
    for line in lines[1:end]:
        if not line.strip():
            continue
        key, separator, value = line.strip().partition(":")
        if not separator:
            raise ValidationError("invalid frontmatter field")
        if line.startswith(" "):
            if section not in {"repository", "lineage"}:
                raise ValidationError("invalid nested frontmatter field")
            key = section + "." + key
        else:
            section = key if not value.strip() else None
        if key in values:
            raise ValidationError("duplicate frontmatter field: " + key)
        values[key] = value.strip().strip('"')
    for key in ("protocol", "schema_version", "artifact", "flow_id", "mode", "phase", "status", "repository.root", "repository.head_at_start", "lineage"):
        if key not in values:
            raise ValidationError(f"missing frontmatter field: {key}")
    for key in ("flow_id", "repository.root", "repository.head_at_start"):
        require_string(values[key], "frontmatter " + key)
    if values["lineage"] not in {"", "null"}:
        raise ValidationError("frontmatter lineage must be null or a mapping")
    if values["lineage"] == "":
        for key in ("lineage.successor_of", "lineage.applicability"):
            require_string(values.get(key), "frontmatter " + key)
    return values


def parse_events(text: str, version: str = "3") -> list[dict]:
    start = EVENT_START.replace("v3", "v" + version)
    end = EVENT_END.replace("v3", "v" + version)
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValidationError("invalid v3 event markers")
    body = text.split(start, 1)[1].split(end, 1)[0]
    events = []
    for line_number, line in enumerate(body.splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line, object_pairs_hook=unique_object, parse_constant=invalid_constant)
        except ValueError as exc:
            raise ValidationError(f"invalid event JSON at line {line_number}") from exc
        if not isinstance(event, dict):
            raise ValidationError("event must be an object")
        events.append(event)
    if not events:
        raise ValidationError("event journal is empty")
    return events


def require_string(value: object, label: str) -> str:
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValidationError(f"{label} must be a non-empty string")
    return value


def require_list(value: object, label: str) -> list:
    if not isinstance(value, list):
        raise ValidationError(f"{label} must be an array")
    return value


def validate_snapshot_data(data: dict) -> None:
    for key in ("snapshot_id", "head", "index", "entries", "excluded_flow"):
        if key not in data:
            raise ValidationError(f"snapshot missing {key}")
    if not isinstance(data["head"], dict) or not isinstance(data["index"], dict):
        raise ValidationError("snapshot head/index must be objects")
    require_string(data["head"].get("commit"), "snapshot head.commit")
    require_string(data["head"].get("tree"), "snapshot head.tree")
    require_string(data["index"].get("digest"), "snapshot index.digest")
    require_string(data["excluded_flow"], "snapshot excluded_flow")
    if not isinstance(data["entries"], list):
        raise ValidationError("snapshot entries must be an array")
    excluded = Path(require_string(data["excluded_flow"], "snapshot excluded_flow"))
    if not excluded.is_absolute() or os.fspath(excluded.resolve(strict=False)) != os.fspath(excluded):
        raise ValidationError("snapshot excluded_flow must be an absolute canonical path")
    if "stable" in data:
        raise ValidationError("snapshot stability cannot be caller supplied")
    paths = []
    for entry in data["entries"]:
        if not isinstance(entry, dict):
            raise ValidationError("snapshot entry must be an object")
        path = require_string(entry.get("path"), "snapshot entry.path")
        if Path(path).is_absolute() or any(part in {".", ".."} for part in path.split("/")):
            raise ValidationError("snapshot path must be repository relative")
        paths.append(path)
        if path == data["excluded_flow"]:
            raise ValidationError("snapshot includes excluded flow")
        if set(entry) != {"path", "status", "head", "index", "worktree"}:
            raise ValidationError("snapshot entry fields are invalid")
        status_data = entry.get("status")
        if not isinstance(status_data, dict) or set(status_data) != {"index", "worktree"}:
            raise ValidationError("snapshot entry.status must contain index/worktree")
        for value in status_data.values():
            if not isinstance(value, str) or len(value) != 1:
                raise ValidationError("invalid snapshot status")
        for key in ("head", "index", "worktree"):
            metadata = entry[key]
            if metadata is None:
                continue
            required = {"mode", "kind", "digest", "stage"} if key == "index" else {"mode", "kind", "digest"}
            if not isinstance(metadata, dict) or set(metadata) != required:
                raise ValidationError("invalid snapshot entry metadata")
            for field in required:
                if not isinstance(metadata[field], str) or field != "digest" and not metadata[field]:
                    raise ValidationError("invalid snapshot metadata field")
    if paths != sorted(paths) or len(paths) != len(set(paths)):
        raise ValidationError("snapshot entries are not stable and unique")
    payload = {key: data[key] for key in ("head", "index", "entries")}
    if data["snapshot_id"] != sha256(canonical(payload)):
        raise ValidationError("snapshot_id does not match snapshot data")


STATUSES = {"running", "awaiting-input", "budget-exhausted", "complete", "blocked", "failed"}
PHASES = ("analysis", "implementation", "review")
PHASE_STATUSES = {"pending", "running", "completed", "blocked", "failed"}
ISSUE_STATES = {"open", "fixed", "recurred", "rejected"}
VERDICTS = {"conformant", "conformant-with-findings", "non-conformant", "insufficient-evidence"}
EVIDENCE_TYPES = {"verification.recorded", "review.recorded", "cause.recorded"}
MODE_PHASES = {"analyze": ["analysis"], "execute": ["implementation"], "review": ["review"], "cycle": list(PHASES)}


def unique_object(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValidationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def invalid_constant(value: str) -> None:
    raise ValidationError(f"invalid JSON constant: {value}")


def utc(value: object, label: str) -> datetime:
    value = require_string(value, label)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)", value):
        raise ValidationError(f"{label} must be UTC RFC3339")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{label} must be UTC RFC3339") from exc


def strings(value: object, label: str, nonempty: bool = False) -> list[str]:
    result = require_list(value, label)
    for item in result:
        require_string(item, label)
    if len(result) != len(set(result)) or nonempty and not result:
        raise ValidationError(f"{label} must contain unique IDs")
    return result


def enum(value: object, values: set | tuple, label: str) -> str:
    value = require_string(value, label)
    if value not in values:
        raise ValidationError(f"invalid {label}")
    return value


def integer(value: object, label: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValidationError(f"{label} must be an integer >= {minimum}")
    return value


@dataclass(frozen=True)
class Record:
    event_id: str
    kind: str
    data: dict
    at: datetime
    position: int
    entity: bool = False


class Replay:
    schema_version = 3
    event_types = EVENT_TYPES
    actors = ACTORS

    def __init__(self, frontmatter: dict, path: Path):
        self.frontmatter = frontmatter
        self.path = path.resolve(strict=False)
        self.records: dict[str, Record] = {}
        self.snapshots: dict[str, Record] = {}
        self.latest_snapshot: str | None = None
        self.requirements: dict[str, str] = {}
        self.requested: list[str] = []
        self.authorities: list[Record] = []
        self.phases: dict[str, Record] = {}
        self.issues: dict[str, tuple[str, Record]] = {}
        self.issue_boundaries: dict[str, Record] = {}
        self.routes: dict[str, str] = {}
        self.gaps: set[str] = set()
        self.reviews: list[Record] = []
        self.credited: set[str] = set()
        self.attempt_progress: dict[str, bool] = {}
        self.pending: set[str] = set()
        self.last_at: datetime | None = None
        self.status = "running"
        self.phase: str | None = None
        self.last_state: Record | None = None
        self.pause_position = -1
        self.action_seq = 0
        self.finished_seq = 0
        self.active: Record | None = None
        self.usage: float = 0
        self.extension = 0
        self.budget: Record | None = None
        self.terminal: Record | None = None
        self.resume: Record | None = None

    def resolve(self, value: object, label: str, kinds: set[str] | None = None, entity: bool | None = None) -> Record:
        value = require_string(value, label)
        record = self.records.get(value)
        if record is None or kinds is not None and record.kind not in kinds or entity is not None and record.entity != entity:
            raise ValidationError(f"{label} does not resolve to an earlier entity/event of the required type: {value}")
        return record

    def refs(self, value: object, label: str, kinds: set[str] | None = None, entity: bool | None = None, nonempty: bool = False) -> list[str]:
        result = strings(value, label, nonempty)
        for ref in result:
            self.resolve(ref, label, kinds, entity)
        return result

    def declare(self, value: object, record: Record) -> None:
        identity = require_string(value, "entity ID")
        if identity in self.records or identity == record.event_id:
            raise ValidationError(f"duplicate ID: {identity}")
        self.records[identity] = Record(record.event_id, record.kind, record.data, record.at, record.position, True)

    def current(self, snapshot_id: object, label: str) -> Record:
        record = self.resolve(snapshot_id, label, {"snapshot.captured"}, True)
        if snapshot_id != self.latest_snapshot:
            raise ValidationError(f"{label} is stale")
        return record

    def fresh(self, record: Record, snapshot_id: str) -> None:
        capture_record = self.snapshots[snapshot_id]
        if record.data.get("snapshot_id") != snapshot_id or record.position < capture_record.position or utc(record.data.get("performed_at"), "performed_at") < capture_record.at:
            raise ValidationError("selected evidence is stale")

    def passing(self, review: Record) -> bool:
        return review.data["verdict"] in {"conformant", "conformant-with-findings"} and all(all(row[key] in {"pass", "not-applicable"} for key in ("plan", "code", "evidence")) for row in review.data["acceptance_matrix"].values())

    def analysis_prerequisite(self) -> None:
        if "analysis" not in self.phases or self.phases["analysis"].data["status"] != "completed":
            raise ValidationError("completed analysis evidence is required")

    def implementation_prerequisite(self) -> None:
        self.analysis_prerequisite()
        if "implementation" not in self.phases or self.phases["implementation"].data["status"] != "completed":
            raise ValidationError("completed implementation evidence is required")

    def apply(self, event: dict, position: int) -> None:
        if set(event) != {"id", "type", "at", "actor", "flow_id", "refs", "data"}:
            raise ValidationError(f"invalid envelope at event {position + 1}")
        identity = require_string(event["id"], "event.id")
        if identity in self.records:
            raise ValidationError(f"duplicate ID: {identity}")
        kind = require_string(event["type"], "event.type")
        actor = require_string(event["actor"], "event.actor")
        if kind not in self.event_types or actor not in self.actors:
            raise ValidationError("invalid event type or actor")
        if event["flow_id"] != self.frontmatter["flow_id"] or not isinstance(event["data"], dict):
            raise ValidationError("invalid event flow_id or data")
        if kind == "review.recorded" and actor != "reviewer":
            raise ValidationError("review must be recorded by reviewer")
        if kind == "supervisor.recorded" and actor != "supervisor":
            raise ValidationError("supervisor summary must be recorded by supervisor")
        at = utc(event["at"], "event.at")
        if self.last_at is not None and at < self.last_at:
            raise ValidationError("event timestamps must be monotonic")
        self.refs(event["refs"], "event.refs")
        if position == 0 and kind != "flow.created":
            raise ValidationError("first event must be flow.created")
        record = Record(identity, kind, event["data"], at, position)
        if self.terminal is not None and kind not in {"authority.recorded", "state.changed", "resume.recorded"} and self.status != "running":
            raise ValidationError("terminal flow requires authorized continuation")
        handler = getattr(self, "on_" + kind.replace(".", "_"))
        handler(record)
        self.records[identity] = record
        self.last_at = at

    def on_flow_created(self, record: Record) -> None:
        data = record.data
        if record.position != 0 or data.get("flow_id") != self.frontmatter["flow_id"] or type(data.get("schema_version")) is not int or data["schema_version"] != self.schema_version or data.get("mode") != self.frontmatter["mode"]:
            raise ValidationError("flow.created identity/schema/mode mismatch")
        declared_lineage = None if self.frontmatter["lineage"] == "null" else {"successor_of": self.frontmatter["lineage.successor_of"], "applicability": self.frontmatter["lineage.applicability"]}
        if declared_lineage is None and data.get("lineage") is not None or declared_lineage is not None and (not isinstance(data.get("lineage"), dict) or data["lineage"].get("successor_of") != declared_lineage["successor_of"]):
            raise ValidationError("flow.created lineage differs from frontmatter")
        if "lineage" in data and data["lineage"] is not None:
            if not isinstance(data["lineage"], dict):
                raise ValidationError("lineage must be null or an object")
            for key in ("successor_of", "applicability"):
                require_string(data["lineage"].get(key), "lineage." + key)

    def on_authority_recorded(self, record: Record) -> None:
        data = record.data
        for key in ("scope", "applicability"):
            require_string(data.get(key), "authority." + key)
        phases = strings(data.get("requested_phases"), "requested_phases", True)
        if any(phase not in PHASES for phase in phases) or phases != sorted(phases, key=PHASES.index):
            raise ValidationError("invalid requested phase order")
        if phases[:len(self.requested)] != self.requested:
            raise ValidationError("requested phases cannot be removed or reordered")
        if not self.authorities and any(phase not in phases for phase in MODE_PHASES[self.frontmatter["mode"]]):
            raise ValidationError("authority does not cover initiating mode")
        requirements = data.get("original_requirements")
        if not isinstance(requirements, dict) or not requirements:
            raise ValidationError("authority original_requirements must be a non-empty object")
        for key, value in requirements.items():
            require_string(key, "requirement ID")
            require_string(value, "original requirement text")
        if any(requirements.get(key) != value for key, value in self.requirements.items()):
            raise ValidationError("original requirements cannot disappear or change")
        if "budget_extension_seconds" in data:
            extension = integer(data["budget_extension_seconds"], "budget_extension_seconds", 1)
            require_string(data.get("budget_extension_authority"), "budget_extension_authority")
            self.extension += extension
        self.requirements = dict(requirements)
        self.requested = phases
        self.authorities.append(record)

    def on_snapshot_captured(self, record: Record) -> None:
        data = record.data
        validate_snapshot_data(data)
        if data["excluded_flow"] != os.fspath(self.path):
            raise ValidationError("snapshot excluded_flow does not match exact flow path")
        root = Path(self.frontmatter["repository.root"]).resolve(strict=False)
        relative_flow = flow_relative_path(root, self.path)
        if any(entry["path"] == relative_flow for entry in data["entries"]):
            raise ValidationError("snapshot includes excluded flow")
        identity = data["snapshot_id"]
        if identity in self.records:
            earlier = self.resolve(identity, "snapshot_id", {"snapshot.captured"}, True)
            if earlier.data != data:
                raise ValidationError("snapshot identity has conflicting data")
        else:
            self.declare(identity, record)
        self.snapshots[identity] = record
        self.latest_snapshot = identity

    def on_phase_recorded(self, record: Record) -> None:
        data = record.data
        phase = require_string(data.get("phase"), "phase")
        status = require_string(data.get("status"), "phase.status")
        if phase not in PHASES or status not in PHASE_STATUSES:
            raise ValidationError("invalid phase or phase status")
        self.refs(data.get("evidence_refs"), "phase evidence_refs", nonempty=status == "completed")
        if phase in {"implementation", "review"}:
            self.analysis_prerequisite()
        if phase == "review":
            self.implementation_prerequisite()
        if phase not in self.requested and not (phase == "analysis" or phase == "implementation" and "review" in self.requested):
            raise ValidationError("phase is not authorized")
        self.phases[phase] = record

    def on_issue_opened(self, record: Record) -> None:
        data = record.data
        require_string(data.get("symptom"), "issue.symptom")
        requirements = strings(data.get("requirement_ids"), "issue requirement_ids", True)
        if not set(requirements).issubset(self.requirements):
            raise ValidationError("issue references unknown original requirement")
        self.refs(data.get("evidence_refs"), "issue evidence_refs", nonempty=True)
        self.declare(data.get("issue_id"), record)
        self.issues[data["issue_id"]] = ("open", record)
        self.issue_boundaries[data["issue_id"]] = record

    def disposition(self, review: Record, issue_id: str, state: str) -> None:
        self.current(review.data["snapshot_id"], "disposition snapshot")
        self.fresh(review, review.data["snapshot_id"])
        if review.position <= self.issue_boundaries[issue_id].position:
            raise ValidationError("review predates latest issue opening or recurrence")
        item = review.data.get("issue_dispositions", {}).get(issue_id)
        if item is None or item["state"] != state:
            raise ValidationError("issue update requires matching fresh reviewer disposition")

    def on_issue_updated(self, record: Record) -> None:
        data = record.data
        issue_id = require_string(data.get("issue_id"), "issue_id")
        self.resolve(issue_id, "issue_id", {"issue.opened"}, True)
        state = require_string(data.get("state"), "issue.state")
        old = self.issues[issue_id][0]
        allowed = {"open": {"fixed", "rejected"}, "recurred": {"fixed", "rejected"}, "fixed": {"recurred"}, "rejected": {"open", "recurred"}}
        if state not in ISSUE_STATES or state not in allowed[old]:
            raise ValidationError("invalid issue transition")
        refs = self.refs(data.get("evidence_refs"), "issue evidence_refs", nonempty=True)
        if state in {"fixed", "rejected"}:
            if state == "rejected":
                require_string(data.get("rationale"), "rejection rationale")
                review = self.resolve(data.get("rejected_by_review_id"), "rejected_by_review_id", {"review.recorded"}, True)
                self.disposition(review, issue_id, state)
            else:
                candidates = [review for review in self.reviews if review.data.get("issue_dispositions", {}).get(issue_id, {}).get("state") == state and review.data["snapshot_id"] == self.latest_snapshot]
                if not candidates:
                    raise ValidationError("fixed issue requires fresh reviewer disposition")
                self.disposition(candidates[-1], issue_id, state)
        if state == "recurred":
            self.pending.add(record.event_id)
            self.issue_boundaries[issue_id] = record
        elif state == "open":
            self.issue_boundaries[issue_id] = record
        self.issues[issue_id] = (state, record)

    def on_cause_recorded(self, record: Record) -> None:
        data = record.data
        require_string(data.get("summary"), "cause.summary")
        enum(data.get("confidence"), {"confirmed", "probable", "unknown"}, "cause confidence")
        self.refs(data.get("evidence_refs"), "cause evidence_refs", nonempty=True)
        self.declare(data.get("cause_id"), record)

    def on_route_recorded(self, record: Record) -> None:
        data = record.data
        gap = require_string(data.get("gap_id"), "gap_id")
        self.resolve(gap, "route gap_id", {"issue.opened"}, True)
        route = require_string(data.get("route"), "route")
        if route not in {"evidence-collection", "supervisor", "operator"}:
            raise ValidationError("invalid route")
        require_string(data.get("owner"), "route owner")
        require_string(data.get("reason"), "route reason")
        self.routes[gap] = route

    def on_action_started(self, record: Record) -> None:
        data = record.data
        action_id = require_string(data.get("action_id"), "action_id")
        seq = integer(data.get("action_seq"), "action_seq", 1)
        kind = require_string(data.get("kind"), "action kind")
        if kind not in {"repair", "diagnostic"} or seq <= self.action_seq:
            raise ValidationError("invalid action kind/sequence")
        if self.active is not None:
            raise ValidationError("overlapping actions are unsupported")
        if not self.authorities or self.budget is None:
            raise ValidationError("action requires authority and budget profile")
        if self.pending:
            raise ValidationError("pending supervisor trigger before next action: " + ",".join(sorted(self.pending)))
        if self.status != "running" or self.usage >= 7200 + self.extension:
            raise ValidationError("new action is not permitted in current state/budget")
        self.declare(action_id, record)
        self.action_seq = seq
        self.active = record

    def on_action_finished(self, record: Record) -> None:
        data = record.data
        action_id = require_string(data.get("action_id"), "action_id")
        start = self.resolve(action_id, "action_id", {"action.started"}, True)
        if self.active is None or start.event_id != self.active.event_id:
            raise ValidationError("unpaired or duplicate action finish")
        started = utc(data.get("started_at"), "started_at")
        finished = utc(data.get("finished_at"), "finished_at")
        duration = data.get("duration_seconds")
        if type(duration) not in {int, float} or not math.isfinite(duration) or duration < 0 or finished < started or duration != (finished - started).total_seconds():
            raise ValidationError("invalid action duration")
        if started != start.at or finished != record.at or data.get("kind") != start.data["kind"] or integer(data.get("action_seq"), "action_seq", 1) != start.data["action_seq"]:
            raise ValidationError("action identity/time/sequence changed between start and finish")
        previous = self.usage
        self.usage += duration
        self.finished_seq = data["action_seq"]
        self.active = None
        if previous < 5400 <= self.usage or previous < 7200 + self.extension <= self.usage:
            self.pending.add(record.event_id)

    def on_budget_recorded(self, record: Record) -> None:
        data = record.data
        if type(data.get("limit_seconds")) is not int or data["limit_seconds"] != 7200 or type(data.get("warning_seconds")) is not int or data["warning_seconds"] != 5400:
            raise ValidationError("immutable budget profile must be 5400/7200")
        seq = integer(data.get("accounted_through_action_seq"), "accounted_through_action_seq")
        if seq > self.finished_seq or self.budget is not None and seq < self.budget.data["accounted_through_action_seq"]:
            raise ValidationError("budget accounting sequence is stale or reset")
        self.budget = record

    def on_verification_recorded(self, record: Record) -> None:
        data = record.data
        self.resolve(data.get("snapshot_id"), "verification snapshot_id", {"snapshot.captured"}, True)
        require_string(data.get("command"), "verification command")
        if type(data.get("exit_status")) is not int:
            raise ValidationError("exit_status must be an integer")
        performed = utc(data.get("performed_at"), "verification performed_at")
        if performed > record.at:
            raise ValidationError("verification performed_at is in the future")
        self.declare(data.get("check_id"), record)

    def on_review_recorded(self, record: Record) -> None:
        data = record.data
        self.analysis_prerequisite()
        self.resolve(data.get("snapshot_id"), "review snapshot_id", {"snapshot.captured"}, True)
        enum(data.get("verdict"), VERDICTS, "review verdict")
        self.refs(data.get("finding_ids"), "review finding_ids", {"issue.opened"}, True)
        gaps = self.refs(data.get("gap_ids"), "review gap_ids", {"issue.opened"}, True)
        performed = utc(data.get("performed_at"), "review performed_at")
        if performed > record.at:
            raise ValidationError("review performed_at is in the future")
        matrix = data.get("acceptance_matrix")
        if not isinstance(matrix, dict) or set(matrix) != set(self.requirements):
            raise ValidationError("review acceptance matrix must cover all original requirements")
        for row in matrix.values():
            if not isinstance(row, dict):
                raise ValidationError("invalid acceptance row")
            for key in ("plan", "code", "evidence"):
                enum(row.get(key), {"pass", "fail", "not-applicable"}, "acceptance outcome")
                if row[key] == "not-applicable":
                    require_string(row.get("reason"), "not-applicable reason")
        dispositions = data.get("issue_dispositions", {})
        if not isinstance(dispositions, dict):
            raise ValidationError("issue_dispositions must be an object")
        for issue_id, disposition in dispositions.items():
            self.resolve(issue_id, "disposition issue", {"issue.opened"}, True)
            if not isinstance(disposition, dict):
                raise ValidationError("invalid reviewer issue disposition")
            enum(disposition.get("state"), {"fixed", "rejected"}, "disposition state")
            require_string(disposition.get("rationale"), "disposition rationale")
            self.refs(disposition.get("evidence_refs"), "disposition evidence_refs", nonempty=True)
        for earlier in self.reviews:
            if earlier.data["snapshot_id"] == data["snapshot_id"] and (earlier.data["verdict"] != data["verdict"] or earlier.data["acceptance_matrix"] != matrix):
                self.pending.add(record.event_id)
        if self.reviews:
            earlier = self.reviews[-1].data["acceptance_matrix"]
            if any(earlier.get(key, {}).get(axis) == "pass" and row[axis] == "fail" for key, row in matrix.items() for axis in ("plan", "code", "evidence")):
                self.pending.add(record.event_id)
        self.gaps.update(gaps)
        self.reviews.append(record)
        self.declare(data.get("review_id"), record)

    def cause_support(self, record: Record) -> set[str]:
        if record.kind != "cause.recorded":
            return {self.progress_key(record)}
        return {key for ref in record.data["evidence_refs"] for key in self.cause_support(self.records[ref])}

    def progress_key(self, record: Record) -> str:
        if record.kind == "cause.recorded":
            payload = sorted(self.cause_support(record))
        else:
            payload = {key: value for key, value in record.data.items() if key not in {"check_id", "review_id", "performed_at"}}
        return record.kind + ":" + sha256(canonical(payload))

    def on_attempt_recorded(self, record: Record) -> None:
        data = record.data
        self.refs(data.get("issue_refs"), "attempt issue_refs", {"issue.opened"}, True)
        for key in ("hypothesis", "action"):
            require_string(data.get(key), "attempt " + key)
        self.resolve(data.get("input_snapshot"), "attempt input_snapshot", {"snapshot.captured"}, True)
        self.current(data.get("output_snapshot"), "attempt output_snapshot")
        self.refs(data.get("evidence_refs"), "attempt evidence_refs")
        progress = data.get("progress_delta")
        if not isinstance(progress, dict) or set(progress) != {"new_evidence_event_ids", "resolved_requirement_ids", "new_cause_ids"}:
            raise ValidationError("progress_delta has invalid shape")
        evidence = self.refs(progress["new_evidence_event_ids"], "new_evidence_event_ids", EVIDENCE_TYPES, False)
        causes = self.refs(progress["new_cause_ids"], "new_cause_ids", {"cause.recorded"}, True)
        resolved = strings(progress["resolved_requirement_ids"], "resolved_requirement_ids")
        if not set(resolved).issubset(self.requirements):
            raise ValidationError("resolved requirement is unknown")
        credits = set()
        for ref in evidence + causes:
            item = self.records[ref]
            if item.kind in {"verification.recorded", "review.recorded"}:
                self.fresh(item, self.latest_snapshot)
            if item.kind == "cause.recorded" and not item.data["evidence_refs"]:
                raise ValidationError("new cause requires actual evidence")
            token = self.progress_key(item)
            if token not in self.credited:
                credits.add(token)
        for requirement in resolved:
            current_reviews = [item for item in self.reviews if item.data["snapshot_id"] == self.latest_snapshot and requirement in item.data["acceptance_matrix"] and all(item.data["acceptance_matrix"][requirement][axis] == "pass" for axis in ("plan", "code", "evidence"))]
            if not current_reviews:
                raise ValidationError("resolved requirement lacks current positive reviewer evidence")
            self.fresh(current_reviews[-1], self.latest_snapshot)
            token = "requirement:" + requirement + ":" + self.latest_snapshot
            if token not in self.credited:
                credits.add(token)
        if not credits:
            self.pending.add(record.event_id)
        self.credited.update(credits)
        self.declare(data.get("attempt_id"), record)
        self.attempt_progress[data["attempt_id"]] = bool(credits)

    def on_supervisor_recorded(self, record: Record) -> None:
        data = record.data
        triggers = self.refs(data.get("trigger_refs"), "supervisor trigger_refs", entity=False)
        self.refs(data.get("issue_refs"), "supervisor issue_refs", {"issue.opened"}, True)
        self.refs(data.get("cause_refs"), "supervisor cause_refs", {"cause.recorded"}, True)
        diagnosis = data.get("diagnosis")
        if not isinstance(diagnosis, dict):
            raise ValidationError("supervisor diagnosis must be an object")
        self.refs(diagnosis.get("evidence_refs"), "supervisor diagnosis evidence_refs", nonempty=True)
        require_list(data.get("recommendations"), "supervisor recommendations")
        require_string(data.get("summary"), "supervisor summary")
        self.pending.difference_update(triggers)
        if "supervisor_id" in data:
            self.declare(data["supervisor_id"], record)

    def on_resume_recorded(self, record: Record) -> None:
        data = record.data
        enum(data.get("reason"), {"awaiting-input", "budget-exhausted", "continuation"}, "resume reason")
        if data["reason"] != "continuation" and data.get("prior_state") != data["reason"] or data["reason"] == "continuation" and data.get("prior_state") != "complete":
            raise ValidationError("invalid resume prior_state/reason")
        if self.status != data["prior_state"]:
            raise ValidationError("resume does not match paused state")
        if self.active is not None or integer(data.get("preserved_action_seq"), "preserved_action_seq") != self.finished_seq:
            raise ValidationError("resume resets action sequence")
        require_string(data.get("applicability"), "resume applicability")
        if self.resume is not None:
            raise ValidationError("resume authority is already used")
        authority = self.resolve(data.get("authority_ref"), "resume authority_ref", {"authority.recorded"}, False)
        if authority.position <= self.pause_position:
            raise ValidationError("resume requires new authority")
        if authority.data["applicability"] != data["applicability"]:
            raise ValidationError("resume applicability does not match authority")
        if data["reason"] == "continuation":
            if self.status != "complete" or self.frontmatter["mode"] == "cycle":
                raise ValidationError("continuation requires completed single-phase flow")
        self.resume = record

    def on_state_changed(self, record: Record) -> None:
        data = record.data
        for key in ("from_status", "to_status", "from_phase", "to_phase", "reason"):
            require_string(data.get(key), "state change " + key)
        old, new = data["from_status"], data["to_status"]
        if old not in STATUSES or new not in STATUSES or data["from_phase"] not in (*PHASES, "complete") or data["to_phase"] not in (*PHASES, "complete"):
            raise ValidationError("invalid state status/phase")
        if old != self.status or self.phase is not None and data["from_phase"] != self.phase:
            raise ValidationError("state transition does not match prior status/phase")
        if old == "running":
            if new == "running" and (data["to_phase"] == "complete" or data["from_phase"] == "complete" or PHASES.index(data["to_phase"]) < PHASES.index(data["from_phase"])):
                raise ValidationError("phase cannot move backwards")
        elif old in {"awaiting-input", "budget-exhausted", "complete"} and new == "running":
            authority = self.resolve(data.get("authority_ref"), "transition authority_ref", {"authority.recorded"}, False)
            if authority.position <= self.pause_position:
                raise ValidationError("resume requires new authority after pause")
            if self.resume is None:
                raise ValidationError("state transition requires matching resume")
            expected_reason = "continuation" if old == "complete" else old
            if (self.resume.data.get("reason") != expected_reason
                    or self.resume.data.get("prior_state") != old
                    or self.resume.data.get("authority_ref") != data.get("authority_ref")
                    or self.resume.position <= self.pause_position):
                raise ValidationError("state transition requires matching resume")
            if old == "budget-exhausted" and ("budget_extension_seconds" not in authority.data or self.usage >= 7200 + self.extension):
                raise ValidationError("budget resume requires positive renewed budget authority")
            if old == "complete":
                if self.frontmatter["mode"] == "cycle" or data["to_phase"] not in self.requested or data["to_phase"] in self.phases and self.phases[data["to_phase"]].data["status"] == "completed":
                    raise ValidationError("complete continuation must authorize a remaining single-flow phase")
                self.terminal = None
            self.resume = None
        elif old in {"awaiting-input", "budget-exhausted"} and new in {"blocked", "failed"}:
            pass
        else:
            raise ValidationError("illegal state transition")
        if new in {"complete", "blocked", "failed"} and (self.terminal is None or self.terminal.data["outcome"] != new):
            raise ValidationError("terminal state requires matching terminal intent")
        for phase in (data["from_phase"], data["to_phase"]):
            if phase != "complete" and phase not in self.requested and not (phase == "analysis" or phase == "implementation" and "review" in self.requested):
                raise ValidationError("state phase is not authorized")
        if new == "complete" and data["to_phase"] != "complete":
            raise ValidationError("complete status requires complete phase")
        if "authority_ref" in data and data["authority_ref"] is not None:
            self.resolve(data["authority_ref"], "authority_ref", {"authority.recorded"}, False)
        if new == "budget-exhausted" and self.usage < 7200 + self.extension:
            raise ValidationError("budget-exhausted state before exhaustion")
        self.status, self.phase = new, data["to_phase"]
        self.last_state = record
        if new != "running":
            self.pause_position = record.position

    def on_terminal_recorded(self, record: Record) -> None:
        data = record.data
        if not {"outcome", "snapshot_id", "review_id", "verification_ids", "issue_ids", "supervisor_id"}.issubset(data):
            raise ValidationError("terminal required fields are missing")
        outcome = require_string(data.get("outcome"), "terminal outcome")
        if outcome not in {"complete", "blocked", "failed", "budget-exhausted"}:
            raise ValidationError("invalid terminal outcome")
        snapshot_id = require_string(data.get("snapshot_id"), "terminal snapshot_id")
        self.current(snapshot_id, "terminal snapshot_id")
        checks = self.refs(data.get("verification_ids"), "terminal verification_ids", {"verification.recorded"}, True)
        issues = self.refs(data.get("issue_ids"), "terminal issue_ids", {"issue.opened"}, True)
        review = None if data.get("review_id") is None else self.resolve(data["review_id"], "terminal review_id", {"review.recorded"}, True)
        supervisor = self.resolve(data.get("supervisor_id"), "terminal supervisor_id", {"supervisor.recorded"}, False)
        if self.pending:
            raise ValidationError("terminal has pending supervisor triggers")
        if self.budget is None or self.budget.data["accounted_through_action_seq"] != self.finished_seq:
            raise ValidationError("terminal requires current budget accounting")
        required_after = max([self.snapshots[snapshot_id].position, *(self.records[check_id].position for check_id in checks), *([review.position] if review is not None else [])])
        if outcome == "complete":
            if self.active:
                raise ValidationError("cannot complete with an ongoing action")
            if any(state in {"open", "recurred"} for state, _ in self.issues.values()):
                raise ValidationError("cannot complete with open/recurred issues or gaps")
            for issue_id, (state, _) in self.issues.items():
                candidates = [item for item in self.reviews if item.data["snapshot_id"] == snapshot_id and item.data.get("issue_dispositions", {}).get(issue_id, {}).get("state") == state]
                if not candidates:
                    raise ValidationError("closed issue lacks current reviewer confirmation")
                self.disposition(candidates[-1], issue_id, state)
                required_after = max(required_after, candidates[-1].position)
            for phase in self.requested:
                if phase not in self.phases or self.phases[phase].data["status"] != "completed":
                    raise ValidationError("completion lacks completed authorized phase: " + phase)
                required_after = max(required_after, self.phases[phase].position)
            if "implementation" in self.requested or "review" in self.requested:
                self.analysis_prerequisite()
            if "review" in self.requested:
                self.implementation_prerequisite()
                if review is None:
                    raise ValidationError("completion requires final review")
                self.fresh(review, snapshot_id)
                implementation = self.phases.get("implementation")
                if implementation is None or review.position <= implementation.position:
                    raise ValidationError("final review must follow completed implementation")
                if set(review.data["acceptance_matrix"]) != set(self.requirements):
                    raise ValidationError("final review does not cover current original requirements")
                if not self.passing(review) or review.data["finding_ids"] and any(self.issues[item][0] in {"open", "recurred"} for item in review.data["finding_ids"]):
                    raise ValidationError("final review is not conformant/passing")
                required_after = max(required_after, review.position)
            if "implementation" in self.requested and self.frontmatter["mode"] != "review":
                if not checks:
                    raise ValidationError("implementation completion requires successful checks")
            for check_id in checks:
                check = self.records[check_id]
                self.fresh(check, snapshot_id)
                if check.data["exit_status"] != 0:
                    raise ValidationError("selected terminal check failed")
                required_after = max(required_after, check.position)
        else:
            if outcome == "budget-exhausted" and self.usage < 7200 + self.extension:
                raise ValidationError("terminal budget-exhausted before exhaustion")
        if supervisor.position <= required_after:
            raise ValidationError("final supervisor must follow required evidence")
        if self.status != "running" and self.status != outcome and not (self.status in {"budget-exhausted", "awaiting-input"} and outcome in {"blocked", "failed"}):
            raise ValidationError("terminal conflicts with replayed state")
        self.terminal = record

    def finish(self) -> dict:
        if not self.authorities or self.budget is None:
            raise ValidationError("missing authority or budget event")
        for gap in self.gaps:
            if gap not in self.routes:
                raise ValidationError("unrouted verification gap: " + gap)
        for review in self.reviews:
            if review.data["verdict"] == "insufficient-evidence" and any(self.routes.get(gap) != "evidence-collection" for gap in review.data["gap_ids"]):
                raise ValidationError("insufficient evidence requires evidence-collection routing")
        if self.frontmatter["status"] not in STATUSES or self.frontmatter["phase"] not in (*PHASES, "complete"):
            raise ValidationError("invalid frontmatter status/phase")
        if self.status != self.frontmatter["status"] or self.phase is not None and self.phase != self.frontmatter["phase"]:
            raise ValidationError("frontmatter conflicts with replayed status/phase")
        if self.frontmatter["status"] in {"complete", "blocked", "failed"} and self.terminal is None:
            raise ValidationError("terminal status requires terminal evidence")
        next_required = []
        if self.budget.data["accounted_through_action_seq"] != self.finished_seq:
            next_required.append({"type": "budget.recorded", "accounted_through_action_seq": self.finished_seq})
        if self.pending:
            next_required.append({"type": "supervisor.recorded", "trigger_refs": sorted(self.pending)})
        if self.usage >= 7200 + self.extension and self.status == "running":
            next_required.append({"type": "state.changed", "to_status": "budget-exhausted"})
        return {"usage_seconds": self.usage, "effective_limit_seconds": 7200 + self.extension, "next_required": next_required, "attempt_progress": self.attempt_progress}


class ReplayV4(Replay):
    schema_version = 4
    event_types = EVENT_TYPES | {"pair.started", "submission.recorded", "integration.recorded", "judgment.recorded"}
    actors = ACTORS | {"tester", "judge", "scraper"}
    classifications = {"implementation", "test", "both", "environment", "ambiguous", "insufficient-evidence"}
    fix_routes = {"implementation": {("implementation-fix", "worker")}, "test": {("test-fix", "tester")}, "both": {("implementation-fix", "worker"), ("test-fix", "tester")}}

    def __init__(self, frontmatter: dict, path: Path):
        super().__init__(frontmatter, path)
        self.pair: Record | None = None
        self.submissions: dict[str, Record] = {}
        self.integration: Record | None = None
        self.checks: list[Record] = []
        self.judgments: dict[str, Record] = {}
        self.judgment_routes: dict[str, list[Record]] = {}
        self.operator_resolutions: set[str] = set()
        self.event_actors: dict[str, str] = {}

    def apply(self, event: dict, position: int) -> None:
        kind, actor = event.get("type"), event.get("actor")
        if not isinstance(event.get("data"), dict):
            raise ValidationError("invalid event data")
        if kind in {"pair.started", "integration.recorded", "route.recorded"} and actor != "conductor":
            raise ValidationError("pair, integration and routes require conductor")
        if kind == "submission.recorded" and (actor not in {"worker", "tester"} or event.get("data", {}).get("role") != actor):
            raise ValidationError("submission actor must equal role")
        if kind == "issue.updated" and event.get("data", {}).get("state") in {"fixed", "rejected"} and actor not in {"reviewer", "conductor"}:
            raise ValidationError("issue closure requires reviewer disposition through conductor")
        if kind == "judgment.recorded" and actor != "judge":
            raise ValidationError("judgment requires judge")
        self._event_actor = actor
        self._event_refs = event.get("refs", [])
        super().apply(event, position)
        self.event_actors[event["id"]] = actor

    def paths(self, value: object, label: str, nonempty: bool = True) -> list[str]:
        result = strings(value, label, nonempty)
        for item in result:
            if "\\" in item or item.startswith("/") or any(char in item for char in "*?[]") or any(part in {"", ".", ".."} for part in item.split("/")):
                raise ValidationError(label + " must contain safe relative path prefixes")
        return result

    def covered(self, path: str, prefix: str) -> bool:
        return path == prefix or path.startswith(prefix + "/")

    def require_pair(self) -> Record:
        if self.pair is None:
            raise ValidationError("implementation requires independent worker/tester pair")
        return self.pair

    def current_integration(self) -> Record:
        self.require_pair()
        if self.integration is None:
            raise ValidationError("joint verification requires integration")
        self.current(self.integration.data["snapshot_id"], "integration snapshot")
        for role in ("worker", "tester"):
            if self.integration.data[role + "_submission"] != self.submissions[role].data["submission_id"]:
                raise ValidationError("latest submissions must be integrated")
        return self.integration

    def failure_gates(self) -> None:
        for check in self.checks:
            if check.data["exit_status"] == 0:
                continue
            judgments = [item for item in self.judgments.values() if check.data["check_id"] in item.data["verification_ids"]]
            if not judgments:
                raise ValidationError("failed joint check requires judge diagnosis")
            judgment = judgments[-1]
            identity = judgment.data["judgment_id"]
            classification = judgment.data["classification"]
            routes = self.judgment_routes.get(identity, [])
            actual = {(item.data["route"], item.data["owner"]) for item in routes}
            if classification in self.fix_routes:
                if not self.fix_routes[classification].issubset(actual):
                    raise ValidationError("judgment requires owner routing")
            elif classification == "ambiguous":
                if ("operator", "operator") not in actual or identity not in self.operator_resolutions:
                    raise ValidationError("ambiguous judgment requires operator resolution authority")
            else:
                evidence_routes = [item for item in routes if item.data["route"] == "evidence-collection" and item.data["owner"] in {"worker", "scraper"}]
                if not evidence_routes or not any(item.kind == "cause.recorded" and not item.entity and item.position > evidence_routes[-1].position for item in self.records.values()):
                    raise ValidationError("environment/insufficient evidence requires new diagnostic cause after route")

    def joint_success(self) -> None:
        integration = self.current_integration()
        self.failure_gates()
        checks = [item for item in self.checks if item.data["integration_id"] == integration.data["integration_id"] and item.data["snapshot_id"] == self.latest_snapshot]
        if not checks or checks[-1].data["exit_status"] != 0:
            raise ValidationError("current integration requires a fresh successful joint check after latest failure")

    def on_pair_started(self, record: Record) -> None:
        if self.pair is not None:
            raise ValidationError("pair baseline is immutable")
        self.analysis_prerequisite()
        data = record.data
        self.current(data.get("baseline_snapshot"), "pair baseline_snapshot")
        for key in ("worker_workspace", "tester_workspace"):
            raw = require_string(data.get(key), key)
            path = Path(raw)
            if not path.is_absolute() or os.path.normpath(raw) != raw:
                raise ValidationError("workspace must be absolute normalized path")
        worker, tester = Path(data["worker_workspace"]), Path(data["tester_workspace"])
        if worker == tester or worker in tester.parents or tester in worker.parents:
            raise ValidationError("workspaces must be distinct and nonnested")
        resolved_worker, resolved_tester = worker.resolve(strict=False), tester.resolve(strict=False)
        if resolved_worker == resolved_tester or resolved_worker in resolved_tester.parents or resolved_tester in resolved_worker.parents:
            raise ValidationError("workspaces must be physically distinct and nonnested")
        worker_scope = self.paths(data.get("worker_scope"), "worker_scope")
        tester_scope = self.paths(data.get("tester_scope"), "tester_scope")
        if any(self.covered(a, b) or self.covered(b, a) for a in worker_scope for b in tester_scope):
            raise ValidationError("worker and tester scopes overlap")
        if type(data.get("test_required")) is not bool:
            raise ValidationError("test_required must be boolean")
        require_string(data.get("test_reason"), "test_reason")
        if not data["test_required"]:
            evidence = self.refs(data.get("evidence_refs"), "test applicability evidence_refs", nonempty=True)
            if not any(self.records[ref].kind == "phase.recorded" and self.records[ref].data.get("phase") == "analysis" and self.records[ref].data.get("status") == "completed" and self.event_actors.get(self.records[ref].event_id) == "analyst" for ref in evidence):
                raise ValidationError("no-new-test applicability requires analyst analysis evidence")
        self.declare(data.get("pair_id"), record)
        self.pair = record

    def on_submission_recorded(self, record: Record) -> None:
        pair = self.require_pair()
        data = record.data
        if data.get("pair_id") != pair.data["pair_id"] or data.get("baseline_snapshot") != pair.data["baseline_snapshot"]:
            raise ValidationError("submission pair/baseline differs")
        role = enum(data.get("role"), {"worker", "tester"}, "submission role")
        stage = enum(data.get("stage"), {"initial", "repair"}, "submission stage")
        digest = require_string(data.get("artifact_digest"), "artifact_digest")
        if re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValidationError("artifact_digest must be lowercase SHA256")
        paths = self.paths(data.get("changed_paths"), "changed_paths", False)
        if any(not any(self.covered(path, prefix) for prefix in pair.data[role + "_scope"]) for path in paths):
            raise ValidationError("submission changed_paths exceed role scope")
        self.refs(data.get("evidence_refs"), "submission evidence_refs")
        if stage == "initial":
            if role in self.submissions or self.integration is not None:
                raise ValidationError("exactly one initial submission per role before integration")
        else:
            if set(self.submissions) != {"worker", "tester"} or self.integration is None:
                raise ValidationError("repair requires both initial submissions and integration")
            self.failure_gates()
            route = self.resolve(data.get("route_ref"), "repair route_ref", {"route.recorded"}, False)
            if (route.data["route"], route.data["owner"]) not in {("implementation-fix", "worker"), ("test-fix", "tester")} or route.data["owner"] != role or route.position <= max(self.submissions[role].position, self.integration.position):
                raise ValidationError("repair route must apply to role and current integration after its last submission")
            if route.data.get("judgment_id") is not None:
                source = self.resolve(route.data["judgment_id"], "repair judgment", {"judgment.recorded"}, True)
                if source.data["integration_id"] != self.integration.data["integration_id"]:
                    raise ValidationError("repair judgment integration is stale")
            else:
                source = self.resolve(route.data.get("review_id"), "repair review_id", {"review.recorded"}, True)
                if source.data["snapshot_id"] != self.integration.data["snapshot_id"] or source.position < self.integration.position:
                    raise ValidationError("repair reviewer evidence is stale")
        self.declare(data.get("submission_id"), record)
        self.submissions[role] = record

    def on_integration_recorded(self, record: Record) -> None:
        pair = self.require_pair()
        data = record.data
        self.failure_gates()
        if data.get("pair_id") != pair.data["pair_id"] or set(self.submissions) != {"worker", "tester"}:
            raise ValidationError("integration requires both submissions for pair")
        for role, submission in self.submissions.items():
            if data.get(role + "_submission") != submission.data["submission_id"]:
                raise ValidationError("integration must select latest submissions")
        self.current(data.get("snapshot_id"), "integration snapshot_id")
        self.refs(data.get("evidence_refs"), "integration evidence_refs")
        self.declare(data.get("integration_id"), record)
        self.integration = record

    def on_verification_recorded(self, record: Record) -> None:
        if self.pair is None and self._event_actor == "analyst":
            super().on_verification_recorded(record)
            return
        if "implementation" in self.requested or "review" in self.requested:
            integration = self.current_integration()
            self.failure_gates()
            if record.data.get("integration_id") != integration.data["integration_id"] or record.data.get("snapshot_id") != integration.data["snapshot_id"]:
                raise ValidationError("verification must match current integration and snapshot")
            boundary = integration.at
            evidence_routes = []
            for judgment in self.judgments.values():
                boundary = max(boundary, judgment.at)
                for route in self.judgment_routes.get(judgment.data["judgment_id"], []):
                    boundary = max(boundary, route.at)
                    if route.data["route"] == "evidence-collection":
                        evidence_routes.append(route)
            for previous in self.records.values():
                if previous.entity:
                    continue
                if (previous.kind == "authority.recorded" and previous.data.get("resolves_judgment_id") in self.operator_resolutions
                        or previous.kind == "cause.recorded" and any(previous.position > route.position for route in evidence_routes)
                        or previous.kind == "route.recorded" and previous.position > integration.position):
                    boundary = max(boundary, previous.at)
            for check in self.checks:
                if check.data["exit_status"] != 0:
                    boundary = max(boundary, check.at)
            if utc(record.data.get("performed_at"), "verification performed_at") < boundary:
                raise ValidationError("verification performed_at predates integration or latest failure resolution evidence")
            super().on_verification_recorded(record)
            self.fresh(record, self.latest_snapshot)
            self.checks.append(record)
        else:
            super().on_verification_recorded(record)

    def on_judgment_recorded(self, record: Record) -> None:
        data = record.data
        integration = self.current_integration()
        if data.get("integration_id") != integration.data["integration_id"]:
            raise ValidationError("judgment integration is stale")
        checks = self.refs(data.get("verification_ids"), "judgment verification_ids", {"verification.recorded"}, True, True)
        for identity in checks:
            check = self.records[identity]
            if check.data.get("integration_id") != integration.data["integration_id"] or check.data.get("snapshot_id") != self.latest_snapshot or check.data["exit_status"] == 0:
                raise ValidationError("judgment requires failed checks of current integration/snapshot")
            if any(identity in item.data["verification_ids"] for item in self.judgments.values()):
                raise ValidationError("failed check already judged")
        enum(data.get("classification"), self.classifications, "judgment classification")
        self.resolve(data.get("issue_id"), "judgment issue_id", {"issue.opened"}, True)
        self.refs(data.get("evidence_refs"), "judgment evidence_refs", nonempty=True)
        require_string(data.get("rationale"), "judgment rationale")
        self.declare(data.get("judgment_id"), record)
        self.judgments[data["judgment_id"]] = record

    def on_route_recorded(self, record: Record) -> None:
        data = record.data
        identity = data.get("judgment_id")
        if identity is None:
            if data.get("route") in {"implementation-fix", "test-fix"}:
                integration = self.integration
                if integration is None:
                    raise ValidationError("reviewer repair route requires integration")
                review = self.resolve(data.get("review_id"), "route review_id", {"review.recorded"}, True)
                self.fresh(review, self.latest_snapshot)
                if review.data["snapshot_id"] != integration.data["snapshot_id"] or review.position < integration.position or data.get("gap_id") not in review.data["finding_ids"] + review.data["gap_ids"]:
                    raise ValidationError("fix route requires current reviewer-owned finding or gap")
                if (data["route"], data.get("owner")) not in {("implementation-fix", "worker"), ("test-fix", "tester")}:
                    raise ValidationError("invalid repair owner")
                require_string(data.get("reason"), "route reason")
                self.routes[data["gap_id"]] = data["route"]
                return
            super().on_route_recorded(record)
            return
        judgment = self.resolve(identity, "route judgment_id", {"judgment.recorded"}, True)
        if self.integration is None or judgment.data["integration_id"] != self.integration.data["integration_id"]:
            raise ValidationError("route judgment integration is stale")
        if data.get("review_id") is not None:
            raise ValidationError("route must select judgment_id or review_id, not both")
        if data.get("gap_id") != judgment.data["issue_id"]:
            raise ValidationError("route issue differs from judgment")
        classification = judgment.data["classification"]
        allowed = self.fix_routes.get(classification)
        if allowed is None:
            allowed = {("operator", "operator")} if classification == "ambiguous" else {("evidence-collection", "worker"), ("evidence-collection", "scraper")}
        if (data.get("route"), data.get("owner")) not in allowed:
            raise ValidationError("route does not match judgment classification")
        require_string(data.get("reason"), "route reason")
        self.judgment_routes.setdefault(identity, []).append(record)
        self.routes[data["gap_id"]] = data["route"]

    def on_authority_recorded(self, record: Record) -> None:
        identity = record.data.get("resolves_judgment_id")
        if identity is not None:
            judgment = self.resolve(identity, "resolves_judgment_id", {"judgment.recorded"}, True)
            if judgment.data["classification"] != "ambiguous" or not any(item.data["route"] == "operator" for item in self.judgment_routes.get(identity, [])):
                raise ValidationError("operator resolution requires ambiguous judgment and operator route")
            require_string(record.data.get("operator_decision"), "operator_decision")
            if not any(self.records[ref].event_id == judgment.event_id for ref in self._event_refs) or self._event_actor != "operator":
                raise ValidationError("resolution requires operator actor and judgment ref")
            self.operator_resolutions.add(identity)
        super().on_authority_recorded(record)

    def on_action_started(self, record: Record) -> None:
        if record.data.get("kind") == "repair":
            self.failure_gates()
        super().on_action_started(record)

    def on_review_recorded(self, record: Record) -> None:
        if "implementation" in self.requested or "review" in self.requested:
            self.joint_success()
        super().on_review_recorded(record)

    def on_terminal_recorded(self, record: Record) -> None:
        if record.data.get("outcome") == "complete" and ("implementation" in self.requested or "review" in self.requested):
            self.joint_success()
            selected_events = {self.records[identity].event_id for identity in record.data.get("verification_ids", []) if identity in self.records}
            if not any(check.event_id in selected_events and check.data.get("integration_id") == self.integration.data["integration_id"] for check in self.checks):
                raise ValidationError("completion must select current joint verification")
        super().on_terminal_recorded(record)


class ReplayV5(ReplayV4):
    schema_version = 5
    event_types = (ReplayV4.event_types - {"pair.started"}) | {
        "question.recorded", "testing.decided", "execution.started", "role.assigned",
        "handoff.recorded", "disclosure.recorded", "override.recorded",
    }
    conductor_events = {
        "question.recorded", "testing.decided", "execution.started", "role.assigned",
        "handoff.recorded", "disclosure.recorded", "override.recorded",
    }

    data_fields = {
        "flow.created": {"flow_id", "schema_version", "protocol_version", "mode", "lineage"},
        "authority.recorded": {"scope", "requested_phases", "applicability", "original_requirements", "budget_extension_seconds", "budget_extension_authority", "resolves_judgment_id", "operator_decision", "answers_question_id", "authorized_test_kinds"},
        "question.recorded": {"question_id", "question", "blocking_for", "evidence_refs"},
        "testing.decided": {"decision_id", "decision", "reason", "evidence_refs", "test_kinds", "checks", "question_id", "answer_ref"},
        "execution.started": {"execution_id", "baseline_snapshot", "decision_id", "workspace_mode", "workspace_reason", "baseline_material"},
        "role.assigned": {"assignment_id", "execution_id", "role", "baseline_snapshot", "workspace", "write_scope", "baseline_read_scope", "commands", "decision_id", "evidence_refs"},
        "submission.recorded": {"submission_id", "execution_id", "assignment_id", "role", "baseline_snapshot", "artifact_digest", "changed_paths", "evidence_refs", "stage", "route_ref", "handoff_id"},
        "handoff.recorded": {"handoff_id", "execution_id", "recipient", "source_refs", "summary", "disclosure_refs"},
        "disclosure.recorded": {"disclosure_id", "execution_id", "recipient", "source_role", "paths", "content_digest", "reason"},
        "integration.recorded": {"integration_id", "execution_id", "decision_id", "submissions", "snapshot_id", "evidence_refs"},
        "override.recorded": {"override_id", "requirement_ids", "authority_ref", "scope", "replacement", "reason"},
        "budget.recorded": {"limit_seconds", "warning_seconds", "accounted_through_action_seq", "inherited"},
        "verification.recorded": {"check_id", "integration_id", "snapshot_id", "command", "exit_status", "performed_at", "check_name", "started_at", "finished_at", "before_snapshot_ref", "after_snapshot_ref", "evidence_refs", "output_path"},
    }

    def __init__(self, frontmatter: dict, path: Path):
        super().__init__(frontmatter, path)
        self.questions: dict[str, Record] = {}
        self.answers: dict[str, Record] = {}
        self.decision: Record | None = None
        self.execution: Record | None = None
        self.assignments: dict[str, Record] = {}
        self.disclosures: dict[str, Record] = {}
        self.inherited_budget: dict | None = None
        self.latest_captures: dict[str, Record] = {}

    def apply(self, event: dict, position: int) -> None:
        kind, actor, data = event.get("type"), event.get("actor"), event.get("data")
        if kind in self.conductor_events and actor != "conductor":
            raise ValidationError("v5 execution decisions and handoffs require conductor")
        if kind == "authority.recorded" and actor != "operator":
            raise ValidationError("authority requires operator")
        if isinstance(data, dict):
            if "extensions" in data and not isinstance(data["extensions"], dict):
                raise ValidationError("extensions must be an object")
            if kind in self.data_fields and set(data) - self.data_fields[kind] - {"extensions"}:
                raise ValidationError("unknown v5 data field; optional additions belong in extensions")
            if "extensions" in data:
                event = {**event, "data": {key: value for key, value in data.items() if key != "extensions"}}
        if kind == "verification.recorded" and self.execution is not None and actor != "conductor":
            raise ValidationError("joint verification requires conductor")
        super().apply(event, position)

    def on_flow_created(self, record: Record) -> None:
        super().on_flow_created(record)
        if record.data.get("protocol_version") != self.frontmatter["protocol_version"]:
            raise ValidationError("flow.created protocol_version mismatch")

    def digest(self, value: object, label: str) -> str:
        value = require_string(value, label)
        if re.fullmatch(r"[0-9a-f]{64}", value) is None:
            raise ValidationError(label + " must be lowercase SHA256")
        return value

    def absolute_path(self, value: object, label: str) -> Path:
        raw = require_string(value, label)
        path = Path(raw)
        if not path.is_absolute() or os.fspath(path.resolve(strict=False)) != raw:
            raise ValidationError(label + " must be an absolute canonical path")
        return path

    def resolved_decision(self) -> Record:
        if self.decision is None or self.decision.data["decision"] == "pending":
            raise ValidationError("execution requires latest resolved testing decision")
        return self.decision

    def require_execution(self, data: dict) -> Record:
        self.resolved_decision()
        if self.execution is None or data.get("execution_id") != self.execution.data["execution_id"]:
            raise ValidationError("execution_id must match current execution")
        return self.execution

    def on_question_recorded(self, record: Record) -> None:
        data = record.data
        require_string(data.get("question"), "question")
        blocking = strings(data.get("blocking_for"), "blocking_for", True)
        if not set(blocking).issubset({"testing-decision", "execution", "override"}):
            raise ValidationError("invalid question blocking_for")
        self.refs(data.get("evidence_refs"), "question evidence_refs", nonempty=True)
        self.declare(data.get("question_id"), record)
        self.questions[data["question_id"]] = record

    def on_authority_recorded(self, record: Record) -> None:
        data = record.data
        question_id = data.get("answers_question_id")
        if "authorized_test_kinds" in data:
            kinds = strings(data["authorized_test_kinds"], "authorized_test_kinds")
            if not set(kinds).issubset({"integration", "contract", "unit"}):
                raise ValidationError("invalid authorized_test_kinds")
            require_string(data.get("operator_decision"), "operator_decision")
        if "operator_decision" in data:
            require_string(data["operator_decision"], "operator_decision")
        if question_id is not None:
            question = self.resolve(question_id, "answers_question_id", {"question.recorded"}, True)
            require_string(data.get("operator_decision"), "operator_decision")
            if question_id in self.answers or not any(self.records[ref].event_id == question.event_id for ref in self._event_refs):
                raise ValidationError("answer requires unanswered question in envelope refs")
            self.answers[question_id] = record
        super().on_authority_recorded(record)

    def on_testing_decided(self, record: Record) -> None:
        data = record.data
        decision = enum(data.get("decision"), {"required", "none", "pending"}, "testing decision")
        require_string(data.get("reason"), "testing reason")
        self.refs(data.get("evidence_refs"), "testing evidence_refs", nonempty=True)
        kinds = strings(data.get("test_kinds"), "test_kinds")
        if not set(kinds).issubset({"integration", "contract", "unit"}) or decision == "none" and kinds or decision == "required" and not kinds:
            raise ValidationError("test_kinds differ from testing decision")
        checks = require_list(data.get("checks"), "testing checks")
        names = []
        for check in checks:
            if not isinstance(check, dict) or set(check) != {"name", "command"}:
                raise ValidationError("checks require name and command")
            names.append(require_string(check["name"], "check name"))
            require_string(check["command"], "check command")
        if len(names) != len(set(names)) or ("implementation" in self.requested or "review" in self.requested) and not checks:
            raise ValidationError("implementation requires nonempty uniquely named checks")
        if "question_id" not in data or "answer_ref" not in data:
            raise ValidationError("testing decision requires nullable question_id and answer_ref")
        question_id, answer_ref = data["question_id"], data["answer_ref"]
        if question_id is not None:
            question = self.resolve(question_id, "testing question_id", {"question.recorded"}, True)
            if "testing-decision" not in question.data["blocking_for"]:
                raise ValidationError("testing question must block testing-decision")
        if decision == "pending":
            if self.execution is not None or question_id is None or question_id in self.answers or answer_ref is not None:
                raise ValidationError("pending requires unanswered testing question before execution")
        elif question_id is not None:
            answer = self.resolve(answer_ref, "testing answer_ref", {"authority.recorded"}, False)
            if self.answers.get(question_id) != answer:
                raise ValidationError("testing answer must match actual operator answer")
        elif answer_ref is not None:
            answer = self.resolve(answer_ref, "testing answer_ref", {"authority.recorded"}, False)
            require_string(answer.data.get("operator_decision"), "operator_decision")
            if answer.data.get("answers_question_id") is not None:
                raise ValidationError("testing question_id must match answered question")
        if "unit" in kinds:
            answer = self.resolve(answer_ref, "unit authority answer_ref", {"authority.recorded"}, False)
            if "unit" not in answer.data.get("authorized_test_kinds", []):
                raise ValidationError("unit work requires explicitly authorized_test_kinds in operator authority")
        if self.decision is not None:
            previous = self.decision.data
            if previous["decision"] == "pending" and decision != "pending" and question_id != previous["question_id"]:
                raise ValidationError("resolving pending requires its matching answer")
            if self.execution is not None:
                if previous["decision"] == "required" and decision != "required" or not set(previous["test_kinds"]).issubset(kinds):
                    raise ValidationError("cannot withdraw tester or reduce test work")
        self.declare(data.get("decision_id"), record)
        self.decision = record

    def on_execution_started(self, record: Record) -> None:
        if self.execution is not None:
            raise ValidationError("execution baseline is immutable")
        self.analysis_prerequisite()
        decision = self.resolved_decision()
        data = record.data
        if data.get("decision_id") != decision.data["decision_id"]:
            raise ValidationError("execution requires latest testing decision")
        if any("execution" in question.data["blocking_for"] and identity not in self.answers for identity, question in self.questions.items()):
            raise ValidationError("unanswered execution question")
        self.current(data.get("baseline_snapshot"), "execution baseline_snapshot")
        enum(data.get("workspace_mode"), {"shared", "isolated"}, "workspace_mode")
        require_string(data.get("workspace_reason"), "workspace_reason")
        material = data.get("baseline_material")
        if not isinstance(material, dict):
            raise ValidationError("baseline_material must be an object")
        self.absolute_path(material.get("location"), "baseline material location")
        self.digest(material.get("manifest_digest"), "baseline material manifest_digest")
        self.declare(data.get("execution_id"), record)
        self.execution = record

    def scope_paths(self, value: object, label: str, workspace: Path, nonempty: bool = True) -> list[str]:
        paths = self.paths(value, label, nonempty)
        flow = self.path
        root = Path(self.frontmatter["repository.root"]).resolve(strict=False)
        relative_flow = flow_relative_path(root, flow)
        flow_artifacts = (workspace / ".agent-coop").resolve(strict=False)
        for prefix in paths:
            resolved = (workspace / prefix).resolve(strict=False)
            if not resolved.is_relative_to(workspace) or resolved.is_relative_to(flow_artifacts) or flow_artifacts.is_relative_to(resolved) or self.covered(relative_flow, prefix) or self.covered(".agent-coop", prefix) or prefix.startswith(".agent-coop/") or resolved == flow or resolved in flow.parents:
                raise ValidationError("scope escapes workspace or includes flow artifacts")
        return paths

    def on_role_assigned(self, record: Record) -> None:
        data = record.data
        execution = self.require_execution(data)
        role = enum(data.get("role"), {"worker", "tester"}, "assignment role")
        decision = self.resolved_decision()
        if role in self.assignments or role == "tester" and decision.data["decision"] != "required":
            raise ValidationError("role already assigned or tester not required")
        if data.get("baseline_snapshot") != execution.data["baseline_snapshot"] or data.get("decision_id") != decision.data["decision_id"]:
            raise ValidationError("assignment baseline/decision differs")
        workspace = self.absolute_path(data.get("workspace"), "workspace")
        scopes = self.scope_paths(data.get("write_scope"), "write_scope", workspace)
        self.scope_paths(data.get("baseline_read_scope"), "baseline_read_scope", workspace)
        strings(data.get("commands"), "assignment commands")
        self.refs(data.get("evidence_refs"), "assignment evidence_refs", nonempty=True)
        for sibling in self.assignments.values():
            other = Path(sibling.data["workspace"])
            if execution.data["workspace_mode"] == "isolated" and (workspace == other or workspace in other.parents or other in workspace.parents):
                raise ValidationError("isolated workspaces must be distinct and nonnested")
            for prefix in scopes:
                for existing in sibling.data["write_scope"]:
                    a, b = (workspace / prefix).resolve(strict=False), (other / existing).resolve(strict=False)
                    if self.covered(prefix, existing) or self.covered(existing, prefix) or a == b or a in b.parents or b in a.parents:
                        raise ValidationError("role write scopes overlap")
        self.declare(data.get("assignment_id"), record)
        self.assignments[role] = record

    def on_submission_recorded(self, record: Record) -> None:
        data = record.data
        execution = self.require_execution(data)
        role = enum(data.get("role"), {"worker", "tester"}, "submission role")
        assignment = self.assignments.get(role)
        if assignment is None or data.get("assignment_id") != assignment.data["assignment_id"] or data.get("baseline_snapshot") != execution.data["baseline_snapshot"]:
            raise ValidationError("submission assignment/baseline differs")
        self.digest(data.get("artifact_digest"), "artifact_digest")
        workspace = Path(assignment.data["workspace"])
        paths = self.scope_paths(data.get("changed_paths"), "changed_paths", workspace, False)
        scopes = self.scope_paths(assignment.data["write_scope"], "write_scope", workspace)
        own_targets = [(workspace / prefix).resolve(strict=False) for prefix in scopes]
        sibling_targets = [(Path(sibling.data["workspace"]) / prefix).resolve(strict=False) for sibling_role, sibling in self.assignments.items() if sibling_role != role for prefix in sibling.data["write_scope"]]
        for path in paths:
            resolved = (workspace / path).resolve(strict=False)
            if not any(self.covered(path, prefix) for prefix in scopes) or not any(resolved.is_relative_to(target) for target in own_targets):
                raise ValidationError("submission changed_paths exceed role scope")
            if any(resolved.is_relative_to(target) or target.is_relative_to(resolved) for target in sibling_targets):
                raise ValidationError("submission changed_paths overlap sibling scope")
        self.refs(data.get("evidence_refs"), "submission evidence_refs")
        stage = enum(data.get("stage"), {"initial", "repair"}, "submission stage")
        if stage == "initial":
            if role in self.submissions:
                raise ValidationError("exactly one initial submission per role")
        else:
            if role not in self.submissions or self.integration is None:
                raise ValidationError("repair requires own initial submission and integration")
            self.failure_gates()
            route = self.resolve(data.get("route_ref"), "repair route_ref", {"route.recorded"}, False)
            expected = ("implementation-fix", "worker") if role == "worker" else ("test-fix", "tester")
            if (route.data.get("route"), route.data.get("owner")) != expected or route.position <= max(self.submissions[role].position, self.integration.position):
                raise ValidationError("repair requires current role owner route")
            if route.data.get("judgment_id") is not None:
                judgment = self.resolve(route.data["judgment_id"], "repair judgment", {"judgment.recorded"}, True)
                if judgment.data["integration_id"] != self.integration.data["integration_id"]:
                    raise ValidationError("repair judgment integration is stale")
            else:
                review = self.resolve(route.data.get("review_id"), "repair review", {"review.recorded"}, True)
                if review.data["snapshot_id"] != self.integration.data["snapshot_id"] or review.position < self.integration.position:
                    raise ValidationError("repair review is stale")
            handoff = self.resolve(data.get("handoff_id"), "repair handoff_id", {"handoff.recorded"}, True)
            if handoff.data["recipient"] != role or handoff.data["execution_id"] != execution.data["execution_id"] or handoff.position <= route.position or not any(self.records[ref].event_id == route.event_id for ref in handoff.data["source_refs"]):
                raise ValidationError("repair requires sanitized handoff containing owner route")
        self.declare(data.get("submission_id"), record)
        self.submissions[role] = record

    def on_handoff_recorded(self, record: Record) -> None:
        data = record.data
        self.require_execution(data)
        recipient = enum(data.get("recipient"), {"worker", "tester"}, "handoff recipient")
        if recipient not in self.assignments:
            raise ValidationError("handoff recipient must be assigned")
        self.refs(data.get("source_refs"), "handoff source_refs", nonempty=True)
        require_string(data.get("summary"), "handoff summary")
        disclosures = self.refs(data.get("disclosure_refs"), "handoff disclosure_refs", {"disclosure.recorded"}, True)
        if any(self.records[ref].data["recipient"] != recipient or self.records[ref].data["execution_id"] != data["execution_id"] for ref in disclosures):
            raise ValidationError("handoff disclosures must match recipient/execution")
        self.declare(data.get("handoff_id"), record)

    def on_disclosure_recorded(self, record: Record) -> None:
        data = record.data
        self.require_execution(data)
        recipient = enum(data.get("recipient"), {"worker", "tester"}, "disclosure recipient")
        source = enum(data.get("source_role"), {"worker", "tester"}, "disclosure source_role")
        if recipient == source or recipient not in self.assignments or source not in self.assignments:
            raise ValidationError("disclosure requires distinct assigned roles")
        paths = self.paths(data.get("paths"), "disclosure paths")
        if any(not any(self.covered(path, scope) for scope in self.assignments[source].data["write_scope"]) for path in paths):
            raise ValidationError("disclosure paths exceed source scope")
        self.digest(data.get("content_digest"), "disclosure content_digest")
        require_string(data.get("reason"), "disclosure reason")
        self.declare(data.get("disclosure_id"), record)
        self.disclosures[data["disclosure_id"]] = record

    def on_integration_recorded(self, record: Record) -> None:
        data = record.data
        self.require_execution(data)
        self.failure_gates()
        decision = self.resolved_decision()
        roles = set(self.assignments)
        if "worker" not in roles or decision.data["decision"] == "required" and "tester" not in roles or set(self.submissions) != roles:
            raise ValidationError("integration requires submissions of all required assigned roles")
        if data.get("decision_id") != decision.data["decision_id"] or not isinstance(data.get("submissions"), dict) or set(data["submissions"]) != roles:
            raise ValidationError("integration decision/roles differ")
        if any(data["submissions"][role] != item.data["submission_id"] for role, item in self.submissions.items()):
            raise ValidationError("integration must select latest submissions")
        self.current(data.get("snapshot_id"), "integration snapshot_id")
        capture_record = self.latest_captures[data["snapshot_id"]]
        if capture_record.position < max(item.position for item in self.submissions.values()):
            raise ValidationError("integration requires full snapshot after submissions")
        self.refs(data.get("evidence_refs"), "integration evidence_refs")
        self.declare(data.get("integration_id"), record)
        self.integration = record

    def current_integration(self) -> Record:
        decision = self.resolved_decision()
        if self.integration is None:
            raise ValidationError("joint verification requires integration")
        data = self.integration.data
        self.require_execution(data)
        self.current(data["snapshot_id"], "integration snapshot")
        if data["decision_id"] != decision.data["decision_id"] or set(data["submissions"]) != set(self.assignments) or any(data["submissions"].get(role) != item.data["submission_id"] for role, item in self.submissions.items()):
            raise ValidationError("latest decision and submissions must be integrated")
        return self.integration

    def on_snapshot_captured(self, record: Record) -> None:
        previous = self.snapshots.get(record.data.get("snapshot_id"))
        same = record.data.get("snapshot_id") == self.latest_snapshot
        super().on_snapshot_captured(record)
        self.latest_captures[record.data["snapshot_id"]] = record
        if same and previous is not None:
            self.snapshots[self.latest_snapshot] = previous

    def fresh(self, record: Record, snapshot_id: str) -> None:
        if record.kind == "verification.recorded" and "before_snapshot_ref" in record.data:
            before = self.resolve(record.data["before_snapshot_ref"], "before_snapshot_ref", {"snapshot.captured"}, False)
            if record.data["snapshot_id"] != snapshot_id or before.position < self.snapshots[snapshot_id].position:
                raise ValidationError("selected verification is stale")
            return
        super().fresh(record, snapshot_id)

    def progress_key(self, record: Record) -> str:
        if record.kind == "verification.recorded":
            data = {key: value for key, value in record.data.items() if key not in {"evidence_refs", "output_path", "extensions", "integration_id", "started_at", "finished_at", "before_snapshot_ref", "after_snapshot_ref"}}
            record = Record(record.event_id, record.kind, data, record.at, record.position, record.entity)
        return super().progress_key(record)

    def on_verification_recorded(self, record: Record) -> None:
        if "evidence_refs" in record.data:
            self.refs(record.data["evidence_refs"], "verification evidence_refs")
        if "output_path" in record.data:
            require_string(record.data["output_path"], "verification output_path")
        if self.execution is None and self._event_actor == "analyst":
            Replay.on_verification_recorded(self, record)
            return
        data = record.data
        integration = self.current_integration()
        decision = self.resolved_decision()
        plan = {item["name"]: item["command"] for item in decision.data["checks"]}
        if data.get("check_name") not in plan or data.get("command") != plan[data["check_name"]]:
            raise ValidationError("verification check_name/command differs from latest plan")
        started = utc(data.get("started_at"), "verification started_at")
        finished = utc(data.get("finished_at"), "verification finished_at")
        before = self.resolve(data.get("before_snapshot_ref"), "before_snapshot_ref", {"snapshot.captured"}, False)
        after = self.resolve(data.get("after_snapshot_ref"), "after_snapshot_ref", {"snapshot.captured"}, False)
        if before.data["snapshot_id"] != integration.data["snapshot_id"] or after.data["snapshot_id"] != integration.data["snapshot_id"]:
            raise ValidationError("verification snapshot drift between captures")
        if not (integration.at <= before.at <= started <= finished <= after.at <= record.at) or before.position <= integration.position or after.position <= before.position or utc(data.get("performed_at"), "performed_at") != finished:
            raise ValidationError("invalid verification interval ordering")
        if any(item.kind == "snapshot.captured" and not item.entity and before.position < item.position < after.position and item.data["snapshot_id"] != integration.data["snapshot_id"] for item in self.records.values()):
            raise ValidationError("verification interval contains snapshot drift")
        boundary = integration.at
        for item in self.records.values():
            if item.entity:
                continue
            if item.kind in {"judgment.recorded", "route.recorded"} or item.kind == "verification.recorded" and item.data["exit_status"] != 0 or item.kind == "authority.recorded" and item.data.get("resolves_judgment_id") is not None or item.kind == "cause.recorded" and item.position > integration.position:
                boundary = max(boundary, item.at)
        if started < boundary:
            raise ValidationError("check start predates applicable failure-resolution evidence")
        super().on_verification_recorded(record)

    def successful_checks(self) -> list[Record]:
        integration = self.current_integration()
        self.failure_gates()
        decision = self.resolved_decision()
        boundary = max([integration.position, decision.position, *(item.position for item in self.checks if item.data["exit_status"] != 0)])
        selected = []
        for check in decision.data["checks"]:
            candidates = [item for item in self.checks if item.position > boundary and item.data.get("integration_id") == integration.data["integration_id"] and item.data.get("snapshot_id") == self.latest_snapshot and item.data.get("check_name") == check["name"] and item.data.get("command") == check["command"] and item.data["exit_status"] == 0]
            if not candidates:
                raise ValidationError("every current check requires fresh success after latest failure")
            self.fresh(candidates[-1], self.latest_snapshot)
            selected.append(candidates[-1])
        if not selected:
            raise ValidationError("joint verification requires current checks")
        return selected

    def joint_success(self) -> None:
        self.successful_checks()

    def on_review_recorded(self, record: Record) -> None:
        ids = self.refs(record.data.get("disclosure_ids"), "review disclosure_ids", {"disclosure.recorded"}, True)
        if set(ids) != set(self.disclosures):
            raise ValidationError("review must acknowledge all historical disclosure IDs")
        dispositions = record.data.get("issue_dispositions", {})
        if not isinstance(dispositions, dict):
            raise ValidationError("issue_dispositions must be an object")
        unresolved = set(self.refs(record.data.get("finding_ids"), "review finding_ids", {"issue.opened"}, True)) | set(self.refs(record.data.get("gap_ids"), "review gap_ids", {"issue.opened"}, True))
        if set(dispositions) | unresolved != set(self.issues):
            raise ValidationError("review must cover every historical issue with a disposition or unresolved finding/gap")
        super().on_review_recorded(record)
        for issue_id, (state, _) in self.issues.items():
            if state in {"fixed", "rejected"}:
                self.disposition(record, issue_id, state)

    def on_terminal_recorded(self, record: Record) -> None:
        if record.data.get("outcome") == "complete" and ("implementation" in self.requested or "review" in self.requested):
            checks = self.successful_checks()
            selected = set(record.data.get("verification_ids", []))
            if any(item.data["check_id"] not in selected for item in checks):
                raise ValidationError("terminal must select all current successful checks")
            if "review" in self.requested:
                review = self.resolve(record.data.get("review_id"), "terminal review_id", {"review.recorded"}, True)
                selected_checks = self.refs(record.data.get("verification_ids"), "terminal verification_ids", {"verification.recorded"}, True)
                boundary = max(self.resolved_decision().position, self.current_integration().position, *(self.records[check_id].position for check_id in selected_checks))
                if review.position <= boundary:
                    raise ValidationError("final review must follow current decision, integration and selected verification")
        super().on_terminal_recorded(record)

    def on_phase_recorded(self, record: Record) -> None:
        if record.data.get("phase") == "implementation":
            self.resolved_decision()
            if self.execution is None:
                raise ValidationError("implementation phase requires execution")
        super().on_phase_recorded(record)

    def on_budget_recorded(self, record: Record) -> None:
        data = record.data
        inherited = data.get("inherited")
        if self.budget is None:
            if "inherited" not in data:
                raise ValidationError("initial budget requires inherited")
            lineage = self.frontmatter.get("lineage.successor_of")
            if lineage is None:
                if inherited is not None:
                    raise ValidationError("budget inheritance requires lineage")
            else:
                if not isinstance(inherited, dict) or inherited.get("predecessor_flow") != lineage:
                    raise ValidationError("inherited budget must match lineage")
                require_string(inherited.get("evidence"), "inherited budget evidence")
                for key in ("spent_seconds", "reserved_seconds"):
                    value = inherited.get(key)
                    if type(value) not in {int, float} or not math.isfinite(value) or value < 0:
                        raise ValidationError("inherited budget amounts must be finite nonnegative numbers")
                if inherited["reserved_seconds"] > 0:
                    require_string(inherited.get("reserve_reason"), "reserve_reason")
                elif not isinstance(inherited.get("reserve_reason"), str):
                    raise ValidationError("reserve_reason must be a string")
                self.usage = inherited["spent_seconds"] + inherited["reserved_seconds"]
                self.inherited_budget = dict(inherited)
                if self.usage >= 5400:
                    self.pending.add(record.event_id)
        elif "inherited" in data and inherited != self.inherited_budget:
            raise ValidationError("inherited budget cannot change or reset")
        super().on_budget_recorded(record)

    def on_override_recorded(self, record: Record) -> None:
        data = record.data
        requirements = strings(data.get("requirement_ids"), "override requirement_ids", True)
        if not set(requirements).issubset(self.requirements):
            raise ValidationError("override references unknown original requirement")
        authority = self.resolve(data.get("authority_ref"), "override authority_ref", {"authority.recorded"}, False)
        require_string(authority.data.get("operator_decision"), "override operator_decision")
        question_id = authority.data.get("answers_question_id")
        if question_id is not None and "override" not in self.questions[question_id].data["blocking_for"]:
            raise ValidationError("override answer must concern override")
        for key in ("scope", "replacement", "reason"):
            require_string(data.get(key), "override " + key)
        self.declare(data.get("override_id"), record)

    def finish(self) -> dict:
        result = super().finish()
        return {**result, "protocol_version": self.frontmatter["protocol_version"],
                "testing_decision": None if self.decision is None else self.decision.data["decision"],
                "assigned_roles": list(self.assignments), "disclosures": list(self.disclosures)}


def validate_flow(path: Path, repo: Path | None = None) -> dict:
    text = path.read_text(encoding="utf-8")
    frontmatter = parse_frontmatter(text)
    if frontmatter["schema_version"] == "6":
        return v6_module().validate(path, repo)
    if frontmatter["protocol"] != "coop" or frontmatter["artifact"] != "flow" or frontmatter["schema_version"] not in {"3", "4", "5"} or frontmatter["mode"] not in MODES:
        raise ValidationError("invalid v3 flow identity/schema/mode")
    if frontmatter["schema_version"] == "5" and re.fullmatch(r"5\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", frontmatter.get("protocol_version", "")) is None:
        raise ValidationError("invalid v5 protocol_version")
    events = parse_events(text, frontmatter["schema_version"])
    replay = {"3": Replay, "4": ReplayV4, "5": ReplayV5}[frontmatter["schema_version"]]
    state = replay(frontmatter, path)
    for position, event in enumerate(events):
        state.apply(event, position)
    result = state.finish()
    if repo is not None:
        repo = Path(run_git(repo.resolve(), ["rev-parse", "--show-toplevel"]).decode().strip()).resolve()
        if repo != Path(frontmatter["repository.root"]).resolve(strict=False):
            raise ValidationError("repository.root differs from actual repository root")
        current = snapshot(repo, path.resolve(strict=False))
        if state.latest_snapshot is None or current != state.snapshots[state.latest_snapshot].data:
            raise ValidationError("flow snapshot is stale")
    return {"ok": True, "flow_id": frontmatter["flow_id"], "events": len(events), "validation_mode": "live" if repo is not None else "structural", "live_freshness": repo is not None, **result}


def v6_module():
    if __package__:
        from . import v6
    else:
        sys.modules.setdefault("flow_quality", sys.modules[__name__])
        import v6
    return v6


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    snapshot_parser = subparsers.add_parser("snapshot")
    snapshot_parser.add_argument("--repo", required=True, type=Path)
    snapshot_parser.add_argument("--flow", required=True, type=Path)
    validate_parser = subparsers.add_parser("validate")
    validate_parser.add_argument("flow", type=Path)
    validate_parser.add_argument("--repo", type=Path)
    append_parser = subparsers.add_parser("append")
    append_parser.add_argument("flow", type=Path)
    append_parser.add_argument("--event-file", required=True, type=Path)
    append_parser.add_argument("--repo", type=Path)
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("flow", type=Path)
    run_parser.add_argument("--check", required=True)
    run_parser.add_argument("--repo", required=True, type=Path)
    run_parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "snapshot":
            repo = Path(os.path.abspath(args.repo)).resolve()
            flow = Path(os.path.abspath(args.flow)).resolve(strict=False)
            if not repo.is_dir():
                raise SnapshotError("repository is not a directory")
            repo = Path(run_git(repo, ["rev-parse", "--show-toplevel"]).decode().strip()).resolve()
            result = {"ok": True, "snapshot": snapshot(repo, flow)}
        elif args.command == "append":
            result = v6_module().append(args.flow, args.event_file, args.repo)
        elif args.command == "run":
            result = v6_module().run(args.flow, args.check, args.repo, args.output)
        else:
            repo = Path(os.path.abspath(args.repo)).resolve() if args.repo else None
            result = validate_flow(args.flow, repo)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, separators=(",", ":")))
        return 0 if result.get("ok", False) else 1
    except (SnapshotError, ValidationError, OSError, UnicodeError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=True, sort_keys=True, separators=(",", ":")))
        return 1


if __name__ == "__main__":
    sys.exit(main())
