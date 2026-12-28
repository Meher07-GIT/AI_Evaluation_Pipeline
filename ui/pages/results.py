"""Results page: complete Sections A-G analysis report for a single evaluation run."""

from __future__ import annotations

import html
import json
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from config import VALID_EVAL_METHODS
from evaluation.explain import METHOD_PLAIN_LABELS
from evaluation.recommendations import RANKING_PRIORITIES, recommend_models
from evaluation.runner import EvaluationRunner, ModelSelection
from evaluation.summary import build_canonical_model_summary, classify_row_status
from evaluation.verifier import analyze_multi_model_agreement, verify_response
from providers.base import GenerationParams
from ui.theme import (
    format_seconds,
    format_tokens,
    friendly_run_status,
    get_repository,
    provider_tag,
    render_header,
    render_model_response,
    render_status_glossary,
    status_tag,
    verification_tag,
)


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    try:
        return bool(pd.isna(val))
    except TypeError:
        return False


def _parse_json_safe(raw: Any, default: Any) -> Any:
    if _is_missing(raw) or not raw:
        return default
    if isinstance(raw, (list, dict)):
        return raw
    try:
        return json.loads(str(raw))
    except Exception:
        return default


def _row_verification(r: pd.Series) -> Dict[str, Any]:
    if str(r.get("status") or "").lower() == "incomplete_generation":
        expl = None if _is_missing(r.get("explanation")) else str(r.get("explanation"))
        return {
            "status": "Incomplete Generation",
            "verified_answer": None,
            "explanation": expl or "Reached output token limit before completing a final answer (not scored as incorrect).",
            "evidence": _parse_json_safe(r.get("evidence_json"), []),
            "judge": None,
        }
    v_status = None if _is_missing(r.get("verification_status")) else str(r.get("verification_status"))
    v_ans = None if _is_missing(r.get("verified_answer")) else str(r.get("verified_answer"))
    expl = None if _is_missing(r.get("explanation")) else str(r.get("explanation"))
    ev_items = _parse_json_safe(r.get("evidence_json"), [])
    judge = _parse_json_safe(r.get("judge_json"), None)
    if v_status and expl:
        return {
            "status": v_status,
            "verified_answer": v_ans,
            "explanation": expl,
            "evidence": ev_items if isinstance(ev_items, list) else [],
            "judge": judge if isinstance(judge, dict) else None,
        }
    ver = verify_response(
        prompt=str(r.get("prompt") or ""),
        response_text=str(r.get("response_text") or ""),
        expected_answer=str(r.get("expected_answer") or ""),
        keywords=_parse_json_safe(r.get("keywords_json"), []),
        numeric_tolerance=0.0 if _is_missing(r.get("numeric_tolerance")) else float(r.get("numeric_tolerance")),
        request_ok=(r["status"] == "success"),
        request_status=str(r.get("status") or "success"),
        error_message=f"Request ended with status '{r['status']}'.",
    )
    return {
        "status": ver.verification_status,
        "verified_answer": ver.verified_answer,
        "explanation": ver.explanation,
        "evidence": ver.evidence_items,
        "judge": judge if isinstance(judge, dict) else None,
    }


