from __future__ import annotations

import fcntl
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4

try:
    from . import flow_quality as core
except ImportError:
    import flow_quality as core

ValidationError = core.ValidationError
ROLES = {"worker", "tester"}
KINDS = {"lint", "full-suite", "targeted", "build", "vet", "generation", "benchmark", "lightweight"}
START = "<!-- coop-events:v6 -->"
END = "<!-- /coop-events:v6 -->"
CONTROL = ".agent-coop/.v6-runtime"
FIELDS = {
    "flow.created": "task_id flow_id schema_version protocol_version mode inherited",
    "authority.recorded": "authority_id scope original_requirements operator_decision authorized_test_kinds budget_extension_seconds extra_launches",
    "snapshot.captured": "snapshot_id head index entries excluded_flow",
    "plan.recorded": "plan_id authority_ref baseline_snapshot baseline_material objective required_roles role_reason testing_decision test_kinds scenarios checks lint_not_applicable_reason question answer_ref",
    "role.assigned": "assignment_id role plan_id baseline_snapshot workspace workspace_reason write_scope baseline_read_scope commands",
    "submission.recorded": "submission_id assignment_id role baseline_snapshot artifact_digest changed_paths stage route_ref handoff_ref",
    "integration.recorded": "integration_id snapshot_id submissions",
    "disclosure.recorded": "disclosure_id recipient source_role paths content_digest reason",
    "handoff.recorded": "handoff_id recipient source_refs summary disclosure_refs",
    "command.started": "run_id check_id plan_id snapshot_id argv cwd kind started_at output_path retry",
    "command.finished": "run_id status exit_status finished_at after_snapshot_ref output_path evidence_refs",
    "issue.recorded": "issue_id category summary scenario_ids paths source_refs ambiguous",
    "judgment.recorded": "judgment_id issue_id run_id classification reason evidence_refs",
    "route.recorded": "route_id issue_id owner judgment_ref hypothesis expected_result reason",
    "coverage.recorded": "coverage_id snapshot_id rows limitations",
    "review.recorded": "review_id snapshot_id coverage_ref verdict issue_dispositions disclosure_refs limitations",
    "activity.started": "activity_id kind started_at reason",
    "activity.finished": "activity_id finished_at outcome",
    "supervisor.recorded": "summary problems",
    "metadata.corrected": "target_event_id patch reason",
    "state.changed": "status reason authority_ref",
    "terminal.recorded": "status snapshot_id review_ref coverage_ref limitations",
}
ENTITY = {
    "authority.recorded": "authority_id", "snapshot.captured": "snapshot_id", "plan.recorded": "plan_id",
    "role.assigned": "assignment_id", "submission.recorded": "submission_id", "integration.recorded": "integration_id",
    "disclosure.recorded": "disclosure_id", "handoff.recorded": "handoff_id", "command.started": "run_id",
    "issue.recorded": "issue_id", "judgment.recorded": "judgment_id", "route.recorded": "route_id",
    "coverage.recorded": "coverage_id", "review.recorded": "review_id", "activity.started": "activity_id",
}


def fail(message):
    raise ValidationError(message)


def fields(value, names, label):
    if not isinstance(value, dict) or set(value) != set(names.split()):
        fail(label + " fields are invalid")
    return value


def text(value, label="value"):
    return core.require_string(value, label)


def nullable_text(value, label):
    if value is not None:
        text(value, label)


def digest(value):
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        fail("invalid SHA256 digest")


def number(value, label):
    if type(value) not in {int, float} or not math.isfinite(value) or value < 0:
        fail(label + " must be a nonnegative finite number")
    return value


def safe_path(value):
    text(value, "path")
    if Path(value).is_absolute() or "\\" in value or any(p in {"", ".", "..", ".git"} for p in value.split("/")):
        fail("path must be a safe repository-relative prefix")
    return value


def paths(value):
    result = core.strings(value, "paths")
    for item in result:
        safe_path(item)
    return result


def under(path, prefix):
    return path == prefix or path.startswith(prefix + "/")


def absolute(value):
    text(value, "absolute path")
    path = Path(value)
    if not path.is_absolute() or os.fspath(path.resolve(strict=False)) != value:
        fail("path must be absolute and canonical")
    return path


def argv(value):
    result = core.require_list(value, "argv")
    if not result:
        fail("argv is empty")
    for item in result:
        if not isinstance(item, str) or "\x00" in item:
            fail("invalid argv argument")
    text(result[0], "executable")
    return result


def changed(before, after):
    left = {e["path"]: e for e in before["entries"]}
    right = {e["path"]: e for e in after["entries"]}
    result = sorted(p for p in left.keys() | right.keys() if left.get(p) != right.get(p))
    if before["head"] != after["head"] and not result:
        return ["*"]
    return result


