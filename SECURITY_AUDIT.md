# Security Audit Report — Phase 08.1 Hardening

**Date:** 2026-12-28  
**Branch:** `feat/noire-responsive-ui`  
**Scope:** Full static review, Git history secret scan, upload/export hardening, XSS/SQLi/SSRF checks, public cloud mode restrictions, and dependency check (`pip check`).

---

## 1. Summary Matrix

| Area | Check / Finding | Result | Action Taken |
|---|---|---|---|
| **API Credentials & Git History** | Source + `git log -p --all` regex scan for `AIza...`, `AQ.Ab8RN6...`, `gsk_...`, `sk-...`, `sk-ant-...` | **PASS** (0 real secrets; 3 fake test fixtures only) | Verified `.env`, `.streamlit/secrets.toml`, `*.db`, `.venv/`, `.venv-playwright/`, and `reports/*` are excluded in `.gitignore`. Earlier leaked `.env.example` key was already sanitized before Git init. |
| **SQLite Schema & SQL Injection** | Schema review + parameterized query scan | **PASS** (0 `api_key` columns; user values bound with `?`) | Static table names only in `integrity_check` / `count` queries. |
| **Arbitrary Code Execution** | Scan for `eval(`, `exec(`, `subprocess`, `os.system`, `pickle`, `shell=True` | **PASS** (0 in production code) | Arithmetic uses AST allowlist (`evaluation/arithmetic.py`); Python check uses `ast.parse()` only. |
| **CSV Formula Injection** | Export audit across `datasets/manager.py`, `database/repository.py`, `ui/pages/settings_page.py` | **FIXED** | Added `sanitize_csv_cell()` / `sanitize_dataframe_for_csv()` (positional `iloc` for duplicate columns; neutralizes `=`, `@`, `\t`, `\r`, and non-numeric/non-bullet `+`/`-`). Covered by `test_csv_formula_injection_neutralized` + `test_csv_and_json_roundtrip_and_hash_parity`. |
| **Upload Limits & Guards** | CSV / JSON / DOCX size, decompression, row limits, macro/encryption | **FIXED** | Enforced `MAX_UPLOAD_FILE_BYTES` (5 MB) and `MAX_DATASET_ROWS` (500) on CSV & JSON alongside existing DOCX zip-bomb (20 MB), macro, and encryption guards. |
| **Public Cloud Mode (`PUBLIC_DEMO_MODE`)** | SSRF (`OLLAMA_BASE_URL`), shared DB restore/delete, global error logs, prompt/batch caps | **FIXED** | Disabled Ollama probing/override, DB restore, run deletion, and global error-log view/clear under `is_public_demo_mode()`. Enforced `MAX_PROMPT_CHARS = 8000` and `PUBLIC_MAX_BATCH_QUESTIONS = 10`. Verified by `test_public_cloud_mode_disables_ollama_and_admin_ops`. |
| **XSS / Unsafe HTML** | Audited all `unsafe_allow_html=True` sites | **FIXED** | Wrapped `current_url` (`settings_page.py`) and `conc_lines` (`results.py`) in `html.escape()`. |
| **Infinite Rerun Defect** | Caught during final pytest gate (`results.py:471`) | **FIXED** | Fixed unindented `st.rerun()` outside `if st.button("Delete run", ...):`. |
| **Dependencies** | `pip check`, `requirements.txt` review | **PASS** (`No broken requirements found.`) | Zero Playwright/Chromium/SDK bloat in production `requirements.txt`. *(Note: online CVE scanner `pip-audit` was not installed/run.)* |

---

## 2. Remaining Security Limitations (Honest Disclosure)

1. **Multi-user SQLite isolation:** On a shared cloud server, SQLite (`database/evaluations.db`) does **not** enforce per-user authentication or row-level tenant isolation. Deploy **only** with `PUBLIC_DEMO_MODE = "true"` and/or Streamlit Cloud access restrictions — **never** expose owner API keys or private evaluation histories to anonymous visitors.
2. **Ephemeral cloud filesystem:** SQLite files on Streamlit Community Cloud may reset across container restarts; users should export CSV/JSON backups regularly.
3. **Offline CVE scan:** `pip check` verified consistency, but a live CVE vulnerability scan (`pip-audit`) was not run during this pass.
4. **Key rotation reminder:** If the key previously found and removed from `.env.example` before Git init was ever active, rotate it in Google AI Studio.
