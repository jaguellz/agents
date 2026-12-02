from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "coop" / "flow_quality.py"


class QualityRepositoryFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.repo = Path(self.tempdir.name)
        self.outsidedir = tempfile.TemporaryDirectory()
        self.run_git("init", "-q")
        self.run_git("config", "user.email", "quality@example.test")
        self.run_git("config", "user.name", "quality")

    def tearDown(self) -> None:
        self.tempdir.cleanup()
        self.outsidedir.cleanup()

    def run_git(self, *args: str) -> None:
        subprocess.run(
            ["git", "-C", str(self.repo), *args],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def snapshot(self, flow: Path) -> dict:
        result = subprocess.run(
            [
                "python3",
                "-B",
                str(CLI),
                "snapshot",
                "--repo",
                str(self.repo),
                "--flow",
                str(flow),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(len(result.stdout.splitlines()), 1)
        return json.loads(result.stdout)["snapshot"]

    def entries(self, snapshot: dict) -> dict[str, dict]:
        return {entry["path"]: entry for entry in snapshot["entries"]}


class QualitySnapshotIntegrationTest(QualityRepositoryFixture):
    def test_captures_git_states_and_excludes_only_exact_flow(self) -> None:
        (self.repo / "staged.txt").write_text("old\n", encoding="utf-8")
        (self.repo / "unstaged.txt").write_text("old\n", encoding="utf-8")
        (self.repo / "deleted.txt").write_text("delete\n", encoding="utf-8")
        (self.repo / "mode.txt").write_text("mode\n", encoding="utf-8")
        (self.repo / "binary").write_bytes(b"\x00\x01\xff")
        flow = self.repo / ".agent-coop" / "flow.md"
        other_flow = self.repo / ".agent-coop" / "other.md"
        flow.parent.mkdir()
        flow.write_text("flow", encoding="utf-8")
        other_flow.write_text("other", encoding="utf-8")
        ignored = self.repo / "ignored.secret"
        ignored.write_text("secret", encoding="utf-8")
        (self.repo / ".gitignore").write_text("ignored.secret\n", encoding="utf-8")
        self.run_git("add", ".")
        self.run_git("commit", "-qm", "initial")

        (self.repo / "staged.txt").write_text("staged\n", encoding="utf-8")
        self.run_git("add", "staged.txt")
        (self.repo / "unstaged.txt").write_text("unstaged\n", encoding="utf-8")
        (self.repo / "deleted.txt").unlink()
        (self.repo / "untracked.bin").write_bytes(b"\x00\x80\xff")
        external = Path(self.outsidedir.name) / "quality-target"
        external.write_text("outside", encoding="utf-8")
        (self.repo / "external-link").symlink_to(external)
        (self.repo / "mode.txt").chmod(0o755)

        snapshot = self.snapshot(flow)
        entries = self.entries(snapshot)
        self.assertNotIn(".agent-coop/flow.md", entries)
        self.assertIn(".agent-coop/other.md", entries)
        self.assertNotIn("ignored.secret", entries)
        self.assertEqual(entries["staged.txt"]["status"]["index"], "M")
        self.assertEqual(entries["unstaged.txt"]["status"]["worktree"], "M")
        self.assertEqual(entries["deleted.txt"]["worktree"], None)
        self.assertEqual(entries["untracked.bin"]["status"], {"index": "?", "worktree": "?"})
        self.assertEqual(entries["external-link"]["worktree"]["kind"], "symlink")
        self.assertEqual(len(entries["external-link"]["worktree"]["digest"]), 64)
        self.assertEqual(entries["mode.txt"]["worktree"]["mode"], "100755")

    def test_repeated_capture_is_deterministic_and_changes_are_detected(self) -> None:
        tracked = self.repo / "tracked"
        tracked.write_text("same", encoding="utf-8")
        flow = self.repo / "flow"
        flow.write_text("flow", encoding="utf-8")
        self.run_git("add", "tracked", "flow")
        self.run_git("commit", "-qm", "initial")

        first = self.snapshot(flow)
        second = self.snapshot(flow)
        self.assertEqual(first, second)
        tracked.write_text("changed", encoding="utf-8")
        third = self.snapshot(flow)
        self.assertNotEqual(first["snapshot_id"], third["snapshot_id"])


class QualityFlowIntegrationTest(QualityRepositoryFixture):
    def setUp(self) -> None:
        super().setUp()
        (self.repo / "source.txt").write_text("initial\n", encoding="utf-8")
        self.run_git("add", "source.txt")
        self.run_git("commit", "-qm", "fixture")
        self.flow = self.repo / "flow.md"
        self.events = []
        self.mode = "cycle"
        self.status = "running"
        self.phase = "implementation"
        self.clock = 0
        self.begin()

    def add(self, kind: str, data: dict, actor: str = "conductor", refs=None) -> str:
        event_id = f"e{len(self.events) + 1}"
        at = (datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=self.clock)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.clock += 1
        self.events.append({"id": event_id, "type": kind, "at": at,
                            "actor": actor, "flow_id": "fixture", "refs": refs or [], "data": data})
        return event_id

    def begin(self, mode: str = "cycle") -> None:
        self.events = []
        self.clock = 0
        self.mode = mode
        self.status = "running"
        self.phase = "analysis" if mode == "analyze" else "implementation"
        self.add("flow.created", {"flow_id": "fixture", "schema_version": 3, "mode": mode, "lineage": None})
        self.add("authority.recorded", {"scope": "fixture", "requested_phases": {
            "analyze": ["analysis"], "execute": ["analysis", "implementation"],
            "review": ["analysis", "implementation", "review"],
            "cycle": ["analysis", "implementation", "review"]}[mode],
            "applicability": "new", "original_requirements": {"R1": "source behaves correctly"}}, refs=["e1"])
        self.write_flow()
        self.current_snapshot = self.snapshot(self.flow)
        self.add("snapshot.captured", self.current_snapshot, refs=["e2"])
        self.add("budget.recorded", {"limit_seconds": 7200, "warning_seconds": 5400, "accounted_through_action_seq": 0})

    def write_flow(self) -> None:
        headings = ["Request and authority", "Repository baseline", "Analysis", "Execution and verification",
                    "Review", "Fix rounds", "Final outcome"]
        body = "\n".join(f"## CF-{i:02d} {title}\n" for i, title in enumerate(headings, 1))
        self.flow.write_text(
            f"---\nprotocol: coop\nschema_version: 3\nartifact: flow\nflow_id: fixture\nmode: {self.mode}\n"
            f"phase: {self.phase}\nstatus: {self.status}\nrepository:\n  root: {self.repo}\n"
            f"  head_at_start: {getattr(self, 'current_snapshot', {}).get('head', {}).get('commit', 'pending')}\nlineage: null\n---\n"
            + body + "\n<!-- coop-events:v3 -->\n"
            + "\n".join(json.dumps(event) for event in self.events)
            + "\n<!-- /coop-events:v3 -->\n", encoding="utf-8")

    def validate(self, valid: bool = True, live: bool = False) -> dict:
        self.write_flow()
        args = ["python3", "-B", str(CLI), "validate", str(self.flow)]
        if live:
            args.extend(["--repo", str(self.repo)])
        result = subprocess.run(args, capture_output=True, text=True, cwd=self.repo)
        self.assertEqual(result.stderr, "", result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 1, result.stdout)
        payload = json.loads(result.stdout)
        self.assertEqual(result.returncode, 0 if valid else 1, payload)
        self.assertIs(payload["ok"], valid, payload)
        if not valid:
            self.assertIsInstance(payload["error"], str)
        return payload

    def record_phase(self, phase: str) -> str:
        return self.add("phase.recorded", {"phase": phase, "status": "completed", "evidence_refs": ["e2", "e3"]}, "analyst" if phase == "analysis" else "worker")

    def check(self, check_id: str = "check", exit_status: int = 0, snapshot_id=None) -> str:
        return self.add("verification.recorded", {"check_id": check_id,
            "snapshot_id": snapshot_id or self.current_snapshot["snapshot_id"],
            "command": "touch MUST_NOT_EXIST", "exit_status": exit_status,
            "performed_at": self.time_now()}, "worker", ["e3"])

    def time_now(self) -> str:
        return (datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=self.clock)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def review(self, review_id: str = "review", **overrides) -> str:
        data = {"review_id": review_id, "snapshot_id": self.current_snapshot["snapshot_id"],
                "verdict": "conformant", "finding_ids": [], "gap_ids": [], "performed_at": self.time_now(),
                "acceptance_matrix": {"R1": {"plan": "pass", "code": "pass", "evidence": "pass"}}}
        data.update(overrides)
        return self.add("review.recorded", data, "reviewer", ["e2", "e3"])

    def supervisor(self, triggers=None, issues=None, causes=None) -> str:
        return self.add("supervisor.recorded", {"trigger_refs": triggers or [], "issue_refs": issues or [],
            "cause_refs": causes or [], "diagnosis": {"confidence": "confirmed", "evidence_refs": [self.events[-1]["id"]],
            "summary": "fixture evidence assessed"}, "recommendations": [], "summary": "fixture summary"}, "supervisor")

    def complete(self, missing_phase=None) -> None:
        for phase in ("analysis", "implementation", "review"):
            if phase == missing_phase or (self.mode == "analyze" and phase != "analysis") or (self.mode == "execute" and phase == "review"):
                continue
            self.record_phase(phase)
        if self.mode != "analyze":
            self.check()
        if self.mode in {"cycle", "review"}:
            self.review()
        supervisor_id = self.supervisor()
        self.add("terminal.recorded", {"outcome": "complete", "snapshot_id": self.current_snapshot["snapshot_id"],
            "review_id": "review" if self.mode in {"cycle", "review"} else None,
            "verification_ids": [] if self.mode == "analyze" else ["check"], "issue_ids": [], "supervisor_id": supervisor_id})
        self.add("state.changed", {"from_status": "running", "to_status": "complete", "from_phase": self.phase,
            "to_phase": "complete", "reason": "mode gates satisfied"})
        self.status = "complete"
        self.phase = "complete"

    def test_snapshot_result_is_direct_event_payload_and_validation_reports_freshness(self) -> None:
        snapshot = self.current_snapshot
        canonical = json.dumps({key: snapshot[key] for key in ("head", "index", "entries")},
                               ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(snapshot["snapshot_id"], hashlib.sha256(canonical).hexdigest())
        self.assertEqual(snapshot["excluded_flow"], str(self.flow.resolve()))
        self.record_phase("analysis")
        structural = self.validate()
        live = self.validate(live=True)
        self.assertEqual(structural["validation_mode"], "structural")
        self.assertIs(structural["live_freshness"], False)
        self.assertEqual(live["validation_mode"], "live")
        self.assertIs(live["live_freshness"], True)
        self.assertFalse((self.repo / "MUST_NOT_EXIST").exists())
        self.assertEqual(self.snapshot(self.repo / "nested" / ".." / "flow.md"), snapshot)

    def test_mode_gates_and_completed_analysis_without_checks_or_review(self) -> None:
        for mode in ("analyze", "execute", "review", "cycle"):
            with self.subTest(mode=mode):
                self.begin(mode)
                self.complete()
                self.validate(live=True)
                self.assertFalse((self.repo / "MUST_NOT_EXIST").exists())
                for phase in {"analyze": ("analysis",), "execute": ("analysis", "implementation"),
                              "review": ("analysis", "implementation", "review"),
                              "cycle": ("analysis", "implementation", "review")}[mode]:
                    with self.subTest(missing_phase=phase):
                        self.begin(mode)
                        self.complete(missing_phase=phase)
                        self.validate(False)

    def test_completed_review_requires_no_verification_checks(self) -> None:
        for mode in ("review", "cycle", "execute"):
            with self.subTest(mode=mode):
                self.begin(mode)
                self.complete()
                self.events = [event for event in self.events if event["type"] != "verification.recorded"]
                terminal = next(event["data"] for event in self.events if event["type"] == "terminal.recorded")
                terminal["verification_ids"] = []
                self.validate(valid=mode == "review", live=True)

    def test_completion_rejects_failed_fabricated_or_incomplete_evidence(self) -> None:
        for defect in ("failed-check", "fabricated-check", "fabricated-review", "missing-supervisor", "matrix-plan-only",
                       "matrix-code-fail", "matrix-evidence-fail", "matrix-missing-requirement", "open-issue"):
            with self.subTest(defect=defect):
                self.begin()
                if defect == "open-issue":
                    self.open_issue()
                self.complete()
                terminal = next(e["data"] for e in self.events if e["type"] == "terminal.recorded")
                review = next(e["data"] for e in self.events if e["type"] == "review.recorded")
                if defect == "failed-check":
                    next(e["data"] for e in self.events if e["type"] == "verification.recorded")["exit_status"] = 1
                elif defect == "fabricated-check":
                    terminal["verification_ids"] = ["invented"]
                elif defect == "fabricated-review":
                    terminal["review_id"] = "invented"
                elif defect == "missing-supervisor":
                    terminal["supervisor_id"] = None
                elif defect == "matrix-plan-only":
                    review["acceptance_matrix"] = {"R1": {"plan": "pass"}}
                elif defect == "matrix-missing-requirement":
                    review["acceptance_matrix"] = {}
                elif defect.startswith("matrix-"):
                    review["acceptance_matrix"]["R1"][defect.split("-")[1]] = "fail"
                self.validate(False)

    def open_issue(self) -> str:
        event = self.add("issue.opened", {"issue_id": "issue", "symptom": "missing evidence", "requirement_ids": ["R1"], "evidence_refs": ["e3"]}, "reviewer")
        self.add("route.recorded", {"gap_id": "issue", "route": "evidence-collection", "owner": "worker", "reason": "collect current evidence"})
        return event

    def test_live_repository_edit_invalidates_until_fresh_evidence(self) -> None:
        self.complete()
        self.events = self.events[:-2]
        self.status = "running"
        self.phase = "implementation"
        self.validate(live=True)
        (self.repo / "source.txt").write_text("changed\n", encoding="utf-8")
        self.validate(False, live=True)
        self.validate()
        self.current_snapshot = self.snapshot(self.flow)
        self.add("snapshot.captured", self.current_snapshot)
        supervisor = self.supervisor()
        terminal = {"outcome": "complete", "snapshot_id": self.current_snapshot["snapshot_id"],
                    "review_id": "review", "verification_ids": ["check"], "issue_ids": [], "supervisor_id": supervisor}
        self.add("terminal.recorded", terminal)
        self.validate(False, live=True)
        self.events.pop()
        self.check("fresh-check")
        self.review("fresh-review")
        terminal = {**terminal, "review_id": "fresh-review", "verification_ids": ["fresh-check"],
                    "supervisor_id": self.supervisor()}
        self.add("terminal.recorded", terminal)
        self.add("state.changed", {"from_status": "running", "to_status": "complete", "from_phase": self.phase,
                                  "to_phase": "complete", "reason": "fresh evidence replaces historical evidence"})
        self.status = "complete"
        self.phase = "complete"
        self.validate(live=True)

    def test_failed_and_stale_checks_remain_history_with_fresh_terminal_selection(self) -> None:
        self.check("old-failed", 1)
        (self.repo / "source.txt").write_text("new snapshot\n", encoding="utf-8")
        self.current_snapshot = self.snapshot(self.flow)
        self.add("snapshot.captured", self.current_snapshot)
        self.complete()
        self.validate(live=True)

    def test_malformed_typed_graph_returns_single_json_error(self) -> None:
        for defect in ("self", "future", "unresolved", "wrong-type", "duplicate-entity", "missing-action-id"):
            with self.subTest(defect=defect):
                self.begin()
                if defect == "self":
                    self.events[-1]["refs"] = [self.events[-1]["id"]]
                elif defect == "future":
                    self.events[-1]["refs"] = ["e5"]
                    self.record_phase("analysis")
                elif defect == "unresolved":
                    self.events[-1]["refs"] = ["nonexistent"]
                elif defect == "wrong-type":
                    self.add("issue.updated", {"issue_id": "e3", "state": "open", "evidence_refs": ["e3"]})
                elif defect == "duplicate-entity":
                    self.check()
                    self.check()
                else:
                    self.add("action.started", {"kind": "repair", "action_seq": 1})
                self.validate(False)

    def test_causes_routes_and_issue_closure_require_typed_fresh_review(self) -> None:
        for defect in ("confidence", "cause-evidence", "route-owner", "fixed-without-review", "supervisor-rejection"):
            with self.subTest(defect=defect):
                self.begin()
                self.open_issue()
                if defect == "route-owner":
                    self.events[-1]["data"].pop("owner")
                elif defect in {"confidence", "cause-evidence"}:
                    self.add("cause.recorded", {"cause_id": "cause", "summary": "cause", "confidence": "certain" if defect == "confidence" else "confirmed",
                        "evidence_refs": ["invented"] if defect == "cause-evidence" else ["e3"]})
                else:
                    self.supervisor(issues=["issue"])
                    self.add("issue.updated", {"issue_id": "issue", "state": "fixed" if defect == "fixed-without-review" else "rejected", "evidence_refs": [self.events[-1]["id"]]}, "supervisor" if defect == "supervisor-rejection" else "conductor")
                self.validate(False)

    def attempt(self, attempt_id: str, progress=None) -> str:
        return self.add("attempt.recorded", {"attempt_id": attempt_id, "issue_refs": ["issue"],
            "hypothesis": "collect evidence", "action": "record existing observations", "input_snapshot": self.current_snapshot["snapshot_id"],
            "output_snapshot": self.current_snapshot["snapshot_id"], "evidence_refs": ["e3"],
            "progress_delta": progress or {"new_evidence_event_ids": [], "resolved_requirement_ids": [], "new_cause_ids": []}})

    def start(self, sequence: int = 1, kind: str = "repair") -> str:
        return self.add("action.started", {"action_id": f"action-{sequence}", "kind": kind, "action_seq": sequence}, "worker")

    def finish(self, duration: int, sequence: int = 1, kind: str = "repair") -> str:
        start = next(e for e in self.events if e["type"] == "action.started" and e["data"]["action_seq"] == sequence)
        finished = datetime.fromisoformat(start["at"].replace("Z", "+00:00")) + timedelta(seconds=duration)
        self.clock = int((finished - datetime(2026, 1, 1, tzinfo=finished.tzinfo)).total_seconds())
        event = self.add("action.finished", {"action_id": f"action-{sequence}", "kind": kind, "action_seq": sequence,
            "started_at": start["at"], "finished_at": self.time_now(), "duration_seconds": duration}, "worker", [start["id"]])
        self.add("budget.recorded", {"limit_seconds": 7200, "warning_seconds": 5400, "accounted_through_action_seq": sequence}, refs=[event])
        return event

    def change_state(self, status: str, authority=None) -> None:
        data = {"from_status": self.status, "to_status": status, "from_phase": self.phase,
                "to_phase": self.phase, "reason": "fixture transition"}
        if authority:
            data["authority_ref"] = authority
        self.add("state.changed", data)
        self.status = status

    def authority(self, extension=None) -> str:
        data = {"scope": "fixture", "requested_phases": ["analysis", "implementation", "review"],
                "applicability": "same scope", "original_requirements": {"R1": "source behaves correctly"}}
        if extension is not None:
            data.update(budget_extension_seconds=extension, budget_extension_authority="operator permits 100 additional seconds")
        return self.add("authority.recorded", data, "operator")

    def resume(self, reason: str, sequence: int, authority: str) -> None:
        self.add("resume.recorded", {"prior_state": reason, "reason": reason, "preserved_action_seq": sequence,
            "applicability": "same scope", "authority_ref": authority}, refs=[authority])
        self.change_state("running", authority)

    def test_progress_requires_real_new_evidence_and_supervisor_before_next_action(self) -> None:
        self.open_issue()
        attempt = self.attempt("zero")
        pending = self.validate()
        self.assertIn({"type": "supervisor.recorded", "trigger_refs": [attempt]}, pending["next_required"])
        self.start()
        self.validate(False)
        self.events.pop()
        self.supervisor([attempt], ["issue"])
        self.start()
        self.validate()
        for field, value in (("new_evidence_event_ids", "invented"), ("new_cause_ids", "invented"),
                             ("resolved_requirement_ids", "invented")):
            with self.subTest(field=field):
                self.begin()
                self.open_issue()
                progress = {"new_evidence_event_ids": [], "resolved_requirement_ids": [], "new_cause_ids": []}
                progress[field] = [value]
                self.attempt("fabricated", progress)
                self.validate(False)

    def test_duplicate_credited_evidence_is_zero_progress(self) -> None:
        self.open_issue()
        evidence = self.check()
        progress = {"new_evidence_event_ids": [evidence], "resolved_requirement_ids": [], "new_cause_ids": []}
        first = self.attempt("first", progress)
        self.events[-1]["data"]["evidence_refs"] = [evidence]
        self.assertEqual(self.validate()["next_required"], [])
        self.supervisor([first], ["issue"])
        second = self.attempt("second", progress)
        self.events[-1]["data"]["evidence_refs"] = [evidence]
        pending = self.validate()
        self.assertIn({"type": "supervisor.recorded", "trigger_refs": [second]}, pending["next_required"])
        self.start()
        self.validate(False)
        self.events.pop()
        self.supervisor([second], ["issue"])
        self.start()
        self.validate()

    def test_recurring_issue_and_review_conflict_require_later_supervisor(self) -> None:
        for trigger in ("recurrence", "conflict", "regression"):
            with self.subTest(trigger=trigger):
                self.begin()
                self.record_phase("analysis")
                self.record_phase("implementation")
                self.open_issue()
                if trigger == "recurrence":
                    evidence = self.check()
                    review = self.review(issue_dispositions={"issue": {"state": "fixed", "rationale": "verified", "evidence_refs": [evidence]}})
                    self.add("issue.updated", {"issue_id": "issue", "state": "fixed", "evidence_refs": [review]})
                    event = self.add("issue.updated", {"issue_id": "issue", "state": "recurred", "evidence_refs": ["e3"]})
                else:
                    self.review("first")
                    if trigger == "regression":
                        (self.repo / "source.txt").write_text("regressed", encoding="utf-8")
                        self.current_snapshot = self.snapshot(self.flow)
                        self.add("snapshot.captured", self.current_snapshot)
                    event = self.review("second", verdict="non-conformant", finding_ids=["issue"],
                        acceptance_matrix={"R1": {"plan": "pass", "code": "fail", "evidence": "pass"}})
                self.validate()
                self.start()
                self.validate(False)
                self.events.pop()
                self.supervisor([event], ["issue"])
                self.start()
                self.validate()

    def test_issue_dispositions_are_fresh_and_explicit(self) -> None:
        for disposition in ("fixed", "rejected"):
            with self.subTest(disposition=disposition):
                self.begin()
                self.record_phase("analysis")
                self.record_phase("implementation")
                self.open_issue()
                evidence = self.check()
                review = self.review(issue_dispositions={"issue": {"state": disposition, "rationale": "current evidence confirms disposition", "evidence_refs": [evidence]}})
                data = {"issue_id": "issue", "state": disposition, "evidence_refs": [review], "rationale": "current reviewer disposition"}
                if disposition == "rejected":
                    data["rejected_by_review_id"] = "review"
                self.add("issue.updated", data)
                self.validate(live=True)
                (self.repo / "source.txt").write_text(disposition, encoding="utf-8")
                self.current_snapshot = self.snapshot(self.flow)
                self.add("snapshot.captured", self.current_snapshot)
                self.add("issue.updated", data)
                self.validate(False)

    def test_budget_boundary_warning_and_exhaustion_action_admission(self) -> None:
        self.start()
        finish = self.finish(5400)
        self.validate()
        self.start(2)
        self.validate(False)
        self.events.pop()
        self.supervisor([finish])
        self.start(2)
        finish = self.finish(1800, 2)
        self.validate()
        self.start(3)
        self.validate(False)
        self.events.pop()
        self.supervisor([finish])
        self.change_state("budget-exhausted")
        self.validate()
        supervisor = self.supervisor()
        self.add("terminal.recorded", {"outcome": "blocked", "snapshot_id": self.current_snapshot["snapshot_id"],
            "review_id": None, "verification_ids": [], "issue_ids": [], "supervisor_id": supervisor})
        self.change_state("blocked")
        self.validate()

    def test_ongoing_action_can_cross_limit_and_budget_history_never_resets(self) -> None:
        self.start()
        finish = self.finish(7250)
        self.supervisor([finish])
        self.change_state("budget-exhausted")
        self.validate()
        self.add("budget.recorded", {"limit_seconds": 7200, "warning_seconds": 5400, "accounted_through_action_seq": 1})
        self.validate()
        self.start(2)
        self.validate(False)
        self.events.pop()
        self.events[-1]["data"]["limit_seconds"] = 14400
        self.validate(False)

    def test_explicit_budget_extension_resumes_with_preserved_usage(self) -> None:
        self.start()
        finish = self.finish(7200)
        self.supervisor([finish])
        self.change_state("budget-exhausted")
        self.validate()
        authority = self.authority(100)
        self.resume("budget-exhausted", 1, authority)
        self.start(2)
        self.finish(50, 2)
        payload = self.validate()
        self.assertEqual(payload["usage_seconds"], 7250)
        self.assertEqual(payload["effective_limit_seconds"], 7300)
        next(e for e in self.events if e["id"] == authority)["data"].pop("budget_extension_authority")
        self.validate(False)

    def test_resume_requires_new_operator_authority_and_preserves_history(self) -> None:
        self.change_state("awaiting-input")
        self.validate()
        saved = list(self.events)
        self.resume("awaiting-input", 0, "e2")
        self.validate(False)
        self.events = saved
        self.status = "awaiting-input"
        authority = self.authority()
        self.resume("awaiting-input", 0, authority)
        self.validate()
        self.assertEqual(self.events[:len(saved)], saved)

    def test_paused_resume_requires_matching_authority_and_transition(self) -> None:
        for reason in ("awaiting-input", "budget-exhausted"):
            with self.subTest(reason=reason):
                self.begin()
                sequence = 0
                if reason == "budget-exhausted":
                    self.start()
                    finished = self.finish(7200)
                    self.supervisor([finished])
                    sequence = 1
                self.change_state(reason)
                authority = self.authority(100) if reason == "budget-exhausted" else self.authority()
                self.resume(reason, sequence, authority)
                self.validate()

    def test_paused_resume_rejects_missing_stale_mismatched_and_reused_authority(self) -> None:
        for reason in ("awaiting-input", "budget-exhausted"):
            for defect in ("missing", "stale", "mismatched", "reused", "transition-before-resume", "duplicate-after-transition"):
                with self.subTest(reason=reason, defect=defect):
                    self.begin()
                    sequence = 0
                    if reason == "budget-exhausted":
                        self.start()
                        finished = self.finish(7200)
                        self.supervisor([finished])
                        sequence = 1
                    self.change_state(reason)
                    authority = self.authority(100) if reason == "budget-exhausted" else self.authority()
                    if defect == "transition-before-resume":
                        self.change_state("running", authority)
                    elif defect == "duplicate-after-transition":
                        self.resume(reason, sequence, authority)
                        self.validate()
                        self.add("resume.recorded", {"prior_state": reason, "reason": reason,
                            "preserved_action_seq": sequence, "applicability": "same scope",
                            "authority_ref": authority}, refs=[authority])
                        payload = self.validate(False)
                        self.assertEqual(payload["error"], "resume does not match paused state")
                    else:
                        resume_authority = "e2" if defect == "stale" else authority
                        if defect == "missing":
                            self.add("resume.recorded", {"prior_state": reason, "reason": reason,
                                "preserved_action_seq": sequence, "applicability": "same scope"})
                        else:
                            self.add("resume.recorded", {"prior_state": reason, "reason": reason,
                                "preserved_action_seq": sequence, "applicability": "same scope",
                                "authority_ref": resume_authority}, refs=[resume_authority])
                            transition_authority = self.authority(100) if defect == "mismatched" and reason == "budget-exhausted" else self.authority() if defect == "mismatched" else authority
                            self.change_state("running", transition_authority)
                            if defect == "reused":
                                self.status = reason
                                self.change_state("running", authority)
                    self.validate(False)

    def test_paused_resume_rejects_mismatched_applicability_with_valid_state_sequence_and_authority(self) -> None:
        for reason in ("awaiting-input", "budget-exhausted"):
            with self.subTest(reason=reason):
                self.begin()
                sequence = 0
                if reason == "budget-exhausted":
                    self.start()
                    finished = self.finish(7200)
                    self.supervisor([finished])
                    sequence = 1
                self.change_state(reason)
                authority = self.authority(100) if reason == "budget-exhausted" else self.authority()
                self.add("resume.recorded", {"prior_state": reason, "reason": reason,
                    "preserved_action_seq": sequence, "applicability": "different scope",
                    "authority_ref": authority}, refs=[authority])
                payload = self.validate(False)
                self.assertEqual(payload["error"], "resume applicability does not match authority")

    def test_action_pairs_enforce_actual_times_sequence_kind_and_duration(self) -> None:
        for defect in ("duration", "kind", "sequence", "start-time", "finish-time"):
            with self.subTest(defect=defect):
                self.begin()
                self.start()
                self.finish(60)
                finish = next(e["data"] for e in self.events if e["type"] == "action.finished")
                if defect == "duration":
                    finish["duration_seconds"] = 59
                elif defect == "kind":
                    finish["kind"] = "diagnostic"
                elif defect == "sequence":
                    finish["action_seq"] = 2
                elif defect == "start-time":
                    finish["started_at"] = "2026-01-01T00:00:00Z"
                else:
                    finish["finished_at"] = "2026-01-01T00:00:00Z"
                self.validate(False)

    def test_snapshot_preserves_index_and_ignores_content_unchanged_mtime(self) -> None:
        index = self.repo / ".git" / "index"
        before = index.read_bytes()
        first = self.snapshot(self.flow)
        source = self.repo / "source.txt"
        stamp = source.stat()
        os.utime(source, ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 1_000_000_000))
        second = self.snapshot(self.flow)
        self.assertEqual(first, second)
        self.assertEqual(index.read_bytes(), before)

    def test_insufficient_evidence_requires_route_and_allows_current_collection(self) -> None:
        self.record_phase("analysis")
        self.open_issue()
        self.review(verdict="insufficient-evidence", finding_ids=["issue"], gap_ids=["issue"],
                    acceptance_matrix={"R1": {"plan": "pass", "code": "fail", "evidence": "fail"}})
        self.check("collect-current")
        self.validate()
        route = next(e for e in self.events if e["type"] == "route.recorded")
        route["data"].pop("owner")
        self.validate(False)
        route["data"]["owner"] = "worker"
        self.events.remove(route)
        self.validate(False)

    def test_exhaustion_resume_without_extension_and_sequence_reset_are_rejected(self) -> None:
        self.start()
        finished = self.finish(7200)
        self.supervisor([finished])
        self.change_state("budget-exhausted")
        saved = list(self.events)
        authority = self.authority()
        self.resume("budget-exhausted", 1, authority)
        self.validate(False)
        self.events = saved
        self.status = "budget-exhausted"
        authority = self.authority(100)
        self.resume("budget-exhausted", 0, authority)
        self.validate(False)

    def test_terminal_review_must_follow_completed_implementation(self) -> None:
        self.begin("cycle")
        self.record_phase("analysis")
        early = self.review("early")
        self.record_phase("implementation")
        self.check()
        supervisor = self.supervisor()
        self.add("terminal.recorded", {"outcome": "complete", "snapshot_id": self.current_snapshot["snapshot_id"],
            "review_id": "early", "verification_ids": ["check"], "issue_ids": [], "supervisor_id": supervisor})
        self.validate(False)
        self.events.pop()
        final = self.review("final")
        self.record_phase("review")
        supervisor = self.supervisor()
        self.add("terminal.recorded", {"outcome": "complete", "snapshot_id": self.current_snapshot["snapshot_id"],
            "review_id": "final", "verification_ids": ["check"], "issue_ids": [], "supervisor_id": supervisor})
        self.add("state.changed", {"from_status": "running", "to_status": "complete", "from_phase": self.phase,
            "to_phase": "complete", "reason": "final review follows implementation"})
        self.status = "complete"
        self.phase = "complete"
        self.validate(live=True)
        self.assertNotEqual(early, final)

    def test_single_phase_continuation_requires_matching_fresh_resume(self) -> None:
        self.begin("analyze")
        self.complete()
        authority = self.add("authority.recorded", {"scope": "continuation", "requested_phases": ["analysis", "implementation"],
            "applicability": "same scope", "original_requirements": {"R1": "source behaves correctly"}}, "operator")
        self.add("resume.recorded", {"prior_state": "complete", "reason": "continuation", "preserved_action_seq": 0,
            "applicability": "same scope", "authority_ref": authority}, "conductor", [authority])
        self.add("state.changed", {"from_status": "complete", "to_status": "running", "from_phase": "complete",
            "to_phase": "implementation", "reason": "continuation", "authority_ref": authority})
        self.record_phase("implementation")
        self.check()
        supervisor = self.supervisor()
        self.add("terminal.recorded", {"outcome": "complete", "snapshot_id": self.current_snapshot["snapshot_id"],
            "review_id": None, "verification_ids": ["check"], "issue_ids": [], "supervisor_id": supervisor})
        self.add("state.changed", {"from_status": "running", "to_status": "complete", "from_phase": "implementation",
            "to_phase": "complete", "reason": "continuation complete"})
        self.status = "complete"
        self.phase = "complete"
        self.validate(live=True)

    def test_running_phase_change_remains_valid_without_resume(self) -> None:
        self.begin("analyze")
        self.add("state.changed", {"from_status": "running", "to_status": "running",
            "from_phase": "analysis", "to_phase": "analysis", "reason": "ordinary phase update"})
        self.validate()

    def test_continuation_rejects_missing_stale_mismatched_and_cycle_resume(self) -> None:
        for defect in ("missing", "stale", "mismatched", "cycle"):
            with self.subTest(defect=defect):
                self.begin("cycle" if defect == "cycle" else "analyze")
                self.complete()
                if defect == "missing":
                    self.add("state.changed", {"from_status": "complete", "to_status": "running", "from_phase": "complete",
                        "to_phase": "implementation", "reason": "continuation", "authority_ref": "e2"})
                else:
                    authority = self.authority()
                    transition_authority = authority
                    if defect == "mismatched":
                        transition_authority = self.authority()
                    if defect == "stale":
                        resume_authority = "e2"
                    else:
                        resume_authority = authority
                    self.add("resume.recorded", {"prior_state": "complete", "reason": "continuation", "preserved_action_seq": 0,
                        "applicability": "same scope", "authority_ref": resume_authority}, "conductor", [resume_authority])
                    if defect != "mismatched":
                        transition_authority = resume_authority
                    self.add("state.changed", {"from_status": "complete", "to_status": "running", "from_phase": "complete",
                        "to_phase": "implementation", "reason": "continuation", "authority_ref": transition_authority})
                self.validate(False)

    def test_issue_disposition_must_follow_recurrence_boundary(self) -> None:
        self.begin("cycle")
        self.record_phase("analysis")
        self.record_phase("implementation")
        self.open_issue()
        evidence = self.check()
        review = self.review(issue_dispositions={"issue": {"state": "fixed", "rationale": "verified", "evidence_refs": [evidence]}})
        self.add("issue.updated", {"issue_id": "issue", "state": "fixed", "evidence_refs": [review]})
        recurrence = self.add("issue.updated", {"issue_id": "issue", "state": "recurred", "evidence_refs": ["e3"]})
        self.supervisor([recurrence], ["issue"])
        self.add("issue.updated", {"issue_id": "issue", "state": "fixed", "evidence_refs": [review]})
        self.validate(False)
        self.events.pop()
        fresh = self.review("fresh", issue_dispositions={"issue": {"state": "fixed", "rationale": "rechecked", "evidence_refs": ["e3"]}})
        self.add("issue.updated", {"issue_id": "issue", "state": "fixed", "evidence_refs": [fresh]})
        self.validate()

    def test_new_cause_ids_alone_do_not_create_progress(self) -> None:
        self.open_issue()
        for number in (1, 2):
            evidence = self.add("cause.recorded", {"cause_id": f"cause-{number}", "summary": "same diagnostic result",
                "confidence": "confirmed", "evidence_refs": ["e3"]}, "supervisor")
            attempt = self.attempt(f"attempt-{number}", {"new_evidence_event_ids": [evidence],
                "resolved_requirement_ids": [], "new_cause_ids": [f"cause-{number}"]})
            self.events[-1]["data"]["evidence_refs"] = [evidence]
            pending = self.validate()["next_required"]
            if number == 1:
                self.assertEqual(pending, [])
            else:
                self.assertIn({"type": "supervisor.recorded", "trigger_refs": [attempt]}, pending)

    def test_typed_cause_confidence_preserves_evidence_links(self) -> None:
        self.open_issue()
        for confidence in ("confirmed", "probable", "unknown"):
            with self.subTest(confidence=confidence):
                self.add("cause.recorded", {"cause_id": f"cause-{confidence}", "summary": "diagnostic result",
                    "confidence": confidence, "evidence_refs": ["e3"]}, "supervisor")
                self.validate()

    def test_finished_action_derives_usage_before_checkpoint_and_blocks_new_start(self) -> None:
        self.start()
        finish = self.finish(7200)
        checkpoint = self.events.pop()
        payload = self.validate()
        self.assertEqual(payload["usage_seconds"], 7200)
        self.assertIn({"type": "supervisor.recorded", "trigger_refs": [finish]}, payload["next_required"])
        self.assertTrue(any(item["type"] == "budget.recorded" for item in payload["next_required"]))
        self.supervisor([finish])
        self.start(2)
        self.validate(False)
        self.events.pop()
        checkpoint["id"] = f"e{len(self.events) + 1}"
        checkpoint["at"] = self.time_now()
        self.events.append(checkpoint)
        self.change_state("budget-exhausted")
        self.validate()


if __name__ == "__main__":
    unittest.main()
