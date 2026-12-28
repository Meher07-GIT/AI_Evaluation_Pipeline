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
        if any(part in {".venv", ".venv-playwright", ".git", "__pycache__", ".pytest_cache", "reports"} for part in path.parts):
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


def test_no_playwright_in_production_requirements():
    req_txt = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "playwright" not in req_txt
    assert "chromium" not in req_txt
    assert "selenium" not in req_txt


def test_csv_formula_injection_neutralized():
    from config import sanitize_csv_cell
    from datasets.manager import records_to_csv_bytes

    assert sanitize_csv_cell("=CMD|'/C calc'!A0").startswith("'")
    assert sanitize_csv_cell("+1+1").startswith("'")
    assert sanitize_csv_cell("@SUM(A1:A2)").startswith("'")
    assert sanitize_csv_cell("Normal text") == "Normal text"

    out = records_to_csv_bytes(
        [
            {
                "question_id": "S1",
                "category": "Mathematics",
                "prompt": "=1+1",
                "expected_answer": "@SUM(1,2)",
                "evaluation_method": "exact_match",
                "difficulty": "easy",
            }
        ]
    ).decode("utf-8")
    assert "'=1+1" in out
    assert "'@SUM(1,2)" in out


def test_csv_and_json_upload_size_and_row_limits():
    import pytest
    from config import MAX_DATASET_ROWS, MAX_UPLOAD_FILE_BYTES
    from datasets.manager import DatasetValidationError, parse_csv_bytes, parse_json_bytes

    with pytest.raises(DatasetValidationError, match="limit"):
        parse_csv_bytes(b"a" * (MAX_UPLOAD_FILE_BYTES + 1))

    with pytest.raises(DatasetValidationError, match="limit"):
        parse_json_bytes(b"[" + b" " * MAX_UPLOAD_FILE_BYTES + b"]")

    too_many_rows = "question_id,category,prompt,expected_answer,evaluation_method,difficulty\n" + "\n".join(
        f"Q{i},Mathematics,1+1,2,exact_match,easy" for i in range(MAX_DATASET_ROWS + 2)
    )
    with pytest.raises(DatasetValidationError, match=str(MAX_DATASET_ROWS)):
        parse_csv_bytes(too_many_rows.encode("utf-8"))


def test_public_cloud_mode_disables_ollama_and_admin_ops(monkeypatch):
    from unittest.mock import patch
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("PUBLIC_DEMO_MODE", "true")
    app_path = str(ROOT / "app.py")

    with patch("ui.pages.evaluate.inspect_ollama_server") as p_eval, patch(
        "ui.pages.models_page.inspect_ollama_server"
    ) as p_mod, patch("ui.pages.settings_page.inspect_ollama_server") as p_set:
        at = AppTest.from_file(app_path, default_timeout=20)
        for page in ("Evaluate", "Models", "Settings"):
            at.session_state["active_page"] = page
            at.run()
            assert not at.exception
        assert p_eval.call_count == 0
        assert p_mod.call_count == 0
        assert p_set.call_count == 0


def test_render_env_skips_ollama_probes(monkeypatch):
    from unittest.mock import patch
    from streamlit.testing.v1 import AppTest

    monkeypatch.delenv("PUBLIC_DEMO_MODE", raising=False)
    monkeypatch.setenv("RENDER", "true")
    app_path = str(ROOT / "app.py")

    with patch("ui.pages.evaluate.inspect_ollama_server") as p_eval, patch(
        "ui.pages.models_page.inspect_ollama_server"
    ) as p_mod, patch("ui.pages.settings_page.inspect_ollama_server") as p_set:
        at = AppTest.from_file(app_path, default_timeout=20)
        for page in ("Evaluate", "Models", "Settings"):
            at.session_state["active_page"] = page
            at.run()
            assert not at.exception
        assert p_eval.call_count == 0
        assert p_mod.call_count == 0
        assert p_set.call_count == 0
