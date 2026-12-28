"""SQLite database tests: 7 tables, CRUD, manual review, import/export, error safety."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from database.repository import DatabaseError, DatabaseRepository
from datasets.manager import QuestionRecord


def test_all_seven_tables_exist(temp_repo: DatabaseRepository):
    with sqlite3.connect(temp_repo.db_path) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    expected = {
        "models",
        "datasets",
        "test_questions",
        "evaluation_runs",
        "ai_responses",
        "evaluation_scores",
        "error_logs",
    }
    assert expected.issubset(tables)


def test_question_crud_and_hash_updates(temp_repo: DatabaseRepository):
    ds_id = temp_repo.list_datasets()[0]["id"]
    h_before = temp_repo.get_dataset(ds_id)["content_hash"]

    q_pk = temp_repo.add_question(
        ds_id,
        QuestionRecord(
            question_id="TST-99",
            category="Mathematics",
            prompt="2+2?",
            expected_answer="4",
            evaluation_method="numeric_tolerance",
            difficulty="easy",
        ),
    )
    h_after_add = temp_repo.get_dataset(ds_id)["content_hash"]
    assert h_before != h_after_add

    temp_repo.update_question(
        q_pk,
        {
            "question_id": "TST-99",
            "category": "Mathematics",
            "prompt": "3+3?",
            "expected_answer": "6",
            "evaluation_method": "numeric_tolerance",
            "difficulty": "easy",
            "keywords": ["6"],
            "numeric_tolerance": 0.0,
            "notes": "updated",
        },
    )
    qs = temp_repo.get_dataset_questions(ds_id)
    updated = next(q for q in qs if q["id"] == q_pk)
    assert updated["expected_answer"] == "6"

    temp_repo.delete_question(q_pk)
    assert all(q["id"] != q_pk for q in temp_repo.get_dataset_questions(ds_id))


def test_error_logs_redact_secrets(temp_repo: DatabaseRepository):
    fake_gemini = "AIzaSyD1234567890abcdefghijklmnopQRSTU"
    temp_repo.log_error(
        run_id=None,
        provider="gemini",
        model_id="test-model",
        question_id="Q1",
        error_type="auth_error",
        message=f"Bad key {fake_gemini} with Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9",
    )
    logs = temp_repo.list_errors()
    assert logs
    msg = logs[0]["message_redacted"]
    assert fake_gemini not in msg
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in msg
    assert "[REDACTED]" in msg


def test_cleanup_removed_providers_preserves_historical_results(temp_repo: DatabaseRepository):
    ds_id = temp_repo.list_datasets()[0]["id"]
    q = temp_repo.get_dataset_questions(ds_id)[0]
    unused_id = temp_repo.upsert_model(
        provider="ollama", model_id="unused-local", display_name="Unused Local", is_mock=False
    )
    used_id = temp_repo.upsert_model(
        provider="groq", model_id="legacy-run-model", display_name="Legacy Model", is_mock=False
    )
    run_id = temp_repo.create_run(
        run_name="Legacy History",
        dataset_id=ds_id,
        dataset_hash="legacy",
        is_mock=False,
        total_tasks=1,
        status="completed",
    )
    temp_repo.save_response(
        run_id=run_id,
        model_id=used_id,
        question_pk=q["id"],
        question_id=q["question_id"],
        response_text="preserved",
        status="success",
        latency_ms=100.0,
    )
    summary = temp_repo.cleanup_removed_providers(("groq", "ollama"))
    assert summary["deleted_unused"] == 1
    assert summary["preserved_referenced"] == 1
    remaining_ids = {m["id"] for m in temp_repo.list_models()}
    assert unused_id not in remaining_ids
    assert used_id in remaining_ids
    assert len(temp_repo.get_run_results_df(run_id)) == 1


def test_invalid_database_import_rejected(temp_repo: DatabaseRepository):
    with pytest.raises(DatabaseError):
        temp_repo.import_run_payload({"bad": "shape"})


def test_export_import_roundtrip_and_delete(temp_repo: DatabaseRepository):
    ds_id = temp_repo.list_datasets()[0]["id"]
    q = temp_repo.get_dataset_questions(ds_id)[0]
    m_pk = temp_repo.upsert_model(
        provider="mock",
        model_id="mock-strict-v1",
        display_name="[MOCK] Strict",
        is_mock=True,
    )
    run_id = temp_repo.create_run(
        run_name="Roundtrip Test",
        dataset_id=ds_id,
        dataset_hash="abc123",
        is_mock=True,
        total_tasks=1,
        status="completed",
    )
    r_id = temp_repo.save_response(
        run_id=run_id,
        model_id=m_pk,
        question_pk=q["id"],
        question_id=q["question_id"],
        response_text=q["expected_answer"],
        status="success",
        latency_ms=123.4,
        total_tokens=10,
        is_mock=True,
    )
    temp_repo.save_score(
        response_id=r_id,
        method_used="exact_match",
        primary_score=1.0,
        exact_match_score=1.0,
        numeric_score=None,
        keyword_score=1.0,
        similarity_rapidfuzz=1.0,
        similarity_tfidf=1.0,
        precision_score=1.0,
        recall_score=1.0,
        f1_score=1.0,
        composite_score=1.0,
        is_heuristic=False,
    )

    exported = json.loads(temp_repo.export_run_json_bytes(run_id).decode("utf-8"))
    with pytest.raises(DatabaseError, match="Duplicate evaluation import blocked"):
        temp_repo.import_run_payload(exported)
    imported_id = temp_repo.import_run_payload(exported, allow_duplicate=True)
    assert imported_id != run_id
    assert len(temp_repo.get_run_results_df(imported_id)) == 1

    # Delete cascades cleanly
    temp_repo.delete_run(run_id)
    assert temp_repo.get_run(run_id) is None
    assert temp_repo.get_run_results_df(run_id).empty


def test_integrity_backup_restore_and_full_json_backup(temp_repo: DatabaseRepository, tmp_path: Path):
    ds_id = temp_repo.list_datasets()[0]["id"]
    run_id = temp_repo.create_run(
        run_name="Backup Check Run",
        dataset_id=ds_id,
        dataset_hash="hash-123",
        is_mock=True,
        total_tasks=0,
        status="completed",
    )
    info = temp_repo.integrity_check()
    assert info["integrity_ok"] is True
    assert info["foreign_key_violations"] == 0
    assert info["journal_mode"] == "wal"
    assert info["db_size_bytes"] > 0

    # Atomic SQLite backup + restore roundtrip
    bak = temp_repo.backup_to(tmp_path / "snap.db")
    assert bak.exists() and bak.stat().st_size > 0
    temp_repo.delete_run(run_id)
    assert temp_repo.get_run(run_id) is None
    restored = temp_repo.restore_from(bak)
    assert restored["integrity_ok"] is True
    assert temp_repo.get_run(run_id) is not None

    # Corrupted backup MUST be rejected without destroying live DB
    bad_bak = tmp_path / "corrupt.db"
    bad_bak.write_bytes(b"not a valid sqlite database")
    with pytest.raises(DatabaseError):
        temp_repo.restore_from(bad_bak)
    assert temp_repo.get_run(run_id) is not None

    # Full JSON backup restore (non-destructive)
    full_payload = json.loads(temp_repo.export_full_backup_bytes().decode("utf-8"))
    assert full_payload["backup_type"] == "full"
    with pytest.raises(DatabaseError):
        temp_repo.import_full_backup_payload({"bad": "shape"})


def test_transaction_rollback_and_foreign_key_enforcement(temp_repo: DatabaseRepository):
    # Inserting an ai_response referencing a nonexistent run_id must fail and roll back
    with pytest.raises(DatabaseError):
        temp_repo.save_response(
            run_id=999999,
            model_id=999999,
            question_pk=None,
            question_id="ORPHAN-1",
            response_text="should fail",
            status="success",
            latency_ms=10.0,
        )
    assert temp_repo.integrity_check()["foreign_key_violations"] == 0


def test_concurrent_writes_with_busy_timeout(temp_repo: DatabaseRepository):
    import threading

    errors = []

    def _writer(idx: int) -> None:
        try:
            for j in range(10):
                temp_repo.log_error(
                    run_id=None,
                    provider="mock",
                    model_id=f"m-{idx}",
                    question_id=f"Q-{j}",
                    error_type="rate_limited",
                    message=f"Thread {idx} write {j}",
                )
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_writer, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, f"Concurrent SQLite writes failed: {errors}"
    assert len(temp_repo.list_errors(limit=100)) == 40

