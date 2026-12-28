# AI Evaluation Pipeline — System Architecture

**Version:** `2.0.0` (Evaluator `3.0.0`)  
**Date:** 2026-12-28  
> **v2.0.0 Upgrade Note:** Active UI providers are **Cloud Models — Gemini (Free Tier)** and **Local Models — Ollama (dynamically detected via `GET /api/tags` and `GET /api/ps`)**. Mock mode is removed from the UI and retained strictly inside `tests/`. New core modules: `providers/ollama_provider.py`, `evaluation/arithmetic.py`, `evaluation/verifier.py`, `datasets/docx_parser.py`, `ui/pages/models_page.py`. Theme: **Burgundy & Ivory** Light (default) & Dark (`Segoe UI`), 6-section sidebar nav (`Evaluate`, `Results`, `Compare`, `Datasets`, `Models`, `Settings`). See `UPGRADE_PLAN.md` and `VERIFICATION_ENGINE.md`.

---

## 1. Architectural Overview

The AI Evaluation Pipeline follows a clean, lightweight, modular layered architecture designed for low memory consumption (≤ 8 GB RAM Windows 11 laptops), zero external infrastructure, and strict separation of concerns.

```mermaid
flowchart TD
    User["User (Web Browser / Windows 11)"] --> UI["Streamlit Frontend (app.py + ui/)<br/>10-Page Dark Dashboard"]
    
    subgraph Core["Application Core"]
        CFG["config.py<br/>Env, Secrets, Defaults, Free-Tier Catalog"]
        DM["Dataset Manager<br/>datasets/manager.py"]
        RUNNER["Evaluation Runner<br/>evaluation/runner.py"]
        SCORER["Scoring Engine<br/>evaluation/metrics.py & scorer.py"]
        REPO["SQLite Repository<br/>database/repository.py"]
    end

    subgraph Providers["Provider Layer (providers/)"]
        BASE["BaseProvider (ABC)<br/>Retry, Timeout, Error Mapping"]
        GEM["GeminiProvider<br/>google-genai SDK (Free Tier)"]
        MOCK["MockProvider<br/>Deterministic Demo Mode"]
    end

    UI --> DM
    UI --> RUNNER
    UI --> REPO
    UI --> CFG

    RUNNER --> BASE
    RUNNER --> SCORER
    RUNNER --> REPO
    RUNNER -.->|"Quota Hit → Halt & Save"| UI

    BASE --> GEM
    BASE --> MOCK

    GEM --> GEM_API["Google AI Studio<br/>(Free Tier API)"]

    DM --> REPO
    REPO --> DB[("SQLite DB<br/>database/evaluations.db")]
    
    COLAB["Google Colab Notebook<br/>notebooks/AI_Evaluation_Pipeline.ipynb"] -->|"Export CSV / JSON"| EXPORT["Portable Results<br/>(.json / .csv)"]
    EXPORT -->|"Import"| UI
    REPO -->|"Backup / Download"| EXPORT
```

---

## 2. Data Flow Diagram (Evaluation Execution)

```mermaid
sequenceDiagram
    actor U as User
    participant UI as Streamlit UI
    participant R as EvaluationRunner
    participant P as Provider (Gemini/Mock)
    participant S as Scorer & Metrics
    participant DB as SQLite Repository

    U->>UI: Select Dataset, Models, Weights & Start Run
    UI->>DB: Create evaluation_runs record (status=running)
    loop For each Model (sequential)
        loop For each Question (sequential)
            R->>DB: Check if already completed (resume support)
            alt Already completed
                R-->>UI: Skip & update progress
            else Not yet evaluated
                R->>P: generate(prompt, params)
                alt Success
                    P-->>R: ProviderResponse (text, latency_ms, tokens)
                    R->>S: score_response(question, response, weights)
                    S-->>R: EvaluationScore (method, numeric, heuristic flag)
                    R->>DB: Save ai_responses + evaluation_scores immediately
                    R-->>UI: Update live progress & partial metrics
                else Quota Exceeded
                    P-->>R: QuotaExceededError
                    R->>DB: Log redacted error in error_logs
                    R->>DB: Update run status = quota_paused
                    R-->>UI: Halt provider, alert user, preserve results
                else Transient / Other Error
                    P-->>R: Structured ProviderError
                    R->>DB: Save failed ai_responses + error_logs
                    R-->>UI: Continue next item / show warning
                end
            end
        end
    end
    R->>DB: Finalize evaluation_runs (status=completed/partial)
    UI-->>U: Display comparison, leaderboard & export options
```

---

## 3. Repository Structure

