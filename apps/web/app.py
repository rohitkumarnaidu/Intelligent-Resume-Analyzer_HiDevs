"""Production Streamlit workspace for the Intelligent Resume Analyzer.

One shared core library powers three tabs:
- Analyze: single resume (upload or paste) with full score breakdown.
- Batch Ranking: many resumes scored and ranked against the sidebar job.
- History: previously saved analyses from analysis_results.json.
"""

import csv
import io
import json
import os
import time
from dataclasses import fields

import httpx
import streamlit as st

from resume_analyzer.exceptions import ResumeAnalyzerError
from resume_analyzer.matcher import match_candidate
from resume_analyzer.models import Candidate, JobRequirement
from resume_analyzer.parser import extract_text_from_bytes, parse_resume
from resume_analyzer.reporter import generate_analysis_report
from resume_analyzer.storage import load_results, save_results

API_URL = os.getenv("API_URL", "").rstrip("/")
API_KEY = os.getenv("API_KEY", "")

JOB_PRESETS = {
    "AI & Backend Engineer": (
        "AI & Backend Engineer",
        "Python, FastAPI, LangChain, Docker, Kubernetes",
        3.0,
        "B.Tech",
    ),
    "ML / AI Engineer": (
        "ML Engineer",
        "Python, PyTorch, Machine Learning, Deep Learning, Docker",
        3.0,
        "M.Tech",
    ),
    "Frontend Developer": (
        "Frontend Developer",
        "JavaScript, TypeScript, React, HTML, CSS",
        2.0,
        "B.Tech",
    ),
    "Data Analyst": (
        "Data Analyst",
        "Python, SQL, Pandas, Excel, Power BI",
        2.0,
        "B.Tech",
    ),
    "Custom": None,
}

RECOMMENDATION_CLASSES = {
    "STRONGLY RECOMMEND": "rec-strong",
    "RECOMMEND": "rec-recommend",
    "MAYBE": "rec-maybe",
    "NOT RECOMMENDED": "rec-not",
}


def _init_session_state() -> None:
    defaults = JOB_PRESETS["AI & Backend Engineer"]
    initial = {
        "preset": "AI & Backend Engineer",
        "job_title": defaults[0],
        "skills_input": defaults[1],
        "min_exp": defaults[2],
        "req_edu": defaults[3],
        "use_llm": True,
        "input_method": "Upload file",
    }
    for key, value in initial.items():
        st.session_state.setdefault(key, value)


def _apply_preset() -> None:
    preset = JOB_PRESETS.get(st.session_state["preset"])
    if preset is None:
        return
    title, skills, min_exp, education = preset
    st.session_state["job_title"] = title
    st.session_state["skills_input"] = skills
    st.session_state["min_exp"] = min_exp
    st.session_state["req_edu"] = education


def _current_job() -> JobRequirement:
    return JobRequirement(
        title=st.session_state["job_title"].strip(),
        required_skills=[
            s.strip() for s in st.session_state["skills_input"].split(",") if s.strip()
        ],
        min_experience=float(st.session_state["min_exp"]),
        required_education=st.session_state["req_edu"].strip(),
    )


def _validate_job(job: JobRequirement) -> list:
    problems = []
    if not job.title:
        problems.append("Role title is required (sidebar).")
    if not job.required_skills:
        problems.append("At least one required skill is required (sidebar).")
    return problems


def _analyze_text(raw_text: str, job: JobRequirement, use_llm: bool) -> dict:
    candidate = parse_resume(raw_text, use_llm=use_llm)
    match_result = match_candidate(candidate, job, use_llm=use_llm)
    return {
        "candidate": candidate.to_dict(),
        "match": match_result,
        "report": generate_analysis_report(candidate, match_result),
    }


def _candidate_from_dict(data: dict) -> Candidate:
    allowed = {field.name for field in fields(Candidate)}
    return Candidate(**{key: value for key, value in data.items() if key in allowed})


