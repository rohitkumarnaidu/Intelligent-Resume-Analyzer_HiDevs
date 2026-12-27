"""Main entry point for the Intelligent Resume Analyzer CLI.

Local mode scores with the core library directly. `--api-url` (or API_URL env)
delegates screening to the FastAPI backend instead, authenticating with
`--api-key`/`API_KEY`. Exit code is 0 only when every file succeeds.
"""

import argparse
import logging
import os
import sys
import uuid
from dataclasses import fields
from pathlib import Path
from typing import List, Optional, Tuple

import httpx

from resume_analyzer.config import get_settings
from resume_analyzer.exceptions import FileLoadError, ResumeAnalyzerError
from resume_analyzer.matcher import match_candidate
from resume_analyzer.models import Candidate, JobRequirement
from resume_analyzer.observability import reset_correlation_id, set_correlation_id
from resume_analyzer.parser import load_resume_from_file, parse_resume
from resume_analyzer.reporter import generate_analysis_report
from resume_analyzer.storage import save_results


def analyze_via_api(
    filepath: str,
    job: JobRequirement,
    use_llm: bool,
    api_url: str,
    api_key: Optional[str] = None,
    client: Optional[httpx.Client] = None,
) -> Tuple[Candidate, dict]:
    """Screen one resume file through the HTTP API; returns (candidate, match)."""
    try:
        file_bytes = Path(filepath).read_bytes()
    except OSError as exc:
        raise FileLoadError(f"Error reading file '{filepath}': {exc}") from exc

    headers = {"X-API-Key": api_key} if api_key else {}
    weights = job.score_weights()
    data = {
        "title": job.title,
        "skills": ",".join(job.required_skills),
        "min_experience": str(job.min_experience),
        "required_education": job.required_education,
        "use_llm": str(use_llm).lower(),
        "skill_weight": str(weights["skill_weight"]),
        "experience_weight": str(weights["experience_weight"]),
        "education_weight": str(weights["education_weight"]),
    }
    own_client = client is None
    http_client = client or httpx.Client(timeout=120.0)
    try:
        response = http_client.post(
            f"{api_url.rstrip('/')}/analyze",
            files={"file": (Path(filepath).name, file_bytes)},
            data=data,
            headers=headers,
        )
        response.raise_for_status()
        payload = response.json()
    finally:
        if own_client:
            http_client.close()

    allowed = {field.name for field in fields(Candidate)}
    candidate = Candidate(
        **{key: value for key, value in payload["candidate"].items() if key in allowed}
    )
    match_result = {
        "job_title": payload["job_title"],
        "total_score": payload["total_score"],
        "recommendation": payload["recommendation"],
        "breakdown": payload["breakdown"],
        "matched_skills": payload["matched_skills"],
        "missing_skills": payload["missing_skills"],
        "reasoning": payload["reasoning"],
        "source": payload["source"],
        "model": payload["model"],
        "prompt_version": payload["prompt_version"],
        "estimated_tokens": payload.get("estimated_tokens", 0),
        "fallback_reason": payload.get("fallback_reason", ""),
        "score_weights": payload.get("score_weights")
        or {
            "skill_weight": 50.0,
            "experience_weight": 30.0,
            "education_weight": 20.0,
        },
    }
    return candidate, match_result


def run_screening(
    resume_files: List[str],
    job: JobRequirement,
    use_llm: bool = True,
    api_url: Optional[str] = None,
    api_key: Optional[str] = None,
    client: Optional[httpx.Client] = None,
) -> int:
    """Process resume files, print ranked reports, save JSON. Returns failure count."""
    all_results = []

    for filepath in resume_files:
        token = set_correlation_id(uuid.uuid4().hex)
        try:
            if api_url:
                candidate, match_result = analyze_via_api(
                    filepath, job, use_llm, api_url, api_key=api_key, client=client
                )
            else:
                raw_text = load_resume_from_file(filepath)
                candidate = parse_resume(raw_text, use_llm=use_llm)
                match_result = match_candidate(candidate, job, use_llm=use_llm)
            report = generate_analysis_report(candidate, match_result)

            print(report)
            if match_result.get("source") == "fallback":
                reason = match_result.get("fallback_reason") or "llm unavailable/disabled"
                print(f"[INFO] Scored with deterministic fallback ({reason}).")
            all_results.append(
                {
                    "source_file": filepath,
                    "candidate": candidate.to_dict(),
                    "match": match_result,
                }
            )
        except ResumeAnalyzerError as exc:
            print(f"[ERROR] Skipping '{filepath}': {exc}")
        except httpx.HTTPError as exc:
            print(f"[ERROR] Skipping '{filepath}': API request failed: {exc}")
        finally:
            reset_correlation_id(token)

    failures = len(resume_files) - len(all_results)
    if all_results:
        ranked = sorted(
            all_results, key=lambda item: item["match"]["total_score"], reverse=True
        )
        print("\nRanking (best first):")
        for rank, item in enumerate(ranked, start=1):
            match = item["match"]
            print(
                f"{rank}. {item['candidate']['name']} - "
                f"{match['total_score']}/100 ({match['recommendation']})"
            )
        output_path = save_results(all_results)
        print(f"\nSaved {len(all_results)} candidate result(s) to '{output_path}'.")
    return failures


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Intelligent Resume Analyzer CLI")
    cli.add_argument("files", nargs="*", default=["sample_resume.txt"], help="Resume file paths")
    cli.add_argument("--role", default="AI & Backend Engineer", help="Target job role")
    cli.add_argument(
        "--skills",
        default="Python,FastAPI,LangChain,Docker,Kubernetes",
        help="Comma-separated required skills",
    )
    cli.add_argument("--exp", type=float, default=3.0, help="Minimum years of experience")
    cli.add_argument("--edu", default="B.Tech", help="Required education")
    cli.add_argument("--skill-weight", type=float, default=50.0, help="Skills score weight")
    cli.add_argument(
        "--experience-weight", type=float, default=30.0, help="Experience score weight"
    )
    cli.add_argument(
        "--education-weight", type=float, default=20.0, help="Education score weight"
    )
    cli.add_argument(
        "--no-llm",
        action="store_true",
        help="Force deterministic offline parsing/scoring (no Groq API key needed)",
    )
    cli.add_argument(
        "--api-url",
        default=None,
        help="Base URL of the FastAPI backend (default: API_URL env). "
        "When set, screening runs through the API instead of the local core.",
    )
    cli.add_argument(
        "--api-key",
        default=None,
        help="API key for the backend (default: API_KEY env).",
    )
    args = cli.parse_args()

    logging.basicConfig(
        level=getattr(logging, get_settings().log_level, logging.INFO),
        format="%(levelname)s %(name)s %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    target_job = JobRequirement(
        title=args.role,
        required_skills=[s.strip() for s in args.skills.split(",") if s.strip()],
        min_experience=args.exp,
        required_education=args.edu,
        skill_weight=args.skill_weight,
        experience_weight=args.experience_weight,
        education_weight=args.education_weight,
    )
    failures = run_screening(
        args.files,
        target_job,
        use_llm=not args.no_llm,
        api_url=args.api_url or os.getenv("API_URL") or None,
        api_key=args.api_key or os.getenv("API_KEY") or None,
    )
    sys.exit(1 if failures else 0)
