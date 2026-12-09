"""GenAI semantic candidate-to-job matching and scoring engine."""

import os
from typing import Dict, List, Optional

from dotenv import load_dotenv
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from pydantic import BaseModel, Field

from models import Candidate, JobRequirement

load_dotenv()


class SemanticMatchSchema(BaseModel):
    """Structured LLM output for semantic candidate-to-job evaluation."""

    matched_skills: List[str] = Field(
        description="Required skills satisfied directly or semantically by the candidate"
    )
    missing_skills: List[str] = Field(
        description="Required skills not evidenced in the candidate's profile"
    )
    skill_score: float = Field(ge=0.0, le=50.0, description="Skill alignment score out of 50")
    experience_score: float = Field(ge=0.0, le=30.0, description="Experience score out of 30")
    education_score: float = Field(ge=0.0, le=20.0, description="Education score out of 20")
    reasoning: str = Field(description="Concise 1-2 sentence recruiter justification")


def get_recommendation(score: float) -> str:
    """Return hiring recommendation tier based on total match score."""
    if score >= 80:
        return "STRONGLY RECOMMEND"
    if score >= 60:
        return "RECOMMEND"
    if score >= 40:
        return "MAYBE"
    return "NOT RECOMMENDED"


def _deterministic_match(candidate: Candidate, job: JobRequirement) -> Dict:
    """Fallback rule-based scoring when LLM API is unavailable."""
    candidate_skills_lower = {skill.lower() for skill in candidate.skills}
    matched_skills = [s for s in job.required_skills if s.lower() in candidate_skills_lower]
    missing_skills = [s for s in job.required_skills if s.lower() not in candidate_skills_lower]

    skill_score = (
        (len(matched_skills) / len(job.required_skills)) * 50.0
        if job.required_skills
        else 50.0
    )
    experience_score = (
        30.0
        if job.min_experience <= 0 or candidate.experience >= job.min_experience
        else (candidate.experience / job.min_experience) * 30.0
    )
    education_score = (
        20.0
        if not job.required_education
        or job.required_education.lower() in candidate.education.lower()
        else 0.0
    )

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
        "reasoning": "Evaluated using deterministic skill, experience, and education criteria.",
    }


def match_candidate_with_llm(
    candidate: Candidate, job: JobRequirement, llm: Optional[ChatGroq] = None
) -> Dict:
    """Evaluate candidate semantically against job requirements using LangChain + Groq."""
    model = llm or ChatGroq(model="llama-3.3-70b-versatile", temperature=0)
    structured_llm = model.with_structured_output(SemanticMatchSchema)

    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "You are an AI hiring evaluator. Score the candidate objectively against the job "
            "requirements using semantic skill matching (recognizing equivalent/related tools): "
            "skill_score (0-50), experience_score (0-30), education_score (0-20).",
        ),
        (
            "human",
            "Job Title: {title}\nRequired Skills: {req_skills}\n"
            "Min Experience: {min_exp} years\nRequired Education: {req_edu}\n\n"
            "Candidate Name: {name}\nCandidate Skills: {cand_skills}\n"
            "Candidate Experience: {cand_exp} years\nCandidate Education: {cand_edu}",
        ),
    ])

    chain = prompt | structured_llm
    res: SemanticMatchSchema = chain.invoke({
        "title": job.title,
        "req_skills": ", ".join(job.required_skills),
        "min_exp": job.min_experience,
        "req_edu": job.required_education or "Any",
        "name": candidate.name,
        "cand_skills": ", ".join(candidate.skills),
        "cand_exp": candidate.experience,
        "cand_edu": candidate.education,
    })

    total_score = round(res.skill_score + res.experience_score + res.education_score, 2)
    return {
        "job_title": job.title,
        "total_score": total_score,
        "recommendation": get_recommendation(total_score),
        "breakdown": {
            "skill_score": round(res.skill_score, 2),
            "experience_score": round(res.experience_score, 2),
            "education_score": round(res.education_score, 2),
        },
        "matched_skills": res.matched_skills,
        "missing_skills": res.missing_skills,
        "reasoning": res.reasoning,
    }


def match_candidate(candidate: Candidate, job: JobRequirement, use_llm: bool = True) -> Dict:
    """Calculate match score (0-100) using semantic LLM evaluation with fallback."""
    if use_llm and os.getenv("GROQ_API_KEY"):
        try:
            return match_candidate_with_llm(candidate, job)
        except Exception:
            return _deterministic_match(candidate, job)

    return _deterministic_match(candidate, job)
