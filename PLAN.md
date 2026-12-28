# AI Evaluation Pipeline — Project Plan

**Repository:** `ai-evaluation-pipeline`  
**Version:** `2.0.0` (Evaluator `3.0.0` — see `UPGRADE_PLAN.md` & `VERIFICATION_ENGINE.md`)  
**Date:** 2026-12-28  
**Target Platform:** Windows 11 (8 GB RAM, RTX 3050 GPU optional; cloud APIs require no GPU)  
**Budget Policy:** Strictly Zero-Budget (free & open-source tools + free-tier Gemini + dynamic local Ollama)

---

## 1. Problem Statement

Developers, students, and hobbyists experimenting with LLMs need a trustworthy, repeatable way to compare multiple AI models on the same prompts using measurable metrics—without paying for enterprise evaluation SaaS platforms, running heavy GPU frameworks locally, or trusting subjective impressions. Existing tools are often bloated (Docker, Kubernetes, LangChain, PyTorch), tied to paid API tiers, or conflate heuristic similarity scores with factual correctness.

## 2. Project Objectives

1. Provide a lightweight, modular **AI Evaluation Pipeline** runnable on an 8 GB RAM Windows 11 laptop with one startup command.
2. Support **Google Gemini free-tier models** as the primary and only live AI provider, plus a clearly labelled **Mock provider** for zero-key development, automated testing, and public demos. *(Architecture simplified in Phase 02: Groq and Ollama integrations removed.)*
3. Enforce a **strict zero-budget and free-quota policy**: no billing, no automatic switching to paid services, graceful halt and state preservation on quota exhaustion.
4. Provide a **curated, validated dataset manager** with 30+ original questions across 6 categories, CSV/JSON upload/export, and inline CRUD editing.
5. Implement a **task-appropriate, reproducible evaluation engine** combining exact match, numeric tolerance, keyword matching, lightweight text similarity (RapidFuzz & scikit-learn TF-IDF cosine), precision/recall/F1, latency, reliability metrics, token usage tracking, and manual review for open-ended answers—with honest labelling of heuristic scores.
6. Persist evaluation runs, responses, scores, and error logs locally in **SQLite** (never storing API keys).
7. Deliver a clean, dark-themed, responsive **10-page Streamlit dashboard** with Plotly visualizations, search/filtering, and CSV/JSON exports.
8. Include a standalone **Google Colab notebook** that exports results compatible with the main Streamlit app.
9. Verify quality through automated **Pytest suites**, security/secret checks, error-path testing, and honest resource measurement recorded in `TEST_REPORT.md`.
10. Prepare **GitHub-ready documentation** and **Streamlit Community Cloud deployment config** defaulting safely to Mock mode.

---

## 3. Technology Stack

| Layer | Technology | Rationale |
|---|---|---|
| Language | Python 3.11 | Broad library compatibility, fast startup, low memory footprint |
| UI Framework | Streamlit | Rapid, responsive Python web dashboard; free Community Cloud hosting |
| Cloud AI Provider | Gemini API (`google-genai`) | Official SDK supporting free-tier developer models (with dynamic model discovery) |
| Offline Testing / Demo | Mock Provider (built-in) | Deterministic offline testing/demos clearly labelled `[MOCK]` |
| Cloud Notebook | Google Colab | Free remote experimentation independent of local server |
| Data Processing | Pandas | Clean tabular handling for datasets, metrics, and exports |
| Text Similarity | RapidFuzz, Scikit-learn (`TfidfVectorizer` + cosine similarity) | Lightweight, CPU-friendly C++/NumPy matching—no PyTorch/Transformers |
| Visualization | Plotly | Interactive bar/line charts that run smoothly in Streamlit |
| Database | SQLite (`sqlite3`, stdlib) | Zero-service, file-based, portable local persistence |
| Configuration | Python-dotenv, `.env` / Streamlit secrets | Secure secret handling without hardcoded keys |
| Testing | Pytest | Simple, expressive unit/integration/edge-case test runner |
| Version Control & Hosting | Git, GitHub, Streamlit Community Cloud | Free source control and public demo hosting |

**Explicitly Excluded (v1):** Groq, Ollama, Docker, Kubernetes, LangChain, React, Node.js, PyTorch, TensorFlow, heavy embedding models, and auto-downloaded large models.

