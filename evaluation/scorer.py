"""Composite weighted scorer (v2.0.0) with reference validation, alternatives, and contradiction guards."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence

from config import DEFAULT_SCORING_WEIGHTS
from evaluation.arithmetic import ReferenceCheckResult, verify_reference_answer
from evaluation.metrics import (
    _is_negated_before,
    exact_match_score,
    keyword_match_score,
    numeric_tolerance_score,
    rapidfuzz_similarity,
    tfidf_cosine_similarity,
    token_prf1,
)

HEURISTIC_DISCLAIMER = (
    "Heuristic score (lexical/token overlap). Text similarity alone does NOT "
    "measure factual correctness, reasoning quality, or intelligence."
)


@dataclass
class ScoreResult:
    method_used: str
    primary_score: Optional[float]
    exact_match_score: float
    numeric_score: Optional[float]
    keyword_score: float
    similarity_rapidfuzz: float
    similarity_tfidf: float
    precision_score: float
    recall_score: float
    f1_score: float
    composite_score: Optional[float]
    is_heuristic: bool
    status: str = "failed"  # passed | failed | partial | pending_review | invalid_reference | empty_response
    heuristic_note: str = ""
    matched_keywords: List[str] = field(default_factory=list)
    missing_keywords: List[str] = field(default_factory=list)
    extracted_number: Optional[float] = None
    reference_check: Optional[ReferenceCheckResult] = None
    contradiction_detected: bool = False
    matched_reference: Optional[str] = None


def normalize_weights(weights: Optional[Mapping[str, float]] = None) -> Dict[str, float]:
    """Ensure configurable scoring weights are non-negative and sum to 1.0."""
    raw = dict(DEFAULT_SCORING_WEIGHTS)
    if weights:
        for key in ("primary", "keyword", "similarity"):
            if key in weights and weights[key] is not None:
                raw[key] = max(0.0, float(weights[key]))
    total = sum(raw.values())
    if total <= 0:
        return dict(DEFAULT_SCORING_WEIGHTS)
    return {k: round(v / total, 4) for k, v in raw.items()}


def _has_contradiction_with_expected(response_text: str, expected_text: str) -> bool:
    """Detect responses that contain the expected phrase while negating it (e.g. 'is not Paris')."""
    resp_low = str(response_text or "").lower()
    exp_low = str(expected_text or "").strip().lower()
    if not resp_low or not exp_low or len(exp_low) > 60:
        return False
    idx = resp_low.find(exp_low)
    if idx < 0:
        return False
    return _is_negated_before(resp_low, idx)


def _all_reference_candidates(expected: str, accepted_answers: Optional[Sequence[str]]) -> List[str]:
    candidates = [expected.strip()] if expected.strip() else []
    for alt in accepted_answers or []:
        s = str(alt).strip()
        if s and s.lower() not in {c.lower() for c in candidates}:
            candidates.append(s)
    return candidates


def score_response(
    question: Mapping[str, Any],
    response_text: str,
    *,
    weights: Optional[Mapping[str, float]] = None,
    method_override: Optional[str] = None,
) -> ScoreResult:
    """Evaluate one AI response against a reference answer with full honesty checks."""
    w = normalize_weights(weights)
    expected = str(question.get("expected_answer", "")).strip()
    prompt_text = str(question.get("prompt", "")).strip()
    accepted = question.get("accepted_answers") or []
    if isinstance(accepted, str):
        accepted = [a.strip() for a in accepted.split("|") if a.strip()]

    method = str(method_override or question.get("evaluation_method", "text_similarity")).strip().lower()
    keywords = question.get("keywords") or []
    tolerance = float(question.get("numeric_tolerance", 0.0) or 0.0)
    candidates = _all_reference_candidates(expected, accepted)

    # 1. Independently validate simple arithmetic reference answers before grading the model
    ref_check: Optional[ReferenceCheckResult] = None
    if prompt_text and expected and method in ("numeric_tolerance", "exact_match"):
        ref_check = verify_reference_answer(prompt_text, expected, tolerance=tolerance)
        if ref_check.status == "mismatch":
            return ScoreResult(
                method_used=method,
                primary_score=None,
                exact_match_score=0.0,
                numeric_score=None,
                keyword_score=0.0,
                similarity_rapidfuzz=0.0,
                similarity_tfidf=0.0,
                precision_score=0.0,
                recall_score=0.0,
                f1_score=0.0,
                composite_score=None,
                is_heuristic=False,
                status="invalid_reference",
                heuristic_note=ref_check.explanation,
                reference_check=ref_check,
            )

    # 2. Empty response check (never conflate with valid partial answer)
    if not str(response_text or "").strip():
        return ScoreResult(
            method_used=method,
            primary_score=0.0 if method != "manual_review" else None,
            exact_match_score=0.0,
            numeric_score=0.0 if method == "numeric_tolerance" else None,
            keyword_score=0.0,
            similarity_rapidfuzz=0.0,
            similarity_tfidf=0.0,
            precision_score=0.0,
            recall_score=0.0,
            f1_score=0.0,
            composite_score=0.0 if method != "manual_review" else None,
            is_heuristic=(method in ("keyword_match", "text_similarity", "manual_review")),
            status="empty_response",
            heuristic_note="The model returned an empty response.",
            reference_check=ref_check,
        )

    # 3. Compute exact-match across primary + accepted alternative answers
    best_em = 0.0
    matched_ref: Optional[str] = None
    for cand in candidates:
        s = exact_match_score(response_text, cand)
        if s > best_em:
            best_em = s
            matched_ref = cand

    kw_score, matched, missing = keyword_match_score(
        response_text,
        keywords,
        fallback_expected=expected,
    )
    rf_sim = rapidfuzz_similarity(response_text, expected)
    tfidf_sim = tfidf_cosine_similarity(response_text, expected)
    prf = token_prf1(response_text, expected)
    avg_sim = round((rf_sim + tfidf_sim) / 2.0, 4)

    contradiction = _has_contradiction_with_expected(response_text, expected)

    num_score: Optional[float] = None
    extracted_num: Optional[float] = None
    if method == "numeric_tolerance":
        best_num = 0.0
        for cand in candidates:
            ns, ex_n = numeric_tolerance_score(response_text, cand, tolerance=tolerance)
            if extracted_num is None:
                extracted_num = ex_n
            if ns > best_num:
                best_num = ns
                extracted_num = ex_n
                matched_ref = cand
        num_score = best_num

    is_heuristic = False
    heuristic_note = ""
    primary: Optional[float]
    status: str

    if method == "exact_match":
        primary = 0.0 if contradiction else best_em
        is_heuristic = False
        status = "passed" if primary == 1.0 else "failed"
    elif method == "numeric_tolerance":
        primary = num_score if num_score is not None else 0.0
        is_heuristic = False
        status = "passed" if primary == 1.0 else "failed"
    elif method == "keyword_match":
        primary = 0.0 if contradiction else kw_score
        is_heuristic = True
        heuristic_note = (
            "Partial heuristic: checks presence of required keywords (with local negation awareness), "
            "not full factual correctness."
        )
        status = "passed" if primary >= 0.80 else ("partial" if primary >= 0.40 else "failed")
    elif method == "text_similarity":
        if contradiction:
            primary = 0.0
            status = "failed"
            heuristic_note = (
                "Possible contradiction detected containing the expected phrase; "
                "automatic correctness withheld. Manual review recommended."
            )
        else:
            primary = avg_sim
            status = "passed" if primary >= 0.80 else ("partial" if primary >= 0.40 else "failed")
            heuristic_note = HEURISTIC_DISCLAIMER
        is_heuristic = True
    elif method == "manual_review":
        primary = None
        is_heuristic = True
        status = "pending_review"
        heuristic_note = (
            "Awaiting manual human review. Shown similarity/keyword values are heuristic previews only."
        )
    else:
        primary = 0.0 if contradiction else avg_sim
        is_heuristic = True
        status = "passed" if primary >= 0.80 else ("partial" if primary >= 0.40 else "failed")
        heuristic_note = HEURISTIC_DISCLAIMER

    # Compute weighted composite score strictly preventing wrong/contradictory inflation
    if primary is None:
        composite: Optional[float] = None
    elif method in ("exact_match", "numeric_tolerance"):
        composite = 1.0 if primary == 1.0 else 0.0
    elif contradiction or (method == "keyword_match" and primary == 0.0):
        composite = 0.0
    else:
        composite = round(
            (w["primary"] * primary) + (w["keyword"] * kw_score) + (w["similarity"] * avg_sim),
            4,
        )
        composite = max(0.0, min(1.0, composite))

    return ScoreResult(
        method_used=method,
        primary_score=round(primary, 4) if primary is not None else None,
        exact_match_score=best_em,
        numeric_score=num_score,
        keyword_score=kw_score,
        similarity_rapidfuzz=rf_sim,
        similarity_tfidf=tfidf_sim,
        precision_score=prf["precision"],
        recall_score=prf["recall"],
        f1_score=prf["f1"],
        composite_score=composite,
        is_heuristic=is_heuristic,
        status=status,
        heuristic_note=heuristic_note,
        matched_keywords=matched,
        missing_keywords=missing,
        extracted_number=extracted_num,
        reference_check=ref_check,
        contradiction_detected=contradiction,
        matched_reference=matched_ref,
    )
