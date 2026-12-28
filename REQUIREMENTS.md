# AI Evaluation Pipeline — Requirements Specification

**Version:** 1.0  
**Date:** 2026-12-27  
**Priority Legend:** `MUST` = Mandatory for v1, `SHOULD` = Strongly recommended, `MAY` = Optional enhancement

---

## 1. Functional Requirements (FR)

### 1.1 Provider Integration (`providers/`)
- **FR-01 (`MUST`)**: Provide separate, interchangeable provider modules for **Google Gemini** (primary and only live provider) and **Mock** (offline testing/demo), implementing a shared abstract base class. *(Groq and Ollama were intentionally removed in Phase 02 to keep the architecture lightweight.)*
- **FR-02 (`MUST`)**: Support API connection testing for any selected provider/model before running full evaluations.
- **FR-03 (`MUST`)**: Support configurable model selection (presets + custom model ID input) and equivalent generation parameters (`temperature`, `max_tokens`, `system_prompt`, `timeout_seconds`) wherever supported by the provider.
- **FR-04 (`MUST`)**: Collect response text, response latency (milliseconds via `time.perf_counter`), status (`success`, `error`, `quota_exceeded`, `timeout`, `auth_error`, `rate_limited`, `model_unavailable`), HTTP/error details, and token usage (`input_tokens`, `output_tokens`, `total_tokens`) when reported by the provider.
- **FR-05 (`MUST`)**: Handle authentication errors, timeouts, network failures, unavailable models, rate limits (`429`), and quota exhaustion explicitly with structured error types (no silent swallowing).
- **FR-06 (`MUST`)**: Implement a limited retry mechanism (bounded retries with backoff) strictly for transient failures (e.g., temporary network glitch or short rate limit)—**never** retrying auth errors or exhausted daily quotas indefinitely.
- **FR-07 (`MUST`)**: Upon quota exhaustion for a provider:
  1. Immediately stop sending further requests to that provider.
  2. Display a clear quota-exceeded alert in the UI.
  3. Preserve all completed evaluation results in SQLite.
  4. Allow the user to resume remaining questions later or manually select another free provider.
- **FR-08 (`MUST`)**: Run evaluation requests **sequentially by default** (no continuous background polling or aggressive concurrency) with configurable delay between requests.
- **FR-09 (`MUST`)**: Support dynamic discovery of free-tier-eligible Gemini models (`client.models.list()`) with strict filtering that excludes paid-only and non-text models.
- **FR-10 (`MUST`)**: Never enable billing, never switch to paid models/services automatically.
- **FR-11 (`MUST`)**: Clearly tag every mock response with `is_mock = True` and `[MOCK]` display labels; never present mock results as real AI evaluations.

### 1.2 Dataset Management (`datasets/`)
- **FR-12 (`MUST`)**: Ship a built-in sample dataset of **at least 30 original test questions** covering all 6 required categories:
  - General knowledge
  - Mathematics
  - Programming
  - Logical reasoning
  - Text summarization
  - Instruction following
- **FR-13 (`MUST`)**: Every dataset record must contain:
  - `question_id` (unique string within dataset)
  - `category`
  - `prompt` (input prompt)
  - `expected_answer`
  - `evaluation_method` (`exact_match`, `numeric_tolerance`, `keyword_match`, `text_similarity`, `manual_review`)
  - `difficulty` (`easy`, `medium`, `hard`)
  - *(Optional helpful metadata: `keywords`, `numeric_tolerance`, `notes`)*
- **FR-14 (`MUST`)**: Support uploading **CSV** and **JSON** datasets.
- **FR-15 (`MUST`)**: Validate uploaded files (required columns/fields, non-empty file, non-empty prompt/expected answer, valid category/method/difficulty, duplicate ID check) and **reject malformed files with clear, actionable error messages**.
- **FR-16 (`MUST`)**: Provide dataset preview table, search/category/difficulty filters, and downloadable sample datasets (CSV and JSON).
- **FR-17 (`MUST`)**: Support adding custom questions, editing existing questions, and deleting questions (persisted in SQLite).

### 1.3 Evaluation Engine (`evaluation/`)
- **FR-18 (`MUST`)**: Implement modular, unit-testable scoring methods:
  - **Exact-match evaluation** (normalized whitespace/case/punctuation option)
  - **Numeric answer comparison with configurable tolerance** (handles numbers embedded in text, signs, commas, decimals)
  - **Keyword matching** (case-insensitive phrase/token matching returning hit ratio)
  - **Text similarity** using lightweight algorithms (RapidFuzz ratio/token_set_ratio + scikit-learn TF-IDF cosine similarity)
  - **Precision, Recall, and F1** where applicable (token/keyword overlap sets)
  - **Response latency** (ms, min/avg/median/p95/max)
  - **Success and failure rates** (including timeout/quota breakdown)
  - **Token usage** (input/output/total when reported; explicitly marked `N/A` when unavailable)
- **FR-19 (`MUST`)**: Assign task-appropriate default evaluation methods per question while allowing manual override.
- **FR-20 (`MUST`)**: Clearly label heuristic scores (RapidFuzz, TF-IDF cosine, token F1) with an honest note that similarity alone does **not** measure factual correctness or intelligence.
- **FR-21 (`MUST`)**: Provide a **manual review workflow** (score 0–100 or pass/partial/fail + reviewer notes) for open-ended responses, saved back into SQLite and reflected in aggregate metrics.
- **FR-22 (`MUST`)**: Support **configurable scoring weights** (e.g., primary accuracy/task score, keyword/similarity secondary score, optional manual review weight) persisted with each run.
- **FR-23 (`MUST`)**: Ensure **reproducibility** by recording `model_id`, `provider`, `timestamp_utc`, generation settings (`temperature`, `max_tokens`, `system_prompt`), `dataset_id`/hash, `evaluation_method_version`, and scoring weights on every run.
- **FR-24 (`MUST`)**: Support resuming a partially completed or quota-paused evaluation run without re-querying already-completed `(model, question)` pairs.

