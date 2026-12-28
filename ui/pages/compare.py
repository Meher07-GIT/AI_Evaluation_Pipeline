"""Compare page: focused on comparing compatible models and saved runs across shared benchmarks."""

from __future__ import annotations

import html
from typing import Dict, List

import pandas as pd
import streamlit as st

from evaluation.recommendations import RANKING_PRIORITIES, recommend_models
from evaluation.summary import build_canonical_model_summary, classify_row_status
from evaluation.verifier import verify_response
from ui.theme import format_seconds, friendly_run_status, get_repository, render_header


def _friendly_run_label(r: Dict) -> str:
    st_lbl, _ = friendly_run_status(str(r.get("status") or ""))
    return f"{r.get('dataset_name') or r.get('run_name')} • {str(r.get('started_at') or '')[:10]} • {st_lbl}"


def _classify_row_status(r: pd.Series) -> str:
    return classify_row_status(r)


def _build_model_summary(df: pd.DataFrame, planned_per_model: int) -> pd.DataFrame:
    return build_canonical_model_summary(df, planned_per_model)


def render() -> None:
    repo = get_repository()
    render_header(
        "Compare",
        "Compare compatible saved evaluations side by side across the same questions and track historical trends.",
    )

    runs = repo.list_runs(include_mock=False)
    if not runs:
        st.markdown(
            '<div class="surface"><strong>No live evaluations to compare yet.</strong><br/>'
            '<span class="muted">Run evaluations in Evaluate, then open Results for single-run reports or Compare for cross-run comparisons.</span></div>',
            unsafe_allow_html=True,
        )
        return

    run_labels = {r["id"]: _friendly_run_label(r) for r in runs}
    default_picks = [runs[0]["id"]]
    if len(runs) >= 2 and runs[1].get("dataset_hash") == runs[0].get("dataset_hash"):
        default_picks.append(runs[1]["id"])

    selected_ids = st.multiselect(
        "Select one or more compatible evaluations to compare",
        options=list(run_labels.keys()),
        default=default_picks,
        format_func=lambda k: run_labels[k],
        key="cmp_multi_runs",
    )
    if not selected_ids:
        st.info("Select at least one evaluation run.")
        return

    metas = [repo.get_run(i) for i in selected_ids if repo.get_run(i)]
    ds_hashes = {m.get("dataset_hash") for m in metas}
    ev_vers = {m.get("eval_version") for m in metas}
    if len(ds_hashes) > 1 or len(ev_vers) > 1:
        st.warning("Selected evaluations use different datasets or evaluator versions. Avoid direct accuracy rankings across incompatible runs.")

    frames = []
    for rid in selected_ids:
        sub = repo.get_run_results_df(rid)
        if not sub.empty:
            sub["display_status"] = sub.apply(_classify_row_status, axis=1)
            frames.append(sub)
    if not frames:
        st.info("No saved responses found in the selected evaluations.")
        return

    combined = pd.concat(frames, ignore_index=True)
    if combined["model_display_name"].nunique() < 2:
        st.info("Only one model appears across the selected evaluation(s). Select another run or evaluate two models to compare.")
        return

    summary_df = _build_model_summary(combined, max(1, combined["question_id"].nunique()))

    priority = st.selectbox("Ranking priority", options=list(RANKING_PRIORITIES.keys()), key="cmp_prio")
    rec = recommend_models(summary_df, combined, priority=priority)
    if rec.has_winner:
        st.markdown(
            f'<div class="rec-hero"><div class="rec-hero-label">Cross-run comparison leader ({html.escape(priority)})</div>'
            f'<div class="rec-hero-winner">{html.escape(rec.winner_label)}</div>'
            f'<div class="rec-hero-body">{html.escape(rec.reason)}</div></div>',
            unsafe_allow_html=True,
        )
    else:
        st.info(f"**{rec.winner_label}:** {rec.reason}")

    st.markdown('<h2 class="compare-heading">Model comparison summary</h2>', unsafe_allow_html=True)
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Model": r["model_display_name"],
                    "Correct answers": int(r["verified_correct"]),
                    "Incorrect answers": int(r["verified_incorrect"]),
                    "Ref. matches": int(r["reference_match"]),
                    "Partial matches": int(r["partial_match"]),
                    "Unverified": int(r["unverified"]),
                    "Incomplete": int(r["incomplete"]),
                    "Failed": int(r["failed"]),
                    "Common verified accuracy": r["fair_accuracy_str"],
                    "All verified accuracy": r["accuracy_str"],
                    "Response time": format_seconds(r["avg_latency_ms"]),
                    "Requests completed": f"{r['completion_rate_pct']:.0f}%",
                }
                for _, r in summary_df.iterrows()
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    with st.spinner("Loading comparison charts..."):
        from ui.charts import historical_trend_line, latency_hbar, verified_accuracy_hbar

    acc_fig = verified_accuracy_hbar(summary_df)
    if acc_fig is not None:
        st.plotly_chart(acc_fig, width="stretch", config={"displayModeBar": False})
    if summary_df["avg_latency_ms"].notna().any():
        st.plotly_chart(latency_hbar(summary_df), width="stretch", config={"displayModeBar": False})

    # Historical trend line strictly when >=2 compatible runs exist
    if len(ds_hashes) == 1 and len(metas) >= 2:
        t_rows = []
        for m in sorted(metas, key=lambda x: str(x.get("started_at") or "")):
            rdf = repo.get_run_results_df(int(m["id"]))
            if rdf.empty:
                continue
            rdf["display_status"] = rdf.apply(_classify_row_status, axis=1)
            ok = int((rdf["display_status"] == "Verified Correct").sum())
            bad = int((rdf["display_status"] == "Verified Incorrect").sum())
            if ok + bad > 0:
                t_rows.append({"label": f"{str(m.get('started_at') or '')[:10]} ({m['id']})", "accuracy_pct": ok / (ok + bad) * 100.0})
        if len(t_rows) >= 2:
            st.plotly_chart(historical_trend_line(pd.DataFrame(t_rows)), width="stretch", config={"displayModeBar": False})

    if st.button("Open full single-run report in Results", width="content"):
        st.session_state.last_run_id = selected_ids[0]
        st.session_state.active_page = "Results"
        st.rerun()
