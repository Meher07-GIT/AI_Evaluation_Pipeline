"""Dataset loading, strict validation, CSV/JSON serialization, and hashing."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from config import (
    MAX_DATASET_ROWS,
    MAX_UPLOAD_FILE_BYTES,
    SAMPLE_CSV_PATH,
    SAMPLE_JSON_PATH,
    VALID_CATEGORIES,
    VALID_DIFFICULTIES,
    VALID_EVAL_METHODS,
)

REQUIRED_COLUMNS: List[str] = [
    "question_id",
    "category",
    "prompt",
    "expected_answer",
    "evaluation_method",
    "difficulty",
]


class DatasetValidationError(ValueError):
    """Raised when an uploaded or edited dataset fails validation."""

    def __init__(self, errors: Sequence[str]) -> None:
        self.errors = list(errors)
        super().__init__("\n".join(self.errors))


# Common column aliases mapped safely to canonical internal field names
COLUMN_ALIASES: Dict[str, str] = {
    "question_id": "question_id",
    "id": "question_id",
    "qid": "question_id",
    "prompt": "prompt",
    "question": "prompt",
    "input": "prompt",
    "text": "prompt",
    "expected_answer": "expected_answer",
    "answer": "expected_answer",
    "expected": "expected_answer",
    "reference": "expected_answer",
    "reference_answer": "expected_answer",
    "category": "category",
    "topic": "category",
    "evaluation_method": "evaluation_method",
    "method": "evaluation_method",
    "difficulty": "difficulty",
    "level": "difficulty",
    "keywords": "keywords",
    "accepted_answers": "accepted_answers",
    "alternatives": "accepted_answers",
    "numeric_tolerance": "numeric_tolerance",
    "tolerance": "numeric_tolerance",
    "notes": "notes",
}

MIN_REQUIRED_COLUMNS: List[str] = ["prompt", "expected_answer"]


@dataclass
class QuestionRecord:
    question_id: str
    category: str
    prompt: str
    expected_answer: str
    evaluation_method: str
    difficulty: str
    keywords: List[str] = field(default_factory=list)
    accepted_answers: List[str] = field(default_factory=list)
    numeric_tolerance: float = 0.0
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_flat_dict(self) -> Dict[str, Any]:
        return {
            "question_id": self.question_id,
            "category": self.category,
            "prompt": self.prompt,
            "expected_answer": self.expected_answer,
            "evaluation_method": self.evaluation_method,
            "difficulty": self.difficulty,
            "keywords": ", ".join(self.keywords),
            "accepted_answers": " | ".join(self.accepted_answers),
            "numeric_tolerance": self.numeric_tolerance,
            "notes": self.notes,
        }


def map_row_aliases(row: Dict[str, Any], custom_mapping: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Map raw CSV/JSON column headers to canonical schema keys."""
    mapped: Dict[str, Any] = {}
    for raw_k, val in row.items():
        if raw_k is None:
            continue
        k_clean = str(raw_k).strip()
        if custom_mapping and k_clean in custom_mapping:
            target = custom_mapping[k_clean]
            if target:
                mapped[target] = val
            continue
        target = COLUMN_ALIASES.get(k_clean.lower().replace(" ", "_"), k_clean)
        mapped[target] = val
    return mapped


def _parse_accepted_answers(raw: Any) -> List[str]:
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return []
    if isinstance(raw, list):
        return [str(a).strip() for a in raw if str(a).strip()]
    text = str(raw).strip()
    if not text:
        return []
    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(a).strip() for a in parsed if str(a).strip()]
        except json.JSONDecodeError:
            pass
    sep = "|" if "|" in text else ";"
    return [part.strip() for part in text.split(sep) if part.strip()]


def _parse_keywords(raw: Any) -> List[str]:
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return []
    if isinstance(raw, list):
        return [str(k).strip() for k in raw if str(k).strip()]
    text = str(raw).strip()
    if not text:
        return []
    # Support JSON list string or comma/semicolon-separated string
    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(k).strip() for k in parsed if str(k).strip()]
        except json.JSONDecodeError:
            pass
    sep = ";" if ";" in text and "," not in text else ","
    return [part.strip() for part in text.split(sep) if part.strip()]


def _normalize_category(value: str) -> Optional[str]:
    low = value.strip().lower()
    for cat in VALID_CATEGORIES:
        if cat.lower() == low:
            return cat
    return None


