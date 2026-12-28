"""Settings screen: Gemini key, dynamic Ollama endpoint, Appearance, DB maintenance & Diagnostics.

No Demo/Mock mode toggle or simulated response switches appear in this interface.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from config import (
    DEFAULT_OLLAMA_BASE_URL,
    PROJECT_ROOT,
    get_api_key,
    get_ollama_base_url,
    is_cloud_environment,
    is_public_demo_mode,
    mask_key,
    sanitize_dataframe_for_csv,
)
from providers.factory import create_provider
from providers.ollama_provider import inspect_ollama_server
from ui.theme import (
    DEFAULT_FONT_SIZE,
    FONT_SIZE_LABELS,
    FONT_SIZE_STEPS,
    get_active_font_size,
    get_active_theme_name,
    get_repository,
    get_type_scale,
    provider_tag,
    render_header,
    save_ui_preferences,
    set_active_font_size,
    set_active_theme_name,
    status_tag,
)

NOTEBOOK_PATH: Path = PROJECT_ROOT / "notebooks" / "AI_Evaluation_Pipeline.ipynb"


def render() -> None:
    repo = get_repository()
    render_header(
        "Settings",
        "Configure Gemini free-tier access, your local Ollama endpoint, appearance, backups, and redacted diagnostics.",
    )
    overrides = st.session_state.session_overrides

    # Gemini API
    st.markdown('<h2 class="sub-heading">Cloud Models — Gemini API</h2>', unsafe_allow_html=True)
    if is_public_demo_mode():
        st.warning("Public deployment guard is active. Shared host API keys are disabled; enter your own key for this session only.")
    gemini_key = get_api_key("gemini", session_overrides=overrides)
    st.markdown(
        f"{provider_tag('gemini')} {status_tag('Configured' if gemini_key else 'Not configured', 'ok' if gemini_key else 'warn')} "
        f'<span class="muted">Masked key: <code>{mask_key(gemini_key)}</code> | Free tier only</span>',
        unsafe_allow_html=True,
    )
    with st.form("settings_gemini_form"):
        entered_key = st.text_input(
            "Session GEMINI_API_KEY (kept in memory only)",
            value=overrides.get("GEMINI_API_KEY", ""),
            type="password",
            help="For persistent local setup, store GEMINI_API_KEY in your local .env file. Keys are never saved in SQLite.",
        )
        c1, c2 = st.columns(2)
        apply_g = c1.form_submit_button("Apply session key", type="primary")
        clear_g = c2.form_submit_button("Clear session key")
    if apply_g:
        updated = dict(overrides)
        if entered_key.strip():
            updated["GEMINI_API_KEY"] = entered_key.strip()
        else:
            updated.pop("GEMINI_API_KEY", None)
        st.session_state.session_overrides = updated
        st.success("Session key updated in memory only.")
        st.rerun()
    if clear_g:
        updated = dict(overrides)
        updated.pop("GEMINI_API_KEY", None)
        st.session_state.session_overrides = updated
        st.info("Session key cleared.")
        st.rerun()

    # Ollama endpoint
    st.markdown('<h2 class="sub-heading">Local Models — Ollama Endpoint</h2>', unsafe_allow_html=True)
    if is_public_demo_mode() or is_cloud_environment():
        st.info("Local Ollama endpoint configuration is disabled in cloud mode to prevent internal network requests.")
    else:
        current_url = get_ollama_base_url(session_overrides=overrides)
        if "ollama_status_cache" not in st.session_state:
            with st.spinner("Checking local Ollama server..."):
                st.session_state["ollama_status_cache"] = inspect_ollama_server(current_url, timeout=2.5)
        ollama_st = st.session_state["ollama_status_cache"]
        st.markdown(
            f"{provider_tag('ollama')} "
            f"{status_tag('Connected' if ollama_st.reachable else 'Unavailable', 'ok' if ollama_st.reachable else 'err')} "
            f'<span class="muted">{len(ollama_st.installed_models)} installed model(s) at <code>{html.escape(current_url)}</code></span>',
            unsafe_allow_html=True,
        )
        with st.form("settings_ollama_form"):
            new_url = st.text_input("Ollama server URL", value=current_url, help=f"Default: {DEFAULT_OLLAMA_BASE_URL}")
            save_url = st.form_submit_button("Save & check Ollama endpoint")
        if save_url:
            updated = dict(overrides)
            updated["OLLAMA_BASE_URL"] = new_url.strip() or DEFAULT_OLLAMA_BASE_URL
            st.session_state.session_overrides = updated
            st.session_state.pop("ollama_status_cache", None)
            st.rerun()

    # Appearance
    st.markdown('<h2 class="sub-heading">Appearance</h2>', unsafe_allow_html=True)
    current_theme = get_active_theme_name()
    st.session_state["settings_theme_radio"] = current_theme

    def _on_settings_theme_change() -> None:
        set_active_theme_name(st.session_state["settings_theme_radio"])

    st.radio(
        "Theme",
        options=["dark", "light"],
        format_func=lambda v: "NOIRÉ Obsidian (Dark)" if v == "dark" else "NOIRÉ Parchment (Light)",
        horizontal=True,
        key="settings_theme_radio",
        on_change=_on_settings_theme_change,
    )

    # Typography (Global adjustable font size — persisted locally)
    st.markdown('<h3 style="margin:1.1rem 0 0.4rem 0;">Typography</h3>', unsafe_allow_html=True)
    cur_px = get_active_font_size()
    # Keep radio widget synchronized with Increase / Decrease / Reset button clicks
    st.session_state["settings_font_size_radio"] = cur_px

    def _on_font_radio_change() -> None:
        set_active_font_size(st.session_state["settings_font_size_radio"])

    def _step_font(target_px: int) -> None:
        set_active_font_size(target_px)
        st.session_state["settings_font_size_radio"] = target_px

    st.radio(
        "Global font size",
        options=list(FONT_SIZE_STEPS),
        format_func=lambda v: FONT_SIZE_LABELS[v],
        horizontal=True,
        key="settings_font_size_radio",
        on_change=_on_font_radio_change,
    )

    fb1, fb2, fb3, _ = st.columns([1.2, 1.2, 1.4, 1.4])
    idx_now = FONT_SIZE_STEPS.index(cur_px)
    fb1.button(
        "Decrease (−)",
        disabled=(idx_now == 0),
        width="stretch",
        key="font_dec_btn",
        on_click=_step_font,
        args=(FONT_SIZE_STEPS[max(0, idx_now - 1)],),
    )
    fb2.button(
        "Increase (+)",
        disabled=(idx_now == len(FONT_SIZE_STEPS) - 1),
        width="stretch",
        key="font_inc_btn",
        on_click=_step_font,
        args=(FONT_SIZE_STEPS[min(len(FONT_SIZE_STEPS) - 1, idx_now + 1)],),
    )
    fb3.button(
        "Reset to default",
        disabled=(cur_px == DEFAULT_FONT_SIZE),
        width="stretch",
        key="font_reset_btn",
        on_click=_step_font,
        args=(DEFAULT_FONT_SIZE,),
    )

    sc = get_type_scale(cur_px)
    st.markdown(
        f'<div class="surface">'
        f'<span class="muted">Live typography preview ({FONT_SIZE_LABELS[cur_px]})</span>'
        f'<div style="font-family:&quot;Source Serif 4&quot;,Cambria,serif;font-style:italic;font-weight:700;font-size:{sc["h2"]}px;margin:0.35rem 0 0.25rem 0;">Heading sample (Source Serif 4 Bold Italic)</div>'
        f'<div style="font-family:&quot;Source Serif 4&quot;,Cambria,serif;font-style:normal;font-weight:700;font-size:{sc["model_name"]}px;margin:0.2rem 0 0.15rem 0;">Gemini 3.5 Flash Lite (Source Serif 4 Bold — Model Name)</div>'
        f'<div style="font-family:&quot;IBM Plex Mono&quot;,monospace;font-size:{sc["num"]}px;margin:0.1rem 0 0.3rem 0;">gemini-3.8-flash • 0.84 s • 94.2% (IBM Plex Mono)</div>'
        f'<div style="font-family:&quot;Inter&quot;,sans-serif;font-style:italic;font-size:{sc["caption"]}px;margin-bottom:0.25rem;">Supporting explanation and helper text (Inter Italic).</div>'
        f'<div style="font-size:{sc["base"]}px;font-weight:400;line-height:1.55;">'
        f'Readable body text scales immediately across navigation, inputs, answers, tables, and charts without restarting.'
        f'</div>'
        f'<div class="muted" style="margin-top:0.35rem;">Caption text ({sc["caption"]}px) • Tables ({sc["table"]}px) • Chart labels ({sc["chart_label"]}px)</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # Secondary sections collapsed
    st.markdown('<h2 class="sub-heading">Maintenance & diagnostics</h2>', unsafe_allow_html=True)
    with st.expander("Database health, backups, and archived mock records", expanded=False):
        diag = repo.integrity_check()
        mock_n = repo.get_run_archived_mock_count()
        st.markdown(
            '<div class="surface">'
            f"<strong>Integrity:</strong> {'OK' if diag['integrity_ok'] else 'Needs attention'} | "
            f"FK violations: {diag['foreign_key_violations']} | "
            f"Size: {diag['db_size_bytes'] / 1024.0:.1f} KB<br/>"
            f'<span class="muted">Datasets: {diag["table_counts"].get("datasets", 0)} | '
            f'Questions: {diag["table_counts"].get("test_questions", 0)} | '
            f'Live runs: {len(repo.list_runs(include_mock=False))} | '
            f'Archived/excluded mock runs: {mock_n} | '
            f'Errors: {diag["table_counts"].get("error_logs", 0)}</span></div>',
            unsafe_allow_html=True,
        )
        if mock_n:
            st.caption(
                f"{mock_n} historical mock run(s) remain preserved on disk but are excluded from live workspace analytics and rankings."
            )
            if st.button("Archive mock runs flag", key="set_archive_mocks"):
                cnt = repo.archive_mock_runs()
                st.success(f"Marked {cnt} historical mock run(s) as archived without deleting any data.")
        b1, b2, _ = st.columns([1.4, 1.5, 2.2])
        b1.download_button(
            "Backup database (JSON)",
            data=repo.export_full_backup_bytes(),
            file_name="ai_evaluation_pipeline_backup.json",
            mime="application/json",
            width="stretch",
        )
        if NOTEBOOK_PATH.exists():
            b2.download_button(
                "Download Colab notebook",
                data=NOTEBOOK_PATH.read_bytes(),
                file_name="AI_Evaluation_Pipeline.ipynb",
                mime="application/json",
                width="stretch",
            )
        if is_public_demo_mode():
            st.info("Database restore and administrative modifications are disabled in public cloud mode.")
        else:
            restore_file = st.file_uploader("Restore from JSON backup", type=["json"], key="set_restore")
            if restore_file is not None and st.button("Restore backup"):
                try:
                    payload = json.loads(restore_file.getvalue().decode("utf-8-sig"))
                    ids = repo.import_full_backup_payload(payload)
                    st.success(f"Restored {len(ids)} run(s) non-destructively.")
                except Exception as exc:
                    st.error(f"Restore failed: {exc}")

    with st.expander("Technical diagnostics (redacted error logs)", expanded=False):
        if is_public_demo_mode():
            st.info("Global error logs are restricted in public cloud mode.")
        else:
            errs = repo.list_errors(limit=100)
            if not errs:
                st.caption("No errors logged.")
            else:
                err_df = pd.DataFrame(errs)[["created_at", "provider", "model_id", "question_id", "error_type", "message_redacted"]]
                st.dataframe(err_df, width="stretch", hide_index=True)
                e1, e2 = st.columns([1.3, 2.7])
                e1.download_button(
                    "Export logs CSV",
                    data=sanitize_dataframe_for_csv(err_df).to_csv(index=False).encode("utf-8"),
                    file_name="error_logs_redacted.csv",
                    mime="text/csv",
                    width="stretch",
                )
                with e2:
                    chk = st.checkbox("Confirm clearing all error logs", key="set_clear_errs_chk")
                    if st.button("Clear error logs", disabled=not chk):
                        deleted = repo.clear_errors()
                        st.success(f"Cleared {deleted} error log record(s).")
                        st.rerun()
