"""Resume file reader and information extraction module supporting TXT, PDF, and DOCX."""

import io
import os
import re
from typing import BinaryIO, List

import docx
from pypdf import PdfReader

from exceptions import FileLoadError, ParseError
from models import Candidate

KNOWN_SKILLS = [
    "python", "java", "javascript", "typescript", "c++", "sql",
    "machine learning", "deep learning", "nlp", "langchain",
    "fastapi", "flask", "django", "react", "next.js", "docker",
    "aws", "azure", "git", "pandas", "numpy", "scikit-learn",
    "tensorflow", "pytorch", "rest api", "json", "html", "css",
]

EDUCATION_KEYWORDS = [
    "ph.d", "phd", "master", "m.tech", "m.sc", "mba",
    "bachelor", "b.tech", "b.e", "b.sc", "degree",
]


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


def extract_email(text: str) -> str:
    """Extract the first valid email address from text."""
    match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text)
    return match.group(0) if match else "Not Found"


def extract_name(text: str) -> str:
    """Extract candidate name from the first non-empty header line."""
    for line in text.splitlines():
        clean_line = line.strip()
        if clean_line and "@" not in clean_line and not clean_line.lower().startswith("resume"):
            return clean_line
    return "Unknown Candidate"


def extract_skills(text: str, skill_bank: List[str] = KNOWN_SKILLS) -> List[str]:
    """Extract matched technical skills (case-insensitive)."""
    lower_text = text.lower()
    found = []
    for skill in skill_bank:
        pattern = r"\b" + re.escape(skill.lower()) + r"\b"
        if re.search(pattern, lower_text):
            found.append(skill.title() if len(skill) > 3 else skill.upper())
    return sorted(set(found))


def extract_experience(text: str) -> float:
    """Extract total years of experience mentioned in the resume."""
    matches = re.findall(r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)", text.lower())
    if not matches:
        return 0.0
    return max(float(val) for val in matches)


def extract_education(text: str) -> str:
    """Extract the line containing the candidate's highest education mention."""
    for line in text.splitlines():
        lower_line = line.lower()
        if any(keyword in lower_line for keyword in EDUCATION_KEYWORDS):
            return line.strip()
    return "Not Specified"


def parse_resume(text: str) -> Candidate:
    """Parse raw resume text into a structured Candidate model."""
    if not text or not text.strip():
        raise ParseError("Cannot parse empty resume text.")

    return Candidate(
        name=extract_name(text),
        email=extract_email(text),
        skills=extract_skills(text),
        experience=extract_experience(text),
        education=extract_education(text),
    )
