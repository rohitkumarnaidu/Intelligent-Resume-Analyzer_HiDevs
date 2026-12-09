"""Resume file reader and GenAI structured extraction module supporting TXT, PDF, and DOCX."""

import io
import os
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


class ExtractedResumeSchema(BaseModel):
    """Pydantic schema enforced on LLM resume entity extraction."""

    name: str = Field(description="Full name of the candidate")
    email: str = Field(description="Primary email address of the candidate")
    skills: List[str] = Field(description="Normalized list of all skills found in the resume")
    experience: float = Field(description="Total years of professional experience")
    education: str = Field(description="Highest educational qualification and institution")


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


def parse_resume(text: str, llm: Optional[ChatGroq] = None) -> Candidate:
    """Extract structured Candidate data from resume text using LangChain + Groq LLM."""
    if not text or not text.strip():
        raise ParseError("Cannot parse empty resume text.")

    try:
        model = llm or ChatGroq(model="llama-3.3-70b-versatile", temperature=0)
        structured_llm = model.with_structured_output(ExtractedResumeSchema)

        prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                "You are an expert technical recruiter and NLP entity extractor. "
                "Extract structured candidate details accurately from the resume text.",
            ),
            ("human", "Extract candidate details from this resume:\n\n{resume_text}"),
        ])

        chain = prompt | structured_llm
        result: ExtractedResumeSchema = chain.invoke({"resume_text": text})
    except Exception as exc:
        raise ParseError(f"GenAI extraction failed: {exc}") from exc

    return Candidate(
        name=result.name.strip() or "Unknown Candidate",
        email=result.email.strip() or "Not Found",
        skills=sorted(set(s.strip() for s in result.skills if s.strip())),
        experience=max(0.0, float(result.experience)),
        education=result.education.strip() or "Not Specified",
    )
