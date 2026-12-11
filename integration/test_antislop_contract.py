"""Acceptance of the shipped anti-slop procedure, not live model behavior.

The installer tests exercise generation and installation. These assertions
cover policy-only boundaries for which the package has no executable runtime;
they do not simulate a conductor, claim a live model obeys the policies, or
substitute clause matching for a supported correction or acceptance result.
"""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


def skill(name):
    return (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


def role(name):
    return (ROOT / "agents/prompts" / (name + ".md")).read_text(encoding="utf-8")


def reference(name):
    return (ROOT / "skills/antislop/references" / (name + ".md")).read_text(encoding="utf-8")


def section_for(text, topic):
    """Scope checks to the applicable policy, including its nested headings."""
    heading = re.search(r"(?im)^(#{1,6})\s+[^\n]*(?:" + topic + r")[^\n]*$", text)
    if heading is None:
        return text
    remainder = text[heading.end():]
    next_heading = re.search(r"(?m)^#{1," + str(len(heading[1])) + r"}\s+", remainder)
    return text[heading.start():heading.end()] + (remainder[:next_heading.start()] if next_heading else remainder)


class AntiSlopContractIntegrationTest(unittest.TestCase):
    def assert_concepts(self, text, concepts):
        # Clauses may be expressed as headings, adjacent bullets, or prose.
        # Scope checks to the governing topic rather than prescribe its layout.
        for description, pattern in concepts.items():
            with self.subTest(requirement=description):
                self.assertRegex(text, "(?is)" + pattern)

    def test_antislop_activation_belongs_to_the_conductor_skill(self):
        self.assertNotIn("$antislop", (ROOT / "MAIN.md").read_text(encoding="utf-8"))
        self.assertNotRegex(
            role("conductor"),
            r"(?im)(?:^|[.!?]\s+)\s*(?:[-*]\s+)?(?:you must\s+)?(?:always\s+)?"
            r"(?:apply|load|invoke|run|use)\b[^.!?\n$]*\$antislop\b",
        )

    def test_conductor_activates_antislop_for_authorized_code_changes(self):
        activation = section_for(skill("conductor"), r"quality cycle activation")
        included = []
        excluded = []
        for clause in re.split(r"(?<=[.!?;])\s+|\n\s*\n", activation):
            if re.search(r"\b(?:skip|exclude|do not (?:load|apply|invoke)|unloaded)\b", clause, re.I):
                excluded.append(clause)
            else:
                included.append(clause)

        self.assert_concepts("\n".join(included), {
            "code work must be authorized": r"\bauthori[sz]\w*\b",
            "writing or modification": r"\b(?:writ|creat|edit|modif|chang)\w*\b",
            "source code": r"\bcode\b",
            "scripts": r"\bscripts?\b",
            "tests": r"\btests?\b",
            "protobuf contracts": r"\bprotobuf\b",
            "before design": r"\bbefore\b[^.!?]*\bdesign\w*\b",
            "before implementation": r"\bbefore\b[^.!?]*\b(?:implement\w*|writer work)\b",
            "on resume": r"\bresum\w*\b",
            "on scope change": r"\bscope (?:chang|expand|expansion)\w*\b|\bchange (?:of|to) scope\b",
        })
        self.assert_concepts("\n".join(excluded), {
            "read-only work": r"\bread[- ]only\b",
            "research": r"\bresearch\b",
            "analysis": r"\banalysis\b",
            "documentation-only work": r"\b(?:documentation|docs?)[- ]only\b",
            "routine configuration": r"\broutine config(?:uration)?\b",
            "operational work": r"\b(?:operations?|ops|delivery[- ]only)\b",
        })
        self.assertRegex(activation, r"(?i)\bexplicit\w*\b[^.!?]*\b(?:request|ask)\w*\b")

    def test_single_antislop_activation_preserves_existing_task_context(self):
        conductor = skill("conductor")
        anti = skill("antislop")
        activation = section_for(conductor, r"quality cycle activation")
        self.assertIn("$antislop", activation)
        self.assertRegex(activation, r"(?i)\bonce per active task(?: context)?\b")
        self.assertIn("$conductor", anti)
        for name in ("validation", "learning"):
            self.assertIn("references/" + name + ".md", anti)
        self.assert_concepts(conductor + "\n\n" + anti, {
            "entry from any affected phase": (
                r"\b(?:any|current|existing|affected|whichever|earlier|previous|prior)\b[^.!?\n]*\b(?:phase|stage|step)\b"
                r"|\b(?:backward|reenter|re-enter|reopen|return)\b[^.!?\n]*(?:analysis|planning|implementation|verification|review|phase|stage)"
            ),
            "affected evidence is named": r"(?:affected|stale|named|invalidate|refresh)[^.!?\n]*evidence|evidence[^.!?\n]*(?:affected|stale|named|invalidate|refresh)",
            "original baseline unchanged": r"\bORIGINAL\b|immutable[ -]baseline",
            "existing authority preserved": r"(?:existing|same|original|retain|preserv|unchanged)[^.!?\n]*(?:authori[sz]|approval|permission)",
            "preserve check counts": r"(?:check|command)[^.!?\n]*(?:count|counter|allowance|budget)|(?:count|counter|allowance|budget)[^.!?\n]*(?:check|command)",
            "authority remains with conductor/operator": r"conductor|operator",
        })

    def test_precedent_and_complexity_screen_precede_optional_variants(self):
        policy = skill("antislop") + "\n\n" + skill("conductor") + "\n\n" + role("scraper")
        self.assert_concepts(policy, {
            "scraper precedent": r"scraper[\s\S]{0,500}(?:precedent|prior art)|(?:precedent|prior art)[\s\S]{0,500}scraper",
            "evaluate applicability": r"(?:precedent|prior art)[\s\S]{0,500}(?:\bfit\b|relevan|applica)|(?:\bfit\b|relevan|applica)[\s\S]{0,500}(?:precedent|prior art)",
            "evaluate differences": r"(?:precedent|prior art)[\s\S]{0,500}(?:diff|diverg|mismatch|gap)|(?:diff|diverg|mismatch|gap)[\s\S]{0,500}(?:precedent|prior art)",
            "complexity budget": r"complexity[^.!?\n]*budget|budget[^.!?\n]*complexity",
            "justify added complexity": r"complexity[\s\S]{0,500}(?:justif|cost|need|observable|benefit)|(?:justif|cost|need|observable|benefit)[\s\S]{0,500}complexity",
        })

    def test_best_of_n_is_skipped_for_ineligible_work_and_never_runs_without_permission(self):
        # The planning entry owns eligibility and authorization; the linked
        # validation procedure owns the mechanics of competing approaches.
        policy = section_for(skill("antislop"), r"before writers") + "\n\n" + section_for(
            reference("validation"), r"competing approaches|best.of.n|variants?"
        )
        self.assert_concepts(policy, {
            "substantial business task": r"(?:substantial|significant|material|non.trivial|large|major)[^.!?\n]*business|business[^.!?\n]*(?:substantial|significant|material|non.trivial|large|major)",
            "distinct viable approaches": r"distinct|different|genuine|independent",
            "credible alternatives": r"viable|feasible|credible|realistic",
            "cross-service priority insufficient by itself": r"(?:cross.service|inter.service)[^.!?\n]*(?:not|alone|insufficient|does not|by itself)|(?:not|insufficient)[^.!?\n]*(?:cross.service|inter.service)",
            "priority is distinct from eligibility": r"priorit|prefer|higher value",
            "ineligible runs skipped": r"(?:ineligible|criteria|eligib|qualif|otherwise|not met)[\s\S]{0,240}(?:skip|omit|no run|do not run|do not start|ordinary flow)|(?:skip|omit|no run|do not run)[\s\S]{0,240}(?:ineligible|criteria|eligib|qualif|otherwise|not met)",
            "ineligible runs skipped without asking": r"without (?:asking|requesting|a (?:request|prompt))|do not (?:ask|request|prompt)|no (?:request|prompt)|don't ask|only (?:ask|request|prompt)[^.!?\n]*(?:eligib|qualif|criteria)",
            "prior operator permission": r"operator[\s\S]{0,180}(?:authori[sz]|approv|permission|consent)|(?:authori[sz]|approv|permission|consent)[\s\S]{0,180}operator",
            "approval before running": r"(?:before|prior|until|only after|unless)[\s\S]{0,140}(?:authori[sz]|approv|permission|consent|run|launch|start)|(?:authori[sz]|approv|permission|consent)[\s\S]{0,140}(?:before|prior|until|only after|unless)",
            "declined or absent authorization is a no-run path": (
                r"(?:declin|denied|refus|no (?:approval|authorization|permission|consent)|without (?:approval|authorization|permission|consent)|not authori[sz]|not granted|unless.*authori[sz])[^.!?\n]*(?:skip|do not|no run|no experiment|no variant|not run|never|normal|ordinary)"
                r"|(?:skip|do not|no run|no experiment|no variant|not run|never)[^.!?\n]*(?:declin|denied|refus|without|not granted|no (?:approval|authorization|permission|consent))"
            ),
        })

    def test_variants_compare_the_same_independent_evidence_from_an_isolated_original(self):
        policy = section_for(reference("validation"), r"competing approaches|best.of.n|variants?")
        self.assert_concepts(policy, {
            "isolated original workspaces": r"isolat[\s\S]{0,240}ORIGINAL|ORIGINAL[\s\S]{0,240}isolat",
            "staged work retained": r"\bstaged\b",
            "dirty bytes retained": r"dirty|unstaged",
            "untracked inputs retained": r"\buntracked\b",
            "no sibling visibility": r"(?:no|never|not|without|blind|isolat)[^.!?\n]*(?:sibling|other variants|other candidates)|(?:sibling|other variants|other candidates)[^.!?\n]*(?:no|never|not|blind|isolat)|blind to each other",
            "common independent checks": r"(?:same|common|shared|identical|one)[\s\S]{0,180}(?:tests?|checks?)",
            "independently authored test expectations": r"independent[\s\S]{0,160}(?:tests?|checks?|expectations?)|(?:tests?|checks?|expectations?)[\s\S]{0,160}independent",
            "selection based on evidence": r"evidence[\s\S]{0,180}(?:select|choos|rank|compar)|(?:select|choos|rank|compar)[\s\S]{0,180}evidence",
            "not a panel vote": r"(?:no|never|not|without|rather than|instead of|avoid|reject)[^.!?\n]*(?:panel|vot|committee|majority)|(?:panel|vot|committee|majority)[^.!?\n]*(?:no|never|not|without|unnecessar|not require)",
        })

    def test_simplifier_is_an_advisory_reader_with_separate_inspections_and_owner_repairs(self):
        prompt = role("simplifier")
        source = prompt + "\n\n" + skill("antislop")
        self.assert_concepts(source, {
            "subtraction pass": r"subtract|remov(?:e|al|ing)|delet(?:e|ion|ing)",
            "no-op is valid": r"no.op|nothing to (?:change|remove)|no (?:(?:useful|justified|actionable|safe) )?(?:change|simplification|finding)",
            "separate scoped production and test inspections": r"(?:separat|blind|independent)[\s\S]{0,220}(?:production|implementat)[\s\S]{0,220}test|(?:production|implementat)[\s\S]{0,220}test[\s\S]{0,220}(?:separat|blind|independent)|(?:separat|blind|independent)[\s\S]{0,220}test[\s\S]{0,220}(?:production|implementat)",
            "owner repairs": r"owner[\s\S]{0,160}(?:repair|fix|change)|(?:repair|fix|change)[\s\S]{0,160}owner",
        })
        self.assert_concepts(prompt, {
            "read-only": r"read.only",
            "no child delegation": r"(?:no|never|not|without)[^.!?\n]*(?:child|delegat|spawn)",
            "no edits": r"(?:no|never|not|without)[^.!?\n]*(?:edit|writ|change|mutat|modif)",
            "no shared checks": r"(?:no|never|not|without)[^.!?\n]*(?:check|command|run|execut)",
            "no acceptance authority": r"(?:no|never|not|without)[^.!?\n]*(?:accept|close|approval|verdict|adjudicat)",
            "no Memory or record write": r"(?:no|never|not|without)[^.!?\n]*(?:Memory|records?|persist|remember|revise)",
        })

    def test_quality_deltas_and_optional_experiments_do_not_become_new_gates(self):
        validation = reference("validation")
        learning = reference("learning")
        static = section_for(validation, r"static.quality|quality delta|static analys")
        self.assert_concepts(static, {
            "delta for standard tools": r"standard|existing|conventional",
            "delta for custom tools": r"custom|additional|project.specific",
            "advisory results": r"advisory|informational|not[^.!?\n]*gate|not[^.!?\n]*acceptance",
            "no new CI": r"(?:no|never|not|without)[^.!?\n]*(?:CI|continuous integration)",
            "unavailable results explicit": (
                r"(?:unavailable|not available|missing|partial)[^.!?\n]*(?:explicit|report|record|gap|defer|(?:not|never|cannot)[^.!?\n]*(?:pass|clean|success))"
                r"|(?:explicit|report|record|gap|defer|(?:not|never|cannot)[^.!?\n]*(?:pass|clean|success))[^.!?\n]*(?:unavailable|not available|missing|partial)"
            ),
        })
        mutation = section_for(validation, r"mutation")
        self.assert_concepts(mutation, {
            "mutation needs authority": r"(?:only|must|require|before|unless|need|explicit)[\s\S]{0,140}(?:authori[sz]|approv|permission)|(?:authori[sz]|approv|permission)[\s\S]{0,140}(?:only|must|required|before)|opt.in",
            "isolation": r"isolat|disposable|separate worktree",
            "controls": r"control|unmutated|baseline",
            "exact assertion failure identified": r"(?:exact|specific|named|identify|expected)[\s\S]{0,160}assert|assert[\s\S]{0,160}(?:exact|specific|named|identify|expected)",
        })
        opt_in = r"opt.in|authori[sz]|approv|permission|explicit request|only on request|(?:explicit|operator|paid)[^.!?\n]*budget"
        for experiment in ("maintenance", "context"):
            policy = section_for(learning, experiment)
            with self.subTest(experiment=experiment):
                activity = r"eval|experiment|benchmark|matched follow.up" if experiment == "maintenance" else r"eval|experiment"
                self.assertRegex(policy, r"(?is)" + experiment + r".{0,240}(?:" + activity + r")|(?:" + activity + r").{0,240}" + experiment)
                self.assertRegex(policy, r"(?is)(?:" + experiment + r"|" + activity + r").{0,240}(?:" + opt_in + r")|(?:" + opt_in + r").{0,240}(?:" + experiment + r"|" + activity + r")")

    def test_proto_compatibility_is_mandatory_and_not_an_advisory_go_delta(self):
        # The validation procedure owns the actual two-check workflow. The
        # entrypoint must route affected proto tasks to that procedure.
        entry = skill("antislop")
        validation = reference("validation")
        common = re.split(r"(?m)^##\s+", validation, maxsplit=1)[0]
        policy = section_for(validation, r"proto(?:buf)?|production compatibility")
        self.assert_concepts(entry, {
            "proto compatibility is required in the existing cycle": (
                r"(?:mandat|required|must)[\s\S]{0,180}(?:proto(?:buf)?|Buf)"
                r"|(?:proto(?:buf)?|Buf)[\s\S]{0,180}(?:mandat|required|must)"
            ),
            "entrypoint names its validation reference": r"references/validation\.md#[^\s)\]]*(?:proto|compatib)",
        })
        # Tool discovery/identity and build authority are shared prerequisites,
        # not unique to the proto-compatibility subsection.
        self.assert_concepts(common, {
            "verify globally resolved tool identity": (
                r"(?=[\s\S]*\bPATH\b)[\s\S]*"
                r"(?:(?:verif|check)[\s\S]{0,120}(?:identity|version|provenance)"
                r"|(?:identity|version|provenance)[\s\S]{0,120}(?:verif|check))"
            ),
            "missing stale or unverified identity is unavailable, not an arbitrary executable fallback": (
                r"(?=[\s\S]*\bmissing\b)(?=[\s\S]*\bstale\b)(?=[\s\S]*\bunverified\b)"
                r"(?:[\s\S]*(?:missing|stale|unverified)[\s\S]{0,140}unavailable"
                r"|[\s\S]*unavailable[\s\S]{0,140}(?:missing|stale|unverified))"
            ),
            "no per-task build or installation": (
                r"(?:no|not|never|without|do not)[^.!?\n]*(?:build|compil|install)[^.!?\n]*(?:ad.hoc|per.task|each task|every task|during (?:a |the )?task|automatically|on demand)"
                r"|(?:no|not|never|without|do not)[^.!?\n]*(?:ad.hoc|per.task|each task|every task|during (?:a |the )?task|automatically|on demand)[^.!?\n]*(?:build|compil|install)"
                r"|(?:ad.hoc|per.task|each task|every task)[^.!?\n]*(?:build|compil|install)[^.!?\n]*(?:not|never|forbid|unavailable)"
            ),
        })
        self.assert_concepts(policy, {
            "native Buf breaking operation": r"\bBuf\s+breaking\b",
            "custom reservation check": r"\bslopcheck\s+proto-reserved\b",
            "globally installed checker is resolved through PATH": (
                r"\bPATH\b[\s\S]{0,150}(?:global|install)[\s\S]{0,150}slopcheck"
                r"|(?:global|install)[\s\S]{0,150}slopcheck[\s\S]{0,150}\bPATH\b"
                r"|slopcheck[\s\S]{0,150}\bPATH\b[\s\S]{0,150}(?:global|install)"
                r"|(?:global|install)[\s\S]{0,150}\bPATH\b[\s\S]{0,150}slopcheck"
            ),
            "both checks required": (
                r"\bboth\b[\s\S]{0,200}(?:must|require|mandat|gate)"
                r"|(?:must|require|mandat|gate)[\s\S]{0,200}\bboth\b"
                r"|(?:must|require|mandat)[\s\S]{0,160}Buf[\s\S]{0,160}protoreserved"
                r"|Buf[\s\S]{0,160}protoreserved[\s\S]{0,160}(?:must|require|mandat)"
            ),
            "use existing project's breaking-category configuration": (
                r"(?:existing|configured|repository|project)[\s\S]{0,100}(?:breaking[\s-]*)?(?:categor(?:y|ies)|rules?|configur)"
                r"|(?:breaking[\s-]*)?(?:categor(?:y|ies)|rules?|configur)[\s\S]{0,100}(?:existing|configured|repository|project)"
            ),
            "distinct from advisory Go quality delta": (
                r"(?:separat|distinct|not|outside|independent)[^.!?\n]*(?:advisory|Go[ -](?:quality|analyzer)|delta)"
                r"|(?:advisory|Go[ -](?:quality|analyzer)|delta)[^.!?\n]*(?:separat|distinct|not|outside|independent)"
            ),
            "unavailable evidence is not a compatibility success": (
                r"(?:unavailable|unknown|missing|incomplete)[\s\S]{0,180}(?:not|never|cannot|no)[^.!?\n]*(?:pass|clean|success|accept)"
                r"|(?:not|never|cannot|no)[^.!?\n]*(?:pass|clean|success|accept)[\s\S]{0,180}(?:unavailable|unknown|missing|incomplete)"
            ),
        })

    def test_proto_compatibility_uses_verified_production_history_and_exact_affected_scope(self):
        analysis = skill("task-analyze")
        policy = section_for(reference("validation"), r"proto(?:buf)?|production compatibility")
        self.assert_concepts(analysis, {
            "analysis identifies production baseline provenance": r"(?:production|deployed|released)[\s\S]{0,160}(?:baseline|ref|commit|tag)|(?:baseline|ref|commit|tag)[\s\S]{0,160}(?:production|deployed|released)",
            "analysis maps affected proto scope": (
                r"(?:owned|tracked)\s+source[- ]to[- ]descriptor[^.!?\n]*mapping[\s\S]{0,250}scope"
                r"|scope[\s\S]{0,250}(?:owned|tracked)\s+source[- ]to[- ]descriptor[^.!?\n]*mapping"
            ),
        })
        self.assert_concepts(policy, {
            "native comparator uses explicit verified production Git refs": (
                r"(?:verified|explicit|proven|actual|confirm)[\s\S]{0,180}(?:production|deployed|released)[\s\S]{0,140}(?:Git|commit|SHA|ref|tag)"
                r"|(?:production|deployed|released)[\s\S]{0,140}(?:Git|commit|SHA|ref|tag)[\s\S]{0,180}(?:verified|explicit|proven|actual|confirm)"
            ),
            "native Buf comparator is explicit": r"--against\b",
            "native Buf retains production module and import ownership metadata": (
                r"(?:Buf|native comparator|--against)[\s\S]{0,350}(?:module|partition)[\s\S]{0,250}(?:import|dependenc|ownership)"
                r"|(?:import|dependenc|ownership)[\s\S]{0,250}(?:module|partition)[\s\S]{0,350}(?:Buf|native comparator|--against)"
            ),
            "custom checker uses separate complete FileDescriptorSets": (
                r"(?=[\s\S]*--as-file-descriptor-set\b)"
                r"(?:[\s\S]*(?:separate|distinct)[\s\S]{0,60}(?:full|complete|linked)[\s\S]{0,60}(?:FileDescriptorSet|descriptor sets?)[\s\S]{0,180}(?:custom|proto-reserved|reservation)"
                r"|[\s\S]*(?:custom|proto-reserved|reservation)[\s\S]{0,180}(?:separate|distinct)[\s\S]{0,60}(?:full|complete|linked)[\s\S]{0,60}(?:FileDescriptorSet|descriptor sets?))"
            ),
            "plain descriptor sets do not replace module-aware native Buf inputs": (
                r"(?:plain|raw|bare|binary|flattened)[\s\S]{0,100}(?:FileDescriptorSet|descriptor set|--as-file-descriptor-set)[\s\S]{0,180}(?:not|never|insufficient)[\s\S]{0,100}(?:Buf|compar)"
                r"|(?:Buf|compar)[\s\S]{0,180}(?:not|never|insufficient)[\s\S]{0,100}(?:plain|raw|bare|binary|flattened)[\s\S]{0,100}(?:FileDescriptorSet|descriptor set|--as-file-descriptor-set)"
            ),
            "branch or merge-base is not the production comparator": (
                r"(?:not|never|rather than|instead of|no|do not)[^.!?\n]*(?:branch|merge.base)"
                r"|(?:branch|merge.base)[^.!?\n]*(?:not|never|isn't|mustn't|cannot)"
            ),
            "verified absence of production history is distinct from unavailable evidence": (
                r"(?:verified|confirm|prove|proven|establish)[\s\S]{0,120}(?:no.production.history|no production|never[ -](?:published|released|deployed))"
                r"|(?:no.production.history|no production|never[ -](?:published|released|deployed))[\s\S]{0,120}(?:verified|confirm|prove|proven|establish)"
            ),
            "no production comparator only when absence is established": (
                r"(?:no.production.history|no production|never[ -](?:published|released|deployed))[\s\S]{0,250}(?:skip|no|not applicable|no-op|unneeded)[^.!?\n]*(?:Buf|compar)"
                r"|(?:skip|no|not applicable|no-op|unneeded)[^.!?\n]*(?:Buf|compar)[\s\S]{0,250}(?:no.production.history|no production|never[ -](?:published|released|deployed))"
            ),
            "the custom check still runs with verified no production history": (
                r"(?:protoreserved|custom|reservation)[\s\S]{0,180}--no-production-history"
                r"|--no-production-history[\s\S]{0,180}(?:protoreserved|custom|reservation)"
            ),
            "owned actual proto source-to-descriptor mapping": (
                r"(?:owned|tracked)\s+source[- ]to[- ]descriptor[^.!?\n]*mapping"
            ),
            "scope uses full descriptor file names of affected owned sources": (
                r"(?:full|exact)\s+descriptor\s+file[- ]names?[^.!?\n]*(?:affected|surviving)[^.!?\n]*owned\s+sources?"
                r"|(?:affected|surviving)[^.!?\n]*owned\s+sources?[^.!?\n]*(?:full|exact)\s+descriptor\s+file[- ]names?"
            ),
            "descriptor generation is fresh per schema revision": r"(?:fresh|regenerat|generat|build)[\s\S]{0,180}(?:descriptor|FileDescriptorSet)|(?:descriptor|FileDescriptorSet)[\s\S]{0,180}(?:fresh|regenerat|generat|build)",
            "old production history and its dependency schemas are needed": r"(?:histor|older|past|prior)[\s\S]{0,250}(?:import|dependenc)|(?:import|dependenc)[\s\S]{0,250}(?:histor|older|past|prior)",
            "deleted proto files remain covered by native Buf": (
                r"(?:delet|remov)[\s\S]{0,180}(?:Buf|buf breaking)"
                r"|(?:Buf|buf breaking)[\s\S]{0,180}(?:delet|remov)"
            ),
            "custom no-op only for deleted or empty surviving descriptor scope": (
                r"(?:custom|protoreserved|reservation)[\s\S]{0,180}(?:no.op|not applicable|skip)[\s\S]{0,180}(?:delet|no surviving|no current|none remain|empty scope)"
                r"|(?:delet|no surviving|no current|none remain|empty scope)[\s\S]{0,180}(?:custom|protoreserved|reservation)[\s\S]{0,180}(?:no.op|not applicable|skip)"
            ),
        })

    def test_real_operator_correction_routes_to_conductor_and_supervisor_memory(self):
        conductor = skill("conductor")
        learning = reference("learning")
        supervisor = role("supervisor")
        self.assert_concepts(conductor + "\n\n" + learning, {
            "actual operator correction": r"(?:actual|real|verified|confirmed)[^.!?\n]*operator[^.!?\n]*correct|operator[^.!?\n]*correct[^.!?\n]*(?:actual|real|verified|confirmed)|operator correction",
            "feedback is reasoned": r"(?:reason|assess|explain|rationale|evidence)[\s\S]{0,160}(?:feedback|respond|response|correct)|(?:feedback|respond|response|correct)[\s\S]{0,160}(?:reason|assess|explain|rationale|evidence)",
            "conductor handles correction": r"conductor[\s\S]{0,240}(?:operator correction|feedback|response)|(?:operator correction|feedback|response)[\s\S]{0,240}conductor",
            "registry of verified corrections": r"(?:anti.pattern|registry)[\s\S]{0,400}(?:verif|confirm|actual)[\s\S]{0,180}correct|(?:verif|confirm|actual)[\s\S]{0,180}correct[\s\S]{0,400}(?:anti.pattern|registry)",
        })
        self.assert_concepts(supervisor + "\n\n" + learning, {
            "agent action": r"(?:agent|role)[^.!?\n]*(?:did|action|behavior|behaviour|acted|decision)",
            "agent's reasoning": r"\bwhy\b|rationale|reasoning",
            "operator feedback": r"operator[^.!?\n]*(?:said|correction|feedback|request|expect)",
            "assessment": r"assess",
            "lesson": r"lesson",
            "supervisor owns Memory persistence": r"supervisor[\s\S]{0,240}(?:Memory|UMP)|(?:Memory|UMP)[\s\S]{0,240}supervisor",
            "preserve visibility": r"(?:retain|preserv|keep|same|unchanged)[^.!?\n]*visibilit|visibilit[^.!?\n]*(?:retain|preserv|keep|same|unchanged)",
            "owner": r"\bowner\b",
            "pending when persistence unavailable": r"(?:unavailable|missing|uncertain)[^.!?\n]*pending|pending[^.!?\n]*(?:unavailable|missing|uncertain)",
        })


if __name__ == "__main__":
    unittest.main()
