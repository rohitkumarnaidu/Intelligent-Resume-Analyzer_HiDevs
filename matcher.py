"""Candidate-to-job matching and scoring engine."""

from typing import Dict, List

from models import Candidate, JobRequirement


def get_recommendation(score: float) -> str:
    """Return hiring recommendation tier based on total match score."""
    if score >= 80:
        return "STRONGLY RECOMMEND"
    if score >= 60:
        return "RECOMMEND"
    if score >= 40:
        return "MAYBE"
    return "NOT RECOMMENDED"


def match_candidate(candidate: Candidate, job: JobRequirement) -> Dict:
    """Calculate match score (0-100) and detailed breakdown for a candidate."""
    candidate_skills_lower = {skill.lower() for skill in candidate.skills}
    matched_skills: List[str] = []
    missing_skills: List[str] = []

    for req_skill in job.required_skills:
        if req_skill.lower() in candidate_skills_lower:
            matched_skills.append(req_skill)
        else:
            missing_skills.append(req_skill)

    # 1. Skill score (max 50 points)
    if job.required_skills:
        skill_score = (len(matched_skills) / len(job.required_skills)) * 50.0
    else:
        skill_score = 50.0

    # 2. Experience score (max 30 points)
    if job.min_experience <= 0 or candidate.experience >= job.min_experience:
        experience_score = 30.0
    else:
        experience_score = (candidate.experience / job.min_experience) * 30.0

    # 3. Education score (max 20 points)
    if not job.required_education:
        education_score = 20.0
    elif job.required_education.lower() in candidate.education.lower():
        education_score = 20.0
    else:
        education_score = 0.0

    total_score = round(skill_score + experience_score + education_score, 2)

    return {
        "job_title": job.title,
        "total_score": total_score,
        "recommendation": get_recommendation(total_score),
        "breakdown": {
            "skill_score": round(skill_score, 2),
            "experience_score": round(experience_score, 2),
            "education_score": round(education_score, 2),
        },
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
    }
