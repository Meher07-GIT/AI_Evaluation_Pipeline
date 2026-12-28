"""Tests for NOIRÉ template design tokens, responsive CSS rules, and 6-page AppTest rendering."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from providers.ollama_provider import OllamaModelInfo, OllamaServerStatus
from ui.charts import latency_hbar, verified_accuracy_hbar
from ui.theme import FONT_SIZE_STEPS, THEMES, get_type_scale

PROJECT_ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_BURGUNDY_MARKERS = (
    "burgundy",
    "#800020",
    "#4c0b20",
    "#722f37",
    "#651329",
    "#680019",
    "#b85b76",
    "#faf7f2",
)


def test_noire_exact_tokens_present():
    dark = THEMES["dark"]
    light = THEMES["light"]

    # Obsidian / Charcoal dark tokens
    assert dark["bg"].upper() == "#0D0C0A"
    assert dark["sidebar_bg"].upper() == "#16140F"
    assert dark["surface"].upper() == "#1A1813"
    assert dark["elevated"].upper() == "#221F19"
    assert dark["text"].upper() == "#F2EDE4"
    assert dark["accent"].upper() == "#B9966A"
    assert dark["ok_bd"].upper() == "#6E8B6A"
    assert dark["err_bd"].upper() == "#A65A4E"

    # Parchment / Cream / Linen light tokens
    assert light["bg"].upper() == "#F2EDE4"
    assert light["surface"].upper() == "#F7F3EC"
    assert light["elevated"].upper() == "#EEE8DD"
    assert light["text"].upper() == "#1A1813"
    assert light["border"].upper() == "#C9C0B2"
    assert light["accent"].upper() == "#B9966A"
    assert light["ok_bd"].upper() == "#6E8B6A"
    assert light["err_bd"].upper() == "#A65A4E"


def test_zero_burgundy_leftovers_in_active_ui_and_config():
    targets = [
        PROJECT_ROOT / "app.py",
        PROJECT_ROOT / ".streamlit" / "config.toml",
        PROJECT_ROOT / "assets" / "logo.svg",
        PROJECT_ROOT / "ui" / "theme.py",
        PROJECT_ROOT / "ui" / "charts.py",
        *sorted((PROJECT_ROOT / "ui" / "pages").glob("*.py")),
    ]
    for path in targets:
        text = path.read_text(encoding="utf-8").lower()
        for marker in FORBIDDEN_BURGUNDY_MARKERS:
            assert marker not in text, f"Leftover burgundy marker {marker!r} found in {path.name}"


def test_streamlit_config_and_logo_use_noire_tokens():
    cfg = (PROJECT_ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8").upper()
    assert 'BASE = "DARK"' in cfg
    assert "#B9966A" in cfg
    assert "#0D0C0A" in cfg
    assert "#16140F" in cfg
    assert "#F2EDE4" in cfg

    logo = (PROJECT_ROOT / "assets" / "logo.svg").read_text(encoding="utf-8").upper()
    assert "#0D0C0A" in logo
    assert "#B9966A" in logo


def test_responsive_css_breakpoints_and_accessibility_rules():
    theme_src = (PROJECT_ROOT / "ui" / "theme.py").read_text(encoding="utf-8")
    for required_snippet in (
        "Boska",
        "Satoshi",
        "flex-wrap: wrap !important;",
        "overflow-x: auto !important;",
        "@media (max-width: 1199.98px) and (min-width: 810px)",
        "@media (max-width: 809.98px)",
        "@media (max-width: 380px)",
        "@media (prefers-reduced-motion: reduce)",
        "@media (hover: hover) and (pointer: fine)",
        "clamp(",
        "min-width: 0 !important;",
    ):
        assert required_snippet in theme_src, f"Missing responsive/NOIRÉ rule: {required_snippet}"

    for px in FONT_SIZE_STEPS:
        sc = get_type_scale(px)
        assert sc["btn_min_h"] >= 44, f"Touch target below 44px for font size {px}px"

    charts_src = (PROJECT_ROOT / "ui" / "charts.py").read_text(encoding="utf-8")
    assert "autosize=True" in charts_src
    assert "Boska" in charts_src
    assert "Satoshi" in charts_src


def test_charts_apply_noire_fonts_and_autosize():
    acc_df = pd.DataFrame(
        [
            {
                "model_display_name": "Gemini Free",
                "verified_correct": 4,
                "verified_incorrect": 1,
                "completion_rate_pct": 100.0,
                "avg_latency_ms": 420.0,
            }
        ]
    )
    with patch("ui.theme.get_active_theme_name", return_value="dark"), patch(
        "ui.theme.get_active_font_size", return_value=17
    ):
        fig_lat = latency_hbar(acc_df)
        fig_acc = verified_accuracy_hbar(acc_df)
    assert fig_acc is not None

    for fig in (fig_lat, fig_acc):
        assert fig.layout.autosize is True
        assert "Boska" in fig.layout.title.font.family
        assert "Satoshi" in fig.layout.font.family
        assert fig.layout.paper_bgcolor.upper() == "#1A1813"

    # Also verify light mode latency bar does not hit missing theme token keys
    with patch("ui.theme.get_active_theme_name", return_value="light"), patch(
        "ui.theme.get_active_font_size", return_value=17
    ):
        fig_lat_light = latency_hbar(acc_df)
        assert fig_lat_light.layout.paper_bgcolor.upper() == "#F7F3EC"


def test_apptest_noire_all_pages_themes_and_font_sizes(tmp_path: Path):
    prefs_file = tmp_path / "ui_prefs.json"
    app_path = str(PROJECT_ROOT / "app.py")
    fake_ollama = OllamaServerStatus(
        base_url="http://127.0.0.1:11434",
        reachable=True,
        installed_models=[OllamaModelInfo(name="qwen-test:3b", size_bytes=1_900_000_000)],
    )
    pages = ("Evaluate", "Results", "Compare", "Datasets", "Models", "Settings")

    with (
        patch("ui.theme.UI_PREFS_PATH", prefs_file),
        patch("ui.pages.evaluate.inspect_ollama_server", return_value=fake_ollama),
        patch("ui.pages.models_page.inspect_ollama_server", return_value=fake_ollama),
        patch("ui.pages.settings_page.inspect_ollama_server", return_value=fake_ollama),
    ):
        for theme in ("dark", "light"):
            for font_px in FONT_SIZE_STEPS:
                at = AppTest.from_file(app_path, default_timeout=20)
                at.session_state["theme_mode"] = theme
                at.session_state["font_size_px"] = font_px
                at.session_state["active_page"] = "Settings"
                at.run()
                assert not at.exception, f"Settings failed ({theme}, {font_px}px): {at.exception}"
                radio_labels = [
                    r.options for r in at.radio if r.key == "settings_theme_radio"
                ]
                assert radio_labels and radio_labels[0] == [
                    "NOIRÉ Obsidian (Dark)",
                    "NOIRÉ Parchment (Light)",
                ]

        # Full 6-page sweep at default font size in both themes
        for theme in ("dark", "light"):
            at = AppTest.from_file(app_path, default_timeout=20)
            at.session_state["theme_mode"] = theme
            at.session_state["font_size_px"] = 17
            for page in pages:
                at.session_state["active_page"] = page
                at.run()
                assert not at.exception, f"{page} failed in {theme}: {at.exception}"
                md_all = "\n".join(m.value for m in at.markdown)
                sidebar_md = "\n".join(m.value for m in at.sidebar.markdown)
                assert "NOIRÉ Eval" in sidebar_md or "NOIRÉ Eval" in md_all
                if page == "Evaluate":
                    assert "#0D0C0A" in md_all if theme == "dark" else "#F2EDE4" in md_all
                    assert "#B9966A" in md_all
