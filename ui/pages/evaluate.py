"""Evaluate workspace: multi-model selection (Gemini + dynamic Ollama), optional expected answer,
3 evaluation approaches, 3 modes (Quick, Dataset, Document), and honest verification."""

from __future__ import annotations

import hashlib
import html
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import streamlit as st

from config import (
    EVAL_METHOD_VERSION,
    FREE_TIER_MODELS,
    MAX_PROMPT_CHARS,
    PUBLIC_MAX_BATCH_QUESTIONS,
    get_api_key,
    get_ollama_base_url,
    is_cloud_environment,
    is_public_demo_mode,
)
from evaluation.arithmetic import format_clean_number, solve_math_question, verify_reference_answer
from evaluation.explain import resolve_effective_method
from evaluation.runner import EvaluationRunner, ModelSelection, RunProgress
from evaluation.scorer import normalize_weights, score_response
from evaluation.verifier import (
    EvidencePassage,
    VerificationOutcome,
    analyze_multi_model_agreement,
    run_ai_judge,
    verify_response,
)
from providers.base import GenerationParams
from providers.factory import create_provider
from providers.ollama_provider import inspect_ollama_server, unload_ollama_model
from ui.theme import (
    format_pct,
    format_seconds,
    format_tokens,
    friendly_run_status,
    get_repository,
    list_datasets_cached,
    list_runs_cached,
    provider_tag,
    render_header,
    render_model_response,
    render_status_glossary,
    verification_tag,
)

APPROACH_LABELS = {
    "automatic": "Automatic Verification (default)",
    "reference": "Reference-Based Evaluation",
    "evidence_judge": "Evidence and AI Judge Evaluation",
}


def _discover_active_models(*, force_refresh: bool = False) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Any]]:
    """Build grouped catalog strictly from configured Gemini + dynamically installed Ollama models.

    NEVER includes mock/demo models. NEVER hardcodes Ollama models.
    """
    overrides = st.session_state.session_overrides
    catalog: Dict[str, Dict[str, Any]] = {}

    # Cloud Models — Gemini
    gemini_ready = bool(get_api_key("gemini", session_overrides=overrides))
    if gemini_ready:
        discovered = st.session_state.get("discovered_gemini_models") or []
        gemini_ids = list(dict.fromkeys([m.model_id for m in FREE_TIER_MODELS["gemini"]] + discovered))
        for mid in gemini_ids:
            label = f"[Cloud • Gemini] {mid}"
            catalog[label] = {
                "provider": "gemini",
                "model_id": mid,
                "display_name": f"Gemini: {mid}",
                "group": "Cloud Models — Gemini",
            }

    # Local Models — Ollama (strictly dynamic GET /api/tags & /api/ps; skipped in cloud/Render mode)
    ollama_url = get_ollama_base_url(session_overrides=overrides)
    if is_public_demo_mode() or is_cloud_environment():
        from providers.ollama_provider import OllamaServerStatus

        ollama_st = OllamaServerStatus(
            base_url=ollama_url,
            reachable=False,
            installed_models=[],
            error_message="Local Ollama is unavailable in cloud deployment mode.",
        )
    else:
        if force_refresh or "ollama_status_cache" not in st.session_state:
            st.session_state["ollama_status_cache"] = inspect_ollama_server(ollama_url, timeout=2.5)
        ollama_st = st.session_state["ollama_status_cache"]
    if ollama_st.reachable:
        for m in ollama_st.installed_models:
            tag = " • Loaded" if m.is_loaded else ""
            label = f"[Local • Ollama] {m.name} ({m.size_gb_label}{tag})"
            catalog[label] = {
                "provider": "ollama",
                "model_id": m.name,
                "display_name": f"Ollama: {m.name}",
                "group": "Local Models — Ollama",
                "is_loaded": m.is_loaded,
            }

    # Optional Free-Tier Cloud — Groq (only when configured)
    groq_ready = bool(get_api_key("groq", session_overrides=overrides))
    if groq_ready:
        g_disc = st.session_state.get("discovered_groq_models") or []
        groq_ids = list(dict.fromkeys([m.model_id for m in FREE_TIER_MODELS["groq"]] + g_disc))
        for mid in groq_ids:
            label = f"[Cloud • Groq Free] {mid}"
            catalog[label] = {
                "provider": "groq",
                "model_id": mid,
                "display_name": f"Groq: {mid}",
                "group": "Optional Cloud — Groq (Free Tier)",
            }

    meta = {
        "gemini_ready": gemini_ready,
        "groq_ready": groq_ready,
        "ollama_reachable": ollama_st.reachable,
        "ollama_installed_count": len(ollama_st.installed_models),
        "ollama_url": ollama_url,
        "ollama_error": ollama_st.error_message,
        "ollama_loaded": set(ollama_st.loaded_model_names),
    }
    return catalog, meta


