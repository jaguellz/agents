"""Acceptance of scraper routing, task source scope and evidence handoff."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
ALL_TASK_ANALYSIS = r"\b(?:every|each|all)\s+(?:new\s+)?(?:task\s+)?analys(?:is|es)\b"
ASSIGNED_SCRAPER_READS_TASK_SOURCES = (
    r"\bonly\s+(?:the\s+)?assigned\s+`?scrapers?`?(?:\s+agents?)?\s+reads?\s+task\s+sources?\b"
)


class ScraperEvidencePackageIntegrationTest(unittest.TestCase):
    def assert_concepts(self, text, concepts):
        for concept, pattern in concepts.items():
            with self.subTest(concept=concept):
                self.assertRegex(text, "(?is)" + pattern)

    def test_active_conductor_assigns_scraper_before_dependent_analysis(self):
        source = (ROOT / "skills/conductor/SKILL.md").read_text()
        heading = "## Evidence, baseline and handoffs\n"
        self.assertIn(heading, source)
        routing = source.split(heading, 1)[1].split("\n## ", 1)[0]
        self.assert_concepts(routing, {
            "each task analysis assigns scraper before dependent reasoning": (
                rf"(?=[^.!?\n]*{ALL_TASK_ANALYSIS})"
                r"(?=[^.!?\n]*(?:\b(?:assign|dispatch|engage)\w*\b[^.!?\n]{0,70}\bscraper\b"
                r"[^.!?\n]{0,120}\bbefore\b[^.!?\n]{0,55}\b(?:reason|analys|plan|design|interpret)"
                r"|\bbefore\b[^.!?\n]{0,100}\b(?:reason|analys|plan|design|interpret)"
                r"[^.!?\n]{0,90}\b(?:assign|dispatch|engage)\w*\b[^.!?\n]{0,70}\bscraper\b))"
            ),
            "compact analysis is included": (
                r"\bcompact\b.{0,100}\b(?:analysis|planning|conductor|floor)\b"
                r"|\b(?:analysis|planning|conductor|floor)\b.{0,100}\bcompact\b"
            ),
            "code and design are included": r"\bcode\b.{0,45}\bdesign\b",
            "supplied evidence stays in scope": (
                r"\b(?:supplied|existing|sufficient)\b[^.!?\n]*\b(?:evidence|package)\b"
                r"|\b(?:evidence|package)\b[^.!?\n]*\b(?:supplied|provided)\b"
            ),
            "unavailable role or source leaves an evidence gap": (
                r"(?=[^\n]*\b(?:unavailable|missing|cannot|can't)\b)"
                r"(?=[^\n]*\b(?:scraper|role|sources?)\b)(?=[^\n]*\bgap\b)"
            ),
            "only the assigned scraper reads task sources": ASSIGNED_SCRAPER_READS_TASK_SOURCES,
            "follow-ups and resumed rechecks prefer the same scraper when prior context helps": (
                r"\bmissing facts?\b[^.!?\n]*\bfollow.ups?\b[^.!?\n]*\brechecks?\b"
                r"[^.!?\n]*\bresum\w*\b[^.!?\n]*\bprefer\b[^.!?\n]*\bsame scraper\b"
                r"[^.!?\n]*\bwhen\b[^.!?\n]*\bcontext\b[^.!?\n]*\bhelps?\b"
            ),
            "fresh perspective, overloaded context or unavailability can each warrant a fresh scraper": (
                r"\bassign\b[^.!?\n]*\bfresh scraper\b(?=[^.!?\n]*\bfresh perspective\b)"
                r"(?=[^.!?\n]*\bcontext\b[^.!?\n]*\boverload\w*\b)"
                r"(?=[^.!?\n]*\b(?:assignee|scraper)\b[^.!?\n]*\bunavailable\b)"
            ),
            "each coherent question has one active collector": r"\bone active (?:collector|scraper) per coherent question\b",
            "independent questions can run in parallel with separate assigned scrapers": (
                r"\bindependent questions\b[^.!?\n]*\bparallel\b"
                r"[^.!?\n]*\bseparate assigned scrapers\b"
            ),
            "the replacement receives concise verified findings, evidence locations and gaps": (
                r"\breplacement\b[^.!?\n]*\bpass\b(?=[^.!?\n]*\bconcise verified findings\b)"
                r"(?=[^.!?\n]*\blinks?\b[^.!?\n]*\blocators?\b)"
                r"(?=[^.!?\n]*\bcoverage gaps?\b)(?=[^.!?\n]*\bnew frozen assignment\b)"
            ),
            "raw material remains in the original collector's context": (
                r"\bkeep raw material\b[^.!?\n]*\boriginal collector's context\b"
            ),
            "an unassignable scraper leaves an explicit gap and dependent work pending": (
                r"\bno scraper can be assigned\b[^.!?\n]*\brecord\b[^.!?\n]*\bgap\b"
                r"[^.!?\n]*\bleave dependent work pending\b"
            ),
            "the handoff contains only concise findings and gaps with support for every claim": (
                r"(?=[^.!?\n]*\bonly\s+(?:concise|compact)\s+findings\s+and\s+gaps\b)"
                r"(?=[^.!?\n]*\bdirect\s+links?\b)(?=[^.!?\n]*\bprecise\s+locators?\b)"
                r"(?=[^.!?\n]*\b(?:each|every|all)\s+factual\s+claims?\b[^.!?\n]*\binferences?\b)"
            ),
        })

    def test_root_applies_scraper_routing_to_specialized_analysis(self):
        source = (ROOT / "MAIN.md").read_text()
        self.assert_concepts(source, {
            "root conductor routes each analysis, including specialized and plugin entry points": (
                r"(?=[^.!?\n]*\broot(?:\s+chat)?\s+conductor\b)(?=[^.!?\n]*\bscraper\b)"
                rf"(?=[^.!?\n]*{ALL_TASK_ANALYSIS})"
                r"(?=[^.!?\n]*\bspeciali[sz]ed\b)(?=[^.!?\n]*\bplugins?\b)"
            ),
            "even a single fact or link goes to the assigned scraper": (
                ASSIGNED_SCRAPER_READS_TASK_SOURCES
                + r"[^.!?\n]*\b(?:one|single)\s+fact\s+or\s+link\b"
            ),
            "the root prefers continuity when prior context helps": (
                r"\bprefer\b[^.!?\n]*\bsame scraper\b[^.!?\n]*\bwhen\b"
                r"[^.!?\n]*\bcontext\b[^.!?\n]*\bhelps?\b"
            ),
            "review remains independent": r"\bindependent\s+reviews?\b",
        })

    def test_conductor_preserves_operational_collection_and_other_procedures(self):
        source = (ROOT / "skills/conductor/SKILL.md").read_text()
        operational_sources = source + "\n" + (ROOT / "agents/prompts/conductor.md").read_text()
        self.assert_concepts(operational_sources, {
            "substantial collection routes to scraper": (
                r"\bsubstantial\b.{0,65}\bcollection\b.{0,160}\bscraper\b"
                r"|\bscraper\b.{0,160}\bsubstantial\b.{0,65}\bcollection\b"
            ),
            "multi-source collection": r"multi.source|multiple sources",
            "repeated collection": r"repeat",
            "large collection": r"large|substantial|broad",
            "unknown volume": r"unknown.{0,60}(?:volume|size)|(?:volume|size).{0,60}unknown",
            "operational collection": r"telemetry|operational",
            "release status": r"release",
            "threads and documents": r"threads?|discussions?",
            "broad search": r"broad.{0,40}search|search.{0,40}broad",
            "reuse collected evidence": r"\breus\w*\b[^.!?\n]*\b(?:evidence|excerpts?|aggregates?)\b|\bavoid\s+duplicat",
        })
        self.assert_concepts(source, {
            "scraper routing includes standalone fact, line and link lookups": (
                r"\bstandalone\s+(?:lookups?|checks?)\b[^.!?\n]*\b(?:single|one)\s+fact\b"
                r"[^.!?\n]*\bline\b[^.!?\n]*\blink\b"
            ),
            "review remains independent": r"\bindependent (?:implementation |contract )?reviews?\b",
        })

    def test_task_analysis_entry_points_route_evidence_through_scraper(self):
        for skill in ("coop-plan", "task-analyze"):
            with self.subTest(skill=skill):
                source = (ROOT / "skills" / skill / "SKILL.md").read_text()
                self.assertRegex(
                    source,
                    r"(?i)(?:^|[.!?\n])\s*(?=[^.!?\n]*\banalys(?:is|es)\b)"
                    r"(?![^.!?\n]*\b(?:optionally|may|when useful|if available)\b)"
                    r"(?=[^.!?\n]*\b(?:assign|requir|obtain|request|rout|ensur|dispatch)\w*\b"
                    r"[^.!?\n]{0,110}\bscraper\b)",
                )

    def test_scraper_reports_source_coverage_and_supports_each_claim(self):
        source = (ROOT / "agents/prompts/scraper.md").read_text()
        self.assert_concepts(source, {
            "direct verifiable evidence for each factual claim and inference": (
                r"\b(?:each|every)\b.{0,35}\bfactual claims?\b.{0,60}\binferences?\b"
                r".{0,160}\b(?:direct\b.{0,35}\bverifiable|verifiable\b.{0,35}\bdirect)\b"
                r".{0,65}\b(?:references?|sources?|links?)\b"
                r"|\b(?:direct\b.{0,35}\bverifiable|verifiable\b.{0,35}\bdirect)\b"
                r".{0,65}\b(?:references?|sources?|links?)\b"
                r".{0,120}\b(?:each|every)\b.{0,35}\bfactual claims?\b.{0,60}\binferences?\b"
            ),
            "repository sources": r"\b(?:repository|repositories|code|checkout)\b",
            "task-relevant documentation": r"\b(?:documentation|documents?|contracts?)\b",
            "follow relevant links": (
                r"\bfollow\w*\b[^.!?\n]*\brelevant\s+(?:links?|references?)\b"
                r"|\bfollow\w*\b[^.!?\n]*\b(?:links?|references?)\b[^.!?\n]*\brelevant\b"
            ),
            "illustrate both sides of a boundary": r"\bboth sides\b",
            "inspect relevant source revisions": (
                r"\b(?:sources?|contracts?)\b[^\n]*\b(?:revisions?|versions?)\b"
                r"|\b(?:revisions?|versions?)\b[^\n]*\b(?:sources?|contracts?)\b"
            ),
            "provide a precise locator when a URL is unavailable": (
                r"(?=[^.!?\n]*\b(?:no|without|unavailable|absent)\b)(?=[^.!?\n]*\burls?\b)"
                r"(?=[^.!?\n]*\b(?:precise|exact|stable|retrievable)\b[^.!?\n]*\b(?:locators?|locations?)\b)"
            ),
            "link inference premises to evidence": (
                r"(?=[^.!?\n]*\bpremises?\b)(?=[^.!?\n]*\b(?:links?|references?|citations?|cite\w*)\b)"
            ),
            "distinguish unavailable, irrelevant and empty source results": (
                r"(?=[^\n]*\b(?:sources?|coverage|statuses?)\b)(?=[^\n]*\b(?:unavailable|inaccessible)\b)"
                r"(?=[^\n]*\b(?:irrelevant|out of scope|not relevant)\b)"
                r"(?=[^\n]*\b(?:empty|no results?|no matches?)\b)"
            ),
        })

    def test_evidence_sources_come_from_the_current_assignment(self):
        conductor = (ROOT / "skills/conductor/SKILL.md").read_text()
        self.assert_concepts(conductor, {
            "the request identifies the relevant source scope": (
                r"(?=[^.!?\n]*\bscraper\b)(?=[^.!?\n]*\bquestion\b)"
                r"(?=[^.!?\n]*\bscope\b)"
            ),
            "authorization comes from operator or project instructions": (
                r"(?=[^.!?\n]*\bsources?\b)(?=[^.!?\n]*\bauthori[sz]\w*\b)"
                r"(?=[^.!?\n]*\boperator\b)(?=[^.!?\n]*\bproject instructions\b)"
            ),
        })
        scraper = (ROOT / "agents/prompts/scraper.md").read_text()
        self.assert_concepts(scraper, {
            "the scraper consults relevant sources inside the authorized assignment": (
                r"(?=[^.!?\n]*\brelevant sources?\b)(?=[^.!?\n]*\bauthori[sz]\w*\b)"
                r"(?=[^.!?\n]*\bassignment\b)"
            ),
            "available read-only tools obey source access rules": (
                r"(?=[^.!?\n]*\b(?:surfaced|available|exposed)\b)(?=[^.!?\n]*\bread.only\b)"
                r"(?=[^.!?\n]*\btools?\b)(?=[^.!?\n]*\baccess\b)"
            ),
            "a source access gap is reported with affected claims": (
                r"(?=[^.!?\n]*\b(?:incomplete|missing|gap)\b)(?=[^.!?\n]*\bcoverage\b)"
                r"(?=[^.!?\n]*\bclaims?\b)"
            ),
        })

    def test_scraper_returns_bounded_reusable_evidence(self):
        source = (ROOT / "agents/prompts/scraper.md").read_text()
        self.assert_concepts(source, {
            "bounded source scope": r"scope|bounded",
            "service and environment": r"service.{0,100}environment|environment.{0,100}service",
            "release identity": r"release",
            "timestamp or revision": r"date|time|revision",
            "retrievable source or query": r"query|retriev|source",
            "result counts": r"(?:result|sample|record|match).{0,80}count|count.{0,80}(?:result|sample|record|match)",
            "limits and uncertainty": r"limit",
            "relevant excerpts": r"excerpt",
            "contradictions": r"contradict|conflict",
            "unknowns": r"unknown",
            "sanitization": r"saniti|redact",
            "no raw payload dump": r"(?:no |not|never|keep).{0,150}(?:raw|payload)|(?:raw|payload).{0,100}(?:out|no |not|never)",
            "reuse": r"reuse",
            "repeated sample deltas": r"delta",
            "no rollout or causal decision": r"(?:no |not|never|do not|must not|cannot).{0,200}(?:rollout|safety|causal|diagnos)",
            "handoff through conductor": r"conductor",
        })
