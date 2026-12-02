from __future__ import annotations

import ast
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).parent.parent
SKILLS_PATH = ROOT / "skills"
PROTOCOL_PATH = SKILLS_PATH / "coop-plan" / "references" / "protocol.md"
LEGACY_PROTOCOL_PATH = SKILLS_PATH / "coop-plan" / "references" / "protocol-v1.md"
SKILL_PATHS = {
    name: SKILLS_PATH / name / "SKILL.md"
    for name in ("coop-plan", "coop-execute", "coop-review", "coop-cycle")
}
MAKE_CODE_REVIEW_PATH = SKILLS_PATH / "make-code-review" / "SKILL.md"


def parse_yaml_scalar(value: str):
    if not value:
        raise ValueError("missing scalar")
    if value[0] in {'"', "'"}:
        parsed = ast.literal_eval(value)
        if not isinstance(parsed, str):
            raise ValueError("quoted scalar must be a string")
        return parsed
    if value == "true":
        return True
    if value == "false":
        return False
    if value == "null":
        return None
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        return [] if not inner else [parse_yaml_scalar(item.strip()) for item in inner.split(",")]
    if value[0] in "[{" or value[-1] in "]}":
        raise ValueError(f"unsupported scalar: {value}")
    return value


def parse_yaml_mapping(lines, index, indent):
    result = {}
    while index < len(lines) and lines[index][0] == indent:
        content = lines[index][1]
        if content.startswith("- "):
            break
        if ":" not in content:
            raise ValueError(f"mapping entry has no colon: {content}")
        key, value = content.split(":", 1)
        if not key or key in result:
            raise ValueError(f"invalid or duplicate key: {key}")
        value = value.strip()
        index += 1
        if value:
            result[key] = parse_yaml_scalar(value)
            continue
        if index >= len(lines) or lines[index][0] != indent + 2:
            raise ValueError(f"missing nested value for: {key}")
        result[key], index = parse_yaml_node(lines, index, indent + 2)
    return result, index


def parse_yaml_list(lines, index, indent):
    result = []
    while index < len(lines) and lines[index][0] == indent:
        content = lines[index][1]
        if not content.startswith("- "):
            break
        item = content[2:].strip()
        index += 1
        if ":" not in item:
            result.append(parse_yaml_scalar(item))
            continue
        key, value = item.split(":", 1)
        if not key:
            raise ValueError("list mapping has an empty key")
        entry = {key: parse_yaml_scalar(value.strip())}
        if index < len(lines) and lines[index][0] == indent + 2:
            remainder, index = parse_yaml_mapping(lines, index, indent + 2)
            if set(entry) & set(remainder):
                raise ValueError("duplicate list mapping key")
            entry.update(remainder)
        result.append(entry)
    return result, index


def parse_yaml_node(lines, index, indent):
    if lines[index][0] != indent:
        raise ValueError("unexpected indentation")
    if lines[index][1].startswith("- "):
        return parse_yaml_list(lines, index, indent)
    return parse_yaml_mapping(lines, index, indent)


def parse_yaml_subset(document: str):
    raw_lines = document.splitlines()
    if len(raw_lines) < 3 or raw_lines[0] != "---" or raw_lines[-1] != "---":
        raise ValueError("expected YAML document delimiters")
    lines = []
    for raw_line in raw_lines[1:-1]:
        if not raw_line.strip():
            continue
        if "\t" in raw_line:
            raise ValueError("tabs are not supported")
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if indent % 2:
            raise ValueError("indentation must use two-space levels")
        lines.append((indent, raw_line[indent:]))
    parsed, index = parse_yaml_node(lines, 0, 0)
    if index != len(lines):
        raise ValueError("unparsed YAML content")
    return parsed


class CoopProtocolContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.protocol = PROTOCOL_PATH.read_text(encoding="utf-8")
        cls.legacy_protocol = LEGACY_PROTOCOL_PATH.read_text(encoding="utf-8")
        cls.skills = {
            name: path.read_text(encoding="utf-8")
            for name, path in SKILL_PATHS.items()
        }
        cls.make_code_review = MAKE_CODE_REVIEW_PATH.read_text(encoding="utf-8")

    def flow_example(self) -> str:
        match = re.search(
            r"<!-- coop-example: flow -->\n```yaml\n(.*?)```",
            self.protocol,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        return match.group(1)

    def test_flow_example_parses_and_has_typed_schema_v2_fields(self) -> None:
        flow = parse_yaml_subset(self.flow_example())

        self.assertEqual(
            set(flow),
            {
                "protocol",
                "schema_version",
                "artifact",
                "task",
                "flow_id",
                "mode",
                "phase",
                "status",
                "fix_round",
                "max_fix_rounds",
                "created_at",
                "updated_at",
                "conductor",
                "repository",
                "required_skills",
                "requested_phases",
            },
        )
        self.assertEqual(flow["schema_version"], 2)
        self.assertEqual(flow["artifact"], "flow")
        self.assertEqual(flow["flow_id"], "20260922T120000Z-cycle")
        self.assertEqual(flow["mode"], "cycle")
        self.assertEqual(flow["phase"], "analysis")
        self.assertEqual(flow["status"], "running")
        self.assertEqual(flow["fix_round"], 0)
        self.assertEqual(flow["max_fix_rounds"], 2)
        self.assertIs(flow["repository"]["dirty_at_start"], True)
        self.assertEqual(
            flow["repository"]["dirty_paths_at_start"],
            [{"path": "internal/example.go", "status": "modified"}],
        )
        self.assertEqual(flow["conductor"]["harness"], "harness-name")
        self.assertEqual(flow["required_skills"], ["make-code-review"])
        self.assertEqual(
            flow["requested_phases"],
            ["analysis", "implementation", "review"],
        )
        self.assertRegex(
            self.protocol,
            r"Allowed `mode` values are `analyze`, `execute`, `review`, and `cycle`",
        )

    def test_flow_has_one_canonical_section_per_responsibility(self) -> None:
        headings = re.findall(r"(?m)^## (CF-\d\d [^\n]+)$", self.protocol)

        self.assertEqual(
            headings,
            [
                "CF-01 Request and authority",
                "CF-02 Repository baseline",
                "CF-03 Analysis",
                "CF-04 Execution and verification",
                "CF-05 Review",
                "CF-06 Fix rounds",
                "CF-07 Final outcome",
            ],
        )

    def test_phase_transitions_and_terminal_states_are_explicit(self) -> None:
        for transition in (
            "analysis -> implementation -> review -> complete",
            "analysis -> complete",
            "implementation -> complete",
            "review -> complete",
            "complete -> implementation",
            "complete -> review",
            "review -> fix -> review",
            "analysis -> blocked | failed",
            "implementation -> blocked | failed",
            "fix -> blocked | failed",
        ):
            with self.subTest(transition=transition):
                self.assertIn(transition, self.protocol)
        self.assertIn("terminal status `complete`, `blocked`, or `failed`", self.protocol)

    def test_completed_single_phase_flow_can_reopen_in_order(self) -> None:
        reachable_path = (
            "analysis -> complete -> implementation -> complete -> review -> complete"
        )

        self.assertIn(reachable_path, self.protocol)
        self.assertIn(
            "`complete -> implementation` is valid only for a completed analysis-only flow",
            self.protocol,
        )
        self.assertIn(
            "`complete -> review` is valid only when trustworthy completed analysis and execution/verification records exist",
            self.protocol,
        )
        self.assertIn(
            "review request without execution evidence is an invalid skip",
            self.protocol,
        )

    def test_reopen_preserves_history_and_uses_current_request_authority(self) -> None:
        for marker in (
            "new current operator request to continue, execute, or review",
            "supplies the flow path once",
            "appends a new authority and handoff record to `CF-01`",
            "prior authority records are immutable",
            "extends `requested_phases` by appending the target without deleting, reordering, or duplicating",
            "sets top-level `status: running`",
            "sets `phase: implementation` or `phase: review`",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.protocol)

    def test_conductor_is_only_flow_writer_and_phases_are_fresh(self) -> None:
        self.assertIn("conductor creates the file and is its only writer", self.protocol)
        self.assertIn("context-isolated `analyst`", self.protocol)
        self.assertIn("context-isolated `worker`", self.protocol)
        self.assertIn("context-isolated read-only `reviewer`", self.protocol)
        self.assertIn('fork_turns="none"', self.protocol)
        self.assertIn("equivalent no-history launch", self.protocol)
        v5 = (SKILLS_PATH / "coop-plan" / "references" / "protocol-v5.md").read_text(encoding="utf-8")
        for event in ("testing.decided", "role.assigned", "handoff.recorded", "disclosure.recorded"):
            self.assertIn(event, v5)
        for field in ("write_scope", "baseline_read_scope", "source_refs", "disclosure_refs"):
            self.assertIn(field, v5)
        self.assertIn("does not rewrite the original execution record", self.protocol)

    def test_direct_cycle_request_authorizes_all_phases(self) -> None:
        self.assertIn("direct imperative full-cycle request authorizes", self.protocol)
        self.assertIn("Phase transition itself never requires another operator confirmation", self.protocol)
        self.assertIn("operator never needs to repeat `flow_id`, revision, or a literal path", self.protocol)

    def test_operator_questions_are_limited_to_material_stops(self) -> None:
        stop_section = re.search(
            r"(?ms)^## Stop conditions\n(.*?)(?=^## |\Z)", self.protocol
        )
        self.assertIsNotNone(stop_section)
        content = stop_section.group(1)
        for condition in (
            "material ambiguity",
            "scope or acceptance expansion",
            "new product decision",
            "dependency",
            "closed domain value",
            "breaking change",
            "unauthorized destructive or external mutation",
            "meaningful drift",
            "unavailable capability",
            "instruction conflict",
        ):
            with self.subTest(condition=condition):
                self.assertIn(condition, content)
        self.assertIn("in-scope review fixes are not stop conditions", content)

    def test_material_stop_taxonomy_is_consistent_across_active_documents(self) -> None:
        main = (ROOT / "MAIN.md").read_text(encoding="utf-8")
        canonical = (SKILLS_PATH / "coop-plan/references/protocol-v8.md").read_text(encoding="utf-8")
        taxonomy = {
            "material ambiguity": r"material ambigu(?:ity|ities)",
            "scope or acceptance expansion": (
                r"scope\s*(?:/|or|and)\s*acceptance\s+(?:expansions?|changes?)"
                r"|expanded\s+scope\s*(?:/|or|and)\s*acceptance"
            ),
            "new product decision": r"(?:new )?product decisions?",
            "dependency": r"dependenc(?:y|ies)",
            "closed domain value": r"closed domain values?",
            "breaking change": r"breaking changes?",
            "unauthorized destructive or external mutation": (
                r"unauthori[sz]ed destructive\s*(?:/|or|and)\s*external mutations?"
            ),
            "meaningful drift": r"meaningful drift",
            "unavailable capability": r"(?:unavailable|missing) capabilit(?:y|ies)",
            "instruction conflict": r"instruction conflicts?",
        }
        # Common policy is authoritative; skills need not duplicate its taxonomy.
        for name, content in (("active policy", main + "\n" + canonical),):
            for condition, pattern in taxonomy.items():
                with self.subTest(document=name, condition=condition):
                    self.assertRegex(content, "(?i)" + pattern)
            # Task selection remains a stop when active contexts cannot be
            # distinguished; neither the noun nor a literal path is prescribed.
            contexts = r"active\s+(?:task\s+)?(?:contexts?|flows?|tasks?)"
            ambiguous = (
                r"indistinguishable|ambiguous|cannot be distinguished"
                r"|no (?:flow|task) path (?:was )?supplied"
            )
            self.assertRegex(
                content,
                rf"(?i)(?:{ambiguous})[^.\n]{{0,100}}{contexts}"
                rf"|{contexts}[^.\n]{{0,100}}(?:{ambiguous})",
            )
        for name, content in self.skills.items():
            with self.subTest(skill=name):
                self.assertIn("protocol-v8.md", content)
                self.assertNotRegex(content, r"(?i)ask.*which.*(?:ordinary|in.scope).*finding.*fix")

    def test_active_documents_do_not_require_manual_finding_approval(self) -> None:
        documents = [self.protocol, self.make_code_review, *self.skills.values()]
        forbidden = (
            "Ask the operator which ordinary in-scope findings to fix",
            "asks which to fix",
            "operator-selected fixes",
            "manually approve findings",
            "wait for operator approval of findings",
        )

        for content in documents:
            for phrase in forbidden:
                self.assertNotIn(phrase, content)

    def test_review_is_combined_and_active_fix_rounds_have_no_fixed_count(self) -> None:
        self.assertIn("must invoke `$make-code-review`", self.protocol)
        self.assertIn("conformance to every acceptance criterion", self.protocol)
        self.assertIn("There is no separate execution review and conformance review", self.protocol)
        self.assertIn("`auto-fixable` or `material-stop`", self.protocol)
        self.assertIn("Allow at most two automatic fix rounds", self.protocol)
        self.assertIn("Do not ask the operator which ordinary in-scope findings to fix", self.protocol)
        active_v3 = [self.skills["coop-plan"], self.skills["coop-execute"], self.skills["coop-review"], self.skills["coop-cycle"]]
        for content in active_v3:
            self.assertNotRegex(content, r"(?i)(?:up to|at most|max(?:imum)?)\s+two\s+(?:automatic\s+)?fix")

    def test_historical_budgets_and_current_evidence_based_continuation(self) -> None:
        v3 = (SKILLS_PATH / "coop-plan/references/protocol-v3.md").read_text(encoding="utf-8")
        v4 = (SKILLS_PATH / "coop-plan/references/protocol-v4.md").read_text(encoding="utf-8")
        self.assertIn("7200 seconds, warning at 5400", v4)
        self.assertIn("supervisor", v4)
        self.assertIn("budget", v3)
        self.assertIn("supervisor", v3)
        canonical = (SKILLS_PATH / "coop-plan/references/protocol-v8.md").read_text(encoding="utf-8")
        for concept in (
            r"no (?:default )?(?:overall |task )?(?:wall.clock|time).*(?:cap|limit|budget)",
            r"evidence", r"falsifiable.*hypothesis", r"useful.*(?:result|step)",
            r"recurr", r"oscillat|A.to.B.to.A",
            r"(?:no|neither).*?(?:progress|stagnation)",
            r"(?:no|without).*?useful.*?operator|operator.*?(?:no|without).*?useful",
        ):
            self.assertRegex(canonical, "(?is)" + concept)
        self.assertRegex(canonical, r"(?is)supervisor.*advis|advis.*supervisor")
        for name in ("coop-review", "coop-cycle"):
            self.assertIn("protocol-v8.md", self.skills[name])
        self.assertRegex(canonical, r"(?i)historical|archive|legacy")

    def test_v3_resume_sequence_and_pause_authority_link_are_explicit(self) -> None:
        v3 = (SKILLS_PATH / "coop-plan/references/protocol-v3.md").read_text(encoding="utf-8")
        lowered = v3.lower()
        for marker in ("new authority", "prior_state: complete", "complete` to `running`", "ordinary `running` to `running`"):
            self.assertIn(marker, lowered)
        self.assertIn("Awaiting-input and", v3)
        self.assertIn("matching applicability", v3)
        self.assertIn("protocol-v8.md", self.skills["coop-plan"])
        canonical = (SKILLS_PATH / "coop-plan/references/protocol-v8.md").read_text(encoding="utf-8")
        self.assertRegex(canonical, r"(?i)historical|legacy")
        self.assertRegex(canonical, r"(?i)historical|archive|legacy")

    def test_companion_skills_use_safe_canonical_references(self) -> None:
        canonical_path = "$HOME/.agents/skills/coop-plan/references/protocol-v8.md"
        for name, content in self.skills.items():
            with self.subTest(skill=name):
                self.assertIn(canonical_path, content)
                self.assertNotIn("~/.config", content)
                self.assertNotIn("../", content)
                self.assertNotIn("$coop-protocol", content)
                refs = re.findall(r"\$HOME/\.agents/(skills/[A-Za-z0-9_./-]+\.md)", content)
                self.assertTrue(refs)
                for reference in refs:
                    self.assertTrue((ROOT / reference).is_file(), reference)
        canonical = (SKILLS_PATH / "coop-plan/references/protocol-v8.md").read_text(encoding="utf-8")
        for filename in ("protocol-v1.md", "protocol.md", "protocol-v3.md", "protocol-v4.md", "protocol-v5.md"):
            self.assertTrue((SKILLS_PATH / "coop-plan/references" / filename).is_file())

    def test_cycle_uses_fresh_blind_pair_and_reviewer_without_approval_gates(self) -> None:
        cycle = self.skills["coop-cycle"]
        self.assertIn("protocol-v8.md", cycle)
        common = (ROOT / "MAIN.md").read_text(encoding="utf-8") + "\n" + (SKILLS_PATH / "coop-plan/references/protocol-v8.md").read_text(encoding="utf-8")
        composed = cycle + "\n" + common
        self.assertRegex(composed, r"(?is)(?:every|each|all).*phase.*(?:fresh|no.history)|(?:fresh|no.history).*(?:every|each|all).*phase")
        self.assertIn('fork_turns="none"', composed)
        self.assertRegex(composed, r"(?i)no.history")
        self.assertRegex(composed, r"(?is)shared.*workspace|workspace.*shared")
        self.assertRegex(composed, r"(?is)conductor.*(?:testing.*decid|decid.*test)|(?:testing.*decid|decid.*test).*conductor")
        self.assertRegex(composed, r"(?is)baseline.*immutable|immutable.*baseline")
        self.assertRegex(composed, r"(?is)(?:never|no |not|forbid).*(?:sibling|worker/tester).*(?:read|contact)|(?:sibling|worker/tester).*(?:never|no |not|forbid).*(?:read|contact)")
        self.assertRegex(composed, r"(?is)read.only.*reviewer|reviewer.*read.only")
        self.assertRegex(composed, r"(?is)(?:bounded|sanitized|scoped).*handoff|handoff.*(?:bounded|sanitized|scoped)")
        self.assertRegex(composed, r"(?is)authoriz.*(?:phase|in.scope)|(?:phase|in.scope).*authoriz")
        self.assertNotIn("wait for an explicit next request", cycle)

    def test_legacy_schema_v1_is_retained_and_dispatched(self) -> None:
        self.assertTrue(LEGACY_PROTOCOL_PATH.exists())
        self.assertIn("schema version 1", self.legacy_protocol)
        self.assertIn("artifact: plan", self.legacy_protocol)
        self.assertIn("artifact: execution", self.legacy_protocol)
        self.assertIn("artifact: review", self.legacy_protocol)
        self.assertIn("protocol-v1.md", self.protocol)
        canonical = (SKILLS_PATH / "coop-plan/references/protocol-v8.md").read_text(encoding="utf-8")
        self.assertRegex(canonical, r"(?i)historical|archive|legacy")
        for content in self.skills.values():
            self.assertIn("protocol-v8.md", content)

    def test_review_skill_routes_in_scope_fixes_without_operator_selection(self) -> None:
        review = self.make_code_review

        self.assertRegex(review, r"(?i)auto.fixable|in.scope")
        self.assertRegex(review, r"(?i)material.stop|material.*(?:ambiguity|decision)")
        self.assertRegex(review, r"(?is)conductor.*(?:route|repair|fix)|(?:route|repair|fix).*conductor")
        self.assertNotIn("asks which to fix", review)
        self.assertNotIn("operator-selected fixes", review)


class CoopRoleContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.main = (ROOT / "MAIN.md").read_text(encoding="utf-8")
        cls.common = cls.main + "\n" + (
            SKILLS_PATH / "coop-plan/references/protocol-v8.md"
        ).read_text(encoding="utf-8")
        cls.prompts = {
            role: (ROOT / "agents" / "prompts" / f"{role}.md").read_text(
                encoding="utf-8"
            )
            for role in ("analyst", "conductor", "worker", "tester", "reviewer", "supervisor")
        }

    def test_roles_keep_flow_writes_and_task_writes_separate(self) -> None:
        # Procedural ownership may live in the mandatory linked contract.
        self.assertRegex(self.common, r"(?is)conductor.*only.*(?:task.note|journal|flow).*writ|only.*conductor.*(?:task.note|journal|flow)")
        self.assertRegex(self.common, r"(?is)worker.*(?:alone|only).*edit|only.*worker.*edit")
        self.assertRegex(self.prompts["worker"], r"(?is)(?:never|not|no).*edit.*(?:task.note|flow|journal)")
        self.assertRegex(self.prompts["analyst"], r"(?i)read.only|without editing task files")
        self.assertRegex(self.prompts["reviewer"], r"(?i)read.only")
        self.assertRegex(self.common, r"(?is)shared.*workspace|workspace.*shared")
        tester = self.prompts["tester"]
        self.assertIn("baseline", tester)
        self.assertIn("conductor", tester)
        self.assertRegex(tester, r"(?is)(?:repair|submission).*(?:sibling|other role|each other)|(?:sibling|other role|each other).*(?:repair|submission)")
        self.assertRegex(tester, r"(?is)(?:must not|never|do not|prohibit|forbid|cannot).*(?:read|inspect|access)")
        supervisor = self.prompts["supervisor"]
        for marker in ("pending", "recall", "receipt"):
            self.assertIn(marker, supervisor)

    def test_conductor_carries_authority_across_fresh_phases(self) -> None:
        conductor = self.prompts["conductor"]
        composed = conductor + "\n" + self.common
        self.assertRegex(composed, r"(?is)authorit.*(?:phase|fresh)|(?:phase|fresh).*authorit")
        self.assertIn('fork_turns="none"', composed)
        self.assertRegex(composed, r"(?i)no.history")
        self.assertRegex(composed, r"(?is)(?:every|each|all).*phase.*(?:fresh|no.history)|(?:fresh|no.history).*(?:every|each|all).*phase")
        self.assertRegex(composed, r"(?is)(?:bounded|sanitized|scoped).*handoff|handoff.*(?:bounded|sanitized|scoped)")
        self.assertRegex(composed, r"(?is)shared.*workspace|workspace.*shared")
        self.assertRegex(composed, r"(?is)(?:decid|decision).*(?:testing|test work)|(?:testing|test work).*(?:decid|decision)")
        self.assertRegex(composed, r"(?i)assign(?:ment|ed|s)?")
        self.assertRegex(composed, r"(?is)(?:prior|before|record).*disclos|disclos.*(?:prior|before|record)")
        self.assertRegex(composed, r"(?is)pending.*(?:block|wait)|(?:block|wait).*pending")
        self.assertRegex(composed, r"(?is)reviewer.*(?:finding|repair)|(?:finding|repair).*reviewer")
        self.assertRegex(conductor, r"(?i)assess|justif")
        for concept in (
            r"falsifiable.*hypothesis|hypothesis.*falsifiable", r"recurr",
            r"oscillat|A.to.B.to.A", r"operator", r"useful.*(?:result|step)",
            r"no (?:default )?(?:overall |task )?(?:wall.clock|time).*(?:cap|limit|budget)",
        ):
            self.assertRegex(composed, "(?is)" + concept)

    def test_reviewer_combines_conformance_and_code_review(self) -> None:
        reviewer = self.prompts["reviewer"]

        self.assertIn("invoke `$make-code-review`", reviewer)
        self.assertRegex(reviewer, r"(?is)combined.*review|review.*combined")
        self.assertRegex(reviewer, r"(?is)acceptance|original.request")


if __name__ == "__main__":
    unittest.main()