def _record_from_saved(saved: dict) -> dict:
    candidate = _candidate_from_dict(saved.get("candidate", {}))
    match_result = saved.get("match", {})
    return {
        "candidate": candidate.to_dict(),
        "match": match_result,
        "report": generate_analysis_report(candidate, match_result),
        "source_file": saved.get("source_file", ""),
    }


def _api_headers() -> dict:
    return {"X-API-Key": API_KEY} if API_KEY else {}


def _job_form_data(job: JobRequirement, use_llm: bool) -> dict:
    return {
        "title": job.title,
        "skills": ",".join(job.required_skills),
        "min_experience": str(job.min_experience),
        "required_education": job.required_education,
        "use_llm": str(use_llm).lower(),
    }


def _record_from_api_payload(payload: dict, source_file: str = "") -> dict:
    candidate = dict(payload.get("candidate") or {})
    match_result = {
        "job_title": payload.get("job_title", ""),
        "total_score": payload.get("total_score", 0),
        "recommendation": payload.get("recommendation", ""),
        "breakdown": payload.get("breakdown") or {},
        "matched_skills": payload.get("matched_skills") or [],
        "missing_skills": payload.get("missing_skills") or [],
        "reasoning": payload.get("reasoning", ""),
        "source": payload.get("source", ""),
        "model": payload.get("model", ""),
        "prompt_version": payload.get("prompt_version", ""),
        "estimated_tokens": payload.get("estimated_tokens", 0),
    }
    return {
        "candidate": candidate,
        "match": match_result,
        "report": generate_analysis_report(_candidate_from_dict(candidate), match_result),
        "source_file": source_file,
    }


def _api_analyze(uploaded_file, pasted_text: str, job: JobRequirement, use_llm: bool) -> dict:
    if uploaded_file is not None:
        response = httpx.post(
            f"{API_URL}/analyze",
            files={"file": (uploaded_file.name, uploaded_file.getvalue())},
            data=_job_form_data(job, use_llm),
            headers=_api_headers(),
            timeout=180,
        )
        source_file = uploaded_file.name
    else:
        response = httpx.post(
            f"{API_URL}/analyze",
            data={**_job_form_data(job, use_llm), "text": pasted_text},
            headers=_api_headers(),
            timeout=180,
        )
        source_file = "pasted text"
    response.raise_for_status()
    return _record_from_api_payload(response.json(), source_file)


def _save_records(payloads: list) -> None:
    try:
        save_results(payloads)
    except ResumeAnalyzerError as exc:
        st.warning(f"Result computed but could not be saved: {exc}")


