"""Regression tests for Quick/Document auto-save, Results/Compare retrieval, and Settings security."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from database.repository import DatabaseRepository
from providers.base import ProviderResponse
from providers.ollama_provider import OllamaModelInfo, OllamaServerStatus

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _make_fake_response(model_id: str, text: str, latency_ms: float = 450.0, *, ok: bool = True, status: str = "success") -> ProviderResponse:
    return ProviderResponse(
        provider="gemini" if "gemini" in model_id else "ollama",
        model_id=model_id,
        response_text=text,
        status=status,
        latency_ms=latency_ms,
        input_tokens=20,
        output_tokens=5,
        total_tokens=25,
        error_type=None if ok else "incomplete_generation",
        error_message=None if ok else "Stopped at token limit.",
    )


def test_quick_evaluation_autosaves_once_and_displays_in_results_and_compare(tmp_path: Path):
    test_db = tmp_path / "test_autosave.db"
    repo = DatabaseRepository(test_db)
    repo.ensure_sample_dataset()

    fake_ollama = OllamaServerStatus(
        base_url="http://127.0.0.1:11434",
        reachable=True,
        installed_models=[OllamaModelInfo(name="qwen-test:3b", size_bytes=1_900_000_000)],
    )

    def _fake_factory(provider: str, model_id: str, session_overrides=None):
        prov = MagicMock()
        if provider == "gemini":
            prov.generate.return_value = _make_fake_response(model_id, "88", 380.0)
        else:
            prov.generate.return_value = _make_fake_response(model_id, "88", 920.0)
        return prov

    app_path = str(PROJECT_ROOT / "app.py")
    with (
        patch("ui.theme.get_repository", return_value=repo),
        patch("ui.pages.evaluate.get_repository", return_value=repo),
        patch("ui.pages.results.get_repository", return_value=repo),
        patch("ui.pages.compare.get_repository", return_value=repo),
        patch("ui.pages.settings_page.get_repository", return_value=repo),
        patch("ui.pages.evaluate.get_api_key", return_value="fake-unit-test-gemini-placeholder"),
        patch("ui.pages.evaluate.inspect_ollama_server", return_value=fake_ollama),
        patch("ui.pages.evaluate.create_provider", side_effect=_fake_factory),
        patch("ui.pages.evaluate.unload_ollama_model"),
        patch("ui.pages.evaluate.is_public_demo_mode", return_value=False),
        patch("ui.pages.evaluate.is_cloud_environment", return_value=False),
    ):
        at = AppTest.from_file(app_path, default_timeout=20)
        at.run()
        assert not at.exception

        # Pick both Gemini and Ollama models
        ms = [w for w in at.multiselect if w.key == "qe_selected_models"][0]
        gemini_opt = next(o for o in ms.options if "Gemini" in o)
        ollama_opt = next(o for o in ms.options if "qwen-test:3b" in o)
        ms.set_value([gemini_opt, ollama_opt])

        q_box = [ta for ta in at.text_area if ta.key == "qe_question"][0]
        q_box.set_value("23 + 65").run()
        assert not at.exception

        run_btn = [b for b in at.button if b.key == "qe_run_btn"][0]
        run_btn.click().run()
        assert not at.exception

        # Auto-saved immediately without clicking any manual Save button!
        runs = repo.list_runs(include_mock=False)
        assert len(runs) == 1
        saved_id = runs[0]["id"]
        assert "Saved automatically to Results" in " ".join(c.value for c in at.caption)
        assert any(b.label == "View Results" for b in at.button)

        # Rerun must NOT create duplicate SQLite records
        at.run()
        assert not at.exception
        assert len(repo.list_runs(include_mock=False)) == 1

        # Click View Results -> immediately opens Results with saved run (not empty state!)
        view_btn = [b for b in at.button if b.label == "View Results"][0]
        view_btn.click().run()
        assert not at.exception
        assert at.session_state["active_page"] == "Results"
        res_md = "\n".join(m.value for m in at.markdown)
        assert "No real evaluations saved yet." not in res_md
        assert "23 + 65" in res_md
        assert "88" in res_md
        assert "Reference answer provided by user" not in res_md or "Not provided" not in res_md

        # Navigate to Compare -> shows both models AND side-by-side answers!
        at.session_state["active_page"] = "Compare"
        at.run()
        assert not at.exception
        cmp_md = "\n".join(m.value for m in at.markdown)
        assert "No live evaluations to compare yet." not in cmp_md
        assert "Side-by-side answers" in cmp_md
        assert "23 + 65" in cmp_md
        assert saved_id in at.session_state["cmp_multi_runs"]


def test_settings_hides_ollama_in_cloud_and_never_prepopulates_key(tmp_path: Path):
    test_db = tmp_path / "test_settings.db"
    repo = DatabaseRepository(test_db)
    repo.ensure_sample_dataset()

    app_path = str(PROJECT_ROOT / "app.py")
    with (
        patch("ui.theme.get_repository", return_value=repo),
        patch("ui.pages.settings_page.get_repository", return_value=repo),
        patch("ui.pages.settings_page.get_api_key", return_value="server-secret-placeholder-never-show"),
        patch("ui.pages.settings_page.is_cloud_environment", return_value=True),
        patch("ui.pages.settings_page.is_public_demo_mode", return_value=False),
    ):
        at = AppTest.from_file(app_path, default_timeout=20)
        at.session_state["active_page"] = "Settings"
        at.session_state["session_overrides"] = {"GEMINI_API_KEY": "session-secret-placeholder-never-prefill"}
        at.run()
        assert not at.exception

        # Password input must stay empty (never prepopulated)
        pw_inputs = [ti for ti in at.text_input if "GEMINI_API_KEY" in ti.label]
        assert pw_inputs and pw_inputs[0].value == ""

        # Local Ollama section hidden in cloud mode
        md_all = "\n".join(m.value for m in at.markdown)
        assert "Ollama Endpoint" not in md_all
        assert "server-secret-placeholder-never-show" not in md_all
        assert "session-secret-placeholder-never-prefill" not in md_all


def test_stale_api_settings_references_removed():
    for rel in ("providers/base.py", "providers/mock_provider.py"):
        text = (PROJECT_ROOT / rel).read_text(encoding="utf-8")
        assert "API Settings" not in text, f"Stale 'API Settings' found in {rel}"
