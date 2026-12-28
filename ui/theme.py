"""Permanent Obsidian Dark design system with licensed local typography.

Obsidian Dark palette (permanent — no light mode switching):
- Background: #0D0C0A | Sidebar: #16140F | Surface: #1A1813 | Elevated: #221F19
- Primary text: #F2EDE4 | Secondary text: #C9C0B2 | Accent: #B9966A (hover #A6835A)
- Semantic OK: #6E8B6A | Semantic Error: #A65A4E
- Breakpoints: Desktop >=1200px | Tablet 810px-1199.98px | Mobile <=809.98px

Typography (locally bundled SIL OFL 1.1 woff2 — no CDN, no decorative Unicode):
- Inter: sidebar navigation, body copy, buttons, inputs, tables & AI answers
- Inter Italic: instructions, descriptions, placeholders, explanations & helper text
- Source Serif 4 Bold: AI model names, comparison headings
- Source Serif 4 Bold Italic: app title, page & results headings, recommendations
- IBM Plex Mono: model IDs, code, numerical metrics, technical settings
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

from config import (
    DATABASE_PATH,
    DEFAULT_SCORING_WEIGHTS,
    EvaluationDefaults,
    REPORTS_DIR,
    VERIFICATION_STATUS_GLOSSARY,
)
from database.repository import DatabaseRepository

FONTS_DIR: Path = Path(__file__).resolve().parent.parent / "assets" / "fonts"
INTER_FONT_PATH: Path = FONTS_DIR / "InterVariable.woff2"
INTER_ITALIC_FONT_PATH: Path = FONTS_DIR / "InterVariable-Italic.woff2"
IBM_PLEX_MONO_REG_PATH: Path = FONTS_DIR / "IBMPlexMono-Regular.woff2"
IBM_PLEX_MONO_MED_PATH: Path = FONTS_DIR / "IBMPlexMono-Medium.woff2"
IBM_PLEX_MONO_SEMI_PATH: Path = FONTS_DIR / "IBMPlexMono-SemiBold.woff2"
SOURCE_SERIF_BOLD_PATH: Path = FONTS_DIR / "SourceSerif4-Bold.woff2"
SOURCE_SERIF_BI_PATH: Path = FONTS_DIR / "SourceSerif4-BoldItalic.woff2"
UI_PREFS_PATH: Path = REPORTS_DIR / "ui_preferences.json"

UI_FONT_FAMILY = '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif'
MONO_FONT_FAMILY = '"IBM Plex Mono", ui-monospace, "Cascadia Mono", Consolas, monospace'
SERIF_DISPLAY_FAMILY = '"Source Serif 4", Cambria, "Palatino Linotype", serif'

# Adjustable presets anchored at Normal = 19px desktop (17px mobile body)
FONT_SIZE_STEPS: tuple[int, ...] = (16, 19, 22, 25)
FONT_SIZE_LABELS: Dict[int, str] = {
    16: "Small",
    19: "Normal (Default)",
    22: "Large",
    25: "Extra Large",
}
DEFAULT_FONT_SIZE: int = 19

_SCALE_FACTORS: Dict[int, float] = {
    16: 0.88,
    19: 1.00,
    22: 1.12,
    25: 1.24,
}

OBSIDIAN_THEME: Dict[str, str] = {
    "bg": "#0D0C0A",
    "surface": "#1A1813",
    "elevated": "#221F19",
    "text": "#F2EDE4",
    "muted": "#C9C0B2",
    "border": "rgba(242, 237, 228, 0.18)",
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
    "code_bg": "#221F19",
    "code_fg": "#F2EDE4",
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
}

THEMES: Dict[str, Dict[str, str]] = {"dark": OBSIDIAN_THEME}

STATIC_FONTS_DIR: Path = Path(__file__).resolve().parent.parent / "static" / "fonts"


def _font_face_rule(family: str, path: Path, weight: str, style: str = "normal") -> str:
    """Prefer browser-cached static HTTP WOFF2 serving; fall back to base64 only if absent."""
    try:
        static_file = STATIC_FONTS_DIR / path.name
        if static_file.exists():
            return (
                "@font-face {"
                f' font-family: "{family}";'
                f' src: url("/app/static/fonts/{path.name}") format("woff2");'
                f" font-weight: {weight};"
                f" font-style: {style};"
                " font-display: swap;"
                "}"
            )
        if path.exists():
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            return (
                "@font-face {"
                f' font-family: "{family}";'
                f' src: url("data:font/woff2;base64,{encoded}") format("woff2");'
                f" font-weight: {weight};"
                f" font-style: {style};"
                " font-display: swap;"
                "}"
            )
    except Exception:
        pass
    return ""


@st.cache_resource(show_spinner=False)
def _load_bundled_fonts_css() -> str:
    """Embed all locally bundled SIL OFL 1.1 woff2 font files once per server boot."""
    rules = [
        _font_face_rule("Inter", INTER_FONT_PATH, "100 900", "normal"),
        _font_face_rule("Inter", INTER_ITALIC_FONT_PATH, "100 900", "italic"),
        _font_face_rule("IBM Plex Mono", IBM_PLEX_MONO_REG_PATH, "400", "normal"),
        _font_face_rule("IBM Plex Mono", IBM_PLEX_MONO_MED_PATH, "500", "normal"),
        _font_face_rule("IBM Plex Mono", IBM_PLEX_MONO_SEMI_PATH, "600 700", "normal"),
        _font_face_rule("Source Serif 4", SOURCE_SERIF_BOLD_PATH, "700", "normal"),
        _font_face_rule("Source Serif 4", SOURCE_SERIF_BI_PATH, "700", "italic"),
    ]
    return "\n".join(r for r in rules if r)


@st.cache_resource(show_spinner=False)
def get_repository() -> DatabaseRepository:
    repo = DatabaseRepository(DATABASE_PATH)
    repo.ensure_sample_dataset()
    repo.recover_interrupted_runs(stale_after_seconds=180)
    return repo


@st.cache_data(ttl=15, show_spinner=False)
def list_datasets_cached(db_path_str: str) -> List[Dict[str, Any]]:
    """Short-TTL cached dataset summary query to avoid repeated SQLite reads on reruns."""
    return DatabaseRepository(db_path_str).list_datasets()


@st.cache_data(ttl=15, show_spinner=False)
def list_runs_cached(db_path_str: str, include_mock: bool = False) -> List[Dict[str, Any]]:
    """Short-TTL cached evaluation run listing query."""
    return DatabaseRepository(db_path_str).list_runs(include_mock=include_mock)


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
    font_size_px: int | None = None,
    path: Path = UI_PREFS_PATH,
) -> None:
    try:
        current = load_ui_preferences(path)
        current.pop("theme_mode", None)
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
    """Return desktop target pixel values scaled proportionally from Normal (19px)."""
    snapped = _snap_font_size(base_px if base_px is not None else get_active_font_size())
    k = _SCALE_FACTORS.get(snapped, 1.0)
    return {
        "base": round(19 * k),
        "brand": round(24 * k),
        "h1": round(40 * k),
        "h2": round(30 * k),
        "h3": round(24 * k),
        "model_name": round(24 * k),
        "nav": round(16 * k),
        "input": round(18 * k),
        "btn": round(17 * k),
        "btn_min_h": max(44, round(46 * k)),
        "table": round(17 * k),
        "chart_title": round(23 * k),
        "chart_label": max(14, round(16 * k)),
        "caption": max(16, round(17 * k)),
        "big_answer": round(42 * k),
        "hero": round(36 * k),
        "num": round(19 * k),
    }


def _fluid_clamp(mobile_px: int, desktop_px: int, k: float, *, floor_px: int = 14) -> str:
    m = max(floor_px, round(mobile_px * k))
    d = max(m, round(desktop_px * k))
    if m == d:
        return f"{d}px"
    slope = (d - m) / (1440 - 390) * 100.0
    intercept = m - (slope / 100.0) * 390.0
    return f"clamp({m}px, {intercept:.2f}px + {slope:.3f}vw, {d}px)"


def get_theme_tokens() -> Dict[str, str]:
    return OBSIDIAN_THEME


def init_session_state() -> None:
    defaults = EvaluationDefaults()
    prefs = load_ui_preferences()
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
    if "saved_bundle_tokens" not in st.session_state:
        st.session_state.saved_bundle_tokens = {}


def inject_theme_css() -> None:
    t = get_theme_tokens()
    sc = get_type_scale()
    k = _SCALE_FACTORS.get(get_active_font_size(), 1.0)
    font_face_css = _load_bundled_fonts_css()

    f_brand = _fluid_clamp(20, 24, k)
    f_h1 = _fluid_clamp(30, 40, k)
    f_h2 = _fluid_clamp(26, 34, k)
    f_h3 = _fluid_clamp(22, 26, k)
    f_score = _fluid_clamp(32, 42, k)

    f_nav = _fluid_clamp(15, 16, k, floor_px=15)
    f_model_serif = _fluid_clamp(21, 24, k)
    f_mono_metric = _fluid_clamp(17, 19, k)
    f_mono_tag = _fluid_clamp(14, 16, k, floor_px=14)

    f_italic = _fluid_clamp(16, 18, k)
    f_body = _fluid_clamp(17, 19, k)
    f_input = _fluid_clamp(16, 18, k)
    f_btn = _fluid_clamp(16, 18, k)
    f_table = _fluid_clamp(15, 17, k)

    st.markdown(
        f"""
        <style>
        {font_face_css}

        :root {{
            color-scheme: dark !important;
            --ui-ease: cubic-bezier(.22, 1, .36, 1);
            --ui-t-micro: 0.20s;
            --font-mono: {MONO_FONT_FAMILY};
            --font-sans: {UI_FONT_FAMILY};
            --font-serif-bi: {SERIF_DISPLAY_FAMILY};
        }}

        /* Permanent Obsidian Dark foundation (system light preference ignored) */
        *, *::before, *::after {{ box-sizing: border-box; }}
        html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
            color-scheme: dark !important;
            background-color: {t['bg']} !important;
            color: {t['text']} !important;
            font-family: {UI_FONT_FAMILY} !important;
            font-size: {f_body};
            line-height: 1.55;
            overflow-x: hidden;
            max-width: 100vw;
        }}

        /* IBM Plex Mono: model IDs, code, metrics, technical settings */
        code, pre, [data-testid="stCode"] code, [data-testid="stCode"] pre {{
            font-family: {MONO_FONT_FAMILY} !important;
            font-style: normal !important;
            background-color: {t['code_bg']} !important;
            color: {t['code_fg']} !important;
            border-radius: 2px;
        }}
        code {{ padding: 0.12rem 0.38rem; border: 1px solid {t['border_soft']}; font-size: 0.94em; }}

        header[data-testid="stHeader"] {{
            background-color: {t['bg']} !important;
            border-bottom: 1px solid {t['border_soft']} !important;
            color: {t['text']} !important;
        }}
        header[data-testid="stHeader"] button,
        header[data-testid="stHeader"] svg,
        header[data-testid="stHeader"] span:not([data-testid="stIconMaterial"]) {{
            color: {t['text']} !important;
            fill: {t['text']} !important;
        }}
        footer {{ visibility: hidden; }}
        .block-container {{
            max-width: 1440px;
            width: 100%;
            padding: 3.9rem clamp(0.9rem, 3vw, 2.5rem) 3rem clamp(0.9rem, 3vw, 2.5rem) !important;
            margin: 0 auto;
        }}

        /* Compact Professional Sidebar (Obsidian Charcoal + Clean Inter Navigation) */
        section[data-testid="stSidebar"] {{
            background-color: {t['sidebar_bg']} !important;
            border-right: 1px solid {t['sidebar_border']} !important;
        }}
        section[data-testid="stSidebar"] > div:first-child {{
            padding-top: 1.1rem !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{
            padding: 0.4rem 0.85rem 1.25rem 0.85rem !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{
            gap: 0.25rem !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stElementContainer"] {{
            margin: 0 !important;
        }}
        @media (min-width: 810px) {{
            section[data-testid="stSidebar"] {{
                min-width: 248px;
                max-width: 272px;
            }}
        }}
        section[data-testid="stSidebar"] p:not(.brand-name),
        section[data-testid="stSidebar"] label,
        section[data-testid="stSidebar"] div[data-testid="stWidgetLabel"] p {{
            color: {t['sidebar_text']} !important;
            font-family: {UI_FONT_FAMILY} !important;
            font-size: {f_nav} !important;
            overflow-wrap: anywhere;
        }}
        section[data-testid="stSidebar"] hr {{ border-color: {t['sidebar_border']} !important; margin: 0.75rem 0 !important; }}
        section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button,
        section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg {{
            color: {t['sidebar_text']} !important;
            fill: {t['sidebar_text']} !important;
        }}

        /* Application Title in Sidebar (clean, no decorative logo) */
        section[data-testid="stSidebar"] p.brand-name,
        .brand-name {{
            font-family: {SERIF_DISPLAY_FAMILY} !important;
            font-style: italic !important;
            font-weight: 700 !important;
            font-size: {f_brand} !important;
            color: {t['sidebar_text']} !important;
            margin: 0.15rem 0 1.0rem 0 !important;
            padding: 0 0 0.7rem 0.15rem !important;
            border-bottom: 1px solid {t['sidebar_border']} !important;
            line-height: 1.2 !important;
            letter-spacing: -0.01em !important;
            overflow-wrap: anywhere;
        }}

        /* Headings: Source Serif 4 Bold Italic */
        .block-container h1,
        .block-container h1.page-heading,
        .stMarkdown h1 {{
            font-family: {SERIF_DISPLAY_FAMILY} !important;
            font-style: italic !important;
            font-weight: 700 !important;
            font-size: {f_h1} !important;
            letter-spacing: -0.02em !important;
            color: {t['text']} !important;
            margin: 0 0 0.45rem 0 !important;
            padding: 0 !important;
            line-height: 1.14 !important;
            overflow-wrap: anywhere;
        }}
        .block-container h2,
        .block-container h2.sub-heading,
        .stMarkdown h2 {{
            font-family: {SERIF_DISPLAY_FAMILY} !important;
            font-style: italic !important;
            font-weight: 700 !important;
            font-size: {f_h2} !important;
            letter-spacing: -0.015em !important;
            color: {t['text']} !important;
            margin: 1.65rem 0 0.65rem 0 !important;
            padding: 0 !important;
            line-height: 1.2 !important;
            overflow-wrap: anywhere;
        }}
        .block-container h3,
        .stMarkdown h3 {{
            font-family: {SERIF_DISPLAY_FAMILY} !important;
            font-style: italic !important;
            font-weight: 700 !important;
            font-size: {f_h3} !important;
            color: {t['text']} !important;
            line-height: 1.25 !important;
            overflow-wrap: anywhere;
        }}
        .conclusion {{
            font-family: {SERIF_DISPLAY_FAMILY} !important;
            font-style: italic !important;
            font-weight: 700 !important;
            font-size: {f_h2} !important;
            color: {t['text']} !important;
            line-height: 1.25;
        }}

        /* Supporting descriptions & helper text: Inter Italic */
        .page-desc,
        .instructions,
        .explanation {{
            font-family: {UI_FONT_FAMILY} !important;
            font-style: italic !important;
            font-weight: 400 !important;
            font-size: {f_italic} !important;
            color: {t['muted']} !important;
            line-height: 1.55;
            max-width: 78ch;
        }}
        .page-desc {{ margin: 0 0 1.4rem 0; }}
        .muted {{
            font-family: {UI_FONT_FAMILY} !important;
            font-style: italic !important;
            color: {t['muted']} !important;
            font-size: {f_italic} !important;
            font-weight: 400;
            line-height: 1.48;
        }}

        /* AI model names & comparison headings: Source Serif 4 Bold upright */
        .model-name {{
            font-family: {SERIF_DISPLAY_FAMILY} !important;
            font-style: normal !important;
            font-size: {f_model_serif} !important;
            font-weight: 700 !important;
            color: {t['text']} !important;
            line-height: 1.28 !important;
            margin: 0.35rem 0 0.15rem 0;
            overflow-wrap: anywhere;
        }}
        .block-container h2.compare-heading,
        h2.compare-heading {{
            font-family: {SERIF_DISPLAY_FAMILY} !important;
            font-style: normal !important;
            font-size: {f_model_serif} !important;
            font-weight: 700 !important;
            color: {t['text']} !important;
            letter-spacing: -0.01em !important;
            margin: 1.65rem 0 0.65rem 0 !important;
            padding: 0 !important;
            line-height: 1.25 !important;
            overflow-wrap: anywhere;
        }}
        .big-answer {{
            font-family: {SERIF_DISPLAY_FAMILY} !important;
            font-style: italic !important;
            font-weight: 700 !important;
            font-size: {f_score} !important;
            font-variant-numeric: tabular-nums;
            line-height: 1.12;
            color: {t['accent']} !important;
            margin: 0.25rem 0;
            overflow-wrap: anywhere;
        }}
        .num,
        .eval-detail,
        .tech-setting {{
            font-family: {MONO_FONT_FAMILY} !important;
            font-style: normal !important;
            font-size: {f_mono_metric} !important;
            font-variant-numeric: tabular-nums;
            font-weight: 500 !important;
            color: {t['text']} !important;
        }}

        /* Surfaces & Recommendation Hero */
        .surface {{
            background-color: {t['surface']};
            border: 1px solid {t['border']};
            border-radius: 2px;
            padding: 1.15rem 1.35rem;
            margin-bottom: 1rem;
            color: {t['text']};
            font-family: {UI_FONT_FAMILY} !important;
            font-size: {f_body};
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
            padding: 1.5rem 1.75rem;
            margin: 0.65rem 0 1.15rem 0;
            overflow-wrap: anywhere;
        }}
        .rec-hero-label {{
            font-family: {MONO_FONT_FAMILY} !important;
            font-size: {f_mono_tag};
            color: {t['accent']};
            font-weight: 500;
            margin-bottom: 0.35rem;
        }}
        .rec-hero-winner {{
            font-family: {SERIF_DISPLAY_FAMILY} !important;
            font-style: normal !important;
            font-weight: 700 !important;
            font-size: {f_model_serif};
            color: {t['hero_text']};
            line-height: 1.26;
            margin-bottom: 0.45rem;
            overflow-wrap: anywhere;
        }}
        .rec-hero-body {{
            font-family: {UI_FONT_FAMILY} !important;
            font-style: italic !important;
            font-size: {f_italic};
            color: {t['hero_text']};
            line-height: 1.55;
        }}
        .rec-hero-stats {{
            font-family: {MONO_FONT_FAMILY} !important;
            font-size: {f_mono_metric};
            color: {t['hero_muted']};
            margin-top: 0.75rem;
            font-variant-numeric: tabular-nums;
        }}

        /* Evaluation Status Tags */
        .tag {{
            display: inline-block;
            font-family: {MONO_FONT_FAMILY} !important;
            font-style: normal !important;
            font-size: {f_mono_tag};
            font-weight: 500;
            padding: 0.24rem 0.62rem;
            border-radius: 2px;
            border: 1px solid {t['neutral_bd']};
            color: {t['neutral_fg']};
            background-color: {t['neutral_bg']};
            margin: 0 0.4rem 0.3rem 0;
            vertical-align: middle;
        }}
        .tag-ok {{ color: {t['ok_fg']}; background-color: {t['ok_bg']}; border-color: {t['ok_bd']}; }}
        .tag-err {{ color: {t['err_fg']}; background-color: {t['err_bg']}; border-color: {t['err_bd']}; }}
        .tag-warn {{ color: {t['warn_fg']}; background-color: {t['warn_bg']}; border-color: {t['warn_bd']}; }}
        .tag-accent {{ color: {t['accent']}; background-color: {t['accent_soft']}; border-color: {t['accent']}; }}

        a {{ color: {t['accent']} !important; text-decoration: underline !important; text-underline-offset: 3px; }}
        input[type="radio"], input[type="checkbox"] {{ accent-color: {t['accent']} !important; }}
        span[data-baseweb="tag"],
        span[data-tag],
        [data-testid="stMultiSelectTagsContainer"] span[data-tag] {{
            background-color: {t['accent_soft']} !important;
            color: {t['text']} !important;
            border: 1px solid {t['accent']} !important;
            border-radius: 2px !important;
            font-family: {UI_FONT_FAMILY} !important;
            font-style: normal !important;
            font-size: {f_nav} !important;
            font-weight: 600 !important;
            max-width: 100% !important;
            height: auto !important;
            padding: 0.28rem 0.6rem !important;
            overflow-wrap: anywhere !important;
            word-break: break-word !important;
        }}
        span[data-baseweb="tag"] span,
        span[data-tag] > span,
        [data-testid="stMultiSelectTagsContainer"] span[data-tag] span {{
            font-family: {UI_FONT_FAMILY} !important;
            font-style: normal !important;
            font-weight: 600 !important;
            font-size: {f_nav} !important;
            white-space: normal !important;
        }}

        /* Buttons (>= 44px touch targets, Inter SemiBold) */
        .stButton > button,
        .stDownloadButton > button,
        .stFormSubmitButton > button,
        .stLinkButton > a {{
            font-family: {UI_FONT_FAMILY} !important;
            font-style: normal !important;
            font-size: {f_btn} !important;
            font-weight: 600 !important;
            min-height: {sc['btn_min_h']}px !important;
            padding: 0.55rem 1.2rem !important;
            background-color: {t['sec_btn_bg']} !important;
            color: {t['sec_btn_text']} !important;
            border: 1px solid {t['sec_btn_border']} !important;
            border-radius: 2px !important;
            box-shadow: none !important;
            text-decoration: none !important;
            white-space: normal !important;
            line-height: 1.3 !important;
            transition: background-color var(--ui-t-micro) var(--ui-ease), border-color var(--ui-t-micro) var(--ui-ease), color var(--ui-t-micro) var(--ui-ease);
        }}
        .stButton > button p, .stDownloadButton > button p, .stFormSubmitButton > button p,
        .stButton > button span:not([data-testid="stIconMaterial"]),
        .stDownloadButton > button span:not([data-testid="stIconMaterial"]),
        .stFormSubmitButton > button span:not([data-testid="stIconMaterial"]) {{
            color: inherit !important;
            font-family: inherit !important;
            font-size: inherit !important;
            font-weight: inherit !important;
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
            opacity: 0.55 !important;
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
                border-color: transparent !important;
            }}
        }}
        @media (prefers-reduced-motion: reduce) {{
            *, *::before, *::after {{ transition: none !important; animation: none !important; }}
        }}

        /* Sidebar Navigation — Clean Inter, minimal icon alignment, tight spacing */
        section[data-testid="stSidebar"] .stButton > button {{
            font-family: {UI_FONT_FAMILY} !important;
            justify-content: flex-start !important;
            text-align: left !important;
            min-height: 44px !important;
            margin: 0 !important;
            padding: 0.55rem 0.85rem !important;
            border: 1px solid transparent !important;
            border-left: 3px solid transparent !important;
            background-color: transparent !important;
            color: {t['sidebar_text']} !important;
            font-size: {f_nav} !important;
            font-weight: 500 !important;
            border-radius: 2px !important;
        }}
        section[data-testid="stSidebar"] .stButton > button > div,
        section[data-testid="stSidebar"] .stButton > button > div > div {{
            display: flex !important;
            align-items: center !important;
            justify-content: flex-start !important;
            gap: 0.6rem !important;
            width: 100% !important;
        }}
        section[data-testid="stSidebar"] .stButton > button p {{
            font-family: {UI_FONT_FAMILY} !important;
            justify-content: flex-start !important;
            text-align: left !important;
            margin: 0 !important;
            font-size: {f_nav} !important;
            font-weight: 500 !important;
        }}
        section[data-testid="stSidebar"] .stButton > button [data-testid="stIconMaterial"] {{
            color: {t['sidebar_muted']} !important;
            font-size: 19px !important;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] {{
            background-color: {t['sidebar_active']} !important;
            color: {t['accent']} !important;
            border: 1px solid {t['sidebar_border']} !important;
            border-left: 3px solid {t['accent']} !important;
            font-weight: 600 !important;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] p {{
            font-weight: 600 !important;
            color: {t['accent']} !important;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] [data-testid="stIconMaterial"] {{
            color: {t['accent']} !important;
        }}

        /* Dark-Mode Form Controls */
        div[data-testid="stWidgetLabel"] label,
        div[data-testid="stWidgetLabel"] p,
        div[data-testid="stWidgetLabel"] span:not([data-testid="stIconMaterial"]),
        div[data-testid="stTextInput"] label,
        div[data-testid="stTextInput"] label p,
        div[data-testid="stForm"] label,
        div[data-testid="stForm"] label p,
        div[data-testid="stRadio"] label,
        div[data-testid="stRadio"] label p,
        div[data-testid="stCheckbox"] label,
        div[data-testid="stCheckbox"] label p {{
            font-family: {UI_FONT_FAMILY} !important;
            font-size: {f_input} !important;
            font-weight: 500 !important;
            color: {t['text']} !important;
            opacity: 1 !important;
        }}
        div[data-testid="stTextInput"] button[aria-label*="password" i],
        div[data-testid="stTextInput"] [data-baseweb="input"] > div:last-child,
        [data-baseweb="input"] > div,
        [data-baseweb="select"] > div > div {{
            background-color: {t['surface']} !important;
            color: {t['text']} !important;
        }}
        [data-baseweb="input"] svg,
        [data-baseweb="select"] button svg {{
            fill: {t['text']} !important;
            color: {t['text']} !important;
        }}
        .stMarkdown p, .stMarkdown li {{
            font-family: {UI_FONT_FAMILY} !important;
            font-style: normal;
            font-size: {f_body};
            line-height: 1.55;
            color: {t['text']};
            overflow-wrap: anywhere;
        }}
        .stCaption, [data-testid="stCaptionContainer"] p, [data-testid="stCaptionContainer"] * {{
            font-family: {UI_FONT_FAMILY} !important;
            font-style: italic !important;
            font-size: {f_italic} !important;
            color: {t['muted']} !important;
        }}

        [data-baseweb="input"],
        [data-baseweb="base-input"],
        [data-baseweb="textarea"],
        [data-baseweb="select"] > div,
        div[data-testid="stNumberInput"] > div {{
            background-color: {t['surface']} !important;
            border-color: {t['border']} !important;
            color: {t['text']} !important;
            border-radius: 2px !important;
        }}
        textarea, input[type="text"], input[type="password"] {{
            font-family: {UI_FONT_FAMILY} !important;
            font-style: normal;
            font-size: {f_input} !important;
            min-height: {sc['btn_min_h']}px;
            background-color: {t['surface']} !important;
            color: {t['text']} !important;
            border-radius: 2px !important;
            caret-color: {t['accent']} !important;
        }}
        input[type="number"] {{
            font-family: {MONO_FONT_FAMILY} !important;
            font-size: {f_mono_metric} !important;
            font-variant-numeric: tabular-nums;
            min-height: {sc['btn_min_h']}px;
            background-color: {t['surface']} !important;
            color: {t['text']} !important;
            border-radius: 2px !important;
        }}
        textarea::placeholder, input::placeholder {{
            font-family: {UI_FONT_FAMILY} !important;
            font-style: italic !important;
            color: {t['muted']} !important;
            opacity: 0.88 !important;
        }}
        div[data-baseweb="select"] > div {{
            font-family: {UI_FONT_FAMILY} !important;
            font-size: {f_input} !important;
            min-height: {sc['btn_min_h']}px;
            border: 1px solid {t['border']} !important;
        }}
        div[data-baseweb="select"] span,
        div[data-baseweb="select"] input,
        div[data-baseweb="select"] div {{
            color: {t['text']} !important;
        }}
        div[data-baseweb="select"] svg {{
            fill: {t['text']} !important;
            color: {t['text']} !important;
        }}
        [data-baseweb="popover"] ul,
        [data-baseweb="menu"],
        [role="listbox"] {{
            background-color: {t['surface']} !important;
            border: 1px solid {t['border']} !important;
            color: {t['text']} !important;
        }}
        [role="option"] {{
            font-family: {UI_FONT_FAMILY} !important;
            font-style: normal !important;
            font-weight: 500 !important;
            font-size: {f_input} !important;
            color: {t['text']} !important;
            background-color: {t['surface']} !important;
        }}
        [role="option"]:hover, [aria-selected="true"][role="option"] {{
            background-color: {t['elevated']} !important;
            color: {t['accent']} !important;
        }}

        [data-testid="stFileUploaderDropzone"] {{
            background-color: {t['surface']} !important;
            border: 1px dashed {t['accent']} !important;
            border-radius: 2px !important;
            color: {t['text']} !important;
        }}
        [data-testid="stFileUploaderDropzone"] *,
        [data-testid="stFileUploader"] small {{
            color: {t['muted']} !important;
            font-family: {UI_FONT_FAMILY} !important;
            font-style: italic !important;
        }}
        [data-testid="stFileUploaderDropzone"] button {{
            background-color: {t['sec_btn_bg']} !important;
            color: {t['sec_btn_text']} !important;
            border: 1px solid {t['sec_btn_border']} !important;
            border-radius: 2px !important;
            min-height: 44px !important;
            font-family: {UI_FONT_FAMILY} !important;
            font-style: normal !important;
            font-weight: 600 !important;
        }}

        div[data-testid="stExpander"] {{
            background-color: {t['surface']} !important;
            border: 1px solid {t['border']} !important;
            border-radius: 2px !important;
        }}
        div[data-testid="stExpander"] summary,
        div[data-testid="stExpander"] summary:hover {{
            background-color: {t['surface']} !important;
            color: {t['text']} !important;
        }}
        div[data-testid="stExpander"] summary p,
        div[data-testid="stExpander"] summary [data-testid="stMarkdownContainer"] p {{
            font-family: {MONO_FONT_FAMILY} !important;
            font-size: {f_mono_tag} !important;
            font-weight: 500 !important;
            color: {t['text']} !important;
        }}
        div[data-testid="stExpander"] summary svg {{
            color: {t['text']} !important;
            fill: {t['text']} !important;
        }}
        div[data-testid="stDataFrame"] {{
            max-width: 100% !important;
            overflow-x: auto !important;
            font-variant-numeric: tabular-nums;
        }}
        div[data-testid="stDataFrame"],
        div[data-testid="stDataFrame"] * {{
            font-family: {UI_FONT_FAMILY} !important;
            font-size: {f_table} !important;
        }}
        div[data-testid="stAlert"] {{
            border-radius: 2px !important;
            border: 1px solid {t['border']} !important;
            border-left: 3px solid {t['accent']} !important;
            background-color: {t['surface']} !important;
            color: {t['text']} !important;
            font-family: {UI_FONT_FAMILY} !important;
            font-size: {f_body} !important;
        }}
        div[data-testid="stAlert"] p,
        div[data-testid="stAlert"] strong,
        div[data-testid="stAlert"] li,
        div[data-testid="stAlert"] span:not([data-testid="stIconMaterial"]) {{
            color: {t['text']} !important;
        }}
        hr {{ border-color: {t['border']} !important; margin: 1.5rem 0 !important; }}
        button:focus-visible, input:focus-visible, textarea:focus-visible, select:focus-visible, a:focus-visible {{
            outline: 2px solid {t['accent']} !important;
            outline-offset: 2px !important;
        }}

        /* Responsive Breakpoints */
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
            .block-container {{ padding: 4.15rem 0.9rem 2.5rem 0.9rem !important; }}
            div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{
                flex: 1 1 100% !important;
                width: 100% !important;
                min-width: 100% !important;
            }}
            section[data-testid="stSidebar"] {{ min-width: 0 !important; max-width: 84vw !important; }}
            section[data-testid="stSidebar"][data-collapsed="true"] {{
                position: fixed !important;
                width: 0 !important;
                min-width: 0 !important;
                margin-left: 0 !important;
                pointer-events: none !important;
            }}
            [data-testid="stAppViewContainer"]:has(section[data-testid="stSidebar"][data-collapsed="true"]) [data-testid="stMain"] {{
                left: 0 !important;
                width: 100% !important;
            }}
            .surface {{ padding: 0.95rem 1.05rem; }}
            .rec-hero {{ padding: 1.15rem 1.2rem; }}
        }}
        @media (max-width: 380px) {{
            .block-container {{ padding: 4.15rem 0.7rem 2rem 0.7rem !important; }}
        }}

        /* Guarantee Material Symbols icon ligatures never get overridden by custom fonts */
        html body [data-testid="stIconMaterial"],
        html body [data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"],
        html body [data-testid="stExpander"] [data-testid="stIconMaterial"],
        html body header[data-testid="stHeader"] [data-testid="stIconMaterial"],
        html body .material-symbols-rounded,
        html body .material-symbols-outlined {{
            font-family: "Material Symbols Rounded", "Material Symbols Outlined" !important;
            font-style: normal !important;
            font-weight: 400 !important;
            font-size: 20px !important;
            line-height: 1 !important;
            letter-spacing: normal !important;
            text-transform: none !important;
            white-space: nowrap !important;
            direction: ltr !important;
            -webkit-font-smoothing: antialiased !important;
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