class ReplayV6:
    def __init__(self, frontmatter, path):
        self.frontmatter = frontmatter
        self.path = Path(path).resolve(strict=False)
        self.repo = Path(frontmatter["repository.root"])
        absolute(os.fspath(self.repo))
        self.events = {}
        self.entities = {kind: {} for kind in ENTITY}
        self.snapshots = self.entities["snapshot.captured"]
        self.latest_snapshot = None
        self.created = None
        self.plan = None
        self.baseline = None
        self.material = None
        self.assignments = {}
        self.submissions = {}
        self.integration = None
        self.checks = {}
        self.requirements = {}
        self.finishes = {}
        self.launches = {"lint": 0, "full-suite": 0}
        self.allowances = {"lint": 1, "full-suite": 1}
        self.extension = 0
        self.activity = None
        self.spent = 0
        self.last_at = None
        self.status = "running"
        self.terminal = False
        self.overlays = {}
        self.review_obligations = {}

    def ref(self, kind, value):
        text(value, kind + " reference")
        try:
            return self.entities[kind][value]
        except KeyError:
            fail("unknown " + kind + " reference: " + value)

    def event_refs(self, values):
        for value in core.strings(values, "event refs"):
            if value not in self.events:
                fail("unknown prior event reference: " + value)

    def snapshot_ref(self, value):
        return self.ref("snapshot.captured", value)

    def budget(self, at):
        return self.spent + ((at - self.activity["start"]).total_seconds() if self.activity else 0)

    def admission(self, at):
        if self.budget(at) >= 7200 + self.extension:
            fail("repair/diagnostic budget exhausted")

    def apply(self, event, position=0):
        def finite(value):
            if isinstance(value, float) and not math.isfinite(value):
                fail("nonfinite JSON value")
            if isinstance(value, dict):
                for item in value.values():
                    finite(item)
            elif isinstance(value, list):
                for item in value:
                    finite(item)
        finite(event)
        required = {"id", "type", "at", "actor", "flow_id", "refs", "data"}
        if not isinstance(event, dict) or not required <= event.keys() or event.keys() - required - {"note", "display_refs", "extensions"}:
            fail("invalid event envelope fields")
        event_id = text(event["id"], "event id")
        if event_id in self.events:
            fail("duplicate event ID")
        kind = core.enum(event["type"], set(FIELDS), "event type")
        if event["flow_id"] != self.frontmatter["flow_id"]:
            fail("event flow_id mismatch")
        at = core.utc(event["at"], "event.at")
        if self.last_at is not None and at < self.last_at:
            fail("backward event timestamp")
        self.event_refs(event["refs"])
        if "note" in event:
            text(event["note"], "note")
        if "display_refs" in event:
            core.strings(event["display_refs"], "display_refs")
        if "extensions" in event and not isinstance(event["extensions"], dict):
            fail("extensions must be an object")
        data = fields(event["data"], FIELDS[kind], kind)
        actor = {"authority.recorded": "operator", "review.recorded": "reviewer", "judgment.recorded": "judge", "supervisor.recorded": "supervisor"}.get(kind, data.get("role") if kind == "submission.recorded" else "conductor")
        if event["actor"] != actor:
            fail("invalid actor for " + kind)
        if self.created is None and kind != "flow.created":
            fail("flow.created must be first")
        if self.terminal and kind not in {"metadata.corrected", "supervisor.recorded"}:
            fail("completed flow is immutable except presentation/feedback")
        entity_key = ENTITY.get(kind)
        entity_id = text(data[entity_key], entity_key) if entity_key else None
        if entity_id in self.entities.get(kind, {}):
            if kind != "snapshot.captured" or self.snapshots[entity_id] != data:
                fail("duplicate typed entity ID")
        self.validate(kind, data, at, event_id)
        if entity_key:
            self.entities[kind][entity_id] = data
        self.events[event_id] = event
        self.last_at = at

    def validate(self, kind, d, at, event_id):
        if kind == "flow.created":
            if self.created is not None:
                fail("duplicate flow.created")
            text(d["task_id"], "task_id")
            if d["flow_id"] != self.frontmatter["flow_id"] or type(d["schema_version"]) is not int or d["schema_version"] != 6 or d["protocol_version"] != self.frontmatter["protocol_version"] or d["mode"] != self.frontmatter["mode"] or d["inherited"] is not None:
                fail("invalid v6 identity or unsupported legacy adoption")
            self.created = d
        elif kind == "authority.recorded":
            text(d["scope"], "scope")
            text(d["operator_decision"], "operator decision")
            if not isinstance(d["original_requirements"], dict):
                fail("original requirements must be an ID->text map")
            for key, value in d["original_requirements"].items():
                text(key, "requirement ID")
                text(value, "requirement text")
                for authority in self.entities[kind].values():
                    if key in authority["original_requirements"] and authority["original_requirements"][key] != value:
                        fail("original requirement text cannot change")
            self.requirements.update(d["original_requirements"])
            core.strings(d["authorized_test_kinds"], "authorized test kinds")
            self.extension += number(d["budget_extension_seconds"], "budget extension")
            fields(d["extra_launches"], "lint full-suite", "extra launches")
            for key, value in d["extra_launches"].items():
                self.allowances[key] += core.integer(value, "extra launches")
        elif kind == "snapshot.captured":
            core.validate_snapshot_data(d)
            fields(d["head"], "commit tree", "snapshot head")
            fields(d["index"], "digest", "snapshot index")
            for entry in d["entries"]:
                safe_path(entry["path"])
            if Path(d["excluded_flow"]) != self.path:
                fail("snapshot excludes another flow")
            self.latest_snapshot = d["snapshot_id"]
        elif kind == "plan.recorded":
            self.validate_plan(d)
        elif kind == "role.assigned":
            self.validate_assignment(d, at)
            self.integration = None
        elif kind == "submission.recorded":
            self.validate_submission(d, at, event_id)
            self.integration = None
        elif kind == "integration.recorded":
            self.validate_integration(d)
            self.integration = d
        elif kind == "disclosure.recorded":
            core.enum(d["recipient"], ROLES, "disclosure recipient")
            core.enum(d["source_role"], ROLES - {d["recipient"]}, "source role")
            paths(d["paths"])
            digest(d["content_digest"])
            text(d["reason"], "reason")
            assignment = self.assignments.get(d["source_role"])
            if assignment is None or not all(any(under(p, s) for s in assignment["write_scope"]) for p in d["paths"]):
                fail("disclosure paths outside source scope")
        elif kind == "handoff.recorded":
            core.enum(d["recipient"], ROLES, "handoff recipient")
            self.event_refs(d["source_refs"])
            text(d["summary"], "summary")
            if any(self.events[ref]["type"] == "route.recorded" and self.events[ref]["data"]["owner"] == d["recipient"] for ref in d["source_refs"]):
                self.admission(at)
                self.integration = None
            for ref in core.strings(d["disclosure_refs"], "disclosure refs"):
                if self.ref("disclosure.recorded", ref)["recipient"] != d["recipient"]:
                    fail("handoff disclosure recipient mismatch")
        elif kind == "command.started":
            self.validate_start(d, at)
        elif kind == "command.finished":
            self.validate_finish(d, at)
        elif kind == "issue.recorded":
            core.enum(d["category"], {"product", "verification", "environment", "administrative"}, "issue category")
            text(d["summary"], "summary")
            self.scenario_refs(d["scenario_ids"])
            paths(d["paths"])
            self.event_refs(d["source_refs"])
            if type(d["ambiguous"]) is not bool:
                fail("ambiguous must be boolean")
        elif kind == "judgment.recorded":
            self.ref("issue.recorded", d["issue_id"])
            run = self.ref("command.started", d["run_id"])
            finish = self.finishes.get(d["run_id"])
            if finish is None or finish["status"] not in {"failed", "unknown"}:
                fail("judgment requires an actual failed or unknown command")
            core.enum(d["classification"], {"implementation", "test", "both", "environment", "insufficient-evidence"}, "classification")
            text(d["reason"], "reason")
            self.event_refs(d["evidence_refs"])
            issue = self.ref("issue.recorded", d["issue_id"])
            run_events = {key for key, ev in self.events.items() if ev["type"] in {"command.started", "command.finished"} and ev["data"]["run_id"] == run["run_id"]}
            if not run_events.intersection(issue["source_refs"] + d["evidence_refs"]):
                fail("judgment must link actual command evidence")
        elif kind == "route.recorded":
            self.validate_route(d)
        elif kind == "coverage.recorded":
            self.validate_coverage(d)
        elif kind == "review.recorded":
            self.validate_review(d)
            self.review_obligations[d["review_id"]] = self.obligations()
        elif kind == "activity.started":
            self.admission(at)
            if self.activity:
                fail("repair/diagnostic intervals cannot overlap")
            core.enum(d["kind"], {"repair", "diagnostic"}, "activity kind")
            start = core.utc(d["started_at"], "started_at")
            if start != at:
                fail("activity start must match event time")
            text(d["reason"], "reason")
            self.activity = {"activity_id": d["activity_id"], "start": start}
        elif kind == "activity.finished":
            if not self.activity or self.activity["activity_id"] != d["activity_id"]:
                fail("activity finish has no matching open interval")
            finish = core.utc(d["finished_at"], "finished_at")
            if finish != at or finish < self.activity["start"]:
                fail("invalid activity finish time")
            text(d["outcome"], "outcome")
            self.spent += (finish - self.activity["start"]).total_seconds()
            self.activity = None
        elif kind == "supervisor.recorded":
            text(d["summary"], "summary")
            keys = set()
            for problem in core.require_list(d["problems"], "problems"):
                fields(problem, "key state evidence_refs memory_status receipt error", "supervisor problem")
                text(problem["key"], "problem key")
                if problem["key"] in keys:
                    fail("duplicate supervisor problem key")
                keys.add(problem["key"])
                text(problem["state"], "problem state")
                self.event_refs(problem["evidence_refs"])
                core.enum(problem["memory_status"], {"recorded", "pending"}, "memory status")
                nullable_text(problem["receipt"], "receipt")
                nullable_text(problem["error"], "error")
                if problem["memory_status"] == "recorded" and (problem["receipt"] is None or problem["error"] is not None):
                    fail("recorded Memory problem needs actual receipt and no error")
                if problem["memory_status"] == "pending" and problem["receipt"] is not None:
                    fail("pending Memory problem cannot claim receipt")
        elif kind == "metadata.corrected":
            target = text(d["target_event_id"], "target event")
            if target not in self.events:
                fail("metadata target is not a prior event")
            patch = d["patch"]
            if not isinstance(patch, dict) or not patch or patch.keys() - {"note", "display_refs"}:
                fail("metadata patch only permits note/display_refs")
            if "note" in patch:
                text(patch["note"], "note")
            if "display_refs" in patch:
                core.strings(patch["display_refs"], "display_refs")
            text(d["reason"], "reason")
            self.overlays.setdefault(target, {}).update(patch)
        elif kind == "state.changed":
            core.enum(d["status"], {"running", "paused"}, "state")
            text(d["reason"], "reason")
            if d["authority_ref"] is not None:
                self.ref("authority.recorded", d["authority_ref"])
            self.status = d["status"]
        elif kind == "terminal.recorded":
            self.validate_terminal(d)

    def validate_plan(self, d):
        authority = self.ref("authority.recorded", d["authority_ref"])
        self.snapshot_ref(d["baseline_snapshot"])
        fields(d["baseline_material"], "path manifest_sha256", "baseline material")
        absolute(d["baseline_material"]["path"])
        digest(d["baseline_material"]["manifest_sha256"])
        if self.baseline is not None and (self.baseline != d["baseline_snapshot"] or self.material != d["baseline_material"]):
            fail("original baseline custody cannot change")
        text(d["objective"], "objective")
        text(d["role_reason"], "role reason")
        roles = core.strings(d["required_roles"], "required roles", True)
        if set(roles) - ROLES:
            fail("invalid implementation role")
        decision = core.enum(d["testing_decision"], {"required", "none", "pending"}, "testing decision")
        if decision == "required" and "tester" not in roles or decision == "none" and roles != ["worker"]:
            fail("testing decision and roles disagree")
        core.strings(d["test_kinds"], "test kinds")
        if "unit" in d["test_kinds"] and "unit" not in authority["authorized_test_kinds"]:
            fail("unit work needs actual operator authority")
        nullable_text(d["question"], "question")
        if decision == "pending" and d["question"] is None:
            fail("pending testing requires a concrete question")
        if d["answer_ref"] is not None:
            self.ref("authority.recorded", d["answer_ref"])
        if self.plan and self.plan["testing_decision"] == "pending" and decision != "pending":
            if d["answer_ref"] is None:
                fail("pending decision needs actual authority answer")
            prior_plan_position = next(i for i, ev in enumerate(self.events.values()) if ev["type"] == "plan.recorded" and ev["data"] is self.plan)
            answer_position = next(i for i, ev in enumerate(self.events.values()) if ev["type"] == "authority.recorded" and ev["data"]["authority_id"] == d["answer_ref"])
            if answer_position <= prior_plan_position:
                fail("pending decision answer must follow the question")
        if self.plan and not set(self.plan["required_roles"]) <= set(roles):
            fail("cannot withdraw assigned role work")
        scenarios = core.require_list(d["scenarios"], "scenarios")
        scenario_ids = set()
        represented = set()
        for scenario in scenarios:
            fields(scenario, "id requirement_ids consumers paths verification", "scenario")
            sid = text(scenario["id"], "scenario id")
            if sid in scenario_ids:
                fail("duplicate scenario ID")
            scenario_ids.add(sid)
            requirements = core.strings(scenario["requirement_ids"], "requirements", True)
            if set(requirements) - self.requirements.keys():
                fail("scenario references unknown requirement")
            represented.update(requirements)
            core.strings(scenario["consumers"], "consumers", True)
            paths(scenario["paths"])
            core.enum(scenario["verification"], {"test", "review"}, "scenario verification")
        if not self.requirements or represented != self.requirements.keys():
            fail("all original requirements must be represented")
        check_ids = set()
        lint = False
        for check in core.require_list(d["checks"], "checks"):
            fields(check, "id kind argv cwd scenario_ids required preflight", "check")
            cid = text(check["id"], "check ID")
            if cid in check_ids:
                fail("duplicate check ID")
            check_ids.add(cid)
            core.enum(check["kind"], KINDS, "check kind")
            argv(check["argv"])
            cwd = absolute(check["cwd"])
            if not cwd.is_relative_to(self.repo):
                fail("check cwd outside repository")
            if set(core.strings(check["scenario_ids"], "check scenarios")) - scenario_ids:
                fail("check references unknown scenario")
            if type(check["required"]) is not bool:
                fail("required must be boolean")
            text(check["preflight"], "check preflight")
            if cid in self.checks and self.checks[cid] != check:
                fail("existing check definition is immutable")
            if any(old["argv"] == check["argv"] and old["cwd"] == check["cwd"] and old["kind"] != check["kind"] for old in self.checks.values()):
                fail("command aliases cannot change check kind")
            self.checks[cid] = check
            lint |= check["kind"] == "lint"
        nullable_text(d["lint_not_applicable_reason"], "lint N/A reason")
        if not lint and d["lint_not_applicable_reason"] is None:
            fail("missing lint requires an applicability reason")
        if self.plan:
            if not {c["id"] for c in self.plan["checks"] if c["required"]} <= check_ids:
                fail("cannot remove required checks")
            old = {s["id"]: s for s in self.plan["scenarios"]}
            new = {s["id"]: s for s in scenarios}
            if any(new.get(key) != value for key, value in old.items()):
                fail("existing scenario mappings cannot be removed or relabeled")
        self.plan = d
        self.baseline = d["baseline_snapshot"]
        self.material = d["baseline_material"]

    def executable_plan(self, plan_id):
        plan = self.ref("plan.recorded", plan_id)
        if plan is not self.plan or plan["testing_decision"] == "pending":
            fail("execution requires current nonpending plan")
        return plan

    def current_plan(self):
        if self.plan is None:
            fail("current executable plan is missing")
        plan = self.executable_plan(self.plan["plan_id"])
        represented = {ref for scenario in plan["scenarios"] for ref in scenario["requirement_ids"]}
        if represented != self.requirements.keys():
            fail("current plan omits original requirements")
        return plan

    def obligations(self):
        plan = self.current_plan()
        scenarios = [{**scenario, "requirement_ids": sorted(scenario["requirement_ids"]), "consumers": sorted(scenario["consumers"]), "paths": sorted(scenario["paths"])} for scenario in plan["scenarios"]]
        checks = [{**check, "scenario_ids": sorted(check["scenario_ids"])} for check in plan["checks"]]
        payload = {"requirements": self.requirements, "objective": plan["objective"], "required_roles": sorted(plan["required_roles"]), "testing_decision": plan["testing_decision"], "test_kinds": sorted(plan["test_kinds"]), "scenarios": sorted(scenarios, key=lambda scenario: scenario["id"]), "checks": sorted(checks, key=lambda check: check["id"])}
        return core.sha256(core.canonical(payload))

    def validate_integration(self, d):
        plan = self.current_plan()
        self.snapshot_ref(d["snapshot_id"])
        submissions = d["submissions"]
        if not isinstance(submissions, dict):
            fail("integration submissions must be a role-to-submission object")
        for role, submission in submissions.items():
            core.enum(role, ROLES, "integration role")
            text(submission, "integration submission ID")
        if set(submissions) != set(plan["required_roles"]):
            fail("integration must contain exactly selected roles")
        for role, submission in submissions.items():
            if self.submissions.get(role) != submission:
                fail("integration does not select latest submission")
            selected = self.ref("submission.recorded", submission)
            if role not in self.assignments or selected["assignment_id"] != self.assignments[role]["assignment_id"]:
                fail("integration requires submission from current owner assignment")

    def current_integration(self, snapshot_id):
        if self.integration is None or self.integration["snapshot_id"] != snapshot_id:
            fail("current integrated snapshot is required")
        self.validate_integration(self.integration)
        if self.integration["submissions"] != self.submissions:
            fail("integration does not select current submissions")

    def validate_assignment(self, d, at):
        plan = self.executable_plan(d["plan_id"])
        role = core.enum(d["role"], ROLES, "assigned role")
        if role not in plan["required_roles"] or d["baseline_snapshot"] != self.baseline:
            fail("assignment role/baseline mismatch")
        workspace = absolute(d["workspace"])
        nullable_text(d["workspace_reason"], "workspace reason")
        if workspace != self.repo and d["workspace_reason"] is None:
            fail("isolated workspace needs a concrete reason")
        scope = paths(d["write_scope"])
        if not scope:
            fail("empty write scope")
        flow_relative = self.path.relative_to(self.repo).as_posix()
        for p in scope:
            if under(flow_relative, p) or under(p, flow_relative) or under(CONTROL, p) or under(p, CONTROL):
                fail("writer scope includes flow/control paths")
            prefix_path = self.repo / p
            if not prefix_path.resolve(strict=False).is_relative_to(self.repo):
                fail("write scope escapes repository through symlink")
            for other_role, other in self.assignments.items():
                if other_role != role and any(under(p, q) or under(q, p) for q in other["write_scope"]):
                    fail("cross-role write scopes overlap")
        paths(d["baseline_read_scope"])
        for command in core.require_list(d["commands"], "commands"):
            argv(command)
        self.admission(at)
        self.assignments[role] = d

    def validate_submission(self, d, at, event_id):
        assignment = self.ref("role.assigned", d["assignment_id"])
        role = core.enum(d["role"], ROLES, "submission role")
        if assignment is not self.assignments.get(role) or assignment["role"] != role or d["baseline_snapshot"] != self.baseline:
            fail("submission assignment/baseline mismatch")
        if self.plan["testing_decision"] == "pending":
            fail("pending testing blocks submission")
        digest(d["artifact_digest"])
        for p in paths(d["changed_paths"]):
            if not any(under(p, scope) for scope in assignment["write_scope"]):
                fail("submission path outside owner scope")
        stage = core.enum(d["stage"], {"initial", "repair"}, "submission stage")
        if stage == "initial":
            if role in self.submissions or d["route_ref"] is not None or d["handoff_ref"] is not None:
                fail("one initial submission per role; no repair references")
        else:
            self.admission(at)
            if role not in self.submissions:
                fail("repair needs initial submission")
            route = self.ref("route.recorded", d["route_ref"])
            handoff = self.ref("handoff.recorded", d["handoff_ref"])
            if route["owner"] != role or handoff["recipient"] != role:
                fail("repair route/handoff owner mismatch")
            route_event = next(key for key, ev in self.events.items() if ev["type"] == "route.recorded" and ev["data"] is route)
            handoff_event = next(key for key, ev in self.events.items() if ev["type"] == "handoff.recorded" and ev["data"] is handoff)
            if list(self.events).index(handoff_event) <= list(self.events).index(route_event) or route_event not in handoff["source_refs"]:
                fail("repair needs later sanitized handoff linked to route")
        self.submissions[role] = d["submission_id"]

    def scenario_refs(self, values):
        known = {s["id"] for s in self.plan["scenarios"]} if self.plan else set()
        if set(core.strings(values, "scenario IDs")) - known:
            fail("unknown scenario reference")

    def validate_start(self, d, at):
        plan = self.executable_plan(d["plan_id"])
        if self.status != "running":
            fail("task must be running for checks; resume paused task explicitly")
        self.admission(at)
        self.current_integration(d["snapshot_id"])
        self.snapshot_ref(d["snapshot_id"])
        if d["snapshot_id"] != self.latest_snapshot:
            fail("command start snapshot is stale")
        if d["check_id"] not in {c["id"] for c in plan["checks"]}:
            fail("check is not in current plan")
        check = self.checks[d["check_id"]]
        if any(d[key] != check[key] for key in ("argv", "cwd", "kind")):
            fail("command differs from registered literal argv/cwd/kind")
        if core.utc(d["started_at"], "started_at") != at:
            fail("command start time mismatch")
        output = absolute(d["output_path"])
        if output.is_relative_to(self.repo):
            fail("command output must be outside measured repository")
        open_runs = [run for rid, run in self.entities["command.started"].items() if rid not in self.finishes]
        if check["kind"] != "lightweight" and any(run["kind"] != "lightweight" for run in open_runs):
            fail("heavy commands cannot overlap")
        previous = [(rid, run) for rid, run in self.entities["command.started"].items() if run["argv"] == d["argv"] and run["cwd"] == d["cwd"]]
        if d["retry"] is not None:
            retry = fields(d["retry"], "previous_run_id changed_condition_refs hypothesis expected_result", "retry")
            old = self.ref("command.started", retry["previous_run_id"])
            if old["argv"] != d["argv"] or old["cwd"] != d["cwd"] or old["run_id"] not in self.finishes:
                fail("retry must reference a finished identical command")
            self.event_refs(retry["changed_condition_refs"])
            old_position = next(i for i, ev in enumerate(self.events.values()) if ev["type"] == "command.started" and ev["data"] is old)
            current_scenarios = [s for s in self.plan["scenarios"] if s["id"] in check["scenario_ids"]]
            delta = changed(self.snapshot_ref(old["snapshot_id"]), self.snapshot_ref(d["snapshot_id"]))
            relevant_changes = any(p == "*" or any(under(p, prefix) or under(prefix, p) for scenario in current_scenarios for prefix in scenario["paths"]) for p in delta)
            relevant_route = any(i > old_position and ev["type"] == "route.recorded" and ev["id"] in retry["changed_condition_refs"] and set(self.ref("issue.recorded", ev["data"]["issue_id"])["scenario_ids"]) & set(check["scenario_ids"]) and ev["data"]["hypothesis"] == retry["hypothesis"] for i, ev in enumerate(self.events.values()))
            if retry["changed_condition_refs"] and not relevant_changes and not relevant_route:
                fail("retry changed conditions are unrelated to declared scenarios")
            nullable_text(retry["hypothesis"], "retry hypothesis")
            text(retry["expected_result"], "expected result")
            if not retry["changed_condition_refs"] and retry["hypothesis"] is None:
                fail("retry needs changed relevant conditions or falsifiable hypothesis")
        elif previous and check["kind"] == "targeted":
            fail("targeted retry requires explicit evidence/hypothesis")
        if check["kind"] in self.launches:
            if self.launches[check["kind"]] >= self.allowances[check["kind"]]:
                fail(check["kind"] + " launch allowance exhausted")
            self.launches[check["kind"]] += 1

    def validate_finish(self, d, at):
        run = self.ref("command.started", d["run_id"])
        if d["run_id"] in self.finishes:
            fail("command already finished")
        status = core.enum(d["status"], {"passed", "failed", "unknown"}, "command status")
        exit_status = d["exit_status"]
        if exit_status is not None and type(exit_status) is not int:
            fail("exit status must be integer or null")
        finish = core.utc(d["finished_at"], "finished_at")
        if finish != at or finish < core.utc(run["started_at"], "started_at"):
            fail("invalid command finish time")
        after = self.snapshot_ref(d["after_snapshot_ref"])
        before = self.snapshot_ref(run["snapshot_id"])
        if d["output_path"] != run["output_path"]:
            fail("command output path changed")
        self.event_refs(d["evidence_refs"])
        if status == "passed" and (exit_status != 0 or changed(before, after)):
            fail("passed requires exit0 and unchanged artifacts")
        if status == "failed" and (exit_status is None or exit_status == 0):
            fail("failed requires a nonzero integer exit")
        if status == "unknown" and exit_status is not None and (exit_status != 0 or not changed(before, after)):
            fail("unknown exit must be null except real exit0 with drift")
        self.finishes[d["run_id"]] = d

    def validate_route(self, d):
        issue = self.ref("issue.recorded", d["issue_id"])
        owner = core.enum(d["owner"], ROLES | {"evidence", "operator"}, "route owner")
        for key in ("hypothesis", "expected_result", "reason"):
            text(d[key], key)
        judgment = self.ref("judgment.recorded", d["judgment_ref"]) if d["judgment_ref"] is not None else None
        if judgment is not None and judgment["issue_id"] != issue["issue_id"]:
            fail("judgment concerns another issue")
        if issue["ambiguous"] and owner in ROLES and judgment is None:
            fail("ambiguous failure requires judge before repair")
        if judgment:
            allowed = {"implementation": {"worker"}, "test": {"tester"}, "both": ROLES, "environment": {"evidence", "operator"}, "insufficient-evidence": {"evidence", "operator"}}
            if owner not in allowed[judgment["classification"]]:
                fail("route owner conflicts with judgment")

    def successful(self, run_id):
        self.ref("command.started", run_id)
        return run_id in self.finishes and self.finishes[run_id]["status"] == "passed"

    def validate_coverage(self, d):
        plan = self.current_plan()
        current = self.snapshot_ref(d["snapshot_id"])
        if d["snapshot_id"] != self.latest_snapshot:
            fail("coverage must describe current snapshot")
        core.strings(d["limitations"], "limitations")
        scenarios = {s["id"]: s for s in plan["scenarios"]}
        seen = set()
        for row in core.require_list(d["rows"], "coverage rows"):
            fields(row, "scenario_id run_ids review_only_reason applicability changed_paths reason", "coverage row")
            sid = row["scenario_id"]
            if sid not in scenarios or sid in seen:
                fail("coverage requires exactly one row per current scenario")
            seen.add(sid)
            nullable_text(row["review_only_reason"], "review-only reason")
            text(row["reason"], "coverage reason")
            applicability = core.enum(row["applicability"], {"current", "retained"}, "applicability")
            declared_changes = paths(row["changed_paths"])
            runs = core.strings(row["run_ids"], "coverage runs")
            if scenarios[sid]["verification"] == "review":
                if row["review_only_reason"] is None:
                    fail("review-only criterion needs explicit reason")
            elif not runs or row["review_only_reason"] is not None:
                fail("test scenario needs successful integration evidence")
            actual_changes = set()
            fresh = False
            relevant_retained = False
            for rid in runs:
                run = self.ref("command.started", rid)
                if not self.successful(rid) or sid not in self.checks[run["check_id"]]["scenario_ids"]:
                    fail("coverage run unsuccessful or does not declare scenario")
                before = self.snapshot_ref(run["snapshot_id"])
                delta = changed(before, current)
                actual_changes.update(delta)
                fresh |= not delta
                relevant_retained |= bool(delta and any(p == "*" or any(under(p, prefix) or under(prefix, p) for prefix in scenarios[sid]["paths"]) for p in delta))
                if applicability == "current" and delta:
                    fail("current coverage requires same artifacts")
            if set(declared_changes) != actual_changes:
                fail("coverage changed_paths must match intervening snapshots")
            if applicability == "retained" and relevant_retained and not fresh:
                fail("relevant changes require fresh targeted success")
        if seen != scenarios.keys():
            fail("coverage omits current scenarios")

    def validate_review(self, d):
        self.current_plan()
        self.current_integration(d["snapshot_id"])
        self.snapshot_ref(d["snapshot_id"])
        coverage = self.ref("coverage.recorded", d["coverage_ref"])
        self.validate_coverage(coverage)
        if d["snapshot_id"] != self.latest_snapshot or coverage["snapshot_id"] != d["snapshot_id"]:
            fail("review requires current coverage and snapshot")
        core.enum(d["verdict"], {"approved", "changes-required"}, "review verdict")
        core.strings(d["limitations"], "limitations")
        disclosures = core.strings(d["disclosure_refs"], "disclosure refs")
        if set(disclosures) != self.entities["disclosure.recorded"].keys():
            fail("review must acknowledge every disclosure")
        seen = set()
        for disposition in core.require_list(d["issue_dispositions"], "issue dispositions"):
            fields(disposition, "issue_id status reason authority_ref", "issue disposition")
            issue = self.ref("issue.recorded", disposition["issue_id"])
            if issue["issue_id"] in seen:
                fail("duplicate issue disposition")
            seen.add(issue["issue_id"])
            status = core.enum(disposition["status"], {"fixed", "fixed-without-rerun", "open", "accepted-limitation"}, "disposition")
            text(disposition["reason"], "disposition reason")
            if disposition["authority_ref"] is not None:
                self.ref("authority.recorded", disposition["authority_ref"])
            if status == "accepted-limitation" and disposition["authority_ref"] is None:
                fail("accepted limitation needs actual operator authority")
            if d["verdict"] == "approved" and status == "open":
                fail("approved review has unresolved finding")
            if status == "fixed-without-rerun":
                routes = [r for r in self.entities["route.recorded"].values() if r["issue_id"] == issue["issue_id"] and r["owner"] in ROLES]
                repairs = [s for s in self.entities["submission.recorded"].values() if s["stage"] == "repair" and any(s["route_ref"] == r["route_id"] for r in routes)]
                failed_lint = any(ev["type"] == "command.finished" and ev["data"]["status"] == "failed" and self.ref("command.started", ev["data"]["run_id"])["kind"] == "lint" for ref, ev in self.events.items() if ref in issue["source_refs"])
                if not failed_lint or not repairs:
                    fail("fixed-without-rerun requires linked failed lint and owner repair")
        if seen != self.entities["issue.recorded"].keys():
            fail("review must disposition every historical issue")

    def required_checks(self, review, terminal):
        dispositions = {d["issue_id"]: d for d in review["issue_dispositions"]}
        for check in self.plan["checks"]:
            if not check["required"]:
                continue
            runs = [r for r in self.entities["command.started"].values() if r["check_id"] == check["id"]]
            accepted = False
            for run in runs:
                if self.successful(run["run_id"]):
                    later_bad = any(other["check_id"] == check["id"] and other["started_at"] > run["started_at"] and not self.successful(other["run_id"]) for other in runs)
                    if not later_bad:
                        accepted = True
            if accepted:
                continue
            for issue_id, issue in self.entities["issue.recorded"].items():
                disposition = dispositions[issue_id]
                linked = [ev["data"] for key, ev in self.events.items() if key in issue["source_refs"] and ev["type"] == "command.finished" and any(r["run_id"] == ev["data"]["run_id"] for r in runs)]
                if disposition["status"] == "accepted-limitation" and linked:
                    accepted = True
                if check["kind"] == "lint" and disposition["status"] == "fixed-without-rerun" and any(f["status"] == "failed" for f in linked) and "lint findings corrected and reviewed; lint not rerun" in terminal["limitations"]:
                    accepted = True
            if not accepted:
                fail("required check lacks successful evidence or authorized limitation: " + check["id"])

    def validate_terminal(self, d):
        if d["status"] != "complete":
            fail("terminal status must be complete")
        self.snapshot_ref(d["snapshot_id"])
        review = self.ref("review.recorded", d["review_ref"])
        coverage = self.ref("coverage.recorded", d["coverage_ref"])
        if review["verdict"] != "approved" or review["snapshot_id"] != d["snapshot_id"] or coverage["snapshot_id"] != d["snapshot_id"] or review["coverage_ref"] != d["coverage_ref"] or d["snapshot_id"] != self.latest_snapshot:
            fail("completion requires current independent approved review and sufficient coverage")
        self.current_plan()
        self.current_integration(d["snapshot_id"])
        self.validate_coverage(coverage)
        if self.activity or any(rid not in self.finishes for rid in self.entities["command.started"]):
            fail("completion cannot hide open command/activity")
        core.strings(d["limitations"], "terminal limitations")
        if not set(review["limitations"] + coverage["limitations"]) <= set(d["limitations"]):
            fail("terminal omits review/coverage limitations")
        self.validate_review(review)
        if self.review_obligations[d["review_ref"]] != self.obligations():
            fail("approved review does not cover current semantic plan obligations")
        self.required_checks(review, d)
        self.terminal = True
        self.status = "complete"

    def finish(self):
        if self.created is None:
            fail("empty v6 journal")
        at = self.last_at
        spent = self.budget(at)
        return {"schema_version": 6, "protocol_version": self.frontmatter["protocol_version"], "status": self.status, "latest_snapshot": self.latest_snapshot, "launches": dict(self.launches), "repair_diagnostic_seconds": spent, "budget_warning": spent >= 5400 + self.extension, "budget_exhausted": spent >= 7200 + self.extension, "metadata_overlays": self.overlays}