def _render_provider_status_bar(meta: Dict[str, Any]) -> bool:
    c1, c2, c3 = st.columns([2.0, 2.3, 1.0])
    with c1:
        g_txt = "Connected" if meta["gemini_ready"] else "Key missing (Settings)"
        st.markdown(f"{provider_tag('gemini')} <span class='muted'>{g_txt}</span>", unsafe_allow_html=True)
    with c2:
        if meta["ollama_reachable"]:
            o_txt = f"Connected • {meta['ollama_installed_count']} installed"
        else:
            o_txt = f"Unavailable ({meta['ollama_url']})"
        st.markdown(f"{provider_tag('ollama')} <span class='muted'>{html.escape(o_txt)}</span>", unsafe_allow_html=True)
    with c3:
        if st.button("Refresh models", width="stretch", key="eval_refresh_models"):
            st.session_state.pop("ollama_status_cache", None)
            st.rerun()
    return meta["gemini_ready"] or meta.get("groq_ready", False) or (meta["ollama_reachable"] and meta["ollama_installed_count"] > 0)


def _render_model_multiselect(catalog: Dict[str, Dict[str, Any]], key_prefix: str) -> List[Dict[str, Any]]:
    st.markdown("**Choose AI models** *(grouped across Gemini, Ollama, and optional connected providers)*")
    state_key = f"{key_prefix}_selected_models"
    all_keys = list(catalog.keys())
    if state_key in st.session_state:
        st.session_state[state_key] = [k for k in st.session_state[state_key] if k in all_keys]
    elif all_keys:
        st.session_state[state_key] = [all_keys[0]]

    # Workspace filter bar: Search, Provider, Cloud/Local
    fc1, fc2, fc3 = st.columns([2.2, 1.4, 1.2])
    q_txt = fc1.text_input("Search models", placeholder="e.g. flash, qwen, groq...", key=f"{key_prefix}_msearch").strip().lower()
    prov_filter = fc2.selectbox("Provider", ["All", "Gemini", "Ollama", "Groq"], key=f"{key_prefix}_mprov")
    loc_filter = fc3.selectbox("Execution", ["All", "Cloud", "Local"], key=f"{key_prefix}_mloc")

    filtered_keys = []
    for lbl in all_keys:
        item = catalog[lbl]
        p = item["provider"].lower()
        is_loc = (p == "ollama")
        if prov_filter != "All" and p != prov_filter.lower():
            continue
        if loc_filter == "Cloud" and is_loc:
            continue
        if loc_filter == "Local" and not is_loc:
            continue
        if q_txt and q_txt not in lbl.lower() and q_txt not in item["model_id"].lower():
            continue
        filtered_keys.append(lbl)

    b1, b2, b3, b4 = st.columns([1.3, 1.1, 1.2, 1.3])
    if b1.button("Select all available", key=f"{key_prefix}_sel_all", width="stretch", disabled=not filtered_keys):
        st.session_state[state_key] = list(dict.fromkeys(st.session_state[state_key] + filtered_keys))
        st.rerun()
    if b2.button("Clear selection", key=f"{key_prefix}_clear_all", width="stretch"):
        st.session_state[state_key] = []
        st.rerun()
    if b3.button("Refresh models", key=f"{key_prefix}_ref_m", width="stretch"):
        st.session_state.pop("ollama_status_cache", None)
        st.rerun()
    if b4.button("Connect provider", key=f"{key_prefix}_conn_p", width="stretch"):
        st.session_state.active_page = "Models"
        st.rerun()

    # Keep already-selected models selectable even while filtered
    ms_options = list(dict.fromkeys(filtered_keys + [k for k in st.session_state[state_key] if k in all_keys]))
    picked_labels = st.multiselect(
        "Selected models",
        options=ms_options,
        key=state_key,
        placeholder="Select one or more verified free-tier or installed local models...",
    )
    selected_items = [catalog[lbl] for lbl in picked_labels]
    if selected_items:
        names = ", ".join(m["display_name"] for m in selected_items)
        st.caption(f"**{len(selected_items)} model(s) selected:** {names}")
    else:
        st.caption("No models selected yet.")
    with st.expander("Optional providers unavailable under zero-budget mode", expanded=False):
        st.caption(
            "OpenAI (ChatGPT API), Anthropic Claude, and DeepSeek require paid developer API billing and are kept unavailable "
            "for execution under zero-budget mode. Website subscriptions do not grant API access. Configure optional Groq free tier in Models."
        )
    return selected_items


def _render_answer_box(text: str, *, is_ref: bool = False) -> None:
    content = str(text or "").strip()
    cls = "answer-surface answer-ref" if is_ref else "answer-surface"
    if not content:
        st.markdown(f'<div class="{cls}"><em>Empty response</em></div>', unsafe_allow_html=True)
        return
    if "```" in content:
        st.markdown(content)
    else:
        st.markdown(f'<div class="{cls}">{html.escape(content)}</div>', unsafe_allow_html=True)


