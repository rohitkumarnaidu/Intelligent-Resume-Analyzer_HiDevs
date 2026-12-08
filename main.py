"""Main entry point for the Intelligent Resume Analyzer CLI."""

import sys
from typing import List

from exceptions import ResumeAnalyzerError
from matcher import match_candidate
from models import JobRequirement
from parser import load_resume_from_file, parse_resume
from reporter import generate_analysis_report
from storage import save_results


def run_screening(resume_files: List[str], job: JobRequirement) -> None:
    """Process one or more resume files, print reports, and save JSON."""
    all_results = []

    for filepath in resume_files:
        try:
            raw_text = load_resume_from_file(filepath)
            candidate = parse_resume(raw_text)
            match_result = match_candidate(candidate, job)
            report = generate_analysis_report(candidate, match_result)

            print(report)
            all_results.append(
                {
                    "source_file": filepath,
                    "candidate": candidate.to_dict(),
                    "match": match_result,
                }
            )
        except ResumeAnalyzerError as exc:
            print(f"[ERROR] Skipping '{filepath}': {exc}")

    if all_results:
        output_path = save_results(all_results)
        print(f"\nSaved {len(all_results)} candidate result(s) to '{output_path}'.")


if __name__ == "__main__":
    target_job = JobRequirement(
        title="AI & Backend Engineer",
        required_skills=["Python", "FastAPI", "LangChain", "Docker", "Kubernetes"],
        min_experience=3.0,
        required_education="B.Tech",
    )
    files = sys.argv[1:] if len(sys.argv) > 1 else ["sample_resume.txt"]
    run_screening(files, target_job)
