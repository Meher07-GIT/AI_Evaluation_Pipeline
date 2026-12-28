# AI Evaluation Pipeline — Final Phase 08 Test Report

**Version:** `3.0.0` (Evaluator `v3.1.0`)  
**Date:** 2026-12-28  
**Environment:** Windows 11 • Python `3.14.3` (`.venv`, `70` packages, `0` heavy libs/extra provider SDKs) • Ollama `0.40.26` (`qwen2.5-coder:3b`)

---

## 1. Executive Test Summary

| Check | Executed | Passed | Failed | Type | Result |
|---|---:|---:|---:|---|---|
| Complete Pytest regression suite (`tests/`) | 120 | 120 | 0 | Unit, Integration, Verification, Security, UI `AppTest`, Cloud-without-Ollama | **PASS** (`101.59s`) |
| `pip check` dependency consistency | 1 | 1 | 0 | Dependency check | **PASS** (`No broken requirements found.`) |
| Heavy / extra SDK check | 1 | 1 | 0 | Lightweight check | **PASS** (`0` forbidden/extra SDKs) |
| Repository credential exposure scan | 1 | 1 | 0 | Security scan | **PASS** (`0` real credentials; 3 hits are fake redaction fixtures in `tests/`) |
| Live local Ollama verification (`40 + 56` → `96`) | 1 | 1 | 0 | Live local | **PASS** (`6.40s`, `Verified Correct`, auto-unloaded) |
| Cloud deployment simulation (no Ollama, no keys) | 6 pages | 6 | 0 | `AppTest` | **PASS** (zero crashes, zero mock fallback) |
| `U01–U04` auto-math & `R01–R02` wrong-ref tests | 6 | 6 | 0 | Automated regression | **PASS** |
| Physical `AI_Evaluation_Test_Dataset.docx` batch | 0 | — | — | Live DOCX | **NOT RUN** (file not present in workspace folder; tested via exact synthetic fixtures) |
| Live Gemini / Groq cloud API calls | 0 | — | — | Live cloud | **NOT RUN** (no API keys configured in `.env`) |
| Automated Chrome screenshot / zoom verification | 0 | — | — | Browser UI | **BLOCKED** (`DevToolsActivePort` missing) |

---

## 2. Phase 08 Acceptance Fixes Verified

1. **Unified single source of truth** (`evaluation/summary.py`): `Results`, `Compare`, all Plotly charts, and `recommend_models()` now consume the exact same `classify_row_status()` and `build_canonical_model_summary()`.
2. **All classifications separated:** `Verified Correct`, `Verified Incorrect`, `Reference Match`, `Partial Match`, `Unverified`, `Incomplete Generation`, and `Request Failed` appear distinctly across tables and the stacked `Answer Distribution` chart.
3. **Fair common-question verified accuracy:** `compute_common_verified_qids()` computes the intersection of independently verified questions across all compared models and displays exact denominators (`e.g. 1/1 common`) alongside verification coverage.
4. **Priority Index separated from Accuracy:** Renamed `Weighted Score` → `Priority Index (0-100)` with explicit notice that 100/100 does **not** mean 100% overall model accuracy.
5. **Percentage chart axes clamped strictly to `0–100`:** Applied to `verified_accuracy_hbar`, `completion_rate_hbar`, `category_grouped_bar`, and `historical_trend_line` with `cliponaxis=False`.
6. **Readability & contrast polish:** Boosted muted label contrast (`#4A3E42` light / `#DDD0D5` dark), enlarged dataframe cell fonts (`div[data-testid="stDataFrame"] *`), laid out Use-Case cards in a wider 2×2 grid so text never truncates, and added `overflow-wrap: anywhere`.
7. **Database preservation:** `database/evaluations.db` was **never deleted or altered**. *(Honest note: the workspace DB currently reports `runs=0, models=0, datasets=1 (36 questions)`; the user's earlier 6-question evaluation was not inside this path.)*

---

## 3. Honest Recommendation

- **Local Windows Use:** **GO** — All `120/120` automated checks, security scans, dependency checks, and live local Ollama inference pass cleanly.
- **Public Cloud Deployment:** **CONDITIONAL / NO-GO for Live Cloud Benchmark Claims** until:
  1. The project owner configures and validates `GEMINI_API_KEY` (and optional `GROQ_API_KEY`) securely in deployment secrets or keeps `PUBLIC_DEMO_MODE=true` (zero shared keys).
  2. The user completes one visual browser pass across desktop/laptop/mobile widths (`1920×1080`, `1366×768`, `390×844`) and all 4 font sizes (`14px`–`23px`).
  3. The physical `AI_Evaluation_Test_Dataset.docx` remaining batch is executed once API quota is provided.