```text
ai-evaluation-pipeline/
├── app.py                        # Streamlit entry point & navigation router
├── config.py                     # Settings, .env/secrets loader, free-tier model catalog
├── requirements.txt              # Minimal pinned/bounded Python dependencies
├── .env.example                  # Template for API keys (never committed with real keys)
├── .gitignore                    # Excludes .env, .venv, *.db, caches, reports temp files
├── README.md                     # GitHub documentation & setup guide
├── LICENSE                       # MIT License
├── PLAN.md                       # Phase 00 master project plan
├── PROGRESS.md                   # Live phase-by-phase tracker
├── REQUIREMENTS.md               # Functional & non-functional requirements
├── ARCHITECTURE.md               # System design, diagrams, schema & security model
├── TEST_REPORT.md                # Actual test execution report (Phase 08)
├── setup_windows.bat             # One-time Windows venv & dependency setup
├── run_windows.bat               # One-command Windows app launcher
├── .streamlit/
│   ├── config.toml               # Dark theme (blue/purple accents) & lightweight server config
│   └── secrets.toml.example      # Template for Streamlit Community Cloud secrets
├── providers/
│   ├── __init__.py
│   ├── base.py                   # BaseProvider ABC, ProviderResponse, error hierarchy, retry
│   ├── gemini_provider.py        # Gemini free-tier API via google-genai (+ dynamic discovery)
│   ├── mock_provider.py          # Clearly labelled deterministic mock responses
│   └── factory.py                # Provider registry & safe factory
├── evaluation/
│   ├── __init__.py
│   ├── metrics.py                # Pure scoring functions (exact, numeric, keyword, similarity, P/R/F1)
│   ├── scorer.py                 # Weighted composite scorer & heuristic labelling
│   └── runner.py                 # Sequential runner with resume, quota halt & progress callbacks
├── datasets/
│   ├── __init__.py
│   ├── manager.py                # CSV/JSON loader, validator, exporter, built-in seeder
│   ├── sample_questions.json     # 36 original questions across 6 categories
│   └── sample_questions.csv      # CSV mirror of sample dataset
├── database/
│   ├── __init__.py
│   ├── schema.py                 # SQLite DDL for all 7 required tables & migrations
│   └── repository.py             # Parameterized CRUD, comparison queries, JSON import/export
├── ui/
│   ├── __init__.py
│   ├── theme.py                  # Restrained dark-mode CSS & metric card helpers
│   ├── charts.py                 # Reusable Plotly chart builders
│   └── pages/
│       ├── overview.py           # 1. Overview Dashboard
│       ├── model_config.py       # 2. Model Configuration
│       ├── dataset_manager.py    # 3. Dataset Manager
│       ├── playground.py         # 4. Evaluation Playground
│       ├── live_progress.py      # 5. Live Evaluation Progress
│       ├── model_comparison.py   # 6. Model Comparison
│       ├── leaderboard.py        # 7. Model Leaderboard
│       ├── history.py            # 8. Evaluation History
│       ├── error_logs.py         # 9. Error Logs
│       └── api_settings.py       # 10. API Settings
├── tests/
│   ├── __init__.py
│   ├── conftest.py               # Temp SQLite DB & fixture helpers
│   ├── test_providers.py         # Provider error/retry/mock/quota unit tests
│   ├── test_datasets.py          # Validation, malformed file, CRUD tests
│   ├── test_metrics.py           # Exact/numeric/keyword/similarity/P-R-F1/weight tests
│   ├── test_database.py          # Schema, CRUD, key-leak prevention, import/export tests
│   ├── test_integration.py       # End-to-end runner -> scorer -> SQLite tests
│   └── test_security.py          # Secret scanning & static safety checks
├── notebooks/
│   └── AI_Evaluation_Pipeline.ipynb  # Standalone Google Colab evaluation notebook
├── reports/
│   └── .gitkeep                  # Optional exported evaluation reports
└── docs/
    └── DEPLOYMENT.md             # Detailed local, Colab & Streamlit Cloud deployment guide
```

---

## 4. Database Schema (SQLite — 7 Tables)

**Security Rule:** Zero API keys or auth headers are ever stored in SQLite.

