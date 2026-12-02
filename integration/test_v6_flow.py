"""Black-box v6 acceptance tests authored from the frozen public contract.

Use real Git state, public CLI commands, and harmless children.  No replay
implementation is imported.  Actor provenance and causal review remain human
responsibilities; these tests exercise the declared machine-checkable boundary.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from integration.test_agents_quality import CLI, QualityRepositoryFixture


class V6FlowIntegrationTest(QualityRepositoryFixture):
    def setUp(self):
        super().setUp()
        # macOS may expose TemporaryDirectory through /var -> /private/var.
        # Keep cleanup handles intact while declaring canonical public paths.
        self.repo = self.repo.resolve()
        for directory in ("src", "tests", "docs"):
            (self.repo / directory).mkdir()
        (self.repo / "src/app.py").write_text("original\n", encoding="utf-8")
        self.run_git("add", ".")
        self.run_git("commit", "-qm", "original baseline")
        self.flow = self.repo / "flow.md"
        self.outside = Path(self.outsidedir.name).resolve()
        self.sequence = 0
        self.run_sequence = 0
        self.flow_identity = "fixture"
        self.make_envelope(self.flow)
        self.append("flow.created", {"task_id": "task", "flow_id": "fixture",
            "schema_version": 6, "protocol_version": "6.0.0", "mode": "cycle", "inherited": None})
        self.authority = self.append("authority.recorded", self.authority_data(), actor="operator")
        self.baseline = self.capture()["snapshot_id"]
        material = self.outside / "baseline"
        material.mkdir()
        manifest = json.dumps({"src/app.py": {"bytes": "original\n", "mode": "100644"}}, sort_keys=True).encode()
        (material / "manifest.json").write_bytes(manifest)
        (material / "app.py").write_text("original\n", encoding="utf-8")
        self.material = {"path": str(material), "manifest_sha256": hashlib.sha256(manifest).hexdigest()}
        self.roles = []
        self.submissions = {}

    def authority_data(self, **overrides):
        return {"authority_id": "authority", "scope": "public CLI acceptance",
            "original_requirements": {"R1": "All declared consumers have current observable evidence"},
            "operator_decision": "Implement and verify this bounded change",
            "authorized_test_kinds": ["integration"], "budget_extension_seconds": 0,
            "extra_launches": {"lint": 0, "full-suite": 0}, **overrides}

    def make_envelope(self, path):
        head = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"],
            check=True, text=True, capture_output=True).stdout.strip()
        path.write_text(
            f"---\nprotocol: coop\nschema_version: 6\nprotocol_version: 6.0.0\nartifact: flow\n"
            f"flow_id: {self.flow_identity}\nmode: cycle\nphase: implementation\nstatus: running\n"
            f"repository:\n  root: {self.repo}\n  head_at_start: {head}\nlineage: null\n---\n"
            "\nOriginal operator prose must survive append.\n"
            "<!-- coop-events:v6 -->\n<!-- /coop-events:v6 -->\n", encoding="utf-8")

    def events(self):
        text = self.flow.read_text(encoding="utf-8")
        body = text.split("<!-- coop-events:v6 -->", 1)[1].split("<!-- /coop-events:v6 -->", 1)[0]
        return [json.loads(line) for line in body.splitlines() if line.strip()]

    def event(self, kind):
        return next(event for event in reversed(self.events()) if event["type"] == kind)

    def timestamp(self):
        now = datetime.now(timezone.utc)
        events = self.events()
        if events:
            previous = datetime.fromisoformat(events[-1]["at"].replace("Z", "+00:00"))
            now = max(now, previous + timedelta(microseconds=1))
        return now.isoformat().replace("+00:00", "Z")

    def candidate(self, kind, data, actor="conductor", refs=None, at=None):
        self.sequence += 1
        return {"id": f"authored-{self.sequence}", "type": kind,
            "at": at or self.timestamp(), "actor": actor, "flow_id": self.flow_identity,
            "refs": refs or [], "data": data}

    def cli(self, *args, valid=True):
        result = subprocess.run([sys.executable, "-B", str(CLI), *map(str, args)],
            cwd=self.repo, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0 if valid else 1, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(len(result.stdout.splitlines()), 1, result.stdout)
        return json.loads(result.stdout)

    def append_event(self, event, valid=True, flow=None):
        path = self.outside / "event.json"
        path.write_text(json.dumps(event), encoding="utf-8")
        destination = flow or self.flow
        before = destination.read_bytes()
        result = self.cli("append", destination, "--event-file", path, "--repo", self.repo, valid=valid)
        if not valid:
            self.assertEqual(destination.read_bytes(), before, "rejected append poisoned journal")
        return result

    def append(self, kind, data, actor="conductor", refs=None, valid=True, at=None):
        event = self.candidate(kind, data, actor, refs, at)
        self.append_event(event, valid)
        return event["id"]

    def capture(self):
        snapshot = self.snapshot(self.flow)
        self.append("snapshot.captured", snapshot)
        self.current = snapshot["snapshot_id"]
        return snapshot

    def check(self, name="target", kind="targeted", code="print('ok')", scenarios=None, required=True):
        # Distinct semantic kinds deliberately use distinct literal commands;
        # aliases within one kind keep identical argv/cwd to exercise caps.
        command = code + f"\n# fixture semantic kind: {kind}\n"
        return {"id": name, "kind": kind, "argv": [sys.executable, "-B", "-c", command],
            "cwd": str(self.repo), "scenario_ids": scenarios or ["s1"],
            "required": required, "preflight": "Python executable and temporary repository exist"}

    def scenario(self, name="s1", paths=None, consumers=None, verification="test"):
        return {"id": name, "requirement_ids": ["R1"],
            "consumers": consumers or ["handler"], "paths": paths or ["src"], "verification": verification}

    def plan(self, roles=("worker", "tester"), checks=None, scenarios=None, decision=None, **overrides):
        self.roles = list(roles)
        data = {"plan_id": "plan", "authority_ref": "authority", "baseline_snapshot": self.baseline,
            "baseline_material": self.material, "objective": "Verify all declared consumers",
            "required_roles": list(roles), "role_reason": "Smallest team for the declared change",
            "testing_decision": decision or ("required" if "tester" in roles else "none"),
            "test_kinds": ["integration"] if "tester" in roles else [],
            "scenarios": scenarios or [self.scenario()], "checks": checks if checks is not None else [self.check()],
            "lint_not_applicable_reason": "No configured linter in this fixture", "question": None, "answer_ref": None,
            **overrides}
        self.append("plan.recorded", data)
        self.plan_data = copy.deepcopy(data)
        return data

    def assign(self, role, **overrides):
        return self.append("role.assigned", {"assignment_id": f"assignment-{role}", "role": role,
            "plan_id": "plan", "baseline_snapshot": self.baseline, "workspace": str(self.repo),
            "workspace_reason": None, "write_scope": ["src"] if role == "worker" else ["tests"],
            "baseline_read_scope": ["src", "tests"], "commands": [], **overrides})

    def submit(self, role, stage="initial", **overrides):
        identity = f"{role}-{stage}-{self.sequence}"
        data = {"submission_id": identity, "assignment_id": f"assignment-{role}", "role": role,
            "baseline_snapshot": self.baseline, "artifact_digest": hashlib.sha256(identity.encode()).hexdigest(),
            "changed_paths": ["src/app.py"] if role == "worker" else ["tests/test_app.py"],
            "stage": stage, "route_ref": None, "handoff_ref": None, **overrides}
        self.append("submission.recorded", data, actor=role)
        self.submissions[role] = identity
        return identity

    def integrate(self):
        self.capture()
        self.append("integration.recorded", {"integration_id": f"integration-{self.sequence}",
            "snapshot_id": self.current, "submissions": self.submissions.copy()})

    def ready(self, **plan):
        self.plan(**plan)
        for role in self.roles:
            self.assign(role)
            self.submit(role)
        self.integrate()

    def run_check(self, name="target", valid=True, reason=None):
        before = self.flow.read_bytes()
        self.run_sequence += 1
        result = self.cli("run", self.flow, "--check", name, "--repo", self.repo,
            "--output", self.outside / f"{name}-attempt-{self.run_sequence}.log", valid=valid)
        if not valid and "run_id" not in result:
            self.assertEqual(self.flow.read_bytes(), before)
        if reason is not None:
            self.assertRegex(result.get("error", ""), reason)
        return result

    def coverage(self, runs, rows=None):
        data = {"coverage_id": f"coverage-{self.sequence}", "snapshot_id": self.current,
            "rows": rows or [{"scenario_id": "s1", "run_ids": runs,
                "review_only_reason": None, "applicability": "current", "changed_paths": [],
                "reason": "Successful public check on the current artifacts"}], "limitations": []}
        self.append("coverage.recorded", data)
        return data["coverage_id"]

    def review(self, coverage, dispositions=None, disclosures=None, **overrides):
        identity = f"review-{self.sequence}"
        self.append("review.recorded", {"review_id": identity, "snapshot_id": self.current,
            "coverage_ref": coverage, "verdict": "approved", "issue_dispositions": dispositions or [],
            "disclosure_refs": disclosures or [], "limitations": [], **overrides}, actor="reviewer")
        return identity

    def terminal(self, review, coverage, valid=True, limitations=None):
        self.append("terminal.recorded", {"status": "complete", "snapshot_id": self.current,
            "review_ref": review, "coverage_ref": coverage, "limitations": limitations or []}, valid=valid)

    def test_real_literal_argv_run_is_auditable_and_passes_on_unchanged_artifacts(self):
        literal = "$(touch SHOULD_NOT_EXIST); * ; spaces"
        check = self.check(code="import sys; print(sys.argv[1])")
        check["argv"].append(literal)
        self.ready(checks=[check])
        before = self.snapshot(self.flow)["snapshot_id"]
        result = self.run_check()
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["exit_status"], 0)
        self.assertEqual(result["before_snapshot"], before)
        self.assertEqual(result["after_snapshot"], before)
        self.assertEqual(Path(result["output_path"]).read_text().strip(), literal)
        self.assertFalse((self.repo / "SHOULD_NOT_EXIST").exists())
        self.assertEqual(self.event("command.started")["data"]["argv"], check["argv"])
        self.assertEqual(self.event("command.finished")["data"]["run_id"], result["run_id"])
        coverage = self.coverage([result["run_id"]])
        review = self.review(coverage)
        self.terminal(review, coverage)
        self.cli("validate", self.flow, "--repo", self.repo)

    def test_tester_only_and_worker_only_need_no_analyst_or_judge(self):
        # Each team shape is a complete independent real-repository fixture.
        self.ready(roles=("tester",), scenarios=[self.scenario(paths=["tests"])])
        result = self.run_check()
        coverage = self.coverage([result["run_id"]])
        self.terminal(self.review(coverage), coverage)
        self.cli("validate", self.flow)
        self.assertNotIn("judgment.recorded", [event["type"] for event in self.events()])

    def test_worker_only_existing_behavior_can_complete_with_current_check(self):
        self.ready(roles=("worker",))
        result = self.run_check()
        coverage = self.coverage([result["run_id"]])
        self.terminal(self.review(coverage), coverage)
        self.cli("validate", self.flow, "--repo", self.repo)

    def test_bad_semantic_appends_are_atomic_and_preserve_operator_prose(self):
        before = self.flow.read_bytes()
        cases = []
        event = self.candidate("state.changed", {"status": "running", "reason": "same task", "authority_ref": None})
        unknown = copy.deepcopy(event)
        unknown["data"]["rewrite_budget"] = True
        cases.append(unknown)
        future = copy.deepcopy(event)
        future["refs"] = ["future"]
        cases.append(future)
        backward = copy.deepcopy(event)
        backward["at"] = "2000-01-01T00:00:00Z"
        cases.append(backward)
        actor = copy.deepcopy(event)
        actor["actor"] = "worker"
        cases.append(actor)
        for candidate in cases:
            with self.subTest(candidate=candidate):
                self.append_event(candidate, valid=False)
        self.assertEqual(self.flow.read_bytes(), before)
        event["note"] = "Presentation only"
        self.append_event(event)
        self.assertIn(b"Original operator prose must survive append.", self.flow.read_bytes())

    def test_pending_testing_and_unit_work_do_not_gain_implicit_authority(self):
        data = {"plan_id": "plan", "authority_ref": "authority", "baseline_snapshot": self.baseline,
            "baseline_material": self.material, "objective": "Pending operator answer",
            "required_roles": ["worker"], "role_reason": "Analysis only until answer",
            "testing_decision": "pending", "test_kinds": [], "scenarios": [self.scenario()],
            "checks": [], "lint_not_applicable_reason": "No linter", "question": "Are tests required?", "answer_ref": None}
        self.append("plan.recorded", data)
        self.append("role.assigned", {"assignment_id": "blocked", "role": "worker", "plan_id": "plan",
            "baseline_snapshot": self.baseline, "workspace": str(self.repo), "workspace_reason": None,
            "write_scope": ["src"], "baseline_read_scope": ["src"], "commands": []}, valid=False)
        unit = {**data, "plan_id": "unit", "required_roles": ["tester"], "testing_decision": "required",
            "test_kinds": ["unit"], "question": None}
        self.append("plan.recorded", unit, valid=False)

    def test_original_baseline_and_disjoint_safe_scopes_are_enforced(self):
        self.plan()
        self.assign("worker")
        original = (self.outside / "baseline/app.py").read_bytes()
        (self.repo / "src/app.py").write_text("worker edit\n")
        newer = self.capture()["snapshot_id"]
        self.assertNotEqual(newer, self.baseline)
        for overrides in ({"baseline_snapshot": newer}, {"write_scope": ["src/nested"]},
                          {"write_scope": ["../escape"]}, {"write_scope": ["flow.md"]},
                          {"write_scope": [".agent-coop"]}):
            with self.subTest(overrides=overrides):
                event = self.candidate("role.assigned", {"assignment_id": "bad-tester", "role": "tester",
                    "plan_id": "plan", "baseline_snapshot": self.baseline, "workspace": str(self.repo),
                    "workspace_reason": None, "write_scope": ["tests"], "baseline_read_scope": ["src"],
                    "commands": [], **overrides})
                self.append_event(event, valid=False)
        self.assign("tester")
        self.assertEqual((self.outside / "baseline/app.py").read_bytes(), original)

    def test_preflight_refusal_never_spawns_or_mutates_journal(self):
        counter = self.outside / "counter"
        check = self.check(code=f"from pathlib import Path; Path({str(counter)!r}).write_text('spawned')")
        self.ready(checks=[check])
        before = self.flow.read_bytes()
        result = self.cli("run", self.flow, "--check", "target", "--repo", self.repo,
            "--output", self.repo / "forbidden.log", valid=False)
        self.assertRegex(result.get("error", ""), r"(?i)output.*(?:outside|repository)|(?:outside|repository).*output")
        self.assertEqual(self.flow.read_bytes(), before)
        self.assertFalse(counter.exists())
        self.assertFalse((self.repo / "forbidden.log").exists())

    def test_lint_alias_resume_and_full_suite_limits_count_actual_starts(self):
        counter = self.outside / "counter"
        code = f"from pathlib import Path; p=Path({str(counter)!r}); p.write_text(p.read_text()+'x' if p.exists() else 'x')"
        self.ready(checks=[self.check("lint", "lint", code), self.check("lint-alias", "lint", code),
            self.check("full", "full-suite", code), self.check("full-alias", "full-suite", code)])
        self.assertEqual(self.run_check("lint")["status"], "passed")
        cap_reason = r"(?i)limit|cap|allowance|already|once|consum|budget"
        self.run_check("lint-alias", valid=False, reason=cap_reason)
        self.append("state.changed", {"status": "paused", "reason": "operator pause", "authority_ref": "authority"})
        self.append("state.changed", {"status": "running", "reason": "operator resume", "authority_ref": "authority"})
        self.run_check("lint", valid=False, reason=cap_reason)
        self.assertEqual(self.run_check("full")["status"], "passed")
        self.run_check("full-alias", valid=False, reason=cap_reason)
        self.assertEqual(counter.read_text(), "xx")
        self.assertEqual(len([e for e in self.events() if e["type"] == "command.started"]), 2)

    def test_nonzero_and_drift_are_honest_and_unchanged_retry_is_refused(self):
        self.ready(checks=[self.check("failed", code="raise SystemExit(7)"),
            self.check("drift", code="from pathlib import Path; Path('src/app.py').write_text('during check')")])
        failed = self.run_check("failed", valid=False)
        self.assertEqual((failed["status"], failed["exit_status"]), ("failed", 7))
        starts = len([e for e in self.events() if e["type"] == "command.started"])
        self.run_check("failed", valid=False, reason=r"(?i)retry|unchanged|condition|hypothes|already")
        self.assertEqual(len([e for e in self.events() if e["type"] == "command.started"]), starts)
        drift = self.run_check("drift", valid=False)
        self.assertEqual((drift["status"], drift["exit_status"]), ("unknown", 0))
        self.assertNotEqual(drift["before_snapshot"], drift["after_snapshot"])
        self.assertEqual(self.event("command.finished")["data"]["status"], "unknown")

    def test_task_binding_prevents_second_journal_and_symlink_mutation(self):
        second = self.repo / "second.md"
        self.make_envelope(second)
        created = copy.deepcopy(self.events()[0])
        self.append_event(created, valid=False, flow=second)
        link = self.repo / "link.md"
        link.symlink_to(self.flow)
        event = self.candidate("state.changed", {"status": "running", "reason": "same", "authority_ref": None})
        self.append_event(event, valid=False, flow=link)

    def test_metadata_overlay_cannot_change_semantics_or_stale_review(self):
        self.ready()
        result = self.run_check()
        coverage = self.coverage([result["run_id"]])
        review = self.review(coverage)
        original = self.event("command.finished")
        before = self.flow.read_bytes()
        original_line = next(line for line in before.splitlines()
            if line.startswith(b"{") and json.loads(line).get("id") == original["id"])
        self.append("metadata.corrected", {"target_event_id": original["id"],
            "patch": {"note": "Display correction", "display_refs": ["operator summary"]}, "reason": "Typo"})
        self.assertIn(original_line, self.flow.read_bytes().splitlines())
        self.assertEqual(self.event("command.finished"), original)
        self.assertTrue(self.flow.read_bytes().startswith(before.split(b"<!-- coop-events:v6 -->")[0]))
        self.assertEqual(self.snapshot(self.flow)["snapshot_id"], self.current)
        self.append("metadata.corrected", {"target_event_id": original["id"],
            "patch": {"exit_status": 0}, "reason": "Must not rewrite fact"}, valid=False)
        self.terminal(review, coverage)
        self.cli("validate", self.flow, "--repo", self.repo)

    def test_equal_content_snapshot_and_new_integration_do_not_invalidate_evidence(self):
        self.ready()
        result = self.run_check()
        coverage = self.coverage([result["run_id"]])
        review = self.review(coverage)
        self.integrate()
        self.assertEqual(result["before_snapshot"], self.current)
        self.terminal(review, coverage)
        self.cli("validate", self.flow, "--repo", self.repo)

    def test_four_consumers_and_migration_require_complete_declared_coverage(self):
        names = ["handler-one", "handler-two", "handler-three", "handler-four", "fallback", "metadata", "legacy-removal"]
        scenarios = [self.scenario(name, paths=["src"], consumers=[name]) for name in names]
        self.ready(scenarios=scenarios, checks=[self.check(scenarios=names)])
        result = self.run_check()
        rows = [{"scenario_id": name, "run_ids": [result["run_id"]], "review_only_reason": None,
            "applicability": "current", "changed_paths": [], "reason": "Declared consumer exercised"} for name in names]
        self.append("coverage.recorded", {"coverage_id": "incomplete", "snapshot_id": self.current,
            "rows": rows[:-1], "limitations": []}, valid=False)
        coverage = self.coverage([], rows)
        self.terminal(self.review(coverage), coverage)
        self.cli("validate", self.flow, "--repo", self.repo)

    def test_post_full_suite_repair_needs_fresh_targeted_evidence(self):
        self.ready(checks=[self.check("full", "full-suite"), self.check("target")])
        old = self.run_check("full")
        (self.repo / "src/app.py").write_text("after full suite\n")
        self.integrate()
        row = {"scenario_id": "s1", "run_ids": [old["run_id"]], "review_only_reason": None,
            "applicability": "retained", "changed_paths": ["src/app.py"],
            "reason": "Claiming a relevant edit is unrelated must not transfer success"}
        self.append("coverage.recorded", {"coverage_id": "stale", "snapshot_id": self.current,
            "rows": [row], "limitations": []}, valid=False)
        fresh = self.run_check()
        coverage = self.coverage([fresh["run_id"]])
        self.terminal(self.review(coverage), coverage)
        self.cli("validate", self.flow, "--repo", self.repo)
        self.assertEqual(len([e for e in self.events() if e["type"] == "command.started" and e["data"]["kind"] == "full-suite"]), 1)

    def test_heavy_lock_is_held_until_real_child_exit(self):
        started = self.outside / "started"
        release = self.outside / "release"
        competing = self.outside / "competing"
        code = ("from pathlib import Path; import time; "
            f"Path({str(started)!r}).write_text('started'); "
            f"release=Path({str(release)!r}); "
            "deadline=time.monotonic()+15\n"
            "while not release.exists() and time.monotonic()<deadline: time.sleep(0.01)\n"
            "assert release.exists(), 'test did not release child'\n")
        self.ready(checks=[self.check("blocking", code=code), self.check("competing",
            code=f"from pathlib import Path; Path({str(competing)!r}).write_text('spawned')")])
        process = subprocess.Popen([sys.executable, "-B", str(CLI), "run", str(self.flow),
            "--check", "blocking", "--repo", str(self.repo), "--output", str(self.outside / "blocking.log")],
            cwd=self.repo, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic() + 10
            while not started.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(started.exists(), "registered child must start before contention test")
            self.run_check("competing", valid=False, reason=r"(?i)lock|heavy|concurr")
            self.assertFalse(competing.exists(), "heavy commands overlapped")
            release.write_text("release")
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual((process.returncode, stderr), (0, ""), stdout)
            self.assertEqual(json.loads(stdout)["status"], "passed")
        finally:
            release.write_text("release")
            if process.poll() is None:
                process.communicate(timeout=20)
        self.assertEqual(self.run_check("competing")["status"], "passed")
        self.assertTrue(competing.exists())

    def issue(self, issue_id="issue", ambiguous=False, source=None, category="product"):
        return self.append("issue.recorded", {"issue_id": issue_id, "category": category,
            "summary": "Observable acceptance defect", "scenario_ids": ["s1"], "paths": ["src/app.py"],
            "source_refs": source or [self.event("integration.recorded")["id"]], "ambiguous": ambiguous})

    def route(self, issue="issue", owner="worker", judgment=None, valid=True):
        return self.append("route.recorded", {"route_id": "route", "issue_id": issue, "owner": owner,
            "judgment_ref": judgment, "hypothesis": "Repair the identified observable defect",
            "expected_result": "Current targeted check passes", "reason": "Owner scoped repair"}, valid=valid)

    def handoff(self, source):
        return self.append("handoff.recorded", {"handoff_id": "handoff", "recipient": "worker",
            "source_refs": [source], "summary": "Sanitized scenario, expected and actual behavior",
            "disclosure_refs": []})

    def test_ambiguous_real_failure_requires_judge_and_later_owner_handoff(self):
        self.ready(checks=[self.check("failed", code="raise SystemExit(4)")])
        failed = self.run_check("failed", valid=False)
        failed_event = self.event("command.finished")["id"]
        self.issue(ambiguous=True, source=[failed_event])
        self.route(valid=False)
        self.append("judgment.recorded", {"judgment_id": "judgment", "issue_id": "issue",
            "run_id": failed["run_id"], "classification": "implementation",
            "reason": "Actual nonzero command identifies implementation failure", "evidence_refs": [failed_event]}, actor="judge")
        route = self.route(judgment="judgment")
        # A route alone does not authorize an unsanitized repair submission.
        data = {"submission_id": "premature", "assignment_id": "assignment-worker", "role": "worker",
            "baseline_snapshot": self.baseline, "artifact_digest": "a" * 64,
            "changed_paths": ["src/app.py"], "stage": "repair", "route_ref": "route", "handoff_ref": None}
        self.append("submission.recorded", data, actor="worker", valid=False)
        self.handoff(route)
        self.submit("worker", "repair", route_ref="route", handoff_ref="handoff")
        self.integrate()
        self.cli("validate", self.flow)

    def test_review_finding_routes_directly_and_repair_gets_current_review(self):
        self.ready()
        initial = self.run_check()
        coverage = self.coverage([initial["run_id"]])
        review = self.review(coverage, verdict="changes-required")
        self.issue(source=[self.event("review.recorded")["id"]])
        route = self.route()
        self.handoff(route)
        (self.repo / "src/app.py").write_text("review repair\n")
        self.submit("worker", "repair", route_ref="route", handoff_ref="handoff")
        self.integrate()
        self.terminal(review, coverage, valid=False)
        fresh = self.run_check()
        coverage = self.coverage([fresh["run_id"]])
        dispositions = [{"issue_id": "issue", "status": "fixed", "reason": "Owner repair and current targeted success", "authority_ref": None}]
        self.terminal(self.review(coverage, dispositions), coverage)
        self.cli("validate", self.flow, "--repo", self.repo)
        self.assertFalse(any(e["type"] == "judgment.recorded" for e in self.events()))

    def test_failed_lint_can_complete_only_with_reviewed_repair_and_honest_limitation(self):
        self.ready(checks=[self.check("lint", "lint", "raise SystemExit(1)"), self.check()])
        self.run_check("lint", valid=False)
        self.issue(source=[self.event("command.finished")["id"]], category="verification")
        route = self.route()
        self.handoff(route)
        (self.repo / "src/app.py").write_text("lint finding corrected\n")
        self.submit("worker", "repair", route_ref="route", handoff_ref="handoff")
        self.integrate()
        target = self.run_check()
        coverage = self.coverage([target["run_id"]])
        limitations = ["lint findings corrected and reviewed; lint not rerun"]
        dispositions = [{"issue_id": "issue", "status": "fixed-without-rerun",
            "reason": limitations[0], "authority_ref": None}]
        review = self.review(coverage, dispositions, limitations=limitations)
        self.terminal(review, coverage, limitations=limitations)
        self.cli("validate", self.flow, "--repo", self.repo)
        lint_finishes = [e for e in self.events() if e["type"] == "command.finished" and e["data"]["status"] == "failed"]
        self.assertEqual(len(lint_finishes), 1)
        self.assertEqual(lint_finishes[0]["data"]["exit_status"], 1)

    def test_disclosures_require_final_review_acknowledgment(self):
        self.ready()
        result = self.run_check()
        self.append("disclosure.recorded", {"disclosure_id": "disclosure", "recipient": "tester",
            "source_role": "worker", "paths": ["src/app.py"], "content_digest": "b" * 64,
            "reason": "Indispensable bounded source fragment; independence is not automatically restored"})
        coverage = self.coverage([result["run_id"]])
        self.append("review.recorded", {"review_id": "omitted-disclosure", "snapshot_id": self.current,
            "coverage_ref": coverage, "verdict": "approved", "issue_dispositions": [],
            "disclosure_refs": [], "limitations": []}, actor="reviewer", valid=False)
        acknowledged = self.review(coverage, disclosures=["disclosure"])
        self.terminal(acknowledged, coverage)
        self.cli("validate", self.flow)

    def test_budget_accumulates_across_resume_and_closing_is_always_allowed(self):
        self.ready()
        start = datetime.fromisoformat(self.timestamp().replace("Z", "+00:00"))
        stamp = lambda seconds: (start + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")
        self.append("activity.started", {"activity_id": "first", "kind": "diagnostic",
            "started_at": stamp(0), "reason": "Bounded failure investigation"}, at=stamp(0))
        self.append("activity.finished", {"activity_id": "first", "finished_at": stamp(5401),
            "outcome": "Warning threshold crossed with useful evidence"}, at=stamp(5401))
        self.append("state.changed", {"status": "paused", "reason": "operator pause", "authority_ref": "authority"})
        self.append("state.changed", {"status": "running", "reason": "operator resume", "authority_ref": "authority"})
        second = self.timestamp()
        second_dt = datetime.fromisoformat(second.replace("Z", "+00:00"))
        end = (second_dt + timedelta(seconds=1801)).isoformat().replace("+00:00", "Z")
        self.append("activity.started", {"activity_id": "second", "kind": "repair", "started_at": second,
            "reason": "Evidence justifies bounded owner repair"}, at=second)
        self.append("activity.finished", {"activity_id": "second", "finished_at": end,
            "outcome": "Honest close after cumulative ceiling"}, at=end)
        third = self.timestamp()
        self.append("activity.started", {"activity_id": "third", "kind": "diagnostic", "started_at": third,
            "reason": "Resume cannot reset elapsed usage"}, at=third, valid=False)
        self.cli("validate", self.flow)

    def test_recorded_lost_exit_never_satisfies_a_required_check(self):
        # Replay can verify declared receipts, not authenticate OS observations.
        # This scenario supplies a lost-exit receipt through the public append API.
        checks = [self.check("full", "full-suite"), self.check()]
        self.ready(checks=checks)
        started_at = self.timestamp()
        output = str(self.outside / "lost.log")
        self.append("command.started", {"run_id": "lost", "check_id": "full", "plan_id": "plan",
            "snapshot_id": self.current, "argv": checks[0]["argv"], "cwd": str(self.repo),
            "kind": "full-suite", "started_at": started_at, "output_path": output, "retry": None}, at=started_at)
        self.capture()
        after = self.current
        after_event = self.event("snapshot.captured")["id"]
        finished_at = self.timestamp()
        self.append("command.finished", {"run_id": "lost", "status": "unknown", "exit_status": None,
            "finished_at": finished_at, "after_snapshot_ref": after, "output_path": output,
            "evidence_refs": [after_event]}, at=finished_at)
        self.run_check("full", valid=False)
        target = self.run_check()
        coverage = self.coverage([target["run_id"]])
        review = self.review(coverage)
        self.terminal(review, coverage, valid=False)
        self.assertIsNone(next(e["data"]["exit_status"] for e in self.events()
            if e["type"] == "command.finished" and e["data"]["run_id"] == "lost"))

    def test_task_pause_blocks_spawn_until_explicit_resume(self):
        counter = self.outside / "paused-counter"
        self.ready(checks=[self.check(code=f"from pathlib import Path; Path({str(counter)!r}).write_text('ran')")])
        self.append("state.changed", {"status": "paused", "reason": "Operator pauses whole task", "authority_ref": "authority"})
        self.run_check(valid=False, reason=r"(?i)paused|running task|task.*running")
        self.assertFalse(counter.exists())
        self.assertFalse(any(e["type"] == "command.started" for e in self.events()))
        self.append("state.changed", {"status": "running", "reason": "Operator explicitly resumes task", "authority_ref": "authority"})
        self.assertEqual(self.run_check()["status"], "passed")
        self.assertEqual(counter.read_text(), "ran")

    def test_new_owner_handoff_requires_reintegration_before_shared_command(self):
        counter = self.outside / "integration-counter"
        self.ready(checks=[self.check(code=f"from pathlib import Path; Path({str(counter)!r}).write_text('ran')")])
        self.issue()
        route = self.route()
        self.handoff(route)
        self.run_check(valid=False, reason=r"(?i)integrat|writer|quiescen|paused")
        self.assertFalse(counter.exists())
        self.assertFalse(any(e["type"] == "command.started" for e in self.events()))
        self.integrate()
        self.assertEqual(self.run_check()["status"], "passed")
        self.assertEqual(counter.read_text(), "ran")

    def approved_change_cannot_complete(self, change, initial=None):
        """A semantic plan expansion must reject or invalidate old approval."""
        self.ready(roles=("worker",), **(initial or {}))
        run = self.run_check()
        rows = [{"scenario_id": scenario["id"], "run_ids": [run["run_id"]], "review_only_reason": None,
            "applicability": "current", "changed_paths": [], "reason": "Original approved mapping exercised"}
            for scenario in self.plan_data["scenarios"]]
        coverage = self.coverage([], rows)
        review = self.review(coverage)
        updated = copy.deepcopy(self.plan_data)
        updated["plan_id"] = "expanded-plan"
        change(updated)
        event = self.candidate("plan.recorded", updated)
        event_path = self.outside / "expanded-plan.json"
        event_path.write_text(json.dumps(event))
        before = self.flow.read_bytes()
        result = subprocess.run([sys.executable, "-B", str(CLI), "append", str(self.flow),
            "--event-file", str(event_path), "--repo", str(self.repo)], cwd=self.repo, text=True, capture_output=True)
        self.assertEqual(result.stderr, "")
        self.assertEqual(len(result.stdout.splitlines()), 1)
        payload = json.loads(result.stdout)
        self.assertIn(result.returncode, (0, 1), payload)
        if result.returncode == 1:
            self.assertEqual(self.flow.read_bytes(), before)
            self.assertRegex(payload.get("error", ""), r"(?i)plan|scenario|requirement|consumer|pending|role|redefin|immutable")
        else:
            self.terminal(review, coverage, valid=False)

    def test_plan_late_tester_invalidates_prior_approval(self):
        def expand(plan):
            plan.update(required_roles=["worker", "tester"], testing_decision="required", test_kinds=["integration"])
        self.approved_change_cannot_complete(expand)

    def test_plan_identity_only_update_preserves_equal_content_approval(self):
        self.ready()
        run = self.run_check()
        coverage = self.coverage([run["run_id"]])
        review = self.review(coverage)
        updated = copy.deepcopy(self.plan_data)
        updated["plan_id"] = "same-semantics-new-id"
        self.append("plan.recorded", updated)
        self.assertEqual(self.snapshot(self.flow)["snapshot_id"], self.current)
        self.terminal(review, coverage)
        self.cli("validate", self.flow, "--repo", self.repo)

    def test_plan_added_scenario_invalidates_prior_approval(self):
        def expand(plan):
            plan["scenarios"].append(self.scenario("s2", consumers=["second-handler"]))
            plan["checks"].append(self.check("second-target", code="print('second handler')",
                scenarios=["s2"], required=False))
        self.approved_change_cannot_complete(expand)

    def test_plan_pending_decision_invalidates_prior_approval(self):
        self.approved_change_cannot_complete(lambda plan: plan.update(testing_decision="pending", question="Does expanded scope require tests?"))

    def test_same_scenario_id_cannot_inherit_approval_for_extra_consumers(self):
        self.approved_change_cannot_complete(lambda plan: plan["scenarios"][0]["consumers"].append("new-handler"))

    def test_same_scenario_id_cannot_inherit_approval_for_extra_requirements(self):
        # Both requirements are already covered; this changes which contract
        # obligations the existing s1 scenario and its old approval represent.
        self.append("authority.recorded", self.authority_data(authority_id="expanded-authority",
            original_requirements={**self.authority_data()["original_requirements"],
                "R2": "New contract obligation"}), actor="operator")
        def expand(plan):
            plan["scenarios"][0]["requirement_ids"].append("R2")
        second = self.scenario("s2", consumers=["second-handler"])
        second["requirement_ids"] = ["R2"]
        self.approved_change_cannot_complete(expand, initial={"authority_ref": "expanded-authority",
            "scenarios": [self.scenario(), second], "checks": [self.check(scenarios=["s1", "s2"])]})

    def test_malformed_integration_submission_shapes_are_atomic_json_errors(self):
        self.ready()
        for submissions in (["worker-initial"], {"worker": 7, "tester": self.submissions["tester"]}):
            with self.subTest(submissions=submissions):
                event = self.candidate("integration.recorded", {"integration_id": f"bad-{self.sequence}",
                    "snapshot_id": self.current, "submissions": submissions})
                result = self.append_event(event, valid=False)
                self.assertRegex(result.get("error", ""), r"(?i)submission|mapping|object|string")

    def exhaust_budget(self):
        start = self.timestamp()
        end = (datetime.fromisoformat(start.replace("Z", "+00:00")) + timedelta(seconds=7201)).isoformat().replace("+00:00", "Z")
        self.append("activity.started", {"activity_id": "exhausted", "kind": "diagnostic", "started_at": start,
            "reason": "Actual cumulative diagnostic interval"}, at=start)
        self.append("activity.finished", {"activity_id": "exhausted", "finished_at": end,
            "outcome": "Honest close after ceiling"}, at=end)

    def test_exhausted_budget_blocks_owner_repair_handoff_but_allows_admin(self):
        self.ready()
        self.issue()
        route = self.route()
        self.exhaust_budget()
        event = self.candidate("handoff.recorded", {"handoff_id": "too-late", "recipient": "worker",
            "source_refs": [route], "summary": "Start owner repair", "disclosure_refs": []})
        result = self.append_event(event, valid=False)
        self.assertRegex(result.get("error", ""), r"(?i)budget|7200|120|exhaust|ceiling")
        self.append("metadata.corrected", {"target_event_id": self.event("activity.finished")["id"],
            "patch": {"note": "Honest administrative annotation"}, "reason": "No new diagnostic work"})
        self.cli("validate", self.flow)

    def test_exhausted_budget_blocks_first_late_role_assignment(self):
        self.plan()
        self.assign("worker")
        self.exhaust_budget()
        event = self.candidate("role.assigned", {"assignment_id": "assignment-tester", "role": "tester",
            "plan_id": "plan", "baseline_snapshot": self.baseline, "workspace": str(self.repo),
            "workspace_reason": None, "write_scope": ["tests"], "baseline_read_scope": ["src", "tests"], "commands": []})
        result = self.append_event(event, valid=False)
        self.assertRegex(result.get("error", ""), r"(?i)budget|7200|120|exhaust|ceiling")
        self.cli("validate", self.flow)

    def test_heavy_child_lifetime_lock_survives_runner_death_across_tasks(self):
        # Ignore only these fixture journals so sibling administrative appends
        # cannot mask lock admission with an unrelated snapshot freshness error.
        (self.repo / ".gitignore").write_text("/flow.md\n/second.md\n")
        started = self.outside / "orphan-started"
        release = self.outside / "orphan-release"
        finished = self.outside / "orphan-finished"
        competing = self.outside / "second-task-ran"
        child_code = ("import os, time; from pathlib import Path\n"
            "os.closerange(3, 65536)\n"
            f"Path({str(started)!r}).write_text(str(os.getpid()))\n"
            f"release=Path({str(release)!r})\n"
            "deadline=time.monotonic()+30\n"
            "while not release.exists() and time.monotonic()<deadline: time.sleep(0.01)\n"
            "assert release.exists(), 'test failed to release child'\n"
            f"Path({str(finished)!r}).write_text('finished')\n")
        self.ready(checks=[self.check("orphan", code=child_code)])
        first_flow, first_baseline, first_submissions = self.flow, self.baseline, self.submissions.copy()
        self.flow = self.repo / "second.md"
        self.flow_identity = "second"
        self.make_envelope(self.flow)
        self.append("flow.created", {"task_id": "second-task", "flow_id": "second", "schema_version": 6,
            "protocol_version": "6.0.0", "mode": "cycle", "inherited": None})
        self.append("authority.recorded", self.authority_data(), actor="operator")
        self.baseline = self.capture()["snapshot_id"]
        self.submissions = {}
        self.ready(checks=[self.check("competing", code=f"from pathlib import Path; Path({str(competing)!r}).write_text('ran')")])
        second_flow, second_baseline, second_submissions = self.flow, self.baseline, self.submissions.copy()
        self.flow, self.flow_identity, self.baseline, self.submissions = first_flow, "fixture", first_baseline, first_submissions
        self.integrate()  # Both immutable task bindings now exist.
        runner = subprocess.Popen([sys.executable, "-B", str(CLI), "run", str(first_flow), "--check", "orphan",
            "--repo", str(self.repo), "--output", str(self.outside / "orphan.log")], cwd=self.repo,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child_pid = None
        try:
            deadline = time.monotonic() + 10
            while not started.exists() and runner.poll() is None and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(started.exists(), "real child must start before killing runner")
            child_pid = int(started.read_text())
            runner.kill()
            runner.wait(timeout=5)
            os.kill(child_pid, 0)
            self.assertFalse(finished.exists())
            self.flow, self.flow_identity, self.baseline, self.submissions = second_flow, "second", second_baseline, second_submissions
            self.run_check("competing", valid=False, reason=r"(?i)lock|heavy|concurr")
            self.assertFalse(competing.exists(), "second task spawned while first child was alive")
        finally:
            release.write_text("release")
            if runner.poll() is None:
                runner.kill()
            runner.wait(timeout=5)
            if child_pid is None and started.exists():
                child_pid = int(started.read_text())
            if child_pid is not None:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    try:
                        os.kill(child_pid, 0)
                    except ProcessLookupError:
                        child_pid = None
                        break
                    time.sleep(0.01)
                if child_pid is not None:
                    try:
                        os.kill(child_pid, 9)
                    except ProcessLookupError:
                        pass
            runner.communicate(timeout=5)
        self.assertTrue(finished.exists(), "child must leave the handshake cleanly")
        self.flow, self.flow_identity, self.baseline, self.submissions = second_flow, "second", second_baseline, second_submissions
        self.integrate()
        self.assertEqual(self.run_check("competing")["status"], "passed")
        self.assertEqual(competing.read_text(), "ran")
