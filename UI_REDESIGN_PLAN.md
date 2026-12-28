# UI Redesign Plan: AI Evaluation Pipeline

**Phase:** Reopened Phase 06 (Complete Product, UX & UI Redesign)  
**Date:** 2026-12-27  
**Status:** In Progress

---

## 1. Existing Usability Problems Identified

1. **Multi-model bias:** Previous workflows assumed users always wanted to select and rank multiple models instead of testing a single Gemini model quickly.
2. **Unnecessary landing layer:** A separate `Home` / `Overview` screen added a click before reaching actual evaluation controls.
3. **Too many metrics too early:** Technical similarity numbers (RapidFuzz, TF-IDF cosine, P/R/F1), token totals, and stacked charts dominated the primary view before answering "Did this pass, and why?".
4. **No deterministic plain-English score explanation:** Users saw numeric scores (e.g., `0%` or `76%`) without a concise sentence explaining the exact reason from the scoring engine.
5. **Color & visual noise:** Earlier dark blue/cyan/purple accents looked like a generic AI dashboard template. Warm-light single-theme also lacked a working neutral Light/Dark switch.
6. **Weak separation of single-run inspection vs. comparison:** Comparison tables/charts could appear even when only one model existed.

---

## 2. Proposed Simplified Navigation (5 Sections)

| Order | Section | Role |
|---:|---|---|
| 1 | **Evaluate** *(default landing page)* | Immediately run **Quick test** (single model), **Dataset evaluation** (single model), or **Model comparison** (2+ models) |
| 2 | **Results** | History, run selector, Live vs. Mock filter, search/filters, manual review, CSV/JSON exports, Colab JSON import, safe delete |
| 3 | **Compare** | Side-by-side comparison strictly when 2+ compatible models or runs exist; blocks misleading mixed rankings |
| 4 | **Datasets** | Browse/preview, preserve 36-question benchmark, add/edit/delete (confirmed), CSV/JSON upload & download |
| 5 | **Settings** | Gemini status/key/test/models, honest optional Ollama note, explicit Mock mode note, **Light / Dark theme selector** (Light default), DB backup/restore, redacted error logs |

---

## 3. Core User Journeys

1. **First-time single-model test (default):** Open app (lands directly on **Evaluate → Quick test**) → Select 1 model → Enter question & expected answer (method auto-recommended, editable) → Click **Run evaluation** → See Status, Answer comparison, Score/Time/Tokens, and **Why this score?** immediately below → Optionally save once to SQLite.
2. **Dataset evaluation:** Select **Dataset evaluation** mode → Pick 1 model & dataset/count → Review planned sequential API requests → Run → View summary, grounded category notes, filterable table, and manual reviews.
3. **Model comparison:** Open **Evaluate → Model comparison** (or **Compare** section) with 2+ compatible models/runs → Compare actual answers, scores, response times, and token usage in aligned columns (minimal chart only when helpful).
4. **Colab import & deduplication:** Open **Results → Import Colab JSON** → Rejects duplicates via `(run_name, dataset_hash, started_at, eval_version)` AND result content SHA-256 fingerprint.

---

## 4. Neutral Dual Design System

| Token | Light Theme *(Default)* | Dark Theme |
|---|---|---|
| App background | `#F7F7F5` | `#111111` |
| Surface | `#FFFFFF` | `#1B1B1B` |
| Primary text | `#18181B` | `#F4F4F5` |
| Secondary text | `#52525B` | `#A1A1AA` |
| Borders | `#E4E4E7` | `#303030` |
| Primary button | `#18181B` (text `#FFFFFF`) | `#F4F4F5` (text `#18181B`) |

**Status colors only (restrained):** Passed/Live green (`#166534` light / `#4ADE80` dark), Failed/Error red (`#991B1B` light / `#F87171` dark), Partial/Review/Demo amber (`#92400E` light / `#FBBF24` dark).  
**Strictly excluded:** Blue, cyan, purple, neon gradients, glow, glassmorphism, decorative badges, emojis, oversized icons, fake statistics.

---

## 5. Planned Code Changes

- **New:** `evaluation/explain.py` — pure deterministic plain-English score explanations, status mapping (`Passed`, `Failed`, `Partial match`, `Needs manual review`, `Request failed`, `Cancelled`), documented thresholds (`Pass >= 0.80`, `Partial >= 0.40`, `Fail < 0.40` for heuristic methods), and auto evaluation method recommender.
- **Updated:** `database/repository.py` — strengthen duplicate import protection with canonical result-content SHA-256 check (preserving all existing records, zero auto-deletion).
- **Updated:** `.streamlit/config.toml`, `assets/logo.svg`, `ui/theme.py`, `ui/charts.py` — neutral monochrome light/dark token system with live switcher (Light default) and neutral charcoal/stone Plotly charts.
- **Updated:** `app.py` + 5 crisp modules (`ui/pages/evaluate.py`, `ui/pages/results.py`, `ui/pages/compare.py`, `ui/pages/datasets_page.py`, `ui/pages/settings_page.py`); remove replaced page files (`home.py`, `test_ai.py`, `benchmark.py`).
- **Updated tests:** Add `tests/test_explain.py`, expand dedupe test in `tests/test_database.py`, update `AppTest` verification for the 5 new sections and both themes.

---

## 6. Acceptance Criteria

- [ ] App opens directly on **Evaluate** with **Quick test** single-model workflow by default.
- [ ] Functional Light (default) and Dark theme selector using exact neutral hex tokens; zero blue/cyan/purple.
- [ ] Every evaluated result renders Status → Question → Expected vs Actual (code/Markdown preserved) → Main metrics → **Why this score?** → Optional Detailed analysis.
- [ ] Auto-recommended evaluation method works and can be overridden.
- [ ] Honest differentiation of deterministic, keyword, heuristic similarity, manual review, and request failure states.
- [ ] **Compare** hides charts/rankings when fewer than 2 compatible models/runs exist.
- [ ] Content-hash duplicate protection prevents re-importing identical Colab runs (never auto-deletes existing records).
- [ ] All existing SQLite records and the 36-question benchmark remain intact.
- [ ] Full Pytest suite passes; browser verification status reported honestly (no false claims if remote debugging is blocked).

