"""Persistence (Phase C) and privacy-by-design (Phase D) tests."""

import unittest
from datetime import timedelta
from unittest.mock import MagicMock, patch

from resume_analyzer.database import (
    AnalysisRecord,
    AnalyzerRepository,
    AuditRecord,
    CandidateRecord,
    hash_email,
    init_db,
    make_engine,
    session_factory,
    utcnow,
)
from resume_analyzer.matcher import SemanticMatchSchema, match_candidate
from resume_analyzer.migrate import migrate_json_payload
from resume_analyzer.models import Candidate, JobRequirement


def make_match(score=80.0):
    return {
        "job_title": "AI Engineer",
        "total_score": score,
        "recommendation": "STRONGLY RECOMMEND",
        "breakdown": {"skill_score": 40.0, "experience_score": 25.0, "education_score": 15.0},
        "matched_skills": ["Python"],
        "missing_skills": ["Kubernetes"],
        "reasoning": "Solid Python background.",
        "source": "fallback",
        "model": "deterministic-fallback",
        "prompt_version": "fallback-v1",
    }


class TestPersistence(unittest.TestCase):
    def setUp(self):
        self.engine = make_engine("sqlite:///:memory:")
        init_db(self.engine)
        self.session = session_factory(self.engine)()
        self.repo = AnalyzerRepository(self.session)
        self.job = JobRequirement("AI Engineer", ["Python", "Kubernetes"], 2.0, "B.Tech")

    def tearDown(self):
        self.session.close()

    def test_candidate_deduped_by_email_hash(self):
        first = Candidate("Priya Nair", "Priya@Example.com", ["Python"], 3.0, "B.Tech")
        second = Candidate("Priya Nair", "priya@example.com", ["Python", "Docker"], 3.5, "B.Tech")

        one = self.repo.record_analysis(first, self.job, make_match(70.0), input_hash="a" * 64)
        two = self.repo.record_analysis(second, self.job, make_match(85.0), input_hash="b" * 64)

        self.assertEqual(one.candidate_id, two.candidate_id)
        self.assertEqual(self.repo.count_candidates(), 1)
        self.assertEqual(self.repo.count_analyses(), 2)
        stored = self.repo.get_candidate(one.candidate_id)
        self.assertEqual(stored.experience, 3.5)
        self.assertIn("Docker", stored.skills)

    def test_hard_delete_cascades_and_audits_without_pii(self):
        candidate = Candidate("Priya Nair", "priya@example.com", ["Python"], 3.0, "B.Tech")
        record = self.repo.record_analysis(candidate, self.job, make_match(), input_hash="c" * 64)

        self.assertTrue(self.repo.delete_candidate(record.candidate_id))
        self.assertIsNone(self.repo.get_candidate(record.candidate_id))
        self.assertIsNone(self.repo.get_analysis(record.id))

        audits = (
            self.session.query(AuditRecord).filter_by(action="candidate_deleted").all()
        )
        self.assertEqual(len(audits), 1)
        self.assertEqual(audits[0].candidate_hash, hash_email("priya@example.com"))
        self.assertNotIn("Priya", str(audits[0].details))

    def test_purge_expired_candidates(self):
        old = Candidate("Old Person", "old@example.com", ["Python"], 3.0, "B.Tech")
        fresh = Candidate("New Person", "new@example.com", ["Python"], 3.0, "B.Tech")
        self.repo.record_analysis(old, self.job, make_match(), input_hash="d" * 64)
        self.repo.record_analysis(fresh, self.job, make_match(), input_hash="e" * 64)

        stale = (
            self.session.query(CandidateRecord)
            .filter_by(email_hash=hash_email("old@example.com"))
            .one()
        )
        stale.created_at = utcnow() - timedelta(days=31)
        self.session.commit()

        self.assertEqual(self.repo.purge_expired(retention_days=30), 1)
        self.assertEqual(self.repo.count_candidates(), 1)
        remaining = self.session.query(CandidateRecord).one()
        self.assertEqual(remaining.email_hash, hash_email("new@example.com"))

    def test_json_migration_imports_and_dedupes(self):
        candidate = {
            "name": "Rahul Sharma",
            "email": "rahul@example.com",
            "skills": ["Python"],
            "experience": 3.5,
            "education": "B.Tech",
            "extraction_source": "llm",
        }
        payload = {
            "results": [
                {
                    "candidate": candidate,
                    "match": {
                        "job_title": "AI Engineer",
                        "total_score": 90.0,
                        "recommendation": "STRONGLY RECOMMEND",
                        "breakdown": {
                            "skill_score": 45.0,
                            "experience_score": 30.0,
                            "education_score": 15.0,
                        },
                        "matched_skills": ["Python"],
                        "missing_skills": [],
                        "reasoning": "Legacy result.",
                    },
                },
                {
                    "candidate": candidate,
                    "match": {
                        "job_title": "Backend Engineer",
                        "total_score": 60.0,
                        "recommendation": "RECOMMEND",
                        "breakdown": {
                            "skill_score": 30.0,
                            "experience_score": 20.0,
                            "education_score": 10.0,
                        },
                        "matched_skills": ["Python"],
                        "missing_skills": ["Docker"],
                        "reasoning": "Legacy result 2.",
                    },
                },
            ]
        }

        counts = migrate_json_payload(payload, self.repo)
        self.assertEqual(counts["analyses"], 2)
        self.assertEqual(counts["candidates"], 1)
        migrated = self.session.query(AnalysisRecord).filter_by(source="migrated").all()
        self.assertEqual(len(migrated), 2)


class TestScoringPrivacy(unittest.TestCase):
    def test_scoring_payload_excludes_name_and_email(self):
        mock_chain = MagicMock()
        mock_chain.invoke.return_value = SemanticMatchSchema(
            matched_skills=["Python"],
            missing_skills=[],
            skill_score=50.0,
            experience_score=30.0,
            education_score=20.0,
            reasoning="Strong match.",
        )
        candidate = Candidate(
            "Priya Secretname", "priya@secret.example", ["Python"], 4.0, "B.Tech"
        )
        job = JobRequirement("Developer", ["Python"], 2.0, "B.Tech")

        with patch("resume_analyzer.matcher.ChatPromptTemplate.from_messages") as mock_prompt:
            mock_prompt.return_value.__or__.return_value = mock_chain
            match_candidate(candidate, job, llm=MagicMock())

        payload = mock_chain.invoke.call_args[0][0]
        self.assertNotIn("name", payload)
        self.assertNotIn("email", payload)
        self.assertNotIn("Priya Secretname", str(payload.values()))
        self.assertNotIn("priya@secret.example", str(payload.values()))


if __name__ == "__main__":
    unittest.main()
