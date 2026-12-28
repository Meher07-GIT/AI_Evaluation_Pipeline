# Independent Verification Engine (`v3.0.0`)

**Module:** `evaluation/verifier.py` + `evaluation/arithmetic.py`  
**Core Principle:** Evaluation works **with or without** an expected answer. Never fabricate correctness, accuracy, confidence, citations, or evidence.

---

## 1. Pipeline

```
QUESTION CLASSIFICATION
  -> MODEL RESPONSES (collected independently; no cross-model leakage)
  -> INDEPENDENT VERIFICATION (math / document / static code / reference / optional AI judge)
  -> MULTI-MODEL AGREEMENT ANALYSIS (separated from factual correctness)
  -> EXPLAINABLE RESULTS
```

## 2. Verification Methods

| Method | Expected Answer Needed? | Output Status | Honesty / Safety Guard |
|---|---|---|---|
| **Mathematical (AST safe parser)** | No (optional) | `Verified Correct`, `Verified Incorrect`, or `Reference Mismatch` | Strict AST allowlist (`+`, `-`, `*`, `/`, `//`, `%`, `**` capped ≤ 10, unary `+/-`), percentages (`20% of 150`, `15% off 200`), fractions (`3/4 of 80`). Zero `eval()`/`exec()`. Flags conflicting user references instead of penalizing the model. |
| **User-Provided Reference** | Yes | `Matches Provided Reference`, `Partial Match`, or `Unverified` | Checks negation/contradictions around expected phrases; accepts alternative answers; clearly notes reference agreement ≠ independent factual proof. |
| **Document-Based Evidence** | No | `Evidence Supported`, `Evidence Conflict`, `Partial Match`, or `Unverified` | Lightweight local lexical retrieval from uploaded `.docx` or pasted text (zero heavy embedding models). Quotes exact document name, heading/paragraph, or table row. Distinguishes document support from real-world truth. |
| **Programming (Static Analysis)** | No | `Verified Incorrect` (syntax error) or `Unverified` (syntax valid) | Safe Python `ast.parse()` check only + unsafe-call warnings (`eval`/`exec`/`__import__`). **Never executes AI-generated code on the host OS.** |
| **AI-as-a-Judge (Optional)** | No | `AI-Assessed` | User opt-in only with explicit request count. Anonymizes candidate label (`Response A`), wraps inputs in `<DATA>` anti-injection blocks, validates strict JSON 1–5 rubric, flags self-judging, labels output explicitly as AI-assisted judgment (not proven fact). |
| **General Knowledge (No Evidence)** | No | `Unverified` | Model assertions alone never count as external evidence. No fabricated citations. |

## 3. Multi-Model Agreement Analysis

Compares normalized responses across models to detect consensus, partial agreement, or disagreement. Whenever models agree without independent proof, the engine explicitly reports:

> `Models agree — correctness not independently verified.`

Majority agreement is **never** converted into an accuracy or confidence percentage.

## 4. Canonical Verification Statuses

1. `Verified Correct`
2. `Verified Incorrect`
3. `Partial Match`
4. `Matches Provided Reference`
5. `Reference Mismatch`
6. `Evidence Supported`
7. `Evidence Conflict`
8. `AI-Assessed`
9. `Unverified`
10. `Request Failed`