def _execute_question_across_models(
    *,
    models: List[Dict[str, Any]],
    question: str,
    expected: str,
    approach: str,
    passages: Optional[List[EvidencePassage]],
    evidence_text: str,
    params_cfg: Dict[str, Any],
    judge_model: Optional[Dict[str, Any]],
    preloaded_ollama: set[str],
    ollama_url: str,
) -> Dict[str, Any]:
    overrides = st.session_state.session_overrides
    results = []
    api_calls = 0

    with st.spinner(f"Querying {len(models)} model(s) sequentially..."):
        for m in models:
            prov = create_provider(m["provider"], m["model_id"], session_overrides=overrides)
            gen = GenerationParams(
                temperature=float(params_cfg["temperature"]),
                max_tokens=int(params_cfg["max_tokens"]),
                num_ctx=int(params_cfg.get("num_ctx", 4096)),
                system_prompt=str(params_cfg["system_prompt"]),
                timeout_seconds=int(params_cfg["timeout_seconds"]),
                max_retries=int(params_cfg["max_retries"]),
            )
            resp = prov.generate(question, gen)
            api_calls += 1

            ver = verify_response(
                prompt=question,
                response_text=resp.response_text,
                expected_answer=expected,
                approach=approach,
                passages=passages,
                evidence_text=evidence_text,
                request_ok=resp.ok,
                request_status=resp.status,
                error_message=resp.error_message or "",
            )

            judge_out = None
            if judge_model and resp.ok and ver.verification_status not in ("Verified Correct", "Verified Incorrect", "Reference Mismatch"):
                ev_combined = evidence_text or "\n\n".join(f"[{p.location}] {p.text}" for p in (passages or [])[:4])
                j_prov = create_provider(judge_model["provider"], judge_model["model_id"], session_overrides=overrides)
                judge_out = run_ai_judge(
                    judge_provider=j_prov,
                    judge_model_id=judge_model["model_id"],
                    candidate_model_id=m["model_id"],
                    question=question,
                    candidate_response=resp.response_text,
                    evidence_text=ev_combined,
                    expected_answer=expected,
                    timeout_seconds=int(params_cfg["timeout_seconds"]),
                )
                api_calls += 1
                if judge_out.get("ok") and ver.verification_status == "Unverified":
                    ver = VerificationOutcome(
                        verification_status="AI-Assessed",
                        task_type=ver.task_type,
                        verified_answer=ver.verified_answer,
                        score_pct=judge_out["overall_pct"],
                        score_kind="judge_rating",
                        explanation=judge_out["summary"] or "Assessed by AI Judge model.",
                        evidence_items=ver.evidence_items,
                        limitations=judge_out["disclaimer"],
                        judge_result=judge_out,
                    )
                elif judge_out.get("ok"):
                    ver.judge_result = judge_out

            results.append({"model": m, "response": resp, "verification": ver, "judge": judge_out})

            # Release Ollama model only if THIS run loaded it (keep other apps untouched)
            if m["provider"] == "ollama" and m["model_id"] not in preloaded_ollama:
                unload_ollama_model(m["model_id"], ollama_url)

    # Multi-model agreement check (strictly separated from factual correctness)
    agreement = analyze_multi_model_agreement(
        [
            {
                "model_name": r["model"]["display_name"],
                "response_text": r["response"].response_text,
                "status": r["verification"].verification_status,
                "ok": r["response"].ok,
            }
            for r in results
        ]
    )

    # Determine verified answer summary from math or document evidence
    verified_ans = next((r["verification"].verified_answer for r in results if r["verification"].verified_answer), None)
    calc_steps = next((r["verification"].calculation_steps for r in results if r["verification"].calculation_steps), "")
    token = hashlib.sha256(f"{question}|{expected}|{datetime.now(timezone.utc).isoformat()}".encode("utf-8")).hexdigest()[:16]

    return {
        "token": token,
        "mode": "quick",
        "question": question,
        "expected": expected,
        "approach": approach,
        "verified_answer": verified_ans,
        "calculation_steps": calc_steps,
        "results": results,
        "agreement": agreement,
        "api_calls": api_calls,
        "params": dict(params_cfg),
    }


