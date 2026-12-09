"""GenAI semantic candidate-to-job matching and scoring engine."""

from typing import Dict, List, Optional

from dotenv import load_dotenv
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from pydantic import BaseModel, Field

from exceptions import ParseError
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


def match_candidate(
    candidate: Candidate, job: JobRequirement, llm: Optional[ChatGroq] = None
) -> Dict:
    """Evaluate candidate semantically against job requirements using LangChain + Groq."""
    try:
        model = llm or ChatGroq(model="llama-3.3-70b-versatile", temperature=0)
        structured_llm = model.with_structured_output(SemanticMatchSchema)

        prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                "You are an AI hiring evaluator. Score the candidate objectively against the job "
                "requirements using semantic skill matching: "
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
    except Exception as exc:
        raise ParseError(f"GenAI semantic matching failed: {exc}") from exc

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
