"""Tests for global adjustable 3-font scaling, persistence, charts, and Settings UI."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from ui.charts import latency_hbar
from ui.theme import (
    DEFAULT_FONT_SIZE,
    FONT_SIZE_STEPS,
    IBM_PLEX_MONO_MED_PATH,
    IBM_PLEX_MONO_REG_PATH,
    IBM_PLEX_MONO_SEMI_PATH,
    INTER_FONT_PATH,
    INTER_ITALIC_FONT_PATH,
    SOURCE_SERIF_BI_PATH,
    SOURCE_SERIF_BOLD_PATH,
    get_type_scale,
    load_ui_preferences,
    save_ui_preferences,
)


def test_font_size_presets_and_bundled_three_fonts():
    assert FONT_SIZE_STEPS == (16, 19, 22, 25)
    assert DEFAULT_FONT_SIZE == 19
    for fp in (
        INTER_FONT_PATH,
        INTER_ITALIC_FONT_PATH,
        IBM_PLEX_MONO_REG_PATH,
        IBM_PLEX_MONO_MED_PATH,
        IBM_PLEX_MONO_SEMI_PATH,
        SOURCE_SERIF_BOLD_PATH,
        SOURCE_SERIF_BI_PATH,
    ):
        assert fp.exists() and fp.stat().st_size > 20_000, f"Missing bundled font: {fp}"

    scales = [get_type_scale(px) for px in FONT_SIZE_STEPS]
    for prev, nxt in zip(scales, scales[1:]):
        assert nxt["base"] > prev["base"]
        assert nxt["h1"] > prev["h1"]
        assert nxt["h2"] > prev["h2"]
        assert nxt["chart_title"] > prev["chart_title"]
        assert nxt["h1"] > nxt["h2"] > nxt["base"]


def test_ui_preferences_persist_theme_and_font_size(tmp_path: Path):
    prefs_file = tmp_path / "ui_prefs.json"
    save_ui_preferences(theme_mode="dark", font_size_px=22, path=prefs_file)
    loaded = load_ui_preferences(prefs_file)
    assert loaded["theme_mode"] == "dark"
    assert loaded["font_size_px"] == 22

    save_ui_preferences(font_size_px=99, path=prefs_file)
    assert load_ui_preferences(prefs_file)["font_size_px"] == 25


def test_charts_scale_font_sizes_dynamically():
    df = pd.DataFrame([{"model_display_name": "Gemini", "avg_latency_ms": 500.0}])
    with patch("ui.theme.get_active_font_size", return_value=25), patch("ui.theme.get_active_theme_name", return_value="light"):
        fig = latency_hbar(df)
    assert fig.layout.title.font.size == get_type_scale(25)["chart_title"]
    assert fig.layout.font.size == get_type_scale(25)["chart_label"]


def test_apptest_settings_typography_controls_light_and_dark(tmp_path: Path):
    prefs_file = tmp_path / "ui_prefs.json"
    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    with patch("ui.theme.UI_PREFS_PATH", prefs_file):
        for theme in ("light", "dark"):
            at = AppTest.from_file(app_path, default_timeout=20)
            at.session_state["theme_mode"] = theme
            at.session_state["active_page"] = "Settings"
            at.session_state["font_size_px"] = 19
            at.run()
            assert not at.exception
            md_text = "\n".join(m.value for m in at.markdown)
            assert "Typography" in md_text
            assert "Source Serif 4 Bold" in md_text
            assert "Source Serif 4 Bold Italic" in md_text
            assert "IBM Plex Mono" in md_text
            assert "Inter Italic" in md_text

            inc_btn = [b for b in at.button if "Increase (+)" in b.label][0]
            inc_btn.click().run()
            assert not at.exception
            assert at.session_state["font_size_px"] == 22

            rst_btn = [b for b in at.button if "Reset to default" in b.label][0]
            rst_btn.click().run()
            assert not at.exception
            assert at.session_state["font_size_px"] == 19
