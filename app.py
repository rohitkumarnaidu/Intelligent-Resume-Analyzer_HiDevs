"""Streamlit web interface for the Intelligent Resume Analyzer."""

import streamlit as st

from exceptions import ResumeAnalyzerError
from matcher import match_candidate
from models import JobRequirement
from parser import extract_text_from_bytes, parse_resume
from reporter import generate_analysis_report
from storage import save_results

st.set_page_config(page_title="Intelligent Resume Analyzer", layout="centered")
st.title("Intelligent Resume Analyzer")
st.caption("Automated Candidate Parsing, Skill Matching & Hiring Report Generator")

with st.sidebar:
    st.header("Job Requirements")
    job_title = st.text_input("Role Title", value="AI & Backend Engineer")
    skills_input = st.text_input(
        "Required Skills (comma-separated)",
        value="Python, FastAPI, LangChain, Docker, Kubernetes",
    )
    min_exp = st.number_input("Minimum Experience (Years)", min_value=0.0, value=3.0, step=0.5)
    req_edu = st.text_input("Required Education", value="B.Tech")

uploaded_file = st.file_uploader("Upload Resume (.pdf, .docx, .txt)", type=["pdf", "docx", "txt"])
resume_text = st.text_area(
    "Or Paste Resume Text",
    height=200,
    placeholder="Paste candidate resume text here...",
)

if st.button("Analyze Resume", type="primary"):
    try:
        if uploaded_file is not None:
            raw_text = extract_text_from_bytes(uploaded_file.getvalue(), uploaded_file.name)
        else:
            raw_text = resume_text

        candidate = parse_resume(raw_text)
        required_skills = [s.strip() for s in skills_input.split(",") if s.strip()]
        job = JobRequirement(
            title=job_title,
            required_skills=required_skills,
            min_experience=min_exp,
            required_education=req_edu,
        )
        match_result = match_candidate(candidate, job)
        report = generate_analysis_report(candidate, match_result)
        save_results([{"candidate": candidate.to_dict(), "match": match_result}])

        st.subheader(f"Score: {match_result['total_score']} / 100 — {match_result['recommendation']}")
        col1, col2 = st.columns(2)
        col1.success(f"Matched Skills: {', '.join(match_result['matched_skills']) or 'None'}")
        col2.warning(f"Missing Skills: {', '.join(match_result['missing_skills']) or 'None'}")

        with st.expander("Formatted Analysis Report", expanded=True):
            st.code(report)

        with st.expander("JSON Output"):
            st.json({"candidate": candidate.to_dict(), "match": match_result})

    except ResumeAnalyzerError as exc:
        st.error(f"Analysis Error: {exc}")
