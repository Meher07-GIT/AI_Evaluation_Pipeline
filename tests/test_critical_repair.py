"""Critical functional repair regression tests (all 18 mandatory scenarios + chart accuracy)."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from docx import Document

from database.repository import DatabaseRepository
from datasets.docx_parser import parse_docx_as_questions
from evaluation.arithmetic import solve_math_question
from evaluation.runner import EvaluationRunner, ModelSelection
from evaluation.verifier import (
    EvidencePassage,
    UNVERIFIED_MESSAGE,
    validate_safe_url,
    verify_response,
)
from providers.base import GenerationParams, ProviderResponse, ProviderStatus
from providers.ollama_provider import (
    OllamaModelInfo,
    OllamaProvider,
    OllamaServerStatus,
    separate_thinking_and_final,
)
from ui.charts import (
    category_grouped_bar,
    correctness_stacked_hbar,
    historical_trend_line,
    latency_hbar,
    question_heatmap,
    reliability_hbar,
)
from ui.pages.compare import _build_model_summary, _classify_row_status


def _build_24q_docx() -> bytes:
    """Exact fixture matching spec: 14 correct refs, 8 empty refs, 2 wrong math refs."""
    doc = Document()
    tbl = doc.add_table(rows=25, cols=4)
    for c_i, h in enumerate(["question_id", "category", "question", "expected_answer"]):
        tbl.cell(0, c_i).text = h
    rows = []
    # 14 correct refs
    for i in range(1, 15):
        rows.append((f"Q-{i:02d}", "Mathematics", f"{i} + {i}", str(i * 2)))
    # 8 empty refs
    for i in range(15, 23):
        rows.append((f"Q-{i:02d}", "General knowledge", f"Explain concept {i}?", ""))
    # 2 intentionally wrong math refs
    rows.append(("Q-23", "Mathematics", "25 + 45", "50"))
    rows.append(("Q-24", "Mathematics", "10 * 6", "55"))
    for r_i, vals in enumerate(rows, start=1):
        for c_i, v in enumerate(vals):
            tbl.cell(r_i, c_i).text = v
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_40_plus_56_without_reference_and_both_models_verified():
    expr, val = solve_math_question("40 + 56")
    assert expr == "40 + 56" and val == 96.0
    v_gem = verify_response(prompt="40 + 56", response_text="96", expected_answer="")
    v_oll = verify_response(prompt="40 + 56", response_text="The answer is 96.", expected_answer="")
    assert v_gem.verification_status == "Verified Correct"
    assert v_oll.verification_status == "Verified Correct"


def test_thinking_separation_never_uses_internal_reasoning_as_final_answer():
    ans, think, unclosed = separate_thinking_and_final("<think>23+65 is 88</think>\n88", "")
    assert ans == "88" and "23+65" in think and unclosed is False

    ans2, think2, unclosed2 = separate_thinking_and_final("<think>still thinking forever", "")
    assert ans2 == "" and unclosed2 is True and "still thinking" in think2

    ans3, think3, _ = separate_thinking_and_final("", raw_thinking="internal reasoning only")
    assert ans3 == "" and "internal reasoning" in think3


def test_ollama_thinking_model_incomplete_generation_bounded_retry():
    fake_status = OllamaServerStatus(
        base_url="http://127.0.0.1:11434",
        reachable=True,
        server_version="0.40.26",
        installed_models=[
            OllamaModelInfo(
                name="qwen3:1.7b",
                size_bytes=1_100_000_000,
                context_length=32768,
                capabilities=("completion", "thinking"),
            )
        ],
    )
    # Both attempts hit output token limit with thinking text only -> Incomplete Generation (NOT incorrect)
    truncated_resp = {
        "message": {"content": "", "thinking": "Long chain of thought..."},
        "done_reason": "length",
        "prompt_eval_count": 20,
        "eval_count": 1024,
    }
    captured_payloads = []

    def _fake_http(url, method="GET", payload=None, timeout=5.0):
        captured_payloads.append(payload)
        return truncated_resp

    prov = OllamaProvider("qwen3:1.7b", "http://127.0.0.1:11434")
    with patch("providers.ollama_provider.inspect_ollama_server", return_value=fake_status), patch(
        "providers.ollama_provider._http_json", side_effect=_fake_http
    ):
        resp = prov.generate("Explain quantum entanglement in detail.", GenerationParams(max_tokens=1024, num_ctx=2048))

    assert resp.status == ProviderStatus.INCOMPLETE
    assert resp.retry_count == 1  # At most 1 bounded retry
    assert len(captured_payloads) == 2
    assert captured_payloads[1]["options"]["num_predict"] > captured_payloads[0]["options"]["num_predict"]
    ver = verify_response(
        prompt="Explain quantum entanglement.",
        response_text=resp.response_text,
        request_ok=resp.ok,
        request_status=resp.status,
        error_message=resp.error_message or "",
    )
    assert ver.verification_status == "Incomplete Generation"
    assert ver.is_verified_correctness is False


def test_retry_incomplete_local_model_without_repeating_gemini(tmp_path: Path):
    repo = DatabaseRepository(tmp_path / "retry.db")
    ds_id = repo.create_dataset(
        name="Math 1Q",
        description="test",
        questions=[{"question_id": "M1", "category": "Mathematics", "prompt": "40 + 56", "expected_answer": "", "evaluation_method": "numeric_tolerance", "difficulty": "easy"}],
    )
    qs = repo.get_dataset_questions(ds_id)
    calls = {"gemini": 0, "ollama": 0}

    class FakeGemini:
        def generate(self, prompt, params):
            calls["gemini"] += 1
            return ProviderResponse(provider="gemini", model_id="g1", response_text="96", status="success", latency_ms=100.0)

    class FakeOllamaIncompleteThenOk:
        def __init__(self, fail_first=True):
            self.fail_first = fail_first

        def generate(self, prompt, params):
            calls["ollama"] += 1
            if self.fail_first:
                return ProviderResponse(
                    provider="ollama", model_id="o1", response_text="", status=ProviderStatus.INCOMPLETE,
                    latency_ms=500.0, error_type=ProviderStatus.INCOMPLETE, error_message="Hit output limit"
                )
            return ProviderResponse(provider="ollama", model_id="o1", response_text="96", status="success", latency_ms=400.0)

    def _factory(provider_name, model_id, **kwargs):
        return FakeGemini() if provider_name == "gemini" else FakeOllamaIncompleteThenOk(fail_first=True)

    runner = EvaluationRunner(repo, sleep_fn=lambda _: None, provider_factory=_factory)
    models = [
        ModelSelection("gemini", "g1", "Gemini g1"),
        ModelSelection("ollama", "o1", "Ollama o1"),
    ]
    res1 = runner.execute(run_name="TwoModel", dataset_id=ds_id, questions=qs, models=models, delay_seconds=0.0)
    assert res1.status == "completed_with_errors"
    assert calls == {"gemini": 1, "ollama": 1}

    # Resume / retry -> Gemini MUST be skipped (0 additional calls), Ollama retried!
    def _factory2(provider_name, model_id, **kwargs):
        return FakeGemini() if provider_name == "gemini" else FakeOllamaIncompleteThenOk(fail_first=False)

    runner2 = EvaluationRunner(repo, sleep_fn=lambda _: None, provider_factory=_factory2)
    res2 = runner2.execute(run_name="TwoModel", dataset_id=ds_id, questions=qs, models=models, delay_seconds=0.0, resume_run_id=res1.run_id)
    assert res2.status == "completed"
    assert calls == {"gemini": 1, "ollama": 2}


def test_general_knowledge_evidence_unverified_and_acronym_ambiguity():
    passages = [EvidencePassage(doc_name="guide.docx", location="Para 2", text="Water boils at 100 degrees Celsius at sea level.")]
    v_ev = verify_response(prompt="Boiling point of water?", response_text="Water boils at 100 degrees Celsius at sea level.", passages=passages)
    assert v_ev.verification_status == "Evidence Supported"

    v_none = verify_response(prompt="What is the full form of VVIT?", response_text="Vasireddy Venkatadri Institute of Technology.", expected_answer="")
    assert v_none.verification_status == "Unverified"
    assert UNVERIFIED_MESSAGE in v_none.explanation
    assert "ambiguous" in v_none.explanation.lower()


def test_safe_url_validator_blocks_local_private_and_non_http():
    assert validate_safe_url("http://127.0.0.1:11434/api/tags")[0] is False
    assert validate_safe_url("http://localhost:8501")[0] is False
    assert validate_safe_url("http://192.168.1.5/admin")[0] is False
    assert validate_safe_url("file:///C:/Windows/System32/drivers/etc/hosts")[0] is False
    assert validate_safe_url("ftp://example.com/file")[0] is False


def test_24_question_docx_import_empty_refs_and_two_wrong_math_refs():
    raw = _build_24q_docx()
    res = parse_docx_as_questions(raw, "AI_Evaluation_Test_Dataset.docx")
    assert len(res.questions) == 24
    empty_refs = [q for q in res.questions if q.expected_answer == ""]
    mismatches = [q for q in res.questions if any("Reference Mismatch" in w for w in q.warnings)]
    assert len(empty_refs) == 8
    assert len(mismatches) == 2
    assert {q.question_id for q in mismatches} == {"Q-23", "Q-24"}


def test_chart_aggregation_separates_failed_incomplete_unverified_and_renders_all_charts():
    df = pd.DataFrame(
        [
            {"provider": "gemini", "model_id": "g1", "model_display_name": "Gemini g1", "question_id": "Q1", "category": "Math", "prompt": "40+56", "expected_answer": "", "response_text": "96", "status": "success", "verification_status": "Verified Correct", "latency_ms": 500.0, "total_tokens": 20},
            {"provider": "gemini", "model_id": "g1", "model_display_name": "Gemini g1", "question_id": "Q2", "category": "GK", "prompt": "VVIT?", "expected_answer": "", "response_text": "College", "status": "success", "verification_status": "Unverified", "latency_ms": 600.0, "total_tokens": 25},
            {"provider": "ollama", "model_id": "o1", "model_display_name": "Ollama o1", "question_id": "Q1", "category": "Math", "prompt": "40+56", "expected_answer": "", "response_text": "", "status": "incomplete_generation", "verification_status": "Incomplete Generation", "latency_ms": 3000.0, "total_tokens": 1024},
            {"provider": "ollama", "model_id": "o1", "model_display_name": "Ollama o1", "question_id": "Q2", "category": "GK", "prompt": "VVIT?", "expected_answer": "", "response_text": "", "status": "timeout", "verification_status": "Request Failed", "latency_ms": 5000.0, "total_tokens": None},
        ]
    )
    df["display_status"] = df.apply(_classify_row_status, axis=1)
    summary = _build_model_summary(df, planned_per_model=2)
    o_row = summary[summary["model_display_name"] == "Ollama o1"].iloc[0]
    assert int(o_row["incomplete"]) == 1
    assert int(o_row["failed"]) == 1
    assert int(o_row["unverified"]) == 0
    assert o_row["accuracy_str"] == "Accuracy unavailable"

    # Smoke-test every Plotly figure builder returns valid figures without overlap errors
    assert correctness_stacked_hbar(summary).data
    assert latency_hbar(summary).data
    assert question_heatmap(df).data
    assert reliability_hbar(summary).data
    assert category_grouped_bar(pd.DataFrame([{"category": "Math", "model_display_name": "Gemini g1", "accuracy_pct": 100.0}])).data
    assert historical_trend_line(pd.DataFrame([{"label": "Run 1", "accuracy_pct": 80.0}, {"label": "Run 2", "accuracy_pct": 100.0}])).data