def replay(path, source=None):
    source = path.read_text(encoding="utf-8") if source is None else source
    fm = core.parse_frontmatter(source)
    if fm["protocol"] != "coop" or fm["artifact"] != "flow" or fm["schema_version"] != "6" or fm["mode"] not in core.MODES or re.fullmatch(r"6\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", fm.get("protocol_version", "")) is None:
        fail("invalid v6 flow identity/protocol_version")
    events = core.parse_events(source, "6")
    state = ReplayV6(fm, path)
    for index, event in enumerate(events):
        state.apply(event, index)
    state.finish()
    return state


def validate(path, repo=None):
    state = replay(path)
    if repo is not None:
        repo = canonical_repo(repo)
        if repo != state.repo:
            fail("repository.root differs from actual repository root")
        current = core.snapshot(repo, path)
        if state.latest_snapshot is None or current != state.snapshots[state.latest_snapshot]:
            fail("flow snapshot is stale")
    return {"ok": True, "flow_id": state.frontmatter["flow_id"], "events": len(state.events), "validation_mode": "live" if repo is not None else "structural", "live_freshness": repo is not None, **state.finish()}


def canonical_repo(repo):
    return Path(core.run_git(Path(repo).resolve(), ["rev-parse", "--show-toplevel"]).decode().strip()).resolve()


