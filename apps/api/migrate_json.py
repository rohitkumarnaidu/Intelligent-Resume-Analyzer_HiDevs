"""CLI: migrate a legacy analysis_results.json file into the configured database.

Usage (repo root):
    DATABASE_URL=postgresql+psycopg://user:pass@host/db \
        python apps/api/migrate_json.py analysis_results.json
"""

import argparse
import json
import sys
from pathlib import Path

# Allow direct `python apps/api/migrate_json.py` from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from resume_analyzer.config import get_settings  # noqa: E402
from resume_analyzer.database import AnalyzerRepository, make_engine, session_factory  # noqa: E402
from resume_analyzer.migrate import migrate_json_payload  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate legacy JSON results into the database")
    parser.add_argument(
        "json_path", nargs="?", default="analysis_results.json", help="Legacy JSON file"
    )
    args = parser.parse_args()

    settings = get_settings()
    if not settings.database_url:
        raise SystemExit("DATABASE_URL is not set; refusing to migrate nowhere.")

    payload = json.loads(Path(args.json_path).read_text(encoding="utf-8"))
    session = session_factory(make_engine(settings.database_url))()
    try:
        counts = migrate_json_payload(payload, AnalyzerRepository(session))
    finally:
        session.close()
    print(f"Migration complete: {counts['analyses']} analyses, {counts['candidates']} candidates.")


if __name__ == "__main__":
    main()
