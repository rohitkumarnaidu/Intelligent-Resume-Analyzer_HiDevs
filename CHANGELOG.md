# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added — production backend program (M1–M4)

- Deterministic offline fallback for extraction and scoring (works with no
  Groq API key, `--no-llm` CLI flag / Streamlit toggle); Groq model switched
  to `openai/gpt-oss-120b` (env: `GROQ_MODEL`) after the previous default was
  decommissioned upstream.
- Hallucination + injection guards: LLM skill lists are filtered to the
  required skills, scores earn zero skill points when nothing matched, and
  resume/candidate content is delimited as untrusted data in prompts.
- DOCX table extraction, scanned-PDF detection, and upload/text size limits.
- FastAPI backend (`apps/api`): analyze/jobs/batch/history/CSV-export
  endpoints, typed JSON errors, correlation IDs, JSON structured logging,
  API-key auth with recruiter/admin roles, fixed-window rate limiting, CORS.
- SQLAlchemy persistence (Postgres/SQLite) with Alembic migrations, legacy
  JSON import, email-hash candidate dedupe, hash-only audit log, retention
  purge, hard-delete endpoint, result cache, and estimated-token accounting.
- Async batch screening: in-process background tasks or Redis/RQ workers,
  ranked results, transient resume payloads purged per item.
- Production Streamlit workspace: job presets, Analyze / Batch Ranking /
  History tabs, score breakdowns, downloads; API mode via `API_URL`.
- CLI `--api-url`/`--api-key` mode, ranked summary output, exit codes.
- Deployment: multi-stage non-root API Dockerfile, hardened web Dockerfile,
  `docker-compose.yml` (postgres + redis + migrate + api + worker + web).
- Quality gates: 51 tests (core, API contract, CLI, Streamlit AppTest smoke,
  golden-resume evals), 85% coverage floor, whole-package mypy, enforced
  pip-audit in CI (documented ignores for no-fix advisories; `constraints.txt`
  pins transitive fixes), pre-commit hooks.
- Bearer JWT auth (HS256 via `JWT_SECRET`, `role` claim) alongside API keys;
  whole-package mypy typing; DB backup/restore scripts (`scripts/`).

### Fixed

- Fallback education regex matched substrings like `Ben`/`Kubernetes`
  (missing word boundaries).
- Docker images could embed `.env` (added `.dockerignore`).

## [0.1.0] - Capstone baseline

- LangChain + Groq structured resume parsing and semantic scoring
  (50/30/20), Streamlit UI, CLI screening, JSON persistence, Docker, CI.
