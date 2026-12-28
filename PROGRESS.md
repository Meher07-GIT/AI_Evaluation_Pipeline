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
| **06** | Product, UX & UI Upgrade (NOIRÉ + 3-Font Responsive) | Completed (Emulation Verified / Awaiting User Approval) | 2026-12-27 | 2026-12-28 | **Branch `feat/noire-responsive-ui` (baseline `main` at `e795be6`).** Exact NOIRÉ palette preserved. Locally bundled 6 SIL OFL `.woff2` fonts (`Source Serif 4 Bold Italic`, `IBM Plex Mono`, `Inter` / `Inter Italic`, with **Inter Bold `700` `22px`/`20px`** for AI model names). All 11 Playwright-emulated viewports (`320×568`–`2560×1440`) passed `ovf=False`, `clip=False`, `mainL=0` (`<=768px`), `console_errors=0`. **`126/126` pytest passed.** Physical mobile devices not tested. Not pushed/merged/deployed. |
| **07** | Google Colab Integration | Paused | 2026-12-27 | — | Paused during Phase 06 upgrade; Phase 08 & 09 not started. |
| **08** | Final Verification, Security Hardening & Performance | Completed (Awaiting User Approval for Phase 09) | 2026-12-28 | 2026-12-28 | **Hardened & verified:** CSV formula injection neutralization, 5 MB/500-row CSV/JSON caps, `PUBLIC_DEMO_MODE` cloud guards (disables Ollama probing/override, DB restore, run deletion, global logs; caps prompt/batch), XSS `html.escape()`, caught & fixed `results.py:471` infinite rerun bug. **`130/130` pytest passed**, `pip check` clean, `0` real keys in source/Git history, SQLite `104 KB` (`integrity_ok=True`). See `FINAL_TEST_REPORT.md`, `SECURITY_AUDIT.md`, `DEPLOYMENT_READINESS.md`. |
| **09** | GitHub & Production Deployment | Paused at Approval Checkpoint | — | — | **Local Git only (`main` @ `2596cc6`).** Post-deployment UI/functional audit fixes verified locally; **NOT pushed or redeployed** (awaiting user approval). |
| **10** | Post-Deployment Audit Fixes (Obsidian Dark + Auto-Save Results/Compare) | Completed Locally (Awaiting Approval to Push) | 2026-12-28 | 2026-12-28 | Removed NOIRÉ branding (`AI Evaluation Pipeline`), locked permanent **Obsidian Dark** theme (`color-scheme: dark !important;`), redesigned compact **Inter** sidebar nav with Material icons, **fixed Results/Compare empty bug** (Quick & Document evaluations now auto-save once with `View Results` button + cache invalidation), added **Side-by-side answers** to `Compare`, cleaned `Settings` (removed Appearance, empty password input, hidden Ollama in cloud mode), fixed `Verified Accuracy Comparison` 100% label right-margin clipping, removed 2 stale `"API Settings"` strings. **`134` pytest tests green.** Verified live Run #1 (`gemini-3.5-flash-lite` + `gemma3:1b`) & Playwright screenshots across 6 pages & 6 viewports (`0` console/page/network errors, `0` overflow). Note: `https://albot-3y6n.onrender.com/` returned HTTP `404` when probed. |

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
