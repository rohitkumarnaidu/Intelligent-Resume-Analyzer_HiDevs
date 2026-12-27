"""SQLAlchemy persistence layer: jobs, candidates, analyses, and audit log.

Raw resume text is never stored. Candidates are deduplicated by a SHA-256
hash of their normalized email; analyses keep only an input-text hash.
Datetimes are stored as naive UTC for SQLite/Postgres portability.
"""

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    event,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)
from sqlalchemy.pool import StaticPool

from resume_analyzer.models import Candidate, JobRequirement


def utcnow() -> datetime:
    """Current UTC time as a naive datetime (portable across SQLite/Postgres)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_text(text: str) -> str:
    """SHA-256 hex digest of arbitrary text (used for input fingerprints)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def hash_email(email: str) -> str:
    """SHA-256 hex digest of a normalized email (dedupe key, never store raw lookups)."""
    return hash_text(email.strip().lower())


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 chars/token) for cost accounting; not a billing figure."""
    return max(1, len(text) // 4) if text else 0


class Base(DeclarativeBase):
    """Declarative base for all persistence models."""


class JobRecord(Base):
    """A persisted job profile used for screening."""

    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    required_skills: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    min_experience: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    required_education: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class CandidateRecord(Base):
    """A deduplicated candidate (one row per email hash)."""

    __tablename__ = "candidates"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    email_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    skills: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    experience: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    education: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    extraction_source: Mapped[str] = mapped_column(String(20), default="llm", nullable=False)
    model: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    fallback_reason: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    analyses: Mapped[List["AnalysisRecord"]] = relationship(
        back_populates="candidate", cascade="all, delete-orphan"
    )


class AnalysisRecord(Base):
    """One screening run: score breakdown and provenance for a candidate/job pair."""

    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True
    )
    job_snapshot: Mapped[Dict] = mapped_column(JSON, default=dict, nullable=False)
    total_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    recommendation: Mapped[str] = mapped_column(String(30), default="", nullable=False)
    skill_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    experience_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    education_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    matched_skills: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    missing_skills: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    reasoning: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    model: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    fallback_reason: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    score_weights: Mapped[Dict] = mapped_column(JSON, default=dict, nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    cache_key: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    batch_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("batches.id", ondelete="SET NULL"), index=True, nullable=True
    )
    estimated_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    candidate: Mapped["CandidateRecord"] = relationship(back_populates="analyses")


class AuditRecord(Base):
    """Append-only audit trail. Stores hashes/scores only, never candidate PII."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    action: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    candidate_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    actor: Mapped[str] = mapped_column(String(100), default="system", nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    model: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    details: Mapped[Dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class BatchRecord(Base):
    """An async batch screening run over many resumes for one job."""

    __tablename__ = "batches"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    job_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True
    )
    job_snapshot: Mapped[Dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True, nullable=False)
    use_llm: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    items: Mapped[List["BatchItemRecord"]] = relationship(
        back_populates="batch", cascade="all, delete-orphan", order_by="BatchItemRecord.position"
    )


