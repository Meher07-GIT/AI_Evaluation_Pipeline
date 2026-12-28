"""Single source of truth for response classifications, fair common-question accuracy,
and model summary metrics shared across Results, Compare, Charts, and Recommendations.
"""

from __future__ import annotations

from typing import Any, Dict, List, Set

import pandas as pd

from evaluation.verifier import verify_response

VERIFIED_CORRECT = "Verified Correct"
VERIFIED_INCORRECT = "Verified Incorrect"
REFERENCE_MATCH = "Reference Match"
PARTIAL_MATCH = "Partial Match"
EVIDENCE_SUPPORTED = "Evidence Supported"
UNVERIFIED = "Unverified"
INCOMPLETE_GEN = "Incomplete Generation"
REQUEST_FAILED = "Request Failed"


def classify_row_status(r: pd.Series) -> str:
    """Map one database response row to one exact canonical display classification."""
    req_st = str(r.get("status") or "").strip().lower()
    if req_st == "incomplete_generation":
        return INCOMPLETE_GEN
    if req_st != "success":
        return REQUEST_FAILED

    stored = r.get("verification_status")
    if stored is not None and not pd.isna(stored):
        s = str(stored).strip()
        if s in ("Matches Provided Reference", "Reference Match"):
            return REFERENCE_MATCH
        if s:
            return s

    ver = verify_response(
        prompt=str(r.get("prompt") or ""),
        response_text=str(r.get("response_text") or ""),
        expected_answer=str(r.get("expected_answer") or ""),
        request_ok=True,
        request_status="success",
    )
    if ver.verification_status in ("Matches Provided Reference", "Reference Match"):
        return REFERENCE_MATCH
    return ver.verification_status


def compute_common_verified_qids(df: pd.DataFrame) -> Set[str]:
    """Return question IDs independently verified (Correct or Incorrect) for ALL models in `df`."""
    if df.empty or "display_status" not in df.columns:
        return set()
    models = sorted(df["model_display_name"].dropna().unique().tolist())
    if not models:
        return set()
    per_model_sets: List[Set[str]] = []
    for m in models:
        sub = df[
            (df["model_display_name"] == m)
            & (df["display_status"].isin([VERIFIED_CORRECT, VERIFIED_INCORRECT]))
        ]
        per_model_sets.append(set(sub["question_id"].dropna().astype(str).tolist()))
    return set.intersection(*per_model_sets) if per_model_sets else set()


def build_canonical_model_summary(df: pd.DataFrame, planned_per_model: int) -> pd.DataFrame:
    """Build unified per-model metrics separating every classification cleanly."""
    if df.empty:
        return pd.DataFrame()
    work = df.copy()
    if "display_status" not in work.columns:
        work["display_status"] = work.apply(classify_row_status, axis=1)

    common_qids = compute_common_verified_qids(work)
    n_models = work["model_display_name"].nunique()

    rows: List[Dict[str, Any]] = []
    for (prov, _m_id, m_name), grp in work.groupby(["provider", "model_id", "model_display_name"], dropna=False):
        v_ok = v_bad = ref_match = partial = unv = inc = fail_n = completed_ok = 0
        for _, r in grp.iterrows():
            st_v = str(r["display_status"])
            if st_v == INCOMPLETE_GEN:
                inc += 1
            elif st_v == REQUEST_FAILED:
                fail_n += 1
            else:
                completed_ok += 1
                if st_v == VERIFIED_CORRECT:
                    v_ok += 1
                elif st_v == VERIFIED_INCORRECT:
                    v_bad += 1
                elif st_v in (REFERENCE_MATCH, "Matches Provided Reference"):
                    ref_match += 1
                elif st_v == PARTIAL_MATCH:
                    partial += 1
                else:
                    unv += 1

        denom = v_ok + v_bad
        planned = max(len(grp), planned_per_model)
        # Common-question verified accuracy when 2+ models exist and overlap
        common_ok = int(
            ((grp["question_id"].astype(str).isin(common_qids)) & (grp["display_status"] == VERIFIED_CORRECT)).sum()
        )
        common_tot = len(common_qids)
        fair_acc_pct = (common_ok / common_tot * 100.0) if (n_models >= 2 and common_tot > 0) else (
            (v_ok / denom * 100.0) if denom > 0 else None
        )
        fair_acc_str = (
            f"{common_ok / common_tot * 100:.1f}% ({common_ok}/{common_tot} common)"
            if (n_models >= 2 and common_tot > 0)
            else (f"{v_ok / denom * 100:.1f}% ({v_ok}/{denom})" if denom > 0 else "Accuracy unavailable")
        )
        all_acc_str = f"{v_ok / denom * 100:.1f}% ({v_ok}/{denom})" if denom > 0 else "Accuracy unavailable"

        ok_lat = grp[grp["status"] == "success"]["latency_ms"]
        rows.append(
            {
                "provider": str(prov),
                "model_display_name": str(m_name),
                "verified_correct": v_ok,
                "verified_incorrect": v_bad,
                "reference_match": ref_match,
                "partial_match": partial,
                "unverified": unv,
                "incomplete": inc,
                "failed": fail_n,
                "completed_ok": completed_ok,
                "planned_total": planned,
                "common_verified_correct": common_ok if (n_models >= 2 and common_tot > 0) else v_ok,
                "common_verified_total": common_tot if (n_models >= 2 and common_tot > 0) else denom,
                "fair_accuracy_pct": round(fair_acc_pct, 1) if fair_acc_pct is not None else None,
                "fair_accuracy_str": fair_acc_str,
                "accuracy_str": all_acc_str,
                "verification_coverage_pct": round(denom / planned * 100.0, 1) if planned else 0.0,
                "completion_rate_pct": round(completed_ok / len(grp) * 100.0, 1) if len(grp) else 0.0,
                "avg_latency_ms": float(ok_lat.mean()) if not ok_lat.empty else None,
                "total_tokens": int(grp["total_tokens"].dropna().sum()) if grp["total_tokens"].notna().any() else None,
            }
        )
    return pd.DataFrame(rows)
