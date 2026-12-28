"""Security & hygiene checks: no hardcoded secrets, zero removed providers, valid notebook."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{28,}"),
    re.compile(r"sk-[0-9A-Za-z_\-]{32,}"),
]

SCAN_EXTENSIONS = {".py", ".md", ".toml", ".json", ".ipynb", ".bat", ".example"}


def test_no_hardcoded_api_keys_in_repo():
    offenders = []
    for path in ROOT.rglob("*"):
        if any(part in {".venv", ".git", "__pycache__", ".pytest_cache"} for part in path.parts):
            continue
        if not path.is_file() or path.suffix not in SCAN_EXTENSIONS:
            continue
        if path.name in {"test_security.py", "test_database.py", "test_providers.py"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pat in SECRET_PATTERNS:
            if pat.search(text):
                offenders.append(str(path.relative_to(ROOT)))
                break
    assert not offenders, f"Potential secret found in: {offenders}"


def test_no_unnecessary_groq_sdk_dependency():
    lines = [
        ln.strip().lower()
        for ln in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    pkg_text = "\n".join(lines)
    assert "groq" not in pkg_text, "Groq uses lightweight stdlib HTTP adapter; no SDK package needed."
    assert "openai" not in pkg_text, "OpenAI uses lightweight stdlib HTTP adapter; no SDK package needed."
    assert "anthropic" not in pkg_text, "Anthropic uses lightweight stdlib HTTP adapter; no SDK package needed."
    assert "deepseek" not in pkg_text, "DeepSeek uses lightweight stdlib HTTP adapter; no SDK package needed."


def test_gitignore_protects_secrets_and_db():
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for entry in (".env", ".venv/", "*.db", ".streamlit/secrets.toml"):
        assert entry in gi


def test_colab_notebook_is_valid_json_with_required_sections():
    nb_path = ROOT / "notebooks" / "AI_Evaluation_Pipeline.ipynb"
    data = json.loads(nb_path.read_text(encoding="utf-8"))
    assert data.get("nbformat") == 4
    cells = data.get("cells", [])
    assert len(cells) >= 12
    full_text = "\n".join("".join(c.get("source", [])) for c in cells)
    for keyword in ("userdata", "GEMINI_API_KEY", "colab_eval_results.csv", "colab_eval_results.json", "plotly", "MOCK"):
        assert keyword in full_text


def test_database_schema_has_no_api_key_column():
    schema_txt = (ROOT / "database" / "schema.py").read_text(encoding="utf-8").lower()
    assert "api_key" not in schema_txt
    assert "secret" not in schema_txt or "security rule" in schema_txt
