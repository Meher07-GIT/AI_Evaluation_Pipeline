"""Shared Pytest fixtures (isolated temporary SQLite database, never touches live DB)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Ensure project root is importable
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.repository import DatabaseRepository


@pytest.fixture
def temp_repo(tmp_path: Path) -> DatabaseRepository:
    db_file = tmp_path / "test_eval.db"
    repo = DatabaseRepository(db_file)
    repo.ensure_sample_dataset()
    return repo

