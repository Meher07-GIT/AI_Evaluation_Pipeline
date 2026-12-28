"""Lightweight, pure scoring metrics for the AI Evaluation Pipeline.

No heavy ML frameworks (PyTorch/TensorFlow/Transformers) are used.
Heuristic metrics (RapidFuzz, TF-IDF cosine, token F1) are useful for rough
overlap checks only and MUST NOT be claimed as measures of factual truth
or general intelligence.
"""

from __future__ import annotations

import difflib
import math
import re
import string
from collections import Counter
from typing import Dict, List, Optional, Sequence, Tuple

_PUNCT_TABLE = str.maketrans("", "", string.punctuation)
_NUMBER_TOKEN = r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?"
_NUMBER_RE = re.compile(_NUMBER_TOKEN)
_FINAL_ANSWER_RE = re.compile(
    rf"(?:final\s+answer|therefore|thus|answer|result|equals|is|=)\s*(?:is|:)?\s*[\$€£]?\s*({_NUMBER_TOKEN})",
    re.IGNORECASE,
)
_WORD_RE = re.compile(r"[a-z0-9]+")
_NEGATION_RE = re.compile(
    r"\b(?:not|never|no|none|neither|nor|isn't|isnt|wasn't|wasnt|aren't|arent|doesn't|doesnt|didn't|didnt|cannot|can't|cant|without|false|wrong)\b",
    re.IGNORECASE,
)


def normalize_text(text: str, *, case_sensitive: bool = False, strip_punct: bool = True) -> str:
    """Normalize whitespace, Unicode dashes, optional casing, and optional punctuation."""
    cleaned = str(text or "").replace("\u2212", "-").strip()
    if strip_punct:
        cleaned = cleaned.translate(_PUNCT_TABLE)
    if not case_sensitive:
        cleaned = cleaned.lower()
    return " ".join(cleaned.split())


def exact_match_score(
    predicted: str,
    expected: str,
    *,
    case_sensitive: bool = False,
    strip_punct: bool = True,
) -> float:
    """Return 1.0 if normalized predicted answer equals expected, else 0.0."""
    pred_norm = normalize_text(predicted, case_sensitive=case_sensitive, strip_punct=strip_punct)
    exp_norm = normalize_text(expected, case_sensitive=case_sensitive, strip_punct=strip_punct)
    if not exp_norm or not pred_norm:
        return 0.0
    return 1.0 if pred_norm == exp_norm else 0.0


def extract_numbers(text: str) -> List[float]:
    """Extract numeric values (handling Unicode minus, commas, signs, decimals, scientific notation).

    Strips unit exponent suffixes like `cm^2` or `m^3` so unit powers are never mistaken for answers.
    """
    if not text:
        return []
    cleaned = str(text).replace("\u2212", "-")
    cleaned = re.sub(r"(?<=[a-zA-Z])\^\s*[-+]?\d+", "", cleaned)
    values: List[float] = []
    for match in _NUMBER_RE.findall(cleaned):
        try:
            values.append(float(match.replace(",", "")))
        except ValueError:
            continue
    return values


def _is_negated_before(text_low: str, start_idx: int) -> bool:
    """Return True if a negation cue appears shortly before `start_idx` in the same clause."""
    window = text_low[max(0, start_idx - 28) : start_idx]
    # Limit check to the current clause (after punctuation/conjunctions)
    for sep in (".", ";", ",", "!", "?", " but ", " while ", " whereas ", " however "):
        if sep in window:
            window = window.rsplit(sep, 1)[-1]
    return _NEGATION_RE.search(window) is not None


def _select_candidate_number(text: str) -> Optional[float]:
    """Select the response's concluded numeric value rather than any incidental number."""
    cleaned = str(text or "").replace("\u2212", "-")
    all_nums = extract_numbers(cleaned)
    if not all_nums:
        return None
    if len(all_nums) == 1:
        return all_nums[0]

    # Prefer the last explicit final-answer / result / '=' expression if present
    explicit = _FINAL_ANSWER_RE.findall(cleaned)
    if explicit:
        try:
            return float(explicit[-1].replace(",", ""))
        except ValueError:
            pass

    # Fallback: last number in the response (conclusion position)
    return all_nums[-1]


def numeric_tolerance_score(
    predicted: str,
    expected: str,
    *,
    tolerance: float = 0.0,
) -> Tuple[float, Optional[float]]:
    """Compare the response's concluded numeric answer against expected within `tolerance`.

    Prevents wrong/contradictory answers that mention the expected number only as an
    intermediate or negated step (e.g., 'Step 1: 18 + 2 = 20. Final answer: 20')
    from falsely scoring 1.0.

    Returns `(score, candidate_number)` where score is `1.0` or `0.0`.
    """
    exp_nums = extract_numbers(expected)
    if not exp_nums:
        return 0.0, None
    target = exp_nums[0]

    pred_str = re.sub(r"(?<=[a-zA-Z])\^\s*[-+]?\d+", "", str(predicted or "").replace("\u2212", "-"))
    candidate = _select_candidate_number(pred_str)
    if candidate is None:
        return 0.0, None

    # Reject explicit negation directly preceding the candidate value (e.g. "not 42")
    match_iter = list(_NUMBER_RE.finditer(pred_str))
    if match_iter:
        # Check the match corresponding to the selected candidate value
        chosen_match = match_iter[-1]
        for m in reversed(match_iter):
            try:
                if abs(float(m.group(0).replace(",", "")) - candidate) <= 1e-12:
                    chosen_match = m
                    break
            except ValueError:
                continue
        if _is_negated_before(pred_str.lower(), chosen_match.start()):
            return 0.0, candidate

    # Reject hedged contradictory "X or Y" answers containing multiple distinct numbers
    distinct_nums = {round(v, 9) for v in extract_numbers(pred_str)}
    if len(distinct_nums) > 1 and re.search(rf"{_NUMBER_TOKEN}\s+or\s+{_NUMBER_TOKEN}", pred_str, re.IGNORECASE):
        return 0.0, candidate

    tol = max(0.0, float(tolerance))
    if abs(candidate - target) <= tol + 1e-12:
        return 1.0, candidate
    return 0.0, candidate


