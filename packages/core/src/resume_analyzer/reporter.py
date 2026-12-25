"""Formatted evaluation report generator."""

from typing import Dict

from resume_analyzer.models import Candidate


def generate_analysis_report(candidate: Candidate, match_result: Dict) -> str:
    """Create a human-readable candidate screening report."""
    breakdown = match_result["breakdown"]
    matched = ", ".join(match_result["matched_skills"]) or "None"
    missing = ", ".join(match_result["missing_skills"]) or "None"
    all_skills = ", ".join(candidate.skills) or "None"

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
        f"  - Skills Match     : {breakdown['skill_score']} / 50",
        f"  - Experience Match : {breakdown['experience_score']} / 30",
        f"  - Education Match  : {breakdown['education_score']} / 20",
        "-" * 55,
        f"Matched Skills : {matched}",
        f"Missing Skills : {missing}",
        "=" * 55,
    ]
    return "\n".join(lines)
