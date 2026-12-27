"""Formatted evaluation report generator."""

from typing import Dict

from resume_analyzer.models import Candidate


def generate_analysis_report(candidate: Candidate, match_result: Dict) -> str:
    """Create a human-readable candidate screening report."""
    breakdown = match_result["breakdown"]
    matched = ", ".join(match_result["matched_skills"]) or "None"
    missing = ", ".join(match_result["missing_skills"]) or "None"
    all_skills = ", ".join(candidate.skills) or "None"

    weights = match_result.get("score_weights") or {}

    def _fmt(value) -> str:
        return "%g" % float(value)

    skill_max = _fmt(weights.get("skill_weight", 50))
    experience_max = _fmt(weights.get("experience_weight", 30))
    education_max = _fmt(weights.get("education_weight", 20))

    lines = [
        "=" * 55,
        "         INTELLIGENT RESUME ANALYSIS REPORT",
        "=" * 55,
        f"Candidate Name : {candidate.name}",
        f"Email          : {candidate.email}",
        f"Experience     : {candidate.experience} years",
        f"Education      : {candidate.education}",
        f"Extracted Skills: {all_skills}",
        "-" * 55,
        f"Target Role    : {match_result['job_title']}",
        f"Overall Score  : {match_result['total_score']} / 100",
        f"Recommendation : {match_result['recommendation']}",
        "-" * 55,
        "Score Breakdown:",
        f"  - Skills Match     : {breakdown['skill_score']} / {skill_max}",
        f"  - Experience Match : {breakdown['experience_score']} / {experience_max}",
        f"  - Education Match  : {breakdown['education_score']} / {education_max}",
    ]
    fallback_reason = match_result.get("fallback_reason") or candidate.fallback_reason
    if fallback_reason:
        from resume_analyzer.config import fallback_reason_message

        lines.append(f"Fallback Note    : {fallback_reason_message(fallback_reason)}")
    lines += [
        "-" * 55,
        f"Matched Skills : {matched}",
        f"Missing Skills : {missing}",
        "=" * 55,
    ]
    return "\n".join(lines)
