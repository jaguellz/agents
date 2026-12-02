"""Packaging acceptance for the bounded read-only architect contract.

These checks verify delivered instructions and harness permissions. They cannot
establish live model quality, useful designs, or installed harness versions.
"""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class AgentExpertDesignIntegrationTest(unittest.TestCase):
    def test_generated_harnesses_deliver_the_same_source_and_keep_models_and_permissions(self):
        source = (ROOT / "agents/prompts/agent-expert.md").read_text()
        self.assertTrue(source.strip())
        for harness, suffix, model, permission in (
            ("codex", ".toml", 'model = "gpt-6.2-astra"', 'sandbox_mode = "read-only"'),
            ("claude", ".md", "model: inherit", "tools: Read, Grep, Glob, Bash"),
            ("opencode", ".md", "model: openai/gpt-6.2-sol", "edit: false"),
        ):
            with self.subTest(harness=harness):
                delivered = (ROOT / "agents" / harness / f"agent-expert{suffix}").read_text()
                template = (ROOT / "agents/templates" / harness / f"agent-expert{suffix}").read_text()
                self.assertIn(source.strip(), delivered)
                self.assertIn(model, delivered)
                self.assertIn(model, template)
                self.assertIn(permission, delivered)
                self.assertIn(permission, template)

    def test_design_is_bounded_and_includes_a_no_new_role_choice(self):
        source = (ROOT / "agents/prompts/agent-expert.md").read_text()
        design = source + "\n" + (ROOT / "skills/design-agent-system/SKILL.md").read_text()
        required_concepts = {
            "assigned catalog": r"(?is)(?:assigned|supplied|explicit).*catalog",
            "real scenarios": r"(?i)scenario",
            "reuse existing role or skill": r"(?i)reuse|existing.*(?:role|skill)",
            "no unnecessary role": r"(?i)no.new.role|no new role|unnecessary|not needed|no role",
            "architecture output": r"(?i)proposal|proposed|design",
            "resource and authority boundary": r"(?i)authority|permission",
            "model recommendation": r"(?i)model",
            "missing evidence": r"(?i)missing|gap|unavailable",
            "wrong hypothesis scenario": r"(?i)hypothes",
            "generation and installation plan": r"(?is)generat.*install|install.*generat",
            "conductor integration": r"(?i)conductor",
        }
        for concept, pattern in required_concepts.items():
            with self.subTest(concept=concept):
                self.assertRegex(design, pattern)
        self.assertRegex(design, r"(?is)(?:never|not|no |without|forbid|cannot).{0,180}install")
        self.assertRegex(
            " ".join(design.split()),
            r"(?i)\b(?:never|no|do not|must not|cannot|forbid)\b[^.!?]{0,180}"
            r"(?:self[- ]instructions? edits?|edits? (?:to )?(?:your |its |their )?own instructions?"
            r"|edits?[^.!?]{0,90}self[- ]instructions?|self.edits?)\b",
        )

    def test_historical_protocol_bytes_remain_the_frozen_replay_contract(self):
        # Content digests are filled from the immutable original baseline, not
        # from any new implementation artifact.
        import hashlib
        expected = HISTORICAL_PROTOCOL_DIGESTS
        for filename, digest in expected.items():
            with self.subTest(protocol=filename):
                data = (ROOT / "skills/coop-plan/references" / filename).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), digest)


HISTORICAL_PROTOCOL_DIGESTS = {
    "protocol-v1.md": "3f8acdc6ca7c71e992ceaf0feec1a28f85683b8434ab9fd0caa1037bfa545cdb",
    "protocol.md": "bc5f5095b079668de7648e6de7a6f69cf035e4fd365934fff681df19f56ff1d7",
    "protocol-v3.md": "bf14993985bf5717675452dc88c07f33106ee506e7fdc37d0dc4c62cef79252f",
    "protocol-v4.md": "9228bfaa35225afd73688d1dd7f784c85b558bb41686db8fa5ec2edab4dc3ab0",
    "protocol-v5.md": "0a8a3f4a7e5e3b166b91e37b3dfc5938bc2c98f95c26aeeea3c5b354116d140b",
    "protocol-v6.md": "bb70accdf53a0ff2108f50ddae52d0ad385b94f98084599244a03cf0cd90159b",
    "protocol-v7.md": "b6ee42f8202ce11f25761599e3ede324e6c31cb59db7d51ec93c1c1262bbf439",
    "protocol-v8.md": "9efdeb284bc79e303344701a63f4c24dc77f72c9711b849a88f47d91f093b204",
    "protocol-v9.md": "0d041ace940c1dd3638ceaded3aa0747a18fcbf3d068756a5727d62bae56c775",
}


HISTORICAL_RUNTIME_DIGESTS = {'coop/flow_quality.py': '6f1072a61ffba12c7c3a6c93734b44bb5e7f231bbb22760d8a69904c947b0217', 'coop/v6.py': 'a3543ae83d2943014b94fd90ef0d742adf5895c331b7b2aba09a4aa4a1264539'}


