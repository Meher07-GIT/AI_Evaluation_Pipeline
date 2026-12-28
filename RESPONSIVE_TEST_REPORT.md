# Responsive Verification Report — NOIRÉ Template Adaptation

**Date:** 2026-12-28  
**Design Source:** Official NOIRÉ Framer template (`https://www.framer.com/marketplace/templates/noir-hotel/` by Shohag; live CSS tokens inspected read-only at `https://noirei.framer.website/`).  
**Extracted Token Reference:** [NOIRE_DESIGN_TOKENS.md](NOIRE_DESIGN_TOKENS.md)  
**Target Server URL:** `http://127.0.0.1:8501`

> **Honesty Notice:** Automated Chromium/Chrome screenshot capture and interactive viewport resizing could **not** run because Chrome remote debugging (`DevToolsActivePort`) is not enabled on this host. Therefore, **real browser visual rendering across the 15 viewports below is marked `Pending Manual Check`**, never falsely reported as passed. Static CSS/breakpoint verification, chart autosize checks, touch-target audits, and headless Streamlit `AppTest` sweeps across all 6 pages, both themes, and all 4 font sizes **did** execute and passed (`tests/test_noire_responsive.py`).

---

## 1. Automated Responsive & Token Verification Summary

| Check | Status | Evidence |
|---|---|---|
| Exact NOIRÉ color tokens (`#0D0C0A`, `#16140F`, `#1A1813`, `#221F19`, `#F2EDE4`, `#F7F3EC`, `#EEE8DD`, `#C9C0B2`, `#B9966A`, `#6E8B6A`, `#A65A4E`) | **PASS** | `tests/test_noire_responsive.py::test_noire_exact_tokens_present` |
| Zero burgundy leftovers (`#800020`, `#4C0B20`, `#722F37`, `#651329`, `#680019`, `#B85B76`, `#FAF7F2`, text label) in active UI & config | **PASS** | `tests/test_noire_responsive.py::test_zero_burgundy_leftovers_in_active_ui_and_config` |
| `.streamlit/config.toml` & `assets/logo.svg` aligned with Obsidian Dark `#0D0C0A` + Antique Brass `#B9966A` | **PASS** | `tests/test_noire_responsive.py::test_streamlit_config_and_logo_use_noire_tokens` |
| Responsive CSS breakpoints (`1199.98px`, `809.98px`, `380px`), `flex-wrap`, `overflow-x: auto`, `min-width: 0`, `clamp()`, `prefers-reduced-motion`, `@media (hover: hover)` | **PASS** | `tests/test_noire_responsive.py::test_responsive_css_breakpoints_and_accessibility_rules` |
| Touch targets (`>= 44px` minimum height across `14`/`17`/`20`/`23px` font presets) | **PASS** | `get_type_scale(px)["btn_min_h"] >= 44` |
| Plotly charts (`autosize=True`, `Boska` / `Satoshi`, `0–100%` axes, light & dark token validity) | **PASS** | Fixed `t["accent_sec"]` → `t["accent_deep"]` `KeyError` in `ui/charts.py` |
| Headless `AppTest` — all 6 pages × both themes (`dark`, `light`) + Settings × 4 font sizes (`14`/`17`/`20`/`23px`) | **PASS** | `6/6` in `tests/test_noire_responsive.py` |
| Real Chrome visual viewport tests & continuous resizing | **BLOCKED** | `DevToolsActivePort` missing at `User Data\DevToolsActivePort` |

---

## 2. Implemented Responsive Breakpoints & Layout Behavior

