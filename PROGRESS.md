# AI Evaluation Pipeline — Progress Tracker

**Project:** `ai-evaluation-pipeline`  
**Last Updated:** 2026-12-28  
**Allowed Statuses:** `Pending` | `In Progress` | `Completed` | `Blocked` | `Failed Testing`

---

## Phase Summary

| Phase | Name | Status | Started | Completed | Notes |
|---|---|---|---|---|---|
| **00** | Planning and Architecture | Completed | 2026-12-27 | 2026-12-27 | Planning docs created and updated through `v2.0.0` |
| **01** | Project Setup | Completed (Manual Browser Check Pending) | 2026-12-27 | 2026-12-27 | `.venv` (`Python 3.14.3`), `python-docx` added, `.env.example` sanitized, Windows `.bat` scripts verified |
| **02** | AI Model Integration | In Progress (Ollama Live Ready / Gemini Key Pending) | 2026-12-27 | — | **v2.0.0:** Active UI providers are **Cloud Models — Gemini (Free Tier)** + **Local Models — Ollama (dynamically detected via `GET /api/tags` & `/api/ps`, zero hardcoded models)**. Discovered **`qwen2.5-coder:3b`** (`1.93 GB`) on `http://127.0.0.1:11434`. Mock retained strictly for internal pytest fixtures. Gemini live tests await `GEMINI_API_KEY` in `.env`. |
| **03** | Dataset Management | Completed | 2026-12-27 | 2026-12-28 | Preserved 36-question benchmark (6×6 balanced). Added **safe local DOCX import** (question tables, Q/A lines, question-only, reference documents, macro/encryption/zip-bomb guards), CSV/JSON aliases, editable preview, and direct `Use this dataset` handoff. |
| **04** | Evaluation Engine | Completed (v3.0.0 Independent Verification) | 2026-12-27 | 2026-12-28 | Added `evaluation/verifier.py` + enhanced AST `evaluation/arithmetic.py` (arithmetic, percentages, fractions). **Expected Answer is now optional.** Added safe Python static AST checks, document passage evidence, optional anonymized AI-as-a-Judge, multi-model agreement vs factual correctness, and 10 canonical verification statuses. |
| **05** | Database Integration | Completed | 2026-12-27 | 2026-12-28 | Safe additive migrations (`last_heartbeat`, `archived`, `verification_status`, `verified_answer`, `evidence_json`, `judge_json`, `explanation`, `review_updated_at`, `revision_count`), `recover_interrupted_runs()`, `rescore_response()`, `include_mock=False` default analytics. Backup saved: `reports/evaluations_pre_upgrade_20261228.db`. |
| **06** | Product, UX & UI Upgrade (NOIRÉ Responsive) | In Progress (Awaiting Manual Browser Visual Check) | 2026-12-27 | — | **NOIRÉ Template Adaptation:** Exact tokens extracted from `noirei.framer.website` (`#0D0C0A` Obsidian Dark default, `#F2EDE4` Parchment Light, `#B9966A` Antique Brass, `#6E8B6A` Sage, `#A65A4E` Terracotta, `Boska` / `Satoshi`). Zero burgundy leftovers. Fluid responsive CSS breakpoints (`>=1200px`, `810–1199.98px`, `<=809.98px`, `<=380px`), `44px+` touch targets, `autosize=True` Plotly charts, adjustable font size (`14`/`17`/`20`/`23px`). **`126/126` tests passing** (`125` + `6/6` re-run after label assertion fix). Real Chrome 15-viewport visual check **BLOCKED** (`DevToolsActivePort` missing). |
| **07** | Google Colab Integration | Paused | 2026-12-27 | — | Paused during Phase 06 upgrade; Phase 08 & 09 not started. |
| **08** | Testing, Security & Optimization | Not Started (Paused per User) | — | — | Will resume only after Phase 06 visual approval. |
| **09** | GitHub & Deployment | Not Started (Paused per User) | — | — | **No commit, push, or deploy performed.** |

---

## Phase 02 Simplification & Verification Log (2026-12-27)
- **Removed:** `providers/groq_provider.py`, `providers/ollama_provider.py`, `groq-1.7.0` package, `GROQ_API_KEY`, `OLLAMA_BASE_URL`, `get_ollama_base_url()`, `gsk_` pattern, Groq/Ollama UI cards/probes, and Groq/Ollama sections in Colab notebook & docs.
- **Kept:** Google Gemini API (`google-genai 3.12.0`, free-tier models with dynamic discovery & paid-only filtering) + offline Mock provider (`[MOCK]`).
- **Kept shared dependencies verified required by `google-genai`:** `distro`, `sniffio`, `httpx`, `httpcore`.
- **SQLite Safe Migration (`cleanup_removed_providers()`):** Executed on `database/evaluations.db` (`deleted_unused=0`, `preserved_referenced=0`, `runs_before=0`, `runs_after=0`). Also verified via unit test with populated legacy data that referenced models & historical evaluation rows are preserved.
- **Automated Tests:** `47 passed in 6.13s` (mock/offline/unit/integration/security).
- **Dashboard Verification:** All `10/10` pages passed `AppTest` with zero exceptions, zero deprecation warnings, and zero Groq/Ollama text.
- **Paused:** Live Gemini API connection, dynamic live model discovery, and multi-model response/latency/token tests **NOT RUN** because `GEMINI_API_KEY` is blank in `.env`.
- **No Phase 03 work started.**