def _normalize_method(value: str) -> Optional[str]:
    low = value.strip().lower().replace(" ", "_").replace("-", "_")
    if low in VALID_EVAL_METHODS:
        return low
    aliases = {
        "exact": "exact_match",
        "numeric": "numeric_tolerance",
        "number": "numeric_tolerance",
        "keyword": "keyword_match",
        "keywords": "keyword_match",
        "similarity": "text_similarity",
        "manual": "manual_review",
    }
    return aliases.get(low)


def _normalize_difficulty(value: str) -> Optional[str]:
    low = value.strip().lower()
    return low if low in VALID_DIFFICULTIES else None


def validate_records(
    raw_records: Sequence[Dict[str, Any]],
    *,
    allow_aliases: bool = False,
    custom_mapping: Optional[Dict[str, str]] = None,
) -> List[QuestionRecord]:
    """Validate raw row dicts and return normalized `QuestionRecord` list.

    When `allow_aliases=True`, maps common headers (`question`, `input`, `answer`,
    `reference_answer`, etc.) and defaults optional fields (`question_id`, `category`,
    `difficulty`, `evaluation_method` via auto-recommendation).
    """
    if not raw_records:
        raise DatasetValidationError(["Dataset is empty. Provide at least 1 valid question."])

    errors: List[str] = []
    valid: List[QuestionRecord] = []
    seen_ids = set()

    if not isinstance(raw_records[0], dict):
        raise DatasetValidationError(["Row 1: Expected an object/dictionary record with required fields."])

    normalized_rows = (
        [map_row_aliases(r, custom_mapping) if isinstance(r, dict) else r for r in raw_records]
        if (allow_aliases or custom_mapping)
        else list(raw_records)
    )
    req_cols = MIN_REQUIRED_COLUMNS if (allow_aliases or custom_mapping) else REQUIRED_COLUMNS

    first_keys = {str(k).strip() for k in normalized_rows[0].keys()}
    missing_cols = [c for c in req_cols if c not in first_keys]
    if missing_cols:
        raise DatasetValidationError(
            [
                f"Missing required column(s)/field(s): {', '.join(missing_cols)}. "
                f"Expected: {', '.join(req_cols)}."
            ]
        )

    for idx, row in enumerate(normalized_rows, start=1):
        if not isinstance(row, dict):
            errors.append(f"Row {idx}: Expected an object/dictionary record.")
            continue

        def _get(col: str) -> str:
            val = row.get(col, "")
            if val is None or (isinstance(val, float) and math.isnan(val)):
                return ""
            return str(val).strip()

        qid = _get("question_id")
        if not qid and (allow_aliases or custom_mapping):
            qid = f"Q-{idx:02d}"
        cat_raw = _get("category")
        if not cat_raw and (allow_aliases or custom_mapping):
            cat_raw = "General knowledge"
        prompt = _get("prompt")
        expected = _get("expected_answer")
        method_raw = _get("evaluation_method")
        if not method_raw and (allow_aliases or custom_mapping):
            from evaluation.explain import recommend_method

            method_raw = recommend_method(expected, question=prompt)
        diff_raw = _get("difficulty")
        if not diff_raw and (allow_aliases or custom_mapping):
            diff_raw = "medium"

        row_errs: List[str] = []
        if not qid:
            row_errs.append("question_id is required")
        elif qid.lower() in seen_ids:
            row_errs.append(f"duplicate question_id '{qid}'")
        else:
            seen_ids.add(qid.lower())

        cat = _normalize_category(cat_raw)
        if not cat:
            row_errs.append(f"invalid category '{cat_raw}' (allowed: {', '.join(VALID_CATEGORIES)})")

        if not prompt:
            row_errs.append("prompt cannot be empty")

        if not expected:
            row_errs.append("expected_answer cannot be empty")

        method = _normalize_method(method_raw)
        if method_raw.strip().lower() == "auto":
            from evaluation.explain import recommend_method

            method = recommend_method(expected, question=prompt)
        if not method:
            row_errs.append(
                f"invalid evaluation_method '{method_raw}' (allowed: {', '.join(VALID_EVAL_METHODS)})"
            )

        difficulty = _normalize_difficulty(diff_raw)
        if not difficulty:
            row_errs.append(f"invalid difficulty '{diff_raw}' (allowed: {', '.join(VALID_DIFFICULTIES)})")

        tol_raw = row.get("numeric_tolerance", 0.0)
        tol = 0.0
        if tol_raw not in (None, "") and not (isinstance(tol_raw, float) and math.isnan(tol_raw)):
            try:
                tol = float(tol_raw)
                if not math.isfinite(tol) or tol < 0:
                    row_errs.append("numeric_tolerance must be a finite number >= 0")
            except (TypeError, ValueError):
                row_errs.append(f"invalid numeric_tolerance '{tol_raw}' (must be a number)")

        if row_errs:
            errors.append(f"Row {idx} ({qid or 'no-id'}): " + "; ".join(row_errs))
            if len(errors) >= 20:
                errors.append("...more errors truncated. Fix the issues above and re-upload.")
                break
            continue

        valid.append(
            QuestionRecord(
                question_id=qid,
                category=cat,  # type: ignore[arg-type]
                prompt=prompt,
                expected_answer=expected,
                evaluation_method=method,  # type: ignore[arg-type]
                difficulty=difficulty,  # type: ignore[arg-type]
                keywords=_parse_keywords(row.get("keywords")),
                accepted_answers=_parse_accepted_answers(row.get("accepted_answers")),
                numeric_tolerance=tol,
                notes=_get("notes"),
            )
        )

    if errors:
        raise DatasetValidationError(errors)

    return valid