```mermaid
erDiagram
    models ||--o{ ai_responses : produces
    datasets ||--o{ test_questions : contains
    datasets ||--o{ evaluation_runs : evaluated_in
    evaluation_runs ||--o{ ai_responses : records
    test_questions ||--o{ ai_responses : answered_by
    ai_responses ||--o| evaluation_scores : scored_by
    evaluation_runs ||--o{ error_logs : logs

    models {
        int id PK
        string provider
        string model_id
        string display_name
        int is_mock
        int is_free_tier
        string notes
        string created_at
    }
    datasets {
        int id PK
        string name
        string description
        string version
        int is_sample
        string content_hash
        string created_at
        string updated_at
    }
    test_questions {
        int id PK
        int dataset_id FK
        string question_id
        string category
        string prompt
        string expected_answer
        string evaluation_method
        string difficulty
        string keywords_json
        real numeric_tolerance
        string notes
    }
    evaluation_runs {
        int id PK
        string run_name
        int dataset_id FK
        string dataset_hash
        string status
        int is_mock
        string eval_version
        string config_json
        string weights_json
        string model_ids_json
        int total_tasks
        int completed_tasks
        int failed_tasks
        string started_at
        string finished_at
    }
    ai_responses {
        int id PK
        int run_id FK
        int model_id FK
        int question_pk FK
        string question_id
        string response_text
        string status
        real latency_ms
        int input_tokens
        int output_tokens
        int total_tokens
        int retry_count
        int is_mock
        string error_type
        string created_at
    }
    evaluation_scores {
        int id PK
        int response_id FK
        string method_used
        real primary_score
        real exact_match_score
        real numeric_score
        real keyword_score
        real similarity_rapidfuzz
        real similarity_tfidf
        real precision_score
        real recall_score
        real f1_score
        real composite_score
        int is_heuristic
        real manual_score
        string manual_label
        string manual_notes
        string evaluated_at
    }
    error_logs {
        int id PK
        int run_id FK
        string provider
        string model_id
        string question_id
        string error_type
        string message_redacted
        string created_at
    }
```

*Constraints & Indexes:*
- `UNIQUE(provider, model_id)` on `models`
- `UNIQUE(dataset_id, question_id)` on `test_questions`
- `UNIQUE(run_id, model_id, question_pk)` on `ai_responses` (enables safe resume without duplicate queries)
- Foreign keys enabled via `PRAGMA foreign_keys = ON;` with `ON DELETE CASCADE` for clean run/dataset deletion.
- WAL journal mode (`PRAGMA journal_mode = WAL;`) for reliable local writes.

---

## 5. Evaluation Scoring Architecture

Every score is normalized to `[0.0, 1.0]` internally and displayed as `0–100%` in the UI:

| Method | Best For | Algorithm | Heuristic? |
|---|---|---|---|
| `exact_match` | General knowledge, short factual outputs, strict formatting | Case/whitespace/punctuation-normalized exact string equality | No |
| `numeric_tolerance` | Mathematics | Regex number extraction (handles commas, signs, decimals, fractions) with `|pred - exp| <= tol` | No |
| `keyword_match` | Instruction following, concept coverage | Fraction of required keywords/constraints matched (with negation/format rules where applicable) | Partial |
| `text_similarity` | Text summarization, short open-ended | RapidFuzz `token_set_ratio` + scikit-learn TF-IDF cosine similarity + token P/R/F1 | **Yes** |
| `manual_review` | Open-ended reasoning, nuanced instruction following | Pending until human reviewer assigns `0–100` score & label (`Pass` / `Partial` / `Fail`); optional heuristic preview clearly marked | Human-reviewed |

**Reproducibility Record (`evaluation_runs`):**
- `eval_version` (e.g., `"1.0.0"`)
- `dataset_hash` (SHA-256 of canonical question list)
- `config_json` (`temperature`, `max_tokens`, `system_prompt`, `timeout_seconds`, `delay_seconds`)
- `weights_json` (exact composite formula weights)

---

## 6. Security & Zero-Budget Controls

1. **Secret Resolution Order:**
   1. Process environment variables (`os.environ`)
   2. `.env` loaded via `python-dotenv` (git-ignored)
   3. `st.secrets` (for Streamlit Community Cloud)
   4. Transient session-only entry in API Settings page (kept in `st.session_state`, never written to disk or DB)
2. **Error Redaction:** Utility function strips patterns resembling API keys (`AIza...`, `sk-...`, `Bearer ...`, active `GEMINI_API_KEY` value) before inserting into `error_logs` or rendering tracebacks.
3. **Zero-Budget Guardrails:**
   - Curated free-tier catalog only; no paid endpoint imports.
   - Public demo mode (`PUBLIC_DEMO_MODE=true`) disables cloud keys unless explicitly unlocked in private deployments.
   - `timeout_seconds` default `30s`; `max_retries` default `2` (exponential backoff for transient errors only; `0` retries for auth errors and quota exhaustion).
   - Sequential execution with configurable delay (`0.5s` default, tunable up to `10s` for strict RPM limits).

---

## 7. Lightweight UI Design System

- **Palette:**
  - App Background: `#0B0F19` (deep slate navy)
  - Surface / Cards: `#111827` with `1px solid #1F2937` border
  - Primary Accent: `#3B82F6` (restrained engineering blue)
  - Secondary Accent: `#8B5CF6` (restrained violet/purple)
  - Text Primary / Muted: `#F3F4F6` / `#9CA3AF`
  - Semantic: Success `#10B981`, Warning `#F59E0B`, Error `#EF4444`, Mock Badge `#A855F7`
- **Performance Discipline:** Minimal CSS, native Streamlit layout/metrics, Plotly WebGL-free standard SVGs/canvas with clean dark templates, pagination/filters for large histories, zero heavy animations.

