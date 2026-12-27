"""Pydantic request/response schemas for the resume analyzer API."""

from datetime import datetime, timezone
from typing import List, Optional

from pydantic import BaseModel, Field, field_serializer


def _utc_isoformat(value: Optional[datetime]) -> Optional[str]:
    """Serialize datetimes with an explicit UTC offset ('+00:00').

    Stored timestamps are naive UTC (portable SQLite/Postgres); tagging them
    as UTC here lets clients parse the instant correctly and convert to
    their local timezone (e.g. Asia/Kolkata) instead of showing raw UTC.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        aware = value.replace(tzinfo=timezone.utc)
    else:
        aware = value.astimezone(timezone.utc)
    return aware.isoformat()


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
    fallback_reason: str = ""


class CandidateDetailOut(CandidateOut):
    """Persisted candidate with server ID and creation timestamp."""

    id: str
    created_at: datetime

    @field_serializer("created_at")
    def _serialize_created_at(self, value: datetime) -> str:
        return _utc_isoformat(value)


class ScoreBreakdownOut(BaseModel):
    """Per-criterion scores (denominators are the configured score_weights)."""

    skill_score: float
    experience_score: float
    education_score: float


class ScoreWeightsOut(BaseModel):
    """Configurable scoring weights; normalized server-side to sum to 100."""

    skill_weight: float = 50.0
    experience_weight: float = 30.0
    education_weight: float = 20.0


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
    fallback_reason: str = ""
    score_weights: ScoreWeightsOut = Field(default_factory=ScoreWeightsOut)
    created_at: Optional[datetime] = None

    @field_serializer("created_at")
    def _serialize_created_at(self, value: Optional[datetime]) -> Optional[str]:
        return _utc_isoformat(value)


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

    @field_serializer("created_at")
    def _serialize_created_at(self, value: datetime) -> str:
        return _utc_isoformat(value)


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
