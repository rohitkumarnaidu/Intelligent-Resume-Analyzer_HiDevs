"""FastAPI backend for the Intelligent Resume Analyzer.

Run from the repo root:  uvicorn apps.api.server:app --port 8000
Or directly:             python apps/api/server.py

Persistence note: set DATABASE_URL (e.g. postgresql+psycopg://...) to use
the SQLAlchemy repository (Alembic migrations in apps/api/alembic). Without
it, jobs/analyses live in an in-memory store for local demos/tests.
"""

import csv
import io
import json
import logging
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    Form,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from resume_analyzer.config import Settings, get_settings
from resume_analyzer.database import (
    AnalyzerRepository,
    estimate_tokens,
    hash_text,
    init_db,
    make_engine,
    session_factory,
)
from resume_analyzer.exceptions import FileLoadError, ParseError, ResumeAnalyzerError
from resume_analyzer.matcher import match_candidate
from resume_analyzer.models import Candidate, JobRequirement, normalize_score_weights
from resume_analyzer.observability import (
    CorrelationIdFilter,
    get_correlation_id,
    reset_correlation_id,
    set_correlation_id,
)
from resume_analyzer.parser import (
    LLM_PROMPT_VERSION as PARSER_PROMPT_VERSION,
)
from resume_analyzer.parser import extract_text_from_bytes, parse_resume
from resume_analyzer.matcher import LLM_PROMPT_VERSION as MATCHER_PROMPT_VERSION

try:
    from apps.api.batch_worker import process_batch
    from apps.api.schemas import (
        AnalysisListOut,
        AnalysisOut,
        BatchDetailOut,
        BatchItemOut,
        BatchOut,
        CandidateDetailOut,
        CandidateOut,
        JobCreate,
        JobOut,
        ScoreBreakdownOut,
        ScoreWeightsOut,
    )
except ImportError:  # direct `python apps/api/server.py` execution
    from batch_worker import process_batch
    from schemas import (
        AnalysisListOut,
        AnalysisOut,
        BatchDetailOut,
        BatchItemOut,
        BatchOut,
        CandidateDetailOut,
        CandidateOut,
        JobCreate,
        JobOut,
        ScoreBreakdownOut,
        ScoreWeightsOut,
    )

logger = logging.getLogger(__name__)


