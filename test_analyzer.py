"""Unit tests covering parsing, matching, storage, and error handling."""

import os
import unittest

from exceptions import FileLoadError, ParseError
from matcher import match_candidate
from models import JobRequirement
from parser import load_resume_from_file, parse_resume
from storage import load_results, save_results


class TestIntelligentResumeAnalyzer(unittest.TestCase):
    """Test suite for core modules and edge cases."""

    def test_valid_resume_parsing_and_matching(self):
        text = load_resume_from_file("sample_resume.txt")
        candidate = parse_resume(text)
        self.assertEqual(candidate.name, "Rahul Sharma")
        self.assertEqual(candidate.email, "rahul.sharma@example.com")
        self.assertIn("Python", candidate.skills)

        job = JobRequirement("AI Engineer", ["Python", "Docker"], 2.0, "B.Tech")
        result = match_candidate(candidate, job)
        self.assertEqual(result["total_score"], 100.0)
        self.assertEqual(result["recommendation"], "STRONGLY RECOMMEND")

    def test_missing_file_raises_error(self):
        with self.assertRaises(FileLoadError):
            load_resume_from_file("non_existent_resume.txt")

    def test_empty_resume_raises_parse_error(self):
        with self.assertRaises(ParseError):
            parse_resume("   ")

    def test_json_save_and_load(self):
        test_file = "test_output.json"
        save_results([{"name": "Test"}], filepath=test_file)
        loaded = load_results(filepath=test_file)
        self.assertEqual(loaded["total_candidates"], 1)
        os.remove(test_file)


if __name__ == "__main__":
    unittest.main()
