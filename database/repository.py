"""SQLite repository providing safe, parameterized persistence and analytics queries."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Set, Tuple, Union

from config import DATABASE_PATH, EVAL_METHOD_VERSION, redact_secrets
from database.schema import SCHEMA_SQL
from datasets.manager import QuestionRecord, compute_dataset_hash, load_sample_questions


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DatabaseError(RuntimeError):
    """Friendly wrapper around SQLite operational errors."""


class DatabaseRepository:
    """Thread-safe per-operation SQLite repository (low memory overhead, zero services)."""

    def __init__(self, db_path: Union[str, Path] = DATABASE_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn: Optional[sqlite3.Connection] = None
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=15.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA busy_timeout = 15000;")
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            if conn is not None:
                conn.rollback()
            raise DatabaseError(f"Database error: {redact_secrets(str(exc))}") from exc
        finally:
            if conn is not None:
                conn.close()

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            self._apply_migrations(conn)

    def _apply_migrations(self, conn: sqlite3.Connection) -> None:
        """Safe additive column migrations preserving all existing historical rows."""
        additions = {
            "evaluation_runs": [
                ("last_heartbeat", "TEXT"),
                ("archived", "INTEGER NOT NULL DEFAULT 0"),
            ],
            "ai_responses": [
                ("verification_status", "TEXT"),
                ("verified_answer", "TEXT"),
                ("evidence_json", "TEXT"),
                ("judge_json", "TEXT"),
                ("explanation", "TEXT"),
            ],
            "evaluation_scores": [
                ("review_updated_at", "TEXT"),
                ("revision_count", "INTEGER NOT NULL DEFAULT 0"),
            ],
        }
        for table, cols in additions.items():
            existing = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            for col_name, col_def in cols:
                if col_name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def};")

    def integrity_check(self) -> Dict[str, Any]:
        """Run SQLite integrity, foreign-key, journal-mode, size, and row-count diagnostics."""
        with self._connect() as conn:
            integ_rows = [r[0] for r in conn.execute("PRAGMA integrity_check;").fetchall()]
            fk_rows = conn.execute("PRAGMA foreign_key_check;").fetchall()
            jm = str(conn.execute("PRAGMA journal_mode;").fetchone()[0])
            table_names = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                ).fetchall()
            ]
            counts = {
                t: int(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
                for t in table_names
            }
        return {
            "integrity_ok": integ_rows == ["ok"],
            "integrity_messages": integ_rows,
            "foreign_key_violations": len(fk_rows),
            "journal_mode": jm,
            "db_size_bytes": self.db_path.stat().st_size if self.db_path.exists() else 0,
            "table_counts": counts,
        }

    def backup_to(self, dest_path: Union[str, Path]) -> Path:
        """Create an atomic online SQLite backup copy using SQLite's built-in backup API."""
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            with sqlite3.connect(str(self.db_path), timeout=15.0) as src, sqlite3.connect(
                str(dest), timeout=15.0
            ) as dst:
                src.backup(dst)
        except sqlite3.Error as exc:
            raise DatabaseError(f"Backup failed: {redact_secrets(str(exc))}") from exc
        return dest

    def restore_from(self, backup_path: Union[str, Path]) -> Dict[str, Any]:
        """Validate a SQLite backup file's integrity, then atomically restore it."""
        src_path = Path(backup_path)
        if not src_path.exists() or src_path.stat().st_size == 0:
            raise DatabaseError("Backup file does not exist or is empty.")
        try:
            with sqlite3.connect(str(src_path), timeout=15.0) as check_conn:
                integ = [r[0] for r in check_conn.execute("PRAGMA integrity_check;").fetchall()]
                if integ != ["ok"]:
                    raise DatabaseError(f"Backup failed integrity check: {integ}")
                with sqlite3.connect(str(self.db_path), timeout=15.0) as dst_conn:
                    check_conn.backup(dst_conn)
        except DatabaseError:
            raise
        except sqlite3.Error as exc:
            raise DatabaseError(f"Restore failed: {redact_secrets(str(exc))}") from exc
        self.init_db()
        return self.integrity_check()

    # ------------------------------------------------------------------
    # Models
    # ------------------------------------------------------------------
    def upsert_model(
        self,
        *,
        provider: str,
        model_id: str,
        display_name: str,
        is_mock: bool = False,
        is_free_tier: bool = True,
        notes: str = "",
    ) -> int:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO models (provider, model_id, display_name, is_mock, is_free_tier, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(provider, model_id) DO UPDATE SET
                    display_name = excluded.display_name,
                    is_mock = excluded.is_mock,
                    is_free_tier = excluded.is_free_tier,
                    notes = CASE WHEN excluded.notes != '' THEN excluded.notes ELSE models.notes END
                """,
                (provider, model_id, display_name, int(is_mock), int(is_free_tier), notes, now),
            )
            row = conn.execute(
                "SELECT id FROM models WHERE provider = ? AND model_id = ?",
                (provider, model_id),
            ).fetchone()
            return int(row["id"])

    def list_models(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM models ORDER BY is_mock ASC, provider ASC, model_id ASC").fetchall()
            return [dict(r) for r in rows]

    def cleanup_removed_providers(self, removed_providers: Sequence[str] = ("groq", "ollama")) -> Dict[str, int]:
        """Safely prune unused rows for removed providers from `models`.

        Rows referenced by historical `ai_responses` are NEVER deleted so past
        evaluation results remain intact.
        """
        targets = [p.strip().lower() for p in removed_providers if p.strip()]
        if not targets:
            return {"deleted_unused": 0, "preserved_referenced": 0}
        placeholders = ",".join("?" for _ in targets)
        with self._connect() as conn:
            preserved = conn.execute(
                f"""
                SELECT COUNT(*) FROM models m
                WHERE LOWER(m.provider) IN ({placeholders})
                  AND EXISTS (SELECT 1 FROM ai_responses r WHERE r.model_id = m.id)
                """,
                targets,
            ).fetchone()[0]
            cur = conn.execute(
                f"""
                DELETE FROM models
                WHERE LOWER(provider) IN ({placeholders})
                  AND NOT EXISTS (SELECT 1 FROM ai_responses r WHERE r.model_id = models.id)
                """,
                targets,
            )
            return {
                "deleted_unused": int(cur.rowcount or 0),
                "preserved_referenced": int(preserved or 0),
            }

    # ------------------------------------------------------------------
    # Datasets & Questions
    # ------------------------------------------------------------------
    def create_dataset(
        self,
        *,
        name: str,
        description: str = "",
        version: str = "1.0",
        is_sample: bool = False,
        questions: Sequence[Union[QuestionRecord, Dict[str, Any]]],
    ) -> int:
        now = _utc_now()
        content_hash = compute_dataset_hash(questions)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO datasets (name, description, version, is_sample, content_hash, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (name.strip(), description.strip(), version.strip(), int(is_sample), content_hash, now, now),
            )
            ds_id = int(cur.lastrowid)
            for q in questions:
                qd = q.to_dict() if isinstance(q, QuestionRecord) else dict(q)
                conn.execute(
                    """
                    INSERT INTO test_questions (
                        dataset_id, question_id, category, prompt, expected_answer,
                        evaluation_method, difficulty, keywords_json, numeric_tolerance, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ds_id,
                        str(qd["question_id"]).strip(),
                        str(qd["category"]).strip(),
                        str(qd["prompt"]).strip(),
                        str(qd["expected_answer"]).strip(),
                        str(qd["evaluation_method"]).strip(),
                        str(qd["difficulty"]).strip(),
                        json.dumps(qd.get("keywords") or []),
                        float(qd.get("numeric_tolerance") or 0.0),
                        str(qd.get("notes") or "").strip(),
                    ),
                )
            return ds_id

    def ensure_sample_dataset(self) -> int:
        """Seed the built-in 36-question sample dataset once if no sample exists."""
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM datasets WHERE is_sample = 1 LIMIT 1").fetchone()
            if row:
                return int(row["id"])
        questions = load_sample_questions()
        return self.create_dataset(
            name="Core Evaluation Benchmark (36 Questions)",
            description="Built-in original dataset covering 6 categories with 6 questions each (easy/medium/hard).",
            version="1.0",
            is_sample=True,
            questions=questions,
        )

    def list_datasets(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT d.*, COUNT(q.id) AS question_count
                FROM datasets d
                LEFT JOIN test_questions q ON q.dataset_id = d.id
                GROUP BY d.id
                ORDER BY d.is_sample DESC, d.updated_at DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_dataset(self, dataset_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM datasets WHERE id = ?", (int(dataset_id),)).fetchone()
            return dict(row) if row else None

    def get_dataset_questions(self, dataset_id: int) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM test_questions WHERE dataset_id = ? ORDER BY id ASC",
                (int(dataset_id),),
            ).fetchall()
            results: List[Dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                try:
                    d["keywords"] = json.loads(d.get("keywords_json") or "[]")
                except json.JSONDecodeError:
                    d["keywords"] = []
                results.append(d)
            return results

    def _refresh_dataset_hash(self, conn: sqlite3.Connection, dataset_id: int) -> None:
        rows = conn.execute(
            "SELECT * FROM test_questions WHERE dataset_id = ? ORDER BY question_id ASC",
            (int(dataset_id),),
        ).fetchall()
        recs = []
        for r in rows:
            recs.append(
                {
                    "question_id": r["question_id"],
                    "category": r["category"],
                    "prompt": r["prompt"],
                    "expected_answer": r["expected_answer"],
                    "evaluation_method": r["evaluation_method"],
                    "difficulty": r["difficulty"],
                    "keywords": json.loads(r["keywords_json"] or "[]"),
                    "numeric_tolerance": r["numeric_tolerance"],
                }
            )
        new_hash = compute_dataset_hash(recs) if recs else ""
        conn.execute(
            "UPDATE datasets SET content_hash = ?, updated_at = ? WHERE id = ?",
            (new_hash, _utc_now(), int(dataset_id)),
        )

    def add_question(self, dataset_id: int, question: Union[QuestionRecord, Dict[str, Any]]) -> int:
        qd = question.to_dict() if isinstance(question, QuestionRecord) else dict(question)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO test_questions (
                    dataset_id, question_id, category, prompt, expected_answer,
                    evaluation_method, difficulty, keywords_json, numeric_tolerance, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(dataset_id),
                    str(qd["question_id"]).strip(),
                    str(qd["category"]).strip(),
                    str(qd["prompt"]).strip(),
                    str(qd["expected_answer"]).strip(),
                    str(qd["evaluation_method"]).strip(),
                    str(qd["difficulty"]).strip(),
                    json.dumps(qd.get("keywords") or []),
                    float(qd.get("numeric_tolerance") or 0.0),
                    str(qd.get("notes") or "").strip(),
                ),
            )
            self._refresh_dataset_hash(conn, dataset_id)
            return int(cur.lastrowid)

    def update_question(self, question_pk: int, updates: Mapping[str, Any]) -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT dataset_id FROM test_questions WHERE id = ?", (int(question_pk),)).fetchone()
            if not row:
                raise DatabaseError(f"Question #{question_pk} not found.")
            ds_id = int(row["dataset_id"])
            conn.execute(
                """
                UPDATE test_questions SET
                    question_id = ?, category = ?, prompt = ?, expected_answer = ?,
                    evaluation_method = ?, difficulty = ?, keywords_json = ?,
                    numeric_tolerance = ?, notes = ?
                WHERE id = ?
                """,
                (
                    str(updates["question_id"]).strip(),
                    str(updates["category"]).strip(),
                    str(updates["prompt"]).strip(),
                    str(updates["expected_answer"]).strip(),
                    str(updates["evaluation_method"]).strip(),
                    str(updates["difficulty"]).strip(),
                    json.dumps(updates.get("keywords") or []),
                    float(updates.get("numeric_tolerance") or 0.0),
                    str(updates.get("notes") or "").strip(),
                    int(question_pk),
                ),
            )
            self._refresh_dataset_hash(conn, ds_id)

    def delete_question(self, question_pk: int) -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT dataset_id FROM test_questions WHERE id = ?", (int(question_pk),)).fetchone()
            if not row:
                return
            ds_id = int(row["dataset_id"])
            conn.execute("DELETE FROM test_questions WHERE id = ?", (int(question_pk),))
            self._refresh_dataset_hash(conn, ds_id)

    def delete_dataset(self, dataset_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM datasets WHERE id = ?", (int(dataset_id),))

    # ------------------------------------------------------------------
    # Evaluation Runs
    # ------------------------------------------------------------------
    def create_run(
        self,
        *,
        run_name: str,
        dataset_id: Optional[int],
        dataset_hash: str,
        is_mock: bool,
        eval_version: str = EVAL_METHOD_VERSION,
        config: Optional[Mapping[str, Any]] = None,
        weights: Optional[Mapping[str, Any]] = None,
        model_ids: Optional[Sequence[Dict[str, Any]]] = None,
        total_tasks: int = 0,
        status: str = "running",
        started_at: Optional[str] = None,
        finished_at: Optional[str] = None,
    ) -> int:
        now = started_at or _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO evaluation_runs (
                    run_name, dataset_id, dataset_hash, status, is_mock, eval_version,
                    config_json, weights_json, model_ids_json, total_tasks,
                    completed_tasks, failed_tasks, started_at, last_heartbeat, finished_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?)
                """,
                (
                    run_name.strip(),
                    dataset_id,
                    dataset_hash,
                    status,
                    int(is_mock),
                    eval_version,
                    json.dumps(dict(config or {})),
                    json.dumps(dict(weights or {})),
                    json.dumps(list(model_ids or [])),
                    int(total_tasks),
                    now,
                    now,
                    finished_at,
                ),
            )
            return int(cur.lastrowid)

    def update_run_heartbeat(self, run_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE evaluation_runs SET last_heartbeat = ? WHERE id = ?",
                (_utc_now(), int(run_id)),
            )

    def recover_interrupted_runs(self, *, stale_after_seconds: int = 180) -> List[int]:
        """Mark genuinely abandoned `running` runs as `interrupted` without touching active runs."""
        now_dt = datetime.now(timezone.utc)
        recovered: List[int] = []
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, started_at, last_heartbeat FROM evaluation_runs WHERE status = 'running'"
            ).fetchall()
            for r in rows:
                ref_str = r["last_heartbeat"] or r["started_at"]
                is_stale = True
                if ref_str:
                    try:
                        ref_dt = datetime.fromisoformat(str(ref_str).replace("Z", "+00:00"))
                        if ref_dt.tzinfo is None:
                            ref_dt = ref_dt.replace(tzinfo=timezone.utc)
                        age = (now_dt - ref_dt).total_seconds()
                        is_stale = age >= stale_after_seconds
                    except ValueError:
                        is_stale = True
                if is_stale:
                    conn.execute(
                        "UPDATE evaluation_runs SET status = 'interrupted', finished_at = ? WHERE id = ?",
                        (_utc_now(), int(r["id"])),
                    )
                    recovered.append(int(r["id"]))
        return recovered

    def archive_mock_runs(self) -> int:
        """Archive historical mock runs so real workspace analytics stay clean (never deletes data)."""
        with self._connect() as conn:
            cur = conn.execute("UPDATE evaluation_runs SET archived = 1 WHERE is_mock = 1 AND archived = 0")
            return int(cur.rowcount)

    def get_run_archived_mock_count(self) -> int:
        with self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM evaluation_runs WHERE is_mock = 1").fetchone()[0])

    def update_run_counts(self, run_id: int, *, completed_tasks: int, failed_tasks: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE evaluation_runs SET completed_tasks = ?, failed_tasks = ?, last_heartbeat = ? WHERE id = ?",
                (int(completed_tasks), int(failed_tasks), _utc_now(), int(run_id)),
            )

    def update_run_status(
        self,
        run_id: int,
        *,
        status: str,
        completed_tasks: Optional[int] = None,
        failed_tasks: Optional[int] = None,
        finished_at: Any = "AUTO",
    ) -> None:
        fin = _utc_now() if finished_at == "AUTO" else finished_at
        hb = _utc_now()
        with self._connect() as conn:
            if completed_tasks is not None and failed_tasks is not None:
                conn.execute(
                    """
                    UPDATE evaluation_runs
                    SET status = ?, completed_tasks = ?, failed_tasks = ?, last_heartbeat = ?, finished_at = ?
                    WHERE id = ?
                    """,
                    (status, int(completed_tasks), int(failed_tasks), hb, fin, int(run_id)),
                )
            else:
                conn.execute(
                    "UPDATE evaluation_runs SET status = ?, last_heartbeat = ?, finished_at = ? WHERE id = ?",
                    (status, hb, fin, int(run_id)),
                )

    def get_run(self, run_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT r.*, d.name AS dataset_name
                FROM evaluation_runs r
                LEFT JOIN datasets d ON d.id = r.dataset_id
                WHERE r.id = ?
                """,
                (int(run_id),),
            ).fetchone()
            if not row:
                return None
            out = dict(row)
            out["config"] = json.loads(out.get("config_json") or "{}")
            out["weights"] = json.loads(out.get("weights_json") or "{}")
            out["models"] = json.loads(out.get("model_ids_json") or "[]")
            return out

    def list_runs(self, *, include_mock: bool = False) -> List[Dict[str, Any]]:
        where = "" if include_mock else "WHERE r.is_mock = 0"
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT r.*, d.name AS dataset_name,
                       ROUND(AVG(CASE WHEN resp.status = 'success' THEN COALESCE(sc.manual_score, sc.composite_score) END) * 100, 1) AS avg_score_pct,
                       ROUND(AVG(CASE WHEN resp.status = 'success' THEN resp.latency_ms END), 1) AS avg_latency_ms
                FROM evaluation_runs r
                LEFT JOIN datasets d ON d.id = r.dataset_id
                LEFT JOIN ai_responses resp ON resp.run_id = r.id
                LEFT JOIN evaluation_scores sc ON sc.response_id = resp.id
                {where}
                GROUP BY r.id
                ORDER BY r.id DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_run(self, run_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM evaluation_runs WHERE id = ?", (int(run_id),))

    def delete_runs(self, run_ids: Sequence[int]) -> int:
        if not run_ids:
            return 0
        placeholders = ",".join("?" for _ in run_ids)
        with self._connect() as conn:
            cur = conn.execute(
                f"DELETE FROM evaluation_runs WHERE id IN ({placeholders})",
                [int(i) for i in run_ids],
            )
            return int(cur.rowcount)

    # ------------------------------------------------------------------
    # Responses, Scores, Manual Review & Error Logs
    # ------------------------------------------------------------------
    def save_response(
        self,
        *,
        run_id: int,
        model_id: int,
        question_pk: Optional[int],
        question_id: str,
        response_text: str,
        status: str,
        latency_ms: float,
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        total_tokens: Optional[int] = None,
        retry_count: int = 0,
        is_mock: bool = False,
        error_type: Optional[str] = None,
        created_at: Optional[str] = None,
        verification_status: Optional[str] = None,
        verified_answer: Optional[str] = None,
        evidence_json: Optional[str] = None,
        judge_json: Optional[str] = None,
        explanation: Optional[str] = None,
    ) -> int:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ai_responses (
                    run_id, model_id, question_pk, question_id, response_text,
                    status, latency_ms, input_tokens, output_tokens, total_tokens,
                    retry_count, is_mock, error_type, created_at,
                    verification_status, verified_answer, evidence_json, judge_json, explanation
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, model_id, question_id) DO UPDATE SET
                    response_text = excluded.response_text,
                    status = excluded.status,
                    latency_ms = excluded.latency_ms,
                    input_tokens = excluded.input_tokens,
                    output_tokens = excluded.output_tokens,
                    total_tokens = excluded.total_tokens,
                    retry_count = excluded.retry_count,
                    is_mock = excluded.is_mock,
                    error_type = excluded.error_type,
                    created_at = excluded.created_at,
                    verification_status = excluded.verification_status,
                    verified_answer = excluded.verified_answer,
                    evidence_json = excluded.evidence_json,
                    judge_json = excluded.judge_json,
                    explanation = excluded.explanation
                """,
                (
                    int(run_id),
                    int(model_id),
                    question_pk,
                    str(question_id),
                    response_text,
                    status,
                    float(latency_ms),
                    input_tokens,
                    output_tokens,
                    total_tokens,
                    int(retry_count),
                    int(is_mock),
                    error_type,
                    created_at or _utc_now(),
                    verification_status,
                    verified_answer,
                    evidence_json,
                    judge_json,
                    explanation,
                ),
            )
            row = conn.execute(
                "SELECT id FROM ai_responses WHERE run_id = ? AND model_id = ? AND question_id = ?",
                (int(run_id), int(model_id), str(question_id)),
            ).fetchone()
            return int(row["id"])

    def update_response_verification(
        self,
        *,
        response_id: int,
        verification_status: str,
        verified_answer: Optional[str] = None,
        evidence: Optional[Any] = None,
        judge_result: Optional[Any] = None,
        explanation: str = "",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE ai_responses
                SET verification_status = ?,
                    verified_answer = ?,
                    evidence_json = ?,
                    judge_json = COALESCE(?, judge_json),
                    explanation = ?
                WHERE id = ?
                """,
                (
                    verification_status,
                    verified_answer,
                    json.dumps(evidence) if evidence is not None else None,
                    json.dumps(judge_result) if judge_result is not None else None,
                    explanation,
                    int(response_id),
                ),
            )

    def get_completed_keys(self, run_id: int) -> Set[Tuple[int, int]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT model_id, question_pk FROM ai_responses WHERE run_id = ? AND status = 'success' AND question_pk IS NOT NULL",
                (int(run_id),),
            ).fetchall()
            return {(int(r["model_id"]), int(r["question_pk"])) for r in rows}

    def save_score(
        self,
        *,
        response_id: int,
        method_used: str,
        primary_score: Optional[float],
        exact_match_score: Optional[float],
        numeric_score: Optional[float],
        keyword_score: Optional[float],
        similarity_rapidfuzz: Optional[float],
        similarity_tfidf: Optional[float],
        precision_score: Optional[float],
        recall_score: Optional[float],
        f1_score: Optional[float],
        composite_score: Optional[float],
        is_heuristic: bool,
        manual_score: Optional[float] = None,
        manual_label: Optional[str] = None,
        manual_notes: Optional[str] = None,
    ) -> int:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO evaluation_scores (
                    response_id, method_used, primary_score, exact_match_score, numeric_score,
                    keyword_score, similarity_rapidfuzz, similarity_tfidf, precision_score,
                    recall_score, f1_score, composite_score, is_heuristic,
                    manual_score, manual_label, manual_notes, evaluated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(response_id) DO UPDATE SET
                    method_used = excluded.method_used,
                    primary_score = excluded.primary_score,
                    exact_match_score = excluded.exact_match_score,
                    numeric_score = excluded.numeric_score,
                    keyword_score = excluded.keyword_score,
                    similarity_rapidfuzz = excluded.similarity_rapidfuzz,
                    similarity_tfidf = excluded.similarity_tfidf,
                    precision_score = excluded.precision_score,
                    recall_score = excluded.recall_score,
                    f1_score = excluded.f1_score,
                    composite_score = excluded.composite_score,
                    is_heuristic = excluded.is_heuristic,
                    evaluated_at = excluded.evaluated_at
                """,
                (
                    int(response_id),
                    method_used,
                    primary_score,
                    exact_match_score,
                    numeric_score,
                    keyword_score,
                    similarity_rapidfuzz,
                    similarity_tfidf,
                    precision_score,
                    recall_score,
                    f1_score,
                    composite_score,
                    int(is_heuristic),
                    manual_score,
                    manual_label,
                    manual_notes,
                    _utc_now(),
                ),
            )
            row = conn.execute(
                "SELECT id FROM evaluation_scores WHERE response_id = ?",
                (int(response_id),),
            ).fetchone()
            return int(row["id"])

    def update_manual_review(
        self,
        *,
        response_id: int,
        manual_score: float,
        manual_label: str,
        manual_notes: str = "",
    ) -> None:
        clamped = max(0.0, min(1.0, float(manual_score)))
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE evaluation_scores
                SET manual_score = ?, manual_label = ?, manual_notes = ?,
                    review_updated_at = ?, revision_count = COALESCE(revision_count, 0) + 1,
                    evaluated_at = ?
                WHERE response_id = ?
                """,
                (clamped, manual_label, manual_notes.strip(), now, now, int(response_id)),
            )

    def rescore_response(
        self,
        *,
        response_id: int,
        expected_answer: str,
        evaluation_method: str,
        keywords: Optional[Sequence[str]] = None,
        accepted_answers: Optional[Sequence[str]] = None,
        numeric_tolerance: float = 0.0,
        weights: Optional[Mapping[str, float]] = None,
    ) -> Dict[str, Any]:
        """Re-score an existing stored response WITHOUT making another AI API call.

        Preserves the original `response_text` untouched and updates the score record.
        """
        from evaluation.explain import resolve_effective_method
        from evaluation.scorer import score_response

        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT resp.id, resp.response_text, resp.question_pk, q.prompt
                FROM ai_responses resp
                LEFT JOIN test_questions q ON q.id = resp.question_pk
                WHERE resp.id = ?
                """,
                (int(response_id),),
            ).fetchone()
            if not row:
                raise DatabaseError(f"Response #{response_id} not found.")
            prompt_text = str(row["prompt"] or "")
            response_text = str(row["response_text"] or "")
            q_pk = row["question_pk"]

        effective = resolve_effective_method(evaluation_method, expected_answer, question=prompt_text)
        sc = score_response(
            {
                "prompt": prompt_text,
                "expected_answer": expected_answer,
                "evaluation_method": effective,
                "keywords": list(keywords or []),
                "accepted_answers": list(accepted_answers or []),
                "numeric_tolerance": float(numeric_tolerance or 0.0),
            },
            response_text,
            weights=weights,
        )
        # Keep question reference aligned only if caller updated expected_answer on that question
        if q_pk is not None and expected_answer.strip():
            with self._connect() as conn:
                conn.execute(
                    "UPDATE test_questions SET expected_answer = ?, evaluation_method = ? WHERE id = ?",
                    (expected_answer.strip(), effective, int(q_pk)),
                )
        self.save_score(
            response_id=int(response_id),
            method_used=sc.method_used,
            primary_score=sc.primary_score,
            exact_match_score=sc.exact_match_score,
            numeric_score=sc.numeric_score,
            keyword_score=sc.keyword_score,
            similarity_rapidfuzz=sc.similarity_rapidfuzz,
            similarity_tfidf=sc.similarity_tfidf,
            precision_score=sc.precision_score,
            recall_score=sc.recall_score,
            f1_score=sc.f1_score,
            composite_score=sc.composite_score,
            is_heuristic=sc.is_heuristic,
        )
        return {
            "response_id": int(response_id),
            "effective_method": effective,
            "status": sc.status,
            "composite_score": sc.composite_score,
        }

    def log_error(
        self,
        *,
        run_id: Optional[int],
        provider: str,
        model_id: str,
        question_id: Optional[str],
        error_type: str,
        message: str,
    ) -> int:
        safe_msg = redact_secrets(message)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO error_logs (run_id, provider, model_id, question_id, error_type, message_redacted, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, provider, model_id, question_id, error_type, safe_msg, _utc_now()),
            )
            return int(cur.lastrowid)

    def list_errors(
        self,
        *,
        run_id: Optional[int] = None,
        provider: Optional[str] = None,
        error_type: Optional[str] = None,
        limit: int = 200,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if run_id is not None:
            clauses.append("e.run_id = ?")
            params.append(int(run_id))
        if provider:
            clauses.append("e.provider = ?")
            params.append(provider)
        if error_type:
            clauses.append("e.error_type = ?")
            params.append(error_type)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(int(limit))
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT e.*, r.run_name
                FROM error_logs e
                LEFT JOIN evaluation_runs r ON r.id = e.run_id
                {where}
                ORDER BY e.id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def clear_errors(self, run_id: Optional[int] = None) -> int:
        with self._connect() as conn:
            if run_id is not None:
                cur = conn.execute("DELETE FROM error_logs WHERE run_id = ?", (int(run_id),))
            else:
                cur = conn.execute("DELETE FROM error_logs")
            return int(cur.rowcount)

    # ------------------------------------------------------------------
    # Analytics & Comparison DataFrames
    # ------------------------------------------------------------------
    def get_dashboard_summary(self, *, include_mock: bool = False) -> Dict[str, Any]:
        mock_filter = "" if include_mock else "AND r.is_mock = 0"
        run_filter = "" if include_mock else "WHERE is_mock = 0"
        with self._connect() as conn:
            total_runs = conn.execute(f"SELECT COUNT(*) FROM evaluation_runs {run_filter}").fetchone()[0]
            agg = conn.execute(
                f"""
                SELECT
                    COUNT(resp.id) AS total_requests,
                    SUM(CASE WHEN resp.status = 'success' THEN 1 ELSE 0 END) AS successful_requests,
                    SUM(CASE WHEN resp.status != 'success' THEN 1 ELSE 0 END) AS failed_requests,
                    COUNT(DISTINCT resp.question_id || '@' || COALESCE(CAST(r.dataset_id AS TEXT), 'x')) AS questions_tested,
                    AVG(CASE WHEN resp.status = 'success' THEN COALESCE(sc.manual_score, sc.composite_score) END) AS avg_score,
                    AVG(CASE WHEN resp.status = 'success' THEN resp.latency_ms END) AS avg_latency_ms
                FROM ai_responses resp
                JOIN evaluation_runs r ON r.id = resp.run_id
                LEFT JOIN evaluation_scores sc ON sc.response_id = resp.id
                WHERE 1=1 {mock_filter}
                """
            ).fetchone()
            return {
                "total_runs": int(total_runs or 0),
                "total_questions_tested": int(agg["questions_tested"] or 0),
                "total_requests": int(agg["total_requests"] or 0),
                "successful_requests": int(agg["successful_requests"] or 0),
                "failed_requests": int(agg["failed_requests"] or 0),
                "avg_score_pct": round(float(agg["avg_score"]) * 100, 1) if agg["avg_score"] is not None else None,
                "avg_latency_ms": round(float(agg["avg_latency_ms"]), 1) if agg["avg_latency_ms"] is not None else None,
            }

    def get_run_results_df(self, run_id: int) -> pd.DataFrame:
        with self._connect() as conn:
            query = """
                SELECT
                    resp.id AS response_id,
                    resp.run_id,
                    r.run_name,
                    r.eval_version,
                    m.provider,
                    m.model_id,
                    m.display_name AS model_display_name,
                    resp.is_mock,
                    resp.question_id,
                    COALESCE(q.category, 'Unknown') AS category,
                    COALESCE(q.difficulty, 'unknown') AS difficulty,
                    COALESCE(q.prompt, '') AS prompt,
                    COALESCE(q.expected_answer, '') AS expected_answer,
                    COALESCE(q.keywords_json, '[]') AS keywords_json,
                    COALESCE(q.numeric_tolerance, 0.0) AS numeric_tolerance,
                    resp.response_text,
                    resp.status,
                    resp.error_type,
                    resp.latency_ms,
                    resp.input_tokens,
                    resp.output_tokens,
                    resp.total_tokens,
                    resp.retry_count,
                    resp.verification_status,
                    resp.verified_answer,
                    resp.evidence_json,
                    resp.judge_json,
                    resp.explanation,
                    sc.method_used,
                    sc.primary_score,
                    sc.exact_match_score,
                    sc.numeric_score,
                    sc.keyword_score,
                    sc.similarity_rapidfuzz,
                    sc.similarity_tfidf,
                    sc.precision_score,
                    sc.recall_score,
                    sc.f1_score,
                    sc.composite_score,
                    sc.is_heuristic,
                    sc.manual_score,
                    sc.manual_label,
                    sc.manual_notes,
                    sc.review_updated_at,
                    sc.revision_count,
                    COALESCE(sc.manual_score, sc.composite_score) AS final_score,
                    resp.created_at
                FROM ai_responses resp
                JOIN evaluation_runs r ON r.id = resp.run_id
                JOIN models m ON m.id = resp.model_id
                LEFT JOIN test_questions q ON q.id = resp.question_pk
                LEFT JOIN evaluation_scores sc ON sc.response_id = resp.id
                WHERE resp.run_id = ?
                ORDER BY resp.question_id ASC, m.display_name ASC
            """
            import pandas as pd

            return pd.read_sql_query(query, conn, params=(int(run_id),))

    def get_leaderboard_comparability(
        self,
        *,
        run_id: Optional[int] = None,
        include_mock: bool = False,
    ) -> Dict[str, Any]:
        """Detect whether aggregated leaderboard entries mix incompatible datasets or settings."""
        clauses: List[str] = []
        params: List[Any] = []
        if run_id is not None:
            clauses.append("r.id = ?")
            params.append(int(run_id))
        if not include_mock:
            clauses.append("r.is_mock = 0")
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._connect() as conn:
            row = conn.execute(
                f"""
                SELECT
                    COUNT(DISTINCT r.id) AS run_count,
                    COUNT(DISTINCT r.dataset_hash) AS distinct_datasets,
                    COUNT(DISTINCT r.eval_version) AS distinct_eval_versions,
                    COUNT(DISTINCT r.weights_json) AS distinct_weights,
                    COUNT(DISTINCT r.config_json) AS distinct_configs
                FROM evaluation_runs r
                {where}
                """,
                params,
            ).fetchone()
        distinct_ds = int(row["distinct_datasets"] or 0)
        distinct_ev = int(row["distinct_eval_versions"] or 0)
        distinct_wt = int(row["distinct_weights"] or 0)
        distinct_cfg = int(row["distinct_configs"] or 0)
        reasons: List[str] = []
        if distinct_ds > 1:
            reasons.append(f"{distinct_ds} different datasets")
        if distinct_ev > 1:
            reasons.append(f"{distinct_ev} evaluator versions")
        if distinct_wt > 1:
            reasons.append(f"{distinct_wt} scoring weight profiles")
        if distinct_cfg > 1:
            reasons.append(f"{distinct_cfg} generation settings profiles")
        return {
            "is_comparable": len(reasons) == 0,
            "run_count": int(row["run_count"] or 0),
            "reasons": reasons,
        }

    def get_leaderboard_df(
        self,
        *,
        run_id: Optional[int] = None,
        include_mock: bool = False,
    ) -> pd.DataFrame:
        clauses: List[str] = []
        params: List[Any] = []
        if run_id is not None:
            clauses.append("resp.run_id = ?")
            params.append(int(run_id))
        if not include_mock:
            clauses.append("resp.is_mock = 0")
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._connect() as conn:
            query = f"""
                SELECT
                    m.provider,
                    m.model_id,
                    m.display_name AS model_display_name,
                    MAX(resp.is_mock) AS is_mock,
                    COUNT(resp.id) AS total_requests,
                    SUM(CASE WHEN resp.status = 'success' THEN 1 ELSE 0 END) AS succeeded,
                    SUM(CASE WHEN resp.status != 'success' THEN 1 ELSE 0 END) AS failed,
                    SUM(CASE WHEN resp.status = 'success' AND COALESCE(sc.manual_score, sc.composite_score) IS NOT NULL THEN 1 ELSE 0 END) AS scored_count,
                    SUM(CASE WHEN resp.status = 'success' AND sc.method_used = 'manual_review' AND sc.manual_score IS NULL THEN 1 ELSE 0 END) AS pending_manual_review,
                    ROUND(100.0 * SUM(CASE WHEN resp.status = 'success' AND COALESCE(sc.manual_score, sc.composite_score) IS NOT NULL THEN 1 ELSE 0 END) / COUNT(resp.id), 1) AS coverage_pct,
                    ROUND(100.0 * SUM(CASE WHEN resp.status = 'success' THEN 1 ELSE 0 END) / COUNT(resp.id), 1) AS success_rate_pct,
                    ROUND(AVG(CASE WHEN resp.status = 'success' THEN COALESCE(sc.manual_score, sc.composite_score) END) * 100, 1) AS avg_score_pct,
                    ROUND(AVG(CASE WHEN resp.status = 'success' THEN sc.exact_match_score END) * 100, 1) AS exact_match_pct,
                    ROUND(AVG(CASE WHEN resp.status = 'success' THEN sc.keyword_score END) * 100, 1) AS keyword_pct,
                    ROUND(AVG(CASE WHEN resp.status = 'success' THEN sc.f1_score END) * 100, 1) AS f1_pct,
                    ROUND(AVG(CASE WHEN resp.status = 'success' THEN resp.latency_ms END), 1) AS avg_latency_ms,
                    CASE WHEN COUNT(resp.total_tokens) > 0 THEN SUM(resp.total_tokens) ELSE NULL END AS total_tokens
                FROM ai_responses resp
                JOIN models m ON m.id = resp.model_id
                LEFT JOIN evaluation_scores sc ON sc.response_id = resp.id
                {where}
                GROUP BY m.id
                ORDER BY COALESCE(avg_score_pct, -1) DESC, COALESCE(avg_latency_ms, 999999) ASC
            """
            import pandas as pd

            return pd.read_sql_query(query, conn, params=params)

    def get_category_comparison_df(
        self,
        *,
        run_id: Optional[int] = None,
        include_mock: bool = False,
    ) -> pd.DataFrame:
        clauses = ["resp.status = 'success'"]
        params: List[Any] = []
        if run_id is not None:
            clauses.append("resp.run_id = ?")
            params.append(int(run_id))
        if not include_mock:
            clauses.append("resp.is_mock = 0")
        where = "WHERE " + " AND ".join(clauses)
        with self._connect() as conn:
            query = f"""
                SELECT
                    m.display_name AS model_display_name,
                    COALESCE(q.category, 'Unknown') AS category,
                    MAX(resp.is_mock) AS is_mock,
                    COUNT(resp.id) AS count,
                    ROUND(AVG(COALESCE(sc.manual_score, sc.composite_score)) * 100, 1) AS avg_score_pct,
                    ROUND(AVG(resp.latency_ms), 1) AS avg_latency_ms
                FROM ai_responses resp
                JOIN models m ON m.id = resp.model_id
                LEFT JOIN test_questions q ON q.id = resp.question_pk
                LEFT JOIN evaluation_scores sc ON sc.response_id = resp.id
                {where}
                GROUP BY m.id, COALESCE(q.category, 'Unknown')
                ORDER BY category ASC, model_display_name ASC
            """
            import pandas as pd

            return pd.read_sql_query(query, conn, params=params)

    def get_run_trends_df(self, *, include_mock: bool = False) -> pd.DataFrame:
        where = "" if include_mock else "WHERE r.is_mock = 0"
        with self._connect() as conn:
            query = f"""
                SELECT
                    r.id AS run_id,
                    r.run_name,
                    r.started_at,
                    r.is_mock,
                    ROUND(AVG(CASE WHEN resp.status = 'success' THEN COALESCE(sc.manual_score, sc.composite_score) END) * 100, 1) AS avg_score_pct,
                    ROUND(AVG(CASE WHEN resp.status = 'success' THEN resp.latency_ms END), 1) AS avg_latency_ms,
                    SUM(CASE WHEN resp.status = 'success' THEN 1 ELSE 0 END) AS succeeded,
                    SUM(CASE WHEN resp.status != 'success' THEN 1 ELSE 0 END) AS failed
                FROM evaluation_runs r
                LEFT JOIN ai_responses resp ON resp.run_id = r.id
                LEFT JOIN evaluation_scores sc ON sc.response_id = resp.id
                {where}
                GROUP BY r.id
                ORDER BY r.id ASC
            """
            import pandas as pd

            return pd.read_sql_query(query, conn)

    # ------------------------------------------------------------------
    # Export & Import (Colab Compatibility & Cloud Backups)
    # ------------------------------------------------------------------
    def export_run_payload(self, run_id: int) -> Dict[str, Any]:
        run = self.get_run(run_id)
        if not run:
            raise DatabaseError(f"Evaluation run #{run_id} not found.")
        df = self.get_run_results_df(run_id)
        results = json.loads(df.to_json(orient="records"))
        errors = self.list_errors(run_id=run_id, limit=500)
        return {
            "schema_version": "1.0",
            "exported_at": _utc_now(),
            "run": {
                "run_name": run["run_name"],
                "dataset_name": run.get("dataset_name") or "Imported Dataset",
                "dataset_hash": run["dataset_hash"],
                "status": run["status"],
                "is_mock": bool(run["is_mock"]),
                "eval_version": run["eval_version"],
                "config": run["config"],
                "weights": run["weights"],
                "models": run["models"],
                "started_at": run["started_at"],
                "finished_at": run["finished_at"],
            },
            "results": results,
            "errors": errors,
        }

    def export_run_json_bytes(self, run_id: int) -> bytes:
        return json.dumps(self.export_run_payload(run_id), indent=2, ensure_ascii=False).encode("utf-8")

    def export_run_csv_bytes(self, run_id: int) -> bytes:
        from config import sanitize_dataframe_for_csv

        df = sanitize_dataframe_for_csv(self.get_run_results_df(run_id))
        return df.to_csv(index=False).encode("utf-8")

    def export_full_backup_bytes(self) -> bytes:
        runs = self.list_runs(include_mock=True)
        payload = {
            "schema_version": "1.0",
            "backup_type": "full",
            "exported_at": _utc_now(),
            "runs": [self.export_run_payload(r["id"]) for r in runs],
        }
        return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")

    def import_full_backup_payload(self, payload: Mapping[str, Any]) -> List[int]:
        """Non-destructively import all runs from a full JSON backup payload."""
        if not isinstance(payload, Mapping) or not isinstance(payload.get("runs"), list):
            raise DatabaseError("Invalid full backup JSON format. Expected key 'runs' containing a list.")
        imported_ids: List[int] = []
        for run_payload in payload["runs"]:
            imported_ids.append(self.import_run_payload(run_payload))
        return imported_ids

    def import_run_payload(self, payload: Mapping[str, Any], *, allow_duplicate: bool = False) -> int:
        """Import a single run JSON exported from this app or the Google Colab notebook.

        Prevents accidental duplicate imports by checking `(run_name, dataset_hash, started_at, eval_version)`.
        """
        if not isinstance(payload, Mapping) or "run" not in payload or "results" not in payload:
            raise DatabaseError("Invalid run JSON format. Expected keys: 'run' and 'results'.")

        meta = payload["run"]
        results = payload["results"]
        if not isinstance(results, list) or not results:
            raise DatabaseError("Imported run JSON contains no evaluation results.")

        run_name = str(meta.get("run_name") or "Imported Evaluation Run")
        ds_hash = str(meta.get("dataset_hash") or "imported")
        started_at = str(meta.get("started_at") or _utc_now())
        eval_ver = str(meta.get("eval_version") or EVAL_METHOD_VERSION)

        if not allow_duplicate:
            import hashlib

            # Canonical content fingerprint prevents importing renamed duplicates of the exact same run
            fp_items = sorted(
                (
                    str(r.get("provider") or ""),
                    str(r.get("model_id") or ""),
                    str(r.get("question_id") or ""),
                    str(r.get("status") or ""),
                    str(r.get("response_text") or "").strip(),
                )
                for r in results
            )
            content_fp = hashlib.sha256(json.dumps(fp_items, ensure_ascii=False).encode("utf-8")).hexdigest()

            with self._connect() as conn:
                if meta.get("started_at"):
                    dup = conn.execute(
                        """
                        SELECT id FROM evaluation_runs
                        WHERE run_name = ? AND dataset_hash = ? AND started_at = ? AND eval_version = ?
                        LIMIT 1
                        """,
                        (run_name.strip(), ds_hash, started_at, eval_ver),
                    ).fetchone()
                    if dup:
                        raise DatabaseError(
                            f"Duplicate evaluation import blocked: run '{run_name}' already exists as Run #{dup['id']}."
                        )

                # Also check runs sharing the same dataset hash and task count for identical response content
                candidates = conn.execute(
                    "SELECT id FROM evaluation_runs WHERE dataset_hash = ? AND total_tasks = ?",
                    (ds_hash, len(results)),
                ).fetchall()
                for cand in candidates:
                    rows = conn.execute(
                        """
                        SELECT m.provider, m.model_id, resp.question_id, resp.status, resp.response_text
                        FROM ai_responses resp
                        JOIN models m ON m.id = resp.model_id
                        WHERE resp.run_id = ?
                        """,
                        (int(cand["id"]),),
                    ).fetchall()
                    cand_items = sorted(
                        (
                            str(r["provider"]),
                            str(r["model_id"]),
                            str(r["question_id"]),
                            str(r["status"]),
                            str(r["response_text"]).strip(),
                        )
                        for r in rows
                    )
                    cand_fp = hashlib.sha256(json.dumps(cand_items, ensure_ascii=False).encode("utf-8")).hexdigest()
                    if cand_fp == content_fp:
                        raise DatabaseError(
                            f"Duplicate evaluation import blocked: identical responses already exist as Run #{cand['id']}."
                        )

        # Rebuild or attach dataset questions cleanly so category charts work
        ds_id: Optional[int] = None
        seen_q: Dict[str, Dict[str, Any]] = {}
        for row in results:
            qid = str(row.get("question_id", "")).strip()
            if qid and qid not in seen_q:
                seen_q[qid] = {
                    "question_id": qid,
                    "category": str(row.get("category") or "General knowledge"),
                    "prompt": str(row.get("prompt") or f"Imported prompt {qid}"),
                    "expected_answer": str(row.get("expected_answer") or "N/A"),
                    "evaluation_method": str(row.get("method_used") or "text_similarity"),
                    "difficulty": str(row.get("difficulty") or "medium"),
                    "keywords": [],
                    "numeric_tolerance": 0.0,
                    "notes": "Imported with evaluation run",
                }
        if seen_q:
            ds_id = self.create_dataset(
                name=f"{meta.get('dataset_name', 'Imported Dataset')} (Imported)",
                description="Dataset reconstructed from imported evaluation run JSON.",
                version="1.0",
                is_sample=False,
                questions=list(seen_q.values()),
            )
        q_pk_map = {q["question_id"]: q["id"] for q in self.get_dataset_questions(ds_id)} if ds_id else {}

        succeeded = sum(1 for r in results if r.get("status") == "success")
        failed = len(results) - succeeded
        run_id = self.create_run(
            run_name=run_name,
            dataset_id=ds_id,
            dataset_hash=ds_hash,
            is_mock=bool(meta.get("is_mock", False)),
            eval_version=eval_ver,
            config=meta.get("config") or {},
            weights=meta.get("weights") or {},
            model_ids=meta.get("models") or [],
            total_tasks=len(results),
            status=str(meta.get("status") or "completed"),
            started_at=started_at,
            finished_at=meta.get("finished_at") or _utc_now(),
        )
        self.update_run_counts(run_id, completed_tasks=len(results), failed_tasks=failed)

        for row in results:
            provider = str(row.get("provider") or "imported")
            model_id = str(row.get("model_id") or "unknown")
            is_mock = bool(row.get("is_mock", meta.get("is_mock", False)))
            display_name = str(row.get("model_display_name") or (f"[MOCK] {model_id}" if is_mock else f"{provider}/{model_id}"))
            model_pk = self.upsert_model(
                provider=provider,
                model_id=model_id,
                display_name=display_name,
                is_mock=is_mock,
            )
            qid = str(row.get("question_id") or "UNKNOWN")
            resp_id = self.save_response(
                run_id=run_id,
                model_id=model_pk,
                question_pk=q_pk_map.get(qid),
                question_id=qid,
                response_text=str(row.get("response_text") or ""),
                status=str(row.get("status") or "success"),
                latency_ms=float(row.get("latency_ms") or 0.0),
                input_tokens=row.get("input_tokens"),
                output_tokens=row.get("output_tokens"),
                total_tokens=row.get("total_tokens"),
                retry_count=int(row.get("retry_count") or 0),
                is_mock=is_mock,
                error_type=row.get("error_type"),
                created_at=row.get("created_at") or _utc_now(),
            )
            if row.get("status") == "success":
                self.save_score(
                    response_id=resp_id,
                    method_used=str(row.get("method_used") or "text_similarity"),
                    primary_score=row.get("primary_score"),
                    exact_match_score=row.get("exact_match_score"),
                    numeric_score=row.get("numeric_score"),
                    keyword_score=row.get("keyword_score"),
                    similarity_rapidfuzz=row.get("similarity_rapidfuzz"),
                    similarity_tfidf=row.get("similarity_tfidf"),
                    precision_score=row.get("precision_score"),
                    recall_score=row.get("recall_score"),
                    f1_score=row.get("f1_score"),
                    composite_score=row.get("composite_score"),
                    is_heuristic=bool(row.get("is_heuristic", True)),
                    manual_score=row.get("manual_score"),
                    manual_label=row.get("manual_label"),
                    manual_notes=row.get("manual_notes"),
                )
        for err in payload.get("errors") or []:
            self.log_error(
                run_id=run_id,
                provider=str(err.get("provider") or "imported"),
                model_id=str(err.get("model_id") or "unknown"),
                question_id=err.get("question_id"),
                error_type=str(err.get("error_type") or "error"),
                message=str(err.get("message_redacted") or err.get("message") or "Imported error"),
            )
        return run_id

