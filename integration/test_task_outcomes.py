"""Verify the documented outcome artifact consumed by offline reporting."""

import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
CONDUCTOR = ROOT / "skills/conductor"
OUTCOME_REFERENCE = "references/task-outcomes.md"


class TaskOutcomeContractIntegrationTest(unittest.TestCase):
    def test_conductor_publishes_a_complete_clean_outcome_example(self):
        skill = (CONDUCTOR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(OUTCOME_REFERENCE, skill)
        reference = (CONDUCTOR / OUTCOME_REFERENCE).read_text(encoding="utf-8")
        examples = [
            json.loads(block)
            for block in re.findall(r"(?ms)^\s*```json\s*\n(.*?)^\s*```\s*$", reference)
        ]
        clean_outcomes = [
            example for example in examples
            if isinstance(example, dict)
            and example.get("result") == "completed"
            and example.get("evidence_completeness") == "complete"
        ]
        self.assertTrue(clean_outcomes, "Expected a complete example for a completed task")
        outcome = clean_outcomes[0]

        self.assertIs(type(outcome["schema_version"]), int)
        self.assertEqual(outcome["schema_version"], 1)
        for field in ("project", "task_id", "task_kind"):
            with self.subTest(field=field):
                self.assertIsInstance(outcome[field], str)
                self.assertTrue(outcome[field].strip())
        self.assertEqual(outcome["key"], f"task-outcome:{outcome['task_id']}")
        for field in ("config_revision", "plugin_revision"):
            with self.subTest(field=field):
                if outcome[field] is not None:
                    self.assertIsInstance(outcome[field], str)
                    self.assertTrue(outcome[field].strip())
        for field in ("operator_corrections", "manual_fixes", "verification_gaps"):
            with self.subTest(field=field):
                self.assertIs(type(outcome[field]), int)
                self.assertEqual(outcome[field], 0)
        for field in ("scope_changes", "backward_routes"):
            with self.subTest(field=field):
                if outcome[field] is not None:
                    self.assertIs(type(outcome[field]), int)
                    self.assertGreaterEqual(outcome[field], 0)
        self.assertIn(outcome["first_ci"], ("passed", "failed", "not_applicable", "unknown"))
        self.assertEqual(outcome["defects"], [])


if __name__ == "__main__":
    unittest.main()