def _save_bundle_to_db(bundle: Dict[str, Any]) -> Optional[int]:
    """Automatically persist Quick/Document evaluation bundles once per unique token."""
    token = bundle["token"]
    saved_map: Dict[str, int] = st.session_state.setdefault("saved_bundle_tokens", {})
    if token in saved_map:
        return saved_map[token]

    repo = get_repository()
    results = bundle["results"]
    ok_n = sum(1 for r in results if r["response"].ok)
    fail_n = len(results) - ok_n
    status = "completed" if fail_n == 0 else ("failed" if ok_n == 0 else "completed_with_errors")
    is_doc = bundle.get("mode") == "document"
    mode_label = "Document evaluation" if is_doc else "Quick evaluation"
    category = "Mathematics" if bundle.get("calculation_steps") else ("Document" if is_doc else "General knowledge")
    run_prefix = "Doc" if is_doc else "Eval"

    ds_id = repo.create_dataset(
        name=f"{mode_label} ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
        description="Saved automatically from Evaluate workspace",
        version="1.0",
        is_sample=False,
        questions=[
            {
                "question_id": "QE-01",
                "category": category,
                "prompt": bundle["question"],
                "expected_answer": bundle["expected"] or (bundle["verified_answer"] or "Not provided"),
                "evaluation_method": resolve_effective_method(
                    "auto",
                    bundle["expected"] or (bundle["verified_answer"] or ""),
                    question=bundle["question"],
                ),
                "difficulty": "medium",
            }
        ],
    )
    q_row = repo.get_dataset_questions(ds_id)[0]
    run_id = repo.create_run(
        run_name=f"{run_prefix}: {bundle['question'][:46]}",
        dataset_id=ds_id,
        dataset_hash=token,
        is_mock=False,
        eval_version=EVAL_METHOD_VERSION,
        config=bundle["params"],
        weights=dict(st.session_state.scoring_weights),
        model_ids=[r["model"] for r in results],
        total_tasks=len(results),
        status=status,
    )
    repo.update_run_counts(run_id, completed_tasks=len(results), failed_tasks=fail_n)
    for r in results:
        m = r["model"]
        resp = r["response"]
        ver: VerificationOutcome = r["verification"]
        m_pk = repo.upsert_model(
            provider=m["provider"],
            model_id=m["model_id"],
            display_name=m["display_name"],
            is_mock=False,
        )
        resp_id = repo.save_response(
            run_id=run_id,
            model_id=m_pk,
            question_pk=q_row["id"],
            question_id="QE-01",
            response_text=resp.response_text,
            status=resp.status,
            latency_ms=resp.latency_ms,
            input_tokens=resp.input_tokens,
            output_tokens=resp.output_tokens,
            total_tokens=resp.total_tokens,
            retry_count=resp.retry_count,
            is_mock=False,
            error_type=resp.error_type,
            verification_status=ver.verification_status,
            verified_answer=ver.verified_answer,
            evidence_json=json.dumps(ver.evidence_items),
            judge_json=json.dumps(ver.judge_result) if ver.judge_result else None,
            explanation=ver.explanation,
        )
        if resp.ok:
            sc = score_response(
                {
                    "prompt": bundle["question"],
                    "expected_answer": bundle["expected"] or (ver.verified_answer or ""),
                    "evaluation_method": q_row["evaluation_method"],
                },
                resp.response_text,
                weights=st.session_state.scoring_weights,
            )
            repo.save_score(
                response_id=resp_id,
                method_used=sc.method_used,
                primary_score=sc.primary_score,
                exact_match_score=sc.exact_match_score,
                numeric_score=sc.numeric_score,
                keyword_score=sc.keyword_score,
                similarity_rapidfuzz=sc.similarity_rapidfuzz,
                similarity_tfidf=sc.similarity_tfidf,
                precision_score=sc.precision_score,
                recall_score=sc.recall_score,
                f1_score=sc.f1_score,
                composite_score=sc.composite_score,
                is_heuristic=sc.is_heuristic,
            )
        else:
            repo.log_error(
                run_id=run_id,
                provider=m["provider"],
                model_id=m["model_id"],
                question_id="QE-01",
                error_type=resp.error_type or resp.status,
                message=resp.error_message or "Request failed.",
            )
    saved_map[token] = run_id
    bundle["saved_run_id"] = run_id
    st.session_state.last_run_id = run_id
    st.session_state.quick_saved_token = token
    try:
        list_runs_cached.clear()
        list_datasets_cached.clear()
    except Exception:
        pass
    return run_id