### 1.4 Database Layer (`database/`)
- **FR-25 (`MUST`)**: Use **SQLite** with 7 normalized tables:
  1. `models`
  2. `datasets`
  3. `test_questions`
  4. `evaluation_runs`
  5. `ai_responses`
  6. `evaluation_scores`
  7. `error_logs`
- **FR-26 (`MUST`)**: Implement save, retrieve, filter, compare historical runs, delete selected evaluation records (with cascading cleanup), and export/backup (CSV and JSON) plus JSON run import (for Colab results).
- **FR-27 (`MUST`)**: **Never** store API keys, tokens, or secrets in any database table or error log.

### 1.5 Frontend Dashboard (`app.py`, `ui/`)
- **FR-28 (`MUST`)**: Build a modern, responsive, dark-themed Streamlit dashboard with restrained blue (`#3B82F6`) and purple (`#8B5CF6`) accents and accessible contrast.
- **FR-29 (`MUST`)**: Provide exactly these **10 pages**:
  1. Overview Dashboard
  2. Model Configuration
  3. Dataset Manager
  4. Evaluation Playground
  5. Live Evaluation Progress
  6. Model Comparison
  7. Model Leaderboard
  8. Evaluation History
  9. Error Logs
  10. API Settings
- **FR-30 (`MUST`)**: Overview Dashboard must display real computed metrics from SQLite:
  - Total evaluation runs
  - Total questions tested
  - Average evaluation score
  - Average response latency
  - Successful requests
  - Failed requests
- **FR-31 (`MUST`)**: Include interactive Plotly bar charts, line charts, category-wise comparison, side-by-side response comparison, score vs. latency comparison, progress indicators, search/filters, and CSV/JSON download buttons.
- **FR-32 (`MUST`)**: Every visible button must execute real functionality; zero fake/hardcoded placeholder statistics; persistent visual distinction between Live and Mock runs.

### 1.6 Google Colab Integration (`notebooks/`)
- **FR-33 (`MUST`)**: Provide `notebooks/AI_Evaluation_Pipeline.ipynb` with executable cells covering:
  1. Dependency installation
  2. Loading `GEMINI_API_KEY` from Colab Secrets (`google.colab.userdata`) with Mock fallback
  3. Loading the evaluation dataset
  4. Testing free AI models
  5. Running sequential evaluations
  6. Generating Plotly comparison charts
  7. Exporting results as CSV and JSON in the exact schema expected by the main app
  8. Instructions/code snippet for importing exported JSON back into the local Streamlit  app
- **FR-34 (`MUST`)**: Work completely independently of the local Streamlit server using Gemini free-tier models or clearly labelled Mock models.

### 1.7 Testing, Security & Packaging
- **FR-35 (`MUST`)**: Provide automated Pytest suite covering unit, integration, black-box, white-box, API errors, invalid datasets, SQLite operations, UI logic/helpers, secret exposure check, and dependency sanity check.
- **FR-36 (`MUST`)**: Generate `TEST_REPORT.md` reporting actual executed test counts, pass/fail status, measured memory usage (if environment supports it), unresolved issues, and explicit separation of mock tests vs. live API tests.
- **FR-37 (`MUST`)**: Provide `README.md`, `LICENSE`, `.env.example`, `.gitignore`, `.streamlit/config.toml`, Windows setup/startup scripts, and Streamlit Cloud deployment documentation.

---

## 2. Non-Functional Requirements (NFR)

| ID | Category | Requirement |
|---|---|---|
| **NFR-01** | Performance & Hardware | Must run comfortably on Windows 11 with **8 GB RAM**; idle memory footprint kept lightweight (no PyTorch/Transformers/Docker). |
| **NFR-02** | Responsiveness | Avoid heavy CSS animations, video backgrounds, or large JS bundles; use `@st.cache_data` / `@st.cache_resource` appropriately for DB connections and read-only lookups. |
| **NFR-03** | Security & Secrets | API keys read exclusively from environment variables (`.env`), Streamlit secrets (`st.secrets`), or in-memory session input—never committed to Git, never written to SQLite, never echoed in logs, tracebacks, or screenshots. |
| **NFR-04** | Cost Control | Strict zero-budget operation; no paid dependencies or billing triggers. Public demo defaults to Mock mode. |
| **NFR-05** | Reliability & Recoverability | Each completed prompt result is committed to SQLite immediately so crashes, network drops, or quota exhaustion never lose prior work. |
| **NFR-06** | Usability | Beginner-friendly setup, clear plain-English error messages, empty-state guidance when no runs exist yet, tooltips explaining heuristic metrics. |
| **NFR-07** | Maintainability | Clean modular Python packages (`providers`, `evaluation`, `datasets`, `database`, `ui`) with type hints, docstrings, and centralized `config.py`. |
| **NFR-08** | Portability | Cross-platform `pathlib.Path` handling; works on Windows 11 (primary), macOS/Linux, Google Colab, and Streamlit Community Cloud. |
| **NFR-09** | Honesty & Transparency | Never fabricate benchmarks, unmeasured performance numbers, or pass statuses. Always label mock outputs and heuristic scores clearly. |
| **NFR-10** | Data Privacy | Disclose that free-tier APIs (e.g., Gemini free tier) may use submitted prompts for model improvement. Redact potential API key strings from error messages before logging. |

