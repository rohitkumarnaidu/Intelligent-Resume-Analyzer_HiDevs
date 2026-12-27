"""Batch processing worker, runnable in-process (FastAPI BackgroundTasks)
or out-of-process (RQ worker: `rq worker --url $REDIS_URL resume-analysis`).

process_batch loads a queued batch from the database, scores every pending
item, records analyses linked to the batch, purges each item's transient
raw text as it completes, and stamps the batch's terminal status.
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from resume_analyzer.database import (  # noqa: E402
    AnalyzerRepository,
    estimate_tokens,
    hash_text,
    make_engine,
    session_factory,
)
from resume_analyzer.exceptions import ResumeAnalyzerError  # noqa: E402
from resume_analyzer.matcher import match_candidate  # noqa: E402
from resume_analyzer.models import JobRequirement  # noqa: E402
from resume_analyzer.parser import parse_resume  # noqa: E402

logger = logging.getLogger(__name__)


def process_batch(batch_id: str, database_url: str) -> None:
    """Score all pending items of one batch. Safe to enqueue by dotted path."""
    session = session_factory(make_engine(database_url))()
    try:
        repo = AnalyzerRepository(session)
        batch = repo.get_batch(batch_id)
        if batch is None:
            logger.error("batch_not_found batch_id=%s", batch_id)
            return
        snapshot = batch.job_snapshot or {}
        weights = snapshot.get("score_weights") or {}
        job = JobRequirement(
            title=snapshot.get("title", ""),
            required_skills=list(snapshot.get("required_skills") or []),
            min_experience=float(snapshot.get("min_experience") or 0.0),
            required_education=snapshot.get("required_education", ""),
            skill_weight=float(weights.get("skill_weight", 50.0)),
            experience_weight=float(weights.get("experience_weight", 30.0)),
            education_weight=float(weights.get("education_weight", 20.0)),
        )
        repo.start_batch(batch_id)
        logger.info("batch_started batch_id=%s total=%s", batch_id, batch.total_count)

        for item in repo.list_batch_items(batch_id):
            if item.status == "failed":
                continue
            raw_text = item.raw_text
            try:
                candidate = parse_resume(raw_text, use_llm=batch.use_llm)
                match_result = match_candidate(candidate, job, use_llm=batch.use_llm)
                match_result["estimated_tokens"] = estimate_tokens(raw_text)
                record = repo.record_analysis(
                    candidate,
                    job,
                    match_result,
                    input_hash=hash_text(raw_text),
                    job_id=batch.job_id,
                    actor="batch-worker",
                    batch_id=batch_id,
                    input_chars=len(raw_text),
                )
                repo.complete_batch_item(item.id, record.id)
            except ResumeAnalyzerError as exc:
                repo.fail_batch_item(item.id, f"{exc.code}: {exc}")
            except Exception as exc:  # keep the batch moving; failure is per-item
                logger.exception("batch_item_failed item_id=%s", item.id)
                repo.fail_batch_item(item.id, f"{type(exc).__name__}: {exc}")

        finished = repo.finish_batch(batch_id)
        if finished is not None:
            logger.info(
                "batch_finished batch_id=%s status=%s completed=%s failed=%s",
                batch_id,
                finished.status,
                finished.completed_count,
                finished.failed_count,
            )
    finally:
        session.close()
