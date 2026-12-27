# Intelligent Resume Analyzer

An automated, **PEP 8–compliant GenAI candidate screening system** built for the **HiDevs GenAI Internship Capstone Project**.

It parses resumes (`.pdf`, `.docx`, `.txt`), uses **LangChain + Groq LLM (`openai/gpt-oss-120b`)** with Pydantic structured outputs for semantic entity extraction and candidate-to-job evaluation, generates recruiter-ready hiring reports, and exports structured results in JSON format.

---

## 🎥 Demo Video

- **YouTube Demo (< 3 minutes):** [Watch Project Walkthrough](https://youtu.be/1ciqbZsi6dw)

---

## 🚀 What This Project Does

Recruiters spend hours manually reviewing unstructured resumes and comparing candidate skills against job descriptions.

**Intelligent Resume Analyzer** automates this workflow through the following components:

### 1. Multi-Format Resume Ingestion

- Supports `.pdf`, `.docx`, and `.txt` resume formats.
- Accepts raw pasted resume text.

### 2. GenAI Structured Extraction (`parser.py`)

Uses **LangChain + ChatGroq** with Pydantic schemas (`ExtractedResumeSchema`) to extract:

- Candidate Name
- Email Address
- Technical Skills
- Years of Experience
- Educational Qualifications

Includes deterministic fallback when the LLM is unavailable.

### 3. Semantic Candidate Scoring (`matcher.py`)

Evaluates candidates against job requirements using a **100-point scoring system** and LLM-based semantic matching with `SemanticMatchSchema`.

| Evaluation Criteria | Maximum Score | Description |
|---|---:|---|
| Skills Match | 50 points | Semantic matching of required and candidate skills. |
| Experience Match | 30 points | Evaluates candidate experience against the required experience. |
| Education Match | 20 points | Evaluates whether the candidate meets the required educational qualifications. |
| **Total** | **100 points** | **Overall candidate evaluation score.** |

The 50/30/20 split is the default, not a constant: weights are editable in the
web Role Brief (Validate/Normalize to a 100 total; the API also accepts
`skill_weight` / `experience_weight` / `education_weight` form fields and
normalizes them server-side) and apply identically to Single review, Batch
ranking, the CLI (`--skill-weight` etc.), and the LLM prompt. A
required-skill gate caps the total when skill overlap is near zero —
0% match caps at 39 (`NOT RECOMMENDED`), <20% at 59, <50% at 79 — so
experience/education points alone cannot manufacture a positive
recommendation for a candidate matching none of the required skills.

### 4. Hiring Recommendations (`reporter.py`)

Generates recruiter-ready hiring reports with recommendation tiers:

| Score Range | Recommendation |
|---|---|
| 80–100 | **STRONGLY RECOMMEND** |
| 60–79 | **RECOMMEND** |
| 40–59 | **MAYBE** |
| Below 40 | **NOT RECOMMENDED** |

### 5. JSON Persistence (`storage.py`)

- Saves screening results in `analysis_results.json`.
- Supports loading previously saved results.
- Includes UTC timestamps.

---

## 🏗️ System Architecture

The application follows a modular architecture that separates resume ingestion, GenAI-powered extraction, semantic candidate matching, report generation, and result storage.

```mermaid
flowchart TD
    A["Resume Input<br/>PDF / DOCX / TXT / Pasted Text"] --> B["Resume Parser<br/>parser.py"]

    B --> C["Text Extraction<br/>PyPDF / python-docx"]

    C --> D["LangChain + ChatGroq<br/>openai/gpt-oss-120b"]

    D --> E["Pydantic Structured Output<br/>ExtractedResumeSchema"]

    E --> F["Candidate Data<br/>models.py"]

    G["Job Requirements<br/>Role / Skills / Experience / Education"] --> H["Semantic Matcher<br/>matcher.py"]

    F --> H

    H --> I["LangChain + Groq<br/>SemanticMatchSchema"]

    I --> J["Weighted Candidate Score<br/>Skills: 50 | Experience: 30 | Education: 20"]

    J --> K["Hiring Recommendation<br/>80–100: Strongly Recommend<br/>60–79: Recommend<br/>40–59: Maybe<br/>Below 40: Not Recommended"]

    K --> L["Report Generator<br/>reporter.py"]

    K --> M["JSON Storage<br/>storage.py"]

    L --> N["Recruiter-Ready Report"]

    M --> O["analysis_results.json"]

    P["Streamlit Web UI<br/>app.py"] --> B
    P --> G
    L --> P
    M --> P

    Q["CLI Interface<br/>main.py"] --> B
    Q --> G
    L --> Q
    M --> Q
```

### Development & CI/CD Architecture

```mermaid
flowchart LR
    A["Developer"] --> B["GitHub Repository"]
    B --> C["GitHub Actions CI"]

    C --> D["Flake8<br/>Code Quality"]
    C --> E["Pytest<br/>Unit Tests & Coverage"]

    D --> F["CI Results"]
    E --> F

    B --> G["Dockerfile"]
    G --> H["Docker Image"]
    H --> I["Containerized Application"]
```

---

## 📁 Project Structure

Monorepo layout: shared core package + thin app entry points.

| Path | Responsibility |
|---|---|
| `packages/core/src/resume_analyzer/models.py` | Candidate and JobRequirement dataclasses with JSON serialization. |
| `packages/core/src/resume_analyzer/config.py` | Env-driven validated settings (model, LLM timeout/retries, log level, API port), `.env` loading, placeholder-key detection, and LLM fallback-reason classification. |
| `packages/core/src/resume_analyzer/observability.py` | Correlation-ID propagation so CLI, web, and API logs can be traced per request. |
| `packages/core/src/resume_analyzer/database.py` | SQLAlchemy persistence: jobs, candidates (email-hash dedupe), analyses, audit log. Raw resume text is never stored. |
| `packages/core/src/resume_analyzer/migrate.py` | One-time import of legacy `analysis_results.json` payloads into the database. |
| `packages/core/src/resume_analyzer/exceptions.py` | Custom exceptions (`FileLoadError`, `ParseError`) for edge-case handling. |
| `packages/core/src/resume_analyzer/parser.py` | Multi-format text extraction and LangChain/Groq structured parsing, with deterministic fallback. |
| `packages/core/src/resume_analyzer/matcher.py` | GenAI semantic candidate scoring (0–100) with configurable weights and the near-zero-skill cap, plus recommendation logic and deterministic fallback. |
| `packages/core/src/resume_analyzer/reporter.py` | Generates formatted candidate evaluation reports. |
| `packages/core/src/resume_analyzer/storage.py` | JSON save and load utilities. |
| `packages/core/pyproject.toml` | Core package metadata and pinned runtime dependencies. |
| `packages/core/tests/test_analyzer.py` | Unit tests covering LLM extraction, semantic scoring, file formats, and JSON I/O. |
| `apps/cli/main.py` | CLI for single or batch resume screening. |
| `apps/web/app.py` | Production Streamlit workspace: Analyze, Batch Ranking, and History tabs with job presets and downloads. |
| `apps/api/server.py` | FastAPI backend (`/health`, `/ready`, `/jobs`, `/analyze`, `/analyses`, `/analyses/{id}` incl. DELETE, `/batch`) with typed JSON errors and correlation IDs. |
| `apps/api/schemas.py` | Pydantic request/response schemas for the API (UTC-offset timestamps, `score_weights`, `fallback_reason`). |
| `apps/api/alembic/` | Alembic migrations (`0001` initial schema, `0002` batches/cache, `0003` fallback reasons/weight snapshots) for the database. |
| `apps/api/batch_worker.py` | Batch processor shared by in-process background tasks and the RQ worker. |
| `constraints.txt` | Transitive dependency pins from pip-audit fix versions (enforced in CI/Docker). |
| `scripts/backup.sh` / `scripts/restore.sh` | Postgres backup/restore for the compose stack (30-day local retention). |
| `packages/core/tests/golden_cases.json` | Golden-resume eval cases run offline in CI to catch scoring regressions. |
| `apps/api/migrate_json.py` | CLI to migrate a legacy JSON results file into `DATABASE_URL`. |
| `apps/api/tests/test_api.py` | API contract tests (offline deterministic path). |
| `apps/web/Dockerfile` | Web app container (build from repo root: `docker build -f apps/web/Dockerfile .`). |
| `apps/web/requirements.txt` | Streamlit dependency for the web app. |
| `requirements.txt` | One-shot dev install: editable core package + web deps. |
| `pyproject.toml` | Repo-root tool config (pytest testpaths, coverage source). |
| `.env.example` | Environment variable template for `GROQ_API_KEY`. |
| `.github/workflows/ci.yml` | GitHub Actions CI pipeline using `flake8`, `pytest --cov`, and a Docker build check. |

---

## ⚙️ Setup & Usage

### 1. Clone the Repository

```bash
git clone https://github.com/rohitkumarnaidu/Intelligent-Resume-Analyzer_HiDevs.git
cd Intelligent-Resume-Analyzer_HiDevs
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Create your `.env` file using the example:

```bash
cp .env.example .env
```

Add your Groq API key to `.env`:

```env
GROQ_API_KEY=your_groq_api_key_here
```

### 4. Run CLI Resume Screening

```bash
python3 apps/cli/main.py sample_resume.txt --role "AI Engineer" --skills "Python,FastAPI,LangChain,Docker"
```

### 5. Launch the Web Application

```bash
# Start the API in one terminal
PYTHONPATH=packages/core/src uvicorn apps.api.server:app --port 8000
# Start the React frontend in another
cd apps/web && npm ci && npm run dev
```

Open `http://localhost:5173`. The Vite development server proxies API requests to `http://localhost:8000`.

### 6. Run the API Backend

```bash
uvicorn apps.api.server:app --port 8000
# Interactive OpenAPI docs at http://localhost:8000/docs
# Example: curl -F file=@sample_resume.txt -F title="AI Engineer" \
#   -F skills="Python,FastAPI" -F use_llm=false http://localhost:8000/analyze
```

Structured JSON logs carry a correlation ID (echoed as `X-Correlation-ID`);
every result is stamped with its engine, model, and prompt version.

**Fallback transparency:** when AI-assisted analysis is requested but the LLM
call cannot complete, results carry a stable `fallback_reason` code
(`llm_not_configured`, `llm_authentication_failed`, `llm_rate_limited`,
`llm_timeout`, `llm_unavailable`, `llm_request_failed`) — logged server-side
with the concrete error type/message (API key scrubbed) and shown to the
user as a dismissible banner in the web UI, never as a stack trace. The
placeholder key shipped in `.env.example` (`your_groq_api_key_here`) counts
as *not configured*: replace it with a real `GROQ_API_KEY` to enable LLM
analysis (`/ready` reports `llm_configured` accordingly). Timestamps are
serialized with an explicit UTC offset (`+00:00`); the web UI renders them
in IST (Asia/Kolkata). History entries can be removed individually
(`DELETE /analyses/{id}`, 204) or all at once (`DELETE /analyses` →
`{"deleted": n}`), in both database and in-memory modes.

Persistence is opt-in via `DATABASE_URL` (unset = in-memory, for dev/tests):

```bash
export DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/resume_analyzer
alembic -c apps/api/alembic.ini upgrade head   # create schema
python apps/api/migrate_json.py analysis_results.json   # optional legacy import
```

Candidates are deduplicated by email hash, raw resume text is never stored
(only its SHA-256 fingerprint), and `DELETE /candidates/{id}` hard-deletes a
candidate with all their analyses (audited, hash-only audit trail).

Batch screening is async: `POST /batch` (multiple files, 202) →
`GET /batch/{id}` (status, per-item outcomes, results ranked by score).
With `REDIS_URL` set, jobs run on an RQ worker
(`PYTHONPATH=. rq worker resume-analysis --url $REDIS_URL`); otherwise they
run as in-process background tasks. History is queryable via
`GET /analyses?q=&min_score=&job_id=&sort=score&page=` and exportable via
`GET /analyses/export` (CSV). Identical resume+job+model analyses are served
from the result cache (`RESULT_CACHE_ENABLED=false` disables), and every
analysis records an estimated-token count for cost tracking. Resume content
is delimited as untrusted data in LLM prompts, and a score with zero matched
required skills earns zero skill points (prompt-injection guard).

### 7. Run Using Docker

Full stack (Postgres + Redis + migrations + API + RQ worker + Streamlit web):

```bash
API_KEYS=dev-recruiter-key:recruiter,dev-admin-key:admin docker compose up --build
# API: http://localhost:8000/docs    Web: http://localhost:8501
```

With `API_ENV=production` the API refuses to start without `API_KEYS`
(or `JWT_SECRET`); roles are `recruiter` (screen/read) and `admin` (also
hard-deletes candidates), sent via the `X-API-Key` header — or as
externally-issued Bearer JWTs (`Authorization: Bearer <token>`, HS256 via
`JWT_SECRET`, `role` claim). The web container talks to the API through
`API_URL` (set `WEB_API_KEY` in compose to a recruiter key).

Backups (Postgres via compose, 30-day retention by default):

```bash
./scripts/backup.sh                  # writes backups/db-<timestamp>.sql.gz
./scripts/restore.sh backups/db-<timestamp>.sql.gz
```

Rollback: `alembic -c apps/api/alembic.ini downgrade <revision>` for schema,
and redeploy the previous image tag for code. Off-host copies of `backups/`
are the operator's responsibility (the script only prunes locally).

Run the full production-style stack:

```bash
docker compose up --build
```

Open `http://localhost:8501`. Configure `WEB_API_KEY` when API authentication is enabled.

### 8. Run Unit Tests

```bash
pytest --cov=packages/core/src --cov-report=term-missing
```

---

## 📊 Sample Output

```text
=======================================================
         INTELLIGENT RESUME ANALYSIS REPORT
=======================================================

Candidate Name : Rahul Sharma
Email          : rahul.sharma@example.com
Experience     : 3.5 years
Education      : B.Tech in Computer Science and
                 Engineering - NIT Trichy (2022)

-------------------------------------------------------

Target Role    : AI & Backend Engineer
Overall Score  : 90.0 / 100
Recommendation : STRONGLY RECOMMEND

-------------------------------------------------------

Matched Skills : Python, FastAPI, LangChain, Docker
Missing Skills : Kubernetes

=======================================================
```

---

## 🛠️ Technologies Used

- **GenAI & NLP:** LangChain, Groq (`openai/gpt-oss-120b`), Pydantic
- **Backend & Web UI:** Python, Streamlit, PyPDF, python-docx
- **DevOps & Quality:** Docker, GitHub Actions CI/CD, pytest, flake8 (PEP 8)

---

## 👨‍💻 Author

**Rohith Kumar Naidu**

- **GitHub:** [@rohitkumarnaidu](https://github.com/rohitkumarnaidu)
- **Repository:** [Intelligent Resume Analyzer](https://github.com/rohitkumarnaidu/Intelligent-Resume-Analyzer_HiDevs)

---

*Developed as part of the HiDevs GenAI Internship Capstone Project.*