def parse_csv_bytes(
    data: bytes,
    *,
    allow_aliases: bool = False,
    custom_mapping: Optional[Dict[str, str]] = None,
) -> List[QuestionRecord]:
    """Decode, parse, and validate uploaded CSV bytes."""
    if not data or not data.strip():
        raise DatasetValidationError(["Uploaded CSV file is empty."])
    if len(data) > MAX_UPLOAD_FILE_BYTES:
        mb = MAX_UPLOAD_FILE_BYTES / (1024 * 1024)
        raise DatasetValidationError([f"Uploaded CSV file exceeds the {mb:.0f} MB security limit."])
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DatasetValidationError([f"CSV encoding error: expected UTF-8 text ({exc})."]) from exc

    try:
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise DatasetValidationError(["CSV file has no header row."])
        rows: List[Dict[str, Any]] = []
        for idx, row in enumerate(reader, start=1):
            if None in row and row[None]:
                raise DatasetValidationError(
                    [f"Row {idx}: Malformed CSV row has more columns than header ({len(reader.fieldnames)} expected)."]
                )
            rows.append({k.strip(): v for k, v in row.items() if k is not None})
            if len(rows) > MAX_DATASET_ROWS:
                raise DatasetValidationError([f"CSV exceeds maximum allowed dataset limit of {MAX_DATASET_ROWS} rows."])
    except csv.Error as exc:
        raise DatasetValidationError([f"Malformed CSV syntax: {exc}"]) from exc

    return validate_records(rows, allow_aliases=allow_aliases, custom_mapping=custom_mapping)


def parse_json_bytes(
    data: bytes,
    *,
    allow_aliases: bool = False,
    custom_mapping: Optional[Dict[str, str]] = None,
) -> List[QuestionRecord]:
    """Decode, parse, and validate uploaded JSON bytes."""
    if not data or not data.strip():
        raise DatasetValidationError(["Uploaded JSON file is empty."])
    if len(data) > MAX_UPLOAD_FILE_BYTES:
        mb = MAX_UPLOAD_FILE_BYTES / (1024 * 1024)
        raise DatasetValidationError([f"Uploaded JSON file exceeds the {mb:.0f} MB security limit."])
    try:
        text = data.decode("utf-8-sig")
        payload = json.loads(text)
    except UnicodeDecodeError as exc:
        raise DatasetValidationError([f"JSON encoding error: expected UTF-8 text ({exc})."]) from exc
    except json.JSONDecodeError as exc:
        raise DatasetValidationError([f"Malformed JSON syntax at line {exc.lineno}, column {exc.colno}: {exc.msg}"]) from exc

    if isinstance(payload, dict) and isinstance(payload.get("questions"), list):
        records = payload["questions"]
    elif isinstance(payload, list):
        records = payload
    else:
        raise DatasetValidationError(
            ["JSON must be an array of question objects or an object containing a 'questions' list."]
        )

    if len(records) > MAX_DATASET_ROWS:
        raise DatasetValidationError([f"JSON dataset exceeds maximum allowed limit of {MAX_DATASET_ROWS} rows."])
    return validate_records(records, allow_aliases=allow_aliases, custom_mapping=custom_mapping)


