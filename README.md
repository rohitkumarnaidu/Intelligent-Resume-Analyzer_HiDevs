# Intelligent Resume Analyzer

An automated, **PEP 8–compliant Python candidate screening system** built for the **HiDevs GenAI Internship Capstone Project**.

It parses resumes (`.pdf`, `.docx`, `.txt`), evaluates candidates a# Intelligent Resume Analyzer

An automated, **PEP 8–compliant GenAI candidate screening system** built for the **HiDevs GenAI Internship Capstone Project**.

It parses resumes (`.pdf`, `.docx`, `.txt`), uses **LangChain + Groq LLM (`llama-3.3-70b-versatile`)** with Pydantic structured outputs for semantic entity extraction and candidate-to-job evaluation, generates recruiter-ready hiring reports, and exports structured results in JSON format.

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

## 🏗️ How It Works (Architecture)

```text
              Resume (.pdf / .docx / .txt)
                          |
                          ▼
                    [ parser.py ]
                          |
                          ▼
               LangChain + Groq LLM
                 Pydantic Extraction
                          |
                          ▼
                    [ matcher.py ]
                          |
                          ▼
               Semantic Job Matching
                          |
                          ▼
                Calculates Score (0–100)
                          |
                ┌─────────┴─────────┐
                ▼                   ▼
          [ reporter.py ]     [ storage.py ]
                |                   |
                ▼                   ▼
        Human-Readable       Structured JSON
        Hiring Report        analysis_results.json
```

---

## 📁 Project Structure

| File | Responsibility |
|---|---|
| `models.py` | Candidate and JobRequirement dataclasses with JSON serialization. |
| `exceptions.py` | Custom exceptions (`FileLoadError`, `ParseError`) for edge-case handling. |
| `parser.py` | Multi-format text extraction and LangChain/Groq structured parsing. |
| `matcher.py` | GenAI semantic candidate scoring (0–100) and recommendation logic. |
| `reporter.py` | Generates formatted candidate evaluation reports. |
| `storage.py` | JSON save and load utilities. |
| `main.py` | CLI for single or batch resume screening. |
| `app.py` | Interactive Streamlit web application. |
| `test_analyzer.py` | Unit tests covering LLM extraction, semantic scoring, file formats, and JSON I/O. |
| `.env.example` | Environment variable template for `GROQ_API_KEY`. |
| `Dockerfile` | Docker container configuration. |
| `.github/workflows/ci.yml` | GitHub Actions CI pipeline using `flake8` and `pytest --cov`. |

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
python3 main.py sample_resume.txt --role "AI Engineer" --skills "Python,FastAPI,LangChain,Docker"
```

### 5. Launch the Streamlit Web Application

```bash
streamlit run app.py
```

### 6. Run Using Docker

```bash
docker build -t intelligent-resume-analyzer .
docker run -p 8501:8501 --env-file .env intelligent-resume-analyzer
```

### 7. Run Unit Tests

```bash
pytest --cov=. --cov-report=term-missing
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

- **GenAI & NLP:** LangChain, Groq (`llama-3.3-70b-versatile`), Pydantic
- **Backend & Web UI:** Python, Streamlit, PyPDF, python-docx
- **DevOps & Quality:** Docker, GitHub Actions CI/CD, pytest, flake8 (PEP 8)

---

## 👨‍💻 Author

**Rohith Kumar Naidu**

