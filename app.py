"""AI Evaluation Pipeline: 6-section multi-model evaluation & verification workspace."""

from __future__ import annotations

import streamlit as st

from config import APP_NAME
from ui.pages import compare, datasets_page, evaluate, models_page, results, settings_page
from ui.theme import (
    LOGO_PATH,
    get_active_theme_name,
    get_repository,
    init_session_state,
    inject_theme_css,
)

st.set_page_config(
    page_title=APP_NAME,
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else None,
    layout="wide",
    initial_sidebar_state="auto",
)

SECTIONS = {
    "Evaluate": evaluate.render,
    "Results": results.render,
    "Compare": compare.render,
    "Datasets": datasets_page.render,
    "Models": models_page.render,
    "Settings": settings_page.render,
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
            is_active = (page_name == current)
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
        next_theme = st.selectbox(
            "Appearance",
            options=["dark", "light"],
            index=0 if theme_now == "dark" else 1,
            format_func=lambda v: "NOIRÉ Obsidian (Dark)" if v == "dark" else "NOIRÉ Parchment (Light)",
            key="sidebar_theme_select",
        )
        if next_theme != theme_now:
            from ui.theme import save_ui_preferences

            st.session_state.theme_mode = next_theme
            save_ui_preferences(theme_mode=next_theme)
            st.rerun()

    SECTIONS[st.session_state.active_page]()


if __name__ == "__main__":
    main()
