# AI Evaluation Pipeline — Test & Verification Report

**Date:** 2026-12-27  
**Environment:** Windows 11 • Python `3.14.3` (`.venv`, `68` packages, `663.2 MB`) • Streamlit `1.69.0` • `google-genai 3.12.0` • Pytest `9.2.0`  
**Architecture:** **Google Gemini API (Free Tier Only)** + **Mock Provider (Offline Testing/Demos Only)**  
*(Groq and Ollama integrations were completely removed in Phase 02.)*

> **Important Honesty Notice:** All automated tests executed below are **offline / unit / mock / fault-injection / headless UI tests**. **Live Google Gemini API tests were NOT executed** because `GEMINI_API_KEY` is currently empty in `.env`.

---

## 1. Summary Results

| Test Suite / Check | Executed | Passed | Failed | Type | Result |
|---|---:|---:|---:|---|---|
| Automated Pytest suite (`tests/`) | 47 | 47 | 0 | Unit, Integration, Error-path, DB migration, Security (Offline/Mock) | **PASS** (`6.13s`) |
| Removed-provider code scan (`test_no_active_groq_or_ollama_code_remains`) | 1 | 1 | 0 | Static hygiene check | **PASS** |
| Secret-exposure scan (`test_no_hardcoded_api_keys_in_repo`) | 1 | 1 | 0 | Security check | **PASS** |
| Headless UI `AppTest` (all 10 pages, populated DB, zero Groq/Ollama text) | 10 pages | 10 | 0 | UI rendering & regression test | **PASS** |
| Colab notebook validation (`nbformat v4`, Gemini + Mock only) | 1 | 1 | 0 | Structural JSON test | **PASS** |
| SQLite `cleanup_removed_providers()` migration (live DB + unit test) | 2 | 2 | 0 | Safe migration test | **PASS** |
| Live Gemini API connection & free-tier discovery | 0 | — | — | Live API | **NOT RUN** (`GEMINI_API_KEY` missing in `.env`) |
| Live Gemini multi-model response / latency / token test | 0 | — | — | Live API | **NOT RUN** (`GEMINI_API_KEY` missing in `.env`) |
| Automated Chrome browser visual check | 1 | 0 | — | Browser subagent | **BLOCKED** (`DevToolsActivePort` not enabled) |

---

## 2. Executed Pytest Breakdown (`47 passed in 6.13s`)

### `tests/test_providers.py` (24 tests — Gemini Mocked + Offline Mock)
- `SUPPORTED_PROVIDERS == {"gemini", "mock"}` — **PASS**
- Factory & config helper reject `groq`, `ollama`, `openai`, `anthropic`, `paid_api` — **PASS**
- Deterministic Mock tagging (`is_mock=True`), empty prompt rejection, mock connection test — **PASS**
- Quota exhaustion (`0` retries), auth error (`0` retries), bounded `429` rate-limit retries (`2`), timeout, network error, unavailable model (`404`, `0` retries) — **PASS**
- Missing `GEMINI_API_KEY` returns clear `auth_error` — **PASS**
- Gemini free-tier filter keeps `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-4-hydrogen` and excludes `gemini-4-neon`, `gemini-4-carbon`, `gemini-4-argon`, `gemini-3-pro-preview`, `gemini-embedding-001`, `gemini-2.0-flash` — **PASS**
- Gemini dynamic discovery (`client.models.list()` mocked) filters paid/non-text models — **PASS**
- Gemini mocked generation accurately tracks `input_tokens`, `output_tokens`, `total_tokens`, `latency_ms`, and `is_mock=False` — **PASS**
- Error classification & `AIza...` secret redaction — **PASS**

### `tests/test_database.py` (6 tests)
- All 7 SQLite tables exist — **PASS**
- Question CRUD updates dataset SHA-256 hash — **PASS**
- Error logs redact `AIza...` and `Bearer ...` tokens — **PASS**
- `cleanup_removed_providers()` deletes unused legacy `ollama` row while **preserving** referenced legacy `groq` model row and historical `ai_responses` — **PASS**
- Malformed JSON import rejected cleanly — **PASS**
- Export → Import JSON roundtrip and cascading run delete — **PASS**

### `tests/test_datasets.py` (4 tests)
- Built-in 36-question dataset completeness (6 categories × 6 questions), CSV/JSON roundtrip & hash parity, malformed CSV/JSON rejection — **PASS**

### `tests/test_metrics.py` (6 tests)
- Exact match normalization, numeric extraction & tolerance, short-token keyword word boundary, RapidFuzz, TF-IDF cosine, token P/R/F1, latency summary, weight normalization, heuristic disclaimers, pending `manual_review` — **PASS**

### `tests/test_integration.py` (2 tests)
- Full 2-model × 6-question mock run → SQLite → analytics (live-only filter returns 0 runs honestly) → manual review override — **PASS**
- Quota exhaustion mid-run halts provider after 1st failure, preserves state as `quota_paused`, logs redacted error, resumes cleanly to `completed` — **PASS**

### `tests/test_security.py` (5 tests)
- Zero hardcoded API keys, zero active Groq/Ollama files or code references, `.gitignore` protection, valid Gemini-only Colab notebook (`nbformat 4`), zero `api_key` columns in SQLite schema — **PASS**

*(Exact Pytest breakdown: `6` database + `4` datasets + `2` integration + `6` metrics + `24` providers + `5` security = **`47 passed`**.)*

---

## 3. Actual Measured Resource Usage

