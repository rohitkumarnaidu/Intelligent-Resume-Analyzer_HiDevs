"""CLI client tests: --api mode contract, ranking output, failure counts."""

import apps.cli.main as cli_main
from resume_analyzer.models import JobRequirement

PAYLOAD = {
    "id": "analysis-1",
    "candidate": {
        "id": "candidate-1",
        "name": "Priya Nair",
        "email": "priya@example.com",
        "skills": ["Python"],
        "experience": 3.0,
        "education": "B.Tech",
        "extraction_source": "llm",
        "model": "openai/gpt-oss-120b",
        "prompt_version": "parser-v2",
    },
    "job_title": "AI Engineer",
    "total_score": 90.0,
    "recommendation": "STRONGLY RECOMMEND",
    "breakdown": {"skill_score": 45.0, "experience_score": 25.0, "education_score": 20.0},
    "matched_skills": ["Python"],
    "missing_skills": [],
    "reasoning": "Strong match.",
    "source": "llm",
    "model": "openai/gpt-oss-120b",
    "prompt_version": "matcher-v2",
    "estimated_tokens": 120,
}


class FakeResponse:
    status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return PAYLOAD


class FakeClient:
    def __init__(self):
        self.calls = []

    def post(self, url, files=None, data=None, headers=None):
        self.calls.append({"url": url, "files": files, "data": data, "headers": headers})
        return FakeResponse()

    def close(self):
        return None


def test_analyze_via_api_contract(tmp_path):
    resume = tmp_path / "priya.txt"
    resume.write_text("Priya Nair\nPython developer\n", encoding="utf-8")
    job = JobRequirement("AI Engineer", ["Python"], 2.0, "B.Tech")
    client = FakeClient()

    candidate, match = cli_main.analyze_via_api(
        str(resume), job, use_llm=False, api_url="http://api.test/", api_key="k1", client=client
    )

    assert candidate.name == "Priya Nair"
    assert candidate.model == "openai/gpt-oss-120b"
    assert match["total_score"] == 90.0
    call = client.calls[0]
    assert call["url"] == "http://api.test/analyze"
    assert call["headers"] == {"X-API-Key": "k1"}
    assert call["data"]["title"] == "AI Engineer"
    assert call["data"]["use_llm"] == "false"
    assert call["files"]["file"][0] == "priya.txt"


def test_run_screening_ranking_and_failure_count(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli_main, "save_results", lambda results: "analysis_results.json")
    strong = tmp_path / "strong.txt"
    strong.write_text(
        "Strong Person\nstrong@example.com\nEngineer with 5 years of experience.\n"
        "Technical Skills: Python, Docker\nEducation: B.Tech\n",
        encoding="utf-8",
    )
    weak = tmp_path / "weak.txt"
    weak.write_text(
        "Weak Person\nweak@example.com\nEngineer with 0.5 years of experience.\n"
        "Technical Skills: Excel\nEducation: B.Tech\n",
        encoding="utf-8",
    )
    job = JobRequirement("AI Engineer", ["Python", "Docker"], 3.0, "B.Tech")

    failures = cli_main.run_screening(
        [str(weak), str(strong)], job, use_llm=False
    )
    out = capsys.readouterr().out
    assert failures == 0
    assert "Ranking (best first):" in out
    ranking = out[out.index("Ranking (best first):"):]
    assert ranking.index("Strong Person") < ranking.index("Weak Person")

    missing = cli_main.run_screening(["/nonexistent/resume.txt"], job, use_llm=False)
    assert missing == 1


def test_run_screening_via_api(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli_main, "save_results", lambda results: "analysis_results.json")
    resume = tmp_path / "priya.txt"
    resume.write_text("Priya Nair\n", encoding="utf-8")
    job = JobRequirement("AI Engineer", ["Python"], 2.0, "B.Tech")

    failures = cli_main.run_screening(
        [str(resume)],
        job,
        use_llm=False,
        api_url="http://api.test",
        api_key="k1",
        client=FakeClient(),
    )
    out = capsys.readouterr().out
    assert failures == 0
    assert "Priya Nair" in out
    assert "90.0/100" in out
