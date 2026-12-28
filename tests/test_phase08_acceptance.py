"""Phase 08 final acceptance tests: unified classifications, common-question fairness,
0-100 axes, U01-U04 automatic math, R01-R02 mismatch detection, and cloud-without-Ollama."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from evaluation.recommendations import recommend_models
from evaluation.summary import build_canonical_model_summary, compute_common_verified_qids
from evaluation.verifier import verify_response
from providers.ollama_provider import OllamaServerStatus
from ui.charts import (
    category_grouped_bar,
    completion_rate_hbar,
    correctness_stacked_hbar,
    historical_trend_line,
    verified_accuracy_hbar,
)


def test_unified_classifications_and_common_verified_accuracy():
    df = pd.DataFrame(
        [
            # Model A: Q1 Correct, Q2 Ref Match, Q3 Partial, Q4 Incorrect (only A verified on Q4!)
            {"provider": "gemini", "model_id": "g1", "model_display_name": "Model A", "question_id": "Q1", "status": "success", "verification_status": "Verified Correct", "latency_ms": 400.0, "total_tokens": 10},
            {"provider": "gemini", "model_id": "g1", "model_display_name": "Model A", "question_id": "Q2", "status": "success", "verification_status": "Matches Provided Reference", "latency_ms": 450.0, "total_tokens": 12},
            {"provider": "gemini", "model_id": "g1", "model_display_name": "Model A", "question_id": "Q3", "status": "success", "verification_status": "Partial Match", "latency_ms": 500.0, "total_tokens": 15},
            {"provider": "gemini", "model_id": "g1", "model_display_name": "Model A", "question_id": "Q4", "status": "success", "verification_status": "Verified Incorrect", "latency_ms": 420.0, "total_tokens": 11},
            # Model B: Q1 Correct, Q2 Ref Match, Q3 Unverified, Q4 Failed (so ONLY Q1 is common verified!)
            {"provider": "ollama", "model_id": "o1", "model_display_name": "Model B", "question_id": "Q1", "status": "success", "verification_status": "Verified Correct", "latency_ms": 1200.0, "total_tokens": 20},
            {"provider": "ollama", "model_id": "o1", "model_display_name": "Model B", "question_id": "Q2", "status": "success", "verification_status": "Reference Match", "latency_ms": 1300.0, "total_tokens": 22},
            {"provider": "ollama", "model_id": "o1", "model_display_name": "Model B", "question_id": "Q3", "status": "success", "verification_status": "Unverified", "latency_ms": 1400.0, "total_tokens": 25},
            {"provider": "ollama", "model_id": "o1", "model_display_name": "Model B", "question_id": "Q4", "status": "timeout", "verification_status": "Request Failed", "latency_ms": 5000.0, "total_tokens": None},
        ]
    )
    summary = build_canonical_model_summary(df, planned_per_model=4)
    a = summary[summary["model_display_name"] == "Model A"].iloc[0]
    b = summary[summary["model_display_name"] == "Model B"].iloc[0]

    assert int(a["verified_correct"]) == 1 and int(a["verified_incorrect"]) == 1
    assert int(a["reference_match"]) == 1 and int(a["partial_match"]) == 1 and int(a["unverified"]) == 0
    assert int(b["reference_match"]) == 1 and int(b["unverified"]) == 1 and int(b["failed"]) == 1

    # Common verified question is Q1 ONLY -> fair accuracy is 1/1 for both!
    assert "1/1 common" in a["fair_accuracy_str"]
    assert "1/1 common" in b["fair_accuracy_str"]

    # Weighted score clearly distinguished from accuracy
    rec = recommend_models(summary, priority="Balanced")
    assert rec.ranked_table
    assert "Priority Index (0-100)" in rec.ranked_table[0]
    assert "not overall accuracy" in rec.reason.lower()

    # Stacked bar includes distinct Reference Match & Partial Match traces
    fig_stack = correctness_stacked_hbar(summary)
    names = {tr.name for tr in fig_stack.data}
    assert {"Verified Correct", "Verified Incorrect", "Reference Match", "Partial Match", "Unverified", "Incomplete", "Failed"} <= names


def test_percentage_chart_axes_strictly_0_to_100():
    summary = pd.DataFrame(
        [
            {"provider": "gemini", "model_display_name": "A", "verified_correct": 2, "verified_incorrect": 0, "completion_rate_pct": 100.0},
            {"provider": "ollama", "model_display_name": "B", "verified_correct": 1, "verified_incorrect": 1, "completion_rate_pct": 75.0},
        ]
    )
    assert list(verified_accuracy_hbar(summary).layout.xaxis.range) == [0, 100]
    assert list(completion_rate_hbar(summary).layout.xaxis.range) == [0, 100]
    cat_df = pd.DataFrame([{"category": "Math", "model_display_name": "A", "accuracy_pct": 100.0}])
    assert list(category_grouped_bar(cat_df).layout.yaxis.range) == [0, 100]
    trend_df = pd.DataFrame([{"label": "R1", "accuracy_pct": 50.0}, {"label": "R2", "accuracy_pct": 100.0}])
    assert list(historical_trend_line(trend_df).layout.yaxis.range) == [0, 100]


def test_u01_to_u04_auto_calc_and_r01_to_r02_wrong_references():
    # U01-U04: automatic calculation WITHOUT reference answers
    cases_u = [
        ("U01", "23 + 65", "88", "88"),
        ("U02", "40 + 56", "96", "96"),
        ("U03", "What is 20% of 150?", "30", "30"),
        ("U04", "3/4 of 80", "60", "60"),
    ]
    for _cid, prompt, model_ans, expected_calc in cases_u:
        ver = verify_response(prompt=prompt, response_text=model_ans, expected_answer="")
        assert ver.verification_status == "Verified Correct", f"{_cid} failed: {ver}"
        assert ver.verified_answer == expected_calc

    # R01-R02: intentionally incorrect math references must flag Reference Mismatch
    cases_r = [
        ("R01", "25 + 45", "50", "70", "70"),
        ("R02", "12 * 8", "90", "96", "96"),
    ]
    for _cid, prompt, wrong_ref, model_ans, true_calc in cases_r:
        ver = verify_response(prompt=prompt, response_text=model_ans, expected_answer=wrong_ref)
        assert ver.verification_status == "Reference Mismatch", f"{_cid} failed: {ver}"
        assert ver.verified_answer == true_calc
        assert ver.is_verified_correctness is False


def test_cloud_deployment_without_local_ollama_no_mock_fallback():
    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    down_ollama = OllamaServerStatus(
        base_url="http://127.0.0.1:11434",
        reachable=False,
        error_message="Connection refused (cloud environment has no local Ollama).",
    )
    with patch("ui.pages.evaluate.inspect_ollama_server", return_value=down_ollama), patch(
        "ui.pages.models_page.inspect_ollama_server", return_value=down_ollama
    ), patch("ui.pages.settings_page.inspect_ollama_server", return_value=down_ollama), patch(
        "config.is_public_demo_mode", return_value=True
    ), patch("config.get_api_key", return_value=None):
        at = AppTest.from_file(app_path, default_timeout=20)
        for page in ("Evaluate", "Results", "Compare", "Datasets", "Models", "Settings"):
            at.session_state["active_page"] = page
            at.run()
            assert not at.exception, f"Cloud mode crash on {page}: {at.exception}"
            if page == "Evaluate":
                assert any("no live ai models" in e.value.lower() for e in at.error)
