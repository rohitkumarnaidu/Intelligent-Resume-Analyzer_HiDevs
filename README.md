# Intelligent Resume Analyzer

A modular, PEP 8–compliant Python application that automates candidate resume screening by parsing unstructured resumes, scoring candidates against job requirements, generating formatted hiring reports, and storing structured results in JSON.

## Project Structure

- `models.py` — `Candidate` and `JobRequirement` data models
- `exceptions.py` — Custom exception classes for file and parsing errors
- `parser.py` — File loader and regex/keyword extraction engine
- `matcher.py` — Weighted candidate scoring (`0–100`) and recommendation tiers
- `reporter.py` — Human-readable screening report generator
- `storage.py` — JSON export and reload utilities
- `main.py` — Command-line interface for single or batch resume screening
- `app.py` — Interactive Streamlit web application
- `test_analyzer.py` — Unit tests for parsing, scoring, storage, and edge cases

## Setup & Usage

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt

2. **Run CLI analysis:**
    ```bash
    python3 main.py sample_resume.txt

3. **Run Streamlit web app:**
    ```bash
    streamlit run app.py

4. **Run unit tests:**
    ```bash
    python3 -m unittest test_analyzer.py && python3 main.py sample_resume.txt