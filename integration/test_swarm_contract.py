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
        with self.subTest(rule="Tester uses the governing conductor procedure on entry"):
            self.assertRegex(
                procedure, r"(?im)(?:^|[.!?]\s+)\s*(?:load|use|apply|follow)\s+"
                r"(?:the (?:current|governing) )?`?\$conductor`?(?=\s|[.!?,]|$)",
            )
        self.assertNotRegex(skill, r"(?i)\b(?:only|solely)\s+(?:for |from )?conductor.assigned\b")

    def test_resuming_a_task_keeps_its_existing_work_and_check_allowances(self):
        conductor = skill_prompt("conductor")
        section = re.search(
            r"(?ims)^## [^\n]*\bresum\w*\b[^\n]*\n(?P<policy>.*?)(?=^## |\Z)",
            conductor,
        )
        self.assertIsNotNone(section, "Resume policy must be present")
        retained_state = (
            "mode", "scope", "authorit(?:y|ies)|authori[sz]ations?", "revision", "baseline", "evidence",
            "receipts?", "privacy|visibility", "counters|check allowances",
        )
        for state in retained_state:
            self.assert_contract_clause(
                section["policy"], f"Resume preserves {state}",
                rf"\b(?:preserv\w*|retain\w*|keep\w*|carry(?: over)?|honou?r\w*"
                rf"|(?:continu|resum)\w*(?=[^.!?]{{0,80}}\b(?:existing|same|prior|original|current|with|under)\b))"
                rf"\b[^.!?]{{0,350}}\b(?:{state})\b"
                rf"|\b(?:{state})\b[^.!?]{{0,350}}\b(?:remain\w* in force|still appl\w*|stay\w* unchanged)\b",
            )

    def test_current_lifecycle_reviews_and_direct_combined_review_are_available(self):
        lifecycle = skill_prompt("conductor") + "\n\n" + skill_prompt("coop-review")
        self.assert_policy(lifecycle, "Independent lifecycle reviews keep their separate procedures",
                           r"\$review-implementation", r"\$review-contract", r"independent|fresh|blind")
        combined = skill_prompt("make-code-review")
        self.assert_policy(combined, "Direct review still combines code and contract conformance",
                           r"direct|assign", r"combined|together", r"conform|contract", r"code")

    def test_open_analysis_routes_rechecks_to_the_scraper_assigned_to_the_question(self):
        analysis = skill_prompt("task-analyze")
        self.assert_contract_clause(analysis, "A single source recheck goes directly to the scraper assigned to the question",
                                    r"\bscraper\b[^.!?]*\bassigned to the question\b[^.!?]*\bdirectly\b"
                                    r"[^.!?]*\brechecks?\b[^.!?]*\bone link\b")
        self.assert_policy(analysis, "Follow-ups, independent questions and replacements use conductor routing",
                           r"\$conductor", r"\bassignment policy\b", r"follow.ups?", r"independent questions", r"replacements?")
        self.assert_policy(analysis, "Sufficient evidence should be reused", r"\breuse sufficient existing evidence\b")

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

    def test_supervisor_correction_feedback_defaults_public_on_first_occurrence(self):
        prompt = role_prompt("supervisor")
        self.assert_policy(prompt, "New correction feedback defaults public with private opt-in",
                           r"\bfirst occurrence\b|\bnew (?:episode|record|key)\b",
                           r"\bcorrection\b[^.!?]{0,100}\bpublic\b"
                           r"[^.!?]{0,60}\b(?:unless|except)\b[^.!?]{0,90}\boperator\b"
                           r"[^.!?]{0,60}\bprivate\b")
        self.assert_policy(prompt, "A resumed task honors a previously established private policy",
                           r"historical|resum|previous|recorded", r"private",
                           r"retain|preserv|continue|remain|keep|stay|honor")
        self.assert_policy(prompt, "The public body and evidence locators/provenance are sanitized",
                           r"public", r"saniti[sz]|redact", r"body|text|content", r"locator|link", r"provenance")
        self.assert_policy(prompt, "Searchable episode text preserves feedback key and archive marker",
                           r"\bbody\.text\b", r"feedback key|\bkey\b", r"(?-i:\bagent feedback supervisor\b)")
        self.assert_policy(skill_prompt("conductor"), "Only one active supervisor can write each feedback key",
                           r"\bone\b|single", r"supervisor|writer", r"\bkey\b")

    def test_supervisor_task_outcomes_default_private_on_first_occurrence(self):
        self.assert_policy(role_prompt("supervisor"),
                           "A new task outcome is private unless the operator explicitly authorizes public visibility",
                           r"\bfirst occurrence\b|\bnew (?:outcome|record|key)\b",
                           r"(?:\boutcomes?\b[^.!?]{0,65}\bprivate\b|\bprivate\b[^.!?]{0,65}\boutcomes?\b)"
                           r"[^.!?]{0,60}\b(?:unless|except)\b[^.!?]{0,65}\boperator\b"
                           r"[^.!?]{0,65}\bexplicit\w*\b[^.!?]{0,65}\bpublic\b")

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

    def test_supervisor_verifies_current_outcome_body_before_confirming_receipt(self):
        prompt = role_prompt("supervisor")
        expected_outcome = (
            r"\b(?:intended|expected|submitted|assigned)\s+"
            r"(?:(?:entire|full|whole|complete|sanitized|task|version[- ]1|v1|json)\s+)*"
            r"(?:outcome|json|object|payload|body)\b"
        )
        comparison = r"\b(?:match|compar|equal)\w*\b"
        parsed = r"\b(?:pars|decod)\w*\b"
        mismatch = r"\b(?:mismatch\w*|differ\w*|does not (?:match|equal)|unequal)\b"

        self.assert_policy(
            prompt, "Verify the current outcome's parsed JSON against the intended outcome",
            r"\b(?:current|successor)\b", r"\bjson\b",
            rf"{parsed}.{{0,100}}\bbody\.text\b|\bbody\.text\b.{{0,100}}{parsed}",
            rf"{comparison}.{{0,100}}{expected_outcome}|{expected_outcome}.{{0,100}}{comparison}",
        )
        self.assert_policy(
            prompt, "An outcome body mismatch leaves persistence pending",
            r"\b(?:body\.text|json|outcome body|stored object)\b",
            rf"{mismatch}.{{0,140}}\bpending\b|\bpending\b.{{0,140}}{mismatch}",
        )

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

    def test_fixer_knowledge_intake_is_limited_to_the_assigned_incident(self):
        prompt = role_prompt("fixer")
        procedure = skill_prompt("diagnose-support")
        policy = prompt + "\n\n" + procedure
        self.assertIn("$diagnose-support", prompt)
        self.assert_policy(policy, "Incident diagnosis can record knowledge or accept a knowledge-intake request",
                           r"incident|support", r"record|persist|save", r"knowledge|finding", r"intake|request")
        sentences = re.split(r"[.!?](?:\s+|$)|\n\s*\n", policy)
        directives = "\n".join(" ".join(sentence.split()) for sentence in sentences)
        with self.subTest(rule="Read-only and do-not-store instructions govern both MCP and files"):
            self.assertRegex(
                directives,
                r"(?im)^(?:always )?(?:honou?r|respect|follow) (?:explicit )?read[- ]only and do[- ]not[- ]store "
                r"(?:instructions|requests|directives) (?:for|across) (?:both )?"
                r"(?:MCP|UMP|memory) and (?:(?:named|designated|knowledge) )*files$",
            )
        self.assert_policy(policy, "A knowledge file write requires an explicitly designated workspace file",
                           r"knowledge", r"\bfiles?\b", r"workspace", r"explicit|designat")
        self.assert_policy(policy, "An unavailable writable memory binding leaves the case pending",
                           r"MCP|UMP", r"writab|remember|revis", r"unavailable|missing|cannot|no |without", r"pending")
        self.assert_policy(policy, "Production remediation still requires separate authority",
                           r"remediat|production", r"separate|only|never|do not|must not",
                           r"authori[sz]|\bchanges?\b|\bedit|\bwrite")
        self.assert_policy(policy, "The case preserves sanitized observations, inference confidence and evidence",
                           r"observ", r"infer|hypothes", r"confidence", r"evidence|sources?", r"saniti[sz]|redact")

    def test_fixer_can_accept_an_intake_with_sufficient_existing_evidence(self):
        procedure = skill_prompt("diagnose-support")
        self.assertRegex(procedure, r"(?m)^#{2,6} Record support cases$")
        self.assert_policy(procedure, "An explicit request with supporting evidence goes straight to case recording",
                           r"explicit request", r"\bdirectly\b", r"\[[^\]]+\]\(#record-support-cases\)",
                           r"\b(?:supplied|provided|existing) evidence\b", r"\b(?:supports?|substantiates?) (?:the )?findings\b")
        policy = role_prompt("fixer") + "\n\n" + procedure
        self.assert_policy(policy, "Scraper research is conditional on useful additional evidence",
                           r"\bscraper\b", r"\b(?:when|if) (?:useful|needed|necessary)\b"
                           r"|\bonly (?:when|if)\b|\b(?:fill|evidence) gaps?\b|\boptional\b")

    def test_fixer_resolves_the_incident_identity_before_attempting_a_write(self):
        policy = role_prompt("fixer") + "\n\n" + skill_prompt("diagnose-support")
        self.assert_policy(policy, "A stable incident key uses trusted owner and source project identity",
                           r"stable", r"\bkey\b", r"incident|case", r"trusted|verified",
                           r"owner", r"source.project|project")
        self.assert_policy(policy, "Only one writer records a given incident",
                           r"\bone\b|single", r"writer|write", r"\bkey\b|incident|case")
        self.assert_policy(policy, "Resolve a prior receipt and successor and recall exact scope before writing",
                           r"before[^.!?]{0,80}\b(?:writ\w*|remember|revis\w*)\b",
                           r"receipt|record ID|previous ID", r"successor", r"\bkey\b",
                           r"owner", r"project", r"\b(?:across|all|both)\b[^.!?]{0,65}visibilit")
        self.assert_policy(policy, "An empty ranked lookup cannot settle an uncertain earlier write or prove novelty",
                           r"\bempty\b|zero|missing|no (?:hit|match|result)", r"rank|search|recall",
                           r"uncertain|earlier|prior", r"\bwrite\b|receipt", r"new|first")
        self.assert_policy(policy, "An ambiguous earlier write leaves the receipt pending",
                           r"ambig|uncertain|unresolved", r"prior|previous|earlier|receipt|write", r"\bpending\b")

    def test_fixer_selects_visibility_from_the_current_incident_and_prior_record(self):
        procedure = skill_prompt("diagnose-support")
        self.assert_contract_clause(
            procedure, "Remember a verified first occurrence; public is the default and private is explicit",
            r"\b(?:first occurrence|new (?:incident|record|case))\b[^.?!]{0,230}\bpublic\b"
            r"[^.?!]{0,140}\b(?:unless|except|explicit|request)\w*\b[^.?!]{0,90}\bprivate\b",
        )
        self.assert_policy(procedure, "A first occurrence is saved with remember",
                           r"first occurrence|new (?:incident|record|case)", r"\bremember\b")
        self.assert_policy(procedure, "New supporting evidence revises the existing record at its current visibility",
                           r"existing|current|verified|predecessor", r"\brevise\b", r"(?:new|chang\w*|support\w*) evidence",
                           r"\b(?:keep|retain|preserv\w*)\b[^.!?]{0,65}\bvisibilit\w*\b"
                           r"|\b(?:at|in|with)\b[^.!?]{0,30}\b(?:actual|current|original|existing|same) visibility\b"
                           r"|\bvisibilit\w*\b[^.!?]{0,65}\b(?:unchanged|stay\w* the same)\b")
        self.assert_policy(procedure, "An explicit private intake with an existing public case is pending",
                           r"\bprivate\b", r"\bpublic\b", r"conflict|mismatch|differs?", r"\bpending\b")
        self.assert_policy(procedure, "An explicit visibility conflict withholds both write calls",
                           r"visibilit", r"explicit|requested", r"conflict|mismatch|differs?",
                           r"\b(?:without|no|do not|must not|neither|skip|withhold|never)\b[^.!?]{0,120}"
                           r"(?:\bremember\b[^.!?]{0,80}\brevise\b|\brevise\b[^.!?]{0,80}\bremember\b)")

    def test_fixer_prevents_dedupe_across_incident_keys_and_visibilities(self):
        procedure = skill_prompt("diagnose-support")
        self.assert_policy(procedure, "Case folding keeps new records with different exact keys or visibilities distinct",
                           r"case.fold|case.insensitive|lower.?cas", r"\bexact\b", r"\bkey\b",
                           r"visibilit", r"distinct|separat|distingui")
        self.assert_policy(procedure, "Preflight compares the provider's normalized full prospective body",
                           r"\b(?:full|whole|entire|complete)\b", r"\bbody\b", r"\btrim",
                           r"case.fold|lower.?cas", r"duplicate|dedup|collis",
                           r"\bbefore (?:\w+ ){0,5}(?:writ|remember|revis)|\bpreflight\b")
        self.assert_policy(procedure, "A conflicting or uncertain merge is pending without a store mutation",
                           r"dedup|merge|collis", r"uncertain|unresolved|ambig|different", r"\bpending\b",
                           r"(?:without|do not|must not|never|withhold|no) (?:any |a |both |either )?(?:writ|mutat|call|remember|revise)")

    def test_fixer_reports_only_a_verified_current_receipt(self):
        procedure = skill_prompt("diagnose-support")
        self.assert_policy(procedure, "Stored text is searchable by case marker and incident key",
                           r"(?-i:\bsupport case\b)", r"\bkey\b", r"text|body|searchable")
        self.assert_policy(procedure, "Public evidence locators and provenance are sanitized",
                           r"\bpublic\b", r"saniti[sz]|redact", r"locators?|links?", r"provenance")
        self.assert_policy(procedure, "Verify actual record ID, owner, project, visibility and status after a write or merge",
                           r"\b(?:after|verify|verif\w*)\b", r"merge|dedup", r"\bID\b|receipt",
                           r"owner", r"project", r"visibilit", r"status|state|current")
        self.assert_policy(procedure, "An uncertain receipt is pending before another write",
                           r"\bpending\b", r"receipt|\bID\b", r"mismatch|uncertain|unverifi", r"before|retry|another|repeat")
