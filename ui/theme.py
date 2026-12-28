"""NOIRÉ official design system adaptation (extracted from noirei.framer.website).

Exact extracted tokens:
- Dark Obsidian: #0d0c0a | Charcoal: #16140f | Surface: #1a1813 | Elevated: #221f19
- Parchment Ivory: #f2ede4 | Cream: #f7f3ec | Linen: #eee8dd | Stone: #c9c0b2
- Antique Brass Accent: #b9966a (deep #a6835a)
- Semantic Sage: #6e8b6a | Semantic Terracotta: #a65a4e
- Breakpoints: Desktop >=1200px | Tablet 810px-1199.98px | Mobile <=809.98px
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict

import streamlit as st

from config import (
    DATABASE_PATH,
    DEFAULT_SCORING_WEIGHTS,
    EvaluationDefaults,
    REPORTS_DIR,
    VERIFICATION_STATUS_GLOSSARY,
)
from database.repository import DatabaseRepository

LOGO_PATH: Path = Path(__file__).resolve().parent.parent / "assets" / "logo.svg"
UI_PREFS_PATH: Path = REPORTS_DIR / "ui_preferences.json"

FONT_SIZE_STEPS: tuple[int, ...] = (14, 17, 20, 23)
FONT_SIZE_LABELS: Dict[int, str] = {
    14: "Small — 14px",
    17: "Default — 17px",
    20: "Large — 20px",
    23: "Extra Large — 23px",
}
DEFAULT_FONT_SIZE: int = 17

THEMES: Dict[str, Dict[str, str]] = {
    "light": {
        "bg": "#F2EDE4",
        "surface": "#F7F3EC",
        "elevated": "#EEE8DD",
        "text": "#1A1813",
        "muted": "#4E4940",  # Slightly deepened from #6b655a for WCAG AA+ readability on #f2ede4
        "border": "#C9C0B2",
        "border_soft": "rgba(26, 24, 19, 0.14)",
        "accent": "#B9966A",
        "accent_deep": "#8A6A42",
        "accent_hover": "#A6835A",
        "accent_text": "#0D0C0A",
        "accent_soft": "#E8DFD0",
        "sidebar_bg": "#16140F",
        "sidebar_text": "#F2EDE4",
        "sidebar_muted": "#A39C8F",
        "sidebar_hover": "#221F19",
        "sidebar_active": "#221F19",
        "sidebar_border": "rgba(242, 237, 228, 0.14)",
        "hero_bg": "#0D0C0A",
        "hero_text": "#F2EDE4",
        "hero_muted": "#C9C0B2",
        "sec_btn_bg": "#F7F3EC",
        "sec_btn_text": "#1A1813",
        "sec_btn_border": "#C9C0B2",
        "sec_btn_hover": "#EEE8DD",
        "ok_fg": "#3F5F3C",
        "ok_bg": "#E9EFE8",
        "ok_bd": "#6E8B6A",
        "err_fg": "#823D32",
        "err_bg": "#F5EAE7",
        "err_bd": "#A65A4E",
        "warn_fg": "#7C5E35",
        "warn_bg": "#F3ECE0",
        "warn_bd": "#B9966A",
        "neutral_fg": "#4E4940",
        "neutral_bg": "#EEE8DD",
        "neutral_bd": "#C9C0B2",
    },
    "dark": {
        "bg": "#0D0C0A",
        "surface": "#1A1813",
        "elevated": "#221F19",
        "text": "#F2EDE4",
        "muted": "#C9C0B2",
        "border": "rgba(242, 237, 228, 0.16)",
        "border_soft": "rgba(242, 237, 228, 0.12)",
        "accent": "#B9966A",
        "accent_deep": "#B9966A",
        "accent_hover": "#A6835A",
        "accent_text": "#0D0C0A",
        "accent_soft": "#221F19",
        "sidebar_bg": "#16140F",
        "sidebar_text": "#F2EDE4",
        "sidebar_muted": "#A39C8F",
        "sidebar_hover": "#221F19",
        "sidebar_active": "#221F19",
        "sidebar_border": "rgba(242, 237, 228, 0.12)",
        "hero_bg": "#1A1813",
        "hero_text": "#F2EDE4",
        "hero_muted": "#C9C0B2",
        "sec_btn_bg": "#1A1813",
        "sec_btn_text": "#F2EDE4",
        "sec_btn_border": "#C9C0B2",
        "sec_btn_hover": "#221F19",
        "ok_fg": "#9BB897",
        "ok_bg": "#1C241B",
        "ok_bd": "#6E8B6A",
        "err_fg": "#D89388",
        "err_bg": "#2A1B18",
        "err_bd": "#A65A4E",
        "warn_fg": "#DEC098",
        "warn_bg": "#262016",
        "warn_bd": "#B9966A",
        "neutral_fg": "#C9C0B2",
        "neutral_bg": "#221F19",
        "neutral_bd": "rgba(242, 237, 228, 0.18)",
    },
}


@st.cache_resource(show_spinner=False)
def get_repository() -> DatabaseRepository:
    repo = DatabaseRepository(DATABASE_PATH)
    repo.ensure_sample_dataset()
    repo.recover_interrupted_runs(stale_after_seconds=180)
    return repo


def load_ui_preferences(path: Path = UI_PREFS_PATH) -> Dict[str, Any]:
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def save_ui_preferences(
    *,
    theme_mode: str | None = None,
    font_size_px: int | None = None,
    path: Path = UI_PREFS_PATH,
) -> None:
    try:
        current = load_ui_preferences(path)
        if theme_mode is not None and theme_mode in THEMES:
            current["theme_mode"] = theme_mode
        if font_size_px is not None:
            current["font_size_px"] = _snap_font_size(font_size_px)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(current, indent=2), encoding="utf-8")
    except Exception:
        pass


def _snap_font_size(value: Any) -> int:
    try:
        num = int(value)
    except (TypeError, ValueError):
        return DEFAULT_FONT_SIZE
    return min(FONT_SIZE_STEPS, key=lambda s: abs(s - num))


def get_active_font_size() -> int:
    if "font_size_px" in st.session_state:
        return _snap_font_size(st.session_state["font_size_px"])
    return DEFAULT_FONT_SIZE


def set_active_font_size(px: int, *, persist: bool = True) -> int:
    snapped = _snap_font_size(px)
    st.session_state["font_size_px"] = snapped
    if persist:
        save_ui_preferences(font_size_px=snapped)
    return snapped


def get_type_scale(base_px: int | None = None) -> Dict[str, int]:
    b = _snap_font_size(base_px if base_px is not None else get_active_font_size())
    return {
        "base": b,
        "h1": round(b * 2.12),
        "h2": round(b * 1.47),
        "h3": round(b * 1.18),
        "nav": max(13, b - 1),
        "btn": max(13, b - 1),
        "btn_min_h": max(44, round(b * 2.55)),
        "input": b,
        "table": max(13, b - 2),
        "caption": max(13, b - 3),
        "brand": max(19, round(b * 1.35)),
        "hero": round(b * 1.95),
        "big_answer": round(b * 2.20),
        "num": round(b * 1.18),
        "chart_title": round(b * 1.18),
        "chart_label": max(12, b - 2),
    }


def get_active_theme_name() -> str:
    val = str(st.session_state.get("theme_mode", "dark")).lower()
    return val if val in THEMES else "dark"


def get_theme_tokens() -> Dict[str, str]:
    return THEMES[get_active_theme_name()]


def init_session_state() -> None:
    defaults = EvaluationDefaults()
    prefs = load_ui_preferences()
    if "theme_mode" not in st.session_state:
        saved_theme = str(prefs.get("theme_mode", "dark")).lower()
        st.session_state.theme_mode = saved_theme if saved_theme in THEMES else "dark"
    if "font_size_px" not in st.session_state:
        st.session_state.font_size_px = _snap_font_size(prefs.get("font_size_px", DEFAULT_FONT_SIZE))
    if "session_overrides" not in st.session_state:
        st.session_state.session_overrides = {}
    if "eval_params" not in st.session_state:
        st.session_state.eval_params = {
            "temperature": defaults.temperature,
            "max_tokens": defaults.max_tokens,
            "num_ctx": defaults.num_ctx,
            "system_prompt": defaults.system_prompt,
            "timeout_seconds": defaults.timeout_seconds,
            "delay_seconds": defaults.delay_seconds,
            "max_retries": defaults.max_retries,
        }
    if "scoring_weights" not in st.session_state:
        st.session_state.scoring_weights = dict(DEFAULT_SCORING_WEIGHTS)
    if "active_page" not in st.session_state:
        st.session_state.active_page = "Evaluate"
    if "stop_evaluation" not in st.session_state:
        st.session_state.stop_evaluation = False
    if "eval_busy" not in st.session_state:
        st.session_state.eval_busy = False
    if "quick_saved_token" not in st.session_state:
        st.session_state.quick_saved_token = None


def inject_theme_css() -> None:
    t = get_theme_tokens()
    sc = get_type_scale()
    st.markdown(
        f"""
        <style>
        /* Fluid mobile-first foundation */
        *, *::before, *::after {{ box-sizing: border-box; }}
        html, body, .stApp, [data-testid="stAppViewContainer"] {{
            background-color: {t['bg']};
            color: {t['text']};
            font-family: "Satoshi", "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
            font-size: {sc['base']}px;
            line-height: 1.55;
            overflow-x: hidden;
            max-width: 100vw;
        }}
        h1, h2, h3, .page-heading, .sub-heading, .brand-name, .rec-hero-winner {{
            font-family: "Boska", Georgia, "Times New Roman", serif;
            font-weight: 500;
            letter-spacing: -0.02em;
        }}
        header[data-testid="stHeader"] {{
            background-color: {t['bg']};
            border-bottom: 1px solid {t['border_soft']};
        }}
        footer {{ visibility: hidden; }}
        .block-container {{
            max-width: 1400px;
            width: 100%;
            padding: 1.5rem clamp(0.85rem, 3vw, 2.5rem) 3rem clamp(0.85rem, 3vw, 2.5rem);
            margin: 0 auto;
        }}

        /* NOIRÉ Editorial Sidebar (Obsidian/Charcoal with Antique Brass active bar) */
        section[data-testid="stSidebar"] {{
            background-color: {t['sidebar_bg']} !important;
            border-right: 1px solid {t['sidebar_border']} !important;
            min-width: 235px;
            max-width: 270px;
        }}
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span,
        section[data-testid="stSidebar"] label,
        section[data-testid="stSidebar"] div[data-testid="stWidgetLabel"] p {{
            color: {t['sidebar_text']} !important;
            font-size: {sc['nav']}px !important;
            overflow-wrap: anywhere;
        }}
        section[data-testid="stSidebar"] hr {{ border-color: {t['sidebar_border']} !important; }}
        section[data-testid="stSidebar"] div[data-baseweb="select"] > div {{
            background-color: {t['sidebar_hover']} !important;
            color: {t['sidebar_text']} !important;
            border: 1px solid {t['sidebar_border']} !important;
            border-radius: 2px !important;
            font-size: {sc['nav']}px !important;
        }}
        .brand-name {{
            font-size: {sc['brand']}px;
            font-weight: 700;
            color: {t['sidebar_text']} !important;
            margin: 0.45rem 0 0 0;
            line-height: 1.15;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            overflow-wrap: anywhere;
        }}
        .brand-desc {{
            font-size: {max(12, sc['caption'] - 1)}px !important;
            color: {t['sidebar_muted']} !important;
            letter-spacing: 0.14em;
            text-transform: uppercase;
            margin: 0.25rem 0 1.25rem 0;
        }}

        /* Editorial Headings & Fluid Typography */
        .page-heading {{
            font-size: clamp(26px, 3.2vw, {sc['h1']}px);
            color: {t['text']};
            margin: 0 0 0.4rem 0;
            line-height: 1.15;
            overflow-wrap: anywhere;
        }}
        .page-desc {{
            font-size: {sc['base']}px;
            color: {t['muted']};
            margin: 0 0 1.4rem 0;
            max-width: 78ch;
        }}
        .sub-heading {{
            font-size: clamp(20px, 2.2vw, {sc['h2']}px);
            color: {t['text']};
            margin: 1.6rem 0 0.65rem 0;
            overflow-wrap: anywhere;
        }}
        .muted {{ color: {t['muted']}; font-size: {sc['caption']}px; line-height: 1.5; }}
        .big-answer {{
            font-family: "Boska", Georgia, serif;
            font-size: clamp(26px, 3vw, {sc['big_answer']}px);
            font-weight: 700;
            font-variant-numeric: tabular-nums;
            line-height: 1.12;
            color: {t['accent']};
            margin: 0.25rem 0;
            overflow-wrap: anywhere;
        }}
        .num {{ font-size: {sc['num']}px; font-variant-numeric: tabular-nums; font-weight: 700; color: {t['text']}; }}

        /* NOIRÉ Sharp Editorial Surfaces (2px radius, hairline borders) */
        .surface {{
            background-color: {t['surface']};
            border: 1px solid {t['border']};
            border-radius: 2px;
            padding: 1.1rem 1.3rem;
            margin-bottom: 0.95rem;
            color: {t['text']};
            font-size: {sc['base']}px;
            overflow-wrap: anywhere;
            word-break: break-word;
            min-width: 0;
        }}
        .surface-accent {{ border-left: 3px solid {t['accent']}; }}
        .rec-hero {{
            background-color: {t['hero_bg']};
            color: {t['hero_text']};
            border: 1px solid {t['accent']};
            border-radius: 2px;
            padding: 1.45rem 1.7rem;
            margin: 0.6rem 0 1.1rem 0;
            overflow-wrap: anywhere;
        }}
        .rec-hero-label {{
            font-size: {max(12, sc['caption'] - 1)}px;
            text-transform: uppercase;
            letter-spacing: 0.18em;
            color: {t['accent']};
            font-weight: 500;
            margin-bottom: 0.35rem;
        }}
        .rec-hero-winner {{
            font-size: clamp(24px, 2.8vw, {sc['hero']}px);
            color: {t['hero_text']};
            line-height: 1.18;
            margin-bottom: 0.45rem;
            overflow-wrap: anywhere;
        }}
        .rec-hero-body {{ font-size: {sc['base']}px; color: {t['hero_text']}; line-height: 1.55; }}
        .rec-hero-stats {{ font-size: {sc['caption']}px; color: {t['hero_muted']}; margin-top: 0.7rem; letter-spacing: 0.02em; }}

        /* Status Tags (Sage / Terracotta / Antique Brass / Stone) */
        .tag {{
            display: inline-block;
            font-size: {max(12, sc['caption'] - 1)}px;
            font-weight: 500;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            padding: 0.22rem 0.6rem;
            border-radius: 2px;
            border: 1px solid {t['neutral_bd']};
            color: {t['neutral_fg']};
            background-color: {t['neutral_bg']};
            margin: 0 0.4rem 0.25rem 0;
            vertical-align: middle;
        }}
        .tag-ok {{ color: {t['ok_fg']}; background-color: {t['ok_bg']}; border-color: {t['ok_bd']}; }}
        .tag-err {{ color: {t['err_fg']}; background-color: {t['err_bg']}; border-color: {t['err_bd']}; }}
        .tag-warn {{ color: {t['warn_fg']}; background-color: {t['warn_bg']}; border-color: {t['warn_bd']}; }}
        .tag-accent {{ color: {t['accent_deep']}; background-color: {t['accent_soft']}; border-color: {t['accent']}; }}

        a {{ color: {t['accent']} !important; text-decoration: underline !important; text-underline-offset: 3px; }}
        input[type="radio"], input[type="checkbox"] {{ accent-color: {t['accent']} !important; }}
        span[data-baseweb="tag"] {{
            background-color: {t['accent_soft']} !important;
            color: {t['text']} !important;
            border: 1px solid {t['accent']} !important;
            border-radius: 2px !important;
            font-size: {sc['caption']}px !important;
            max-width: 100% !important;
            overflow-wrap: anywhere !important;
        }}

        /* Touch-friendly 44px+ buttons (2px NOIRÉ radius) */
        .stButton > button,
        .stDownloadButton > button,
        .stFormSubmitButton > button,
        .stLinkButton > a {{
            font-family: "Satoshi", "Inter", "Segoe UI", system-ui, sans-serif !important;
            font-size: {sc['btn']}px !important;
            min-height: {sc['btn_min_h']}px !important;
            padding: 0.55rem 1.2rem !important;
            background-color: {t['sec_btn_bg']} !important;
            color: {t['sec_btn_text']} !important;
            border: 1px solid {t['sec_btn_border']} !important;
            border-radius: 2px !important;
            font-weight: 500 !important;
            letter-spacing: 0.04em !important;
            box-shadow: none !important;
            text-decoration: none !important;
            white-space: normal !important;
            line-height: 1.3 !important;
        }}
        .stButton > button p, .stDownloadButton > button p, .stFormSubmitButton > button p,
        .stButton > button span, .stDownloadButton > button span, .stFormSubmitButton > button span {{
            color: inherit !important;
            font-size: {sc['btn']}px !important;
        }}
        .stButton > button[kind="primary"],
        .stFormSubmitButton > button[kind="primary"] {{
            background-color: {t['accent']} !important;
            color: {t['accent_text']} !important;
            border: 1px solid {t['accent']} !important;
            font-weight: 600 !important;
        }}
        .stButton > button:disabled,
        .stFormSubmitButton > button:disabled {{
            opacity: 0.5 !important;
            color: {t['muted']} !important;
            background-color: {t['elevated']} !important;
            border-color: {t['border']} !important;
        }}
        @media (hover: hover) and (pointer: fine) {{
            .stButton > button[kind="primary"]:hover,
            .stFormSubmitButton > button[kind="primary"]:hover {{
                background-color: {t['accent_hover']} !important;
                border-color: {t['accent_hover']} !important;
                color: {t['accent_text']} !important;
            }}
            .stButton > button:hover,
            .stDownloadButton > button:hover {{
                border-color: {t['accent']} !important;
            }}
            section[data-testid="stSidebar"] .stButton > button:hover {{
                background-color: {t['sidebar_hover']} !important;
                color: {t['accent']} !important;
            }}
        }}
        @media (prefers-reduced-motion: reduce) {{
            *, *::before, *::after {{ transition: none !important; animation: none !important; }}
        }}

        /* Sidebar nav buttons */
        section[data-testid="stSidebar"] .stButton > button {{
            justify-content: flex-start !important;
            text-align: left !important;
            margin-bottom: 0.3rem !important;
            padding: 0.65rem 0.95rem !important;
            border-color: transparent !important;
            background-color: transparent !important;
            color: {t['sidebar_text']} !important;
            letter-spacing: 0.08em !important;
            text-transform: uppercase !important;
            font-size: {max(13, sc['nav'] - 1)}px !important;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] {{
            background-color: {t['sidebar_active']} !important;
            color: {t['accent']} !important;
            border: 1px solid {t['sidebar_border']} !important;
            border-left: 3px solid {t['accent']} !important;
            font-weight: 600 !important;
        }}

        /* Forms, tables, uploaders & expanders */
        [data-testid="stFileUploaderDropzone"] {{
            background-color: {t['surface']} !important;
            border: 1px dashed {t['accent']} !important;
            border-radius: 2px !important;
        }}
        [data-testid="stFileUploaderDropzone"] button {{
            background-color: {t['sec_btn_bg']} !important;
            color: {t['sec_btn_text']} !important;
            border: 1px solid {t['sec_btn_border']} !important;
            border-radius: 2px !important;
            min-height: 44px !important;
        }}
        div[data-testid="stWidgetLabel"] label, div[data-testid="stWidgetLabel"] p {{
            font-size: {sc['btn']}px !important;
            font-weight: 500 !important;
            color: {t['text']} !important;
        }}
        .stMarkdown p, .stMarkdown li {{ font-size: {sc['base']}px; line-height: 1.55; color: {t['text']}; overflow-wrap: anywhere; }}
        .stCaption, [data-testid="stCaptionContainer"] p {{ font-size: {sc['caption']}px !important; color: {t['muted']} !important; }}
        textarea, input[type="text"], input[type="password"], input[type="number"] {{
            font-family: "Satoshi", "Inter", "Segoe UI", system-ui, sans-serif !important;
            font-size: {sc['input']}px !important;
            min-height: {sc['btn_min_h']}px;
            background-color: {t['surface']} !important;
            color: {t['text']} !important;
            border: 1px solid {t['border']} !important;
            border-radius: 2px !important;
            width: 100% !important;
        }}
        div[data-baseweb="select"] > div {{
            font-size: {sc['input']}px !important;
            min-height: {sc['btn_min_h']}px;
            background-color: {t['surface']} !important;
            color: {t['text']} !important;
            border-color: {t['border']} !important;
            border-radius: 2px !important;
        }}
        div[data-testid="stDataFrame"] {{
            max-width: 100% !important;
            overflow-x: auto !important;
        }}
        div[data-testid="stDataFrame"],
        div[data-testid="stDataFrame"] * {{ font-size: {sc['table']}px !important; }}
        div[data-testid="stExpander"] {{
            background-color: {t['surface']};
            border: 1px solid {t['border']};
            border-radius: 2px;
        }}
        div[data-testid="stExpander"] summary p {{ font-size: {sc['btn']}px !important; font-weight: 500 !important; color: {t['text']} !important; }}
        div[data-testid="stAlert"] {{ border-radius: 2px; border: 1px solid {t['border']}; font-size: {sc['btn']}px !important; }}
        hr {{ border-color: {t['border']} !important; margin: 1.5rem 0 !important; }}
        button:focus-visible, input:focus-visible, textarea:focus-visible, select:focus-visible, a:focus-visible {{
            outline: 2px solid {t['accent']} !important;
            outline-offset: 2px !important;
        }}

        /* NOIRÉ Responsive Breakpoints: Tablet (810-1199.98px) & Mobile (<=809.98px) */
        div[data-testid="stHorizontalBlock"] {{ flex-wrap: wrap !important; gap: 0.75rem; }}
        div[data-testid="stColumn"] {{ min-width: 0 !important; }}
        div[data-testid="stPlotlyChart"] {{ max-width: 100% !important; overflow-x: auto !important; }}

        @media (max-width: 1199.98px) and (min-width: 810px) {{
            div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{
                flex: 1 1 calc(50% - 0.75rem) !important;
                min-width: 240px !important;
            }}
        }}
        @media (max-width: 809.98px) {{
            .block-container {{ padding: 1rem 0.85rem 2.5rem 0.85rem; }}
            div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{
                flex: 1 1 100% !important;
                width: 100% !important;
                min-width: 100% !important;
            }}
            section[data-testid="stSidebar"] {{ min-width: 0 !important; max-width: 82vw !important; }}
            .surface {{ padding: 0.9rem 1rem; }}
            .rec-hero {{ padding: 1.1rem 1.15rem; }}
        }}
        @media (max-width: 380px) {{
            .block-container {{ padding: 0.75rem 0.65rem 2rem 0.65rem; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header(title: str, description: str) -> None:
    st.markdown(f'<h1 class="page-heading">{title}</h1>', unsafe_allow_html=True)
    if description:
        st.markdown(f'<p class="page-desc">{description}</p>', unsafe_allow_html=True)


def status_tag(label: str, tone: str = "neutral") -> str:
    cls = {"ok": "tag-ok", "err": "tag-err", "warn": "tag-warn", "accent": "tag-accent"}.get(tone, "")
    return f'<span class="tag {cls}">{label}</span>'


def verification_tag(status: str) -> str:
    tone_map = {
        "Verified Correct": "ok",
        "Verified Incorrect": "err",
        "Evidence Supported": "ok",
        "Evidence Conflict": "err",
        "Matches Provided Reference": "ok",
        "Reference Match": "ok",
        "Reference Mismatch": "warn",
        "Partial Match": "warn",
        "AI-Assessed": "accent",
        "Incomplete Generation": "warn",
        "Pending Review": "warn",
        "Unverified": "neutral",
        "Request Failed": "err",
    }
    return status_tag(status, tone_map.get(status, "neutral"))


def friendly_run_status(raw_status: str) -> tuple[str, str]:
    s = str(raw_status or "").strip().lower()
    mapping = {
        "running": ("Running", "accent"),
        "completed": ("Completed Successfully", "ok"),
        "completed_with_errors": ("Completed With Errors", "warn"),
        "partial": ("Completed With Errors", "warn"),
        "quota_paused": ("Completed With Errors (Quota Paused)", "warn"),
        "interrupted": ("Interrupted", "warn"),
        "cancelled": ("Cancelled", "warn"),
        "failed": ("Failed", "err"),
    }
    return mapping.get(s, (raw_status.replace("_", " ").title(), "neutral"))


def render_model_response(
    text: str,
    *,
    is_incomplete: bool = False,
    key_suffix: str = "ans",
) -> None:
    raw = str(text or "")
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL | re.IGNORECASE)
    unclosed = "<think>" in cleaned.lower()
    cleaned = re.sub(r"<think>.*$", "", cleaned, flags=re.DOTALL | re.IGNORECASE).strip()

    if is_incomplete or unclosed:
        st.warning("Incomplete Generation: output stopped before finishing (not scored as incorrect).")
    if not cleaned:
        st.caption("No final answer text was produced.")
        return
    if len(cleaned) > 900:
        st.markdown(cleaned[:700] + "...")
        with st.expander("View full answer", expanded=False):
            st.markdown(cleaned)
    else:
        st.markdown(cleaned)
    with st.expander("Copy answer", expanded=False):
        st.code(cleaned, language=None)


def provider_tag(provider: str) -> str:
    p = str(provider).lower()
    if p == "ollama":
        return '<span class="tag tag-accent">Local • Ollama</span>'
    if p == "gemini":
        return '<span class="tag">Cloud • Gemini</span>'
    if p == "groq":
        return '<span class="tag">Cloud • Groq Free</span>'
    return f'<span class="tag">{provider.title()}</span>'


def source_tag(is_mock: bool) -> str:
    if is_mock:
        return '<span class="tag tag-warn">Archived mock</span>'
    return '<span class="tag tag-ok">Live</span>'


def render_status_glossary() -> None:
    with st.expander("What do verification statuses mean?", expanded=False):
        for name, desc in VERIFICATION_STATUS_GLOSSARY.items():
            st.markdown(f"{verification_tag(name)} <span class='muted'>{desc}</span>", unsafe_allow_html=True)


def format_seconds(latency_ms: Any) -> str:
    if latency_ms is None or (isinstance(latency_ms, float) and latency_ms != latency_ms):
        return "Not available"
    return f"{float(latency_ms) / 1000.0:.2f} s"


def format_pct(value: Any) -> str:
    if value is None or (isinstance(value, float) and value != value):
        return "Not available"
    return f"{float(value):.1f}%"


def format_tokens(value: Any) -> str:
    if value is None or (isinstance(value, float) and value != value):
        return "Not available"
    return f"{int(value)}"