ACTIVE_ROLES = (
    "conductor", "worker", "tester", "reviewer", "judge", "supervisor",
    "analyst", "agent-expert",
)
COOP_EXECUTION_SKILLS = (
    "coop-plan", "coop-execute", "coop-review", "coop-cycle", "task-analyze",
    "tester", "judge", "make-code-review",
)
ACTIVE_SKILLS = COOP_EXECUTION_SKILLS + ("design-agent-system",)


def ordinary_instructions(text):
    """Ignore explicitly historical sections, retaining ordinary policy text.

    Archived contracts may still describe their original CLI and event schema.
    A historical heading guards its section, not following peer sections.
    """
    historical_level = None
    result = []
    for line in text.splitlines():
        heading = re.match(r"^(#{1,6})\s+(.+)", line)
        if heading:
            level = len(heading.group(1))
            if historical_level is not None and level <= historical_level:
                historical_level = None
            if re.search(r"(?i)historical|legacy|archiv", heading.group(2)):
                historical_level = level
        if historical_level is None:
            result.append(line)
    return "\n".join(result)


class LightweightCoopPackageIntegrationTest(unittest.TestCase):
    """Acceptance of the delivered instruction package, not live agent quality."""

    @classmethod
    def setUpClass(cls):
        cls.main = (ROOT / "MAIN.md").read_text()
        cls.protocol = (ROOT / "skills/coop-plan/references/protocol-v8.md").read_text()
        cls.contract = (ROOT / "skills/conductor/SKILL.md").read_text()

    def test_new_package_uses_a_human_editable_note_and_direct_checks(self):
        self.assertRegex((ROOT / "VERSION").read_text().strip(), r"^\d+\.\d+\.\d+$")
        # The slim constitution keeps identity, safeguards and the floor; routing
        # lives in the $conductor skill description.
        self.assertIn("$conductor", (ROOT / "skills/conductor/SKILL.md").read_text())
        common = self.main + "\n" + self.contract
        # Semantic obligations, intentionally independent of heading/prose layout.
        for concept in (
            r"plan.{0,4}.execute.{0,4}.report|plan → execute → report",
            r"spec before dependent implementation",
            r"never claim incomplete, unavailable or unexecuted checks succeeded",
            r"delivery authority|explicit delivery authority",
            r"force-push is forbidden", r"material-stop",
            r"record(?:ed|ing)?.{0,100}(?:handoff|receipt|context)", r"conductor",
        ):
            with self.subTest(concept=concept):
                self.assertRegex(common, "(?is)" + concept)

    def test_active_sources_and_all_harness_roles_have_no_default_duration_gate(self):
        roles = ACTIVE_ROLES + ("fixer", "scraper")
        paths = [ROOT / "MAIN.md", ROOT / "skills/coop-plan/references/protocol-v8.md"]
        paths += [ROOT / "skills" / skill / "SKILL.md" for skill in ACTIVE_SKILLS]
        paths += [ROOT / "agents/prompts" / (role + ".md") for role in roles]
        paths += [
            ROOT / "agents" / harness / (role + suffix)
            for harness, suffix in (("codex", ".toml"), ("claude", ".md"), ("opencode", ".md"))
            for role in roles
        ]
        # Check clauses, not bare numbers: explicit removal of the former
        # warning/cap and an operator's optional task deadline are valid.
        obsolete_gate = re.compile(
            r"(?i)(?:warn(?:ing)?[^.;]*?(?:90|5400)|"
            r"(?:stop|block|ceiling|cap|limit)[^.;]*?(?:120|7200)|"
            r"(?:120|7200)[^.;]*?(?:ceiling|cap|limit|budget)|"
            r"cumulative[^.;]*?(?:elapsed|time|90/120)|"
            r"(?:track|record|account|resume|retain)[^.;]*?elapsed (?:time|usage)|"
            r"(?:after|upon)[^.;]*?budget exhaustion)"
        )
        for path in paths:
            with self.subTest(path=path.relative_to(ROOT)):
                for clause in re.split(r"[.;\n]", ordinary_instructions(path.read_text())):
                    if not obsolete_gate.search(clause):
                        continue
                    self.assertRegex(
                        clause,
                        r"(?i)(?:no |not |never |without |removed|abolish|"
                        r"(?:explicit|operator).*(?:task.specific|deadline|requested|set))",
                        "active instructions must not impose a default duration gate",
                    )

    def test_continuation_keeps_evidence_operator_deadlines_and_operation_timeouts(self):
        common = self.main + "\n" + self.protocol
        for concept in (
            r"no (?:default )?(?:overall |task )?(?:wall.clock|time).*(?:cap|limit|budget)",
            r"falsifiable.*hypothesis", r"useful.*(?:result|step)", r"recurr",
            r"oscillat|A.to.B.to.A", r"(?:no|neither).*?(?:progress|stagnation)",
            r"(?:no|without).*?useful.*?operator|operator.*?(?:no|without).*?useful",
            r"operator.*(?:deadline|budget)", r"(?:individual|operation).*timeout|timeout.*(?:individual|operation)",
            r"(?:resume|resum).*?(?:counter|check)|(?:counter|check).*?(?:resume|resum)",
        ):
            with self.subTest(concept=concept):
                self.assertRegex(common, "(?is)" + concept)

    def test_active_roles_are_delivered_from_one_source_to_every_harness(self):
        for role in ACTIVE_ROLES:
            source = (ROOT / "agents/prompts" / (role + ".md")).read_text().strip()
            self.assertTrue(source, role)
            for harness, suffix in (("codex", ".toml"), ("claude", ".md"), ("opencode", ".md")):
                with self.subTest(role=role, harness=harness):
                    delivered = (ROOT / "agents" / harness / (role + suffix)).read_text()
                    self.assertIn(source, delivered)

    def test_execution_skills_link_the_current_contract(self):
        for skill in COOP_EXECUTION_SKILLS:
            with self.subTest(skill=skill):
                content = (ROOT / "skills" / skill / "SKILL.md").read_text()
                self.assertIn("$conductor", content)

    def test_ordinary_instructions_do_not_admit_commands_through_legacy_runtime(self):
        paths = [ROOT / "MAIN.md", ROOT / "skills/coop-plan/references/protocol-v8.md"]
        paths += [ROOT / "agents/prompts" / (role + ".md") for role in ACTIVE_ROLES]
        paths += [ROOT / "skills" / skill / "SKILL.md" for skill in ACTIVE_SKILLS]
        for path in paths:
            with self.subTest(path=path.relative_to(ROOT)):
                active = ordinary_instructions(path.read_text())
                # A guarded historical explanation or explicit removal is valid.
                for line in active.splitlines():
                    if re.search(r"(?i)historical|archive|legacy|not required|no mandatory|never|do not|must not|without|no .*required|no .*schema|no .*event", line):
                        continue
                    self.assertNotRegex(line, r"(?i)(?:must|required|invoke|run|use|through).*(?:flow_quality(?:\.py)?|(?:append|run|validate|snapshot) CLI)")
                    self.assertNotRegex(line, r"(?i)(?:must|required|return exactly|return one|canonical).*(?:route_ref|handoff_ref|submission_id|assignment_id|artifact_digest|JSON event|control lock|runtime admission|terminal closure)")
                    self.assertNotRegex(line, r"(?i)(?:new|active|ordinary|canonical).*(?:use|read|through).*protocol-v6\.md")

    def test_task_analysis_returns_read_only_evidence_to_conductor(self):
        content = ordinary_instructions((ROOT / "skills/task-analyze/SKILL.md").read_text())
        self.assertRegex(content, r"(?i)read.only")
        self.assertRegex(content, r"(?is)(?:return|report).*conductor|conductor.*(?:return|report)")
        for line in content.splitlines():
            if re.search(r"(?i)optional|unless.*(?:request|authoriz)|(?:never|do not|must not|no mandatory|not required|without)", line):
                continue
            self.assertNotRegex(
                line,
                r"(?i)(?:must|required|always).*(?:write|create|save).*(?:plan.?file|plan\.md|separate.*plan)",
            )

    def test_simplification_keeps_authority_independence_and_verification(self):
        common = self.main + "\n" + self.contract
        concepts = {
            "minimal team": r"smallest|minimal",
            "test selection": r"required.*none.*pending|none.*pending.*required",
            "unit authority": r"unit.*explicit.*(?:operator|authority)",
            "integration coverage": r"new.*(?:behavior|behaviour).*integration",
            "fresh roles": r"fork_turns=.?none|fresh.*no.history",
            "immutable baseline": r"immutable.*baseline|baseline.*immutable",
            "blind repairs": r"sibling.*repair|repair.*sibling",
            "sanitized handoffs": r"sanitized.*handoff|handoff.*sanitized",
            "delegation receipts": r"receipt.*drift|drift.*receipt|claim without a receipt",
            "clean-slate reviewer": r"only sources.*original request|original request and acceptance criteria",
            "review by depth": r"depth the task earns|trivial mechanical changes may skip review",
            "one lint": r"one lint",
            "one full suite": r"(?:one|1).*full.suite",
            "targeted rerun conditions": r"targeted.*(?:changed|hypothesis)",
            "independent review": r"independent.*review",
            "actual ambiguous diagnosis": r"(?:actual|ambiguous).*?(?:judge|fail)|judge.*?(?:actual|ambiguous)",
            "advisory feedback": r"supervisor.{0,300}advisory|advisory.{0,300}supervisor",
            "no timeout policy change": r"(?:no|not|never).*timeout polic",
        }
        for concept, pattern in concepts.items():
            with self.subTest(concept=concept):
                self.assertRegex(common, "(?is)" + pattern)

    def test_archived_runtime_is_byte_identical_and_remains_available(self):
        import hashlib
        for relative_path, digest in HISTORICAL_RUNTIME_DIGESTS.items():
            with self.subTest(path=relative_path):
                self.assertEqual(hashlib.sha256((ROOT / relative_path).read_bytes()).hexdigest(), digest)