class BatchItemRecord(Base):
    """One resume within a batch. raw_text is transient: cleared on completion."""

    __tablename__ = "batch_items"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    batch_id: Mapped[str] = mapped_column(
        ForeignKey("batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    filename: Mapped[str] = mapped_column(String(260), default="", nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    error: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    analysis_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("analyses.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    batch: Mapped["BatchRecord"] = relationship(back_populates="items")


def make_engine(database_url: str):
    """Create an engine, with a shared connection for in-memory SQLite."""
    if database_url in ("sqlite://", "sqlite:///:memory:"):
        engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    else:
        engine = create_engine(database_url)
    if database_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _enable_sqlite_fk(dbapi_connection, _record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def init_db(engine) -> None:
    """Create all tables if missing (dev/SQLite path; production uses Alembic)."""
    Base.metadata.create_all(engine)


def session_factory(engine) -> sessionmaker:
    """Return a sessionmaker with objects usable after commit."""
    return sessionmaker(bind=engine, expire_on_commit=False)


def _candidate_key(candidate: Candidate) -> str:
    if candidate.email and candidate.email.strip().lower() not in ("not found", ""):
        return hash_email(candidate.email)
    return hash_text(f"no-email:{candidate.name.strip().lower()}")


class AnalyzerRepository:
    """Repository over jobs/candidates/analyses/audit. Each write commits."""

    def __init__(self, session: Session):
        self.session = session

    def _audit(self, action: str, candidate_hash: str, actor: str, **fields) -> None:
        self.session.add(
            AuditRecord(
                id=uuid.uuid4().hex,
                action=action,
                candidate_hash=candidate_hash,
                actor=actor,
                source=fields.get("source", ""),
                model=fields.get("model", ""),
                prompt_version=fields.get("prompt_version", ""),
                score=fields.get("score"),
                details=fields.get("details", {}),
            )
        )

    def upsert_job(self, job: JobRequirement, job_id: str) -> JobRecord:
        """Insert (or fetch) a job profile by ID and return its record."""
        record = self.session.get(JobRecord, job_id)
        if record is None:
            record = JobRecord(
                id=job_id,
                title=job.title,
                required_skills=list(job.required_skills),
                min_experience=job.min_experience,
                required_education=job.required_education,
            )
            self.session.add(record)
            self.session.commit()
        return record

    def get_job(self, job_id: str) -> Optional[JobRecord]:
        """Fetch a job profile by ID, or None."""
        return self.session.get(JobRecord, job_id)

    def list_jobs(self) -> List[JobRecord]:
        """List job profiles in creation order."""
        return list(self.session.query(JobRecord).order_by(JobRecord.created_at).all())

    def get_or_create_candidate(self, candidate: Candidate) -> CandidateRecord:
        """Fetch by email hash, updating mutable fields, or insert a new candidate."""
        email_hash = _candidate_key(candidate)
        record = (
            self.session.query(CandidateRecord)
            .filter_by(email_hash=email_hash)
            .one_or_none()
        )
        if record is None:
            record = CandidateRecord(
                id=uuid.uuid4().hex,
                name=candidate.name,
                email=candidate.email,
                email_hash=email_hash,
                skills=list(candidate.skills),
                experience=candidate.experience,
                education=candidate.education,
                extraction_source=candidate.extraction_source,
                model=candidate.model,
                prompt_version=candidate.prompt_version,
                fallback_reason=getattr(candidate, "fallback_reason", "") or "",
            )
            self.session.add(record)
        else:
            record.name = candidate.name
            record.email = candidate.email
            record.skills = list(candidate.skills)
            record.experience = candidate.experience
            record.education = candidate.education
            record.extraction_source = candidate.extraction_source
            record.model = candidate.model
            record.prompt_version = candidate.prompt_version
            record.fallback_reason = getattr(candidate, "fallback_reason", "") or ""
        self.session.commit()
        return record

    def get_candidate(self, candidate_id: str) -> Optional[CandidateRecord]:
        """Fetch a candidate by ID, or None."""
        return self.session.get(CandidateRecord, candidate_id)

    def record_analysis(
        self,
        candidate: Candidate,
        job: JobRequirement,
        match_result: Dict,
        input_hash: str,
        job_id: Optional[str] = None,
        actor: str = "api",
        cache_key: Optional[str] = None,
        batch_id: Optional[str] = None,
        estimated_tokens: int = 0,
        input_chars: Optional[int] = None,
    ) -> AnalysisRecord:
        """Persist one screening run (creating/updating the candidate) plus audit."""
        candidate_record = self.get_or_create_candidate(candidate)
        breakdown = match_result.get("breakdown", {})
        score_weights = match_result.get("score_weights") or job.score_weights()
        record = AnalysisRecord(
            id=uuid.uuid4().hex,
            candidate_id=candidate_record.id,
            job_id=job_id,
            job_snapshot={
                "title": job.title,
                "required_skills": list(job.required_skills),
                "min_experience": job.min_experience,
                "required_education": job.required_education,
                "score_weights": score_weights,
            },
            total_score=float(match_result.get("total_score", 0.0)),
            recommendation=match_result.get("recommendation", ""),
            skill_score=float(breakdown.get("skill_score", 0.0)),
            experience_score=float(breakdown.get("experience_score", 0.0)),
            education_score=float(breakdown.get("education_score", 0.0)),
            matched_skills=list(match_result.get("matched_skills") or []),
            missing_skills=list(match_result.get("missing_skills") or []),
            reasoning=match_result.get("reasoning", ""),
            source=match_result.get("source", "unknown"),
            model=match_result.get("model", ""),
            prompt_version=match_result.get("prompt_version", ""),
            fallback_reason=match_result.get("fallback_reason", "") or "",
            score_weights=score_weights,
            input_hash=input_hash,
            cache_key=cache_key,
            batch_id=batch_id,
            estimated_tokens=int(match_result.get("estimated_tokens") or estimated_tokens),
        )
        self.session.add(record)
        self._audit(
            "analysis_created",
            candidate_record.email_hash,
            actor,
            source=record.source,
            model=record.model,
            prompt_version=record.prompt_version,
            score=record.total_score,
            details={
                "analysis_id": record.id,
                "job_title": job.title,
                "input_chars": input_chars or 0,
                "estimated_tokens": record.estimated_tokens,
                "fallback_reason": record.fallback_reason,
                "score_weights": score_weights,
            },
        )
        self.session.commit()
        return record

    def get_analysis(self, analysis_id: str) -> Optional[AnalysisRecord]:
        """Fetch an analysis by ID, or None."""
        return self.session.get(AnalysisRecord, analysis_id)

    def count_candidates(self) -> int:
        """Count stored candidates."""
        return self.session.query(CandidateRecord).count()

    def count_analyses(self) -> int:
        """Count stored analyses."""
        return self.session.query(AnalysisRecord).count()

    def delete_analysis(self, analysis_id: str, actor: str = "api") -> bool:
        """Hard-delete one analysis (history entry). Audited, hash-only."""
        record = self.session.get(AnalysisRecord, analysis_id)
        if record is None:
            return False
        candidate = self.session.get(CandidateRecord, record.candidate_id)
        candidate_hash = candidate.email_hash if candidate is not None else ""
        self.session.delete(record)
        self._audit("analysis_deleted", candidate_hash, actor, details={"analysis_id": analysis_id})
        self.session.commit()
        return True

    def clear_analyses(self, actor: str = "api") -> int:
        """Delete every analysis (clears review history). Returns the count removed."""
        count = self.session.query(AnalysisRecord).count()
        if count:
            self.session.query(AnalysisRecord).delete()
            self._audit("history_cleared", "", actor, details={"deleted": count})
            self.session.commit()
        return count

    def delete_candidate(self, candidate_id: str, actor: str = "api") -> bool:
        """Hard-delete a candidate and (via cascade) their analyses. Audited."""
        record = self.session.get(CandidateRecord, candidate_id)
        if record is None:
            return False
        candidate_hash = record.email_hash
        self.session.query(AnalysisRecord).filter_by(candidate_id=candidate_id).delete()
        self.session.delete(record)
        self._audit("candidate_deleted", candidate_hash, actor)
        self.session.commit()
        return True

    def purge_expired(self, retention_days: int, actor: str = "system") -> int:
        """Hard-delete candidates created earlier than the retention window."""
        from datetime import timedelta

        cutoff = utcnow() - timedelta(days=retention_days)
        stale = (
            self.session.query(CandidateRecord)
            .filter(CandidateRecord.created_at < cutoff)
            .all()
        )
        for record in stale:
            candidate_hash = record.email_hash
            self.session.query(AnalysisRecord).filter_by(candidate_id=record.id).delete()
            self.session.delete(record)
            self._audit("candidate_purged", candidate_hash, actor)
        self.session.commit()
        return len(stale)

    def get_analysis_by_cache_key(self, cache_key: str) -> Optional[AnalysisRecord]:
        """Latest analysis stored under a result-cache key, or None."""
        return (
            self.session.query(AnalysisRecord)
            .filter_by(cache_key=cache_key)
            .order_by(AnalysisRecord.created_at.desc())
            .first()
        )

    def list_analyses(
        self,
        job_id: Optional[str] = None,
        min_score: Optional[float] = None,
        query: Optional[str] = None,
        sort: str = "created",
        page: int = 1,
        page_size: int = 20,
    ):
        """Paginated analyses with candidate rows: ([(analysis, candidate)], total)."""
        base = (
            self.session.query(AnalysisRecord, CandidateRecord)
            .join(CandidateRecord, CandidateRecord.id == AnalysisRecord.candidate_id)
            .outerjoin(JobRecord, JobRecord.id == AnalysisRecord.job_id)
        )
        if job_id:
            base = base.filter(AnalysisRecord.job_id == job_id)
        if min_score is not None:
            base = base.filter(AnalysisRecord.total_score >= min_score)
        if query:
            like = f"%{query}%"
            base = base.filter(
                CandidateRecord.name.ilike(like)
                | CandidateRecord.email.ilike(like)
                | JobRecord.title.ilike(like)
            )
        total = base.count()
        if sort == "score":
            base = base.order_by(AnalysisRecord.total_score.desc())
        else:
            base = base.order_by(AnalysisRecord.created_at.desc())
        rows = base.offset((page - 1) * page_size).limit(page_size).all()
        return [(analysis, candidate) for analysis, candidate in rows], total

    def create_batch(self, job: JobRequirement, items, job_id=None, use_llm=True):
        """Create a queued batch. Items are (filename, raw_text, preset_error) triples."""
        batch = BatchRecord(
            id=uuid.uuid4().hex,
            job_id=job_id,
            job_snapshot={
                "title": job.title,
                "required_skills": list(job.required_skills),
                "min_experience": job.min_experience,
                "required_education": job.required_education,
                "score_weights": job.score_weights(),
            },
            status="queued",
            use_llm=use_llm,
            total_count=len(items),
        )
        self.session.add(batch)
        self.session.flush()
        for position, (filename, raw_text, error) in enumerate(items):
            self.session.add(
                BatchItemRecord(
                    id=uuid.uuid4().hex,
                    batch_id=batch.id,
                    position=position,
                    filename=filename,
                    raw_text=raw_text if not error else "",
                    status="failed" if error else "pending",
                    error=error,
                )
            )
        self.session.commit()
        return batch

    def get_batch(self, batch_id: str) -> Optional[BatchRecord]:
        """Fetch a batch by ID, or None."""
        return self.session.get(BatchRecord, batch_id)

    def list_batch_items(self, batch_id: str) -> List[BatchItemRecord]:
        """Batch items in submission order."""
        return (
            self.session.query(BatchItemRecord)
            .filter_by(batch_id=batch_id)
            .order_by(BatchItemRecord.position)
            .all()
        )

    def start_batch(self, batch_id: str) -> None:
        """Mark a batch running."""
        batch = self.session.get(BatchRecord, batch_id)
        if batch is not None:
            batch.status = "running"
            batch.started_at = utcnow()
            self.session.commit()

    def complete_batch_item(self, item_id: str, analysis_id: str) -> None:
        """Mark an item completed, link its analysis, and purge its raw text."""
        item = self.session.get(BatchItemRecord, item_id)
        if item is not None:
            item.status = "completed"
            item.analysis_id = analysis_id
            item.raw_text = ""
            self.session.commit()

    def fail_batch_item(self, item_id: str, error: str) -> None:
        """Mark an item failed and purge its raw text."""
        item = self.session.get(BatchItemRecord, item_id)
        if item is not None:
            item.status = "failed"
            item.error = error[:1000]
            item.raw_text = ""
            self.session.commit()

    def finish_batch(self, batch_id: str) -> Optional[BatchRecord]:
        """Set terminal status/counts from item outcomes; returns the batch."""
        batch = self.session.get(BatchRecord, batch_id)
        if batch is None:
            return None
        items = self.list_batch_items(batch_id)
        completed = sum(1 for item in items if item.status == "completed")
        failed = sum(1 for item in items if item.status == "failed")
        batch.completed_count = completed
        batch.failed_count = failed
        if failed == 0:
            batch.status = "completed"
        elif completed > 0:
            batch.status = "partial"
        else:
            batch.status = "failed"
        batch.finished_at = utcnow()
        self.session.commit()
        return batch

    def batch_results(self, batch_id: str) -> List[AnalysisRecord]:
        """Analyses belonging to a batch, ranked by score descending."""
        return (
            self.session.query(AnalysisRecord)
            .filter_by(batch_id=batch_id)
            .order_by(AnalysisRecord.total_score.desc())
            .all()
        )