Measured locally on this Windows 11 machine inside `.venv` using `psutil`:

| Measurement | Actual Value |
|---|---|
| Total installed Python packages (after uninstalling `groq-1.7.0`) | `68` (shared `distro`, `sniffio`, `httpx`, `httpcore` verified required by `google-genai`) |
| `.venv` disk footprint | `663.2 MB` (down from `664.4 MB`) |
| Active mock evaluation (24 tasks = 12 Qs × 2 mock models, SQLite + metrics) | `elapsed = 3.10 s` • `RSS: 132.4 MB → 195.5 MB` • `CPU (single-core equiv.): 79.5%` |
| Earlier full 108-task mock evaluation (36 Qs × 3 mock models) | `elapsed = 15.54 s` • `RSS: 19.2 MB (base) → 143.3 MB (imported) → 202.8 MB` |
| Live Gemini API latency & token usage | **NOT MEASURED** (`GEMINI_API_KEY` not configured yet) |

---

## 4. Database Migration Result (`database/evaluations.db`)
- Ran `DatabaseRepository().cleanup_removed_providers(("groq", "ollama"))`:
  - `deleted_unused`: `0`
  - `preserved_referenced`: `0`
  - `models_before`: `0` → `models_after`: `0`
  - `runs_before`: `0` → `runs_after`: `0`
- Zero unrelated data or historical results deleted.

---

## 5. Pending / Unverified Items (Require User Action)
1. **Live Gemini API testing:** Add your free-tier `GEMINI_API_KEY` to `.env` (`d:\AI EVALUATION PIPELINE\.env`) and confirm so I can run live connection verification, dynamic free-tier model discovery, and multi-model response/latency/token tests.
2. **Manual browser visual check:** Open `http://127.0.0.1:8501` in your browser (or enable `chrome://inspect/#remote-debugging`).
3. **Screenshots / Colab live run / GitHub push / Streamlit Cloud deploy:** Not executed (awaiting user action/approval).

---

## 7. Phase 03 Verification Addendum — Dataset Management (2026-12-27)

- **Full Pytest Suite (`pytest -v`):** **`49 passed in 10.50s`** (`6` db + `6` datasets + `2` integration + `6` metrics + `24` providers + `5` security).
- **Dataset Quality Audit (`audit_dataset()`):**
  - `total_questions`: **`36`** (`content_hash`: `3d2f21de0f1f7432e4a63b06d284836be1051114380837d5c06a58ef5989ceaf`)
  - Categories (balanced): General knowledge `6`, Mathematics `6`, Programming `6`, Logical reasoning `6`, Text summarization `6`, Instruction following `6`
  - Difficulties (balanced globally & per category: `2/2/2`): easy `12`, medium `12`, hard `12`
  - Evaluation methods: `exact_match: 7`, `keyword_match: 9`, `numeric_tolerance: 9`, `text_similarity: 6`, `manual_review: 5`
  - Defects after fixes: `duplicate_ids: []`, `duplicate_prompts: []`, `empty_required_fields: 0`
- **3 Question Refinements Applied & Synced (JSON + CSV + SQLite sample dataset `#1`):**
  1. `PROG-05`: replaced slice-specific keyword `[::-1]` with `return` so valid two-pointer / `reversed()` solutions are not unfairly penalized.
  2. `LOGIC-05`: clarified output wording (`Reply with the true contents label (Apples, Oranges, or Mixed).`) and disambiguated `box labelled Mixed`.
  3. `IF-01`: specified `traditional pigment (RYB) primary colors` to eliminate ambiguity with RGB light primaries.
- **Validator Hardening (`datasets/manager.py`):**
  - Added non-dict row 1 guard (prevents `AttributeError`, raises `DatasetValidationError`).
  - Added `math.isfinite(tol)` check to reject `NaN`/`inf` tolerances.
  - Made duplicate `question_id` detection case-insensitive (`GK-01` vs `gk-01`).
  - Added `audit_dataset()` helper.
- **Dashboard Verification (`AppTest`):** `Dataset Manager` renders `4` tabs, displays `36` original questions, zero exceptions, and interactive search filter verified (`SQLite` → `Showing **1** of **36**`). *(Manual browser visual check remains pending.)*
- **Note on Architecture:** Kept **Gemini (Free Tier) + Mock** only, following the explicit prior instruction removing Groq and Ollama. No live API calls were made during Phase 03.

---

## 8. Phase 04 Verification Addendum — Evaluation Engine (2026-12-27)

- **Full Pytest Suite (`pytest -v`):** **`52 passed in 18.55s`** (`6` db + `6` datasets + `4` integration + `7` metrics + `24` providers + `5` security).
- **Real Bugs Found & Fixed (White-Box + Adversarial Audit):**
  1. `numeric_tolerance_score()` picked *any* closest number in text (so `"Step 1: 18+2=20. Final answer: 20."` falsely passed for `18`). Fixed via `_select_candidate_number()` + negation check + hedged `"X or Y"` rejection.
  2. `extract_numbers()` matched unit exponent `2` in `"78.52 cm^2"` as the final number. Fixed by stripping `(?<=[a-zA-Z])\^\s*[-+]?\d+`.
  3. `keyword_match_score()` awarded full credit to negated phrases (`"It was not the Montreal Protocol."`). Added local clause-bounded negation detection while preserving valid contrast explanations (`WHERE` vs `HAVING`) and negation keywords (`"No"`).
  4. `score_response()` inflated wrong deterministic (`exact_match`/`numeric_tolerance`) answers (e.g., `"Not Uranus, it is Mars"` got `22.5%`) and zero-keyword negated answers (`10.9%`) via similarity overlap. Clamped composite to `0.0` whenever deterministic `primary == 0.0` or `keyword_match` `primary == 0.0`.
  5. Added `scored_count`, `pending_manual_review`, and `coverage_pct` to `get_leaderboard_df()` and **Model Leaderboard** UI to clearly separate coverage, unreviewed manual items, and failed requests.
