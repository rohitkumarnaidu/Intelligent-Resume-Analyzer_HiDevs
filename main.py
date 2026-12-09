"""Main entry point for the Intelligent Resume Analyzer CLI."""

import argparse
from typing import List

from exceptions import ResumeAnalyzerError
from matcher import match_candidate
from models import JobRequirement
from parser import load_resume_from_file, parse_resume
from reporter import generate_analysis_report
from storage import save_results


def run_screening(resume_files: List[str], job: JobRequirement) -> None:
    """Process one or more resume files dynamically, print reports, and save JSON."""
    all_results = []

    for filepath in resume_files:
        try:
            raw_text = load_resume_from_file(filepath)
            candidate = parse_resume(raw_text, target_skills=job.required_skills)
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
    args = cli.parse_args()

    target_job = JobRequirement(
        title=args.role,
        required_skills=[s.strip() for s in args.skills.split(",") if s.strip()],
        min_experience=args.exp,
        required_education=args.edu,
    )
    run_screening(args.files, target_job)
