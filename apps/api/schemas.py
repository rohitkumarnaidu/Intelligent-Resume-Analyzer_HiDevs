"""Pydantic request/response schemas for the resume analyzer API."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class JobCreate(BaseModel):
    """Inline or persisted job criteria for screening."""

    title: str = Field(min_length=1, description="Target role title")
    required_skills: List[str] = Field(min_length=1, description="Required skills")
    min_experience: float = Field(default=0.0, ge=0.0, description="Minimum years of experience")
    required_education: str = Field(default="", description="Required education, e.g. B.Tech")


class JobOut(JobCreate):
    """A job profile with its server-assigned ID."""

    id: str


class CandidateOut(BaseModel):
    """Structured candidate extracted from a resume."""

    id: Optional[str] = None
    name: str
    email: str
    skills: List[str]
    experience: float
    education: str
    extraction_source: str
    model: str
    prompt_version: str


class CandidateDetailOut(CandidateOut):
    """Persisted candidate with server ID and creation timestamp."""

    id: str
    created_at: datetime


class ScoreBreakdownOut(BaseModel):
    """Per-criterion scores (skills /50, experience /30, education /20)."""

    skill_score: float
    experience_score: float
    education_score: float


class AnalysisOut(BaseModel):
    """Full screening result for one candidate against one job."""

    id: str
    candidate: CandidateOut
    job_title: str
    total_score: float
    recommendation: str
    breakdown: ScoreBreakdownOut
    matched_skills: List[str]
    missing_skills: List[str]
    reasoning: str
    source: str
    model: str
    prompt_version: str
    estimated_tokens: int = 0


class AnalysisListOut(BaseModel):
    """Paginated analyses for history/filter views."""

    items: List[AnalysisOut]
    total: int
    page: int
    page_size: int


class BatchOut(BaseModel):
    """Batch run summary returned on creation and polling."""

    id: str
    status: str
    total_count: int
    completed_count: int
    failed_count: int
    created_at: datetime


class BatchItemOut(BaseModel):
    """Per-file outcome inside a batch."""

    filename: str
    status: str
    error: str = ""
    analysis_id: Optional[str] = None


class BatchDetailOut(BatchOut):
    """Batch summary plus per-item outcomes and ranked results."""

    items: List[BatchItemOut]
    results: List[AnalysisOut]
