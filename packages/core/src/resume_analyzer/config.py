"""Central runtime settings, read and validated from environment variables."""

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover - dotenv ships with the core package
    pass

DEFAULT_MODEL = "openai/gpt-oss-120b"
FALLBACK_MODEL = "deterministic-fallback"
FALLBACK_PROMPT_VERSION = "fallback-v1"

# Placeholder keys shipped in .env.example; treated as "not configured" so a
# copy-pasted template never triggers a doomed authenticated request.
_PLACEHOLDER_API_KEYS = {"your_groq_api_key_here", "your-api-key-here", "changeme", "xxx"}

# Stable fallback-reason codes surfaced to clients (never raw exception text).
LLM_NOT_CONFIGURED = "llm_not_configured"
LLM_AUTHENTICATION_FAILED = "llm_authentication_failed"
LLM_RATE_LIMITED = "llm_rate_limited"
LLM_TIMEOUT = "llm_timeout"
LLM_UNAVAILABLE = "llm_unavailable"
LLM_REQUEST_FAILED = "llm_request_failed"

FALLBACK_REASON_MESSAGES = {
    LLM_NOT_CONFIGURED: (
        "AI-assisted analysis was requested, but the server has no valid Groq API key "
        "configured, so deterministic (fallback) scoring was used instead."
    ),
    LLM_AUTHENTICATION_FAILED: (
        "AI-assisted analysis was requested, but Groq rejected the server's API key "
        "(authentication failed), so deterministic (fallback) scoring was used instead. "
        "Check the GROQ_API_KEY value in the server .env."
    ),
    LLM_RATE_LIMITED: (
        "AI-assisted analysis was requested, but the Groq rate limit was reached, "
        "so deterministic (fallback) scoring was used instead. Please retry shortly."
    ),
    LLM_TIMEOUT: (
        "AI-assisted analysis was requested, but the LLM request timed out, "
        "so deterministic (fallback) scoring was used instead."
    ),
    LLM_UNAVAILABLE: (
        "AI-assisted analysis was requested, but the LLM service was unreachable, "
        "so deterministic (fallback) scoring was used instead."
    ),
    LLM_REQUEST_FAILED: (
        "AI-assisted analysis was requested, but the LLM request failed, "
        "so deterministic (fallback) scoring was used instead."
    ),
}


def normalize_api_key(raw: Optional[str]) -> Optional[str]:
    """Return the stripped key, or None when missing/placeholder."""
    if not raw:
        return None
    key = raw.strip()
    if not key or key.lower() in _PLACEHOLDER_API_KEYS or key.lower().startswith("your_"):
        return None
    return key


def fallback_reason_message(reason: str) -> str:
    """Client-safe explanation for a fallback-reason code (no secrets/stack traces)."""
    return FALLBACK_REASON_MESSAGES.get(reason, FALLBACK_REASON_MESSAGES[LLM_REQUEST_FAILED])


def classify_llm_error(exc: BaseException) -> str:
    """Map an LLM client exception to a stable fallback-reason code."""
    type_name = type(exc).__name__.lower()
    message = str(exc).lower()
    status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
    if isinstance(status, str) and status.isdigit():
        status = int(status)
    if (
        "authentication" in type_name
        or "unauthorized" in type_name
        or status in (401, 403)
        or "invalid api key" in message
        or "unauthorized" in message
        or "authentication" in message
    ):
        return LLM_AUTHENTICATION_FAILED
    if (
        "ratelimit" in type_name
        or "rate_limit" in type_name
        or status == 429
        or "429" in message
        or "rate limit" in message
        or "too many requests" in message
    ):
        return LLM_RATE_LIMITED
    if "timeout" in type_name or "timeout" in message or "timed out" in message:
        return LLM_TIMEOUT
    if (
        "api_key client option must be set" in message
        or "groq_api_key" in message
        or "no api key" in message
    ):
        return LLM_NOT_CONFIGURED
    if (
        "connection" in type_name
        or "connect" in message
        or "unavailable" in message
        or (isinstance(status, int) and status >= 500)
    ):
        return LLM_UNAVAILABLE
    return LLM_REQUEST_FAILED


def safe_error_message(exc: BaseException, settings: Optional["Settings"] = None) -> str:
    """Truncated exception text for server logs, with any configured key scrubbed."""
    message = str(exc)[:300]
    key = (settings or get_settings()).groq_api_key
    if key:
        message = message.replace(key, "***")
    return message


def llm_preflight_reason(settings: "Settings", llm_provided: bool = False) -> Optional[str]:
    """Fallback reason when no LLM call should even be attempted, else None."""
    if llm_provided or settings.groq_api_key:
        return None
    return LLM_NOT_CONFIGURED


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
    try:
        load_dotenv()
        if normalize_api_key(os.getenv("GROQ_API_KEY")) is None:
            # Reload with override so a long-running process picks up a real
            # key added to .env after startup: the placeholder loaded at
            # import time sits in os.environ, and load_dotenv(override=False)
            # would otherwise never replace it. A valid key supplied via the
            # real environment is untouched (this branch is skipped then).
            load_dotenv(override=True)
    except NameError:  # pragma: no cover
        pass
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
        groq_api_key=normalize_api_key(os.getenv("GROQ_API_KEY")),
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
