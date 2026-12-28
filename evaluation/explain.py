"""Deterministic, plain-English score explanations and evaluation method selection.

Never calls an external AI API. Every sentence is derived strictly from the
actual evaluator output, reference validation check, or provider error metadata.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional

from evaluation.arithmetic import extract_arithmetic_expression, format_clean_number, safe_calculate
from evaluation.metrics import extract_numbers
from evaluation.scorer import ScoreResult

PASS_THRESHOLD: float = 0.80
PARTIAL_THRESHOLD: float = 0.40

SCORING_CATEGORY_LABELS = {
    "exact_match": "Deterministic correctness",
    "numeric_tolerance": "Deterministic correctness",
    "keyword_match": "Keyword coverage (partial heuristic)",
    "text_similarity": "Heuristic similarity (not factual truth)",
    "manual_review": "Human-reviewed correctness",
}

METHOD_PLAIN_LABELS = {
    "auto": "Auto (recommended)",
    "exact_match": "Exact match",
    "numeric_tolerance": "Numeric comparison",
    "keyword_match": "Keyword matching",
    "text_similarity": "Text similarity (heuristic)",
    "manual_review": "Manual review",
}


@dataclass(frozen=True)
class ExplainedResult:
    status: str  # Passed | Failed | Partial match | Needs manual review | Reference mismatch | Empty response | Request failed | Cancelled
    status_tone: str  # ok | err | warn
    scoring_category: str
    why: str
    recommend_manual_review: bool = False


def recommend_method(expected_answer: str, question: str = "") -> str:
    """Choose the best default evaluation method from question and expected answer."""
    text = str(expected_answer or "").strip()
    if not text:
        return "manual_review"

    # If the question itself is a simple arithmetic expression, prefer numeric comparison
    expr = extract_arithmetic_expression(question)
    if expr and safe_calculate(expr) is not None:
        return "numeric_tolerance"

    # Pure numeric reference (handles "$60.50", "50", "1,275", "50.0", "−18")
    cleaned_num = text.replace("$", "").replace("€", "").replace("£", "").replace(",", "").replace("%", "").replace("\u2212", "-").strip()
    if cleaned_num:
        nums = extract_numbers(cleaned_num)
        if len(nums) == 1 and len(cleaned_num.split()) == 1:
            return "numeric_tolerance"

    words = text.split()
    if len(words) <= 2 and "\n" not in text:
        return "exact_match"
    if len(words) <= 8 and "\n" not in text:
        return "keyword_match"
    if len(words) <= 28 and "\n" not in text:
        return "text_similarity"
    return "manual_review"


def resolve_effective_method(selected_method: str, expected_answer: str, question: str = "") -> str:
    """Resolve `auto` to the recommended method; preserve explicit user overrides."""
    choice = str(selected_method or "auto").strip().lower()
    if choice == "auto":
        return recommend_method(expected_answer, question=question)
    return choice


def explain_request_error(status: str, error_type: Optional[str] = None, error_message: Optional[str] = None) -> ExplainedResult:
    """Explain request failures and cancellations separately from model correctness."""
    low = (error_type or status or "").lower()
    if low == "cancelled":
        return ExplainedResult(
            status="Cancelled",
            status_tone="warn",
            scoring_category="Request reliability",
            why="This evaluation was cancelled before a response was collected.",
        )
    if low == "timeout":
        return ExplainedResult(
            status="Request failed",
            status_tone="err",
            scoring_category="Request reliability",
            why="The request timed out before an answer was received.",
        )
    if low == "quota_exceeded":
        return ExplainedResult(
            status="Request failed",
            status_tone="err",
            scoring_category="Request reliability",
            why="The free-tier API quota was exhausted. Further requests to this provider were stopped.",
        )
    if low == "rate_limited":
        return ExplainedResult(
            status="Request failed",
            status_tone="err",
            scoring_category="Request reliability",
            why="The provider rate limit was reached. Wait briefly or increase the delay between requests.",
        )
    if low == "auth_error":
        return ExplainedResult(
            status="Request failed",
            status_tone="err",
            scoring_category="Request reliability",
            why="Authentication failed. Check that GEMINI_API_KEY is configured and valid in Settings.",
        )
    if low == "model_unavailable":
        return ExplainedResult(
            status="Request failed",
            status_tone="err",
            scoring_category="Request reliability",
            why="The selected model is unavailable or not enabled on your free-tier project.",
        )
    if low == "network_error":
        return ExplainedResult(
            status="Request failed",
            status_tone="err",
            scoring_category="Request reliability",
            why="A network error prevented reaching the provider endpoint.",
        )
    detail = f" ({error_message[:140]})" if error_message else ""
    return ExplainedResult(
        status="Request failed",
        status_tone="err",
        scoring_category="Request reliability",
        why=f"The request could not be completed{detail}. This is not counted as an incorrect model answer.",
    )


def explain_score(
    *,
    method_used: str,
    expected_answer: str,
    response_text: str,
    score_result: Optional[ScoreResult] = None,
    score_row: Optional[Mapping[str, Any]] = None,
    numeric_tolerance: float = 0.0,
) -> ExplainedResult:
    """Build a deterministic status label and plain-English explanation from evaluator output."""
    method = str(method_used or "text_similarity").strip().lower()
    category = SCORING_CATEGORY_LABELS.get(method, "Heuristic similarity (not factual truth)")

    if score_result is not None:
        if score_result.status == "invalid_reference" and score_result.reference_check is not None:
            return ExplainedResult(
                status="Reference mismatch",
                status_tone="warn",
                scoring_category="Reference validation",
                why=score_result.reference_check.explanation,
                recommend_manual_review=False,
            )
        if score_result.status == "empty_response":
            return ExplainedResult(
                status="Empty response",
                status_tone="err",
                scoring_category=category,
                why="The model returned an empty response, so it could not satisfy the question.",
            )
        primary = score_result.primary_score
        composite = score_result.composite_score
        matched = list(score_result.matched_keywords)
        missing = list(score_result.missing_keywords)
        extracted_num = score_result.extracted_number
        sim_rf = score_result.similarity_rapidfuzz
        sim_tf = score_result.similarity_tfidf
        contradiction = score_result.contradiction_detected
        manual_score = None
        manual_label = None
    elif score_row is not None:
        primary = score_row.get("primary_score")
        composite = score_row.get("composite_score")
        matched = []
        missing = []
        extracted_num = None
        sim_rf = score_row.get("similarity_rapidfuzz")
        sim_tf = score_row.get("similarity_tfidf")
        contradiction = False
        manual_score = score_row.get("manual_score")
        manual_label = score_row.get("manual_label")
        if manual_score != manual_score:
            manual_score = None
        if primary != primary:
            primary = None
        if composite != composite:
            composite = None
    else:
        return ExplainedResult(
            status="Needs manual review",
            status_tone="warn",
            scoring_category="Human-reviewed correctness",
            why="No expected answer was provided, so this response requires manual review.",
            recommend_manual_review=True,
        )

    if manual_score is not None:
        lbl = str(manual_label or "").strip()
        if lbl.lower() == "pass" or float(manual_score) >= PASS_THRESHOLD:
            st_lbl, tone = "Passed", "ok"
        elif lbl.lower() == "partial" or float(manual_score) >= PARTIAL_THRESHOLD:
            st_lbl, tone = "Partial match", "warn"
        else:
            st_lbl, tone = "Failed", "err"
        return ExplainedResult(
            status=st_lbl,
            status_tone=tone,
            scoring_category="Human-reviewed correctness",
            why=f"A human reviewer assigned {float(manual_score) * 100:.0f}% ({lbl or st_lbl}).",
        )

    if method == "manual_review":
        return ExplainedResult(
            status="Needs manual review",
            status_tone="warn",
            scoring_category=category,
            why="This response requires manual review before a final correctness score can be assigned.",
            recommend_manual_review=True,
        )

    if not str(response_text or "").strip():
        return ExplainedResult(
            status="Empty response",
            status_tone="err",
            scoring_category=category,
            why="The model returned an empty response.",
        )

    if contradiction:
        return ExplainedResult(
            status="Failed",
            status_tone="err",
            scoring_category=category,
            why=(
                "This response contains a possible contradiction or negation of the expected phrase, "
                "so full correctness was withheld. Review manually if needed."
            ),
            recommend_manual_review=True,
        )

    if method == "exact_match":
        if primary == 1.0:
            return ExplainedResult(
                status="Passed",
                status_tone="ok",
                scoring_category=category,
                why="The model's answer matches the expected answer after normalizing case, spaces, and punctuation.",
            )
        return ExplainedResult(
            status="Failed",
            status_tone="err",
            scoring_category=category,
            why=f"The expected answer was '{expected_answer}', but the model returned '{str(response_text).strip()[:120]}'.",
        )

    if method == "numeric_tolerance":
        exp_nums = extract_numbers(expected_answer)
        exp_str = format_clean_number(exp_nums[0]) if exp_nums else str(expected_answer)
        got_num = extracted_num
        if got_num is None:
            pred_nums = extract_numbers(response_text)
            got_num = pred_nums[-1] if pred_nums else None
        if primary == 1.0:
            tol_note = f" (within tolerance of {numeric_tolerance:g})" if numeric_tolerance > 0 else ""
            return ExplainedResult(
                status="Passed",
                status_tone="ok",
                scoring_category=category,
                why=f"Both numerical answers are equal ({exp_str}){tol_note}.",
            )
        if got_num is None:
            return ExplainedResult(
                status="Failed",
                status_tone="err",
                scoring_category=category,
                why=f"The expected numerical answer was {exp_str}, but no numeric value was found in the response.",
            )
        return ExplainedResult(
            status="Failed",
            status_tone="err",
            scoring_category=category,
            why=f"The expected answer was {exp_str}, but the model returned {format_clean_number(got_num)}.",
        )

    if method == "keyword_match":
        score_val = float(primary if primary is not None else 0.0)
        total_kw = len(matched) + len(missing)
        if total_kw > 0:
            detail = f"The response matched {len(matched)} of {total_kw} expected keywords."
            if missing:
                detail += f" Missing or negated: {', '.join(missing[:6])}."
        else:
            detail = f"Keyword coverage score was {score_val * 100:.0f}%."
        detail += " Keyword coverage alone does not prove factual correctness."
        if score_val >= PASS_THRESHOLD:
            return ExplainedResult(status="Passed", status_tone="ok", scoring_category=category, why=detail, recommend_manual_review=bool(missing))
        if score_val >= PARTIAL_THRESHOLD:
            return ExplainedResult(status="Partial match", status_tone="warn", scoring_category=category, why=detail, recommend_manual_review=True)
        return ExplainedResult(status="Failed", status_tone="err", scoring_category=category, why=detail, recommend_manual_review=True)

    sim_val = float(primary if primary is not None else (composite if composite is not None else 0.0))
    rf_txt = f"{float(sim_rf) * 100:.0f}%" if sim_rf is not None else "N/A"
    tf_txt = f"{float(sim_tf) * 100:.0f}%" if sim_tf is not None else "N/A"
    base_msg = (
        f"The answer used {'similar' if sim_val >= PASS_THRESHOLD else 'different'} wording from the reference "
        f"(RapidFuzz {rf_txt}, TF-IDF {tf_txt}). Similarity alone does not prove factual correctness."
    )
    if sim_val >= PASS_THRESHOLD:
        return ExplainedResult(status="Passed", status_tone="ok", scoring_category=category, why=base_msg)
    if sim_val >= PARTIAL_THRESHOLD:
        return ExplainedResult(
            status="Partial match",
            status_tone="warn",
            scoring_category=category,
            why=base_msg + " Review manually to verify meaning.",
            recommend_manual_review=True,
        )
    return ExplainedResult(
        status="Failed",
        status_tone="err",
        scoring_category=category,
        why=base_msg + " A valid paraphrase can still score low; manual review is recommended.",
        recommend_manual_review=True,
    )
