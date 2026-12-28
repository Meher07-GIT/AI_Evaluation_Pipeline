"""Models page: Connect AI Providers (Gemini, Ollama, optional Groq/OpenAI/Anthropic/DeepSeek)."""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from config import FREE_TIER_MODELS, PROVIDER_POLICY, get_api_key, get_ollama_base_url, is_cloud_environment, is_public_demo_mode, mask_key
from providers.factory import create_provider
from providers.ollama_provider import inspect_ollama_server
from ui.theme import provider_tag, render_header, status_tag


def _render_optional_key_card(provider_key: str) -> None:
    policy = PROVIDER_POLICY[provider_key]
    overrides = st.session_state.session_overrides
    env_var = policy["env_var"]
    key_val = get_api_key(provider_key, session_overrides=overrides)
    allowed = bool(policy["free_tier_allowed"])

    if key_val and allowed:
        badge = status_tag("Connected", "ok")
    elif key_val and not allowed:
        badge = status_tag("Key Set • Blocked (Zero-Budget)", "warn")
    else:
        badge = status_tag("Not Connected", "neutral")

    with st.expander(f"{policy['display_name']} — {policy['tier_label']}", expanded=(provider_key == "groq")):
        st.markdown(
            f"{badge} <span class='muted'>Credential: <code>{mask_key(key_val)}</code></span><br/>"
            f"<span class='muted'>{policy['website_note']}</span>",
            unsafe_allow_html=True,
        )
        with st.form(f"connect_form_{provider_key}"):
            entered = st.text_input(
                f"Session {env_var} (in memory only)",
                value=overrides.get(env_var, ""),
                type="password",
                help=f"For persistent local use, add {env_var} to your local .env file. Never committed or stored in SQLite.",
            )
            b1, b2 = st.columns(2)
            connect_btn = b1.form_submit_button("Save session key", type="primary")
            disconnect_btn = b2.form_submit_button("Disconnect")
        if connect_btn:
            updated = dict(overrides)
            if entered.strip():
                updated[env_var] = entered.strip()
            else:
                updated.pop(env_var, None)
            st.session_state.session_overrides = updated
            st.session_state.pop(f"discovered_{provider_key}_models", None)
            st.success(f"Updated session key for {policy['display_name']} in memory only.")
            st.rerun()
        if disconnect_btn:
            updated = dict(overrides)
            updated.pop(env_var, None)
            st.session_state.session_overrides = updated
            st.session_state.pop(f"discovered_{provider_key}_models", None)
            st.info(f"Disconnected {policy['display_name']} from this session.")
            st.rerun()

        c1, c2, _ = st.columns([1.4, 1.4, 2.2])
        sample_model = FREE_TIER_MODELS[provider_key][0].model_id if FREE_TIER_MODELS.get(provider_key) else "default"
        if c1.button("Test connection", disabled=not bool(key_val), key=f"test_{provider_key}", width="stretch"):
            with st.spinner(f"Testing {policy['display_name']}..."):
                res = create_provider(provider_key, sample_model, session_overrides=overrides).test_connection()
            if res.ok:
                st.success(res.message)
                if res.available_models:
                    st.session_state[f"discovered_{provider_key}_models"] = res.available_models
            else:
                st.error(res.message)
        if c2.button("Refresh models", disabled=not bool(key_val), key=f"ref_{provider_key}", width="stretch"):
            found = create_provider(provider_key, sample_model, session_overrides=overrides).list_available_models()
            if found:
                st.session_state[f"discovered_{provider_key}_models"] = found
                st.success(f"Listed {len(found)} model(s).")
            else:
                st.warning("Could not list models. Check API key and network access.")

        disc = st.session_state.get(f"discovered_{provider_key}_models") or []
        if disc:
            st.caption("Available models: " + ", ".join(disc[:12]) + (" ..." if len(disc) > 12 else ""))
        elif not allowed:
            st.caption("Zero-budget policy: paid-only models remain disabled for evaluation execution.")