def no_symlinks(path):
    if ".." in Path(path).parts:
        fail("path traversal is forbidden")
    absolute_path = Path(os.path.abspath(path))
    for part in [absolute_path, *absolute_path.parents]:
        if part.is_symlink():
            fail("symlink flow/parent/control path is forbidden")
    return absolute_path


def runtime_paths(path, repo):
    path = no_symlinks(path)
    if not path.is_relative_to(repo) or ".git" in path.relative_to(repo).parts or path.is_relative_to(repo / CONTROL):
        fail("flow must be in repository outside runtime controls")
    control = no_symlinks(repo / CONTROL)
    control.mkdir(parents=True, exist_ok=True)
    for name in ("mutation.lock", "heavy.lock"):
        target = no_symlinks(control / name)
        descriptor = os.open(target, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(descriptor)
    return path, control


@contextmanager
def lock(path):
    descriptor = os.open(no_symlinks(path), os.O_RDWR | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            fail("runtime lock is held by another process")
        yield descriptor
    finally:
        os.close(descriptor)


def binding(control, state, create=False):
    target = no_symlinks(control / ("task-" + core.sha256(state.created["task_id"].encode()) + ".json"))
    value = core.canonical({"task_id": state.created["task_id"], "flow": os.fspath(state.path), "flow_id": state.frontmatter["flow_id"]})
    if target.exists():
        if target.read_bytes() != value:
            fail("task already bound to a different canonical flow")
    elif create:
        descriptor = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
    else:
        fail("missing immutable task binding; use append for flow.created")


def candidate(source, event):
    if source.count(START) != 1 or source.count(END) != 1 or source.index(START) > source.index(END):
        fail("invalid v6 event markers")
    index = source.index(END)
    prefix = "" if source[:index].endswith("\n") else "\n"
    return source[:index] + prefix + core.canonical(event).decode() + "\n" + source[index:]


def atomic_write(path, source):
    mode = path.stat().st_mode & 0o777
    descriptor, temporary = tempfile.mkstemp(prefix=".coop-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(source)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def append_locked(path, event, control):
    source = path.read_bytes().decode("utf-8")
    proposed = candidate(source, event)
    state = replay(path, proposed)
    binding(control, state, create=event["type"] == "flow.created")
    atomic_write(path, proposed)
    return state


def append(path, event_file, repo=None):
    source = path.read_bytes().decode("utf-8")
    fm = core.parse_frontmatter(source)
    root = canonical_repo(repo or Path(fm["repository.root"]))
    if root != Path(fm["repository.root"]):
        fail("repository.root differs from actual repository root")
    event = json.loads(event_file.read_text(encoding="utf-8"), object_pairs_hook=core.unique_object, parse_constant=core.invalid_constant)
    proposed = candidate(source, event)
    state = replay(path, proposed)
    path, control = runtime_paths(path, root)
    with lock(control / "mutation.lock"):
        state = append_locked(path, event, control)
    return {"ok": True, "event_id": event["id"], "flow_id": state.frontmatter["flow_id"], **state.finish()}


def now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def generated_event(state, kind, data, at=None):
    return {"id": "event-" + uuid4().hex, "type": kind, "at": at or now(), "actor": "conductor", "flow_id": state.frontmatter["flow_id"], "refs": [], "data": data}



def executable_preflight(check):
    command = check["argv"][0]
    cwd = Path(check["cwd"])
    if os.path.dirname(command):
        executable = Path(command)
        if not executable.is_absolute():
            executable = cwd / executable
        available = executable.is_file() and os.access(executable, os.X_OK)
    else:
        search_path = os.pathsep.join(os.fspath(Path(entry) if Path(entry).is_absolute() else cwd / entry) for entry in os.get_exec_path())
        available = shutil.which(command, path=search_path) is not None
    if not available:
        fail("check executable is unavailable: " + command)



def wait_child(check, stream, heavy_descriptor):
    try:
        child = subprocess.Popen(check["argv"], cwd=check["cwd"], stdout=stream, stderr=subprocess.STDOUT, shell=False, pass_fds=() if heavy_descriptor is None else (heavy_descriptor,))
    except OSError as exc:
        stream.write(("spawn failed: " + str(exc) + "\n").encode())
        return None
    while True:
        try:
            return child.wait()
        except KeyboardInterrupt:
            continue


def guarded_child(check, stream, heavy_descriptor):
    if heavy_descriptor is None:
        return wait_child(check, stream, None)
    reader, writer = os.pipe()
    try:
        guardian = os.fork()
    except OSError:
        os.close(reader)
        os.close(writer)
        raise
    if guardian == 0:
        os.close(reader)
        result = None
        try:
            result = wait_child(check, stream, heavy_descriptor)
        finally:
            try:
                stream.flush()
                os.write(writer, core.canonical({"exit_status": result}))
            except OSError:
                pass
            finally:
                os.close(writer)
                os._exit(0)
    os.close(writer)
    receipt = bytearray()
    try:
        while True:
            try:
                chunk = os.read(reader, 4096)
            except KeyboardInterrupt:
                continue
            if not chunk:
                break
            receipt.extend(chunk)
    finally:
        os.close(reader)
    while True:
        try:
            _, guardian_status = os.waitpid(guardian, 0)
            break
        except KeyboardInterrupt:
            continue
    if guardian_status != 0 or not receipt:
        return None
    result = json.loads(receipt)["exit_status"]
    return result if type(result) is int else None


def run(path, check_id, repo, output):
    root = canonical_repo(repo)
    path = no_symlinks(path)
    state = replay(path)
    if state.repo != root:
        fail("repository.root differs from actual repository root")
    check = next((c for c in state.plan["checks"] if c["id"] == check_id), None) if state.plan else None
    if check is None:
        fail("unknown check ID")
    absolute(os.fspath(output))
    output = no_symlinks(output)
    if output.is_relative_to(root) or not output.parent.is_dir() or output.exists():
        fail("output must be a new file outside repository with existing parent")
    if not Path(check["cwd"]).is_dir():
        fail("check cwd is unavailable")
    executable_preflight(check)
    path, control = runtime_paths(path, root)
    heavy = lock(control / "heavy.lock") if check["kind"] != "lightweight" else null_lock()
    with heavy as heavy_descriptor:
        with lock(control / "mutation.lock"):
            state = replay(path)
            binding(control, state)
            executable_preflight(check)
            before = core.snapshot(root, path)
            if state.latest_snapshot != before["snapshot_id"]:
                fail("repository drift before command admission")
            run_id = "run-" + uuid4().hex
            started = now()
            previous = [r for r in state.entities["command.started"].values() if r["argv"] == check["argv"] and r["cwd"] == check["cwd"]]
            retry = None
            if previous and check["kind"] == "targeted":
                old = previous[-1]
                delta = changed(state.snapshot_ref(old["snapshot_id"]), before)
                scenarios = [s for s in state.plan["scenarios"] if s["id"] in check["scenario_ids"]]
                relevant = any(p == "*" or any(under(p, prefix) or under(prefix, p) for scenario in scenarios for prefix in scenario["paths"]) for p in delta)
                run_event_position = next(i for i, ev in enumerate(state.events.values()) if ev["type"] == "command.started" and ev["data"]["run_id"] == old["run_id"])
                routes = [ev for i, ev in enumerate(state.events.values()) if i > run_event_position and ev["type"] == "route.recorded" and set(state.ref("issue.recorded", ev["data"]["issue_id"])["scenario_ids"]) & set(check["scenario_ids"])]
                if not relevant and not routes:
                    fail("unchanged targeted retry requires a relevant recorded falsifiable hypothesis")
                references = [key for key, ev in state.events.items() if relevant and ev["type"] == "snapshot.captured" and ev["data"]["snapshot_id"] == before["snapshot_id"]]
                if routes:
                    references += [routes[-1]["id"]]
                retry = {"previous_run_id": old["run_id"], "changed_condition_refs": references, "hypothesis": routes[-1]["data"]["hypothesis"] if routes else "Changed declared scenario paths require fresh targeted verification", "expected_result": routes[-1]["data"]["expected_result"] if routes else "The registered check passes on the changed scenario artifacts"}
            data = {"run_id": run_id, "check_id": check_id, "plan_id": state.plan["plan_id"], "snapshot_id": before["snapshot_id"], "argv": check["argv"], "cwd": check["cwd"], "kind": check["kind"], "started_at": started, "output_path": os.fspath(output), "retry": retry}
            event = generated_event(state, "command.started", data, started)
            replay(path, candidate(path.read_text(encoding="utf-8"), event))
            descriptor = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            state = append_locked(path, event, control)
            exit_status = None
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    try:
                        exit_status = guarded_child(check, stream, heavy_descriptor)
                    except OSError as exc:
                        stream.write(("spawn failed: " + str(exc) + "\n").encode())
            finally:
                state = replay(path)
                after = core.snapshot(root, path)
                state = append_locked(path, generated_event(state, "snapshot.captured", after), control)
                status = "unknown" if exit_status is None or exit_status == 0 and changed(before, after) else "passed" if exit_status == 0 else "failed"
                finished = now()
                state = append_locked(path, generated_event(state, "command.finished", {"run_id": run_id, "status": status, "exit_status": exit_status, "finished_at": finished, "after_snapshot_ref": after["snapshot_id"], "output_path": os.fspath(output), "evidence_refs": []}, finished), control)
        return {"ok": status == "passed", "run_id": run_id, "status": status, "exit_status": exit_status, "before_snapshot": before["snapshot_id"], "after_snapshot": after["snapshot_id"], "output_path": os.fspath(output)}


@contextmanager
def null_lock():
    yield
