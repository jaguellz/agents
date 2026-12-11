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
            ("codex", ".toml", 'model = "gpt-6.3-astra"', 'sandbox_mode = "read-only"'),
            ("claude", ".md", "model: inherit", "tools: Read, Grep, Glob, Bash"),
            ("opencode", ".md", "model: openai/gpt-6.3-astra", "edit: false"),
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


ACTIVE_ROLES = (
    "agent-expert", "analyst", "conductor", "critic", "fixer", "judge",
    "reviewer", "scraper", "simplifier", "supervisor", "tester", "worker",
)
COOP_EXECUTION_SKILLS = (
    "coop-plan", "coop-execute", "coop-review", "coop-cycle", "task-analyze",
    "tester", "judge", "make-code-review",
)
ACTIVE_SKILLS = COOP_EXECUTION_SKILLS + (
    "conductor", "critique-analysis", "design-agent-system", "diagnose-support",
    "review-contract", "review-implementation", "antislop",
)


class LightweightCoopPackageIntegrationTest(unittest.TestCase):
    """Acceptance of the delivered instruction package, not live agent quality."""

    @classmethod
    def setUpClass(cls):
        cls.main = (ROOT / "MAIN.md").read_text()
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
        paths = [ROOT / "MAIN.md", ROOT / "skills/coop-plan/references/openspec.md"]
        paths += [ROOT / "skills" / skill / "SKILL.md" for skill in ACTIVE_SKILLS]
        paths += [ROOT / "agents/prompts" / (role + ".md") for role in ACTIVE_ROLES]
        paths += [
            ROOT / "agents" / harness / (role + suffix)
            for harness, suffix in (("codex", ".toml"), ("claude", ".md"), ("opencode", ".md"))
            for role in ACTIVE_ROLES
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
                for clause in re.split(r"[.;\n]", path.read_text()):
                    if not obsolete_gate.search(clause):
                        continue
                    self.assertRegex(
                        clause,
                        r"(?i)(?:no |not |never |without |removed|abolish|"
                        r"(?:explicit|operator).*(?:task.specific|deadline|requested|set))",
                        "active instructions must not impose a default duration gate",
                    )

    def test_continuation_keeps_evidence_operator_deadlines_and_operation_timeouts(self):
        section = re.search(
            r"(?ims)^## [^\n]*\bcontinuation\b[^\n]*\n(?P<policy>.*?)(?=^## |\Z)",
            self.contract,
        )
        self.assertIsNotNone(section, "Continuation policy must be present")
        policy = section["policy"]
        for rule, pattern in {
            "no preset whole-task time limit": (
                r"\b(?:no|without)\s+(?:default\s+)?(?:(?:overall|task(?:[- ]wide)?)\s+)?"
                r"(?:wall.clock(?: time)?|time|duration)\s+(?:cap|limit|budget)\b"
            ),
            "evidence and a falsifiable hypothesis": r"\bfalsifiable\s+hypothesis\b",
            "useful expected progress": r"\buseful\b[^.!?\n]{0,80}\b(?:results?|steps?|progress)\b",
            "recurring failures": r"\brecurr\w*\b",
            "oscillating states": r"oscillat|A.to.B.to.A",
            "duration alone establishes neither progress nor stagnation": (
                r"(?=[^.!?\n]*\b(?:duration|elapsed|time)\b)(?=[^.!?\n]*\b(?:no|never|neither|does not|cannot)\b)"
                r"(?=[^.!?\n]*\bprogress\b)(?=[^.!?\n]*\bstagnation\b)"
            ),
            "explicit operator deadlines apply": (
                r"(?=[^.!?\n]*\b(?:explicit|operator)\b)(?=[^.!?\n]*\b(?:deadlines?|budgets?)\b)"
                r"(?=[^.!?\n]*\b(?:respect|preserv|honou?r|keep|apply|follow)\w*\b)"
            ),
            "individual operation timeouts apply": (
                r"(?=[^.!?\n]*\b(?:individual|operation|per.operation)\b)(?=[^.!?\n]*\btimeouts?\b)"
                r"(?=[^.!?\n]*\b(?:respect|preserv|honou?r|keep|apply|follow|unchanged|remain)\w*\b)"
            ),
        }.items():
            with self.subTest(rule=rule):
                self.assertRegex(policy, "(?i)" + pattern)

        no_next_step = (
            r"\b(?:if|when)\b[^.!?]{0,115}\b(?:no|without|cannot|can no longer)\b"
            r"(?=[^.!?]*\b(?:evidence|justif\w*|useful)\b)[^.!?]{0,110}\b(?:step|action|work)\b"
        )
        operator_handoff = (
            r"(?=[^.!?]*\boperator\b)(?=[^.!?]*\b(?:ask|inform|tell|brief|report|give|show|present|bring|return|escalate)\w*\b)"
            r"(?=[^.!?]*\b(?:evidence|findings|supporting facts)\b)"
        )
        blocks = re.split(r"\n\s*\n", policy)
        self.assertTrue(
            any(re.search(no_next_step, block, re.IGNORECASE)
                and re.search(operator_handoff, block, re.IGNORECASE) for block in blocks),
            "When evidence supports no further action, give the operator the supporting evidence",
        )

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

    def test_current_guides_resolve_shipped_local_references(self):
        reference_dir = ROOT / "skills/coop-plan/references"
        self.assertEqual({path.name for path in reference_dir.iterdir()}, {"openspec.md"})
        paths = [ROOT / "MAIN.md", ROOT / "README.md", reference_dir / "openspec.md"]
        paths += [ROOT / "agents/prompts" / (role + ".md") for role in ACTIVE_ROLES]
        paths += [ROOT / "skills" / skill / "SKILL.md" for skill in ACTIVE_SKILLS]
        for path in paths:
            text = path.read_text()
            links = re.findall(r"\]\(([^)\s:#]+)(?:#[^)]*)?\)", text)
            for link in links:
                with self.subTest(path=path.relative_to(ROOT), link=link):
                    self.assertTrue((path.parent / link).exists())
            packaged_paths = re.findall(
                r"`((?:skills|agents|scripts)/[\w./-]+|references/[\w./-]+)`", text,
            )
            for packaged_path in packaged_paths:
                base = path.parent if packaged_path.startswith("references/") else ROOT
                with self.subTest(path=path.relative_to(ROOT), reference=packaged_path):
                    self.assertTrue((base / packaged_path).exists())

    def test_openspec_adapter_preserves_authorized_archive_workflow(self):
        adapter = (ROOT / "skills/coop-plan/references/openspec.md").read_text()
        self.assertRegex(adapter, r"(?is)OpenSpec CLI.*archive operations")
        self.assertRegex(adapter, r"(?is)archive actions.{0,140}(?:requested|authorized)")
        self.assertRegex(adapter, r"(?is)archive result.{0,100}functional coverage")
        archive = (ROOT / "skills/openspec-archive-change/SKILL.md").read_text()
        self.assertIn("openspec status", archive)
        self.assertIn("openspec validate --specs", archive)
        self.assertIn('mv "<changeRoot>" "<planningHome.changesDir>/archive/<target-name>"', archive)

    def test_task_analysis_returns_read_only_evidence_to_conductor(self):
        content = (ROOT / "skills/task-analyze/SKILL.md").read_text()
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
