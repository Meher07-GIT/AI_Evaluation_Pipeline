"""Compare page: compare compatible models and saved runs across shared benchmarks with side-by-side answers."""

from __future__ import annotations

import html
from typing import Dict

import pandas as pd
import streamlit as st

from evaluation.recommendations import RANKING_PRIORITIES, recommend_models
from evaluation.summary import build_canonical_model_summary, classify_row_status
from ui.theme import (
    format_seconds,
    format_tokens,
    friendly_run_status,
    get_repository,
    provider_tag,
    render_header,
    render_model_response,
    verification_tag,
)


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
            '<span class="muted">Run evaluations in Evaluate with two or more models (or multiple compatible runs) to compare answers and metrics here.</span></div>',
            unsafe_allow_html=True,
        )
        return

    run_labels = {r["id"]: _friendly_run_label(r) for r in runs}
    valid_ids = list(run_labels.keys())
    default_picks = [runs[0]["id"]]
    if len(runs) >= 2 and runs[1].get("dataset_hash") == runs[0].get("dataset_hash"):
        default_picks.append(runs[1]["id"])

    if "cmp_multi_runs" in st.session_state:
        cleaned = [rid for rid in st.session_state["cmp_multi_runs"] if rid in valid_ids]
        st.session_state["cmp_multi_runs"] = cleaned if cleaned else default_picks
    else:
        st.session_state["cmp_multi_runs"] = default_picks

    selected_ids = st.multiselect(
        "Select one or more compatible evaluations to compare",
        options=valid_ids,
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
            f'<div class="rec-hero"><div class="rec-hero-label">Comparison leader ({html.escape(priority)})</div>'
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

    # Side-by-side actual answers for each question
    st.markdown('<h2 class="compare-heading">Side-by-side answers</h2>', unsafe_allow_html=True)
    q_ids = combined["question_id"].dropna().unique().tolist()
    picked_q = st.selectbox(
        "Inspect question",
        options=q_ids,
        format_func=lambda qid: f"{qid}: {str(combined[combined['question_id'] == qid].iloc[0]['prompt'])[:85]}",
        key="cmp_q_pick",
    )
    q_sub = combined[combined["question_id"] == picked_q]
    first_q = q_sub.iloc[0]
    st.markdown(f"**Question:** {html.escape(str(first_q.get('prompt') or ''))}")
    v_ans = next(
        (str(r.get("verified_answer")) for _, r in q_sub.iterrows() if pd.notna(r.get("verified_answer")) and str(r.get("verified_answer")).strip()),
        None,
    )
    exp_ans = str(first_q.get("expected_answer") or "").strip()
    if v_ans:
        st.caption(f"Verified answer: {v_ans}")
    elif exp_ans and exp_ans.lower() != "not provided":
        st.caption(f"Reference answer (not independently verified): {exp_ans}")

    cols = st.columns(min(2, max(1, len(q_sub))))
    for idx, (_, r) in enumerate(q_sub.iterrows()):
        st_name = str(r.get("display_status") or "Unverified")
        with cols[idx % len(cols)]:
            st.markdown(
                f'<div class="surface">{provider_tag(str(r["provider"]))} {verification_tag(st_name)}'
                f'<div class="model-name">{html.escape(str(r["model_display_name"]))}</div></div>',
                unsafe_allow_html=True,
            )
            if str(r.get("status") or "").lower() == "incomplete_generation":
                render_model_response(str(r.get("response_text") or ""), is_incomplete=True, key_suffix=f"cmp_{idx}")
            elif r.get("status") != "success":
                st.error(f"Request failed ({r.get('status')}).")
            else:
                render_model_response(str(r.get("response_text") or ""), is_incomplete=False, key_suffix=f"cmp_{idx}")
            expl = "" if pd.isna(r.get("explanation")) else str(r.get("explanation") or "")
            if expl:
                st.markdown(f"**Why this result?** {expl}")
            st.caption(f"Response time: {format_seconds(r.get('latency_ms'))} | Tokens: {format_tokens(r.get('total_tokens'))}")

    if st.button("Open full single-run report in Results", width="content"):
        st.session_state.last_run_id = selected_ids[0]
        st.session_state["pending_results_run_id"] = selected_ids[0]
        st.session_state.active_page = "Results"
        st.rerun()