def render() -> None:
    render_header(
        "Models",
        "Connect AI providers, inspect live Gemini free-tier models, and discover installed local Ollama models dynamically.",
    )
    overrides = st.session_state.session_overrides

    top_l, top_r = st.columns([3, 1.4])
    with top_r:
        if st.button("Refresh installed models", type="primary", width="stretch", key="models_refresh_btn"):
            st.session_state.pop("ollama_status_cache", None)
            st.rerun()

    # Primary Cloud Provider: Google Gemini
    st.markdown('<h2 class="sub-heading">Cloud Models — Gemini (Primary)</h2>', unsafe_allow_html=True)
    gemini_key = get_api_key("gemini", session_overrides=overrides)
    if gemini_key:
        st.markdown(
            f"{provider_tag('gemini')} {status_tag('Connected', 'ok')} "
            '<span class="muted">Standing free tier via Google AI Studio. Confirm quota via Test connection.</span>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f"{provider_tag('gemini')} {status_tag('Not Connected', 'warn')} "
            '<span class="muted">Set GEMINI_API_KEY in .env or Settings to enable Gemini cloud models.</span>',
            unsafe_allow_html=True,
        )
    discovered = st.session_state.get("discovered_gemini_models") or []
    gemini_ids = list(dict.fromkeys([m.model_id for m in FREE_TIER_MODELS["gemini"]] + discovered))
    spec_map = {m.model_id: m for m in FREE_TIER_MODELS["gemini"]}
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Model ID": mid,
                    "Display name": spec_map[mid].display_name if mid in spec_map else mid,
                    "Status": "Ready (verify quota)" if gemini_key else "Not Connected",
                    "Notes": spec_map[mid].notes if mid in spec_map else "Discovered via Gemini API.",
                }
                for mid in gemini_ids
            ]
        ),
        width="stretch",
        hide_index=True,
    )
    gc1, gc2, _ = st.columns([1.4, 1.6, 2.2])
    default_test_model = discovered[0] if discovered else gemini_ids[0]
    if gc1.button("Test Gemini connection", disabled=not bool(gemini_key), width="stretch"):
        with st.spinner("Testing Gemini..."):
            res = create_provider("gemini", default_test_model, session_overrides=overrides).test_connection()
        st.success(res.message) if res.ok else st.error(res.message)
    if gc2.button("Discover Gemini models", disabled=not bool(gemini_key), width="stretch"):
        with st.spinner("Querying Gemini free-tier models..."):
            found = create_provider("gemini", default_test_model, session_overrides=overrides).list_available_models()
        if found:
            st.session_state.discovered_gemini_models = found
            st.success(f"Discovered {len(found)} free-eligible models.")
            st.rerun()
        else:
            st.warning("Could not list live Gemini models. Verify API key and network access.")

    # Primary Local Provider: Ollama
    st.markdown('<h2 class="sub-heading">Local Models — Ollama (Primary)</h2>', unsafe_allow_html=True)
    if is_public_demo_mode() or is_cloud_environment():
        st.info(
            "Local Ollama is unavailable and disabled in public cloud mode. Cloud deployments never expose your laptop "
            "or local Ollama server to the public internet. Run locally to use Ollama."
        )
        ollama_st = None
    else:
        ollama_url = get_ollama_base_url(session_overrides=overrides)
        if "ollama_status_cache" not in st.session_state:
            st.session_state["ollama_status_cache"] = inspect_ollama_server(ollama_url, timeout=3.0)
        ollama_st = st.session_state["ollama_status_cache"]

    if ollama_st is None:
        pass
    elif not ollama_st.reachable:
        st.markdown(
            f"{provider_tag('ollama')} {status_tag('Server unavailable', 'err')} "
            f'<span class="muted">{html.escape(ollama_st.error_message)}</span>',
            unsafe_allow_html=True,
        )
    elif not ollama_st.installed_models:
        st.markdown(
            f"{provider_tag('ollama')} {status_tag('Server connected', 'ok')} {status_tag('No models installed', 'warn')}",
            unsafe_allow_html=True,
        )
    else:
        loaded_n = len(ollama_st.loaded_model_names)
        st.markdown(
            f"{provider_tag('ollama')} {status_tag('Server connected', 'ok')} "
            f"{status_tag(f'{len(ollama_st.installed_models)} installed', 'ok')} "
            f"{status_tag(f'{loaded_n} loaded in memory', 'accent' if loaded_n else 'neutral')}",
            unsafe_allow_html=True,
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Model ID": m.name,
                        "Status": "Currently loaded" if m.is_loaded else "Installed (not loaded)",
                        "Size": m.size_gb_label,
                        "Parameters": m.parameter_size or "Unknown",
                        "Quantization": m.quantization or "Unknown",
                        "Context": str(m.context_length) if m.context_length else "Unknown",
                    }
                    for m in ollama_st.installed_models
                ]
            ),
            width="stretch",
            hide_index=True,
        )
        ot1, ot2, _ = st.columns([2.2, 1.5, 1.5])
        target = ot1.selectbox("Select installed model to test", options=[m.name for m in ollama_st.installed_models], key="models_test_ollama_pick")
        if ot2.button("Test Ollama model", width="stretch"):
            res = create_provider("ollama", target, session_overrides=overrides).test_connection()
            st.success(res.message) if res.ok else st.error(res.message)

    # Connect Optional AI Providers
    st.markdown('<h2 class="sub-heading">Connect AI Providers (Optional)</h2>', unsafe_allow_html=True)
    st.caption(
        "You never need to configure every provider. Consumer website subscriptions (ChatGPT Plus, Claude Pro, DeepSeek chat) "
        "are separate from developer API billing. Paid-only providers remain disabled for execution under zero-budget mode."
    )
    for opt_prov in ("groq", "openai", "anthropic", "deepseek"):
        _render_optional_key_card(opt_prov)