def _resume_run(repo: Any, run_meta: Dict[str, Any], *, retry_failed_only: bool = False) -> None:
    ds_id = run_meta.get("dataset_id")
    if not ds_id:
        st.error("Original dataset reference is missing; cannot resume automatically.")
        return
    all_qs = repo.get_dataset_questions(int(ds_id))
    models_raw = run_meta.get("models") or []
    selections = [
        ModelSelection(
            provider=str(m.get("provider")),
            model_id=str(m.get("model_id")),
            display_name=str(m.get("display_name") or m.get("model_id")),
            is_mock=False,
        )
        for m in models_raw
        if str(m.get("provider", "")).lower() in ("gemini", "ollama", "groq")
    ]
    if not all_qs or not selections:
        st.error("No eligible live models or questions remain to resume.")
        return

    df_now = repo.get_run_results_df(int(run_meta["id"]))
    target_qs = all_qs
    if retry_failed_only and not df_now.empty:
        bad_qids = set(df_now[df_now["status"] != "success"]["question_id"].tolist())
        target_qs = [q for q in all_qs if q["question_id"] in bad_qids]
        if not target_qs:
            st.info("No unsuccessful questions remain to retry.")
            return

    cfg = run_meta.get("config") or {}
    gen = GenerationParams(
        temperature=float(cfg.get("temperature", 0.0)),
        max_tokens=int(cfg.get("max_tokens", 1024)),
        num_ctx=int(cfg.get("num_ctx", 2048)),
        system_prompt=str(cfg.get("system_prompt", "")),
        timeout_seconds=int(cfg.get("timeout_seconds", 60)),
        max_retries=int(cfg.get("max_retries", 2)),
    )
    with st.spinner("Resuming evaluation..."):
        res = EvaluationRunner(repo).execute(
            run_name=str(run_meta["run_name"]),
            dataset_id=int(ds_id),
            questions=target_qs,
            models=selections,
            params=gen,
            weights=run_meta.get("weights"),
            delay_seconds=float(cfg.get("delay_seconds", 1.0)),
            session_overrides=st.session_state.session_overrides,
            resume_run_id=int(run_meta["id"]),
        )
    lbl, _ = friendly_run_status(res.status)
    st.success(f"Updated evaluation ({lbl}): {res.succeeded_tasks} completed, {res.failed_tasks} incomplete/failed.")
    st.rerun()


def _summarize_models(df: pd.DataFrame, planned_per_model: int) -> pd.DataFrame:
    return build_canonical_model_summary(df, planned_per_model)


