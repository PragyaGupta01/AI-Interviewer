import os
from pathlib import Path
from dataclasses import dataclass, field


def _load_env_file():
    """Load simple KEY=VALUE pairs from project-root .env without overriding process env."""
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value

_load_env_file()

# Groq is OpenAI-compatible: fill in its URL, key and model automatically.
if os.environ.get("LLM_PROVIDER", "").lower() == "groq":
    for _k, _v in (("LLM_BASE_URL", "https://api.groq.com/openai/v1"), ("LLM_MODEL", "openai/gpt-oss-120b"),
                   ("LLM_API_KEY", os.environ.get("GROQ_API_KEY", ""))):
        if not os.environ.get(_k):
            os.environ[_k] = _v


def _f(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass
class Settings:
    # --- upload / privacy ---
    max_upload_bytes: int = int(float(_f("MAX_UPLOAD_MB", "2")) * 1024 * 1024)
    max_text_chars: int = int(_f("MAX_TEXT_CHARS", "30000"))
    max_answer_chars: int = int(_f("MAX_ANSWER_CHARS", "4000"))
    session_ttl_seconds: int = int(_f("SESSION_TTL_MIN", "60")) * 60
    allowed_extensions: tuple = (".pdf", ".docx", ".txt")

    # --- interview ---
    question_count: int = int(_f("QUESTION_COUNT", "8"))
    max_questions_per_area: int = 3
    max_followups_per_area: int = 2
    # Thresholds on the 0-10 technical score. The APPLICATION decides next actions with these.
    low_score: float = 4.0
    high_score: float = 7.0
    distribution: dict = field(default_factory=lambda: {
        "fundamentals": 0.30,
        "dsa": 0.25,
        "project": 0.20,
        "job_specific": 0.15,
        "behavioral": 0.10,
    })

    # --- scoring ---
    tier_weights: dict = field(default_factory=lambda: {"must_have": 3.0, "preferred": 2.0, "nice_to_have": 1.0})
    status_points: dict = field(default_factory=lambda: {"strong": 1.0, "partial": 0.6, "unverified": 0.3, "missing": 0.0})
    rubric_weights: dict = field(default_factory=lambda: {
        "correctness": 0.30, "depth": 0.20, "reasoning": 0.15,
        "relevance": 0.10, "completeness": 0.15, "practical": 0.10,
    })
    # overall readiness = interview technical + resume fit + communication
    overall_weights: dict = field(default_factory=lambda: {"interview": 0.55, "resume_fit": 0.25, "communication": 0.20})

    # --- LLM (optional; the system fully works without it) ---
    llm_provider: str = _f("LLM_PROVIDER", "anthropic" if _f("ANTHROPIC_API_KEY", "") and not _f("OPENAI_API_KEY", "") else "openai")
    llm_api_key: str = _f("LLM_API_KEY", _f("OPENAI_API_KEY", _f("ANTHROPIC_API_KEY", "")))
    llm_model: str = _f("LLM_MODEL", _f("INTERVIEWER_SMALL_MODEL", "claude-3-5-haiku-latest" if _f("LLM_PROVIDER", "anthropic" if _f("ANTHROPIC_API_KEY", "") and not _f("OPENAI_API_KEY", "") else "openai") == "anthropic" else "gpt-4o-mini"))
    llm_base_url: str = _f("LLM_BASE_URL", "")
    # Legacy aliases retained for compatibility with existing deployments.
    anthropic_api_key: str = _f("ANTHROPIC_API_KEY", "")
    small_model: str = _f("INTERVIEWER_SMALL_MODEL", "claude-haiku-5-5")
    large_model: str = _f("INTERVIEWER_LARGE_MODEL", "claude-sonnet-5-5")
    llm_timeout_s: float = float(_f("LLM_TIMEOUT_S", "20"))
    max_llm_tokens: int = int(_f("MAX_LLM_TOKENS", "700"))
    dev_mode: bool = _f("DEV_MODE", "1") == "1"

    # --- API hardening ---
    rate_limit_per_minute: int = int(_f("RATE_LIMIT_PER_MIN", "120"))


settings = Settings()