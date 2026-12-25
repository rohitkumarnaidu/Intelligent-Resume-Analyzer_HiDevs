"""Data models for candidates and job requirements."""

from dataclasses import asdict, dataclass, field
from typing import Dict, List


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
