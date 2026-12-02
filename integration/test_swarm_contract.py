"""Acceptance for the active contract shipped in role prompts and skills."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


def role_prompt(role):
    return (ROOT / "agents/prompts" / (role + ".md")).read_text()


def skill_prompt(skill):
    return (ROOT / "skills" / skill / "SKILL.md").read_text()


class SwarmContractIntegrationTest(unittest.TestCase):
    def assert_policy(self, source, description, *concepts):
        blocks = re.split(r"\n\s*\n", source)
        with self.subTest(rule=description):
            self.assertTrue(any(all(re.search(concept, block, re.IGNORECASE) for concept in concepts)
                                for block in blocks), description)

    def assert_contract_clause(self, source, description, clause):
        with self.subTest(rule=description):
            self.assertRegex(" ".join(source.split()), "(?i)" + clause)

    def test_in_scope_revision_reaches_canonical_spec_under_named_ownership(self):
        policy = "\n\n".join((skill_prompt("conductor"), skill_prompt("task-analyze"), role_prompt("analyst")))
        self.assert_policy(policy, "A new spec has one named owner",
                           r"spec(?:ification)? owner", r"\b(?:name|assign|designate|one)\w*\b")
        self.assert_policy(policy, "The owner can publish a technical revision within scope",
                           r"\bowner\b", r"(?:technical|in.scope|agreed|within scope)",
                           r"publish|issu(?:e|es|ing)", r"\brevision\b")
        self.assert_policy(policy, "A chat revision only takes effect through the authoritative spec",
                           r"\bchat\b", r"canonical|authoritative", r"spec|revision")
        self.assert_policy(policy, "File custody can materialize an exact revision without owning the decision",
                           r"custodian", r"\bfile", r"\bexact\b", r"canonical|authoritative", r"\brevision\b")
        self.assert_policy(policy, "Dependent work resumes on the published revision and rechecks prior evidence",
                           r"\brevision\b", r"\b(?:affected|dependent)\b", r"\b(?:recheck|reassess|invalidate|refresh)")
        self.assert_policy(policy, "Changed acceptance or product direction needs operator authority",
                           r"operator", r"acceptance|product", r"authori[sz]|approv|decid|confirm")

    def test_peer_delivery_checks_identity_and_preserves_blind_writer_boundaries(self):
        conductor = skill_prompt("conductor")
        self.assert_policy(conductor, "Participants can reach a published owner or peer directly",
                           r"owner|peer", r"\bdirect\w*\b|address", r"message|contact|ask|challenge")
        self.assert_policy(conductor, "A task record provides an authorized addressed fallback",
                           r"\brecord\b|\btask note\b", r"address|recipient|sender|assignee")
        self.assert_contract_clause(conductor, "A reply or acknowledgement verifies pickup",
                                    r"(?:confirm|acknowledg|verif|reply|repli)[^.!?]{0,110}(?:pick.?up|delivery|receipt|receive)"
                                    r"|(?:pick.?up|delivery|receipt)[^.!?]{0,110}(?:confirm|acknowledg|verif|reply|repli)")
        self.assert_policy(conductor, "Parent dispatch is exceptional when native delivery is unavailable",
                           r"parent|conductor", r"exception|unable|unavailable|cannot|fails?", r"dispatch|relay|deliver")
        self.assert_policy(conductor, "Child-role availability does not expand task authority",
                           r"role|spawn|delegat", r"scope|authority", r"behavior|behaviour|prompt|enforc")
        for role, sibling in (("worker", "tester"), ("tester", "worker")):
            with self.subTest(role=role):
                prompt = role_prompt(role)
                self.assert_policy(prompt, "Writer can contact a read-only helper or the spec owner about the contract",
                                   r"\bdirect\w*\b|peer|address", r"scraper|judge|spec(?:ification)? owner")
                self.assert_policy(prompt, "Writer reads sibling production/tests only at ORIGINAL",
                                   r"ORIGINAL|immutable", rf"sibling|\b{sibling}\b", r"baseline")
                self.assert_policy(prompt, "Sibling artifacts and joint logs stay outside permitted reads",
                                   r"(?:other side|sibling|worker|tester).*(?:artifact|output)|new artifacts",
                                   r"(?:raw|joint)[^.!?]{0,60}\blogs?\b",
                                   r"never|no |forbid|without|do not|outside|out of|off.limits")
                self.assert_contract_clause(prompt, "Only a same-role writer can receive delegated writes",
                                            rf"\b(?:attach|delegat|spawn|assign)\w*[^.!?]{{0,170}}"
                                            rf"\bonly (?:to |of )?(?:(?:a|another|your|own) ){{0,3}}{role}\b"
                                            rf"|\b(?:attach|delegat|spawn|assign)\w*[^.!?]{{0,170}}\b(?:own|same).role\b")

    def test_resumed_peer_session_must_match_before_counting_delivery(self):
        policy = skill_prompt("conductor")
        self.assert_policy(policy, "Verify the host-returned session or participant ID against the intended identity",
                           r"session|participant|task_id", r"\bIDs?\b|identity|identifier|task_id",
                           r"requested|intended|expected|target", r"returned|resolved|actual",
                           r"compar|match|equal|verif|check", r"deliver|reply|pickup|receipt")
        role_transfer = r"(?:inherit|impersonat|assum|take (?:over|on)|act as|stand in|replace|claim|transfer|carr)"
        self.assert_policy(policy, "A different session is an undelivered handoff and cannot take over the prior role",
                           r"session|participant|task_id", r"mismatch|differ|does not match|new session|fallback",
                           r"undeliver|no (?:confirmed )?delivery|(?:cannot|not|never)\b[^.!?]{0,80}\bdeliver\w*\b",
                           rf"(?:cannot|never|not|no|without)[^.!?]{{0,65}}{role_transfer}[^.!?]{{0,85}}"
                           r"(?:assignee|role|authority|identity|owner)"
                           rf"|{role_transfer}[^.!?]{{0,65}}\b(?:no|neither)\b[^.!?]{{0,65}}"
                           r"(?:assignee|role|authority|identity|owner)")

    def test_claude_child_role_restrictions_distinguish_main_agent_and_nested_behavior(self):
        policy = skill_prompt("conductor") + "\n\n" + (ROOT / "README.md").read_text()
        self.assert_policy(policy, "Claude scope limits nested agents even where the main-agent allowlist is unavailable",
                           r"Claude", r"nested|subagent|вложен", r"main|--agent|основн",
                           r"ignor|behavio[u]r|only|только|поведенч|не примен|контракт\w*\s+рол(?:и|ей)")

    def test_delegated_tester_can_start_the_same_frozen_test_procedure(self):
        prompt = role_prompt("tester")
        skill = skill_prompt("tester")
        _, entry_metadata, procedure = skill.split("---", 2)
        tester_sender = (
            r"\b(?:from|by|or)\s+(?:(?:a|an|the|another|authorized|parent|assigning)\s+){0,4}tester\b"
            r"|(?:parent|assigning|another)\s+tester|tester.to.tester|delegat\w* by a tester"
        )
        self.assert_policy(prompt, "A tester can receive an authorized assignment from another tester",
                           tester_sender, r"delegat", r"scope", r"conductor")
        self.assert_contract_clause(entry_metadata, "The advertised skill accepts delegated testers",
                                    r"(?:parent|assigning|another)\s+tester|tester.to.tester|delegat\w* by a tester")
        self.assert_policy(procedure, "The tester skill can start within scope from a parent tester",
                           tester_sender, r"delegat", r"scope", r"conductor")
        self.assert_policy(procedure, "The skill requires a frozen scoped assignment at entry for both routes",
                           r"frozen", r"assignment|scope", r"conductor|parent|delegat")
        self.assert_policy(procedure, "Resumed tester work keeps the recorded protocol",
                           r"resum", r"recorded", r"protocol|routing")
        self.assertNotRegex(skill, r"(?i)\b(?:only|solely)\s+(?:for |from )?conductor.assigned\b")

    def test_open_analysis_routes_routine_rechecks_to_the_same_scraper(self):
        policy = skill_prompt("conductor") + "\n\n" + skill_prompt("task-analyze")
        self.assert_policy(policy, "A single source recheck goes directly to the already assigned scraper",
                           r"single|one link|routine|recheck", r"direct|address",
                           r"(?:same|already assigned|existing).{0,45}\bscraper\b|\bscraper\b.{0,45}assigned at intake")
        self.assert_policy(policy, "An unavailable scraper can be replaced without misidentifying the new role",
                           r"scraper", r"unavailable|cannot|unable", r"replace|replacement|different")
        self.assert_policy(policy, "Sufficient evidence should be reused",
                           r"(?:sufficient|already|existing)", r"\bevidence\b", r"reuse|answer|avoid duplicat")

    def test_judge_distinguishes_technical_dispute_from_command_failure(self):
        policy = role_prompt("judge") + "\n\n" + skill_prompt("judge")
        self.assert_policy(policy, "Either participant can bring a real technical dispute before a command",
                           r"\bdisput\w*\b", r"\b(?:either|part(?:y|ies|icipant)|peer)\w*\b",
                           r"before|without|no command|does not require")
        self.assert_policy(policy, "Judge resolves a dispute against agreed criteria and returns reasons",
                           r"\bdisput\w*\b", r"criteri[ao]|contract|agreed", r"reason|evidence|basis", r"resolv|rul|conclu")
        self.assert_policy(policy, "Disputed evidence gets a fresh, independent scraper and a neutral question",
                           r"\bscraper\b", r"fresh|different", r"no.history|clean.slate|without.*(?:history|conclusions)",
                           r"neutral|unbiased", r"source|scope", r"version|revision")
        self.assert_policy(policy, "Agreed facts do not trigger a second scrape",
                           r"agreed|undisputed", r"no |only|do not|need not|never|not require", r"scrap|research")
        self.assert_policy(policy, "Actual ambiguous failed/unknown command diagnosis remains available",
                           r"actual", r"ambigu", r"fail", r"unknown", r"command")

    def test_supervisor_feedback_defaults_public_only_for_a_new_policy_first_occurrence(self):
        prompt = role_prompt("supervisor")
        self.assert_contract_clause(prompt, "A first occurrence under the new contract defaults public with private opt-in",
                                    r"(?:first occurrence|new (?:episode|record|key))[^.!?]{0,310}\bpublic\b"
                                    r"[^.!?]{0,120}(?:unless|default|explicit)[^.!?]{0,110}\bprivate\b"
                                    r"|\bdefault\b[^.!?]{0,50}\bpublic\b[^.!?]{0,130}\bexplicit\w*\b"
                                    r"[^.!?]{0,65}\bprivate\b")
        self.assertRegex(prompt, r"(?i)\bfirst occurrence\b|\bnew (?:episode|record|key)\b")
        self.assert_policy(prompt, "Historical work keeps the private policy",
                           r"historical|resum|legacy|v1.*v9", r"private", r"retain|preserv|continue|remain|keep|stay")
        self.assert_policy(prompt, "The public body and evidence locators/provenance are sanitized",
                           r"public", r"saniti[sz]|redact", r"body|text|content", r"locator|link", r"provenance")
        self.assert_policy(prompt, "Searchable episode text preserves feedback key and archive marker",
                           r"\bbody\.text\b", r"feedback key|\bkey\b", r"(?-i:\bagent feedback supervisor\b)")
        self.assert_policy(skill_prompt("conductor"), "Only one active supervisor can write each feedback key",
                           r"\bone\b|single", r"supervisor|writer", r"\bkey\b")

    def test_supervisor_verifies_private_predecessor_and_successor_in_original_scope(self):
        prompt = role_prompt("supervisor")
        self.assert_policy(prompt, "Read prior ID and search exact key across visibilities in the same scope",
                           r"\b(?:receipt|record ID|prior ID|previous ID)\b", r"search|recall|look\w* up",
                           r"\bkey\b", r"exact|same", r"owner", r"project",
                           r"(?:both|all|across).{0,32}visibilit|public.{0,35}private|private.{0,35}public")
        self.assert_policy(prompt, "An existing record including private keeps its visibility",
                           r"existing|predecessor|prior|original", r"private", r"retain|preserv|original|same", r"visibilit")
        self.assert_policy(prompt, "Previously private records cannot be copied or migrated to public",
                           r"private", r"public", r"migrat|copy|copies|retro.publish", r"no |never|do not|must not")
        self.assert_policy(prompt, "After a write/revision/merge report the verified actual record and visibility",
                           r"\b(?:after|verify|verif\w*)\b", r"merge|dedup|\bwrite\b|revis", r"ID|receipt|successor",
                           r"visibilit", r"scope|owner|project")

    def test_supervisor_marks_visibility_conflict_pending_without_revoking_private_opt_in(self):
        prompt = role_prompt("supervisor")
        self.assert_policy(prompt, "An explicit visibility change for an existing record results in pending",
                           r"explicit|requested", r"visibilit", r"conflict|differ|mismatch", r"pending",
                           r"existing|record|predecessor|prior|current")
        self.assert_policy(prompt, "A visibility conflict prevents both remember and revise",
                           r"visibilit", r"conflict|differ|mismatch", r"pending",
                           r"(?:without|no|do not|must not|neither|skip|withhold|never|before)[^.!?]{0,130}"
                           r"(?:\bremember\b[^.!?]{0,70}\brevise\b|\brevise\b[^.!?]{0,70}\bremember\b)")
        self.assert_policy(prompt, "An uncertain earlier write is not resolved by an empty ranked result",
                           r"\b(?:empty|zero)\b", r"search|rank|recall", r"uncertain|ambigu|cannot|does not|never", r"write|receipt")
