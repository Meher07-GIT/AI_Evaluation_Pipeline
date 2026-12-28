# Deployment Readiness Report — Phase 08 / Phase 09 Checkpoint

**Date:** 2026-12-28  
**Branch Ready for Review:** `feat/noire-responsive-ui` *(baseline `main` @ `e795be6`)*  
**Target Platform:** Streamlit Community Cloud (zero-budget Python/Streamlit architecture; no Docker, React, Node.js, or FastAPI)

---

## 1. Release Decision

| Deployment Mode | Decision | Rationale |
|---|---|---|
| **Local single-user install (Windows 11 + Ollama / Gemini)** | **GO** | `130/130` tests pass, `pip check` clean, SQLite integrity `OK`, responsive NOIRÉ + custom typography verified in Chromium. |
| **Restricted-access / BYO-key cloud demo (`PUBLIC_DEMO_MODE = "true"`)** | **GO WITH CONDITIONS** | Owner keys are never shared; Ollama probing/SSRF, DB restore, run deletion, and global error logs are disabled; prompt/batch/upload limits enforced. Conditions: confirm no real keys in repo, enable Streamlit Cloud viewer restriction if desired, and document ephemeral SQLite resets. |
| **Unrestricted public multi-user shared-key deployment** | **NO-GO** | Shared SQLite lacks per-user authentication/tenant isolation; owner API keys must never be exposed anonymously. |

---

## 2. Cloud Deployment Configuration Checklist

- **Entry point:** `app.py`
- **Dependencies:** `requirements.txt` (verified clean; **no** Playwright/Chromium/dev tools)
- **Streamlit config:** `.streamlit/config.toml` (`base = "dark"`, NOIRÉ Obsidian + Antique Brass defaults, `gatherUsageStats = false`, `enableXsrfProtection = true`)
- **Required Cloud Secrets (paste into Streamlit Cloud → App Settings → Secrets; NEVER commit):**
  ```toml
  PUBLIC_DEMO_MODE = "true"
  # Optional only for private authenticated deployments:
  # GEMINI_API_KEY = "your-free-tier-gemini-key"
  ```
- **Ollama behavior in cloud:** Gracefully disabled when `PUBLIC_DEMO_MODE = "true"` (never attempts to connect to `127.0.0.1:11434` or expose your laptop).
- **Storage caveat:** SQLite on Streamlit Community Cloud is ephemeral across container restarts; advise users to download CSV/JSON exports after runs.

---

## 3. Approval Checkpoint (No External Actions Taken Yet)

Awaiting explicit user approval before:
1. Merging `feat/noire-responsive-ui` into `main`.
2. Creating / pushing to a GitHub repository (`ai-evaluation-pipeline`) and choosing visibility (Private vs Public).
3. Publishing to Streamlit Community Cloud and configuring Secrets.
4. Running any live Gemini/Groq API test after adding keys to `.env` (or rotating any previously exposed key).
