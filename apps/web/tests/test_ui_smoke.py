"""Streamlit AppTest smoke: offline paste-and-analyze flow renders correctly."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
SAMPLE = (Path(__file__).resolve().parents[3] / "sample_resume.txt").read_text(
    encoding="utf-8"
)


def test_ui_offline_analyze_flow(monkeypatch):
    monkeypatch.delenv("API_URL", raising=False)
    at = AppTest.from_file(str(APP_PATH), default_timeout=120)
    at.run()
    assert len(at.exception) == 0

    at.radio[0].set_value("Paste text").run()
    text_box = [t for t in at.text_area if t.key == "resume_text_paste"][0]
    text_box.set_value(SAMPLE).run()

    llm_toggle = [c for c in at.checkbox if c.key == "use_llm"][0]
    llm_toggle.set_value(False).run()

    button = [b for b in at.button if b.key == "analyze_single"][0]
    button.click().run()

    assert len(at.exception) == 0
    metric_values = [m.value for m in at.metric]
    assert "90.0 / 100" in metric_values
    assert "Fallback" in metric_values
    assert any("Rahul Sharma" in s.value for s in at.subheader)
