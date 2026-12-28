"""AI Evaluation Pipeline: 6-section multi-model evaluation & verification workspace.

Cold-start optimized: only the currently selected page module is imported per run.
Permanent Obsidian Dark theme with Inter sidebar navigation.
"""

from __future__ import annotations

import importlib

import streamlit as st
import streamlit.components.v1 as components

from config import APP_NAME
from ui.theme import (
    get_repository,
    init_session_state,
    inject_theme_css,
)

st.set_page_config(
    page_title=APP_NAME,
    layout="wide",
    initial_sidebar_state="auto",
)

SECTIONS: dict[str, tuple[str, str]] = {
    "Evaluate": ("ui.pages.evaluate", ":material/play_arrow:"),
    "Results": ("ui.pages.results", ":material/assessment:"),
    "Compare": ("ui.pages.compare", ":material/compare_arrows:"),
    "Datasets": ("ui.pages.datasets_page", ":material/database:"),
    "Models": ("ui.pages.models_page", ":material/memory:"),
    "Settings": ("ui.pages.settings_page", ":material/settings:"),
}


def _maybe_collapse_mobile_sidebar() -> None:
    """Auto-collapse the sidebar after navigation on mobile viewports (<= 809px)."""
    if not st.session_state.pop("_collapse_mobile_sidebar", False):
        return
    components.html(
        """
        <script>
        try {
            const win = window.parent;
            if (win && win.innerWidth <= 809) {
                const doc = win.document;
                const btn =
                    doc.querySelector('[data-testid="stSidebarCollapseButton"] button') ||
                    doc.querySelector('[data-testid="stSidebarHeader"] button') ||
                    doc.querySelector('button[aria-label*="Collapse" i]') ||
                    doc.querySelector('section[data-testid="stSidebar"] button[data-testid="stBaseButton-headerNoPadding"]');
                if (btn) {
                    setTimeout(() => { try { btn.click(); } catch (e) {} }, 60);
                }
            }
        } catch (e) {}
        </script>
        """,
        height=0,
    )


def main() -> None:
    init_session_state()
    inject_theme_css()
    get_repository()

    with st.sidebar:
        st.markdown(f'<p class="brand-name">{APP_NAME}</p>', unsafe_allow_html=True)

        current = st.session_state.get("active_page", "Evaluate")
        if current not in SECTIONS:
            current = "Evaluate"

        for page_name, (_module_path, nav_icon) in SECTIONS.items():
            is_active = page_name == current
            if st.button(
                page_name,
                key=f"nav_btn_{page_name}",
                icon=nav_icon,
                type="primary" if is_active else "secondary",
                width="stretch",
            ):
                if not is_active:
                    st.session_state.active_page = page_name
                    st.session_state._collapse_mobile_sidebar = True
                    st.rerun()

    _maybe_collapse_mobile_sidebar()

    active = st.session_state.active_page
    if active not in SECTIONS:
        active = "Evaluate"
    with st.spinner(f"Loading {active}..."):
        module = importlib.import_module(SECTIONS[active][0])
    module.render()


if __name__ == "__main__":
    main()
