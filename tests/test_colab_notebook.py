"""Automated tests verifying Colab notebook syntax, local mock execution, export & import."""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from database.repository import DatabaseError, DatabaseRepository

NB_PATH = Path(__file__).resolve().parent.parent / "notebooks" / "AI_Evaluation_Pipeline.ipynb"


def _load_code_cells():
    data = json.loads(NB_PATH.read_text(encoding="utf-8"))
    assert data.get("nbformat") == 4
    return ["".join(c.get("source", [])) for c in data["cells"] if c["cell_type"] == "code"]


def test_notebook_all_code_cells_parse_cleanly():
    code_cells = _load_code_cells()
    assert len(code_cells) == 13  # Cells 2..14
    for idx, src in enumerate(code_cells, start=1):
        if src.lstrip().startswith("!pip"):
            continue
        ast.parse(src, filename=f"cell_{idx}.py")


def test_notebook_executes_locally_in_mock_mode_and_imports_without_duplicates(
    temp_repo: DatabaseRepository, tmp_path: Path, monkeypatch
):
    code_cells = _load_code_cells()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)

    ns: dict = {}
    with patch("plotly.graph_objects.Figure.show"):
        for src in code_cells:
            if src.lstrip().startswith("!pip"):
                continue
            exec(compile(src, "<colab_cell>", "exec"), ns)

    csv_file = tmp_path / "colab_eval_results.csv"
    json_file = tmp_path / "colab_eval_results.json"
    assert csv_file.exists() and csv_file.stat().st_size > 0
    assert json_file.exists() and json_file.stat().st_size > 0

    raw_json = json_file.read_text(encoding="utf-8")
    assert "AIza" not in raw_json
    payload = json.loads(raw_json)
    assert payload["run"]["is_mock"] is True
    assert payload["run"]["eval_version"] == "3.1.0"
    assert len(payload["results"]) == 12  # 6 questions x 2 mock models

    # Import into SQLite repository succeeds once
    new_id = temp_repo.import_run_payload(payload)
    assert temp_repo.get_run(new_id) is not None
    assert len(temp_repo.get_run_results_df(new_id)) == 12

    # Second identical import MUST be blocked as duplicate
    with pytest.raises(DatabaseError, match="Duplicate evaluation import blocked"):
        temp_repo.import_run_payload(payload)

