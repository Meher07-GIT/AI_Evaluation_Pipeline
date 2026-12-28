"""Datasets page: CSV, JSON, and safe local DOCX upload (question dataset or reference document),
editable import preview, CRUD, and direct Use-This-Dataset handoff."""

from __future__ import annotations

import csv
import io
import json
from typing import Dict, List

import pandas as pd
import streamlit as st

from config import VALID_CATEGORIES, VALID_DIFFICULTIES, VALID_EVAL_METHODS
from datasets.manager import (
    COLUMN_ALIASES,
    DatasetValidationError,
    QuestionRecord,
    compute_dataset_hash,
    load_sample_questions,
    parse_csv_bytes,
    parse_json_bytes,
    records_to_csv_bytes,
    records_to_json_bytes,
)
from evaluation.explain import METHOD_PLAIN_LABELS
from providers.factory import create_provider
from ui.pages.evaluate import _discover_active_models
from ui.theme import get_repository, render_header

CANONICAL_TARGETS = [
    "",
    "prompt",
    "expected_answer",
    "question_id",
    "category",
    "difficulty",
    "evaluation_method",
    "accepted_answers",
    "keywords",
    "numeric_tolerance",
    "notes",
]


def _extract_raw_headers(raw_bytes: bytes, ext: str) -> List[str]:
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    if ext == "csv":
        reader = csv.reader(io.StringIO(text))
        return [h.strip() for h in next(reader, []) if h.strip()]
    data = json.loads(text)
    rows = data["questions"] if isinstance(data, dict) and isinstance(data.get("questions"), list) else data
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        return [str(k).strip() for k in rows[0].keys()]
    return []


def _go_evaluate(dataset_id: int, mode: str = "Dataset Evaluation") -> None:
    st.session_state["preselect_dataset_id"] = dataset_id
    st.session_state["pending_eval_mode"] = mode
    st.session_state["active_page"] = "Evaluate"
    st.rerun()


