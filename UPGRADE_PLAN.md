# AI Evaluation Pipeline — Major Product Upgrade Plan

**Version:** `2.0.0` (Evaluator `3.0.0`)  
**Date:** 2026-12-28  
**Phase:** Reopened Phase 06 (Functional, Architectural, Verification & UI Upgrade)  
**Target Hardware:** Windows 11, 8 GB RAM, RTX 3050 GPU (lightweight CPU/cloud + single local Ollama model at a time)

---

## 1. Audit Findings (Before Upgrade)

- **Ollama live probe (`http://127.0.0.1:11434`):** Server is **reachable**!
  - `/api/tags` actually installed: **`qwen2.5-coder:3b`** (`1.93 GB`, `3.1B`, `Q4_K_M`, `context_length=32768`). Note this differs from the previously mentioned `7b` — proving dynamic discovery is essential.
  - `/api/ps` currently loaded: `[]` (none loaded).
- **Gemini API:** `GEMINI_API_KEY` is currently **not set** in `.env` (`gemini_key_present=False`). No live Gemini calls are claimed or fabricated.
- **SQLite (`database/evaluations.db`):** Backed up to `reports/evaluations_pre_upgrade_20261228.db`. Current live workspace DB contains `datasets=1` (`Core Evaluation Benchmark (36 Questions)`), `runs=0`, `models=0`, `integrity=ok`. Note: `evaluation_runs` lacked heartbeat/interrupted recovery columns, and `ai_responses` lacked structured verification/evidence/judge fields.
- **Prior limitations fixed in this upgrade:**
  1. Single-model dropdown replaced with grouped searchable multi-select (**Cloud Models — Gemini** + **Local Models — Ollama**).
  2. Dynamic Ollama discovery via `GET /api/tags` and `GET /api/ps` with zero hardcoded local models and zero auto-downloads.
  3. Demo/Mock mode removed completely from user-facing UI, catalogs, and default analytics (mock fixtures retained strictly inside `tests/`).
  4. Independent verification engine (`evaluation/verifier.py`) making **Expected Answer optional** (math AST verification, percentages/fractions, document passage evidence, safe Python static syntax checks, optional anonymized AI-as-a-Judge, multi-model agreement vs factual correctness).
  5. Safe local DOCX dataset & reference document support (`datasets/docx_parser.py` via `python-docx`).
  6. Interrupted-run recovery (`last_heartbeat`, `interrupted` status on abandoned `running` runs, resume remaining, retry failed).
  7. Refined Burgundy & Ivory Light/Dark theme with `Segoe UI`, enlarged typography (`16–17px` body/inputs, `32px` headings, `34px` key answers, readable high-contrast buttons), and 6-page sidebar navigation (`Evaluate`, `Results`, `Compare`, `Datasets`, `Models`, `Settings`).

---

## 2. Implementation Sequence

1. **Audit & backup** (Completed)
2. **Dynamic Ollama provider & factory** (`config.py`, `providers/ollama_provider.py`, `providers/factory.py`)
3. **Independent Verification Engine** (`evaluation/arithmetic.py`, `evaluation/verifier.py`, `evaluation/explain.py`)
4. **Safe DOCX dataset & document parser** (`datasets/docx_parser.py`, `datasets/manager.py`)
5. **SQLite schema upgrades & interrupted-run recovery** (`database/schema.py`, `database/repository.py`, `evaluation/runner.py`)
6. **Burgundy & Ivory theme + 6-section workspace UI** (`.streamlit/config.toml`, `assets/logo.svg`, `ui/theme.py`, `ui/charts.py`, `app.py`, `ui/pages/{evaluate,results,compare,datasets_page,models_page,settings_page}.py`)
7. **Regression & live verification** (`tests/test_upgrade.py`, updated legacy tests, live Ollama smoke test with `qwen2.5-coder:3b`)
8. **Docs & final report** (`UPGRADE_PLAN.md`, `BUG_FIX_REPORT.md`, `VERIFICATION_ENGINE.md`, `UI_REDESIGN_REPORT.md`, `PLAN.md`, `ARCHITECTURE.md`, `PROGRESS.md`, `TEST_REPORT.md`, `README.md`)

---

## 3. Non-Negotiable Safety & Honesty Rules

- Zero `eval()` / `exec()` on user or model text; no arbitrary execution of AI-generated code.
- Zero auto-downloads of Ollama models; never start a second Ollama server when already running.
- Never load multiple large local models simultaneously (sequential execution + unload only models loaded by this app).
- Zero fabricated correctness, accuracy, confidence, citations, or live Gemini results.
- Never treat multi-model agreement as factual proof.
- No React, Node.js, Docker, Groq, paid APIs, or heavy embedding models.
- Do not start Phase 08 or Phase 09.

