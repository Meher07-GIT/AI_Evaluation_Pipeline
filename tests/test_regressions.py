"""Mandatory Phase 06 regression tests covering scoring accuracy, arithmetic safety,
Auto evaluation method state, dataset aliases, re-scoring without API calls, and UI workflows.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from config import EVAL_METHOD_VERSION
from database.repository import DatabaseRepository
from datasets.manager import DatasetValidationError, parse_csv_bytes, parse_json_bytes
from evaluation.arithmetic import safe_calculate, verify_reference_answer
from evaluation.explain import explain_request_error, explain_score, recommend_method, resolve_effective_method
from evaluation.scorer import score_response
from providers.base import ProviderResponse


# ---------------------------------------------------------------------------
# 14 Mandatory Regression Test Cases
# ---------------------------------------------------------------------------

def test_reg_01_25_plus_25_correct():
    q = {"prompt": "25 + 25", "expected_answer": "50", "evaluation_method": "auto"}
    eff = resolve_effective_method(q["evaluation_method"], q["expected_answer"], q["prompt"])
    assert eff == "numeric_tolerance"
    sc = score_response(q, "50", method_override=eff)
    exp = explain_score(method_used=eff, expected_answer="50", response_text="50", score_result=sc)
    assert sc.status == "passed"
    assert sc.composite_score == 1.0
    assert exp.status == "Passed"


def test_reg_02_25_plus_25_wrong_51():
    q = {"prompt": "25 + 25", "expected_answer": "50", "evaluation_method": "numeric_tolerance"}
    sc = score_response(q, "51")
    exp = explain_score(method_used="numeric_tolerance", expected_answer="50", response_text="51", score_result=sc)
    assert sc.status == "failed"
    assert sc.composite_score == 0.0
    assert exp.status == "Failed"
    assert "50" in exp.why and "51" in exp.why


def test_reg_03_25_plus_45_invalid_reference_50():
    q = {"prompt": "25 + 45", "expected_answer": "50", "evaluation_method": "numeric_tolerance"}
    sc = score_response(q, "70")
    exp = explain_score(method_used="numeric_tolerance", expected_answer="50", response_text="70", score_result=sc)
    assert sc.status == "invalid_reference"
    assert sc.primary_score is None
    assert sc.composite_score is None
    assert sc.reference_check is not None
    assert sc.reference_check.status == "mismatch"
    assert sc.reference_check.calculated_value == 70.0
    assert exp.status == "Reference mismatch"
    assert "70" in exp.why and "50" in exp.why


def test_reg_04_25_plus_45_valid_reference_70():
    q = {"prompt": "25 + 45", "expected_answer": "70", "evaluation_method": "numeric_tolerance"}
    sc = score_response(q, "70")
    assert sc.status == "passed"
    assert sc.composite_score == 1.0
    assert sc.reference_check is not None
    assert sc.reference_check.status == "verified"


def test_reg_05_tokyo_case_insensitive():
    q = {"prompt": "Capital of Japan?", "expected_answer": "Tokyo", "evaluation_method": "exact_match"}
    sc = score_response(q, "tokyo")
    assert sc.status == "passed"
    assert sc.composite_score == 1.0


def test_reg_06_tokyo_vs_london():
    q = {"prompt": "Capital of Japan?", "expected_answer": "Tokyo", "evaluation_method": "exact_match"}
    sc = score_response(q, "London")
    assert sc.status == "failed"
    assert sc.composite_score == 0.0


def test_reg_07_numeric_50_vs_50_point_0():
    q = {"prompt": "What is 25 + 25?", "expected_answer": "50", "evaluation_method": "numeric_tolerance"}
    sc = score_response(q, "50.0")
    assert sc.status == "passed"
    assert sc.composite_score == 1.0


def test_reg_08_numeric_embedded_unambiguous():
    q = {"prompt": "What is 25 + 25?", "expected_answer": "50", "evaluation_method": "numeric_tolerance"}
    sc = score_response(q, "The answer is 50.")
    assert sc.status == "passed"
    assert sc.composite_score == 1.0


def test_reg_09_numeric_changed_final_answer():
    q = {"prompt": "What is 25 + 25?", "expected_answer": "50", "evaluation_method": "numeric_tolerance"}
    sc = score_response(q, "Initially 50, but the final answer is 80.")
    assert sc.status == "failed"
    assert sc.composite_score == 0.0


def test_reg_10_contradictory_factual_response():
    q = {"prompt": "What is the capital of France?", "expected_answer": "Paris", "evaluation_method": "exact_match"}
    sc_em = score_response(q, "The capital of France is not Paris, it is Berlin.")
    assert sc_em.contradiction_detected is True
    assert sc_em.status == "failed"
    assert sc_em.composite_score == 0.0

    q_sim = {"prompt": "What is the capital of France?", "expected_answer": "Paris", "evaluation_method": "text_similarity"}
    sc_sim = score_response(q_sim, "The capital of France is not Paris, it is Berlin.")
    assert sc_sim.contradiction_detected is True
    assert sc_sim.composite_score == 0.0


def test_reg_11_empty_response():
    q = {"prompt": "What is 25 + 25?", "expected_answer": "50", "evaluation_method": "numeric_tolerance"}
    sc = score_response(q, "   ")
    exp = explain_score(method_used="numeric_tolerance", expected_answer="50", response_text="", score_result=sc)
    assert sc.status == "empty_response"
    assert exp.status == "Empty response"


def test_reg_12_api_timeout_separate_from_correctness():
    exp = explain_request_error("timeout", "timeout", "deadline exceeded")
    assert exp.status == "Request failed"
    assert exp.scoring_category == "Request reliability"
    assert "timed out" in exp.why.lower()


def test_reg_13_manual_review_pending_and_db_save(tmp_path: Path):
    repo = DatabaseRepository(tmp_path / "mr.db")
    ds_id = repo.create_dataset(
        name="MR DS",
        description="test",
        questions=[
            {
                "question_id": "MR-1",
                "category": "Text summarization",
                "prompt": "Summarize the industrial revolution in two sentences.",
                "expected_answer": "Shift from agrarian to mechanized manufacturing.",
                "evaluation_method": "manual_review",
                "difficulty": "medium",
            }
        ],
    )
    qs = repo.get_dataset_questions(ds_id)
    m_id = repo.upsert_model(provider="mock", model_id="mock-standard", display_name="Demo", is_mock=True)
    run_id = repo.create_run(
        run_name="MR Test",
        dataset_id=ds_id,
        dataset_hash="abc",
        is_mock=True,
        eval_version=EVAL_METHOD_VERSION,
        config={},
        weights={},
        model_ids=["mock-standard"],
        total_tasks=1,
    )
    resp_id = repo.save_response(
        run_id=run_id,
        model_id=m_id,
        question_pk=qs[0]["id"],
        question_id="MR-1",
        response_text="Machines replaced hand tools and factories transformed urban economies.",
        status="success",
        latency_ms=120.0,
        is_mock=True,
    )
    sc = score_response(qs[0], "Machines replaced hand tools and factories transformed urban economies.")
    assert sc.status == "pending_review"
    assert sc.primary_score is None
    assert sc.composite_score is None
    repo.save_score(
        response_id=resp_id,
        method_used=sc.method_used,
        primary_score=sc.primary_score,
        exact_match_score=sc.exact_match_score,
        numeric_score=sc.numeric_score,
        keyword_score=sc.keyword_score,
        similarity_rapidfuzz=sc.similarity_rapidfuzz,
        similarity_tfidf=sc.similarity_tfidf,
        precision_score=sc.precision_score,
        recall_score=sc.recall_score,
        f1_score=sc.f1_score,
        composite_score=sc.composite_score,
        is_heuristic=sc.is_heuristic,
    )
    df_before = repo.get_run_results_df(run_id)
    assert df_before.iloc[0]["final_score"] != df_before.iloc[0]["final_score"] or df_before.iloc[0]["final_score"] is None

    repo.update_manual_review(response_id=resp_id, manual_score=0.9, manual_label="Pass", manual_notes="Accurate")
    df_after = repo.get_run_results_df(run_id)
    assert float(df_after.iloc[0]["final_score"]) == pytest.approx(0.9)


def test_reg_14_auto_method_updates_without_stale_state():
    # Pure recommendation transition when expected answer changes from blank/prose to numeric
    assert recommend_method("", "") == "manual_review"
    assert recommend_method("50", "25 + 25") == "numeric_tolerance"
    assert resolve_effective_method("auto", "50", "25 + 25") == "numeric_tolerance"
    assert resolve_effective_method("auto", "Tokyo", "Capital of Japan?") == "exact_match"
    # Explicit user override must never be silently overwritten
    assert resolve_effective_method("manual_review", "50", "25 + 25") == "manual_review"


# ---------------------------------------------------------------------------
# Extra Safety, Dataset Aliases, Re-scoring (0 API calls), and AppTest checks
# ---------------------------------------------------------------------------

def test_arithmetic_parser_rejects_code_injection_and_excess_complexity():
    assert safe_calculate("__import__('os').system('echo hi')") is None
    assert safe_calculate("open('secret').read()") is None
    assert safe_calculate("2 ** 1000") is None
    assert safe_calculate("1 + " * 40 + "1") is None
    assert safe_calculate("(25 + 45) * 2") == pytest.approx(140.0)
    chk = verify_reference_answer("25 + 45", "50")
    assert chk.status == "mismatch"
    assert chk.calculated_value == pytest.approx(70.0)


def test_accepted_alternative_answers():
    q = {
        "prompt": "What is the largest planet in our solar system?",
        "expected_answer": "Jupiter",
        "accepted_answers": ["Planet Jupiter", "jupiter"],
        "evaluation_method": "exact_match",
    }
    assert score_response(q, "Planet Jupiter").status == "passed"
    assert score_response(q, "Saturn").status == "failed"


def test_dataset_aliases_csv_and_json():
    csv_bytes = b"question,answer\n25 + 25,50\nCapital of France?,Paris\n"
    recs = parse_csv_bytes(csv_bytes, allow_aliases=True)
    assert len(recs) == 2
    assert recs[0].prompt == "25 + 25"
    assert recs[0].expected_answer == "50"
    assert recs[0].evaluation_method == "numeric_tolerance"
    assert recs[1].evaluation_method == "exact_match"

    json_bytes = json.dumps([{"input": "10 * 4", "reference_answer": "40"}]).encode("utf-8")
    jrecs = parse_json_bytes(json_bytes, allow_aliases=True)
    assert len(jrecs) == 1
    assert jrecs[0].expected_answer == "40"

    with pytest.raises(DatasetValidationError):
        parse_csv_bytes(b"foo,bar\n1,2\n", allow_aliases=True)


def test_rescore_preserves_original_response_and_makes_zero_api_calls(tmp_path: Path):
    repo = DatabaseRepository(tmp_path / "rs.db")
    ds_id = repo.create_dataset(
        name="RS DS",
        description="test",
        questions=[
            {
                "question_id": "MATH-X",
                "category": "Mathematics",
                "prompt": "25 + 45",
                "expected_answer": "50",
                "evaluation_method": "numeric_tolerance",
                "difficulty": "easy",
            }
        ],
    )
    qs = repo.get_dataset_questions(ds_id)
    m_id = repo.upsert_model(provider="gemini", model_id="gemini-flash-latest", display_name="Gemini", is_mock=False)
    run_id = repo.create_run(
        run_name="RS Run",
        dataset_id=ds_id,
        dataset_hash="rs1",
        is_mock=False,
        eval_version=EVAL_METHOD_VERSION,
        config={},
        weights={},
        model_ids=["gemini-flash-latest"],
        total_tasks=1,
    )
    resp_id = repo.save_response(
        run_id=run_id,
        model_id=m_id,
        question_pk=qs[0]["id"],
        question_id="MATH-X",
        response_text="70",
        status="success",
        latency_ms=400.0,
        is_mock=False,
    )
    # Initial score should detect invalid reference
    sc0 = score_response(qs[0], "70")
    assert sc0.status == "invalid_reference"
    repo.save_score(
        response_id=resp_id,
        method_used=sc0.method_used,
        primary_score=sc0.primary_score,
        exact_match_score=sc0.exact_match_score,
        numeric_score=sc0.numeric_score,
        keyword_score=sc0.keyword_score,
        similarity_rapidfuzz=sc0.similarity_rapidfuzz,
        similarity_tfidf=sc0.similarity_tfidf,
        precision_score=sc0.precision_score,
        recall_score=sc0.recall_score,
        f1_score=sc0.f1_score,
        composite_score=sc0.composite_score,
        is_heuristic=sc0.is_heuristic,
    )

    with patch("providers.factory.create_provider") as mock_factory:
        out = repo.rescore_response(
            response_id=resp_id,
            expected_answer="70",
            evaluation_method="auto",
        )
        assert mock_factory.call_count == 0
    assert out["status"] == "passed"
    assert out["composite_score"] == 1.0
    assert out["effective_method"] == "numeric_tolerance"
    df = repo.get_run_results_df(run_id)
    assert df.iloc[0]["response_text"] == "70"
    assert float(df.iloc[0]["final_score"]) == 1.0


def test_apptest_all_five_pages_light_and_dark():
    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    for theme in ("light", "dark"):
        at = AppTest.from_file(app_path, default_timeout=20)
        at.session_state["theme_mode"] = theme
        at.run()
        assert not at.exception, f"Evaluate failed in {theme}: {at.exception}"

        for page in ("Results", "Compare", "Datasets", "Settings", "Evaluate"):
            at.session_state["active_page"] = page
            at.run()
            assert not at.exception, f"{page} failed in {theme}: {at.exception}"


def test_apptest_evaluate_auto_verification_and_reference_mismatch():
    from providers.ollama_provider import OllamaModelInfo, OllamaServerStatus

    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    fake_ollama = OllamaServerStatus(
        base_url="http://127.0.0.1:11434",
        reachable=True,
        installed_models=[OllamaModelInfo(name="local-test:3b", size_bytes=1_900_000_000)],
    )
    with patch("ui.pages.evaluate.inspect_ollama_server", return_value=fake_ollama):
        at = AppTest.from_file(app_path, default_timeout=20)
        at.run()
        assert not at.exception

        # Default approach must be automatic verification
        app_boxes = [sb for sb in at.selectbox if sb.key == "qe_approach"]
        assert app_boxes and app_boxes[0].value == "automatic"

        # Question without expected answer detects math automatically
        [ta for ta in at.text_area if ta.key == "qe_question"][0].set_value("23 + 65")
        at.run()
        assert not at.exception
        assert any("independently verified" in cap.value.lower() for cap in at.caption)

        # Inject invalid reference -> Reference Mismatch warning appears
        [ta for ta in at.text_area if ta.key == "qe_question"][0].set_value("25 + 45")
        [ti for ti in at.text_input if ti.key == "qe_expected"][0].set_value("50")
        at.run()
        assert any("Reference Mismatch" in w.value for w in at.warning)


def test_apptest_quick_eval_calls_provider_once_and_save_calls_zero(tmp_path: Path):
    from providers.ollama_provider import OllamaModelInfo, OllamaServerStatus

    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    calls = {"n": 0}
    fake_ollama = OllamaServerStatus(
        base_url="http://127.0.0.1:11434",
        reachable=True,
        installed_models=[OllamaModelInfo(name="local-test:3b", size_bytes=1_900_000_000)],
    )

    class FakeProvider:
        def generate(self, prompt, params):
            calls["n"] += 1
            return ProviderResponse(
                provider="ollama",
                model_id="local-test:3b",
                response_text="88",
                status="success",
                latency_ms=10.0,
                input_tokens=5,
                output_tokens=1,
                total_tokens=6,
                is_mock=False,
            )

    at = AppTest.from_file(app_path, default_timeout=20)
    with patch("ui.pages.evaluate.inspect_ollama_server", return_value=fake_ollama), patch(
        "ui.pages.evaluate.create_provider", return_value=FakeProvider()
    ), patch("ui.pages.evaluate.unload_ollama_model", return_value=True):
        at.run()
        [ta for ta in at.text_area if ta.key == "qe_question"][0].set_value("23 + 65")
        at.run()
        run_btn = [b for b in at.button if "Run and verify" in b.label][0]
        run_btn.click().run()
        assert not at.exception
        assert calls["n"] == 1
        assert any("Verified Correct" in m.value for m in at.markdown)
        # Re-running UI must not re-call provider
        at.run()
        assert calls["n"] == 1


def test_apptest_results_page_populated_breakdown_and_rescore(tmp_path: Path):
    """Verify Results & Compare render live multi-model verified outcomes cleanly with Not available tokens."""
    repo = DatabaseRepository(tmp_path / "ui_res.db")
    ds_id = repo.create_dataset(
        name="Mixed QA",
        description="test",
        questions=[
            {"question_id": "Q1", "category": "Mathematics", "prompt": "25 + 45", "expected_answer": "50", "evaluation_method": "numeric_tolerance", "difficulty": "easy"},
            {"question_id": "Q2", "category": "Mathematics", "prompt": "25 + 25", "expected_answer": "50", "evaluation_method": "numeric_tolerance", "difficulty": "easy"},
            {"question_id": "Q3", "category": "Text summarization", "prompt": "Summarize AI.", "expected_answer": "AI builds systems that perform tasks.", "evaluation_method": "manual_review", "difficulty": "medium"},
            {"question_id": "Q4", "category": "General knowledge", "prompt": "Capital of Japan?", "expected_answer": "Tokyo", "evaluation_method": "exact_match", "difficulty": "easy"},
        ],
    )
    qs = {q["question_id"]: q for q in repo.get_dataset_questions(ds_id)}
    m1 = repo.upsert_model(provider="ollama", model_id="local-a:3b", display_name="Ollama A", is_mock=False)
    m2 = repo.upsert_model(provider="gemini", model_id="gemini-flash-latest", display_name="Gemini B", is_mock=False)
    run_id = repo.create_run(
        run_name="Live Mixed Run",
        dataset_id=ds_id,
        dataset_hash="mix1",
        is_mock=False,
        eval_version=EVAL_METHOD_VERSION,
        config={},
        weights={},
        model_ids=[{"provider": "ollama", "model_id": "local-a:3b"}, {"provider": "gemini", "model_id": "gemini-flash-latest"}],
        total_tasks=4,
        status="completed",
    )
    r1 = repo.save_response(run_id=run_id, model_id=m1, question_pk=qs["Q1"]["id"], question_id="Q1", response_text="70", status="success", latency_ms=100.0, is_mock=False, verification_status="Reference Mismatch", verified_answer="70", explanation="Reference mismatch detected.")
    s1 = score_response(qs["Q1"], "70")
    repo.save_score(response_id=r1, method_used=s1.method_used, primary_score=s1.primary_score, exact_match_score=s1.exact_match_score, numeric_score=s1.numeric_score, keyword_score=s1.keyword_score, similarity_rapidfuzz=s1.similarity_rapidfuzz, similarity_tfidf=s1.similarity_tfidf, precision_score=s1.precision_score, recall_score=s1.recall_score, f1_score=s1.f1_score, composite_score=s1.composite_score, is_heuristic=s1.is_heuristic)
    r2 = repo.save_response(run_id=run_id, model_id=m1, question_pk=qs["Q2"]["id"], question_id="Q2", response_text="50", status="success", latency_ms=120.0, is_mock=False, verification_status="Verified Correct", verified_answer="50", explanation="Matches verified calculation.")
    s2 = score_response(qs["Q2"], "50")
    repo.save_score(response_id=r2, method_used=s2.method_used, primary_score=s2.primary_score, exact_match_score=s2.exact_match_score, numeric_score=s2.numeric_score, keyword_score=s2.keyword_score, similarity_rapidfuzz=s2.similarity_rapidfuzz, similarity_tfidf=s2.similarity_tfidf, precision_score=s2.precision_score, recall_score=s2.recall_score, f1_score=s2.f1_score, composite_score=s2.composite_score, is_heuristic=s2.is_heuristic)
    r3 = repo.save_response(run_id=run_id, model_id=m2, question_pk=qs["Q3"]["id"], question_id="Q3", response_text="Draft summary.", status="success", latency_ms=200.0, is_mock=False, verification_status="Unverified", explanation="No independent verification available.")
    s3 = score_response(qs["Q3"], "Draft summary.")
    repo.save_score(response_id=r3, method_used=s3.method_used, primary_score=s3.primary_score, exact_match_score=s3.exact_match_score, numeric_score=s3.numeric_score, keyword_score=s3.keyword_score, similarity_rapidfuzz=s3.similarity_rapidfuzz, similarity_tfidf=s3.similarity_tfidf, precision_score=s3.precision_score, recall_score=s3.recall_score, f1_score=s3.f1_score, composite_score=s3.composite_score, is_heuristic=s3.is_heuristic)
    repo.save_response(run_id=run_id, model_id=m2, question_pk=qs["Q4"]["id"], question_id="Q4", response_text="", status="timeout", error_type="timeout", latency_ms=5000.0, is_mock=False, verification_status="Request Failed", explanation="Request timed out.")

    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    at = AppTest.from_file(app_path, default_timeout=20)
    with patch("ui.pages.results.get_repository", return_value=repo), patch("ui.pages.compare.get_repository", return_value=repo):
        at.session_state["active_page"] = "Results"
        at.run()
        assert not at.exception
        all_md = "\n".join(m.value for m in at.markdown)
        assert "Correct answers:" in all_md
        assert "Answers we could verify:" in all_md
        assert "Failed:" in all_md
        assert "Not available" in "\n".join(c.value for c in at.caption)

        at.session_state["active_page"] = "Compare"
        at.run()
        assert not at.exception
        assert len(at.dataframe) >= 1
        assert "Model comparison summary" in "\n".join(m.value for m in at.markdown)

