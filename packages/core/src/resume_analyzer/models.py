"""Data models for candidates and job requirements."""

from dataclasses import asdict, dataclass, field
from typing import Dict, List


DEFAULT_SKILL_WEIGHT = 50.0
DEFAULT_EXPERIENCE_WEIGHT = 30.0
DEFAULT_EDUCATION_WEIGHT = 20.0


def normalize_score_weights(
    skill_weight: float = DEFAULT_SKILL_WEIGHT,
    experience_weight: float = DEFAULT_EXPERIENCE_WEIGHT,
    education_weight: float = DEFAULT_EDUCATION_WEIGHT,
) -> Dict[str, float]:
    """Validate weights (each 0-100, positive total) and scale them to sum to 100.

    Returns a dict with ``skill_weight`` / ``experience_weight`` /
    ``education_weight`` keys whose values sum to exactly 100 (2dp-adjusted
    on the largest component). Raises ValueError on invalid input.
    """
    raw = [float(skill_weight), float(experience_weight), float(education_weight)]
    if any(weight < 0 or weight > 100 for weight in raw):
        raise ValueError("Score weights must each be between 0 and 100.")
    total = sum(raw)
    if total <= 0:
        raise ValueError("Score weights must total more than 0.")
    scaled = [round(weight / total * 100.0, 2) for weight in raw]
    drift = round(100.0 - sum(scaled), 2)
    if drift:
        scaled[scaled.index(max(scaled))] = round(scaled[scaled.index(max(scaled))] + drift, 2)
    return {
        "skill_weight": scaled[0],
        "experience_weight": scaled[1],
        "education_weight": scaled[2],
    }


@dataclass
class Candidate:
    """Structured representation of a parsed candidate resume."""

    name: str
    email: str
    skills: List[str] = field(default_factory=list)
    experience: float = 0.0
    education: str = "Not Specified"
    extraction_source: str = "llm"
    model: str = ""
    prompt_version: str = ""
    fallback_reason: str = ""

    def to_dict(self) -> Dict:
        """Convert candidate object to a JSON-serializable dictionary."""
        return asdict(self)


@dataclass
class JobRequirement:
    """Target job criteria used for matching candidates."""

    title: str
    required_skills: List[str]
    min_experience: float = 0.0
    required_education: str = ""
    skill_weight: float = DEFAULT_SKILL_WEIGHT
    experience_weight: float = DEFAULT_EXPERIENCE_WEIGHT
    education_weight: float = DEFAULT_EDUCATION_WEIGHT

    def score_weights(self) -> Dict[str, float]:
        """Normalized scoring weights (sum to 100) for this job."""
        return normalize_score_weights(
            self.skill_weight, self.experience_weight, self.education_weight
        )
