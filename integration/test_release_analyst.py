"""Scraper routing and evidence packaging acceptance.

These static instruction checks do not establish model efficacy, live provider
access or the safety of any actual release. Skill delivery is exercised by the
installer integration suite.
"""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ScraperEvidencePackageIntegrationTest(unittest.TestCase):
    def assert_concepts(self, text, concepts):
        for concept, pattern in concepts.items():
            with self.subTest(concept=concept):
                self.assertRegex(text, "(?is)" + pattern)

    def test_active_conductor_requires_scraper_for_new_task_analysis(self):
        source = (ROOT / "skills/conductor/SKILL.md").read_text()
        heading = "## Evidence, baseline and handoffs\n"
        self.assertIn(heading, source)
        routing = source.split(heading, 1)[1].split("\n## ", 1)[0]
        self.assert_concepts(routing, {
            "all new task analysis is in scope": (
                r"\b(?:every|each|all)\b.{0,40}\bnew\b.{0,45}\b(?:task analys[ei]s|analysis)\b"
                r"|\bnew task analysis\b.{0,100}\b(?:always|must|requires?|mandatory)\b"
            ),
            "scraper is assigned before dependent reasoning": (
                r"\bassign\w*\b.{0,70}\bscraper\b.{0,120}\bbefore\b.{0,55}\b(?:reason|analys|plan|design|interpret)"
                r"|\bbefore\b.{0,100}\b(?:reason|analys|plan|design|interpret).{0,90}\bassign\w*\b.{0,70}\bscraper\b"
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
            "dependent work cannot silently bypass the gap": (
                r"\b(?:block|defer|stop)\w*\b[^.!?\n]*\bdependent\b"
                r"|\bleave\s+dependent\s+conclusions?\s+open\b"
                r"|\b(?:do not|never|must not)\s+(?:silently\s+)?bypass\b"
            ),
        })

    def test_root_applies_scraper_routing_to_specialized_analysis(self):
        source = (ROOT / "MAIN.md").read_text()
        self.assert_concepts(source, {
            "root conductor owns scraper routing for every new analysis": (
                r"(?=[^\n]*\broot(?:\s+chat)?\s+conductor\b)(?=[^\n]*\bscraper\b)"
                r"(?=[^\n]*\b(?:every|each|all)\s+new\s+(?:task\s+)?analys[ei]s\b)"
            ),
            "specialized and plugin skills follow that routing": (
                r"(?=[^\n]*\bspeciali[sz]ed\b)(?=[^\n]*\bplugins?\b)"
                r"(?=[^\n]*\b(?:routing|rule|gate|scraper)\b)"
            ),
            "standalone fact checks remain direct": (
                r"\b(?:standalone|atomic|bounded|single.source)\b[^.!?\n]*\b(?:fact\w*|lookups?|verification)\b"
            ),
            "review remains independent": r"\bindependent\s+reviews?\b",
            "resume follows the recorded protocol": r"\brecorded\s+(?:lifecycle\s+)?protocols?\b",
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
            "later missing facts or rechecks go directly to the assigned scraper": (
                r"(?=[^.!?\n]*(?:missing facts?|source rechecks?|(?:later|new) evidence gaps?))"
                r"(?=[^.!?\n]*(?:direct(?:ly)?|address))"
                r"(?=[^.!?\n]*(?:same|already assigned|existing)[^.!?\n]{0,40}\bscraper\b)"
            ),
            "reuse collected evidence": r"\breus\w*\b[^.!?\n]*\b(?:evidence|excerpts?|aggregates?)\b|\bavoid\s+duplicat",
            "one collector per coherent question": r"\bone\s+(?:collector|scraper)\s+per\s+(?:coherent\s+)?question\b|\bavoid\s+(?:ceremonial\s+)?fan.?out\b",
        })
        self.assert_concepts(source, {
            "atomic fact checks remain direct": (
                r"\b(?:atomic|narrow(?:ly)? bounded|single)\b.{0,70}\b(?:fact|lookup|verification)\b"
                r".{0,65}\b(?:direct|usual|remain\w*)\b"
                r"|\b(?:atomic|narrow(?:ly)? bounded|single)\b.{0,70}\bdirect\b"
                r".{0,65}\b(?:fact|lookup|verification)\b"
            ),
            "review remains independent": r"\bindependent (?:implementation |contract )?reviews?\b",
            "resume follows the recorded protocol": r"\b(?:resum\w*|continu\w*)\b.{0,130}\brecorded\b.{0,60}\bprotocol\b",
        })

    def test_task_analysis_entry_points_route_evidence_through_scraper(self):
        for skill in ("coop-plan", "task-analyze"):
            with self.subTest(skill=skill):
                source = (ROOT / "skills" / skill / "SKILL.md").read_text()
                self.assertRegex(
                    source,
                    r"(?is)\b(?:new|standalone)\b.{0,70}\b(?:task|work|analysis|intake)\b"
                    r".{0,240}\b(?:assign|requir|obtain|request|rout|ensur|wait|dispatch)\w*\b"
                    r".{0,120}\bscraper\b",
                )

    def test_scraper_bounds_provider_coverage_and_supports_each_claim(self):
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

    def test_active_evidence_routing_requires_no_work_provider(self):
        providers = r"(?i)\b(?:Chatzone|Confluence|Proto Registry|JIT|ITC|ORD|REpublic)\b"
        sources = (
            "MAIN.md", "skills/conductor/SKILL.md",
            "skills/task-analyze/SKILL.md", "agents/prompts/scraper.md",
        )
        for relative_path in sources:
            with self.subTest(path=relative_path):
                self.assertNotRegex((ROOT / relative_path).read_text(), providers)

    def test_scraper_returns_bounded_reusable_evidence_without_rollout_decisions(self):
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
