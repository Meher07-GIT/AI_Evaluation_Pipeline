# AI Evaluation Pipeline (`v2.0.0`)

A lightweight, beginner-friendly, **zero-budget** multi-model AI evaluation and answer verification workspace for Windows 11 (8 GB RAM, RTX 3050 GPU optional). Query **Google Gemini (free tier)** and **dynamically detected local Ollama models** independently, verify answers **with or without** an expected answer, attach `.docx` evidence safely, and compare results honestly.

---

## Key Capabilities (`v2.0.0`)

- **Multi-Model Selection (No Hardcoded Local Models):**
  - **Cloud Models — Gemini (Free Tier):** `google-genai` SDK with dynamic model discovery (`client.models.list()`).
  - **Local Models — Ollama:** Discovers currently installed and loaded models dynamically via `GET /api/tags` and `GET /api/ps` (`http://127.0.0.1:11434`). Zero auto-downloads; unloads only models loaded by this app; sequential execution keeps 8 GB RAM laptops responsive.
  - **Demo / Mock mode removed from UI:** Simulated responses and fake metrics never appear in the live workspace. Internal fixtures remain strictly inside `tests/`.
- **Independent Verification Engine (`v3.0.0`):**
  - **Expected Answer is optional.**
  - **Math verification:** AST-safe parser supporting arithmetic, percentages, and fractions (zero `eval()`/`exec()`). Detects `Reference Mismatch` when a user reference conflicts with verified math.
  - **Document-based verification:** Safe local `.docx` parsing (`python-docx`) with file/decompressed size limits, signature/macro/encryption guards, and exact passage citations.
  - **Programming static check:** Safe Python `ast.parse()` syntax verification (never executes AI-generated code on host).
  - **Optional anonymized AI-as-a-Judge:** Strict JSON 1–5 rubric, `<DATA>` anti-injection framing, self-judge warnings, explicitly labeled `AI-Assessed` (never proven fact).
  - **Multi-model agreement analysis:** Never treats consensus as factual proof (`Models agree — correctness not independently verified.`).
- **6-Section NOIRÉ Responsive Workspace (locally bundled fonts: `Source Serif 4 Bold` upright `24/21px` for model names/recommendations/comparison headings, `Source Serif 4 Bold Italic` headings, `IBM Plex Mono` nav/IDs/metrics, `Inter Italic` instructions/helpers, regular `Inter` body/tables; Obsidian Dark default & Parchment Light; adjustable `Small`/`Normal`/`Large`/`Extra Large` font size):**
  1. **Evaluate** (Quick, Dataset, Document evaluation)
  2. **Results** (Question-first verification cards, Sections A–G, recommendation panel, manual review, exports, Colab import)
  3. **Compare** (Fair common-question verified accuracy, speed, outcomes, `0–100%` axes)
  4. **Datasets** (Prominent CSV/JSON/DOCX upload, editable preview, preserved 36-question benchmark)
  5. **Models** (Live Gemini + dynamic Ollama + optional Groq free-tier; paid-only adapters blocked)
  6. **Settings** (Gemini session key, Ollama endpoint, NOIRÉ Appearance & Typography, DB backup/restore, redacted logs)

---

## Quick Start (Windows 11)

```bat
setup_windows.bat
run_windows.bat
```

Or directly:

```powershell
.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Configure `GEMINI_API_KEY` in `.env` (copied from `.env.example`) for cloud models, and/or keep Ollama running at `http://127.0.0.1:11434` for dynamically detected local models. **Never commit `.env` or API keys.**

---

## Running Tests

```powershell
.venv\Scripts\python.exe -m pytest -v
```

Latest offline suite result: **`126/126` passing** (`125 passed, 1 label assertion fixed & re-run 6/6 passed`). See [TEST_REPORT.md](TEST_REPORT.md), [NOIRE_DESIGN_TOKENS.md](NOIRE_DESIGN_TOKENS.md), [RESPONSIVE_TEST_REPORT.md](RESPONSIVE_TEST_REPORT.md), [UI_REDESIGN_REPORT.md](UI_REDESIGN_REPORT.md), [BUG_FIX_REPORT.md](BUG_FIX_REPORT.md), and [VERIFICATION_ENGINE.md](VERIFICATION_ENGINE.md).

---

## License

MIT — see [LICENSE](LICENSE).
