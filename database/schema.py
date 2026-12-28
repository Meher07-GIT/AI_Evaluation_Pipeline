"""SQLite schema definition for the AI Evaluation Pipeline (7 normalized tables).

SECURITY RULE: API keys, bearer tokens, and secrets are NEVER stored in this database.
"""

from __future__ import annotations

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS models (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    is_mock INTEGER NOT NULL DEFAULT 0,
    is_free_tier INTEGER NOT NULL DEFAULT 1,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(provider, model_id)
);

CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    version TEXT NOT NULL DEFAULT '1.0',
    is_sample INTEGER NOT NULL DEFAULT 0,
    content_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS test_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL,
    question_id TEXT NOT NULL,
    category TEXT NOT NULL,
    prompt TEXT NOT NULL,
    expected_answer TEXT NOT NULL,
    evaluation_method TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    keywords_json TEXT NOT NULL DEFAULT '[]',
    numeric_tolerance REAL NOT NULL DEFAULT 0.0,
    notes TEXT NOT NULL DEFAULT '',
    UNIQUE(dataset_id, question_id),
    FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS evaluation_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_name TEXT NOT NULL,
    dataset_id INTEGER,
    dataset_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    is_mock INTEGER NOT NULL DEFAULT 0,
    eval_version TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    weights_json TEXT NOT NULL DEFAULT '{}',
    model_ids_json TEXT NOT NULL DEFAULT '[]',
    total_tasks INTEGER NOT NULL DEFAULT 0,
    completed_tasks INTEGER NOT NULL DEFAULT 0,
    failed_tasks INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS ai_responses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    model_id INTEGER NOT NULL,
    question_pk INTEGER,
    question_id TEXT NOT NULL,
    response_text TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    latency_ms REAL NOT NULL DEFAULT 0.0,
    input_tokens INTEGER,
    output_tokens INTEGER,
    total_tokens INTEGER,
    retry_count INTEGER NOT NULL DEFAULT 0,
    is_mock INTEGER NOT NULL DEFAULT 0,
    error_type TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(run_id, model_id, question_id),
    FOREIGN KEY (run_id) REFERENCES evaluation_runs(id) ON DELETE CASCADE,
    FOREIGN KEY (model_id) REFERENCES models(id) ON DELETE CASCADE,
    FOREIGN KEY (question_pk) REFERENCES test_questions(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS evaluation_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    response_id INTEGER NOT NULL UNIQUE,
    method_used TEXT NOT NULL,
    primary_score REAL,
    exact_match_score REAL,
    numeric_score REAL,
    keyword_score REAL,
    similarity_rapidfuzz REAL,
    similarity_tfidf REAL,
    precision_score REAL,
    recall_score REAL,
    f1_score REAL,
    composite_score REAL,
    is_heuristic INTEGER NOT NULL DEFAULT 0,
    manual_score REAL,
    manual_label TEXT,
    manual_notes TEXT,
    evaluated_at TEXT NOT NULL,
    FOREIGN KEY (response_id) REFERENCES ai_responses(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS error_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    question_id TEXT,
    error_type TEXT NOT NULL,
    message_redacted TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES evaluation_runs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_questions_dataset ON test_questions(dataset_id);
CREATE INDEX IF NOT EXISTS idx_responses_run ON ai_responses(run_id);
CREATE INDEX IF NOT EXISTS idx_responses_model ON ai_responses(model_id);
CREATE INDEX IF NOT EXISTS idx_responses_status ON ai_responses(status);
CREATE INDEX IF NOT EXISTS idx_scores_response ON evaluation_scores(response_id);
CREATE INDEX IF NOT EXISTS idx_errors_run ON error_logs(run_id);
CREATE INDEX IF NOT EXISTS idx_runs_started ON evaluation_runs(started_at);
"""