def _render_verification_bundle(bundle: Dict[str, Any]) -> None:
    st.markdown('<h2 class="sub-heading">Verification results</h2>', unsafe_allow_html=True)

    # Verified answer banner
    if bundle.get("verified_answer") and bundle.get("calculation_steps"):
        st.markdown(
            f'<div class="surface surface-accent">'
            f'<span class="muted">Independently verified answer</span>'
            f'<div class="big-answer">{html.escape(str(bundle["verified_answer"]))}</div>'
            f'<span class="muted">Safe calculation: <code>{html.escape(bundle["calculation_steps"])}</code></span>'
            f"</div>",
            unsafe_allow_html=True,
        )
    elif bundle.get("expected"):
        st.markdown(
            f'<div class="surface"><span class="muted">User-provided reference answer (not independently fact-checked)</span><br/>'
            f'<strong>{html.escape(bundle["expected"])}</strong></div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="surface"><span class="muted">No expected answer provided. Independent checks ran where supported.</span></div>',
            unsafe_allow_html=True,
        )

    # Multi-model agreement analysis (never treats consensus as proof!)
    ag = bundle.get("agreement") or {}
    if ag.get("has_comparison"):
        st.info(f"**Multi-model agreement:** {ag['summary']}")

    # Model response cards in aligned columns
    results = bundle["results"]
    cols = st.columns(min(2, max(1, len(results))))
    for idx, r in enumerate(results):
        m = r["model"]
        resp = r["response"]
        ver: VerificationOutcome = r["verification"]
        with cols[idx % len(cols)]:
            st.markdown(
                f'<div class="surface">'
                f'{provider_tag(m["provider"])} {verification_tag(ver.verification_status)}'
                f'<div class="model-name">{html.escape(m["display_name"])}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
            if resp.status == "incomplete_generation":
                render_model_response(resp.response_text, is_incomplete=True, key_suffix=f"eval_{idx}")
            elif resp.ok:
                render_model_response(resp.response_text, is_incomplete=False, key_suffix=f"eval_{idx}")
            else:
                st.error(resp.error_message or f"Request failed ({resp.status}).")

            score_txt = (
                f"{ver.score_pct:.0f}% ({ver.score_kind.replace('_', ' ')})"
                if ver.score_pct is not None
                else "Not scored"
            )
            st.markdown(f"**Why this result?** {ver.explanation}")
            st.caption(
                f"Score: {score_txt} | Response time: {format_seconds(resp.latency_ms)} | "
                f"Tokens: {format_tokens(resp.total_tokens)}"
            )
            if ver.limitations:
                st.caption(f"Limitation: {ver.limitations}")

            with st.expander("Evaluation evidence", expanded=False):
                if ver.evidence_items:
                    for ev in ver.evidence_items:
                        if ev.get("kind") == "document_passage":
                            st.markdown(f"**{ev.get('doc_name')}** — *{ev.get('location')}*")
                            st.markdown(f"> {ev.get('quote')}")
                        elif ev.get("kind") == "calculation":
                            st.write(f"Calculation: `{ev.get('expression')}` = `{ev.get('result')}`")
                        else:
                            st.json(ev)
                else:
                    st.caption("No external evidence or calculation trace recorded for this item.")
                if r.get("judge") and r["judge"].get("ok"):
                    j = r["judge"]
                    st.markdown(f"**AI Judge ({j['judge_model']}):** {j['overall_pct']:.0f}% — {j['summary']}")
                    st.caption(f"Unsupported claims: {j['unsupported_claims']} | {j['disclaimer']}")
                    st.json(j["rubric"])

    # Concise overall evidence-based conclusion + accurate completion summary
    ok_models = [r["model"]["display_name"] for r in results if r["response"].ok]
    inc_models = [r["model"]["display_name"] for r in results if r["response"].status == "incomplete_generation"]
    err_models = [r["model"]["display_name"] for r in results if not r["response"].ok and r["response"].status != "incomplete_generation"]
    if inc_models or err_models:
        msg_parts = [f"Evaluation finished: {len(ok_models)} of {len(results)} models completed successfully."]
        if inc_models:
            msg_parts.append(f"Reached output token limit (Incomplete Generation): {', '.join(inc_models)}.")
        if err_models:
            msg_parts.append(f"Request failed: {', '.join(err_models)}.")
        st.warning(" ".join(msg_parts))
    v_ok = [r["model"]["display_name"] for r in results if r["verification"].verification_status == "Verified Correct"]
    v_bad = [r["model"]["display_name"] for r in results if r["verification"].verification_status == "Verified Incorrect"]
    if v_ok or v_bad:
        parts = []
        if v_ok:
            parts.append(f"Verified correct: {', '.join(v_ok)}.")
        if v_bad:
            parts.append(f"Verified incorrect: {', '.join(v_bad)}.")
        if len(v_ok) >= 2:
            fastest = min([r for r in results if r["model"]["display_name"] in v_ok], key=lambda x: x["response"].latency_ms)
            parts.append(f"Fastest verified correct response: {fastest['model']['display_name']} ({format_seconds(fastest['response'].latency_ms)}).")
        st.success(" ".join(parts))

    saved_map: Dict[str, int] = st.session_state.setdefault("saved_bundle_tokens", {})
    saved_id = saved_map.get(bundle["token"]) or bundle.get("saved_run_id")
    if bundle.get("save_error"):
        st.error(f"Could not automatically save this evaluation to Results: {bundle['save_error']}")

    s1, s2 = st.columns([1.6, 2.4])
    if saved_id:
        if s1.button("View Results", type="primary", width="stretch", key=f"view_res_{bundle['token']}"):
            st.session_state["pending_results_run_id"] = int(saved_id)
            st.session_state.last_run_id = int(saved_id)
            st.session_state.active_page = "Results"
            st.rerun()
        s2.caption(f"Saved automatically to Results as Run #{saved_id} • Requests sent: {bundle.get('api_calls', len(results))}")
    else:
        if s1.button("Retry save to Results", type="primary", width="stretch", key=f"save_bundle_{bundle['token']}"):
            try:
                new_id = _save_bundle_to_db(bundle)
                bundle.pop("save_error", None)
                if new_id:
                    st.success(f"Saved as Run #{new_id}.")
                    st.rerun()
            except Exception as exc:
                st.error(f"Save failed: {exc}")
        s2.caption(f"Total requests sent: {bundle.get('api_calls', len(results))}")


def _render_advanced_settings() -> Dict[str, Any]:
    ep = st.session_state.eval_params
    with st.expander("Advanced settings", expanded=False):
        a1, a2, a3, a4 = st.columns(4)
        temp = a1.slider("Temperature", 0.0, 1.5, float(ep["temperature"]), 0.1, key="adv_temp")
        max_tok = a2.number_input("Max output tokens", 64, 4096, int(ep.get("max_tokens", 1024)), 64, key="adv_max_tok")
        num_ctx = a3.number_input("Ollama context (8 GB safe)", 512, 8192, int(ep.get("num_ctx", 2048)), 512, key="adv_ctx")
        timeout_s = a4.number_input("Timeout (seconds)", 5, 180, int(ep["timeout_seconds"]), 5, key="adv_to")
        sys_p = st.text_area("System prompt", value=str(ep["system_prompt"]), height=72, key="adv_sys")
        return {
            "temperature": temp,
            "max_tokens": int(max_tok),
            "num_ctx": int(num_ctx),
            "timeout_seconds": int(timeout_s),
            "system_prompt": sys_p,
            "max_retries": int(ep["max_retries"]),
            "delay_seconds": float(ep["delay_seconds"]),
        }


def _render_judge_picker(catalog: Dict[str, Dict[str, Any]], key_prefix: str) -> Optional[Dict[str, Any]]:
    use_judge = st.checkbox(
        "Enable optional AI-as-a-Judge for unverified open-ended answers",
        value=False,
        key=f"{key_prefix}_use_judge",
        help="Uses an extra request per unverified response. AI Judge assessments are clearly labeled as AI-assisted judgments, not proven facts.",
    )
    if not use_judge or not catalog:
        return None
    j_label = st.selectbox("Select AI Judge model", options=list(catalog.keys()), key=f"{key_prefix}_judge_model")
    return catalog[j_label]


def _render_quick_mode(catalog: Dict[str, Dict[str, Any]], meta: Dict[str, Any]) -> None:
    models = _render_model_multiselect(catalog, "qe")
    question = st.text_area(
        "Question",
        placeholder="Example: 23 + 65   or   What is 20% of 150?   or   Explain how SQL indexes work.",
        height=105,
        max_chars=MAX_PROMPT_CHARS,
        key="qe_question",
    )
    expected = st.text_input(
        "Expected answer (optional)",
        placeholder="Leave blank to let the verification engine check independently where possible",
        key="qe_expected",
    )
    approach = st.selectbox(
        "Evaluation approach",
        options=list(APPROACH_LABELS.keys()),
        index=0,
        format_func=lambda k: APPROACH_LABELS[k],
        key="qe_approach",
    )
    evidence_text = ""
    source_url = ""
    if approach == "evidence_judge":
        evidence_text = st.text_area(
            "Supporting reference text / evidence (optional)",
            placeholder="Paste authoritative text to verify model answers against...",
            height=90,
            key="qe_evidence",
        )
        source_url = st.text_input(
            "Trusted source URL (optional citation note — not fetched automatically)",
            placeholder="https://...",
            key="qe_source_url",
        )
    else:
        with st.expander("Attach supporting evidence text or source URL (optional)", expanded=False):
            evidence_text = st.text_area("Supporting evidence", height=80, key="qe_evidence_opt")
            source_url = st.text_input(
                "Trusted source URL (optional citation note — not fetched automatically)",
                placeholder="https://...",
                key="qe_source_url_opt",
            )

    # Live safe math preview before sending any request
    if question.strip():
        expr, val = solve_math_question(question)
        if expr and val is not None:
            calc_str = format_clean_number(val)
            if expected.strip():
                ref_chk = verify_reference_answer(question, expected)
                if ref_chk.status == "mismatch":
                    st.warning(f"**Reference Mismatch:** {ref_chk.explanation}")
                else:
                    st.caption(ref_chk.explanation)
            else:
                st.caption(f"Math detected: `{expr}` will be independently verified (expected answer not required).")

    judge_model = _render_judge_picker(catalog, "qe")
    params_cfg = _render_advanced_settings()

    est_reqs = len(models) * (2 if judge_model else 1)
    st.caption(
        f"Selected models: **{len(models)}** | Planned requests: **{len(models)} generation**"
        + (f" + up to **{len(models)} judge** (total max {est_reqs})" if judge_model else "")
    )

    if st.button("Run and verify", type="primary", disabled=(not models or not question.strip()), key="qe_run_btn"):
        bundle = _execute_question_across_models(
            models=models,
            question=question.strip(),
            expected=expected.strip(),
            approach=approach,
            passages=None,
            evidence_text=evidence_text,
            params_cfg=params_cfg,
            judge_model=judge_model,
            preloaded_ollama=meta["ollama_loaded"],
            ollama_url=meta["ollama_url"],
        )
        if source_url.strip():
            for r in bundle["results"]:
                r["verification"].evidence_items.append(
                    {"kind": "source_url", "url": source_url.strip(), "note": "User-provided citation URL (not automatically fetched)."}
                )
        bundle["mode"] = "quick"
        try:
            _save_bundle_to_db(bundle)
        except Exception as exc:
            bundle["save_error"] = str(exc)
        st.session_state.qe_bundle = bundle
        st.rerun()

    if "qe_bundle" in st.session_state:
        bundle = st.session_state.qe_bundle
        if bundle["question"] != question.strip() or bundle["expected"] != expected.strip():
            st.warning("Inputs changed since the last run. Click **Run and verify** to evaluate your updated question.")
        _render_verification_bundle(bundle)


def _render_dataset_mode(catalog: Dict[str, Dict[str, Any]], meta: Dict[str, Any]) -> None:
    repo = get_repository()
    models = _render_model_multiselect(catalog, "ds_eval")
    datasets = repo.list_datasets()
    if not datasets:
        st.info("No datasets found. Upload a CSV, JSON, or DOCX dataset in Datasets.")
        return

    ds_map = {d["id"]: f"{d['name']} ({d['question_count']} questions)" for d in datasets}
    preselect = st.session_state.pop("preselect_dataset_id", None)
    ds_keys = list(ds_map.keys())
    ds_idx = ds_keys.index(preselect) if preselect in ds_keys else 0
    ds_id = st.selectbox("Select dataset", options=ds_keys, index=ds_idx, format_func=lambda k: ds_map[k], key="de_ds_pick")

    qs = repo.get_dataset_questions(ds_id)
    if not qs:
        st.info("This dataset has no questions yet.")
        return

    cats = sorted({q["category"] for q in qs})
    cat_pick = st.multiselect("Filter categories", cats, default=cats, key="de_cats")
    filtered = [q for q in qs if q["category"] in cat_pick]
    q_labels = {q["question_id"]: f"{q['question_id']}: {q['prompt'][:70]}" for q in filtered}
    with st.expander(f"Select specific questions (optional — defaults to first N of {len(filtered)})", expanded=False):
        specific_qids = st.multiselect(
            "Choose specific question IDs",
            options=list(q_labels.keys()),
            format_func=lambda k: q_labels[k],
            key=f"de_specific_qids_{ds_id}",
        )
    if specific_qids:
        selected_qs = [q for q in filtered if q["question_id"] in specific_qids]
    else:
        max_cap = min(len(filtered), PUBLIC_MAX_BATCH_QUESTIONS) if is_public_demo_mode() else len(filtered)
        max_n = st.number_input("Number of questions to evaluate", 1, max(1, max_cap), min(5, max_cap), key="de_n")
        selected_qs = filtered[: int(max_n)]
    if is_public_demo_mode() and len(selected_qs) > PUBLIC_MAX_BATCH_QUESTIONS:
        st.warning(f"Public cloud mode limits each batch run to {PUBLIC_MAX_BATCH_QUESTIONS} questions.")
        selected_qs = selected_qs[:PUBLIC_MAX_BATCH_QUESTIONS]
    run_name = st.text_input("Run name", value=f"{repo.get_dataset(ds_id)['name']} ({len(selected_qs)}Q)", key="de_run_name")
    params_cfg = _render_advanced_settings()

    st.caption(
        f"Selected models: **{len(models)}** | Questions: **{len(selected_qs)}** | "
        f"Planned sequential requests: **{len(models) * len(selected_qs)}**"
    )
    if st.button("Run dataset evaluation", type="primary", disabled=(not models or not selected_qs), key="de_run_btn"):
        selections = [
            ModelSelection(provider=m["provider"], model_id=m["model_id"], display_name=m["display_name"], is_mock=False)
            for m in models
        ]
        gen = GenerationParams(
            temperature=float(params_cfg["temperature"]),
            max_tokens=int(params_cfg["max_tokens"]),
            num_ctx=int(params_cfg["num_ctx"]),
            system_prompt=str(params_cfg["system_prompt"]),
            timeout_seconds=int(params_cfg["timeout_seconds"]),
            max_retries=int(params_cfg["max_retries"]),
        )
        bar = st.progress(0.0, text="Starting sequential evaluation...")
        status_box = st.empty()

        def _on_prog(p: RunProgress) -> None:
            bar.progress(p.fraction, text=f"{p.completed_tasks}/{p.total_tasks} • {p.current_model} • {p.current_question_id}")
            status_box.caption(p.last_message)

        runner = EvaluationRunner(repo)
        res = runner.execute(
            run_name=run_name.strip() or f"Dataset eval {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            dataset_id=ds_id,
            questions=selected_qs,
            models=selections,
            params=gen,
            weights=st.session_state.scoring_weights,
            delay_seconds=float(params_cfg["delay_seconds"]),
            session_overrides=st.session_state.session_overrides,
            on_progress=_on_prog,
        )
        st.session_state.last_run_id = res.run_id
        st.session_state["pending_results_run_id"] = res.run_id
        try:
            list_runs_cached.clear()
            list_datasets_cached.clear()
        except Exception:
            pass
        lbl, _ = friendly_run_status(res.status)
        if res.status == "completed":
            st.success(f"{lbl}: {res.succeeded_tasks} of {res.total_tasks} evaluations completed.")
        else:
            st.warning(
                f"{lbl}: {res.succeeded_tasks} completed, {res.failed_tasks} incomplete or failed. "
                "Completed results are saved and unsuccessful models can be retried in Results."
            )
        st.session_state.active_page = "Results"
        st.rerun()


def _render_document_mode(catalog: Dict[str, Dict[str, Any]], meta: Dict[str, Any]) -> None:
    st.markdown(
        "Upload a `.docx` reference document locally. Passages are extracted on your machine and matched to model answers "
        "so you can inspect exact supporting quotes and locations."
    )
    up_doc = st.file_uploader("Upload reference document (.docx, max 5 MB)", type=["docx"], key="doc_eval_uploader")
    if up_doc is not None:
        from datasets.docx_parser import DocxSecurityError, parse_docx_as_document

        try:
            parsed = parse_docx_as_document(up_doc.getvalue(), up_doc.name)
            st.session_state["doc_eval_passages"] = parsed.passages
            st.session_state["doc_eval_name"] = parsed.filename
            for w in parsed.warnings:
                st.warning(w)
            st.success(f"Extracted {len(parsed.passages)} readable passage(s) locally from '{parsed.filename}'.")
        except DocxSecurityError as exc:
            st.error(f"Document rejected: {exc}")
            return

    passages: List[EvidencePassage] = st.session_state.get("doc_eval_passages") or []
    if passages:
        with st.expander(f"Preview extracted text ({len(passages)} passages)", expanded=False):
            for p in passages[:12]:
                st.markdown(f"**{p.location}** — {html.escape(p.text[:300])}")
        st.caption("Privacy notice: Sending questions to a cloud Gemini model may include your question text. Full documents are NOT uploaded automatically.")

    models = _render_model_multiselect(catalog, "doc")
    doc_q = st.text_area("Question about the document", height=95, key="doc_q_input")
    params_cfg = _render_advanced_settings()

    if st.button("Evaluate against document", type="primary", disabled=(not models or not passages or not doc_q.strip()), key="doc_run_btn"):
        bundle = _execute_question_across_models(
            models=models,
            question=doc_q.strip(),
            expected="",
            approach="evidence_judge",
            passages=passages,
            evidence_text="",
            params_cfg=params_cfg,
            judge_model=None,
            preloaded_ollama=meta["ollama_loaded"],
            ollama_url=meta["ollama_url"],
        )
        bundle["mode"] = "document"
        try:
            _save_bundle_to_db(bundle)
        except Exception as exc:
            bundle["save_error"] = str(exc)
        st.session_state.doc_bundle = bundle
        st.rerun()

    if "doc_bundle" in st.session_state:
        _render_verification_bundle(st.session_state.doc_bundle)


def render() -> None:
    render_header(
        "Evaluate",
        "1. Choose AI models  →  2. Ask a question or upload a dataset  →  3. Click Evaluate  →  4. Inspect verified answer & best model.",
    )
    catalog, meta = _discover_active_models()
    any_ready = _render_provider_status_bar(meta)
    render_status_glossary()

    if not any_ready:
        st.error(
            "No live AI models are currently available. Configure GEMINI_API_KEY in Settings, "
            "or start your local Ollama server with at least one installed model, then click Refresh models. "
            "Simulated/demo responses are disabled."
        )
        return

    modes = ["Quick Evaluation", "Dataset Evaluation", "Document Evaluation"]
    pending_mode = st.session_state.pop("pending_eval_mode", None)
    if pending_mode in modes:
        st.session_state["eval_mode_radio"] = pending_mode
    mode = st.radio("Evaluation mode", options=modes, horizontal=True, key="eval_mode_radio")
    st.divider()

    if mode == "Quick Evaluation":
        _render_quick_mode(catalog, meta)
    elif mode == "Dataset Evaluation":
        _render_dataset_mode(catalog, meta)
    else:
        _render_document_mode(catalog, meta)