---

## 4. Phase-Wise Timeline & Workflow

Every phase follows the mandatory lifecycle:

`PLAN → IMPLEMENT → RUN → TEST → FIX → VERIFY → DOCUMENT`

| Phase | Name | Key Deliverables | Estimated Effort | Exit Gate / Acceptance Criteria |
|---|---|---|---|---|
| **00** | Planning and Architecture | `PLAN.md`, `PROGRESS.md`, `REQUIREMENTS.md`, `ARCHITECTURE.md` | Session 1 | All 4 docs complete, internally consistent, free-tier APIs verified against official docs |
| **01** | Project Setup | Directory layout, `app.py`, `config.py`, `requirements.txt`, `.env.example`, `.gitignore`, `README.md` stub, `setup_windows.bat`, `run_windows.bat`, venv | Session 1 | Clean venv created (or documented), minimal deps installed, starter Streamlit app boots |
| **02** | AI Model Integration | `providers/` (`base.py`, `gemini_provider.py`, `mock_provider.py`, `factory.py`) | Session 1–2 | Unified interface, dynamic Gemini model discovery, connection test, timeout, auth/rate-limit/quota errors, limited retry, sequential execution, unit tests pass |
| **03** | Dataset Management | `datasets/sample_questions.json`, `datasets/sample_questions.csv`, `datasets/manager.py` | Session 2 | 36 original questions across 6 categories, CSV/JSON upload/validation/export, add/edit/delete, malformed input rejection tested |
| **04** | Evaluation Engine | `evaluation/` (`metrics.py`, `scorer.py`, `runner.py`) | Session 2 | Exact match, numeric tolerance, keyword, RapidFuzz + TF-IDF similarity, P/R/F1, latency/success rates, configurable weights, manual review support, heuristic labels, reproducibility metadata |
| **05** | Database Integration | `database/` (`schema.py`, `repository.py`) | Session 2–3 | All 7 SQLite tables, full CRUD, historical comparison, delete, export/import, zero API key storage, DB error handling tested |
| **06** | Professional Frontend | `app.py` + `ui/` (10 dashboard pages, dark theme) | Session 3 | Completed (superseded by Phase 06.1 warm light 5-section redesign) |
| **06.1** | Frontend & UX Redesign | `assets/logo.svg`, `.streamlit/config.toml`, `ui/theme.py`, `ui/charts.py`, 5 screens (`Home`, `Test AI`, `Benchmark`, `Results`, `Settings`) | Session 4 | Warm light `#F7F5EF`/`#FFFFFF`/`#59643D` design system, plain-English UX, zero blue/cyan/purple, verified end-to-end journey (`57/57` tests) |
| **07** | Google Colab Integration | `notebooks/AI_Evaluation_Pipeline.ipynb` | Session 3–4 | 8 executable sections using Colab Secrets, independent of local server, compatible CSV/JSON export/import |
| **08** | Testing, Security & Optimization | `tests/` suite, secret/dependency scan, RAM measurement, `TEST_REPORT.md` | Session 4 | Unit/integration/black-box/white-box/error-path tests run; mock vs live tests clearly separated; optimizations verified |
| **09** | GitHub & Deployment | Polished `README.md`, `LICENSE`, `.streamlit/config.toml`, `.streamlit/secrets.toml.example`, deployment guide, screenshots checklist | Session 4 | Ready for user review; NO push/publish/deploy without explicit user approval |

---

## 5. Dependencies & External Factors

### Technical Dependencies
- Python 3.11+ installed on Windows 11 (accessible via `python` or `py -3.11`).
- Lightweight Python packages (pinned/bounded in `requirements.txt`):
  - `streamlit`
  - `google-genai`
  - `pandas`
  - `rapidfuzz`
  - `scikit-learn`
  - `plotly`
  - `python-dotenv`
  - `pytest`
  - `psutil` *(lightweight; optional for real memory measurement in Phase 08)*

### External Free-Tier Dependencies (Optional for Development)
- **Google AI Studio API Key (`GEMINI_API_KEY`)**: Free tier; RPM/TPM/RPD enforced per project. Note: free-tier prompts may be used by Google to improve models—do not submit sensitive/confidential data.

