# Deployment & Backup Guide

## 1. Local Windows 11 Deployment (Recommended)

1. Install Python 3.11+ from https://www.python.org/downloads/windows/ (check **Add python.exe to PATH**).
2. Double-click `setup_windows.bat` (creates `.venv`, installs lightweight packages, creates `.env` from `.env.example`).
3. *(Optional)* Edit `.env` to add your free-tier `GEMINI_API_KEY` from Google AI Studio (https://aistudio.google.com/apikey).
   - Never enable billing or commit `.env` to Git.
   - Prompts sent on the Gemini free tier may be used by Google to improve products.
4. Double-click `run_windows.bat` (or run `.venv\Scripts\python.exe -m streamlit run app.py`).
5. Dashboard opens at `http://localhost:8501`.

---

## 2. Streamlit Community Cloud Deployment (Public Demo)

> **Important Security & Persistence Notice:**
> - **Never** expose shared personal API keys in a public repository or public Streamlit Cloud app.
> - Set `PUBLIC_DEMO_MODE = "true"` in Streamlit Secrets so the public demo defaults safely to clearly labelled **Mock Mode** (visitors can optionally enter their own temporary Gemini session key).
> - Free Streamlit Community Cloud instances **sleep after inactivity**.
> - Local **SQLite files (`database/evaluations.db`) are ephemeral** on Community Cloud and may reset when the container restarts or redeploys.
> - Always use **Evaluation History → Download Full Backup (JSON)** (and CSV exports) to save evaluation results permanently.

### Steps (Do NOT deploy until you have reviewed everything locally)
1. Push your verified repository to GitHub (**verify `.env`, `*.db`, and `secrets.toml` are NOT tracked** using `git status`).
2. Visit https://share.streamlit.io/ and sign in with GitHub.
3. Click **New app**, pick your repository, branch `main`, and main file path `app.py`.
4. Open **Advanced settings → Secrets** and paste the contents of `.streamlit/secrets.toml.example`:
   ```toml
   PUBLIC_DEMO_MODE = "true"
   ```
5. Deploy and verify the public demo banner appears.

---

## 3. Google Colab Workflow (Gemini Free Tier)

1. Open `notebooks/AI_Evaluation_Pipeline.ipynb` in Google Colab.
2. Add your free `GEMINI_API_KEY` in Colab's **Secrets** sidebar (or run in clearly labelled Mock mode).
3. Execute cells 1–7 to evaluate and download `colab_eval_results.json`.
4. Import `colab_eval_results.json` via **Evaluation History → Import Evaluation Run JSON** in the local dashboard.

---

## 4. Backing Up & Restoring Data

- **Full backup:** **Evaluation History → Download Full Backup (JSON)** exports all runs, scores, metadata, and redacted errors.
- **Single-run export:** Export CSV or JSON from **Model Comparison** or **Evaluation History**.
- **Local DB copy:** Copy `database/evaluations.db` while the app is stopped.
