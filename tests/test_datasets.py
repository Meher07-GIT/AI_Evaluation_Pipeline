"""Comprehensive unit, black-box, white-box & integration tests for dataset management."""

from __future__ import annotations

import json
import pytest

from config import VALID_CATEGORIES, VALID_DIFFICULTIES, VALID_EVAL_METHODS
from database.repository import DatabaseRepository
from datasets.manager import (
    DatasetValidationError,
    QuestionRecord,
    audit_dataset,
    compute_dataset_hash,
    load_sample_questions,
    parse_csv_bytes,
    parse_json_bytes,
    records_to_csv_bytes,
    records_to_json_bytes,
)


def test_sample_dataset_completeness_balance_and_quality():
    records = load_sample_questions()
    report = audit_dataset(records)
    assert report["total_questions"] == 36
    assert set(report["categories"].keys()) == set(VALID_CATEGORIES)
    assert all(count == 6 for count in report["categories"].values())
    assert report["difficulties"] == {"easy": 12, "hard": 12, "medium": 12}
    assert set(report["methods"].keys()).issubset(set(VALID_EVAL_METHODS))
    assert report["duplicate_ids"] == []
    assert report["duplicate_prompts"] == []
    assert report["empty_required_fields"] == 0
    # Verify balanced difficulty inside every category (2 easy, 2 medium, 2 hard)
    for cat in VALID_CATEGORIES:
        cat_diffs = {d: sum(1 for r in records if r.category == cat and r.difficulty == d) for d in VALID_DIFFICULTIES}
        assert cat_diffs == {"easy": 2, "medium": 2, "hard": 2}, f"Unbalanced difficulty in {cat}: {cat_diffs}"


def test_csv_and_json_roundtrip_and_hash_parity():
    records = load_sample_questions()
    csv_bytes = records_to_csv_bytes(records)
    json_bytes = records_to_json_bytes(records)
    parsed_csv = parse_csv_bytes(csv_bytes)
    parsed_json = parse_json_bytes(json_bytes)
    assert len(parsed_csv) == len(records)
    assert len(parsed_json) == len(records)
    assert compute_dataset_hash(parsed_csv) == compute_dataset_hash(parsed_json)


def test_reject_empty_and_malformed_csv():
    with pytest.raises(DatasetValidationError, match="empty"):
        parse_csv_bytes(b"")

    with pytest.raises(DatasetValidationError, match="Missing required column"):
        parse_csv_bytes(b"id,text\n1,hello\n")

    bad_row = (
        b"question_id,category,prompt,expected_answer,evaluation_method,difficulty\n"
        b"Q1,InvalidCategory,What?,Ans,exact_match,easy\n"
    )
    with pytest.raises(DatasetValidationError, match="invalid category"):
        parse_csv_bytes(bad_row)

    dup_row = (
        b"question_id,category,prompt,expected_answer,evaluation_method,difficulty\n"
        b"Q1,Mathematics,1+1?,2,numeric_tolerance,easy\n"
        b"q1,Mathematics,2+2?,4,numeric_tolerance,easy\n"
    )
    with pytest.raises(DatasetValidationError, match="duplicate question_id"):
        parse_csv_bytes(dup_row)

    extra_col = (
        b"question_id,category,prompt,expected_answer,evaluation_method,difficulty\n"
        b"Q1,Mathematics,1+1?,2,numeric_tolerance,easy,EXTRA_BAD\n"
    )
    with pytest.raises(DatasetValidationError, match="Malformed CSV"):
        parse_csv_bytes(extra_col)

    bad_tol = (
        b"question_id,category,prompt,expected_answer,evaluation_method,difficulty,numeric_tolerance\n"
        b"Q1,Mathematics,1+1?,2,numeric_tolerance,easy,inf\n"
    )
    with pytest.raises(DatasetValidationError, match="finite number"):
        parse_csv_bytes(bad_tol)

    empty_prompt = (
        b"question_id,category,prompt,expected_answer,evaluation_method,difficulty\n"
        b"Q1,Mathematics,   ,2,numeric_tolerance,easy\n"
    )
    with pytest.raises(DatasetValidationError, match="prompt cannot be empty"):
        parse_csv_bytes(empty_prompt)


def test_reject_empty_and_malformed_json():
    with pytest.raises(DatasetValidationError, match="empty"):
        parse_json_bytes(b"   ")

    with pytest.raises(DatasetValidationError, match="Malformed JSON"):
        parse_json_bytes(b"{not valid json")

    with pytest.raises(DatasetValidationError, match="empty"):
        parse_json_bytes(b"[]")

    with pytest.raises(DatasetValidationError, match="array"):
        parse_json_bytes(b'{"wrong": 123}')

    # White-box regression: non-dict first element must raise DatasetValidationError (not AttributeError)
    with pytest.raises(DatasetValidationError, match="object/dictionary"):
        parse_json_bytes(b'[123, {"question_id": "Q1"}]')


def test_json_wrapper_object_and_utf8_bom_accepted():
    payload = {
        "questions": [
            {
                "question_id": "BOM-01",
                "category": "general knowledge",
                "prompt": "Capital of Japan?",
                "expected_answer": "Tokyo",
                "evaluation_method": "exact",
                "difficulty": "EASY",
                "keywords": "Tokyo",
            }
        ]
    }
    raw = b"\xef\xbb\xbf" + json.dumps(payload).encode("utf-8")
    parsed = parse_json_bytes(raw)
    assert len(parsed) == 1
    assert parsed[0].category == "General knowledge"
    assert parsed[0].evaluation_method == "exact_match"
    assert parsed[0].difficulty == "easy"


def test_sqlite_dataset_persistence_and_crud(temp_repo: DatabaseRepository):
    ds_id = temp_repo.create_dataset(
        name="Phase 03 Persistence Set",
        description="Custom test dataset",
        questions=[
            QuestionRecord(
                question_id="P3-01",
                category="Programming",
                prompt="Which Python keyword exits a loop?",
                expected_answer="break",
                evaluation_method="exact_match",
                difficulty="easy",
                keywords=["break"],
            )
        ],
    )
    loaded = temp_repo.get_dataset_questions(ds_id)
    assert len(loaded) == 1 and loaded[0]["question_id"] == "P3-01"

    temp_repo.update_question(
        loaded[0]["id"],
        {
            "question_id": "P3-01",
            "category": "Programming",
            "prompt": "Which Python keyword skips to the next loop iteration?",
            "expected_answer": "continue",
            "evaluation_method": "exact_match",
            "difficulty": "easy",
            "keywords": ["continue"],
            "numeric_tolerance": 0.0,
            "notes": "Updated in Phase 03 test",
        },
    )
    assert temp_repo.get_dataset_questions(ds_id)[0]["expected_answer"] == "continue"

    temp_repo.delete_dataset(ds_id)
    assert temp_repo.get_dataset(ds_id) is None
