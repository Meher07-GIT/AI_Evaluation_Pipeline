# Performance Investigation & Optimization Report

**Date:** 2026-12-28  
**Live Render URL Probed:** `https://ai-evaluation-pipeline-u5ri.onrender.com/`  
**Local Workspace Branch:** `feat/noire-responsive-ui` *(no GitHub remote configured locally — see Section 4)*

---

## 1. Live Production Measurements (`https://ai-evaluation-pipeline-u5ri.onrender.com/`)

| Metric | Measured Value | Interpretation |
|---|---:|---|
| **Cold HTTP `/_stcore/health`** | **`19.94 s`** (`200 OK`, Cloudflare) | **Unavoidable Render Free tier spin-down:** Free web services sleep after inactivity; container boot + Streamlit startup takes ~20s before first response. |
| **Warm HTTP `/_stcore/health`** | **`1.04 s`** (`200 OK`, Cloudflare) | Healthy server response; base edge/network RTT. |
| **Cold Browser Load (`goto` → `h1`)** | **`22.54 s`** (`dom = 4.12 s`, WS = `45.1 KB`) | Includes Render cold wake-up + first WebSocket script run. |
| **Warm Browser Reload (`reload` → `h1`)** | **`3.93 s`** (`dom = 0.63 s`, `63` requests) | Exceeds `< 2–3 s` target due to 6 WOFF2 font files re-fetched/revalidated (~543 KB) + startup script execution / possible Ollama probe. |
| **`/app/static/fonts/SourceSerif4-Bold.woff2`** | **`404 Not Found`** | Confirms Render is serving an **older/different codebase** (`SourceSerif4.woff2` `152 KB`, `SourceSerif4-Italic.woff2` `160 KB`, `"Text size: 17px"`, `"Light | Dark"`), NOT `d:\AI EVALUATION PIPELINE` commit `8ef876d`. |

---

## 2. Local Before-and-After Optimization Results (`d:\AI EVALUATION PIPELINE`)

### Cold-Import Module Profile (Baseline Python `.venv`)
- `streamlit`: **`3,820.3 ms`** *(framework floor)*
- `ui.charts` (`plotly` + `pandas`): **`4,531.7 ms`** *(now lazy-loaded strictly when charts render in `results.py` & `compare.py`)*
- `sklearn`: **`2,222.3 ms`** *(lazy-loaded)*
- `ui.theme` (incl. eager `pandas`): **`2,084.2 ms`** *(now deferred inside DataFrame methods)*
- `google.genai`: **`1,737.6 ms`** *(lazy-loaded)*
- `python-docx`: **`482.7 ms`** *(now lazy-loaded inside `evaluate.py` Document mode & `datasets_page.py` DOCX upload — `datasets_page` import dropped **`439.9 ms` → `48.4 ms`**, **9.1× faster**)*
- Baseline `import app`: **`6,722.0 ms`** → After lazy pages/pandas/docx: **`6,628.4 ms`** *(Streamlit itself accounts for `3.8s`; biggest gains are on **rerun payload** & **page switching**!)*

### Rerun Payload & Page-Switching Improvements

| Optimization Applied | Before | After |
|---|---:|---:|
| `@font-face` CSS payload per rerun | **`1.38 MB`** (inline base64) | **`1,219 bytes`** (`static/fonts/` HTTP `200`, **99.91% reduction**) |
| Warm page switch — `Compare` | eager full import | **`469.1 ms`** |
| Warm page switch — `Settings` | probed Ollama every rerun | **`668.1 ms`** (cached in `session_state`) |
| Warm page switch — `Results` | eager full import | **`694.1 ms`** |
| Warm page switch — `Evaluate` | eager `docx_parser` + `pandas` | **`879.1 ms`** |
| Local Ollama check on Render (`RENDER=true`) | attempted `127.0.0.1:11434` (`2.5–3.0 s` timeout) if `PUBLIC_DEMO_MODE` unset | **Auto-skipped** via `is_cloud_environment()` |
| Cold / Warm browser load (local) | — | **`4.94 s` cold** / **`5.48 s` warm reload** |
| Regression suite (`pytest -v`) | `130 passed` | **`130 passed in 104.52s`** |

---

## 3. Changes Implemented Locally

- **`app.py`:** Lazy-imports **only the currently selected page** via `importlib.import_module()` wrapped in lightweight `st.spinner(...)`.
- **`ui/theme.py` + `.streamlit/config.toml` + `static/fonts/`:** Enabled `enableStaticServing = true`, copied the 7 licensed SIL OFL `.woff2` fonts + license texts to `static/fonts/`, switched `@font-face` to `/app/static/fonts/...` with base64 fallback, and added `list_datasets_cached` / `list_runs_cached` (`@st.cache_data(ttl=15)`).
- **`database/repository.py` & `datasets/manager.py`:** Deferred `import pandas as pd` inside DataFrame/CSV methods (`pd.isna` replaced with stdlib `math.isnan`).
- **`ui/pages/evaluate.py`:** Removed unused top-level `import pandas as pd`, lazy-imported `datasets.docx_parser` inside `_render_document_mode()`.
- **`ui/pages/settings_page.py`:** Cached `inspect_ollama_server()` in `st.session_state["ollama_status_cache"]`.
- **`config.py` + `evaluate.py` + `models_page.py` + `settings_page.py`:** Added `is_cloud_environment()` (`RENDER=true` / `RENDER_EXTERNAL_URL`) so cloud containers **never** probe unreachable localhost Ollama even if `PUBLIC_DEMO_MODE` isn't toggled manually.

---

## 4. Honest Blockers Preventing Live GitHub Push & Render Redeploy

1. **No GitHub remote is configured** in `d:\AI EVALUATION PIPELINE` (`git remote -v` is empty), and no `render.yaml` / `Procfile` exists locally.
2. **Code mismatch confirmed:** The live Render service (`https://ai-evaluation-pipeline-u5ri.onrender.com/`) is running a **different/older commit** than this workspace (`d:\AI EVALUATION PIPELINE`). Pushing these verified optimizations requires confirming the exact GitHub repository URL and granting push approval.
3. **Render Free cold-start limitation:** Zero-budget Render Free instances **always** spin down after inactivity; eliminating the ~15–20s cold wake-up is **not** possible purely in application code without a paid always-on plan (which we do not recommend under the zero-budget policy).
