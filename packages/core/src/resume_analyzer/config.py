"""Central runtime settings, read and validated from environment variables."""

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

DEFAULT_MODEL = "openai/gpt-oss-120b"
FALLBACK_MODEL = "deterministic-fallback"
FALLBACK_PROMPT_VERSION = "fallback-v1"


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings for the analyzer and its clients."""

    groq_api_key: Optional[str]
    groq_model: str
    llm_timeout_seconds: float
    llm_max_retries: int
    api_port: int
    log_level: str
    database_url: str
    redis_url: str
    result_cache_enabled: bool
    api_env: str = "development"
    api_keys: Dict[str, str] = field(default_factory=dict)
    jwt_secret: str = ""
    cors_origins: List[str] = field(default_factory=list)
    rate_limit_per_minute: int = 120


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be a number, got {raw!r}.") from exc


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got {raw!r}.") from exc


def _parse_api_keys(raw: Optional[str]) -> Dict[str, str]:
    """Parse API_KEYS='key1:recruiter,key2:admin' into a key -> role mapping."""
    keys: Dict[str, str] = {}
    for entry in (raw or "").split(","):
        entry = entry.strip()
        if not entry:
            continue
        if ":" not in entry:
            raise ValueError(f"API_KEYS entries must look like 'key:role', got {entry!r}.")
        key, role = entry.split(":", 1)
        keys[key.strip()] = role.strip()
    return keys


def _parse_csv_list(raw: Optional[str]) -> List[str]:
    return [item.strip() for item in (raw or "").split(",") if item.strip()]


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def get_settings() -> Settings:
    """Build validated settings from the environment (raises ValueError on bad values)."""
    timeout = _env_float("LLM_TIMEOUT_SECONDS", 30.0)
    if timeout <= 0:
        raise ValueError("Environment variable LLM_TIMEOUT_SECONDS must be > 0.")
    retries = _env_int("LLM_MAX_RETRIES", 2)
    if retries < 0:
        raise ValueError("Environment variable LLM_MAX_RETRIES must be >= 0.")
    port = _env_int("API_PORT", 8000)
    if not 1 <= port <= 65535:
        raise ValueError("Environment variable API_PORT must be between 1 and 65535.")
    return Settings(
        groq_api_key=os.getenv("GROQ_API_KEY") or None,
        groq_model=os.getenv("GROQ_MODEL") or DEFAULT_MODEL,
        llm_timeout_seconds=timeout,
        llm_max_retries=retries,
        api_port=port,
        log_level=(os.getenv("LOG_LEVEL") or "INFO").upper(),
        database_url=os.getenv("DATABASE_URL") or "",
        redis_url=os.getenv("REDIS_URL") or "",
        result_cache_enabled=_env_bool("RESULT_CACHE_ENABLED", True),
        api_env=(os.getenv("API_ENV") or "development").strip().lower(),
        api_keys=_parse_api_keys(os.getenv("API_KEYS")),
        jwt_secret=os.getenv("JWT_SECRET") or "",
        cors_origins=_parse_csv_list(os.getenv("CORS_ORIGINS")),
        rate_limit_per_minute=_env_int("RATE_LIMIT_PER_MINUTE", 120),
    )


def model_label(llm: Any, settings: Optional[Settings] = None) -> str:
    """Human-readable model name for provenance on results."""
    if llm is None:
        return (settings or get_settings()).groq_model
    for attr in ("model_name", "model"):
        value = getattr(llm, attr, None)
        if isinstance(value, str) and value:
            return value
    return "custom-llm"