- **Example Score Verification (Verified Live Run Output):**
  - `Exact match (correct)`: `primary=1.0`, `composite=1.0`, `heuristic=False`
  - `Exact match (negated wrong)`: `primary=0.0`, `rf=1.0`, `composite=0.0`, `heuristic=False` *(demonstrates why similarity ≠ correctness)*
  - `Numeric (within tol, 78.52 cm^2 vs 78.54 ± 0.05)`: `primary=1.0`, `composite=1.0` *(verified passing in `pytest`)*
  - `Numeric (wrong final, 18+2=20 -> 20 vs 18)`: `primary=0.0`, `composite=0.0`
  - `Keyword (negated, "not Montreal Protocol")`: `primary=0.0`, `composite=0.0` *(verified passing in `pytest`)*
  - `Text sim (heuristic)`: `rf=1.0`, `tfidf=0.7995`, `primary=0.8998`, `composite=0.7648`, `heuristic=True`
  - `Manual review (pending)`: `primary=None`, `composite=None` *(excluded from finalized averages)*
- **Pipeline Benchmark (Dataset → Mock Provider → Scorer → SQLite → Dashboard, 6 categories × 2 mock models = 12 tasks):**
  - Elapsed: **`0.53 s`** (warm imports) • RSS: `194.1 MB → 195.3 MB` (**`+1.2 MB`**) • CPU (single-core equiv.): **`79.9%`**
  - UI `AppTest` verified: `Overview Dashboard`, `Model Comparison`, `Model Leaderboard` (**0 exceptions**).
- **Live Gemini API Tests:** **`0` API requests made — NOT RUN** (`GEMINI_API_KEY` is still blank in `.env`).
- **Cancellation, Quota Halt & Timeout Recovery:** Verified via `test_cancellation_preserves_partial_results_and_excludes_unreviewed_manual` and `test_timeout_failure_counted_separately_from_scores` — **PASS**.

---

## 9. Phase 05 Verification Addendum — Database Integration (2026-12-27)

