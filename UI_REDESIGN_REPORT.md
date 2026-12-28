# UI Redesign Report — Official NOIRÉ Template Adaptation

**Date:** 2026-12-28  
**Official Reference:** `https://www.framer.com/marketplace/templates/noir-hotel/` (by Shohag; live preview tokens inspected read-only at `https://noirei.framer.website/`)  
**Extracted Token Spec:** [NOIRE_DESIGN_TOKENS.md](NOIRE_DESIGN_TOKENS.md)  
**Responsive Report:** [RESPONSIVE_TEST_REPORT.md](RESPONSIVE_TEST_REPORT.md)  
**Backup Prior to Adaptation:** `reports/backup_pre_noire_20261228/` and `reports/evaluations_pre_noire_20261228.db`

---

## 1. Visual Design System (Replaces Previous Burgundy Theme)

All burgundy tokens (`#800020`, `#4C0B20`, `#722F37`, `#FAF7F2`, etc.) have been **completely removed** from active UI files, charts, `.streamlit/config.toml`, and `assets/logo.svg`.

| Token | NOIRÉ Obsidian *(Dark — Default)* | NOIRÉ Parchment *(Light)* |
|---|---|---|
| Workspace background | `#0D0C0A` | `#F2EDE4` |
| Surface | `#1A1813` | `#F7F3EC` |
| Elevated surface | `#221F19` | `#EEE8DD` |
| Sidebar background | `#16140F` | `#16140F` |
| Primary text | `#F2EDE4` | `#1A1813` |
| Secondary text | `#C9C0B2` | `#4E4940` *(deepened for AA+ contrast)* |
| Border | `rgba(242, 237, 228, 0.16)` | `#C9C0B2` |
| Primary accent (Antique Brass) | `#B9966A` | `#B9966A` (deep `#8A6A42` for text tags) |
| Semantic OK (Sage) | `#6E8B6A` border / `#9BB897` text | `#6E8B6A` border / `#3F5F3C` text |
| Semantic Error (Terracotta) | `#A65A4E` border / `#D89388` text | `#A65A4E` border / `#823D32` text |

- **Typography:** Display serif `"Boska", Georgia, "Times New Roman", serif` + UI/body sans `"Satoshi", "Inter", "Segoe UI", system-ui, sans-serif` (zero restricted fonts bundled or external CDNs required).
- **Editorial geometry:** Sharp `2px` radii, hairline borders, uppercase tracked eyebrow labels, zero hotel imagery or filler.
- **Adjustable Global Font Size:** `14px` / `17px` / `20px` / `23px` persisted in `reports/ui_preferences.json`, applied across sidebar, headings, buttons (`>= 44px`), inputs, tables, and Plotly chart titles/legends/axes.

## 2. Updated Files

- [NOIRE_DESIGN_TOKENS.md](NOIRE_DESIGN_TOKENS.md) — Exact extracted tokens, radii, breakpoints, and attribution note.
- [.streamlit/config.toml](.streamlit/config.toml) — Aligned with Obsidian Dark `#0D0C0A` + `#B9966A` so initial load matches default dark mode without light flash.
- [assets/logo.svg](assets/logo.svg) — Minimal `#0D0C0A` + `#B9966A` monogram mark.
- [ui/theme.py](ui/theme.py) — Exact NOIRÉ Dark/Light palettes, fluid `clamp()` typography, responsive breakpoints (`>= 1200px`, `810–1199.98px`, `<= 809.98px`, `<= 380px`), `44px+` touch targets, `min-width: 0` mobile sidebar fix, `prefers-reduced-motion`, `@media (hover: hover)`.
- [ui/charts.py](ui/charts.py) — NOIRÉ font stacks & colors, `autosize=True`, `0–100%` percentage axes; fixed missing `t["accent_sec"]` token bug (`→ t["accent_deep"]`) and dark-mode stacked bar text contrast.
- [app.py](app.py) — Updated branding (`NOIRÉ Eval` / `AI Evaluation Pipeline`) and theme dropdown labels.
- [ui/pages/settings_page.py](ui/pages/settings_page.py) — Updated theme radio labels to `NOIRÉ Obsidian (Dark)` / `NOIRÉ Parchment (Light)`.
- [ui/pages/results.py](ui/pages/results.py) — Updated hero panel comment (`NOIRÉ Obsidian Hero Panel`).
- [tests/test_noire_responsive.py](tests/test_noire_responsive.py) — New automated suite verifying exact tokens, zero burgundy leftovers, responsive CSS rules, chart autosize/tokens, and 6-page `AppTest` sweeps.
- [tests/test_upgrade.py](tests/test_upgrade.py) — Renamed test function from `burgundy` to `noire`.

## 3. Verification Status

- **`compileall`:** Passed (exit code `0`, zero syntax errors).
- **Full `pytest -v`:** `125 passed, 1 failed in 103.04s` (failure was test assertion comparing raw keys `["dark", "light"]` instead of formatted `AppTest` labels `["NOIRÉ Obsidian (Dark)", "NOIRÉ Parchment (Light)"]`).
- **Targeted re-run after assertion fix:** `pytest tests/test_noire_responsive.py -v` → **`6 passed in 16.70s`** (all **`126/126`** tests passing).
- **Automated Chrome screenshots / 15-viewport visual check:** **BLOCKED** — `DevToolsActivePort` not enabled on this host. See [RESPONSIVE_TEST_REPORT.md](RESPONSIVE_TEST_REPORT.md).
