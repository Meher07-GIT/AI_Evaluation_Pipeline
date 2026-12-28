"""Deterministic, explainable Best-Model Recommendation Engine.

Guarantees:
- Zero extra API calls (purely computed from real SQLite evaluation rows).
- Never treats missing correctness as 0% accuracy.
- Never mixes AI Judge scores or heuristic similarity into verified accuracy.
- Reports "No reliable winner" honestly when verified evidence is insufficient.
- Detects and displays ties transparently.
- Never claims universal superiority from a small benchmark.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple

import pandas as pd

RANKING_PRIORITIES: Dict[str, Dict[str, float]] = {
    "Balanced": {"accuracy": 0.50, "speed": 0.25, "reliability": 0.25},
    "Accuracy first": {"accuracy": 0.75, "speed": 0.10, "reliability": 0.15},
    "Speed first": {"accuracy": 0.25, "speed": 0.60, "reliability": 0.15},
    "Reliability first": {"accuracy": 0.25, "speed": 0.15, "reliability": 0.60},
    "Local execution preferred": {"accuracy": 0.50, "speed": 0.25, "reliability": 0.25},
    "Local and private operation": {"accuracy": 0.50, "speed": 0.25, "reliability": 0.25},
}

TIE_EPSILON = 0.005


@dataclass
class RecommendationResult:
    has_winner: bool
    winner_label: str
    is_tie: bool
    tied_models: List[str] = field(default_factory=list)
    reason: str = ""
    formula_text: str = ""
    weights_used: Dict[str, float] = field(default_factory=dict)
    highest_accuracy: Optional[str] = None
    fastest_model: Optional[str] = None
    most_reliable: Optional[str] = None
    best_local: Optional[str] = None
    category_winners: Dict[str, str] = field(default_factory=dict)
    ranked_table: List[Dict[str, Any]] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)


def normalize_priority_weights(weights: Mapping[str, float]) -> Dict[str, float]:
    raw = {
        "accuracy": max(0.0, float(weights.get("accuracy", 0.5))),
        "speed": max(0.0, float(weights.get("speed", 0.25))),
        "reliability": max(0.0, float(weights.get("reliability", 0.25))),
    }
    total = sum(raw.values())
    if total <= 0:
        return {"accuracy": 0.50, "speed": 0.25, "reliability": 0.25}
    return {k: round(v / total, 4) for k, v in raw.items()}


def _pick_leaders(rows: List[Dict[str, Any]], key: str, *, higher_is_better: bool = True) -> List[str]:
    valid = [r for r in rows if r.get(key) is not None]
    if not valid:
        return []
    best = max(r[key] for r in valid) if higher_is_better else min(r[key] for r in valid)
    return [r["model"] for r in valid if abs(float(r[key]) - float(best)) <= 1e-6]


def recommend_models(
    summary_df: pd.DataFrame,
    raw_df: Optional[pd.DataFrame] = None,
    *,
    priority: str = "Balanced",
    custom_weights: Optional[Mapping[str, float]] = None,
    min_verified_questions: int = 1,
) -> RecommendationResult:
    """Compute explainable, strictly grounded model recommendations from actual metrics."""
    if summary_df.empty:
        return RecommendationResult(
            has_winner=False,
            winner_label="No reliable winner",
            is_tie=False,
            reason="No evaluation data is available yet.",
        )

    w_raw = custom_weights if custom_weights is not None else RANKING_PRIORITIES.get(priority, RANKING_PRIORITIES["Balanced"])
    w = normalize_priority_weights(w_raw)
    formula_text = (
        f"Score = {w['accuracy']*100:.0f}% × Verified Accuracy "
        f"+ {w['speed']*100:.0f}% × Normalized Speed (min_latency / latency) "
        f"+ {w['reliability']*100:.0f}% × Completion Rate (re-normalized if a metric is unavailable)."
    )

    records: List[Dict[str, Any]] = []
    for _, r in summary_df.iterrows():
        # Prefer common independently verified questions when provided (fair multi-model comparison)
        if "common_verified_total" in r and int(r.get("common_verified_total", 0)) > 0:
            v_ok = int(r.get("common_verified_correct", r.get("verified_correct", 0)))
            v_tot = int(r.get("common_verified_total", 0))
            v_bad = max(0, v_tot - v_ok)
            used_common = True
        else:
            v_ok = int(r.get("verified_correct", 0))
            v_bad = int(r.get("verified_incorrect", 0))
            v_tot = v_ok + v_bad
            used_common = False
        inc = int(r.get("incomplete", 0))
        fail = int(r.get("failed", 0))
        comp_ok = int(r.get("completed_ok", 0))
        attempted = max(1, comp_ok + inc + fail)
        lat_val = r.get("avg_latency_ms")
        lat_ms = float(lat_val) if (lat_val is not None and not pd.isna(lat_val) and float(lat_val) > 0) else None
        acc = (v_ok / v_tot) if v_tot >= min_verified_questions else None
        rel = comp_ok / attempted
        planned = int(r.get("planned_total", attempted))
        cov = ((int(r.get("verified_correct", 0)) + int(r.get("verified_incorrect", 0))) / planned) if planned > 0 else 0.0
        records.append(
            {
                "model": str(r["model_display_name"]),
                "provider": str(r.get("provider", "")).lower(),
                "verified_correct": v_ok,
                "verified_incorrect": v_bad,
                "verified_total": v_tot,
                "used_common": used_common,
                "coverage": cov,
                "accuracy": acc,
                "latency_ms": lat_ms,
                "reliability": rel,
                "planned": planned,
            }
        )

    # Filter strictly to local models if user picked a local priority
    is_local_pref = priority in ("Local and private operation", "Local execution preferred")
    candidate_pool = [x for x in records if x["provider"] == "ollama"] if is_local_pref else list(records)
    limitations: List[str] = []
    if is_local_pref and not candidate_pool:
        return RecommendationResult(
            has_winner=False,
            winner_label="No local model evaluated",
            is_tie=False,
            reason="No local Ollama models were included in this evaluation run.",
            formula_text=formula_text,
            weights_used=w,
        )

    # Individual leaders (computed honestly across available valid values)
    acc_leaders = _pick_leaders(records, "accuracy", higher_is_better=True)
    spd_leaders = _pick_leaders(records, "latency_ms", higher_is_better=False)
    rel_leaders = _pick_leaders(records, "reliability", higher_is_better=True)
    local_pool = [x for x in records if x["provider"] == "ollama"]
    local_best_list = _pick_leaders(local_pool, "accuracy", higher_is_better=True) or _pick_leaders(local_pool, "reliability", higher_is_better=True)

    # Category winners strictly on independently verified items
    cat_winners: Dict[str, str] = {}
    if raw_df is not None and not raw_df.empty and "display_status" in raw_df.columns:
        ver_df = raw_df[raw_df["display_status"].isin(["Verified Correct", "Verified Incorrect"])]
        for cat_name, grp in ver_df.groupby("category"):
            c_rows = []
            for m_name, m_grp in grp.groupby("model_display_name"):
                ok_c = int((m_grp["display_status"] == "Verified Correct").sum())
                c_rows.append({"model": str(m_name), "acc": ok_c / len(m_grp)})
            winners = _pick_leaders(c_rows, "acc", higher_is_better=True)
            if winners:
                cat_winners[str(cat_name)] = "Tie: " + ", ".join(winners) if len(winners) > 1 else winners[0]

    # Guard: require at least 1 model with verified accuracy (never hide weak coverage)
    any_verified = any(x["accuracy"] is not None for x in candidate_pool)
    if not any_verified:
        return RecommendationResult(
            has_winner=False,
            winner_label="No reliable overall recommendation",
            is_tie=False,
            reason=(
                "No reliable overall recommendation is available. "
                "More comparable or independently verified responses are required."
            ),
            formula_text=formula_text,
            weights_used=w,
            highest_accuracy=None,
            fastest_model=", ".join(spd_leaders) if spd_leaders else None,
            most_reliable=", ".join(rel_leaders) if rel_leaders else None,
            best_local=", ".join(local_best_list) if local_best_list else None,
            category_winners=cat_winners,
            limitations=["Missing verified accuracy is never treated as 0%."],
        )

    # Compute normalized weighted score using only available comparable metrics
    lat_vals = [x["latency_ms"] for x in candidate_pool if x["latency_ms"] is not None]
    min_lat = min(lat_vals) if lat_vals else None

    ranked: List[Dict[str, Any]] = []
    for x in candidate_pool:
        parts: List[Tuple[str, float, float]] = []
        if x["accuracy"] is not None:
            parts.append(("accuracy", w["accuracy"], x["accuracy"]))
        if x["latency_ms"] is not None and min_lat is not None:
            parts.append(("speed", w["speed"], min(1.0, min_lat / x["latency_ms"])))
        parts.append(("reliability", w["reliability"], x["reliability"]))

        w_sum = sum(pw for _, pw, _ in parts)
        score = (sum(pw * pv for _, pw, pv in parts) / w_sum) if w_sum > 0 else 0.0
        ranked.append(
            {
                "Model": x["model"],
                "Priority Index (0-100)": round(score * 100.0, 1),
                "Verified Accuracy": f"{x['accuracy']*100:.1f}% ({x['verified_correct']}/{x['verified_total']})" if x["accuracy"] is not None else "Unavailable",
                "Coverage": f"{x['coverage']*100:.0f}%",
                "Avg. Time": f"{x['latency_ms']/1000.0:.2f} s" if x["latency_ms"] is not None else "N/A",
                "Completion Rate": f"{x['reliability']*100:.0f}%",
                "_score": score,
                "_raw": x,
            }
        )
    ranked.sort(key=lambda r: r["_score"], reverse=True)

    top_score = ranked[0]["_score"]
    tied = [r["Model"] for r in ranked if abs(r["_score"] - top_score) <= TIE_EPSILON]
    is_tie = len(tied) > 1
    winner_lbl = "Tie: " + " & ".join(tied) if is_tie else ranked[0]["Model"]

    top_raw = ranked[0]["_raw"]
    if top_raw["verified_total"] < 5:
        limitations.append("Small verified sample (<5 verified questions). Do not treat this result as universal superiority.")
    if top_raw["coverage"] < 0.8:
        limitations.append(f"Verification coverage is {top_raw['coverage']*100:.0f}%. Unverified items were excluded from accuracy.")

    if is_tie:
        reason = (
            f"Tie between {', '.join(tied)} under '{priority}' priorities "
            f"(Priority Index {top_score*100:.1f}/100 — weighted ranking score, not overall model accuracy)."
        )
    else:
        basis = "common verified questions" if top_raw.get("used_common") else "verified questions"
        pieces = [
            f"{winner_lbl} ranked first under '{priority}' priorities "
            f"(Priority Index {top_score*100:.1f}/100 — weighted score, not overall accuracy) "
            f"with {top_raw['verified_correct']}/{top_raw['verified_total']} correct on {basis} "
            f"and {top_raw['reliability']*100:.0f}% completion rate."
        ]
        if spd_leaders and winner_lbl not in spd_leaders:
            pieces.append(f"{spd_leaders[0]} responded faster on average.")
        reason = " ".join(pieces)

    clean_table = [{k: v for k, v in r.items() if not k.startswith("_")} for r in ranked]
    return RecommendationResult(
        has_winner=True,
        winner_label=winner_lbl,
        is_tie=is_tie,
        tied_models=tied,
        reason=reason,
        formula_text=formula_text,
        weights_used=w,
        highest_accuracy=", ".join(acc_leaders) if acc_leaders else None,
        fastest_model=", ".join(spd_leaders) if spd_leaders else None,
        most_reliable=", ".join(rel_leaders) if rel_leaders else None,
        best_local=", ".join(local_best_list) if local_best_list else None,
        category_winners=cat_winners,
        ranked_table=clean_table,
        limitations=limitations,
    )
