"""Unit tests for deterministic score explanations, method recommender, and content-hash dedupe."""

from __future__ import annotations

import json

import pytest

from database.repository import DatabaseError, DatabaseRepository
from evaluation.explain import (
    PARTIAL_THRESHOLD,
    PASS_THRESHOLD,
    explain_request_error,
    explain_score,
    recommend_method,
)
from evaluation.scorer import score_response


def test_recommend_method_by_answer_shape():
    assert recommend_method("252") == "numeric_tolerance"
    assert recommend_method("$60.50") == "numeric_tolerance"
    assert recommend_method("Uranus") == "exact_match"
    assert recommend_method("Montreal Protocol") == "exact_match"
    assert recommend_method("WHERE filters before grouping, HAVING filters after") == "keyword_match"
    assert recommend_method("") == "manual_review"
    long_ans = " ".join(["word"] * 40)
    assert recommend_method(long_ans) == "manual_review"


def test_explain_exact_match_and_numeric_mismatch():
    sc_ok = score_response(
        {"expected_answer": "Uranus", "evaluation_method": "exact_match"},
        "uranus.",
    )
    e_ok = explain_score(method_used="exact_match", expected_answer="Uranus", response_text="uranus.", score_result=sc_ok)
    assert e_ok.status == "Passed"
    assert "matches" in e_ok.why.lower() and "normaliz" in e_ok.why.lower()

    sc_bad = score_response(
        {"expected_answer": "252", "evaluation_method": "numeric_tolerance", "numeric_tolerance": 0.0},
        "The answer is 245.",
    )
    e_bad = explain_score(method_used="numeric_tolerance", expected_answer="252", response_text="The answer is 245.", score_result=sc_bad)
    assert e_bad.status == "Failed"
    assert "252" in e_bad.why and "245" in e_bad.why


def test_explain_keyword_partial_similarity_and_manual_review():
    sc_kw = score_response(
        {"expected_answer": "a b c d e f", "evaluation_method": "keyword_match", "keywords": ["a", "b", "c", "d", "e", "f"]},
        "a b c d",
    )
    e_kw = explain_score(method_used="keyword_match", expected_answer="a b c d e f", response_text="a b c d", score_result=sc_kw)
    assert e_kw.status == "Partial match"
    assert "4 of 6" in e_kw.why
    assert e_kw.recommend_manual_review is True

    sc_sim = score_response(
        {"expected_answer": "Solar panels turn sunlight into electricity cheaply.", "evaluation_method": "text_similarity"},
        "Photovoltaic cells convert solar rays to power at low cost.",
    )
    e_sim = explain_score(
        method_used="text_similarity",
        expected_answer="Solar panels turn sunlight into electricity cheaply.",
        response_text="Photovoltaic cells convert solar rays to power at low cost.",
        score_result=sc_sim,
    )
    assert "does not prove factual correctness" in e_sim.why.lower()
    assert PASS_THRESHOLD == 0.80 and PARTIAL_THRESHOLD == 0.40

    sc_man = score_response({"expected_answer": "Ref", "evaluation_method": "manual_review"}, "Draft response")
    e_man = explain_score(method_used="manual_review", expected_answer="Ref", response_text="Draft response", score_result=sc_man)
    assert e_man.status == "Needs manual review"


def test_explain_request_errors_are_not_wrong_answers():
    e_to = explain_request_error("timeout")
    assert e_to.status == "Request failed"
    assert "timed out" in e_to.why.lower()
    assert e_to.scoring_category == "Request reliability"

    e_cancel = explain_request_error("cancelled")
    assert e_cancel.status == "Cancelled"


def test_renamed_identical_colab_import_blocked_by_content_hash(temp_repo: DatabaseRepository):
    ds_id = temp_repo.list_datasets()[0]["id"]
    q = temp_repo.get_dataset_questions(ds_id)[0]
    m_pk = temp_repo.upsert_model(provider="mock", model_id="mock-strict-v1", display_name="Mock Strict", is_mock=True)
    run_id = temp_repo.create_run(
        run_name="Original Colab Run #2",
        dataset_id=ds_id,
        dataset_hash="same-ds-hash",
        is_mock=True,
        total_tasks=1,
        status="completed",
        started_at="2026-12-27T10:00:00+00:00",
    )
    temp_repo.save_response(
        run_id=run_id,
        model_id=m_pk,
        question_pk=q["id"],
        question_id=q["question_id"],
        response_text="Exact identical response text",
        status="success",
        latency_ms=100.0,
        is_mock=True,
    )
    exported = json.loads(temp_repo.export_run_json_bytes(run_id).decode("utf-8"))
    # Rename & change timestamp to simulate accidental duplicate re-upload (e.g., Run #3)
    exported["run"]["run_name"] = "Renamed Duplicate Run #3"
    exported["run"]["started_at"] = "2026-12-27T11:30:00+00:00"
    with pytest.raises(DatabaseError, match="identical responses already exist"):
        temp_repo.import_run_payload(exported)