def render() -> None:
    repo = get_repository()
    recovered = repo.recover_interrupted_runs(stale_after_seconds=180)
    if recovered:
        st.warning(f"Recovered {len(recovered)} interrupted evaluation(s).")

    render_header(
        "Results",
        "Read a clear analysis of any saved evaluation, its verified answers, best model recommendation, and evidence.",
    )

    runs = repo.list_runs(include_mock=False)
    if not runs:
        st.markdown(
            '<div class="surface"><strong>No real evaluations saved yet.</strong><br/>'
            '<span class="muted">Choose your models and run a question or dataset in Evaluate to see your analysis report here.</span></div>',
            unsafe_allow_html=True,
        )
        with st.expander("Import Google Colab JSON or backup", expanded=False):
            up_json = st.file_uploader("Upload exported JSON file", type=["json"], key="res_colab_empty")
            if up_json is not None and st.button("Import JSON", key="res_imp_empty"):
                try:
                    payload = json.loads(up_json.getvalue().decode("utf-8-sig"))
                    new_id = repo.import_run_payload(payload)
                    st.success(f"Imported run #{new_id}.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Import rejected: {exc}")
        return

    run_opts = {
        r["id"]: f"{r.get('dataset_name') or r['run_name']} • {str(r.get('started_at') or '')[:10]} • {friendly_run_status(r['status'])[0]}"
        for r in runs
    }
    default_id = st.session_state.get("last_run_id")
    keys = list(run_opts.keys())
    pending_run_id = st.session_state.pop("pending_results_run_id", None)
    if pending_run_id in keys:
        st.session_state["res_run_pick"] = pending_run_id
    elif st.session_state.get("res_run_pick") not in keys:
        st.session_state["res_run_pick"] = default_id if default_id in keys else keys[0]
    c_sel, c_cmp = st.columns([3.5, 1.5])
    selected_id = c_sel.selectbox(
        "Select saved evaluation",
        options=keys,
        format_func=lambda k: run_opts[k],
        key="res_run_pick",
    )
    if c_cmp.button("Compare across runs", width="stretch", key="res_go_cmp"):
        st.session_state.active_page = "Compare"
        st.rerun()

    run_meta = repo.get_run(selected_id)
    df = repo.get_run_results_df(selected_id)
    if df.empty or not run_meta:
        st.info("No recorded responses exist in this evaluation.")
        return

    parsed_map = {int(r["response_id"]): _row_verification(r) for _, r in df.iterrows()}
    df["display_status"] = [parsed_map[int(r["response_id"])]["status"] for _, r in df.iterrows()]
    planned_per_model = max(1, df["question_id"].nunique())
    summary_df = _summarize_models(df, planned_per_model)

    v_ok_tot = int(summary_df["verified_correct"].sum())
    v_bad_tot = int(summary_df["verified_incorrect"].sum())
    inc_tot = int(summary_df["incomplete"].sum())
    fail_tot = int(summary_df["failed"].sum())
    unv_tot = int(summary_df["unverified"].sum())
    n_models = int(summary_df["model_display_name"].nunique())
    n_questions = int(df["question_id"].nunique())
    total_eval = len(df)
    cov_pct = ((v_ok_tot + v_bad_tot) / total_eval * 100.0) if total_eval else 0.0
    r_status = str(run_meta["status"])
    st_lbl, st_tone = friendly_run_status(r_status)

    # SECTION A — Evaluation Summary
    st.markdown('<h2 class="sub-heading">Evaluation summary</h2>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="surface">'
        f'<div class="model-name">{html.escape(str(run_meta["run_name"]))}</div> {status_tag(st_lbl, st_tone)}<br/>'
        f'<span class="muted">Dataset: {html.escape(str(run_meta.get("dataset_name") or "Custom question"))} | '
        f'Date: {str(run_meta.get("started_at") or "")[:10]}</span><br/><br/>'
        f'Models tested: <span class="num">{n_models}</span> | '
        f'Questions: <span class="num">{n_questions}</span> | '
        f'Answers we could verify: <span class="num">{v_ok_tot + v_bad_tot} of {total_eval} ({cov_pct:.0f}%)</span> | '
        f'Correct answers: <span class="num">{v_ok_tot}</span> | '
        f'Incomplete: <span class="num">{inc_tot}</span> | '
        f'Failed: <span class="num">{fail_tot}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if r_status in ("interrupted", "partial", "completed_with_errors", "quota_paused", "cancelled", "failed"):
        ac1, ac2, ac3, _ = st.columns([1.4, 1.5, 1.2, 1.6])
        if ac1.button("Resume remaining", type="primary", key=f"res_resume_{selected_id}", width="stretch"):
            _resume_run(repo, run_meta, retry_failed_only=False)
        if run_meta.get("failed_tasks", 0) > 0 and ac2.button("Retry unsuccessful only", key=f"res_retry_{selected_id}", width="stretch"):
            _resume_run(repo, run_meta, retry_failed_only=True)
        if ac3.button("Mark cancelled", key=f"res_cancel_{selected_id}", width="stretch"):
            repo.update_run_status(selected_id, status="cancelled")
            st.rerun()

    # SECTION B — Best Model Recommendation (Obsidian Hero Panel)
    st.markdown('<h2 class="compare-heading">Best model recommendation</h2>', unsafe_allow_html=True)
    p_col, _ = st.columns([2.2, 2.8])
    priority = p_col.selectbox(
        "Evaluation priority",
        options=["Balanced", "Accuracy first", "Speed first", "Reliability first", "Local execution preferred"],
        key=f"res_prio_{selected_id}",
    )
    rec = recommend_models(summary_df, df, priority=priority)
    if rec.has_winner:
        top_row = rec.ranked_table[0] if rec.ranked_table else {}
        st.markdown(
            f'<div class="rec-hero">'
            f'<div class="rec-hero-label">Recommended for this benchmark ({html.escape(priority)})</div>'
            f'<div class="rec-hero-winner">{html.escape(rec.winner_label)}</div>'
            f'<div class="rec-hero-body">{html.escape(rec.reason)}</div>'
            f'<div class="rec-hero-stats">Verified accuracy: {top_row.get("Verified Accuracy", "Unavailable")} | '
            f'Response time: {top_row.get("Avg. Time", "N/A")} | '
            f'Requests completed: {top_row.get("Completion Rate", "N/A")} | '
            f'Answers verified: {top_row.get("Coverage", "0%")}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="rec-hero">'
            f'<div class="rec-hero-label">Best model recommendation</div>'
            f'<div class="rec-hero-winner">No reliable overall recommendation</div>'
            f'<div class="rec-hero-body">No reliable overall recommendation is available. '
            f'More comparable or independently verified responses are required.</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    # SECTION C — Recommendations by Use Case
    st.markdown('<h2 class="compare-heading">Recommendations by use case</h2>', unsafe_allow_html=True)
    uc_cols = st.columns(2)
    uc_cols[0].markdown(f'<div class="surface"><span class="muted">Best verified accuracy</span><br/><strong>{html.escape(rec.highest_accuracy or "Not established")}</strong></div>', unsafe_allow_html=True)
    uc_cols[1].markdown(f'<div class="surface"><span class="muted">Fastest response time</span><br/><strong>{html.escape(rec.fastest_model or "Not available")}</strong></div>', unsafe_allow_html=True)
    uc_cols2 = st.columns(2)
    uc_cols2[0].markdown(f'<div class="surface"><span class="muted">Best request reliability</span><br/><strong>{html.escape(rec.most_reliable or "Not available")}</strong></div>', unsafe_allow_html=True)
    uc_cols2[1].markdown(
        f'<div class="surface"><span class="muted">Best local model</span><br/>'
        f'<strong>{html.escape(rec.best_local or "None tested")}</strong>'
        f'<br/><span class="muted">Local execution does not guarantee full privacy on shared systems.</span></div>',
        unsafe_allow_html=True,
    )
    if rec.category_winners:
        st.caption("Category winners (verified questions only): " + " | ".join(f"{k}: {v}" for k, v in rec.category_winners.items()))

    # SECTION D — Simple Model Comparison
    st.markdown('<h2 class="compare-heading">Simple model comparison</h2>', unsafe_allow_html=True)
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
    st.caption(
        "Common verified accuracy uses only independently verified questions shared across all compared models. "
        "Priority Index (0-100) is a weighted ranking score and does NOT mean overall model accuracy."
    )

    # SECTION E — Graphical Performance Analysis (lazy-loaded only when runs exist)
    st.markdown('<h2 class="sub-heading">Performance charts</h2>', unsafe_allow_html=True)
    with st.spinner("Rendering performance charts..."):
        from ui.charts import (
            category_grouped_bar,
            completion_rate_hbar,
            correctness_stacked_hbar,
            latency_hbar,
            question_heatmap,
            reliability_hbar,
            render_coverage_progress_bars,
            verified_accuracy_hbar,
        )
    acc_fig = verified_accuracy_hbar(summary_df)
    if acc_fig is not None:
        st.plotly_chart(acc_fig, width="stretch", config={"displayModeBar": False})
        st.caption("Verified accuracy includes only responses checked by independent calculation, test, or proof.")
    if summary_df["avg_latency_ms"].notna().any():
        st.plotly_chart(latency_hbar(summary_df), width="stretch", config={"displayModeBar": False})
        st.caption("Average response time in seconds across completed requests.")
    st.plotly_chart(correctness_stacked_hbar(summary_df), width="stretch", config={"displayModeBar": False})
    st.caption("Answer distribution separates verified correct, verified incorrect, unverified, incomplete, and failed responses.")
    render_coverage_progress_bars(summary_df)
    st.plotly_chart(completion_rate_hbar(summary_df), width="stretch", config={"displayModeBar": False})
    st.caption("Requests completed divided by attempted requests for each model.")
    if n_models >= 2 or n_questions >= 2:
        st.plotly_chart(question_heatmap(df), width="stretch", config={"displayModeBar": False})
        st.caption("Question-level heatmap showing status across every question and model.")
    if inc_tot > 0 or fail_tot > 0:
        st.plotly_chart(reliability_hbar(summary_df), width="stretch", config={"displayModeBar": False})
        st.caption("Completed, token-limit incomplete, and failed requests shown separately.")
    cat_ver = df[df["display_status"].isin(["Verified Correct", "Verified Incorrect"])]
    if not cat_ver.empty and cat_ver["category"].nunique() >= 2:
        c_rows = [
            {"category": cn, "model_display_name": mn, "accuracy_pct": int((g["display_status"] == "Verified Correct").sum()) / len(g) * 100.0}
            for (cn, mn), g in cat_ver.groupby(["category", "model_display_name"])
        ]
        st.plotly_chart(category_grouped_bar(pd.DataFrame(c_rows)), width="stretch", config={"displayModeBar": False})
        st.caption("Grouped accuracy across comparable categories with independently verified answers.")

    # SECTION F — Question-Level Answer Analysis
    st.markdown('<h2 class="sub-heading">Question-level answer analysis</h2>', unsafe_allow_html=True)
    render_status_glossary()
    q_ids = df["question_id"].unique().tolist()
    picked_q = st.selectbox(
        "Select any question",
        options=q_ids,
        format_func=lambda qid: f"{qid}: {str(df[df['question_id'] == qid].iloc[0]['prompt'])[:85]}",
        key=f"res_q_{selected_id}",
    )
    sub = df[df["question_id"] == picked_q]
    first = sub.iloc[0]
    st.markdown(f"**Question:** {html.escape(str(first['prompt']))}")

    ver_ans = next((parsed_map[int(r["response_id"])]["verified_answer"] for _, r in sub.iterrows() if parsed_map[int(r["response_id"])]["verified_answer"]), None)
    if ver_ans:
        st.markdown(f'<div class="surface surface-accent"><span class="muted">Independently verified / evidence answer</span><div class="big-answer">{html.escape(ver_ans)}</div></div>', unsafe_allow_html=True)
    elif str(first.get("expected_answer") or "").strip() and str(first.get("expected_answer") or "").strip().lower() != "not provided":
        st.caption(f"Reference answer provided by user (not independently fact-checked): {first['expected_answer']}")

    if len(sub) >= 2:
        ag = analyze_multi_model_agreement(
            [{"model_name": str(r["model_display_name"]), "response_text": str(r["response_text"]), "status": str(r["display_status"]), "ok": (r["status"] == "success")} for _, r in sub.iterrows()]
        )
        if ag.get("has_comparison"):
            st.info(f"**Agreement check:** {ag['summary']}")

    cols = st.columns(min(2, max(1, len(sub))))
    for idx, (_, r) in enumerate(sub.iterrows()):
        rid = int(r["response_id"])
        info = parsed_map[rid]
        with cols[idx % len(cols)]:
            st.markdown(
                f'<div class="surface">{provider_tag(str(r["provider"]))} {verification_tag(info["status"])}'
                f'<div class="model-name">{html.escape(str(r["model_display_name"]))}</div></div>',
                unsafe_allow_html=True,
            )
            if str(r["status"]).lower() == "incomplete_generation":
                render_model_response(str(r["response_text"]), is_incomplete=True, key_suffix=f"res_{rid}")
            elif r["status"] != "success":
                st.error(f"Request failed ({r['status']}).")
            else:
                render_model_response(str(r["response_text"]), is_incomplete=False, key_suffix=f"res_{rid}")
            st.markdown(f"**Why this result?** {info['explanation']}")
            st.caption(f"Response time: {format_seconds(r['latency_ms'])} | Tokens: {format_tokens(r['total_tokens'])}")

            with st.expander("Supporting evidence & manual review", expanded=False):
                if info["evidence"]:
                    for ev in info["evidence"]:
                        if ev.get("kind") == "document_passage":
                            st.markdown(f"**{ev.get('doc_name')}** — *{ev.get('location')}*\n\n> {ev.get('quote')}")
                        else:
                            st.json(ev)
                else:
                    st.caption("No supporting evidence trace recorded.")
                if r["status"] == "success":
                    with st.form(f"mr_v3_{rid}"):
                        init_p = int(round(float(r["manual_score"]) * 100)) if not _is_missing(r.get("manual_score")) else 50
                        m_pct = st.slider("Manual review score (0 to 100)", 0, 100, init_p, 5)
                        m_lbl = st.selectbox("Verdict", ["Pass", "Partial", "Fail"])
                        m_notes = st.text_area("Notes", value=str(r.get("manual_notes") or ""), height=60)
                        if st.form_submit_button("Save review", type="primary"):
                            repo.update_manual_review(response_id=rid, manual_score=m_pct / 100.0, manual_label=m_lbl, manual_notes=m_notes)
                            st.success("Manual review saved.")
                            st.rerun()

    # SECTION G — Final Evaluation Conclusion
    st.markdown('<h2 class="sub-heading">Final evaluation conclusion</h2>', unsafe_allow_html=True)
    conc_lines = []
    if rec.has_winner:
        conc_lines.append(rec.reason)
    else:
        conc_lines.append("Not enough independently verified evidence exists yet to recommend one model over another.")
    if rec.fastest_model:
        conc_lines.append(f"Fastest average response time: {rec.fastest_model}.")
    if inc_tot or fail_tot:
        conc_lines.append(f"{inc_tot} response(s) hit token limits (Incomplete Generation) and {fail_tot} request(s) failed.")
    if unv_tot:
        conc_lines.append(f"{unv_tot} answer(s) remain unverified. Consider adding reference answers or supporting documents next.")
    st.markdown(f'<div class="surface surface-accent">{html.escape(" ".join(conc_lines))}</div>', unsafe_allow_html=True)

    # Collapsed Advanced Details & Actions
    with st.expander("Advanced details, exports, and run management", expanded=False):
        from config import is_public_demo_mode

        st.caption(f"Evaluator version: v{run_meta.get('eval_version')} | Ranking formula: {rec.formula_text}")
        st.caption(
            "Storage note: On ephemeral cloud hosting (such as Render Free), local SQLite files reset on container "
            "restart or redeploy. Export CSV or JSON below for long-term archival."
        )
        for lim in rec.limitations:
            st.caption(f"Limitation: {lim}")
        e1, e2, e3 = st.columns([1.3, 1.3, 2.2])
        e1.download_button("Export CSV", data=repo.export_run_csv_bytes(selected_id), file_name=f"run_{selected_id}.csv", mime="text/csv", width="stretch")
        e2.download_button("Export JSON", data=repo.export_run_json_bytes(selected_id), file_name=f"run_{selected_id}.json", mime="application/json", width="stretch")
        with e3:
            if is_public_demo_mode():
                st.caption("Deletion disabled in public cloud mode.")
            else:
                chk = st.checkbox("Confirm permanently deleting this run", key=f"res_del_{selected_id}")
                if st.button("Delete run", disabled=not chk):
                    repo.delete_run(selected_id)
                    st.success("Run deleted.")
                    st.rerun()

    with st.expander("Import Google Colab JSON or backup", expanded=False):
        up_json = st.file_uploader("Upload exported JSON file", type=["json"], key="res_colab_upload")
        if up_json is not None and st.button("Import JSON"):
            try:
                payload = json.loads(up_json.getvalue().decode("utf-8-sig"))
                if payload.get("backup_type") == "full" and isinstance(payload.get("runs"), list):
                    ids = repo.import_full_backup_payload(payload)
                    st.success(f"Restored {len(ids)} run(s).")
                else:
                    new_id = repo.import_run_payload(payload)
                    st.success(f"Imported run #{new_id}.")
                st.rerun()
            except Exception as exc:
                st.error(f"Import rejected: {exc}")