| Breakpoint Band | CSS Rule (`ui/theme.py`) | Expected Layout Behavior |
|---|---|---|
| **Large Desktop & Standard Desktop** (`>= 1200px`) | Max content width `1400px`, fluid horizontal padding `clamp(0.85rem, 3vw, 2.5rem)`, sidebar `235–270px` | Multi-column side-by-side panels, full editorial navigation sidebar, wide charts and comparison tables |
| **Tablet Landscape & Portrait** (`810px – 1199.98px`) | `stHorizontalBlock` wraps cleanly; columns adapt to `flex: 1 1 calc(50% - 0.75rem); min-width: 240px;` | 2-column responsive grid, readable `clamp()` headings, no overlap |
| **Mobile** (`<= 809.98px`) | Columns stack `flex: 1 1 100%`, sidebar drawer `min-width: 0; max-width: 82vw;`, tighter surface/hero padding | Single-column vertical stack, full-width touch buttons (`>= 44px`), scrollable tables/charts inside container (no page-level overflow) |
| **Small Smartphone** (`<= 380px`) | `.block-container` padding `0.75rem 0.65rem 2rem` | Maximum usable width on `320px–375px` screens without clipped labels or overflowing inputs |

---

## 3. Mandatory 15-Viewport Verification Matrix

| Category | Viewport (W × H) | CSS Rule Applied | Real Browser Screenshot / Audit |
|---|---|---|---|
| **Mobile** | `320 × 568` | `<= 380px` & `<= 809.98px` (single column, `0.65rem` pad) | **Pending Manual Check** (Chrome DevTools unavailable) |
| **Mobile** | `360 × 800` | `<= 380px` & `<= 809.98px` (single column) | **Pending Manual Check** |
| **Mobile** | `375 × 812` | `<= 380px` & `<= 809.98px` (single column) | **Pending Manual Check** |
| **Mobile** | `390 × 844` | `<= 809.98px` (single column, `0.85rem` pad) | **Pending Manual Check** |
| **Mobile** | `412 × 915` | `<= 809.98px` (single column) | **Pending Manual Check** |
| **Mobile** | `430 × 932` | `<= 809.98px` (single column) | **Pending Manual Check** |
| **Tablet** | `768 × 1024` | `<= 809.98px` (single column stacked, roomy touch targets) | **Pending Manual Check** |
| **Tablet** | `820 × 1180` | `810px – 1199.98px` (2-column wrap) | **Pending Manual Check** |
| **Tablet** | `1024 × 768` | `810px – 1199.98px` (2-column wrap, landscape) | **Pending Manual Check** |
| **Laptop** | `1280 × 720` | `>= 1200px` (desktop multi-column) | **Pending Manual Check** |
| **Laptop** | `1366 × 768` | `>= 1200px` (desktop multi-column) | **Pending Manual Check** |
| **Desktop** | `1440 × 900` | `>= 1200px` (`max-width: 1400px` centered) | **Pending Manual Check** |
| **Desktop** | `1536 × 864` | `>= 1200px` (`max-width: 1400px` centered) | **Pending Manual Check** |
| **Desktop** | `1920 × 1080` | `>= 1200px` (`max-width: 1400px` centered) | **Pending Manual Check** |
| **Desktop** | `2560 × 1440` | `>= 1200px` (`max-width: 1400px` centered) | **Pending Manual Check** |

---

## 4. Manual Browser Verification Checklist

1. Open `http://127.0.0.1:8501` in Chrome / Edge.
2. Open DevTools (`F12`) → Toggle Device Toolbar (`Ctrl+Shift+M`).
3. Verify zero horizontal page scrollbar (`document.documentElement.scrollWidth <= window.innerWidth`) at each of the 15 viewports and while dragging smoothly across `320px ↔ 1920px`.
4. Confirm sidebar opens cleanly via Streamlit's hamburger button on `<= 809.98px`, overlays without clipping, and preserves active page after selecting a route.
5. Check **both** `NOIRÉ Obsidian (Dark)` and `NOIRÉ Parchment (Light)` across all 6 pages (`Evaluate`, `Results`, `Compare`, `Datasets`, `Models`, `Settings`).
6. Test all 4 font sizes (`14px`, `17px`, `20px`, `23px`) in `Settings → Appearance → Typography` and ensure zero clipped buttons, headers, tags, or Plotly chart labels.
7. Optionally enable `chrome://inspect/#remote-debugging` if you want automated Browser Subagent screenshots captured and audited directly.