class _JsonFormatter(logging.Formatter):
    """One-line JSON logs with correlation ID and exception details."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%SZ"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", "-"),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def _configure_logging(level_name: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(_JsonFormatter())
    handler.addFilter(CorrelationIdFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(getattr(logging, level_name, logging.INFO))


def _error(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "correlation_id": get_correlation_id(),
            }
        },
    )


def _to_analysis_out(analysis_id: str, candidate, match_result, candidate_id=None,
                     created_at=None) -> AnalysisOut:
    weights = match_result.get("score_weights") or {}
    result = AnalysisOut(
        id=analysis_id,
        candidate=CandidateOut(**candidate.to_dict()),
        job_title=match_result["job_title"],
        total_score=match_result["total_score"],
        recommendation=match_result["recommendation"],
        breakdown=ScoreBreakdownOut(**match_result["breakdown"]),
        matched_skills=match_result["matched_skills"],
        missing_skills=match_result["missing_skills"],
        reasoning=match_result["reasoning"],
        source=match_result["source"],
        model=match_result["model"],
        prompt_version=match_result["prompt_version"],
        estimated_tokens=int(match_result.get("estimated_tokens") or 0),
        fallback_reason=match_result.get("fallback_reason", "") or "",
        score_weights=ScoreWeightsOut(
            skill_weight=float(weights.get("skill_weight", 50.0)),
            experience_weight=float(weights.get("experience_weight", 30.0)),
            education_weight=float(weights.get("education_weight", 20.0)),
        ),
        created_at=created_at,
    )
    result.candidate.id = candidate_id
    return result


def _job_out(record) -> JobOut:
    return JobOut(
        id=record.id,
        title=record.title,
        required_skills=list(record.required_skills),
        min_experience=record.min_experience,
        required_education=record.required_education,
    )


def _candidate_detail(record) -> CandidateDetailOut:
    return CandidateDetailOut(
        id=record.id,
        name=record.name,
        email=record.email,
        skills=list(record.skills),
        experience=record.experience,
        education=record.education,
        extraction_source=record.extraction_source,
        model=record.model,
        prompt_version=record.prompt_version,
        created_at=record.created_at,
    )


def _batch_out(record) -> BatchOut:
    return BatchOut(
        id=record.id,
        status=record.status,
        total_count=record.total_count,
        completed_count=record.completed_count,
        failed_count=record.failed_count,
        created_at=record.created_at,
    )


def _analysis_out_from_records(analysis, candidate_record) -> AnalysisOut:
    candidate = Candidate(
        name=candidate_record.name,
        email=candidate_record.email,
        skills=list(candidate_record.skills),
        experience=candidate_record.experience,
        education=candidate_record.education,
        extraction_source=candidate_record.extraction_source,
        model=candidate_record.model,
        prompt_version=candidate_record.prompt_version,
        fallback_reason=getattr(candidate_record, "fallback_reason", "") or "",
    )
    snapshot_weights = (analysis.job_snapshot or {}).get("score_weights") or {}
    stored_weights = getattr(analysis, "score_weights", None) or snapshot_weights
    return _to_analysis_out(
        analysis.id,
        candidate,
        {
            "job_title": analysis.job_snapshot.get("title", ""),
            "total_score": analysis.total_score,
            "recommendation": analysis.recommendation,
            "breakdown": {
                "skill_score": analysis.skill_score,
                "experience_score": analysis.experience_score,
                "education_score": analysis.education_score,
            },
            "matched_skills": list(analysis.matched_skills),
            "missing_skills": list(analysis.missing_skills),
            "reasoning": analysis.reasoning,
            "source": analysis.source,
            "model": analysis.model,
            "prompt_version": analysis.prompt_version,
            "estimated_tokens": analysis.estimated_tokens,
            "fallback_reason": getattr(analysis, "fallback_reason", "") or "",
            "score_weights": stored_weights,
        },
        candidate_id=candidate_record.id,
        created_at=getattr(analysis, "created_at", None),
    )


class AuthError(Exception):
    """Typed auth failure carrying HTTP status and stable error code."""

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    """Build the API app (DB-backed when DATABASE_URL set, else in-memory)."""
    settings = settings or get_settings()
    if settings.api_env == "production" and not settings.api_keys and not settings.jwt_secret:
        raise RuntimeError(
            "API_KEYS or JWT_SECRET must be configured when API_ENV=production."
        )
    _configure_logging(settings.log_level)
    app = FastAPI(title="Intelligent Resume Analyzer API", version="0.1.0")
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["X-API-Key", "X-Correlation-ID", "Content-Type"],
        )

    jobs: dict = {}
    analyses: dict = {}

    engine = make_engine(settings.database_url) if settings.database_url else None
    if engine is not None:
        init_db(engine)
        logger.info("persistence_enabled backend=database")
    SessionLocal = session_factory(engine) if engine is not None else None

    @contextmanager
    def _repository():
        session = SessionLocal()
        try:
            yield AnalyzerRepository(session)
        finally:
            session.close()

    def _authenticate(request: Request) -> str:
        """Resolve caller role from a Bearer JWT (preferred) or X-API-Key.

        Returns 'anonymous' when no auth method is configured (dev mode).
        JWTs are verified with JWT_SECRET (HS256); the `role` claim must be
        recruiter/admin. Tokens are issued by an external IdP/service.
        """
        if settings.jwt_secret:
            authorization = request.headers.get("Authorization", "")
            if authorization.startswith("Bearer "):
                import jwt as pyjwt

                try:
                    claims = pyjwt.decode(
                        authorization.removeprefix("Bearer ").strip(),
                        settings.jwt_secret,
                        algorithms=["HS256"],
                    )
                except pyjwt.PyJWTError as exc:
                    raise AuthError(
                        401, "authentication_required", "Invalid bearer token."
                    ) from exc
                role_name = str(claims.get("role", ""))
                return role_name or "unknown"
        if not settings.api_keys:
            return "anonymous"
        role = settings.api_keys.get(request.headers.get("X-API-Key", ""))
        if role is None:
            raise AuthError(401, "authentication_required", "A valid X-API-Key header is required.")
        return role

    def _require_roles(*roles):
        def dependency(request: Request) -> str:
            role = _authenticate(request)
            if settings.api_keys and role not in roles:
                raise AuthError(403, "forbidden", f"Role '{role}' cannot perform this action.")
            return role

        return dependency

    recruiter_or_admin = _require_roles("recruiter", "admin")
    admin_only = _require_roles("admin")

    def _validated_weights(skill_weight, experience_weight, education_weight):
        """Return (normalized_weights_dict, None) or (None, typed error response)."""
        try:
            return normalize_score_weights(skill_weight, experience_weight, education_weight), None
        except (TypeError, ValueError):
            return None, _error(
                422,
                "invalid_score_weights",
                "Score weights must each be 0-100 and total more than 0; "
                "they are normalized to sum to 100.",
            )

    def _resolve_job(job_id, title, skills, min_experience, required_education,
                     weights=None):
        """Return (job, resolved_id) or a typed JSONResponse error."""
        weights = weights or {}
        resolved_job_id = job_id or None
        if resolved_job_id:
            if SessionLocal is not None:
                with _repository() as repo:
                    stored = repo.get_job(resolved_job_id)
                if stored is None:
                    return _error(
                        404, "job_not_found", f"Job '{resolved_job_id}' not found."
                    )
                return (
                    JobRequirement(
                        title=stored.title,
                        required_skills=list(stored.required_skills),
                        min_experience=stored.min_experience,
                        required_education=stored.required_education,
                        skill_weight=weights.get("skill_weight", 50.0),
                        experience_weight=weights.get("experience_weight", 30.0),
                        education_weight=weights.get("education_weight", 20.0),
                    ),
                    resolved_job_id,
                )
            stored = jobs.get(resolved_job_id)
            if stored is None:
                return _error(404, "job_not_found", f"Job '{resolved_job_id}' not found.")
            return (
                JobRequirement(
                    title=stored.title,
                    required_skills=stored.required_skills,
                    min_experience=stored.min_experience,
                    required_education=stored.required_education,
                    skill_weight=weights.get("skill_weight", 50.0),
                    experience_weight=weights.get("experience_weight", 30.0),
                    education_weight=weights.get("education_weight", 20.0),
                ),
                resolved_job_id,
            )
        if title and skills:
            return (
                JobRequirement(
                    title=title,
                    required_skills=[s.strip() for s in skills.split(",") if s.strip()],
                    min_experience=min_experience,
                    required_education=required_education,
                    skill_weight=weights.get("skill_weight", 50.0),
                    experience_weight=weights.get("experience_weight", 30.0),
                    education_weight=weights.get("education_weight", 20.0),
                ),
                None,
            )
        return _error(
            422,
            "job_required",
            "Provide a job_id, or inline title and skills form fields.",
        )

    def _cache_key_for(raw_text: str, job: JobRequirement, use_llm: bool) -> str:
        snapshot = {
            "title": job.title,
            "required_skills": list(job.required_skills),
            "min_experience": job.min_experience,
            "required_education": job.required_education,
            "score_weights": job.score_weights(),
        }
        material = "|".join(
            [
                hash_text(raw_text),
                json.dumps(snapshot, sort_keys=True),
                settings.groq_model,
                PARSER_PROMPT_VERSION,
                MATCHER_PROMPT_VERSION,
                str(use_llm),
            ]
        )
        return hash_text(material)

    rate_state = {"window_start": time.monotonic(), "counts": {}}

    def _is_rate_limited(key: str) -> bool:
        limit = settings.rate_limit_per_minute
        if limit <= 0:
            return False
        now = time.monotonic()
        if now - rate_state["window_start"] >= 60:
            rate_state["window_start"] = now
            rate_state["counts"] = {}
        counts = rate_state["counts"]
        counts[key] = counts.get(key, 0) + 1
        return counts[key] > limit

    @app.middleware("http")
    async def correlation_middleware(request, call_next):
        correlation_id = request.headers.get("X-Correlation-ID") or uuid.uuid4().hex
        token = set_correlation_id(correlation_id)
        try:
            if request.url.path != "/health":
                client_host = request.client.host if request.client else "-"
                rate_key = f"{request.headers.get('X-API-Key', '')}:{client_host}"
                if _is_rate_limited(rate_key):
                    response = _error(
                        429, "rate_limited", "Rate limit exceeded; retry shortly."
                    )
                    response.headers["X-Correlation-ID"] = correlation_id
                    response.headers["Retry-After"] = "60"
                    return response
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            logger.info(
                "api_request method=%s path=%s status=%s",
                request.method,
                request.url.path,
                response.status_code,
            )
            return response
        finally:
            reset_correlation_id(token)

    @app.exception_handler(ResumeAnalyzerError)
    async def resume_error_handler(request, exc: ResumeAnalyzerError):
        status_code = 422 if isinstance(exc, (FileLoadError, ParseError)) else 500
        if status_code == 500:
            logger.error("resume_analysis_failed code=%s", exc.code, exc_info=exc)
        return _error(status_code, exc.code, str(exc))

    @app.exception_handler(AuthError)
    async def auth_error_handler(request, exc: AuthError):
        return _error(exc.status_code, exc.code, str(exc))

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        return {
            "status": "ready",
            "llm_configured": bool(settings.groq_api_key),
            "model": settings.groq_model,
            "fallback_available": True,
            "persistence": "database" if SessionLocal is not None else "memory",
            "auth": "enabled" if settings.api_keys else "disabled",
        }

    @app.post("/jobs", response_model=JobOut, status_code=201)
    def create_job(payload: JobCreate, role: str = Depends(recruiter_or_admin)):
        job_id = uuid.uuid4().hex
        requirement = JobRequirement(
            title=payload.title,
            required_skills=list(payload.required_skills),
            min_experience=payload.min_experience,
            required_education=payload.required_education,
        )
        if SessionLocal is not None:
            with _repository() as repo:
                job = _job_out(repo.upsert_job(requirement, job_id))
        else:
            job = JobOut(id=job_id, **payload.model_dump())
            jobs[job_id] = job
        logger.info("job_created job_id=%s title=%s", job_id, job.title)
        return job

    @app.get("/jobs", response_model=list[JobOut])
    def list_jobs(role: str = Depends(recruiter_or_admin)):
        if SessionLocal is not None:
            with _repository() as repo:
                return [_job_out(record) for record in repo.list_jobs()]
        return list(jobs.values())

    @app.get("/jobs/{job_id}", response_model=JobOut)
    def get_job(job_id: str, role: str = Depends(recruiter_or_admin)):
        if SessionLocal is not None:
            with _repository() as repo:
                record = repo.get_job(job_id)
                if record is None:
                    return _error(404, "job_not_found", f"Job '{job_id}' not found.")
                return _job_out(record)
        job = jobs.get(job_id)
        if job is None:
            return _error(404, "job_not_found", f"Job '{job_id}' not found.")
        return job

    @app.post("/analyze", response_model=AnalysisOut, status_code=201)
    async def analyze(
        file: Optional[UploadFile] = File(None),
        text: Optional[str] = Form(None),
        job_id: Optional[str] = Form(None),
        title: Optional[str] = Form(None),
        skills: Optional[str] = Form(None),
        min_experience: float = Form(0.0),
        required_education: str = Form(""),
        use_llm: bool = Form(True),
        skill_weight: float = Form(50.0),
        experience_weight: float = Form(30.0),
        education_weight: float = Form(20.0),
        role: str = Depends(recruiter_or_admin),
    ):
        if file is not None:
            raw_text = extract_text_from_bytes(await file.read(), file.filename or "resume")
        elif text and text.strip():
            raw_text = text
        else:
            return _error(422, "resume_required", "Provide a resume file or resume text.")

        weights, weights_error = _validated_weights(
            skill_weight, experience_weight, education_weight
        )
        if weights_error is not None:
            return weights_error
        resolved = _resolve_job(
            job_id, title, skills, min_experience, required_education, weights=weights
        )
        if isinstance(resolved, JSONResponse):
            return resolved
        job, resolved_job_id = resolved

        cache_key = None
        if SessionLocal is not None and settings.result_cache_enabled:
            cache_key = _cache_key_for(raw_text, job, use_llm)
            with _repository() as repo:
                cached = repo.get_analysis_by_cache_key(cache_key)
                if cached is not None:
                    cached_candidate = repo.get_candidate(cached.candidate_id)
                    logger.info("analysis_cache_hit analysis_id=%s", cached.id)
                    return _analysis_out_from_records(cached, cached_candidate)

        candidate = parse_resume(raw_text, use_llm=use_llm)
        match_result = match_candidate(candidate, job, use_llm=use_llm)
        candidate_id = None
        created_at = datetime.now(timezone.utc).replace(tzinfo=None)
        match_result = dict(match_result)
        match_result["estimated_tokens"] = estimate_tokens(raw_text)
        match_result["fallback_reason"] = (
            match_result.get("fallback_reason") or candidate.fallback_reason or ""
        )
        match_result["score_weights"] = match_result.get("score_weights") or weights
        if SessionLocal is not None:
            with _repository() as repo:
                record = repo.record_analysis(
                    candidate,
                    job,
                    match_result,
                    input_hash=hash_text(raw_text),
                    job_id=resolved_job_id,
                    actor=f"api:{role}",
                    cache_key=cache_key,
                    estimated_tokens=match_result["estimated_tokens"],
                    input_chars=len(raw_text),
                )
                analysis_id = record.id
                candidate_id = record.candidate_id
                created_at = record.created_at
        else:
            analysis_id = uuid.uuid4().hex
        result = _to_analysis_out(
            analysis_id, candidate, match_result, candidate_id, created_at=created_at
        )
        if SessionLocal is None:
            analyses[analysis_id] = result
        logger.info(
            "analysis_completed analysis_id=%s source=%s score=%s fallback_reason=%s",
            analysis_id,
            match_result["source"],
            match_result["total_score"],
            match_result.get("fallback_reason") or "-",
        )
        return result

    @app.post("/batch", response_model=BatchOut, status_code=202)
    async def create_batch(
        background_tasks: BackgroundTasks,
        files: List[UploadFile] = File(...),
        job_id: Optional[str] = Form(None),
        title: Optional[str] = Form(None),
        skills: Optional[str] = Form(None),
        min_experience: float = Form(0.0),
        required_education: str = Form(""),
        use_llm: bool = Form(True),
        skill_weight: float = Form(50.0),
        experience_weight: float = Form(30.0),
        education_weight: float = Form(20.0),
        role: str = Depends(recruiter_or_admin),
    ):
        if SessionLocal is None:
            return _error(
                501,
                "persistence_not_configured",
                "Batch processing requires DATABASE_URL to be configured.",
            )
        weights, weights_error = _validated_weights(
            skill_weight, experience_weight, education_weight
        )
        if weights_error is not None:
            return weights_error
        resolved = _resolve_job(
            job_id, title, skills, min_experience, required_education, weights=weights
        )
        if isinstance(resolved, JSONResponse):
            return resolved
        job, resolved_job_id = resolved

        items = []
        for uploaded in files:
            filename = uploaded.filename or "resume"
            try:
                raw_text = extract_text_from_bytes(await uploaded.read(), filename)
                items.append((filename, raw_text, ""))
            except ResumeAnalyzerError as exc:
                items.append((filename, "", f"{exc.code}: {exc}"))

        with _repository() as repo:
            batch = repo.create_batch(job, items, job_id=resolved_job_id, use_llm=use_llm)
            batch_id = batch.id
            queued = _batch_out(batch)

        if settings.redis_url:
            try:
                from redis import Redis
                from rq import Queue

                queue = Queue(
                    "resume-analysis", connection=Redis.from_url(settings.redis_url)
                )
                queue.enqueue(
                    "apps.api.batch_worker.process_batch",
                    batch_id,
                    settings.database_url,
                    job_timeout=3600,
                )
            except Exception as exc:
                logger.exception("batch_enqueue_failed batch_id=%s", batch_id)
                return _error(503, "queue_unavailable", f"Could not enqueue batch: {exc}")
        else:
            background_tasks.add_task(process_batch, batch_id, settings.database_url)

        logger.info("batch_queued batch_id=%s total=%s", batch_id, queued.total_count)
        return queued

    @app.get("/batch/{batch_id}", response_model=BatchDetailOut)
    def get_batch(batch_id: str, role: str = Depends(recruiter_or_admin)):
        if SessionLocal is None:
            return _error(
                501,
                "persistence_not_configured",
                "Batch processing requires DATABASE_URL to be configured.",
            )
        with _repository() as repo:
            batch = repo.get_batch(batch_id)
            if batch is None:
                return _error(404, "batch_not_found", f"Batch '{batch_id}' not found.")
            item_outs = [
                BatchItemOut(
                    filename=item.filename,
                    status=item.status,
                    error=item.error,
                    analysis_id=item.analysis_id,
                )
                for item in repo.list_batch_items(batch_id)
            ]
            results = []
            for analysis in repo.batch_results(batch_id):
                candidate = repo.get_candidate(analysis.candidate_id)
                if candidate is not None:
                    results.append(_analysis_out_from_records(analysis, candidate))
            return BatchDetailOut(
                **_batch_out(batch).model_dump(), items=item_outs, results=results
            )

    def _filtered_memory_analyses(job_id, min_score, query, sort):
        values = list(analyses.values())
        if job_id and job_id in jobs:
            values = [v for v in values if v.job_title == jobs[job_id].title]
        if min_score is not None:
            values = [v for v in values if v.total_score >= min_score]
        if query:
            needle = query.lower()
            values = [
                v
                for v in values
                if needle in v.candidate.name.lower()
                or needle in v.candidate.email.lower()
                or needle in v.job_title.lower()
            ]
        if sort == "score":
            values.sort(key=lambda v: v.total_score, reverse=True)
        return values

    @app.get("/analyses", response_model=AnalysisListOut)
    def list_analyses(
        job_id: Optional[str] = Query(None),
        min_score: Optional[float] = Query(None, ge=0, le=100),
        q: Optional[str] = Query(None),
        sort: str = Query("created", pattern="^(created|score)$"),
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        role: str = Depends(recruiter_or_admin),
    ):
        if SessionLocal is not None:
            with _repository() as repo:
                rows, total = repo.list_analyses(
                    job_id=job_id,
                    min_score=min_score,
                    query=q,
                    sort=sort,
                    page=page,
                    page_size=page_size,
                )
                items = [_analysis_out_from_records(a, c) for a, c in rows]
        else:
            filtered = _filtered_memory_analyses(job_id, min_score, q, sort)
            total = len(filtered)
            start = (page - 1) * page_size
            items = filtered[start:start + page_size]
        return AnalysisListOut(items=items, total=total, page=page, page_size=page_size)

    @app.get("/analyses/export")
    def export_analyses(
        job_id: Optional[str] = Query(None),
        min_score: Optional[float] = Query(None, ge=0, le=100),
        q: Optional[str] = Query(None),
        role: str = Depends(recruiter_or_admin),
    ):
        if SessionLocal is not None:
            with _repository() as repo:
                rows, _total = repo.list_analyses(
                    job_id=job_id,
                    min_score=min_score,
                    query=q,
                    sort="score",
                    page=1,
                    page_size=10000,
                )
                items = [_analysis_out_from_records(a, c) for a, c in rows]
        else:
            items = _filtered_memory_analyses(job_id, min_score, q, "score")

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "candidate", "email", "job", "score", "recommendation",
                "matched_skills", "missing_skills", "engine", "model",
                "estimated_tokens",
            ]
        )
        for item in items:
            writer.writerow(
                [
                    item.candidate.name,
                    item.candidate.email,
                    item.job_title,
                    item.total_score,
                    item.recommendation,
                    "; ".join(item.matched_skills),
                    "; ".join(item.missing_skills),
                    item.source,
                    item.model,
                    item.estimated_tokens,
                ]
            )
        return Response(
            content=buffer.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=analyses.csv"},
        )

    @app.delete("/analyses/{analysis_id}", status_code=204)
    def delete_analysis(analysis_id: str, role: str = Depends(recruiter_or_admin)):
        if SessionLocal is not None:
            with _repository() as repo:
                deleted = repo.delete_analysis(analysis_id, actor=f"api:{role}")
        else:
            deleted = analyses.pop(analysis_id, None) is not None
        if not deleted:
            return _error(404, "analysis_not_found", f"Analysis '{analysis_id}' not found.")
        logger.info("analysis_deleted analysis_id=%s", analysis_id)
        return Response(status_code=204)

    @app.delete("/analyses")
    def clear_analyses(role: str = Depends(recruiter_or_admin)):
        if SessionLocal is not None:
            with _repository() as repo:
                deleted = repo.clear_analyses(actor=f"api:{role}")
        else:
            deleted = len(analyses)
            analyses.clear()
        logger.info("history_cleared deleted=%s", deleted)
        return {"deleted": deleted}

    @app.get("/analyses/{analysis_id}", response_model=AnalysisOut)
    def get_analysis(analysis_id: str, role: str = Depends(recruiter_or_admin)):
        if SessionLocal is not None:
            with _repository() as repo:
                record = repo.get_analysis(analysis_id)
                if record is None:
                    return _error(
                        404, "analysis_not_found", f"Analysis '{analysis_id}' not found."
                    )
                candidate_record = repo.get_candidate(record.candidate_id)
                if candidate_record is None:
                    return _error(
                        404, "analysis_not_found", f"Analysis '{analysis_id}' not found."
                    )
                return _analysis_out_from_records(record, candidate_record)
        result = analyses.get(analysis_id)
        if result is None:
            return _error(404, "analysis_not_found", f"Analysis '{analysis_id}' not found.")
        return result

    @app.get("/candidates/{candidate_id}", response_model=CandidateDetailOut)
    def get_candidate(candidate_id: str, role: str = Depends(recruiter_or_admin)):
        if SessionLocal is None:
            return _error(
                501,
                "persistence_not_configured",
                "Candidate storage requires DATABASE_URL to be configured.",
            )
        with _repository() as repo:
            record = repo.get_candidate(candidate_id)
            if record is None:
                return _error(
                    404, "candidate_not_found", f"Candidate '{candidate_id}' not found."
                )
            return _candidate_detail(record)

    @app.delete("/candidates/{candidate_id}", status_code=204)
    def delete_candidate(candidate_id: str, role: str = Depends(admin_only)):
        if SessionLocal is None:
            return _error(
                501,
                "persistence_not_configured",
                "Candidate storage requires DATABASE_URL to be configured.",
            )
        with _repository() as repo:
            deleted = repo.delete_candidate(candidate_id, actor=f"api:{role}")
        if not deleted:
            return _error(404, "candidate_not_found", f"Candidate '{candidate_id}' not found.")
        logger.info("candidate_deleted candidate_id=%s", candidate_id)
        return Response(status_code=204)

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=get_settings().api_port)