def render() -> None:
    repo = get_repository()
    render_header(
        "Datasets",
        "Upload CSV, JSON, or DOCX datasets, import reference documents safely on your machine, edit questions, and jump straight to evaluation.",
    )

    # Prominent Upload Dataset section
    st.markdown('<h2 class="sub-heading">Upload dataset or reference document</h2>', unsafe_allow_html=True)
    samples = load_sample_questions()
    t1, t2, _ = st.columns([1.4, 1.4, 2.4])
    t1.download_button("Download CSV template", data=records_to_csv_bytes(samples[:5]), file_name="dataset_template.csv", mime="text/csv", width="stretch")
    t2.download_button("Download JSON template", data=records_to_json_bytes(samples[:5]), file_name="dataset_template.json", mime="application/json", width="stretch")

    up_file = st.file_uploader(
        "Upload CSV, JSON, or DOCX (max 5 MB; parsed locally without Microsoft Word)",
        type=["csv", "json", "docx"],
        key="ds_top_uploader",
    )
    if up_file is not None:
        raw_bytes = up_file.getvalue()
        ext = up_file.name.lower().rsplit(".", 1)[-1]
        ds_name = st.text_input("Name", value=up_file.name.rsplit(".", 1)[0], key="ds_up_name")

        if ext == "docx":
            from datasets.docx_parser import (
                DocxSecurityError,
                ExtractedDocxQuestion,
                extract_questions_via_ai,
                parse_docx_as_document,
                parse_docx_as_questions,
            )

            import_mode = st.radio(
                "How should this DOCX file be imported?",
                options=["Import as question dataset", "Import as reference document"],
                horizontal=True,
                key="docx_import_mode",
            )
            try:
                if import_mode == "Import as reference document":
                    res = parse_docx_as_document(raw_bytes, up_file.name)
                    for w in res.warnings:
                        st.warning(w)
                    st.success(f"Extracted {len(res.passages)} reference passage(s) locally from '{res.filename}'.")
                    st.dataframe(
                        pd.DataFrame([{"Location": p.location, "Preview": p.text[:160]} for p in res.passages[:12]]),
                        width="stretch",
                        hide_index=True,
                    )
                    if st.button("Use this document in Evaluate", type="primary"):
                        st.session_state["doc_eval_passages"] = res.passages
                        st.session_state["doc_eval_name"] = res.filename
                        st.session_state["pending_eval_mode"] = "Document Evaluation"
                        st.session_state["active_page"] = "Evaluate"
                        st.rerun()
                else:
                    res = parse_docx_as_questions(raw_bytes, up_file.name)
                    for w in res.warnings:
                        st.warning(w)
                    drafts: List[ExtractedDocxQuestion] = list(res.questions)

                    # Optional explicit AI-assisted extraction ONLY on user confirmation
                    if not drafts and res.passages:
                        with st.expander("Optional: extract draft questions using an AI model", expanded=False):
                            catalog, _ = _discover_active_models()
                            if not catalog:
                                st.info("Configure Gemini or Ollama first to use optional AI question extraction.")
                            else:
                                pick_lbl = st.selectbox("Model for draft extraction", options=list(catalog.keys()), key="docx_ai_model")
                                consent = st.checkbox(
                                    "I approve sending up to 6,000 characters of this document to the selected model for draft extraction.",
                                    key="docx_ai_consent",
                                )
                                if st.button("Extract draft questions", disabled=not consent):
                                    m = catalog[pick_lbl]
                                    prov = create_provider(m["provider"], m["model_id"], session_overrides=st.session_state.session_overrides)
                                    ai_qs, err = extract_questions_via_ai(prov, res.passages)
                                    if err:
                                        st.error(err)
                                    else:
                                        st.session_state["docx_ai_drafts"] = ai_qs
                                        st.success(f"Extracted {len(ai_qs)} draft question(s). Review before saving.")
                                        st.rerun()
                        drafts = st.session_state.get("docx_ai_drafts") or []

                    if drafts:
                        with_ref = sum(1 for q in drafts if str(q.expected_answer or "").strip())
                        no_ref = len(drafts) - with_ref
                        mismatch_n = sum(1 for q in drafts if any("Reference Mismatch" in w for w in q.warnings))
                        st.info(
                            f"Import preview: **{len(drafts)} question(s)** — "
                            f"{with_ref} with reference answer, {no_ref} without reference (automatic verification), "
                            f"{mismatch_n} flagged math reference mismatch(es)."
                        )
                        preview_df = pd.DataFrame(
                            [
                                {
                                    "question_id": q.question_id,
                                    "prompt": q.prompt,
                                    "expected_answer": q.expected_answer,
                                    "category": q.category,
                                    "evaluation_method": q.evaluation_method,
                                    "source_location": q.source_location,
                                    "warnings": "; ".join(q.warnings),
                                }
                                for q in drafts
                            ]
                        )
                        st.caption("Edit extracted questions below before saving (ordinary prose is never invented into questions):")
                        edited_df = st.data_editor(preview_df, width="stretch", hide_index=True, num_rows="dynamic", key="docx_editor")
                        if st.button("Save DOCX dataset", type="primary"):
                            records = []
                            for idx, row in edited_df.iterrows():
                                pr = str(row.get("prompt") or "").strip()
                                if not pr:
                                    continue
                                records.append(
                                    QuestionRecord(
                                        question_id=str(row.get("question_id") or f"DOCX-{idx + 1:03d}").strip(),
                                        category=str(row.get("category") or "General knowledge").strip() if str(row.get("category") or "") in VALID_CATEGORIES else "General knowledge",
                                        prompt=pr,
                                        expected_answer=str(row.get("expected_answer") or "").strip(),
                                        evaluation_method=str(row.get("evaluation_method") or "manual_review").strip() if str(row.get("evaluation_method") or "") in VALID_EVAL_METHODS else "manual_review",
                                        difficulty="medium",
                                        notes=f"Source: {row.get('source_location') or up_file.name}",
                                    )
                                )
                            if not records:
                                st.error("No valid questions left to save.")
                            else:
                                new_id = repo.create_dataset(
                                    name=ds_name.strip() or up_file.name.rsplit(".", 1)[0],
                                    description=f"Imported from DOCX {up_file.name}",
                                    questions=records,
                                )
                                st.session_state["last_uploaded_dataset_id"] = new_id
                                st.session_state.pop("docx_ai_drafts", None)
                                st.success(f"Saved {len(records)} question(s) as dataset #{new_id}.")
                                st.rerun()
            except DocxSecurityError as exc:
                st.error(f"DOCX upload rejected: {exc}")
        else:
            custom_map: Dict[str, str] = {}
            try:
                headers = _extract_raw_headers(raw_bytes, ext)
                with st.expander("Column mapping (adjust only if headers differ)", expanded=False):
                    cols = st.columns(min(3, max(1, len(headers))))
                    for idx, h in enumerate(headers):
                        guess = COLUMN_ALIASES.get(h.lower().replace(" ", "_"), "")
                        g_idx = CANONICAL_TARGETS.index(guess) if guess in CANONICAL_TARGETS else 0
                        chosen = cols[idx % len(cols)].selectbox(
                            f"'{h}' maps to",
                            options=CANONICAL_TARGETS,
                            index=g_idx,
                            key=f"map_col_{up_file.name}_{idx}",
                        )
                        if chosen:
                            custom_map[h] = chosen
            except Exception as exc:
                st.error(f"Could not read file headers: {exc}")
                headers = []

            if headers:
                try:
                    parsed = (
                        parse_csv_bytes(raw_bytes, allow_aliases=True, custom_mapping=custom_map or None)
                        if ext == "csv"
                        else parse_json_bytes(raw_bytes, allow_aliases=True, custom_mapping=custom_map or None)
                    )
                    content_hash = compute_dataset_hash(parsed)
                    existing_hashes = {d["content_hash"]: d["name"] for d in repo.list_datasets()}
                    if content_hash in existing_hashes:
                        st.warning(f"This exact dataset already exists as '{existing_hashes[content_hash]}'.")
                    st.success(f"Validation passed: {len(parsed)} questions ready to import.")
                    st.dataframe(pd.DataFrame([r.to_flat_dict() for r in parsed[:8]]), width="stretch", hide_index=True)
                    if st.button("Save uploaded dataset", type="primary"):
                        new_id = repo.create_dataset(
                            name=ds_name.strip() or up_file.name.rsplit(".", 1)[0],
                            description=f"Uploaded from {up_file.name}",
                            questions=parsed,
                        )
                        st.session_state["last_uploaded_dataset_id"] = new_id
                        st.success(f"Saved dataset '{ds_name.strip() or up_file.name}' (ID #{new_id}).")
                        st.rerun()
                except DatasetValidationError as exc:
                    st.error("Upload rejected. Fix the listed issues and re-upload:")
                    for err in exc.errors:
                        st.write(f"- {err}")

    last_up = st.session_state.get("last_uploaded_dataset_id")
    if last_up and repo.get_dataset(last_up):
        meta = repo.get_dataset(last_up)
        if st.button(f"Use this dataset: {meta['name']}", type="primary", key="use_last_uploaded"):
            _go_evaluate(last_up)

    st.divider()
    st.markdown('<h2 class="sub-heading">Saved datasets</h2>', unsafe_allow_html=True)
    datasets = repo.list_datasets()
    ds_labels = {d["id"]: f"{d['name']} ({d['question_count']} questions)" for d in datasets}
    c_sel, c_use = st.columns([3, 1.4])
    ds_id = c_sel.selectbox("Select dataset", options=list(ds_labels.keys()), format_func=lambda k: ds_labels[k], key="ds_pick")
    if c_use.button("Use this dataset", width="stretch", key="use_selected_ds"):
        _go_evaluate(ds_id)

    qs = repo.get_dataset_questions(ds_id)
    if qs:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "ID": q["question_id"],
                        "Category": q["category"],
                        "Question": q["prompt"],
                        "Expected answer": q["expected_answer"],
                        "Method": METHOD_PLAIN_LABELS.get(q["evaluation_method"], q["evaluation_method"]),
                        "Difficulty": q["difficulty"],
                    }
                    for q in qs
                ]
            ),
            width="stretch",
            hide_index=True,
        )

    tab_add, tab_edit, tab_export = st.tabs(["Add question", "Edit / delete", "Export"])
    with tab_add:
        with st.form("ds_add_q"):
            a1, a2, a3 = st.columns(3)
            qid = a1.text_input("Question ID", placeholder="CUSTOM-01")
            cat = a2.selectbox("Category", VALID_CATEGORIES)
            diff = a3.selectbox("Difficulty", VALID_DIFFICULTIES, index=1)
            pr = st.text_area("Question", height=80)
            ex = st.text_input("Expected answer (optional)")
            meth = st.selectbox("Method", VALID_EVAL_METHODS, format_func=lambda k: METHOD_PLAIN_LABELS.get(k, k))
            if st.form_submit_button("Add question", type="primary"):
                if not qid.strip() or not pr.strip():
                    st.error("Question ID and question text are required.")
                else:
                    try:
                        repo.add_question(
                            ds_id,
                            QuestionRecord(
                                question_id=qid.strip(),
                                category=cat,
                                prompt=pr.strip(),
                                expected_answer=ex.strip() or "Not provided",
                                evaluation_method=meth,
                                difficulty=diff,
                            ),
                        )
                        st.success(f"Added {qid.strip()}.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not add question: {exc}")

    with tab_edit:
        if qs:
            q_map = {q["id"]: f"{q['question_id']}: {q['prompt'][:60]}" for q in qs}
            qpk = st.selectbox("Select question", options=list(q_map.keys()), format_func=lambda k: q_map[k], key="ds_edit_pick")
            item = next(q for q in qs if q["id"] == qpk)
            with st.form(f"ds_edit_form_{qpk}"):
                new_p = st.text_area("Question", value=item["prompt"], height=80)
                new_e = st.text_input("Expected answer", value=item["expected_answer"])
                new_m = st.selectbox(
                    "Method",
                    VALID_EVAL_METHODS,
                    index=VALID_EVAL_METHODS.index(item["evaluation_method"]) if item["evaluation_method"] in VALID_EVAL_METHODS else 0,
                    format_func=lambda k: METHOD_PLAIN_LABELS.get(k, k),
                )
                if st.form_submit_button("Save changes", type="primary"):
                    repo.update_question(qpk, prompt=new_p.strip(), expected_answer=new_e.strip(), evaluation_method=new_m)
                    st.success("Question updated.")
                    st.rerun()
            chk_del = st.checkbox("Confirm deleting this question", key=f"ds_del_q_{qpk}")
            if st.button("Delete question", disabled=not chk_del):
                repo.delete_question(qpk)
                st.success("Question deleted.")
                st.rerun()

    with tab_export:
        if qs:
            recs = [
                QuestionRecord(
                    question_id=q["question_id"],
                    category=q["category"],
                    prompt=q["prompt"],
                    expected_answer=q["expected_answer"],
                    evaluation_method=q["evaluation_method"],
                    difficulty=q["difficulty"],
                    keywords=q.get("keywords") or [],
                    numeric_tolerance=float(q.get("numeric_tolerance") or 0.0),
                    notes=q.get("notes") or "",
                )
                for q in qs
            ]
            e1, e2, _ = st.columns([1.4, 1.4, 2.4])
            e1.download_button("Export CSV", data=records_to_csv_bytes(recs), file_name=f"dataset_{ds_id}.csv", mime="text/csv", width="stretch")
            e2.download_button("Export JSON", data=records_to_json_bytes(recs), file_name=f"dataset_{ds_id}.json", mime="application/json", width="stretch")
