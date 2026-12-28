# Responsive Verification Report — NOIRÉ Palette + 3-Font System

**Date:** 2026-12-28  
**Branch:** `feat/noire-responsive-ui` *(NOT pushed, merged, or deployed)*  
**Browser Tooling:** Headless Chrome Headless Shell `161.0.8219.4` via Playwright `1.66.1` installed strictly inside isolated `.venv-playwright/` (**NOT** in production `requirements.txt` or `.venv/`).  
**Target Server:** `http://127.0.0.1:8501`

> **Honesty Notice:** All viewport audits below were performed using **headless Chromium browser emulation**, **NOT physical mobile/tablet hardware**. Real touch gestures, iOS Safari viewport chrome, and Android font scaling remain recommended for manual spot-checking.

---

## 1. Official NOIRÉ Preview Verification (Playwright Read-Only)

- **URL inspected:** `https://noirei.framer.website/` (from official Framer marketplace template `noir-hotel`)
- **Confirmed tokens:** `#0d0c0a`, `#16140f`, `#1a1813`, `#221f19`, `#f2ede4`, `#f7f3ec`, `#eee8dd`, `#c9c0b2`, `#a39c8f`, `#6b655a`, `#b9966a`, `#a6835a`, `#6e8b6a`, `#a65a4e`, radii `2px`/`999px`/`50%`, motion `--noire-ease: cubic-bezier(.22,1,.36,1)`, `--noire-t-micro: .22s`.
- **Saved reference screenshots:** `reports/responsive_screenshots/noire_ref_desktop.png`, `noire_ref_mobile.png` (git-ignored).

---

## 2. Live Computed Typography Verification (`1440×900` Chromium)

- **Loaded webfonts in `document.fonts`:**
  - `Inter:100 900:normal` & `Inter:100 900:italic`
  - `IBM Plex Mono:400:normal`, `500:normal`, `600 700:normal`
  - `Source Serif 4:700:normal` (`SourceSerif4-Bold.woff2`, `81.5 KB`) & `Source Serif 4:700:italic`
  - `Material Symbols Rounded:400:normal` *(all icons crisp — `«`, `»`, `▸`, `⌄`, `⊗`)*
- **Verified computed roles:**
  - `.brand-name` → `Source Serif 4`, **`34px`**, `700 italic`
  - `h1.page-heading` → `Source Serif 4`, **`40px`** desktop (`30px` mobile), `700 italic`
  - `.page-desc` → `Inter`, **`18px`** desktop (`16px` mobile), `400 italic`
  - Sidebar nav buttons → `IBM Plex Mono`, **`18px`**, `600 normal` (`#B9966A` active)
  - Status tags → `IBM Plex Mono`, **`16px`**, `500 normal`
  - AI model names (`.model-name`, `span[data-tag]` selection chips, dropdowns, `.rec-hero-winner`, `.compare-heading`) → **`Source Serif 4`**, **`700` bold upright (`normal`)**, **`24px` desktop / `21px` mobile** (`overflow=False` on both `1440×900` & `390×844`)
- **Console errors:** `0`

---

## 3. Sequential 11-Viewport Matrix (Headless Chromium Emulation)

| Category | Viewport | Overflow | Header Clip | Main Left | H1 Size | Desc Size | Status |
|---|---|---|---|---:|---:|---:|---|
| **Mobile** | `320 × 568` | `False` | `False` | `0px` | `30.0px` | `16.0px` | **PASS (emulation)** |
| **Mobile** | `360 × 800` | `False` | `False` | `0px` | `30.0px` | `16.0px` | **PASS (emulation)** |
| **Mobile** | `390 × 844` | `False` | `False` | `0px` | `30.0px` | `16.0px` | **PASS (emulation)** |
| **Mobile** | `430 × 932` | `False` | `False` | `0px` | `30.4px` | `16.1px` | **PASS (emulation)** |
| **Tablet** | `768 × 1024` | `False` | `False` | `0px` *(gutter fixed)* | `33.6px` | `16.7px` | **PASS (emulation)** |
| **Tablet** | `1024 × 768` | `False` | `False` | `290px` | `36.0px` | `17.2px` | **PASS (emulation)** |
| **Laptop** | `1280 × 720` | `False` | `False` | `290px` | `38.5px` | `17.7px` | **PASS (emulation)** |
| **Laptop** | `1366 × 768` | `False` | `False` | `290px` | `39.3px` | `17.9px` | **PASS (emulation)** |
| **Desktop** | `1440 × 900` | `False` | `False` | `290px` | `40.0px` | `18.0px` | **PASS (emulation)** |
| **Desktop** | `1920 × 1080` | `False` | `False` | `290px` | `40.0px` | `18.0px` | **PASS (emulation)** |
| **Desktop** | `2560 × 1440` | `False` | `False` | `290px` | `40.0px` | `18.0px` | **PASS (emulation)** |

---

## 4. Font-Size Presets & Light/Dark Theme Checks

| Preset | H1 @ `1440px` | Desc @ `1440px` | Overflow | Status |
|---|---:|---:|---|---|
| `Small` | `35.0px` | `16.0px` | `False` | **PASS** |
| `Normal (Default)` | `40.0px` | `18.0px` | `False` | **PASS** |
| `Large` | `45.0px` | `20.0px` | `False` | **PASS** |
| `Extra Large` | `50.0px` | `22.0px` | `False` | **PASS** |

- **Light Mode (`NOIRÉ Parchment`):** Verified persisted across navigation (`Evaluate` bg `rgb(242, 237, 228)`, `overflow=False`, `clip=False`). Known limitation: `st.dataframe` canvas & BaseWeb select outer borders inherit `.streamlit/config.toml` `base = "dark"`.
- **Mobile pages verified (`390×844`):** `Evaluate`, `Models`, `Settings` (`overflow=False`, `clip=False`, `mainLeft=0px`). Earlier full 6-page mobile sweep (`Results`, `Compare`, `Datasets`, `Evaluate`, `Models`, `Settings`) also passed `overflow=False`.
- **Saved local screenshots (git-ignored):** `reports/responsive_screenshots/three_fonts/` (`dark_eval_1440x900.png`, `dark_eval_768x1024.png`, `dark_eval_390x844.png`, `final_dark_settings_typography.png`, `final_light_eval_1440x900.png`, etc.).

## 5. Automated Test Results

- **`compileall` + full `pytest -v` (3-font system):** **`126 passed in 113.84s`** (`0` failed, `0` skipped).
- **Post-adjustment targeted suite (`Inter Bold 700` model names + icon rule):** **`pytest tests/test_noire_responsive.py tests/test_typography.py -v` → `10 passed in 38.79s`**.
- **Production `requirements.txt`:** Untouched — Playwright/Chromium remain strictly isolated in `.venv-playwright/`.
