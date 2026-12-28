"""Centralized configuration, secret resolution, and provider catalog.

Active UI Providers:
- `gemini`: Cloud Models - Google Gemini (free-tier eligible models only).
- `ollama`: Local Models - Ollama (strictly dynamically detected from running server; zero hardcoded models).

Internal Testing Provider (NEVER exposed in the user-facing UI):
- `mock`: Deterministic offline fixtures strictly for automated pytest regression tests.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Mapping, Optional

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Paths & Version Metadata
# ---------------------------------------------------------------------------
PROJECT_ROOT: Path = Path(__file__).resolve().parent
DATABASE_DIR: Path = PROJECT_ROOT / "database"
DATABASE_PATH: Path = DATABASE_DIR / "evaluations.db"
DATASETS_DIR: Path = PROJECT_ROOT / "datasets"
SAMPLE_JSON_PATH: Path = DATASETS_DIR / "sample_questions.json"
SAMPLE_CSV_PATH: Path = DATASETS_DIR / "sample_questions.csv"
REPORTS_DIR: Path = PROJECT_ROOT / "reports"

APP_NAME: str = "AI Evaluation Pipeline"
APP_VERSION: str = "2.2.0"
EVAL_METHOD_VERSION: str = "3.1.0"
DEFAULT_OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"

ENV_FILE: Path = PROJECT_ROOT / ".env"
if ENV_FILE.exists():
    load_dotenv(dotenv_path=ENV_FILE, override=False)


# ---------------------------------------------------------------------------
# Model Catalog (Gemini Free-Tier + Empty Dynamic Ollama + Internal Mock)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ModelSpec:
    provider: str
    model_id: str
    display_name: str
    is_mock: bool = False
    is_free_tier: bool = True
    notes: str = ""


FREE_TIER_MODELS: Dict[str, List[ModelSpec]] = {
    "gemini": [
        ModelSpec(
            provider="gemini",
            model_id="gemini-3.5-flash-lite",
            display_name="Gemini 3.5 Flash-Lite",
            is_mock=False,
            is_free_tier=True,
            notes="Verified default free-tier Flash-Lite model with higher RPM headroom.",
        ),
        ModelSpec(
            provider="gemini",
            model_id="gemini-2.5-flash",
            display_name="Gemini 2.5 Flash",
            is_mock=False,
            is_free_tier=True,
            notes="Verified free-tier eligible Flash model (available on Gemini API v1).",
        ),
        ModelSpec(
            provider="gemini",
            model_id="gemini-2.5-flash-lite",
            display_name="Gemini 2.5 Flash-Lite",
            is_mock=False,
            is_free_tier=True,
            notes="Verified lightweight free-tier Flash-Lite model (available on Gemini API v1).",
        ),
        ModelSpec(
            provider="gemini",
            model_id="gemini-3.1-flash-lite",
            display_name="Gemini 3.1 Flash-Lite",
            is_mock=False,
            is_free_tier=True,
            notes="Verified lightweight free-tier Flash-Lite model for fast batch evaluations.",
        ),
        ModelSpec(
            provider="gemini",
            model_id="gemini-3.5-flash",
            display_name="Gemini 3.5 Flash",
            is_mock=False,
            is_free_tier=True,
            notes="Verified free-tier eligible Flash model.",
        ),
        ModelSpec(
            provider="gemini",
            model_id="gemini-3.6-flash",
            display_name="Gemini 3.6 Flash",
            is_mock=False,
            is_free_tier=True,
            notes="Verified free-tier eligible Flash model for balanced speed and reasoning.",
        ),
        ModelSpec(
            provider="gemini",
            model_id="gemini-3.7-flash",
            display_name="Gemini 3.7 Flash",
            is_mock=False,
            is_free_tier=True,
            notes="Verified free-tier eligible Flash model.",
        ),
        ModelSpec(
            provider="gemini",
            model_id="gemini-3.8-flash",
            display_name="Gemini 3.8 Flash",
            is_mock=False,
            is_free_tier=True,
            notes="Verified free-tier eligible Flash model (keep sequential delay on to protect RPM).",
        ),
        ModelSpec(
            provider="gemini",
            model_id="gemini-4-hydrogen",
            display_name="Gemini 4 Hydrogen",
            is_mock=False,
            is_free_tier=True,
            notes="Verified free-tier eligible Gemini 4 efficiency model; confirm project quota in AI Studio.",
        ),
    ],
    # NEVER hardcode Ollama models. Always detect dynamically via GET /api/tags.
    "ollama": [],
    # Optional Groq free-tier developer models (verified Dec 2026; verify live via /openai/v1/models).
    "groq": [
        ModelSpec(
            provider="groq",
            model_id="openai/gpt-oss-120b",
            display_name="GPT-OSS 120B (Groq Free)",
            is_mock=False,
            is_free_tier=True,
            notes="Standing free tier (~10 RPM / 100 RPD; verify live in Groq Console).",
        ),
        ModelSpec(
            provider="groq",
            model_id="openai/gpt-oss-20b",
            display_name="GPT-OSS 20B (Groq Free)",
            is_mock=False,
            is_free_tier=True,
            notes="Standing free tier (~10 RPM / 100 RPD; fast lightweight model).",
        ),
        ModelSpec(
            provider="groq",
            model_id="qwen/qwen3.8-27b",
            display_name="Qwen 3.8 27B (Groq Free)",
            is_mock=False,
            is_free_tier=True,
            notes="Standing free tier (~10 RPM / 100 RPD; verify org quota).",
        ),
    ],
    # Paid-only APIs: discovery/connection check supported; execution blocked under zero-budget policy.
    "openai": [],
    "anthropic": [],
    "deepseek": [],
    # Retained strictly for offline automated unit/integration tests (never shown in UI).
    "mock": [
        ModelSpec(
            provider="mock",
            model_id="mock-balanced-v1",
            display_name="[TEST] Balanced Fixture",
            is_mock=True,
            is_free_tier=True,
            notes="Internal test fixture only.",
        ),
        ModelSpec(
            provider="mock",
            model_id="mock-fast-v1",
            display_name="[TEST] Fast Fixture",
            is_mock=True,
            is_free_tier=True,
            notes="Internal test fixture only.",
        ),
        ModelSpec(
            provider="mock",
            model_id="mock-strict-v1",
            display_name="[TEST] Strict Fixture",
            is_mock=True,
            is_free_tier=True,
            notes="Internal test fixture only.",
        ),
    ],
}

PROVIDER_LABELS: Dict[str, str] = {
    "gemini": "Cloud Models - Gemini",
    "ollama": "Local Models - Ollama",
    "groq": "Optional Cloud - Groq (Free Tier)",
    "openai": "Optional Cloud - OpenAI (Paid API)",
    "anthropic": "Optional Cloud - Anthropic Claude (Paid API)",
    "deepseek": "Optional Cloud - DeepSeek (Paid API)",
}

# Explicit provider policy metadata (verified Dec 2026)
PROVIDER_POLICY: Dict[str, Dict[str, Any]] = {
    "gemini": {
        "display_name": "Google Gemini",
        "env_var": "GEMINI_API_KEY",
        "free_tier_allowed": True,
        "tier_label": "Standing Free Tier (Google AI Studio)",
        "website_note": "Developer API key is separate from Gemini Advanced web subscription.",
        "is_local": False,
    },
    "ollama": {
        "display_name": "Local Ollama",
        "env_var": "OLLAMA_BASE_URL",
        "free_tier_allowed": True,
        "tier_label": "100% Free & Local (Your Hardware)",
        "website_note": "Runs locally via http://127.0.0.1:11434. Zero cloud cost or key required.",
        "is_local": True,
    },
    "groq": {
        "display_name": "Groq",
        "env_var": "GROQ_API_KEY",
        "free_tier_allowed": True,
        "tier_label": "Standing Free Tier (~10 RPM / 100 RPD per model)",
        "website_note": "Free developer API tier (verify exact limits in console.groq.com).",
        "is_local": False,
    },
    "openai": {
        "display_name": "OpenAI (ChatGPT API)",
        "env_var": "OPENAI_API_KEY",
        "free_tier_allowed": False,
        "tier_label": "No Permanent Free API Tier (Prepaid Billing)",
        "website_note": "ChatGPT Plus/Pro web subscriptions are separate from OpenAI developer API credits. Execution is disabled under zero-budget mode.",
        "is_local": False,
    },
    "anthropic": {
        "display_name": "Anthropic Claude",
        "env_var": "ANTHROPIC_API_KEY",
        "free_tier_allowed": False,
        "tier_label": "No Permanent Free API Tier (Prepaid Credits)",
        "website_note": "Claude Pro web subscriptions are separate from Anthropic API billing. Execution is disabled under zero-budget mode.",
        "is_local": False,
    },
    "deepseek": {
        "display_name": "DeepSeek",
        "env_var": "DEEPSEEK_API_KEY",
        "free_tier_allowed": False,
        "tier_label": "No Permanent Free API Tier (Prepaid Balance)",
        "website_note": "Free DeepSeek web chat is separate from the paid developer API. Execution is disabled under zero-budget mode.",
        "is_local": False,
    },
}

PAID_ONLY_MODEL_MARKERS: tuple[str, ...] = (
    "neon",
    "carbon",
    "argon",
    "ultra",
    "embedding",
    "imagen",
    "veo",
    "tts",
    "audio",
    "aqa",
    "bisect",
    "robotics",
    "computer-use",
)

VERIFICATION_STATUSES: tuple[str, ...] = (
    "Verified Correct",
    "Verified Incorrect",
    "Partial Match",
    "Matches Provided Reference",
    "Reference Mismatch",
    "Evidence Supported",
    "Evidence Conflict",
    "AI-Assessed",
    "Unverified",
    "Incomplete Generation",
    "Pending Review",
    "Request Failed",
)

VERIFICATION_STATUS_GLOSSARY: Dict[str, str] = {
    "Verified Correct": "Independently checked by deterministic calculation or test and confirmed correct.",
    "Verified Incorrect": "Independently checked and confirmed wrong (or contains invalid syntax).",
    "Partial Match": "Matches part of the criteria or keywords, or shows partial overlap with the reference.",
    "Matches Provided Reference": "Agrees with the expected answer you provided (not independently fact-checked).",
    "Reference Mismatch": "The provided expected answer conflicts with an independent calculation. Model is not penalized.",
    "Evidence Supported": "Supported by quoted passages from your supplied reference document or evidence.",
    "Evidence Conflict": "Contradicts or negates statements found in your supplied reference document or evidence.",
    "AI-Assessed": "Reviewed by an AI Judge model. Helpful guidance, not independently proven fact.",
    "Unverified": "Independent evidence is unavailable. The correctness of this answer has not been established.",
    "Incomplete Generation": "The model reached its output token limit or stopped before producing a final answer (not scored as incorrect).",
    "Pending Review": "Awaiting manual human review before a final status is assigned.",
    "Request Failed": "The provider did not return a usable answer (timeout, quota, auth, or connection error).",
}

VALID_CATEGORIES: List[str] = [
    "General knowledge",
    "Mathematics",
    "Programming",
    "Logical reasoning",
    "Text summarization",
    "Instruction following",
]

VALID_EVAL_METHODS: List[str] = [
    "exact_match",
    "numeric_tolerance",
    "keyword_match",
    "text_similarity",
    "manual_review",
]

VALID_DIFFICULTIES: List[str] = ["easy", "medium", "hard"]

MAX_UPLOAD_FILE_BYTES: int = 5 * 1024 * 1024
MAX_DOCX_UNCOMPRESSED_BYTES: int = 20 * 1024 * 1024
MAX_DATASET_ROWS: int = 500
MAX_PROMPT_CHARS: int = 8000
PUBLIC_MAX_BATCH_QUESTIONS: int = 10


_SIGNED_NUMBER_RE = re.compile(r"^[+-]\d+(?:\.\d+)?$")
_MD_BULLET_RE = re.compile(r"^-\s+[A-Za-z]")


def sanitize_csv_cell(value: object) -> object:
    """Neutralize CSV formula injection (Excel/Sheets/Calc) for untrusted string cells.

    Preserves legitimate signed numeric literals (e.g. '-5', '+3.14') and plain Markdown
    bullet lines (e.g. '- Practice ...') that do not contain formula syntax.
    """
    if not isinstance(value, str) or not value:
        return value
    first = value[0]
    if first in ("=", "@", "\t", "\r"):
        return "'" + value
    if first in ("+", "-"):
        if _SIGNED_NUMBER_RE.match(value.strip()):
            return value
        if first == "-" and _MD_BULLET_RE.match(value) and not any(ch in value.splitlines()[0] for ch in ("=", "|", "(")):
            return value
        return "'" + value
    return value


def sanitize_dataframe_for_csv(df: "object") -> "object":
    """Return a copy of a DataFrame with string cells protected from formula injection.

    Uses positional indexing so duplicate column names cannot return a 2D frame or stall.
    """
    copy = df.copy()
    for i in range(copy.shape[1]):
        col = copy.iloc[:, i]
        if col.dtype == object or str(col.dtype).startswith("str"):
            copy.iloc[:, i] = [sanitize_csv_cell(v) for v in col.tolist()]
    return copy


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


@dataclass
class EvaluationDefaults:
    temperature: float = 0.0
    max_tokens: int = 1024
    num_ctx: int = 2048
    system_prompt: str = (
        "You are a concise, accurate assistant. Answer the prompt directly and follow all instructions."
    )
    timeout_seconds: int = field(default_factory=lambda: max(5, _env_int("DEFAULT_TIMEOUT_SECONDS", 60)))
    delay_seconds: float = field(default_factory=lambda: max(0.0, _env_float("DEFAULT_REQUEST_DELAY_SECONDS", 1.0)))
    max_retries: int = field(default_factory=lambda: min(3, max(0, _env_int("DEFAULT_MAX_RETRIES", 2))))


DEFAULT_SCORING_WEIGHTS: Dict[str, float] = {
    "primary": 0.70,
    "keyword": 0.15,
    "similarity": 0.15,
}


def _get_streamlit_secret(key: str) -> Optional[str]:
    try:
        import streamlit as st

        if hasattr(st, "secrets") and key in st.secrets:
            val = st.secrets[key]
            if isinstance(val, str) and val.strip():
                return val.strip()
    except Exception:
        return None
    return None


def is_cloud_environment() -> bool:
    """Detect managed cloud runtimes (e.g. Render) where laptop localhost Ollama is unreachable."""
    return _env_bool("RENDER", False) or bool(os.getenv("RENDER_EXTERNAL_URL", "").strip())


def is_public_demo_mode() -> bool:
    if _env_bool("PUBLIC_DEMO_MODE", False):
        return True
    secret_val = _get_streamlit_secret("PUBLIC_DEMO_MODE")
    if secret_val and secret_val.strip().lower() in {"1", "true", "yes", "on"}:
        return True
    return False


def get_secret(
    key: str,
    session_overrides: Optional[Mapping[str, str]] = None,
    default: str = "",
) -> str:
    if session_overrides:
        override = session_overrides.get(key, "")
        if isinstance(override, str) and override.strip():
            return override.strip()
    env_val = os.getenv(key, "").strip()
    if env_val:
        return env_val
    secret_val = _get_streamlit_secret(key)
    if secret_val:
        return secret_val
    return default


def get_ollama_base_url(session_overrides: Optional[Mapping[str, str]] = None) -> str:
    raw = get_secret("OLLAMA_BASE_URL", session_overrides=session_overrides, default=DEFAULT_OLLAMA_BASE_URL)
    cleaned = raw.strip().rstrip("/")
    if not cleaned.startswith(("http://", "https://")):
        return DEFAULT_OLLAMA_BASE_URL
    return cleaned


def get_api_key(
    provider: str,
    session_overrides: Optional[Mapping[str, str]] = None,
) -> Optional[str]:
    prov = provider.lower()
    env_map = {
        "gemini": "GEMINI_API_KEY",
        "groq": "GROQ_API_KEY",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "deepseek": "DEEPSEEK_API_KEY",
    }
    env_name = env_map.get(prov)
    if not env_name:
        return None
    if is_public_demo_mode():
        if session_overrides and session_overrides.get(env_name, "").strip():
            return session_overrides[env_name].strip()
        return None
    value = get_secret(env_name, session_overrides=session_overrides, default="")
    return value or None


_KEY_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"gsk_[0-9A-Za-z_\-]{16,}"),
    re.compile(r"sk-[0-9A-Za-z_\-]{16,}"),
    re.compile(r"(Bearer\s+)[0-9A-Za-z_\-\.]{12,}", re.IGNORECASE),
]


def redact_secrets(text: str, extra_secrets: Optional[List[str]] = None) -> str:
    if not text:
        return ""
    cleaned = str(text)
    candidates: List[str] = list(extra_secrets or [])
    for env_name in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY"):
        val = os.getenv(env_name, "").strip()
        if len(val) >= 8:
            candidates.append(val)
    for secret in candidates:
        if secret and len(secret) >= 8:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    for pattern in _KEY_PATTERNS:
        if pattern.groups:
            cleaned = pattern.sub(r"\1[REDACTED]", cleaned)
        else:
            cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


def mask_key(value: Optional[str]) -> str:
    if not value:
        return "Not configured"
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"
