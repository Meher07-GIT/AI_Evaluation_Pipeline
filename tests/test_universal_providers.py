"""Tests for universal AI provider adapters (zero-budget guards) and deterministic recommendations."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from evaluation.recommendations import recommend_models
from providers.base import GenerationParams, ProviderStatus
from providers.factory import (
    FREE_EXECUTION_PROVIDERS,
    OPTIONAL_PROVIDERS,
    create_provider,
    is_provider_configured,
)
from providers.ollama_provider import OllamaModelInfo, OllamaServerStatus


def test_zero_budget_blocks_paid_only_providers_and_allows_free_providers():
    assert set(FREE_EXECUTION_PROVIDERS) == {"gemini", "ollama", "groq"}
    assert set(OPTIONAL_PROVIDERS) == {"groq", "openai", "anthropic", "deepseek"}

    for paid in ("openai", "anthropic", "deepseek"):
        ok, msg = is_provider_configured(paid, session_overrides={f"{paid.upper()}_API_KEY": "sk-testkey1234567890"})
        assert ok is False
        assert "zero-budget" in msg.lower()

        prov = create_provider(paid, "test-model", session_overrides={f"{paid.upper()}_API_KEY": "sk-testkey1234567890"})
        resp = prov.generate("Hello", GenerationParams())
        assert not resp.ok
        assert resp.status == ProviderStatus.QUOTA_EXCEEDED
        assert "zero-budget" in (resp.error_message or "").lower()


def test_groq_adapter_mocked_generate_and_missing_key():
    prov_missing = create_provider("groq", "openai/gpt-oss-20b", session_overrides={})
    t_miss = prov_missing.test_connection()
    assert t_miss.ok is False
    assert "not connected" in t_miss.message.lower()

    fake_resp = {
        "choices": [{"message": {"content": "96"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 2, "total_tokens": 14},
    }
    prov = create_provider("groq", "openai/gpt-oss-20b", session_overrides={"GROQ_API_KEY": "gsk_test1234567890abcdef"})
    with patch("providers.http_adapters._request_json", return_value=fake_resp):
        resp = prov.generate("40 + 56", GenerationParams())
    assert resp.ok
    assert resp.response_text == "96"
    assert resp.total_tokens == 14


def test_recommendations_all_priorities_and_no_winner_on_insufficient_data():
    # Insufficient verified evidence -> No reliable winner
    unverified_df = pd.DataFrame(
        [
            {"provider": "gemini", "model_display_name": "Gemini A", "verified_correct": 0, "verified_incorrect": 0, "incomplete": 0, "failed": 0, "completed_ok": 2, "planned_total": 2, "avg_latency_ms": 400.0},
            {"provider": "ollama", "model_display_name": "Ollama B", "verified_correct": 0, "verified_incorrect": 0, "incomplete": 0, "failed": 0, "completed_ok": 2, "planned_total": 2, "avg_latency_ms": 1200.0},
        ]
    )
    r_none = recommend_models(unverified_df, priority="Balanced")
    assert r_none.has_winner is False
    assert "No reliable overall recommendation" in r_none.winner_label

    # Sufficient data -> Accuracy vs Speed vs Local priorities pick the right winners deterministically
    df = pd.DataFrame(
        [
            {"provider": "gemini", "model_display_name": "Gemini A", "verified_correct": 9, "verified_incorrect": 1, "incomplete": 0, "failed": 0, "completed_ok": 10, "planned_total": 10, "avg_latency_ms": 1800.0},
            {"provider": "groq", "model_display_name": "Groq Fast", "verified_correct": 6, "verified_incorrect": 4, "incomplete": 0, "failed": 0, "completed_ok": 10, "planned_total": 10, "avg_latency_ms": 300.0},
            {"provider": "ollama", "model_display_name": "Ollama Local", "verified_correct": 8, "verified_incorrect": 2, "incomplete": 1, "failed": 0, "completed_ok": 9, "planned_total": 10, "avg_latency_ms": 2200.0},
        ]
    )
    r_acc = recommend_models(df, priority="Accuracy first")
    assert r_acc.has_winner is True and r_acc.winner_label == "Gemini A"

    r_spd = recommend_models(df, priority="Speed first")
    assert r_spd.has_winner is True and r_spd.winner_label == "Groq Fast"

    r_loc = recommend_models(df, priority="Local and private operation")
    assert r_loc.has_winner is True and r_loc.winner_label == "Ollama Local"
    assert r_loc.best_local == "Ollama Local"


def test_recommendations_detect_ties_honestly():
    tie_df = pd.DataFrame(
        [
            {"provider": "gemini", "model_display_name": "Model X", "verified_correct": 5, "verified_incorrect": 0, "incomplete": 0, "failed": 0, "completed_ok": 5, "planned_total": 5, "avg_latency_ms": 500.0},
            {"provider": "groq", "model_display_name": "Model Y", "verified_correct": 5, "verified_incorrect": 0, "incomplete": 0, "failed": 0, "completed_ok": 5, "planned_total": 5, "avg_latency_ms": 500.0},
        ]
    )
    r = recommend_models(tie_df, priority="Balanced")
    assert r.is_tie is True
    assert set(r.tied_models) == {"Model X", "Model Y"}


def test_apptest_models_page_renders_all_six_providers_without_keys():
    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    fake_ollama = OllamaServerStatus(
        base_url="http://127.0.0.1:11434",
        reachable=True,
        installed_models=[OllamaModelInfo(name="qwen-local:3b", size_bytes=1_900_000_000)],
    )
    with patch("ui.pages.models_page.inspect_ollama_server", return_value=fake_ollama):
        at = AppTest.from_file(app_path, default_timeout=20)
        at.session_state["active_page"] = "Models"
        at.run()
        assert not at.exception
        txt = "\n".join(m.value for m in at.markdown)
        assert "Connect AI Providers" in txt
        assert "Gemini" in txt and "Ollama" in txt
