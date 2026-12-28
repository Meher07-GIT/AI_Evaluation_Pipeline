"""Comprehensive unit & adversarial tests for evaluation metrics, weights, and scorer."""

from __future__ import annotations

from evaluation.metrics import (
    exact_match_score,
    extract_numbers,
    keyword_match_score,
    numeric_tolerance_score,
    rapidfuzz_similarity,
    summarize_latency,
    tfidf_cosine_similarity,
    token_prf1,
)
from evaluation.scorer import normalize_weights, score_response


def test_exact_match_normalization_and_empty():
    assert exact_match_score("  Uranus. ", "uranus") == 1.0
    assert exact_match_score("Mars", "Uranus") == 0.0
    assert exact_match_score("BONJOUR", "bonjour", case_sensitive=True) == 0.0
    assert exact_match_score("", "Uranus") == 0.0
    assert exact_match_score("   ", "") == 0.0


def test_numeric_extraction_tolerance_and_unicode_minus():
    assert extract_numbers("The total is 1,275.5 units") == [1275.5]
    assert extract_numbers("Result: \u221218") == [-18.0]
    score, val = numeric_tolerance_score("Approximately 78.52 cm^2", "78.54", tolerance=0.05)
    assert score == 1.0 and val == 78.52
    score_fail, _ = numeric_tolerance_score("Answer is 80", "78.54", tolerance=0.05)
    assert score_fail == 0.0
    score_none, val_none = numeric_tolerance_score("no numbers here", "42", tolerance=0.0)
    assert score_none == 0.0 and val_none is None
    # Equivalent final conclusion with work shown
    s_work, v_work = numeric_tolerance_score("3(18) - 7 = 47, therefore x = 18", "18", tolerance=0.0)
    assert s_work == 1.0 and v_work == 18.0


def test_numeric_rejects_contradictory_negated_and_wrong_final_answer():
    # Wrong final answer even though expected number appeared in step 1
    s1, v1 = numeric_tolerance_score("Step 1: 18 + 2 = 20. Final answer: 20.", "18", tolerance=0.0)
    assert s1 == 0.0 and v1 == 20.0
    # Direct negation
    s2, _ = numeric_tolerance_score("The answer is not 42.", "42", tolerance=0.0)
    assert s2 == 0.0
    # Hedged contradiction ("18 or 20")
    s3, _ = numeric_tolerance_score("It is either 18 or 20.", "18", tolerance=0.0)
    assert s3 == 0.0


def test_keyword_match_word_boundary_and_negation():
    score, matched, missing = keyword_match_score("Bake a cake", ["K"])
    assert score == 0.0 and matched == [] and missing == ["K"]
    score2, matched2, _ = keyword_match_score("The symbol is K.", ["K"])
    assert score2 == 1.0 and matched2 == ["K"]
    # Negated keyword must NOT score full credit
    s_neg, m_neg, miss_neg = keyword_match_score("It was not the Montreal Protocol.", ["Montreal", "Protocol"])
    assert s_neg == 0.0 and m_neg == [] and miss_neg == ["Montreal", "Protocol"]
    # Valid explanatory contrast remains credited
    s_ok, m_ok, _ = keyword_match_score(
        "WHERE filters rows before grouping, while HAVING filters after GROUP BY.",
        ["WHERE", "before", "HAVING", "after", "GROUP BY"],
    )
    assert s_ok == 1.0 and len(m_ok) == 5
    # Keyword that is itself a negation word ("No") still scores 1.0
    s_yesno, _, _ = keyword_match_score("No", ["No"])
    assert s_yesno == 1.0


def test_similarity_and_prf1_boundaries():
    assert rapidfuzz_similarity("SQLite is serverless", "SQLite is serverless") == 1.0
    assert rapidfuzz_similarity("", "SQLite") == 0.0
    assert tfidf_cosine_similarity("alpha beta gamma", "alpha beta gamma") == 1.0
    assert tfidf_cosine_similarity("", "alpha") == 0.0
    assert tfidf_cosine_similarity("!!!", "alpha") == 0.0
    prf = token_prf1("red blue green", "red blue yellow")
    assert round(prf["precision"], 3) == 0.667
    assert round(prf["recall"], 3) == 0.667
    assert round(prf["f1"], 3) == 0.667
    assert token_prf1("", "abc") == {"precision": 0.0, "recall": 0.0, "f1": 0.0}


def test_latency_summary():
    s = summarize_latency([100, 200, 300, 400, 500])
    assert s["min"] == 100.0
    assert s["max"] == 500.0
    assert s["median"] == 300.0
    assert s["avg"] == 300.0
    assert s["p95"] == 500.0
    assert summarize_latency([])["avg"] is None


def test_weight_normalization_heuristic_flags_and_no_wrong_inflation():
    w = normalize_weights({"primary": 2, "keyword": 1, "similarity": 1})
    assert abs(sum(w.values()) - 1.0) < 0.001
    assert w["primary"] == 0.5

    # Exact match: correct = 1.0 (non-heuristic)
    res_em = score_response(
        {"expected_answer": "def", "evaluation_method": "exact_match", "keywords": ["def"]},
        "def",
    )
    assert res_em.is_heuristic is False
    assert res_em.composite_score == 1.0

    # Exact match: wrong/negated answer containing expected keyword MUST score 0.0 composite
    res_wrong = score_response(
        {"expected_answer": "Uranus", "evaluation_method": "exact_match", "keywords": ["Uranus"]},
        "Not Uranus, it is Mars.",
    )
    assert res_wrong.primary_score == 0.0
    assert res_wrong.composite_score == 0.0

    # Numeric wrong answer MUST score 0.0 composite even if digits overlap
    res_num_wrong = score_response(
        {"expected_answer": "18", "evaluation_method": "numeric_tolerance", "numeric_tolerance": 0.0},
        "Step 1: 18 + 2 = 20. Final answer: 20.",
    )
    assert res_num_wrong.primary_score == 0.0
    assert res_num_wrong.composite_score == 0.0

    # Keyword match: all keywords negated -> composite must stay 0.0 (no similarity leak)
    res_kw_neg = score_response(
        {"expected_answer": "Montreal Protocol", "evaluation_method": "keyword_match", "keywords": ["Montreal", "Protocol"]},
        "It was not the Montreal Protocol.",
    )
    assert res_kw_neg.primary_score == 0.0
    assert res_kw_neg.composite_score == 0.0

    # Text similarity MUST be flagged heuristic with disclaimer
    res_sim = score_response(
        {"expected_answer": "Solar panels convert sunlight to electricity.", "evaluation_method": "text_similarity"},
        "Solar panels turn sunlight into power.",
    )
    assert res_sim.is_heuristic is True
    assert "does not" in res_sim.heuristic_note.lower()

    # Manual review stays pending (excluded from finalized scores) until human grades
    res_man = score_response(
        {"expected_answer": "Ref answer", "evaluation_method": "manual_review"},
        "Candidate answer",
    )
    assert res_man.primary_score is None
    assert res_man.composite_score is None
    assert res_man.is_heuristic is True
