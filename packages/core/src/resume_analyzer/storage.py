"""JSON file operations for saving and loading screening results."""

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List

from resume_analyzer.exceptions import FileLoadError


def save_results(
    results: List[Dict[str, Any]], filepath: str = "analysis_results.json"
) -> str:
    """Save candidate analysis results to a formatted JSON file."""
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_candidates": len(results),
        "results": results,
    }
    try:
        with open(filepath, "w", encoding="utf-8") as file:
            json.dump(payload, file, indent=2)
            file.write("\n")
    except OSError as exc:
        raise FileLoadError(f"Failed to save results to '{filepath}': {exc}") from exc

    return filepath


def load_results(filepath: str = "analysis_results.json") -> Dict[str, Any]:
    """Load previously saved candidate analysis results from a JSON file."""
    if not os.path.exists(filepath):
        raise FileLoadError(f"Results file not found: {filepath}")

    try:
        with open(filepath, "r", encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise FileLoadError(f"Failed to load JSON from '{filepath}': {exc}") from exc