def _render_result(record: dict, key_prefix: str) -> None:
    candidate = record["candidate"]
    match_result = record["match"]
    breakdown = match_result.get("breakdown", {})
    score = match_result.get("total_score", 0)
    recommendation = match_result.get("recommendation", "")
    source = match_result.get("source", "llm")

    col_score, col_rec, col_engine = st.columns(3)
    col_score.metric("Overall Score", f"{score} / 100")
    col_rec.metric("Recommendation", recommendation or "-")
    col_engine.metric(
        "Scoring Engine",
        "LLM" if source == "llm" else "Fallback",
        help=(
            f"Model: {match_result.get('model') or 'n/a'} · "
            f"Prompt: {match_result.get('prompt_version') or 'n/a'} · "
            f"Extraction: {candidate.get('extraction_source', 'n/a')}"
        ),
    )

    badge_class = RECOMMENDATION_CLASSES.get(recommendation, "rec-maybe")
    st.markdown(
        f'<span class="rec-badge {badge_class}">{recommendation}</span>',
        unsafe_allow_html=True,
    )
    if source == "fallback":
        st.warning("Deterministic fallback was used (LLM unavailable or disabled).")
    if match_result.get("reasoning"):
        st.info(f"AI Evaluation: {match_result['reasoning']}")

    st.subheader(candidate.get("name") or "Unknown Candidate")
    info_cols = st.columns(3)
    info_cols[0].caption(f"Email: {candidate.get('email') or '-'}")
    info_cols[1].caption(f"Experience: {candidate.get('experience', 0)} years")
    info_cols[2].caption(f"Education: {candidate.get('education') or '-'}")
    if candidate.get("skills"):
        st.pills("Extracted skills", candidate["skills"], disabled=True, key=f"{key_prefix}-pills")

    st.markdown("**Score breakdown**")
    st.progress(
        min(breakdown.get("skill_score", 0) / 50, 1.0),
        text=f"Skills match: {breakdown.get('skill_score', 0)} / 50",
    )
    st.progress(
        min(breakdown.get("experience_score", 0) / 30, 1.0),
        text=f"Experience match: {breakdown.get('experience_score', 0)} / 30",
    )
    st.progress(
        min(breakdown.get("education_score", 0) / 20, 1.0),
        text=f"Education match: {breakdown.get('education_score', 0)} / 20",
    )

    matched = match_result.get("matched_skills") or []
    missing = match_result.get("missing_skills") or []
    col_m, col_x = st.columns(2)
    col_m.success("Matched skills\n" + ("\n".join(f"- {s}" for s in matched) or "- None"))
    col_x.warning("Missing skills\n" + ("\n".join(f"- {s}" for s in missing) or "- None"))

    safe_name = (candidate.get("name") or "candidate").replace(" ", "_")
    dl_report, dl_json = st.columns(2)
    dl_report.download_button(
        "Download report (.txt)",
        data=record.get("report", ""),
        file_name=f"{safe_name}_report.txt",
        mime="text/plain",
        width="stretch",
        key=f"{key_prefix}-dl-report",
    )
    dl_json.download_button(
        "Download result (.json)",
        data=json.dumps(
            {"candidate": candidate, "match": match_result}, indent=2, default=str
        ),
        file_name=f"{safe_name}_result.json",
        mime="application/json",
        width="stretch",
        key=f"{key_prefix}-dl-json",
    )

    with st.expander("Formatted Analysis Report", expanded=True):
        st.code(record.get("report", ""))
    with st.expander("JSON Output"):
        st.json({"candidate": candidate, "match": match_result})


def _render_analyze_tab() -> None:
    st.radio(
        "Input method",
        ["Upload file", "Paste text"],
        horizontal=True,
        key="input_method",
    )
    uploaded_file = None
    pasted_text = ""
    if st.session_state["input_method"] == "Upload file":
        uploaded_file = st.file_uploader(
            "Resume file (.pdf, .docx, .txt)",
            type=["pdf", "docx", "txt"],
            key="single_file",
        )
    else:
        pasted_text = st.text_area(
            "Paste resume text",
            height=280,
            placeholder="Paste the full resume text here...",
            key="resume_text_paste",
        )

    if st.button("Analyze Resume", type="primary", width="stretch", key="analyze_single"):
        job = _current_job()
        problems = _validate_job(job)
        if uploaded_file is None and not pasted_text.strip():
            problems.append("Upload a resume file or paste resume text first.")
        if problems:
            for problem in problems:
                st.error(problem)
            st.stop()

        try:
            with st.spinner("Parsing resume and scoring candidate fit..."):
                if API_URL:
                    record = _api_analyze(
                        uploaded_file, pasted_text, job, st.session_state["use_llm"]
                    )
                    source_file = record.get("source_file", "api")
                else:
                    if uploaded_file is not None:
                        raw_text = extract_text_from_bytes(
                            uploaded_file.getvalue(), uploaded_file.name
                        )
                        source_file = uploaded_file.name
                    else:
                        raw_text = pasted_text
                        source_file = "pasted text"
                    record = _analyze_text(raw_text, job, st.session_state["use_llm"])
        except (ResumeAnalyzerError, httpx.HTTPError) as exc:
            code = getattr(exc, "code", "api_error")
            st.error(f"Analysis failed ({code}): {exc}")
            st.stop()

        record["source_file"] = source_file
        st.session_state["last_record"] = record
        if API_URL:
            st.success("Analysis complete. Saved via API.")
        else:
            _save_records([{"source_file": source_file, **record}])
            st.success("Analysis complete. Saved to history.")

    if record := st.session_state.get("last_record"):
        st.divider()
        _render_result(record, key_prefix="single")