- **GitHub:** [@rohitkumarnaidu](https://github.com/rohitkumarnaidu)
- **Repository:** [Intelligent Resume Analyzer](https://github.com/rohitkumarnaidu/Intelligent-Resume-Analyzer_HiDevs)

---

*Developed as part of the HiDevs GenAI Internship Capstone Project.*against job requirements using a weighted matching engine, generates recruiter-ready hiring reports, and exports structured results in JSON format.

---

## 🎥 Demo Video

- **YouTube Demo :** [Watch Project Walkthrough](https://youtu.be/1ciqbZsi6dw)

---

## 🚀 What This Project Does

Recruiters spend hours manually reviewing unstructured resumes and comparing candidate skills against job descriptions.

**Intelligent Resume Analyzer** automates this workflow through the following components:

### 1. Multi-Format Resume Ingestion
- Supports `.pdf`, `.docx`, and `.txt` resume formats.
- Also accepts raw pasted resume text.

### 2. Structured Data Extraction (`Parser`)

Extracts the following candidate information:

- Candidate Name
- Email Address
- Technical Skills
- Years of Experience
- Educational Qualifications

### 3. Weighted Candidate Scoring (`Matcher`)

Evaluates candidates against job requirements using a **100-point scoring system**.

| Evaluation Criteria | Maximum Score | Description |
|---|---:|---|
| Skills Match | 50 points | Proportional score based on required and matched skills. Also identifies missing skills. |
| Experience Match | 30 points | Awards full points when the candidate meets or exceeds the required experience, with proportional partial credit otherwise. |
| Education Match | 20 points | Evaluates whether the candidate meets the required degree or qualification criteria. |
| **Total** | **100 points** | **Overall candidate evaluation score.** |

### 4. Hiring Recommendations (`Reporter`)

Based on the candidate's overall score, the system generates one of four hiring recommendations:

| Score Range | Recommendation |
|---|---|
| 80–100 | **STRONGLY RECOMMEND** |
| 60–79 | **RECOMMEND** |
| 40–59 | **MAYBE** |
| Below 40 | **NOT RECOMMENDED** |

### 5. JSON Persistence (`Storage`)

- Saves screening results in `analysis_results.json`.
- Supports loading previously saved results.
- Includes UTC timestamps for recorded analysis results.

---

## 🏗️ How It Works (Architecture)

The system follows a modular architecture that separates resume parsing, candidate matching, report generation, and result storage.

```text
              Resume (.pdf / .docx / .txt)
                          |
                          ▼
                    [ parser.py ]
                          |
                          ▼
             Extracts Name, Email, Skills,
               Experience, and Education
                          |
                          ▼
                    [ matcher.py ]
                          |
                          ▼
            Compares Candidate Against
              Job Requirements
                          |
                          ▼
                Calculates Score (0–100)
                          |
                ┌─────────┴─────────┐
                ▼                   ▼
          [ reporter.py ]     [ storage.py ]
                |                   |
                ▼                   ▼
        Human-Readable       Structured JSON
        Hiring Report        analysis_results.json
```

---

## 📁 Project Structure

| File | Responsibility |
|---|---|
| `models.py` | Candidate and JobRequirement dataclasses with JSON serialization. |
| `exceptions.py` | Custom exceptions (`FileLoadError`, `ParseError`) for edge-case handling. |
| `parser.py` | Multi-format text extraction (`.pdf`, `.docx`, `.txt`) and regex/keyword-based parsing. |
| `matcher.py` | Weighted candidate scoring (0–100) and recommendation-tier logic. |
| `reporter.py` | Generates formatted, human-readable candidate evaluation reports. |
| `storage.py` | JSON save and load utilities. |
| `main.py` | Command-line interface (CLI) for single or batch resume screening. |
| `app.py` | Interactive Streamlit web application. |
| `test_analyzer.py` | Unit tests covering valid resumes, missing files, empty inputs, and JSON I/O. |

---

## ⚙️ Setup & Installation

### Prerequisites

- Python 3.9 or later
- pip package manager
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/rohitkumarnaidu/Intelligent-Resume-Analyzer_HiDevs.git
```

### 2. Navigate to the Project Directory

```bash
cd Intelligent-Resume-Analyzer_HiDevs
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

---

## ▶️ Usage

### Run CLI Resume Screening

Analyze an individual resume using the command-line interface:

```bash
python3 main.py sample_resume.txt
```

### Launch the Streamlit Web Application

Start the interactive web interface:

```bash
streamlit run app.py
```

### Run Unit Tests

Execute the project's unit tests:

```bash
python3 -m unittest test_analyzer.py
```

---

## 📊 Sample Output

The following is an example of the generated candidate analysis report:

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

## 🧪 Testing

The project includes unit tests to verify important application functionalities, including:

- Valid resume parsing.
- Missing file handling.
- Empty input handling.
- JSON serialization and deserialization.
- Result storage and retrieval.

Run the complete test suite:

```bash
python3 -m unittest test_analyzer.py
```

---

## 🛠️ Technologies Used

- **Programming Language:** Python
- **Web Interface:** Streamlit
- **Document Processing:** PDF and DOCX parsing libraries
- **Data Handling:** JSON
- **Testing:** Python `unittest`
- **Code Quality:** PEP 8

---

## 👨‍💻 Author

**Rohith Kumar Naidu**

- **GitHub:** [@rohitkumarnaidu](https://github.com/rohitkumarnaidu)
- **Repository:** [Intelligent Resume Analyzer](https://github.com/rohitkumarnaidu/Intelligent-Resume-Analyzer_HiDevs)

---

*Developed as part of the HiDevs GenAI Internship Capstone Project.*