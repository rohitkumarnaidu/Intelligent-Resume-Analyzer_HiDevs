"""Golden-resume evaluation suite for the deterministic engine.

Runs fully offline (use_llm=False) so CI catches extraction/scoring
regressions without a Groq dependency. Bands are intentionally wide:
they pin behavior classes, not exact arithmetic (unit tests pin that).
"""

import json
import unittest
from pathlib import Path

from resume_analyzer.matcher import match_candidate
from resume_analyzer.models import JobRequirement
from resume_analyzer.parser import parse_resume

CASES_PATH = Path(__file__).parent / "golden_cases.json"


class TestGoldenEval(unittest.TestCase):
    def test_golden_cases(self):
        cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cases), 5)
        for case in cases:
            with self.subTest(case=case["name"]):
                expected = case["expected"]
                candidate = parse_resume(case["resume_text"], use_llm=False)
                job = JobRequirement(**case["job"])
                result = match_candidate(candidate, job, use_llm=False)

                self.assertEqual(result["source"], "fallback")
                self.assertGreaterEqual(result["total_score"], expected["min_score"])
                self.assertLessEqual(result["total_score"], expected["max_score"])
                self.assertEqual(result["recommendation"], expected["recommendation"])
                for skill in expected["matched_contains"]:
                    self.assertIn(skill, result["matched_skills"])
                for skill in expected["missing_contains"]:
                    self.assertIn(skill, result["missing_skills"])


if __name__ == "__main__":
    unittest.main()