def _batch_rows(records: list) -> list:
    rows = []
    for rank, record in enumerate(records, start=1):
        candidate = record["candidate"]
        match_result = record["match"]
        rows.append(
            {
                "Rank": rank,
                "Candidate": candidate.get("name"),
                "Email": candidate.get("email"),
                "Score": match_result.get("total_score"),
                "Recommendation": match_result.get("recommendation"),
                "Matched": ", ".join(match_result.get("matched_skills") or []),
                "Missing": ", ".join(match_result.get("missing_skills") or []),
                "Engine": match_result.get("source"),
                "File": record.get("source_file", ""),
            }
        )
    return rows


def _render_ranked_records(records: list, failures: list, select_key: str, key_prefix: str) -> None:
    rows = _batch_rows(records)
    st.dataframe(rows, width="stretch", hide_index=True)

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    st.download_button(
        "Download ranking (.csv)",
        data=buffer.getvalue(),
        file_name="ranking.csv",
        mime="text/csv",
        width="stretch",
        key=f"{key_prefix}-dl-csv",
    )

    if failures:
        with st.expander(f"Failed files ({len(failures)})"):
            for failure in failures:
                st.write(f"- {failure}")

    labels = {
        f"{row['Rank']}. {row['Candidate']} - {row['Score']}/100": record
        for row, record in zip(rows, records)
    }
    chosen_label = st.selectbox("View candidate detail", list(labels), key=select_key)
    st.divider()
    _render_result(labels[chosen_label], key_prefix=key_prefix)


def _render_batch_tab_api() -> None:
    st.caption("API mode: this batch runs asynchronously on the backend.")
    uploaded_files = st.file_uploader(
        "Resume files (.pdf, .docx, .txt)",
        type=["pdf", "docx", "txt"],
        accept_multiple_files=True,
        key="batch_files_api",
    )
    if st.button("Analyze Batch via API", type="primary", width="stretch", key="analyze_batch_api"):
        job = _current_job()
        problems = _validate_job(job)
        if not uploaded_files:
            problems.append("Upload at least one resume file first.")
        if problems:
            for problem in problems:
                st.error(problem)
            st.stop()
        try:
            with st.spinner("Submitting batch to API..."):
                response = httpx.post(
                    f"{API_URL}/batch",
                    files=[("files", (f.name, f.getvalue())) for f in uploaded_files],
                    data=_job_form_data(job, st.session_state["use_llm"]),
                    headers=_api_headers(),
                    timeout=180,
                )
                response.raise_for_status()
                batch_id = response.json()["id"]
            status_text = st.empty()
            detail = None
            for _attempt in range(120):
                resp = httpx.get(
                    f"{API_URL}/batch/{batch_id}", headers=_api_headers(), timeout=30
                )
                resp.raise_for_status()
                detail = resp.json()
                if detail["status"] in ("completed", "partial", "failed"):
                    break
                status_text.text(f"Batch {detail['status']}... waiting for workers.")
                time.sleep(1)
            status_text.empty()
        except httpx.HTTPError as exc:
            st.error(f"Batch API request failed: {exc}")
            st.stop()

        if detail is None or detail["status"] not in ("completed", "partial", "failed"):
            st.warning("Batch is still running on the server; fetch it again shortly.")
            return
        file_by_analysis = {
            item.get("analysis_id"): item.get("filename", "")
            for item in detail.get("items") or []
        }
        records = [
            _record_from_api_payload(result, file_by_analysis.get(result.get("id"), ""))
            for result in detail.get("results") or []
        ]
        failures = [
            f"{item.get('filename')}: {item.get('error')}"
            for item in detail.get("items") or []
            if item.get("status") == "failed"
        ]
        st.session_state["batch_records_api"] = records
        st.session_state["batch_failures_api"] = failures
        st.success(
            f"Batch {detail['status']}: {len(records)} analyzed, {len(failures)} failed."
        )

    records = st.session_state.get("batch_records_api") or []
    if not records:
        st.info("No API batch results yet. Upload resumes above to rank them.")
        return
    _render_ranked_records(
        records,
        st.session_state.get("batch_failures_api") or [],
        "batch_pick_api",
        "batchapi",
    )