def load_sample_questions(path: Optional[Path] = None) -> List[QuestionRecord]:
    """Load the built-in 36-question sample dataset from JSON."""
    target = path or SAMPLE_JSON_PATH
    return parse_json_bytes(target.read_bytes())


def records_to_json_bytes(records: Sequence[Union[QuestionRecord, Dict[str, Any]]]) -> bytes:
    """Serialize question records to formatted UTF-8 JSON bytes."""
    data = [r.to_dict() if isinstance(r, QuestionRecord) else dict(r) for r in records]
    return json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")


def records_to_csv_bytes(records: Sequence[Union[QuestionRecord, Dict[str, Any]]]) -> bytes:
    """Serialize question records to UTF-8 CSV bytes."""
    rows = []
    for r in records:
        if isinstance(r, QuestionRecord):
            rows.append(r.to_flat_dict())
        else:
            kw = r.get("keywords", [])
            rows.append(
                {
                    "question_id": r.get("question_id", ""),
                    "category": r.get("category", ""),
                    "prompt": r.get("prompt", ""),
                    "expected_answer": r.get("expected_answer", ""),
                    "evaluation_method": r.get("evaluation_method", ""),
                    "difficulty": r.get("difficulty", ""),
                    "keywords": ", ".join(kw) if isinstance(kw, list) else str(kw or ""),
                    "numeric_tolerance": r.get("numeric_tolerance", 0.0),
                    "notes": r.get("notes", ""),
                }
            )
    import pandas as pd
    from config import sanitize_dataframe_for_csv

    df = sanitize_dataframe_for_csv(pd.DataFrame(rows))
    return df.to_csv(index=False).encode("utf-8")


def compute_dataset_hash(records: Sequence[Union[QuestionRecord, Dict[str, Any]]]) -> str:
    """Return a deterministic SHA-256 hash of a dataset's canonical content for reproducibility."""
    canonical = []
    for r in sorted(
        (r.to_dict() if isinstance(r, QuestionRecord) else dict(r) for r in records),
        key=lambda item: str(item.get("question_id", "")),
    ):
        canonical.append(
            {
                "question_id": r.get("question_id", ""),
                "category": r.get("category", ""),
                "prompt": r.get("prompt", ""),
                "expected_answer": r.get("expected_answer", ""),
                "evaluation_method": r.get("evaluation_method", ""),
                "difficulty": r.get("difficulty", ""),
                "keywords": r.get("keywords", []),
                "numeric_tolerance": float(r.get("numeric_tolerance", 0.0) or 0.0),
            }
        )
    blob = json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def ensure_sample_csv(json_path: Path = SAMPLE_JSON_PATH, csv_path: Path = SAMPLE_CSV_PATH) -> Path:
    """Generate `datasets/sample_questions.csv` from the canonical JSON file."""
    records = load_sample_questions(json_path)
    csv_path.write_bytes(records_to_csv_bytes(records))
    return csv_path


def audit_dataset(records: Sequence[Union[QuestionRecord, Dict[str, Any]]]) -> Dict[str, Any]:
    """Return structural quality stats for a validated dataset."""
    dicts = [r.to_dict() if isinstance(r, QuestionRecord) else dict(r) for r in records]
    categories = Counter(d.get("category", "") for d in dicts)
    difficulties = Counter(d.get("difficulty", "") for d in dicts)
    methods = Counter(d.get("evaluation_method", "") for d in dicts)
    norm_prompts = Counter(str(d.get("prompt", "")).strip().lower() for d in dicts)
    dup_prompts = [p for p, c in norm_prompts.items() if c > 1]
    id_lower = Counter(str(d.get("question_id", "")).strip().lower() for d in dicts)
    dup_ids = [qid for qid, c in id_lower.items() if c > 1]
    empty_fields = sum(
        1
        for d in dicts
        if any(not str(d.get(k, "")).strip() for k in REQUIRED_COLUMNS)
    )
    return {
        "total_questions": len(dicts),
        "categories": dict(sorted(categories.items())),
        "difficulties": dict(sorted(difficulties.items())),
        "methods": dict(sorted(methods.items())),
        "duplicate_ids": dup_ids,
        "duplicate_prompts": dup_prompts,
        "empty_required_fields": empty_fields,
        "content_hash": compute_dataset_hash(dicts),
    }

