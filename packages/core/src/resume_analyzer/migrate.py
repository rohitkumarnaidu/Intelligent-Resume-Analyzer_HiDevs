"""One-time migration of legacy analysis_results.json payloads into the database."""

import json
from dataclasses import fields
from typing import Dict

from resume_analyzer.database import AnalyzerRepository, hash_text
from resume_analyzer.models import Candidate, JobRequirement


def _candidate_from_dict(data: Dict) -> Candidate:
    allowed = {field.name for field in fields(Candidate)}
    return Candidate(**{key: value for key, value in data.items() if key in allowed})


def migrate_json_payload(payload: Dict, repository: AnalyzerRepository) -> Dict[str, int]:
    """Import every result from a legacy JSON payload; returns import counts.

    Legacy files predate provenance stamps and only store matched/missing
    skills, so the migrated job snapshot uses matched+missing as the required
    set and marks the source as ``migrated`` when no source was recorded.
    Raw resume text does not exist in the JSON, so the input hash is taken
    over the canonical JSON record instead.
    """
    results = payload.get("results") or []
    analyses = 0
    for item in results:
        candidate = _candidate_from_dict(item.get("candidate", {}))
        match_result = dict(item.get("match", {}))
        if not match_result.get("source"):
            match_result["source"] = "migrated"
        required = list(match_result.get("matched_skills") or []) + list(
            match_result.get("missing_skills") or []
        )
        job = JobRequirement(
            title=match_result.get("job_title") or "Migrated job",
            required_skills=required,
            min_experience=candidate.experience,
            required_education=candidate.education,
        )
        input_hash = hash_text(json.dumps(item, sort_keys=True, default=str))
        repository.record_analysis(
            candidate, job, match_result, input_hash=input_hash, actor="migration"
        )
        analyses += 1
    return {"analyses": analyses, "candidates": repository.count_candidates()}