def _render_history_tab_api() -> None:
    try:
        response = httpx.get(
            f"{API_URL}/analyses",
            params={"page": 1, "page_size": 100, "sort": "score"},
            headers=_api_headers(),
            timeout=30,
        )
        response.raise_for_status()
        items = response.json().get("items") or []
    except httpx.HTTPError as exc:
        st.error(f"History API request failed: {exc}")
        return

    if not items:
        st.info("No analyses on the server yet. Analyze a resume and it will appear here.")
        return

    records = [_record_from_api_payload(item) for item in items]
    rows = [
        {
            "Candidate": record["candidate"].get("name"),
            "Email": record["candidate"].get("email"),
            "Job": record["match"].get("job_title"),
            "Score": record["match"].get("total_score"),
            "Recommendation": record["match"].get("recommendation"),
            "Engine": record["match"].get("source"),
            "File": record.get("source_file", ""),
        }
        for record in records
    ]
    st.dataframe(rows, width="stretch", hide_index=True)
    labels = {
        f"{row['Candidate']} - {row['Score']}/100 ({row['Job']})": record
        for row, record in zip(rows, records)
    }
    chosen_label = st.selectbox("View saved analysis", list(labels), key="history_pick_api")
    st.divider()
    _render_result(labels[chosen_label], key_prefix="historyapi")


def _render_batch_tab() -> None:
    if API_URL:
        _render_batch_tab_api()
        return
    st.caption("Uses the job configured in the sidebar. Results are ranked by total score.")
    uploaded_files = st.file_uploader(
        "Resume files (.pdf, .docx, .txt)",
        type=["pdf", "docx", "txt"],
        accept_multiple_files=True,
        key="batch_files",
    )

    if st.button("Analyze Batch", type="primary", width="stretch", key="analyze_batch"):
        job = _current_job()
        problems = _validate_job(job)
        if not uploaded_files:
            problems.append("Upload at least one resume file first.")
        if problems:
            for problem in problems:
                st.error(problem)
            st.stop()

        records, failures = [], []
        progress = st.progress(0.0)
        status = st.empty()
        for index, uploaded in enumerate(uploaded_files, start=1):
            status.text(f"Analyzing {index}/{len(uploaded_files)}: {uploaded.name}")
            try:
                raw_text = extract_text_from_bytes(uploaded.getvalue(), uploaded.name)
                record = _analyze_text(raw_text, job, st.session_state["use_llm"])
                record["source_file"] = uploaded.name
                records.append(record)
            except ResumeAnalyzerError as exc:
                failures.append(f"{uploaded.name}: {exc}")
            progress.progress(index / len(uploaded_files))
        status.empty()

        ranked = sorted(
            records, key=lambda r: r["match"].get("total_score", 0), reverse=True
        )
        st.session_state["batch_records"] = ranked
        st.session_state["batch_failures"] = failures
        if ranked:
            _save_records(ranked)
            st.success(f"Batch complete: {len(ranked)} analyzed, {len(failures)} failed.")

    records = st.session_state.get("batch_records") or []
    if not records:
        st.info("No batch results yet. Upload resumes above to rank them.")
        return
    _render_ranked_records(
        records, st.session_state.get("batch_failures") or [], "batch_pick", "batch"
    )


