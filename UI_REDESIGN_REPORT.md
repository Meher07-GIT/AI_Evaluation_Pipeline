# UI Redesign Report — Official NOIRÉ Palette + Custom 3-Font System

**Date:** 2026-12-28  
**Branch:** `feat/noire-responsive-ui` *(baseline committed locally on `main` at `e795be6`; NOT pushed, merged, or deployed)*  
**Official Reference:** `https://www.framer.com/marketplace/templates/noir-hotel/` (live preview inspected read-only via headless Chromium at `https://noirei.framer.website/` — exact tokens documented in [NOIRE_DESIGN_TOKENS.md](NOIRE_DESIGN_TOKENS.md))  
**Responsive Verification:** [RESPONSIVE_TEST_REPORT.md](RESPONSIVE_TEST_REPORT.md)

---

## 1. Preserved NOIRÉ Color System (Zero Burgundy, Zero New Colors)

| Token | NOIRÉ Obsidian *(Dark — Default)* | NOIRÉ Parchment *(Light)* |
|---|---|---|
| Workspace background | `#0D0C0A` | `#F2EDE4` |
| Surface | `#1A1813` | `#F7F3EC` |
| Elevated surface | `#221F19` | `#EEE8DD` |
| Sidebar background | `#16140F` | `#16140F` |
| Primary text | `#F2EDE4` | `#1A1813` |
| Secondary text | `#C9C0B2` | `#4E4940` *(deepened for AA+ contrast)* |
| Border | `rgba(242, 237, 228, 0.18)` | `#C9C0B2` |
| Antique Brass Accent | `#B9966A` | `#B9966A` (deep `#8A6A42` text) |
| Semantic Sage (OK) | `#6E8B6A` border / `#9BB897` text | `#6E8B6A` border / `#3F5F3C` text |
| Semantic Terracotta (Error) | `#A65A4E` border / `#D89388` text | `#A65A4E` border / `#823D32` text |

---

## 2. Custom Locally Bundled 3-Font Typography (SIL OFL 1.1)

All fonts are bundled locally in `assets/fonts/` as `.woff2` (embedded once per boot via `@st.cache_resource` `@font-face`, zero CDN calls, zero decorative Unicode — 100% searchable, selectable, and accessible):

| Role | Font Family | Weight / Style | Fluid Size (Mobile → Desktop) |
|---|---|---|---|
| **App title, Page & Results headings, Conclusions** | **Source Serif 4** (`SourceSerif4-BoldItalic.woff2`) | `700 italic` | Brand `26–34px` • H1 `30–40px` • H2 `26–34px` • Score `32–42px` |
| **AI model names, selection chips/dropdowns, recommendations & comparison headings** | **Source Serif 4** (`SourceSerif4-Bold.woff2`) | `700` (Bold, upright) | `21px` mobile → `24px` desktop |
| **Navigation, technical IDs, code, metrics, tags, details** | **IBM Plex Mono** (`IBMPlexMono-{Regular,Medium,SemiBold}.woff2`) | `400/500/600` | Nav `17–18px` • Metrics `17–19px` • Tags `14–16px` |
| **Instructions, descriptions, placeholders, explanations, helper text** | **Inter Italic** (`InterVariable-Italic.woff2`) | `400 italic` | `16–18px` |
| **Long paragraphs, buttons, tables, AI answers** | **Inter** (`InterVariable.woff2`) | `400/500/600` | Body `17–19px` • Buttons `16–18px` • Tables `15–17px` |

- **Adjustable Global Font Size:** `Small` (`16px`), `Normal (Default)` (`19px`), `Large` (`22px`), `Extra Large` (`25px`), plus `Decrease (−)`, `Increase (+)`, `Reset to default`, and live 3-font preview persisted locally in `reports/ui_preferences.json`. Zero API calls on change.

---

## 3. Real Visual & Layout Bugs Caught & Fixed via Headless Chromium

1. **Theme persistence stale-widget bug:** Switching to `NOIRÉ Parchment (Light)` in `Settings` reverted to `Obsidian (Dark)` when navigating via stale `sidebar_theme_select` widget state. Fixed via `set_active_theme_name()` + `on_change` callbacks with pre-render key sync (`app.py`, `ui/pages/settings_page.py`, `ui/theme.py`).
2. **`768×1024` Tablet phantom 300px left gutter:** Streamlit's collapsed sidebar kept `position: relative; width: 300px` at `768px`, leaving `stMain` at `left: 300px`. Fixed via `data-collapsed="true"` + `:has(...)` inside `@media (max-width: 809.98px)` → confirmed `mainLeft: 0` across `320px–768px`.
3. **Header clipping on mobile:** Added `padding-top: 3.9rem` desktop / `4.15rem` mobile on `.block-container` → confirmed `clip=False` on all 11 viewports.
4. **Sidebar nav alignment & dropdown truncation:** Left-aligned nav buttons and shortened sidebar select labels to `Obsidian (Dark)` / `Parchment (Light)`.
5. **Icon font ligature collision:** Broad `span` CSS rules overrode Streamlit's `Material Symbols Rounded` icon glyphs (`keyboard_arrow_right`, `keyboard_double_arrow_left`). Restored via high-specificity `html body [data-testid="stIconMaterial"]` protection.
6. **Light-mode form label contrast:** Fixed faint labels inside `st.expander` / `st.form` in `NOIRÉ Parchment (Light)`.
7. **Chart token KeyError:** Fixed missing `t["accent_sec"]` → `t["accent_deep"]` in `ui/charts.py` light-mode `latency_hbar`.

## 4. Known Streamlit Platform Limitations (Honest)

- **Glide Data Grid (`st.dataframe`) `<canvas>` and BaseWeb outer select wrapper** inherit `.streamlit/config.toml`'s static `base = "dark"` setting when the user toggles to `NOIRÉ Parchment (Light)` at runtime. Changing the canvas background dynamically without restarting Streamlit with a light `config.toml` is a known Streamlit platform limitation.
- **Physical mobile hardware was NOT tested** — responsive checks ran via headless Chromium emulation inside an isolated `.venv-playwright/` dev environment (NOT added to `requirements.txt`).