### Known Free-Tier Verified Model Reference (as of Dec 2026)
- **Gemini (via `google-genai`)**: `gemini-flash-latest`, `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-4-hydrogen`. Flagship paid-only tiers (e.g., Neon, Carbon, Argon, Pro previews) and deprecated `2.5` defaults are excluded; users can discover supported models dynamically via `client.models.list()` and verify with the built-in Test button.
- **Mock**: `mock-balanced-v1`, `mock-fast-v1`, `mock-strict-v1` (deterministic offline models for testing and demos).

---

## 6. Risks, Limitations & Mitigations

| Risk / Limitation | Impact | Probability | Mitigation |
|---|---|---|---|
| Free-tier quota exhausted (`429` / quota error) | Evaluation halts mid-run | High | Sequential requests, configurable delay, immediate provider halt, save every completed result immediately to SQLite, allow resume later |
| Free-tier model IDs renamed or deprecated | API `404` / model unavailable | High | Dynamic Gemini model discovery (`client.models.list()`), editable model selection, explicit Test button before runs |
| Free-tier data privacy (Gemini free tier may log data for improvement) | Sensitive prompt exposure | Medium | Prominent privacy notice on API Settings page and README; advise users not to evaluate secrets/PII |
| Missing Python 3.11 / sandboxed launcher on user machine | Phase 01 venv setup blocked | Medium | Detect Python cleanly; document exact official python.org install steps in `setup_windows.bat` and `README.md` |
| Heuristic text similarity mistaken for factual accuracy | Misleading model rankings | High | Explicit UI badges/disclaimers ("Heuristic Metric — Not a measure of factual truth or intelligence"), task-appropriate methods, manual review workflow |
| SQLite ephemerality on Streamlit Community Cloud | History lost on container restart | High | Clear UI/README warning, one-click JSON/CSV backup & import, Mock-only default for public deployments |
| Mock data mistaken for real model benchmarks | Credibility loss | High | Persistent banner, `[MOCK]` tag in model names/tables/charts/exports, `is_mock` boolean column in DB |

---

## 7. Deployment Strategy

- **Local Windows 11 (Primary):** Single-command startup via `run_windows.bat` (or `streamlit run app.py` inside `.venv`). Local SQLite file stored in `database/evaluations.db` (git-ignored).
- **Google Colab (Secondary):** Standalone notebook `notebooks/AI_Evaluation_Pipeline.ipynb` using Colab Secrets (`GEMINI_API_KEY`). Exports CSV/JSON compatible with the Streamlit app's import/history workflow.
- **Streamlit Community Cloud (Public Demo):**
  - Default mode locked to **Mock Mode** via `config.py` / environment flag (`PUBLIC_DEMO_MODE=true`) so shared API keys are never exposed and public visitors cannot exhaust personal quotas.
  - `.streamlit/config.toml` applies the dark theme automatically.
  - Users can clone locally or supply their own keys in private deployments via Streamlit Secrets.
  - Clear documentation that cloud instances sleep when idle and local SQLite files are non-persistent across restarts.

---

## 8. Final Acceptance Criteria

- [ ] Runs locally on Windows 11 (8 GB RAM) with one startup command.
- [ ] Zero paid API services, zero billing, zero automatic paid fallback.
- [ ] Supports Google Gemini free-tier models (with dynamic discovery & multi-model comparison) and clearly labelled Mock provider.
- [ ] Dataset manager ships with ≥30 original questions across 6 categories and supports CSV/JSON upload, validation, preview, add, edit, delete, and download.
- [ ] Evaluation engine computes exact match, numeric tolerance, keyword match, RapidFuzz & TF-IDF cosine similarity, P/R/F1, latency, success/failure rates, token usage, configurable weights, manual review, and reproducibility metadata.
- [ ] SQLite persists all 7 required tables without storing API keys.
- [ ] 10-page Streamlit dark-theme dashboard uses real data, zero fake statistics, zero dead buttons.
- [ ] Standalone Google Colab notebook exports CSV/JSON importable into the main app.
- [ ] Automated tests pass and `TEST_REPORT.md` accurately separates mock vs. live results.
- [ ] GitHub documentation and Streamlit Cloud deployment config complete; no unapproved push/deploy.