def _render_history_tab() -> None:
    if API_URL:
        _render_history_tab_api()
        return
    try:
        payload = load_results()
    except ResumeAnalyzerError:
        payload = None

    saved = (payload or {}).get("results") or []
    if not saved:
        st.info("No saved analyses yet. Analyze a resume and it will appear here.")
        return

    st.caption(
        f"Generated: {(payload or {}).get('generated_at', 'n/a')} · "
        f"Analyses: {(payload or {}).get('total_candidates', len(saved))}"
    )
    rows = []
    for saved_record in saved:
        candidate = saved_record.get("candidate", {})
        match_result = saved_record.get("match", {})
        rows.append(
            {
                "Candidate": candidate.get("name"),
                "Email": candidate.get("email"),
                "Job": match_result.get("job_title"),
                "Score": match_result.get("total_score"),
                "Recommendation": match_result.get("recommendation"),
                "Engine": match_result.get("source"),
                "File": saved_record.get("source_file", ""),
            }
        )
    st.dataframe(rows, width="stretch", hide_index=True)
    st.download_button(
        "Download history (.json)",
        data=json.dumps(payload, indent=2, default=str),
        file_name="analysis_history.json",
        mime="application/json",
        key="history-dl",
    )

    records = [_record_from_saved(saved_record) for saved_record in saved]
    labels = {
        f"{row['Candidate']} - {row['Score']}/100 ({row['Job']})": record
        for row, record in zip(rows, records)
    }
    chosen_label = st.selectbox("View saved analysis", list(labels), key="history_pick")
    st.divider()
    _render_result(labels[chosen_label], key_prefix="history")


def main() -> None:
    st.set_page_config(page_title="Intelligent Resume Analyzer", layout="wide")
    st.markdown(
        """
        <style>
        .rec-badge { display:inline-block; padding:0.35rem 0.9rem; border-radius:999px;
                     font-weight:700; font-size:0.95rem; margin:0.4rem 0 0.8rem 0; }
        .rec-strong { background:#dcfce7; color:#166534; }
        .rec-recommend { background:#dbeafe; color:#1e40af; }
        .rec-maybe { background:#fef9c3; color:#854d0e; }
        .rec-not { background:#fee2e2; color:#991b1b; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.title("Intelligent Resume Analyzer")
    st.caption(
        "GenAI-powered candidate parsing, semantic skill matching, and ranked hiring reports"
    )

    _init_session_state()
    with st.sidebar:
        st.header("Job Requirements")
        st.selectbox(
            "Job preset",
            list(JOB_PRESETS),
            key="preset",
            on_change=_apply_preset,
            help="Pick a preset to fill the fields, or choose Custom and edit freely.",
        )
        st.text_input("Role title", key="job_title")
        st.text_area(
            "Required skills (comma-separated)",
            key="skills_input",
            height=90,
        )
        st.number_input(
            "Minimum experience (years)",
            min_value=0.0,
            step=0.5,
            key="min_exp",
        )
        st.text_input("Required education", key="req_edu")
        st.divider()
        st.checkbox(
            "Use LLM engine",
            key="use_llm",
            help="Uncheck to force the deterministic offline engine (no API key needed).",
        )
        st.caption(f"Backend: {'API ' + API_URL if API_URL else 'local core'}")
        st.caption("Scoring: Skills 50 · Experience 30 · Education 20")
        st.caption(
            "Scores are decision support for a human reviewer, "
            "not an automated accept/reject decision."
        )

    tab_analyze, tab_batch, tab_history = st.tabs(
        ["Analyze", "Batch Ranking", "History"]
    )
    with tab_analyze:
        _render_analyze_tab()
    with tab_batch:
        _render_batch_tab()
    with tab_history:
        _render_history_tab()

    st.divider()
    st.caption(
        "Intelligent Resume Analyzer · HiDevs GenAI Capstone · Verify scores before deciding."
    )


main()
