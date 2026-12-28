"""AI Evaluation Pipeline: 6-section multi-model evaluation & verification workspace.

Cold-start optimized: only the currently selected page module is imported per run.
"""

from __future__ import annotations

import importlib

import streamlit as st

from config import APP_NAME
from ui.theme import (
    LOGO_PATH,
    get_active_theme_name,
    get_repository,
    init_session_state,
    inject_theme_css,
    set_active_theme_name,
)

st.set_page_config(
    page_title=APP_NAME,
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else None,
    layout="wide",
    initial_sidebar_state="auto",
)

SECTIONS = {
    "Evaluate": "ui.pages.evaluate",
    "Results": "ui.pages.results",
    "Compare": "ui.pages.compare",
    "Datasets": "ui.pages.datasets_page",
    "Models": "ui.pages.models_page",
    "Settings": "ui.pages.settings_page",
}


def main() -> None:
    init_session_state()
    inject_theme_css()
    get_repository()

    with st.sidebar:
        if LOGO_PATH.exists():
            st.image(str(LOGO_PATH), width=32)
        st.markdown('<p class="brand-name">NOIRÉ Eval</p>', unsafe_allow_html=True)
        st.markdown('<p class="brand-desc">AI Evaluation Pipeline</p>', unsafe_allow_html=True)

        current = st.session_state.get("active_page", "Evaluate")
        if current not in SECTIONS:
            current = "Evaluate"

        for page_name in SECTIONS:
            is_active = page_name == current
            if st.button(
                page_name,
                key=f"nav_btn_{page_name}",
                type="primary" if is_active else "secondary",
                width="stretch",
            ):
                if not is_active:
                    st.session_state.active_page = page_name
                    st.rerun()

        st.divider()
        theme_now = get_active_theme_name()
        st.session_state["sidebar_theme_select"] = theme_now

        def _on_sidebar_theme_change() -> None:
            set_active_theme_name(st.session_state["sidebar_theme_select"])

        st.selectbox(
            "Appearance",
            options=["dark", "light"],
            format_func=lambda v: "Obsidian (Dark)" if v == "dark" else "Parchment (Light)",
            key="sidebar_theme_select",
            on_change=_on_sidebar_theme_change,
        )

    active = st.session_state.active_page
    if active not in SECTIONS:
        active = "Evaluate"
    with st.spinner(f"Loading {active}..."):
        module = importlib.import_module(SECTIONS[active])
    module.render()


if __name__ == "__main__":
    main()
