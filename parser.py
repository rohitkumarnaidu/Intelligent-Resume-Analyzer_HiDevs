"""Resume file reader and dynamic GenAI/NLP extraction module supporting TXT, PDF, and DOCX."""

import io
import os
import re
from typing import List, Optional

import docx
from dotenv import load_dotenv
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from pydantic import BaseModel, Field
from pypdf import PdfReader

from exceptions import FileLoadError, ParseError
from models import Candidate

load_dotenv()

EDUCATION_KEYWORDS = [
    "ph.d", "phd", "master", "m.tech", "m.sc", "mba",
    "bachelor", "b.tech", "b.e", "b.sc", "degree",
]


class ExtractedResumeSchema(BaseModel):
    """Structured Pydantic schema enforced on LLM resume extraction."""

    name: str = Field(description="Full name of the candidate")
    email: str = Field(description="Primary email address of the candidate")
    skills: List[str] = Field(description="All skills extracted dynamically from the resume")
    experience: float = Field(description="Total years of professional experience as a float")
    education: str = Field(description="Highest educational degree and institution")


def extract_text_from_bytes(file_bytes: bytes, filename: str) -> str:
    """Extract raw text from uploaded file bytes (.txt, .pdf, or .docx)."""
    ext = os.path.splitext(filename.lower())[1]

    try:
        if ext == ".txt":
            content = file_bytes.decode("utf-8", errors="ignore").strip()
        elif ext == ".pdf":
            reader = PdfReader(io.BytesIO(file_bytes))
            content = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
        elif ext == ".docx":
            document = docx.Document(io.BytesIO(file_bytes))
            content = "\n".join(p.text for p in document.paragraphs).strip()
        else:
            raise FileLoadError(f"Unsupported file format '{ext}'. Use .txt, .pdf, or .docx.")
    except FileLoadError:
        raise
    except Exception as exc:
        raise FileLoadError(f"Error extracting text from '{filename}': {exc}") from exc

    if not content:
        raise ParseError(f"No readable text found in '{filename}'.")

    return content


def load_resume_from_file(filepath: str) -> str:
    """Read raw text from a local .txt, .pdf, or .docx resume file."""
    if not filepath or not os.path.exists(filepath):
        raise FileLoadError(f"Resume file not found: {filepath}")

    try:
        with open(filepath, "rb") as file:
            file_bytes = file.read()
    except OSError as exc:
        raise FileLoadError(f"Error reading file '{filepath}': {exc}") from exc

    return extract_text_from_bytes(file_bytes, filepath)


def _extract_dynamic_skills(text: str, target_skills: Optional[List[str]] = None) -> List[str]:
    """Dynamically extract skills from resume skill sections and user-specified target skills."""
    found = set()
    lower_text = text.lower()

    # 1. Check any user-provided target skills dynamically
    if target_skills:
        for skill in target_skills:
            clean_skill = skill.strip()
            pattern = r"\b" + re.escape(clean_skill.lower()) + r"\b"
            if clean_skill and re.search(pattern, lower_text):
                found.add(clean_skill)

    # 2. Dynamically parse comma/pipe/bullet-separated items under Skills headers
    skill_section_pattern = re.compile(
        r"(?:technical\s+skills|core\s+skills|skills|technologies|competencies)\s*[:\-]\s*(.+)",
        re.IGNORECASE,
    )
    for match in skill_section_pattern.findall(text):
        for item in re.split(r"[,|•/]+", match):
            cleaned = item.strip(" .:-")
            if 1 < len(cleaned) <= 35:
                found.add(cleaned)

    return sorted(found)


def _fallback_dynamic_parse(text: str, target_skills: Optional[List[str]] = None) -> Candidate:
    """Deterministic dynamic parser when LLM credentials are unavailable."""
    email_match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text)
    email = email_match.group(0) if email_match else "Not Found"

    name = "Unknown Candidate"
    for line in text.splitlines():
        clean = line.strip()
        if clean and "@" not in clean and not clean.lower().startswith("resume"):
            name = clean
            break

    skills = _extract_dynamic_skills(text, target_skills=target_skills)

    exp_matches = re.findall(r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)", text.lower())
    experience = max(float(val) for val in exp_matches) if exp_matches else 0.0

    education = "Not Specified"
    for line in text.splitlines():
        if any(kw in line.lower() for kw in EDUCATION_KEYWORDS):
            education = line.strip()
            break

    return Candidate(
        name=name,
        email=email,
        skills=skills,
        experience=experience,
        education=education,
    )


def parse_resume_with_llm(text: str, llm: Optional[ChatGroq] = None) -> Candidate:
    """Extract structured Candidate data dynamically using LangChain + Groq."""
    model = llm or ChatGroq(model="llama-3.3-70b-versatile", temperature=0)
    structured_llm = model.with_structured_output(ExtractedResumeSchema)

    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "You are an expert recruiter and NLP resume parser. "
            "Dynamically extract all candidate details and skills from the resume without relying "
            "on predefined lists. Normalize skill names cleanly and compute total experience.",
        ),
        ("human", "Extract candidate details from this resume:\n\n{resume_text}"),
    ])

    chain = prompt | structured_llm
    result: ExtractedResumeSchema = chain.invoke({"resume_text": text})

    return Candidate(
        name=result.name.strip() or "Unknown Candidate",
        email=result.email.strip() or "Not Found",
        skills=sorted(set(s.strip() for s in result.skills if s.strip())),
        experience=max(0.0, float(result.experience)),
        education=result.education.strip() or "Not Specified",
    )


def parse_resume(
    text: str, target_skills: Optional[List[str]] = None, use_llm: bool = True
) -> Candidate:
    """Parse raw resume text into a Candidate model using GenAI with dynamic fallback."""
    if not text or not text.strip():
        raise ParseError("Cannot parse empty resume text.")

    if use_llm and os.getenv("GROQ_API_KEY"):
        try:
            return parse_resume_with_llm(text)
        except Exception:
            return _fallback_dynamic_parse(text, target_skills=target_skills)

    return _fallback_dynamic_parse(text, target_skills=target_skills)