def keyword_match_score(
    predicted: str,
    keywords: Sequence[str],
    *,
    fallback_expected: str = "",
) -> Tuple[float, List[str], List[str]]:
    """Case-insensitive keyword coverage check with local negation awareness.

    Returns `(ratio_0_to_1, matched_keywords, missing_or_negated_keywords)`.
    """
    kw_list = [str(k).strip() for k in (keywords or []) if str(k).strip()]
    if not kw_list and fallback_expected.strip():
        kw_list = [fallback_expected.strip()]
    if not kw_list:
        return 0.0, [], []

    pred_low = str(predicted or "").lower()
    matched: List[str] = []
    missing: List[str] = []
    for kw in kw_list:
        kw_low = kw.lower()
        if len(kw_low) <= 2 and kw_low.isalnum():
            matches = list(re.finditer(rf"(?<![a-z0-9]){re.escape(kw_low)}(?![a-z0-9])", pred_low))
        else:
            matches = list(re.finditer(re.escape(kw_low), pred_low))

        if not matches:
            missing.append(kw)
            continue

        # Accept if at least one occurrence is NOT locally negated (except when the keyword itself is a negation word)
        kw_is_neg = _NEGATION_RE.fullmatch(kw_low) is not None
        if kw_is_neg or any(not _is_negated_before(pred_low, m.start()) for m in matches):
            matched.append(kw)
        else:
            missing.append(kw)

    return round(len(matched) / len(kw_list), 4), matched, missing


def rapidfuzz_similarity(predicted: str, expected: str) -> float:
    """Lightweight lexical similarity [0.0, 1.0] using RapidFuzz (heuristic)."""
    pred = normalize_text(predicted, case_sensitive=False, strip_punct=True)
    exp = normalize_text(expected, case_sensitive=False, strip_punct=True)
    if not pred or not exp:
        return 0.0
    if pred == exp:
        return 1.0
    try:
        from rapidfuzz import fuzz

        return round(float(fuzz.token_set_ratio(pred, exp)) / 100.0, 4)
    except ImportError:
        return round(difflib.SequenceMatcher(None, pred, exp).ratio(), 4)


def tfidf_cosine_similarity(predicted: str, expected: str) -> float:
    """Lightweight TF-IDF cosine similarity [0.0, 1.0] using scikit-learn (heuristic)."""
    pred = str(predicted or "").strip()
    exp = str(expected or "").strip()
    if not pred or not exp:
        return 0.0
    if normalize_text(pred) == normalize_text(exp):
        return 1.0
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        vectorizer = TfidfVectorizer(lowercase=True, token_pattern=r"(?u)\b\w+\b")
        matrix = vectorizer.fit_transform([exp, pred])
        sim = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
        return round(max(0.0, min(1.0, sim)), 4)
    except ValueError:
        return 0.0
    except ImportError:
        return rapidfuzz_similarity(pred, exp)


def token_prf1(predicted: str, expected: str) -> Dict[str, float]:
    """Compute token-level Precision, Recall, and F1 using multiset overlap (heuristic)."""
    pred_tokens = _WORD_RE.findall(str(predicted or "").lower())
    exp_tokens = _WORD_RE.findall(str(expected or "").lower())
    if not pred_tokens or not exp_tokens:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0}

    pred_counts = Counter(pred_tokens)
    exp_counts = Counter(exp_tokens)
    overlap = sum((pred_counts & exp_counts).values())
    if overlap == 0:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0}

    precision = overlap / len(pred_tokens)
    recall = overlap / len(exp_tokens)
    f1 = (2 * precision * recall) / (precision + recall)
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def summarize_latency(latencies_ms: Sequence[float]) -> Dict[str, Optional[float]]:
    """Compute min, avg, median, p95, and max latency in milliseconds."""
    vals = sorted(float(v) for v in latencies_ms if v is not None and math.isfinite(float(v)))
    if not vals:
        return {"count": 0, "min": None, "avg": None, "median": None, "p95": None, "max": None}

    n = len(vals)
    mid = n // 2
    median = vals[mid] if n % 2 == 1 else (vals[mid - 1] + vals[mid]) / 2.0
    p95_idx = min(n - 1, max(0, math.ceil(0.95 * n) - 1))
    return {
        "count": n,
        "min": round(vals[0], 2),
        "avg": round(sum(vals) / n, 2),
        "median": round(median, 2),
        "p95": round(vals[p95_idx], 2),
        "max": round(vals[-1], 2),
    }
