"""Unit tests covering GenAI parsing, semantic scoring, file formats, and edge cases."""

import io
import os
import unittest
from unittest.mock import MagicMock, patch

import docx

from exceptions import FileLoadError, ParseError
from matcher import (
    SemanticMatchSchema,
    get_recommendation,
    match_candidate,
    match_candidate_with_llm,
)
from models import Candidate, JobRequirement
from parser import (
    ExtractedResumeSchema,
    extract_text_from_bytes,
    load_resume_from_file,
    parse_resume,
    parse_resume_with_llm,
)
from reporter import generate_analysis_report
from storage import load_results, save_results


class TestIntelligentResumeAnalyzer(unittest.TestCase):
    """End-to-end test suite for parsing, GenAI matching, storage, and reporting."""

    def test_valid_resume_fallback_parsing_and_matching(self):
        text = load_resume_from_file("sample_resume.txt")
        candidate = parse_resume(text, target_skills=["Python", "Docker"], use_llm=False)
        self.assertEqual(candidate.name, "Rahul Sharma")
        self.assertEqual(candidate.email, "rahul.sharma@example.com")
        self.assertIn("Python", candidate.skills)

        job = JobRequirement("AI Engineer", ["Python", "Docker"], 2.0, "B.Tech")
        result = match_candidate(candidate, job, use_llm=False)
        self.assertEqual(result["total_score"], 100.0)
        self.assertEqual(result["recommendation"], "STRONGLY RECOMMEND")

    def test_llm_structured_resume_extraction(self):
        mock_llm = MagicMock()
        mock_chain = MagicMock()
        mock_chain.invoke.return_value = ExtractedResumeSchema(
            name="Ananya Verma",
            email="ananya@ai.dev",
            skills=["Python", "PyTorch", "LangChain"],
            experience=4.0,
            education="M.Tech in AI",
        )
        with patch("parser.ChatPromptTemplate.from_messages") as mock_prompt:
            mock_prompt.return_value.__or__.return_value = mock_chain
            candidate = parse_resume_with_llm("Sample resume text", llm=mock_llm)

        self.assertEqual(candidate.name, "Ananya Verma")
        self.assertEqual(candidate.experience, 4.0)
        self.assertIn("PyTorch", candidate.skills)

    def test_llm_semantic_candidate_matching(self):
        mock_llm = MagicMock()
        mock_chain = MagicMock()
        mock_chain.invoke.return_value = SemanticMatchSchema(
            matched_skills=["Python", "Deep Learning"],
            missing_skills=["Kubernetes"],
            skill_score=40.0,
            experience_score=30.0,
            education_score=20.0,
            reasoning="PyTorch experience satisfies Deep Learning requirement.",
        )
        candidate = Candidate("Ananya Verma", "ananya@ai.dev", ["Python", "PyTorch"], 4.0, "M.Tech")
        job = JobRequirement(
            "ML Engineer", ["Python", "Deep Learning", "Kubernetes"], 3.0, "M.Tech"
        )

        with patch("matcher.ChatPromptTemplate.from_messages") as mock_prompt:
            mock_prompt.return_value.__or__.return_value = mock_chain
            result = match_candidate_with_llm(candidate, job, llm=mock_llm)

        self.assertEqual(result["total_score"], 90.0)
        self.assertEqual(result["recommendation"], "STRONGLY RECOMMEND")
        self.assertIn("Deep Learning", result["matched_skills"])

    def test_docx_bytes_extraction(self):
        doc = docx.Document()
        doc.add_paragraph("Priya Nair")
        doc.add_paragraph("priya.nair@example.com")
        doc.add_paragraph("Skills: Python, FastAPI, Docker | 3 years experience | B.Tech")
        buffer = io.BytesIO()
        doc.save(buffer)

        extracted = extract_text_from_bytes(buffer.getvalue(), "resume.docx")
        self.assertIn("Priya Nair", extracted)

    def test_unsupported_file_format_raises_error(self):
        with self.assertRaises(FileLoadError):
            extract_text_from_bytes(b"data", "resume.exe")

    def test_missing_file_raises_error(self):
        with self.assertRaises(FileLoadError):
            load_resume_from_file("non_existent_resume.txt")

    def test_empty_resume_raises_parse_error(self):
        with self.assertRaises(ParseError):
            parse_resume("   ")

    def test_recommendation_tiers_and_report_generation(self):
        self.assertEqual(get_recommendation(85), "STRONGLY RECOMMEND")
        self.assertEqual(get_recommendation(65), "RECOMMEND")
        self.assertEqual(get_recommendation(45), "MAYBE")
        self.assertEqual(get_recommendation(20), "NOT RECOMMENDED")

        candidate = Candidate("Test User", "test@example.com", ["Python"], 2.0, "B.Tech")
        job = JobRequirement("Developer", ["Python"], 1.0, "B.Tech")
        match_res = match_candidate(candidate, job, use_llm=False)
        report = generate_analysis_report(candidate, match_res)
        self.assertIn("Test User", report)
        self.assertIn("STRONGLY RECOMMEND", report)

    def test_json_save_and_load(self):
        test_file = "test_output.json"
        save_results([{"name": "Test"}], filepath=test_file)
        loaded = load_results(filepath=test_file)
        self.assertEqual(loaded["total_candidates"], 1)
        os.remove(test_file)

    def test_load_missing_json_raises_error(self):
        with self.assertRaises(FileLoadError):
            load_results(filepath="does_not_exist.json")


if __name__ == "__main__":
    unittest.main()