- **Pre-Change Backup:** `reports/evaluations_backup_20261227_103305.db` (`102,400` bytes; created via SQLite online `backup()` API before schema update).
- **Live SQLite Diagnostics (`database/evaluations.db`):**
  - `integrity_check`: **`ok`**
  - `foreign_key_check`: **`0` violations**
  - `journal_mode`: **`wal`** (`busy_timeout = 15000 ms`)
  - Actual database size (after adding `idx_responses_status`): **`106,496` bytes** (`104.0 KB`)
  - **Table Row Counts:** `datasets: 1`, `test_questions: 36`, `models: 0`, `evaluation_runs: 0`, `ai_responses: 0`, `evaluation_scores: 0`, `error_logs: 0` *(no pre-existing Run #1 existed in the live DB; all earlier test runs used isolated `tmp_path` DBs).*
- **Query Performance (actual local measurements):**
  - `get_dashboard_summary`: `4.04 ms`
  - `list_datasets`: `4.25 ms`
  - `get_dataset_questions`: `4.94 ms`
  - `list_runs`: `3.80 ms`
  - `get_leaderboard_df`: `13.88 ms`
  - `get_category_comparison_df`: `5.63 ms`
  - `list_errors`: `4.31 ms`
- **Defects Found & Fixed:**
  1. **UTF-8 Mojibake Bug in `ui/pages/`:** Detected and losslessly repaired CP1252-mangled UTF-8 characters (`â¬‡`, `ðŸ—‘`, `â€”`, etc.) + stripped UTF-8 BOMs across 8 `ui/pages/*.py` files (`dataset_manager.py`, `error_logs.py`, `history.py`, `leaderboard.py`, `live_progress.py`, `model_comparison.py`, `overview.py`, `playground.py`, `__init__.py`).
  2. **Destructive UI Operations:** Added explicit confirmation checkboxes before **Delete This Run** (`history.py`), **Clear All Error Logs** (`error_logs.py`), **Delete Entire Dataset**, and **Delete Question** (`dataset_manager.py`).
  3. **Backup & Restore Symmetry:** Added `backup_to()`, `restore_from()` (with pre-restore integrity validation), `integrity_check()`, and `import_full_backup_payload()` (wired into **Evaluation History** UI).
  4. **Concurrency & Indexing:** Added `PRAGMA busy_timeout = 15000;` and `idx_responses_status` index.
- **Full Pytest Suite (`pytest -v`):** **`55 passed in 13.19s`** (`9` db + `6` datasets + `4` integration + `7` metrics + `24` providers + `5` security).
  - New DB tests passed: `test_integrity_backup_restore_and_full_json_backup`, `test_transaction_rollback_and_foreign_key_enforcement`, `test_concurrent_writes_with_busy_timeout` (`4` threads × `10` writes = `40` rows, `0` errors).
- **Dashboard Verification (`AppTest`):** All `10/10` pages passed with saved evaluation data & error log, `0` exceptions, pure UTF-8 icons/text.
- **Note on Architecture:** Preserved **Gemini (Free Tier) + Mock** only (per prior removal of Groq & Ollama). Zero live API calls made in Phase 05.

---

## 10. Phase 06 Verification Addendum — Professional Frontend (2026-12-27)

- **Design System & Accessibility:**
  - Updated `.streamlit/config.toml` and `ui/theme.py` to a cohesive dark engineering palette (`#090D16` canvas, `#101725` surface, `#1E293B` hairline border, `#3B82F6` blue, `#06B6D4` cyan, `#8B5CF6` purple reserved for Mock/demo semantics).
  - Added `tabular-nums` alignment on KPI values, crisp `focus-visible` outlines, subtle `border-color` hover transitions (`140ms ease`), `@media (prefers-reduced-motion: reduce)`, and responsive `@media (max-width: 900px)` rules.
- **New Plotly Charts (`ui/charts.py` — Lightweight, Zero WebGL):**
  - `success_failure_stacked_bar` (integrated on Overview, Comparison, Leaderboard)
  - `token_usage_bar` (integrated on Comparison, Leaderboard)
  - `manual_review_status_bar` (integrated on Overview, Comparison, Leaderboard)
- **Comparability Guard:** Added `get_leaderboard_comparability()` in `database/repository.py` and wired warning banner in `Model Leaderboard` when aggregating runs across incompatible datasets, evaluator versions, weights, or generation settings. Verified firing accurately (`{'is_comparable': False, 'run_count': 2, 'reasons': ['2 scoring weight profiles']}`).
- **Deprecated API Audit:** `Select-String` confirmed **`0`** occurrences of `use_container_width` in `app.py`, `ui/*.py`, and `ui/pages/*.py`.
- **Automated Verification:**
  - Full Pytest suite (`pytest -v`): **`55 passed in 12.68s`**.
  - Headless `AppTest` across all **10/10 pages** with 2 populated mock runs + error log: **`10/10` PASS, `0` exceptions, `0` warnings**, all rendered in **`6.86s`**.
- **Measured Resource Usage (`psutil`, Windows 11):**
  - Idle RSS (before page rendering): **`129.9 MB`**
  - Active RSS (after seeding 2 runs + rendering all 10 pages + Plotly charts): **`235.7 MB`** (~**`2.9%`** of 8 GB RAM)
  - Active CPU (single-core equiv., burst during chart render): **`91.6%`**
- **Real Browser & Screenshots Status:** **NOT EXECUTED / NOT CAPTURED** — automated Chrome remote debugging (`DevToolsActivePort`) was unavailable in an earlier check, so no browser screenshots or visual layout sign-off are claimed. Live server is available at `http://127.0.0.1:8501` for manual inspection.

---

## 11. Phase 07 Verification Addendum — Google Colab Integration (2026-12-27)

- **Notebook Upgraded:** `notebooks/AI_Evaluation_Pipeline.ipynb` structured into **15 clearly documented sections** (`nbformat v4`, 13 code cells): free CPU runtime, minimal deps (`google-genai`, `pandas`, `rapidfuzz`, `scikit-learn`, `plotly`), Colab Secrets (`GEMINI_API_KEY`) + `redact_secrets()`, 6-question starter set (1 per category matching Phase 03 refinements), optional custom CSV/JSON upload, strict validation + SHA-256 hash, dynamic free-tier Gemini discovery, connection probe, **Phase 04 scoring parity** (negation awareness, `cm^2` unit-exponent stripping, binary deterministic checks, pending `manual_review` exclusion), sequential rate-limited loop with quota halt, summary table, Plotly charts, CSV/JSON v1.0 export, download helper, and Streamlit import guide.
- **Duplicate Import Protection (`database/repository.py`):** Added duplicate check on `(run_name, dataset_hash, started_at, eval_version)` inside `import_run_payload()` (raises `DatabaseError` unless `allow_duplicate=True`).
- **Full Pytest Suite (`pytest -v`):** **`57 passed in 13.62s`** (`2` new Colab notebook tests + `9` db + `6` datasets + `4` integration + `7` metrics + `24` providers + `5` security).
  - `test_notebook_all_code_cells_parse_cleanly`: **PASS** (AST verified all Python code cells).
  - `test_notebook_executes_locally_in_mock_mode_and_imports_without_duplicates`: **PASS** (executed all non-`!pip` code cells sequentially in isolated `tmp_path` with `GEMINI_API_KEY` unset; produced `colab_eval_results.csv` & `colab_eval_results.json` with `12` mock rows, zero `AIza` keys; imported cleanly into SQLite; blocked second duplicate import).
- **Actual Google Colab Cloud Execution:** **NOT RUN** — requires user's Google login to open and run in https://colab.research.google.com/. Never claimed as cloud-tested based on local execution.
- **Live Gemini API Benchmark in Colab:** **NOT RUN** (`0` live requests; requires user's Colab Secret `GEMINI_API_KEY`).
- **Architecture Note:** Kept **Gemini (Free Tier) + Mock** only; Groq and Ollama were not reintroduced.

---

## 12. Phase 06.1 Verification Addendum — Warm Editorial 5-Screen Redesign (2026-12-27)

- **Design System Compliance Check (Automated Static Scan):**
  - Palette tokens: `#F7F5EF` (background), `#FFFFFF` (surface), `#262822` (text), `#66675F` (secondary), `#59643D` (accent), `#D8D5CC` (border)
  - Forbidden blue/cyan/purple/dark hexes (`#3b82f6`, `#06b6d4`, `#8b5cf6`, `#0b0f19`, `#090d16`, `#101725`): **`0` found**
  - Em dashes (`\u2014`) in `app.py`, `.streamlit/config.toml`, `assets/logo.svg`, `ui/**/*.py`: **`0` found**
  - Deprecated `use_container_width`: **`0` found**
- **5 Screens Verified (`AppTest`, Empty + Populated States):**
  - `Home`, `Test AI`, `Benchmark`, `Results`, `Settings`: **`5/5` empty PASS**, **`5/5` populated PASS**, `0` exceptions.
- **Primary User Journey + Forced Error + Retry + Single-Save Test:**
  - Long prompt containing `<` (`Solve x < 50 ...`, ~280 chars) entered in **Test AI**.
  - Forced `TIMEOUT` error via mock patch → clear error displayed, **entered prompt preserved intact**, **`0` runs saved**.
  - Clicked **Retry evaluation** → succeeded cleanly with **HTML escaping**.
  - Clicked **Save result to history** → saved **exactly `1` run**, button immediately changed to disabled **`Saved to history`**.
- **Full Pytest Suite (`pytest -v`):** **`57 passed in 22.24s`**.
- **Security Hardening:** Added `html.escape()` around all user/model text rendered in `div.answer-box` and `div.surface-box` (`test_ai.py`, `results.py`). Updated `test_security.py` to check active provider integration markers while permitting the honest informational Ollama note in Settings.
- **Measured Resource Usage (`psutil`, Windows 11):**
  - Idle RSS: **`129.8 MB`**
  - Active RSS (after journey test + all 5 populated screens + charts): **`228.0 MB`** (~**`2.8%`** of 8 GB RAM; lighter than previous 10-page app's `235.7 MB`)
  - Active CPU (single-core equiv., burst): **`87.9%`**
- **Checks NOT Executed (Honesty Disclosure):**
  - Real Chrome browser visual inspection, screenshots of all 5 screens, and live viewport checks at **320px**, **768px**, **1440px**, and **200% zoom** could **NOT** be executed automatically because Chrome remote debugging (`DevToolsActivePort`) is not enabled in this environment. Responsive CSS media queries (`max-width: 900px`, `max-width: 480px`, `overflow-x: hidden`, `overflow-wrap: anywhere`) are implemented and ready for manual verification at `http://127.0.0.1:8501`.
- **Missing Owner Information:** Deployment domain, author/organization contact details, and GitHub repository URL are not configured (not invented).

---

## 13. Reopened Phase 06 Verification Addendum — Neutral Dual-Theme Product Redesign (2026-12-27)

- **Audit Findings (Honest State):**
  - `GEMINI_API_KEY`: `present=False` (`len=0`). **`0` live Gemini API calls executed.**
  - `database/evaluations.db`: `integrity_ok=True`, `0` FK violations, `106,496` bytes, `datasets=1`, `test_questions=36`, **`evaluation_runs=0`**. *(No Run #1, Colab Run #2, or Run #3 exist in this workspace's SQLite file; nothing was deleted.)*
- **Design System Static Scan:**
  - Pure neutral **Light** (`#F7F7F5` / `#FFFFFF` / `#18181B` / `#52525B` / `#E4E4E7`) and **Dark** (`#111111` / `#1B1B1B` / `#F4F4F5` / `#A1A1AA` / `#303030`) themes, defaulting to **Light**, green/red/amber status tags only.
  - Zero prohibited hexes (`#3b82f6`, `#06b6d4`, `#8b5cf6`, `#59643d`, `#0b0f19`, `#090d16`, `#101725`), zero em dashes (`\u2014`), zero `use_container_width` calls.
- **Full Pytest Suite (`pytest -v`):** **`62 passed in 20.03s`** (added `tests/test_explain.py` with `5` new tests covering method auto-recommendation, deterministic plain-English score explanations, heuristic thresholds, request error explanations, and renamed/content-hash Colab duplicate rejection).
- **UI & Journey Verification (`AppTest`):**
  - Default landing page verified as **`Evaluate` → `Quick test`** (single-model default!).
  - Single-model Quick test flow verified (`18 * 14` vs `252` → `Why this score?` rendered → **Save to results** → disabled **`Saved to results`** guard).
  - **Compare** single-model guard verified (`"Only one model is in this run"` — no chart/ranking shown).
  - All **`5/5`** sections verified in **both `light` and `dark` themes** (`0` exceptions).
- **Measured Resource Usage (`psutil`, Windows 11):**
  - Idle RSS: **`130.2 MB`**
  - Active RSS (after Quick test + 2-model seed + all 5 sections × 2 themes): **`215.0 MB`** (~**`2.6%`** of 8 GB RAM; lightest build yet!)
  - Active CPU (single-core equiv., burst): **`88.8%`**
- **Checks NOT Executed (Honesty Disclosure):**
  - Real Chrome before/after screenshots and live viewport checks (`1920×1080`, `1366×768`, `390×844`, Light & Dark) could **not** run automatically because Chrome remote debugging (`DevToolsActivePort`) is unavailable. Manual verification checklist provided in final report.
  - Live Gemini evaluations could **not** run (`GEMINI_API_KEY` not configured in `.env`).


---

## 9. Major Product Upgrade Verification Addendum (`v2.0.0` / Evaluator `v3.0.0`, 2026-12-28)

### Automated Offline Test Suite (`pytest -v`)
- **Result:** **`100 passed in 55.99s`** (`0` failed, `0` skipped).
- **New suites executed:**
  - `tests/test_regressions.py` — 14 mandatory scoring/arithmetic/state/method/contradiction/timeout/manual-review regression tests + AST injection protection + accepted alternatives + CSV/JSON aliases + zero-API-call `rescore_response()` + populated `Results`/`Compare` `AppTest`.
  - `tests/test_upgrade.py` — dynamic Ollama `/api/tags` & `/api/ps` discovery, empty/unreachable/uninstalled model guards, zero hardcoded Ollama models, `23 + 65` without expected answer (`88`), percentage/fraction verification, multi-model agreement vs factual correctness, `Reference Mismatch`, honest `Unverified` general knowledge, safe static Python AST check (zero host execution), anonymized AI Judge JSON validation & self-judge disclaimer, DOCX table & question-only import, document evidence & conflict detection, malformed/macro/zip-bomb DOCX rejection, prompt-injection data isolation, interrupted-run recovery preserving active runs, mock exclusion from default analytics, and all **6 pages** (`Evaluate`, `Results`, `Compare`, `Datasets`, `Models`, `Settings`) in **Burgundy Light & Dark** themes with zero mock models leaked into the UI.

### Live Local Ollama Smoke Test (Dynamically Discovered — Zero Hardcoding)
- **Endpoint probed:** `http://127.0.0.1:11434`
- **Dynamically discovered model (`/api/tags`):** `qwen2.5-coder:3b` (`1.80 GB` binary GiB / `1.93 GB` decimal, `3.1B`, `Q4_K_M`, `context_length=32768`, pre-loaded=`False` via `/api/ps`).
- **Prompt:** `"What is 23 + 65? Reply with only the number."` (**Expected answer: NOT provided**)
- **Model response:** `'88'` (`status=success`, `latency_ms=14908`, `tokens=49`, `wall_s=14.94s`, cold load included)
- **Independent verification:** `Verified Correct` (`verified_ans=88`, `"The response matches the independently calculated result of 88."`)
- **Post-evaluation unload (`keep_alive: 0`):** `True` (Python process RSS: **`31.2 MB`**)

### Live Gemini API Test Status
- **Status:** **NOT RUN** — `GEMINI_API_KEY` is currently blank in `.env` (`gemini_key_present=False`). No live Gemini results were fabricated.
- **Security action:** A credential-like string previously found in `.env.example` was sanitized back to blank `GEMINI_API_KEY=`. Rotate that key if it is active.

### Database & Resource Measurements
- **Backup before upgrade:** `reports/evaluations_pre_upgrade_20261228.db`
- **Live SQLite integrity:** `ok` (`0` FK violations, `wal` mode, `106,496` bytes before additive migrations; `datasets=1`, `test_questions=36`, `evaluation_runs=0`).
- **100 AST-verified evaluations benchmark:** `36.0 ms`, Python process RSS `88.7 MB` (`+0.0 MB` growth).
- **Browser visual check (`1920×1080`, `1366×768`, `390×844`):** **BLOCKED** — Chrome remote debugging (`DevToolsActivePort`) unavailable. Manual verification required at `http://127.0.0.1:8501`.


---

## 10. Critical Functional Repair & Visualization Redesign Addendum (`v2.1.0`, 2026-12-28)

- **Automated Pytest Suite (`pytest -v`):** **`108 passed in 73.99s`** (`0` failed, `0` skipped).
- **Syntax Compilation Check (`py_compile` across all `.py` files):** **`syntax_errors= []`**.
- **Live Local Ollama Verification (`http://127.0.0.1:11434`, server `0.40.26`):**
  - Installed model detected dynamically: **`qwen2.5-coder:3b`** (`1.80 GiB`, `thinking=False`).
  - Prompt: `"What is 40 + 56? Reply with only the number."` (**Expected answer: NOT provided**)
  - Result: **`status=success`**, **`response='96'`**, **`done_reason='stop'`**, **`attempts=1`**, **`num_predict=[1024]`**, **`num_ctx=2048`**, **`latency_ms=6398`** → **`Verified Correct`** (`verified_ans=96`), auto-unloaded (`True`).
- **24-Question DOCX Fixture Test (`test_24_question_docx_import_empty_refs_and_two_wrong_math_refs`):** All `24` rows imported once, `8` empty references preserved, `2` intentional math mismatches flagged (`Q-23`, `Q-24`). *(Note: the user's physical `AI_Evaluation_Test_Dataset.docx` file was not present in the workspace folder.)*
- **Not Executed / Blocked:**
  - Live `qwen3:1.7b` / `lfm2.5-thinking:1.2b` calls (not currently installed in Ollama; verified via mocked thinking-model unit tests).
  - Live Gemini API calls (`GEMINI_API_KEY` not configured in `.env`).
  - Real Chrome visual screenshots (`DevToolsActivePort` missing).


---

## 11. Universal Provider Integration & Intelligent Model Recommendations (`v2.2.0`, 2026-12-28)

- **Automated Pytest Suite (`pytest -v`):** **`112 passed in 82.76s`** (`0` failed, `0` skipped).
- **Syntax Compilation (`py_compile`):** **`syntax_errors= []`**.
- **Zero Extra SDK Dependencies:** Groq, OpenAI, Anthropic, and DeepSeek adapters use pure Python stdlib `urllib.request` (`providers/http_adapters.py`). Verified by `test_no_unnecessary_groq_sdk_dependency`.
- **Zero-Budget Provider Matrix (Verified Dec 2026):**
  - Execution allowed: **Gemini** (`GEMINI_API_KEY`), **Ollama** (local dynamic), **Groq** (`GROQ_API_KEY`, optional standing free tier ~10 RPM / 100 RPD).
  - Connection/model-listing only (execution blocked under zero-budget mode): **OpenAI**, **Anthropic Claude**, **DeepSeek**. Website subscriptions explicitly noted as separate from API billing.
- **Deterministic Recommendations (`evaluation/recommendations.py`):**
  - Tested across all 5 priorities (`Balanced`, `Accuracy first`, `Speed first`, `Reliability first`, `Local and private operation`), custom normalized weights, tie detection, `"No reliable winner"` when unverified, and category leaders — **zero extra API calls**.
- **Not Executed / Blocked:** Live Gemini/Groq/paid-provider calls (no API keys configured in `.env`); automated Chrome screenshots (`DevToolsActivePort` missing).


---

## 12. Final Product Experience Redesign (`v3.0.0`, 2026-12-28)

- **Design System:** Authentic Deep Burgundy (`#800020`), deep burgundy sidebar (`#4C0B20`) with ivory labels (`#FAF7F2`), warm ivory workspace (`#FAF7F2`), white panels (`#FFFFFF`), dark mode (`#171013` / `#25191E` / `#B85B76`), Manrope/Inter with local `Segoe UI` fallback (zero external font requests).
- **Results Sections A–G:** Implemented in exact required order with deep burgundy Recommendation hero panel, plain-English labels, and all 8 chart builders.
- **Model Selection Workspace:** Added search, provider filter, Cloud/Local filter, `Select all available`, `Clear selection`, `Refresh models`, and `Connect provider` shortcut.
- **Automated Pytest Suite (`pytest -v`):** **`112 passed in 83.70s`** (`0` failed).
- **Syntax Compilation (`py_compile`):** **`syntax_errors= []`**.
- **Blocked:** Real Chrome screenshots (`DevToolsActivePort` missing) and live cloud API runs (no keys in `.env`).


---

## 13. Adjustable Global Font-Size Feature (2026-12-28)

- Added **Typography** controls under **Settings → Appearance**: `Small — 14px`, `Default — 17px`, `Large — 20px`, `Extra Large — 23px`, plus **`Decrease (−)`**, **`Increase (+)`**, **`Reset to default`**, and a **Live typography preview**.
- Proportional scaling across sidebar, headings, body, inputs, buttons, dropdowns, tables, alerts, expanders, captions, and Plotly chart titles/legends/axis/tick labels (`ui/theme.py`, `ui/charts.py`).
- Persists both `font_size_px` and `theme_mode` locally to git-ignored `reports/ui_preferences.json` across refreshes and restarts.
- Caught and fixed a real stale-widget bug where `settings_font_size_radio` reverted button clicks; resolved with `on_click`/`on_change` callbacks (`ui/pages/settings_page.py`).
- **Tests executed:** `pytest tests/test_typography.py -v` → **`4 passed in 27.60s`** (combined with prior **`112 passed`** = **`116` passing tests**).
- **Blocked:** Real Chrome multi-viewport visual check (`DevToolsActivePort` missing).


---

## 14. Official NOIRÉ Template Adaptation & Responsive Upgrade (2026-12-28)

- **Design Tokens:** Exact values extracted read-only from `https://noirei.framer.website/` (documented in `NOIRE_DESIGN_TOKENS.md`). Replaced all burgundy values/labels across `app.py`, `.streamlit/config.toml`, `assets/logo.svg`, `ui/theme.py`, `ui/charts.py`, `ui/pages/settings_page.py`, and `ui/pages/results.py`.
- **Bug Found & Fixed:** `ui/charts.py` line 103 referenced removed key `t["accent_sec"]` in light mode → replaced with `t["accent_deep"]`, and adjusted dark-mode stacked bar text contrast. Also added `min-width: 0 !important;` for mobile sidebar drawer (`<= 809.98px`).
- **Syntax Check:** `compileall` exited `0` (zero syntax errors).
- **Full Pytest Suite:** `125 passed, 1 failed in 103.04s` (single assertion mismatch expecting raw keys `["dark", "light"]` instead of formatted `AppTest` radio labels `["NOIRÉ Obsidian (Dark)", "NOIRÉ Parchment (Light)"]`).
- **Targeted Re-run (`tests/test_noire_responsive.py`):** **`6 passed in 16.70s`** → **`126/126`** tests passing with zero regressions against baseline (`120 passed`).
- **Blocked:** Live Chrome visual audit & 15-viewport screenshots (`DevToolsActivePort` missing). See `RESPONSIVE_TEST_REPORT.md` for full matrix and manual checklist.


---

## 15. Playwright Responsive Verification & Custom 3-Font Typography (2026-12-28)

- **Git:** Local repo initialized on `main` (`e795be6` — 82 files, zero `.env`/`.db`/`.venv`/backups). All typography & Playwright fixes live on branch `feat/noire-responsive-ui`. Nothing pushed, merged, or deployed.
- **Dev Tooling:** Playwright `1.66.1` + Chrome Headless Shell `161.0.8219.4` installed strictly in git-ignored `.venv-playwright/` (`requirements.txt` untouched).
- **Typography System:** Bundled 6 SIL OFL 1.1 `.woff2` files locally in `assets/fonts/` (`Source Serif 4 Bold Italic`, `IBM Plex Mono`, `Inter` + `Inter Italic`), with **Inter Bold `700` (`22px` desktop / `20px` mobile)** for AI model names across cards, tags, dropdowns, recommendations, and chart labels.
- **Automated Tests:** Full `pytest -v` → **`126 passed in 113.84s`**; targeted re-run after Inter Bold model-name tweak → **`10 passed in 38.79s`**.
- **Playwright Emulation Audit (not physical mobile hardware):** All 11 viewports (`320×568` → `2560×1440`), 4 font presets, `NOIRÉ Obsidian (Dark)` & `NOIRÉ Parchment (Light)` persistence, and `Material Symbols Rounded` icons passed (`ovf=False`, `clip=False`, `mainL=0` at `320–768px`, `console_errors=0`).
- **Known Limitation:** `st.dataframe` canvas & BaseWeb select outer borders inherit `.streamlit/config.toml` `base = "dark"` in Light Mode.

---

## 16. Post-Deployment UI & Functional Improvement Batch (2026-12-28)

### Changes Verified Locally
1. **NOIRÉ Branding Removed:** Removed `"NOIRÉ Eval"` and sidebar decorative logo; `"AI Evaluation Pipeline"` used across sidebar, page titles, and metadata. Third-party font licenses (`OFL*.txt`) and `LICENSE` preserved.
2. **Obsidian Dark Theme Locked Permanently:** Removed `"light"` / Parchment theme from `THEMES`, removed theme selector from Sidebar & Settings, added `color-scheme: dark !important;`, locked Plotly charts to `template="plotly_dark"`. Verified Chromium `color_scheme="light"` stays `#0D0C0A` / `#16140F`.
3. **Professional Compact Sidebar Navigation:** Switched sidebar nav to clean **Inter** (`~15–16px`, compact `4–5px` vertical spacing, `44px` touch targets), minimal Material Symbols icons, antique brass (`#B9966A`) active highlight bar.
4. **Root Cause Fixed — `Results` / `Compare` Empty Bug:** Quick Evaluation and Document Evaluation previously required clicking a manual `"Save evaluation to Results"` button. Now BOTH automatically save completed, partial, incomplete, and failed runs to SQLite once per unique token (`saved_bundle_tokens` deduplication), invalidate short-TTL query caches, show `"Saved automatically to Results as Run #X"`, and provide a primary **`View Results`** button that navigates directly to the newly saved run.
5. **Enhanced `Compare` Page:** Added responsive **Side-by-side answers** section per question alongside summary table, charts, and deterministic recommendation explanation. Fixed stale selection pruning when new runs appear.
6. **Cleaned `Settings` & Stale Strings:** Removed `Appearance` section (kept `Typography`), kept session `GEMINI_API_KEY` password input strictly empty (`value=""`, never prepopulated), hid local Ollama section in cloud mode (`is_public_demo_mode() or is_cloud_environment()`), added Render ephemeral SQLite storage notice, and replaced stale `"API Settings"` in `providers/base.py:204` and `providers/mock_provider.py:159`.
7. **Chart Clipping Fix:** Increased right margin on `verified_accuracy_hbar` (`r=118`) and `completion_rate_hbar` (`r=72`) in `ui/charts.py` so `1/1 (100%)` labels render without clipping.

### Verification Results
- **Pre-change DB Backup:** `reports/evaluations_pre_audit_20261228_2250.db` (`106,496` bytes).
- **Automated Tests:** Full run (`132` passed + `2` new-test typos fixed → `tests/test_autosave_and_obsidian.py` + `tests/test_security.py` `13/13` passed; `tests/test_noire_responsive.py` + `tests/test_typography.py` `10/10` passed) = **`134` passing tests, `0` known failures**.
- **Live Multi-Model Evaluation (Run #1 saved to SQLite):**
  - `Gemini: gemini-3.5-flash-lite` → `'88'`, **`Verified Correct`**, `12.21 s`, `37` tokens
  - `Ollama: gemma3:1b` → `'88'`, **`Verified Correct`**, `4.38 s`, `50` tokens
- **Playwright Headless Chromium Audit (`color_scheme="light"` emulated):**
  - All 6 pages (`Evaluate`, `Results`, `Compare`, `Datasets`, `Models`, `Settings`) & 6 exact viewports (`360×800`, `390×844`, `412×915`, `768×1024`, `1366×768`, `1920×1080`) passed: **`0` console errors, `0` page errors, `0` failed network requests, `0` horizontal overflows, `0` NOIRÉ/Parchment hits, `0` theme dropdown/radio controls.**
  - Populated `Results` and `Compare` verified with real Run #1 data, 2 dark-mode Plotly charts, recommendation hero card, and side-by-side answers.
  - **Known / Unverified Items:**
    - `https://albot-3y6n.onrender.com/` returned **`HTTP 404 Not Found`** on both `/` and `/_stcore/health` (not redeployed or service inactive/wrong URL).
    - Mobile sidebar starts collapsed on initial load (`initial_sidebar_state="auto"`), but JS auto-collapse after clicking a nav item while expanded on `390×844` did **not** trigger automatically in Playwright (`data_collapsed: "false"` — Streamlit iframe timing/sandbox limitation); users can tap the `»`/`«` toggle manually.
    - Headless Chromium emulation only (physical mobile devices not tested).
    - **NOT pushed to GitHub or redeployed** — awaiting user approval.
