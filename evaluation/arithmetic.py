"""Safe deterministic math parser (arithmetic, percentages, fractions) and reference validator.

Uses Python's `ast` module with a strict operator allowlist.
NEVER calls `eval()` or `exec()` on user or model input.
"""

from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import dataclass
from typing import Callable, Dict, Optional, Tuple

from evaluation.metrics import extract_numbers

MAX_EXPR_LENGTH = 80
MAX_AST_NODES = 32
MAX_ABS_VALUE = 1e12
MAX_EXPONENT = 10

_BIN_OPS: Dict[type, Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: Dict[type, Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_EXPR_CANDIDATE_RE = re.compile(
    r"(?:what\s+is|calculate|compute|evaluate|solve|find)?\s*[:=]?\s*"
    r"([\(\)\d\s\.\+\-\*/×÷\^]+?)\s*(?:=\s*\?|\?|$|\.\s*(?:reply|give|output|return|answer|round))",
    re.IGNORECASE,
)
_PCT_OF_RE = re.compile(r"(?:what\s+is\s+)?(-?\d+(?:\.\d+)?)\s*%\s+of\s+(-?\d+(?:,\d{3})*(?:\.\d+)?)", re.IGNORECASE)
_PCT_OFF_RE = re.compile(r"(?:what\s+is\s+)?(-?\d+(?:\.\d+)?)\s*%\s+(?:off|discount\s+on)\s+(-?\d+(?:,\d{3})*(?:\.\d+)?)", re.IGNORECASE)
_PCT_MORE_RE = re.compile(r"(?:increase|add)\s+(-?\d+(?:,\d{3})*(?:\.\d+)?)\s+by\s+(-?\d+(?:\.\d+)?)\s*%", re.IGNORECASE)
_FRAC_OF_RE = re.compile(r"(?:what\s+is\s+)?(-?\d+)\s*/\s*(\d+)\s+of\s+(-?\d+(?:,\d{3})*(?:\.\d+)?)", re.IGNORECASE)
_HAS_OPERATOR_RE = re.compile(r"[\+\-\*/×÷\^]")
_SAFE_CHARS_RE = re.compile(r"^[\d\s\.\+\-\*/\(\)]+$")
_ONLY_ARITH_WORD_CHECK = re.compile(
    r"\b(?:area|circle|radius|probability|bag|balls|sequence|next|sum\s+of|first|sheep|years|miles|speed|x\b|y\b)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ReferenceCheckResult:
    status: str  # verified | mismatch | unverified
    expression: Optional[str] = None
    calculated_value: Optional[float] = None
    expected_value: Optional[float] = None
    explanation: str = ""


def _safe_eval_node(node: ast.AST, counter: list[int]) -> float:
    counter[0] += 1
    if counter[0] > MAX_AST_NODES:
        raise ValueError("Expression is too complex.")

    if isinstance(node, ast.Expression):
        return _safe_eval_node(node.body, counter)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("Unsupported literal type.")
        val = float(node.value)
        if not math.isfinite(val) or abs(val) > MAX_ABS_VALUE:
            raise ValueError("Numeric literal out of safe range.")
        return val

    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        val = _UNARY_OPS[type(node.op)](_safe_eval_node(node.operand, counter))
        if not math.isfinite(val) or abs(val) > MAX_ABS_VALUE:
            raise ValueError("Result out of safe range.")
        return val

    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _safe_eval_node(node.left, counter)
        right = _safe_eval_node(node.right, counter)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            raise ValueError("Exponent exceeds safe limit.")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ValueError("Division by zero.")
        val = float(_BIN_OPS[type(node.op)](left, right))
        if not math.isfinite(val) or abs(val) > MAX_ABS_VALUE:
            raise ValueError("Result out of safe range.")
        return val

    raise ValueError("Disallowed expression element.")


def format_clean_number(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.6f}".rstrip("0").rstrip(".")


def _normalize_expr(raw: str) -> str:
    s = str(raw or "").strip()
    s = s.replace("\u2212", "-").replace("\u2013", "-").replace("×", "*").replace("÷", "/")
    s = s.replace("^", "**")
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)
    return s.strip()


def safe_calculate(expression: str) -> Optional[float]:
    norm = _normalize_expr(expression)
    if not norm or len(norm) > MAX_EXPR_LENGTH:
        return None
    if not _SAFE_CHARS_RE.match(norm):
        return None
    if not _HAS_OPERATOR_RE.search(norm):
        return None
    try:
        tree = ast.parse(norm, mode="eval")
        val = _safe_eval_node(tree, [0])
        return val if math.isfinite(val) else None
    except Exception:
        return None


def extract_arithmetic_expression(prompt: str) -> Optional[str]:
    text = str(prompt or "").strip()
    if not text or len(text) > 220:
        return None
    if _ONLY_ARITH_WORD_CHECK.search(text):
        return None

    m_pct_of = _PCT_OF_RE.search(text)
    if m_pct_of:
        return f"({m_pct_of.group(1)} / 100) * {m_pct_of.group(2).replace(',', '')}"

    m_pct_off = _PCT_OFF_RE.search(text)
    if m_pct_off:
        return f"{m_pct_off.group(2).replace(',', '')} * (1 - {m_pct_off.group(1)} / 100)"

    m_pct_more = _PCT_MORE_RE.search(text)
    if m_pct_more:
        return f"{m_pct_more.group(1).replace(',', '')} * (1 + {m_pct_more.group(2)} / 100)"

    m_frac_of = _FRAC_OF_RE.search(text)
    if m_frac_of and int(m_frac_of.group(2)) != 0:
        return f"({m_frac_of.group(1)} / {m_frac_of.group(2)}) * {m_frac_of.group(3).replace(',', '')}"

    direct = _normalize_expr(text.rstrip("?.=").strip())
    if _SAFE_CHARS_RE.match(direct) and _HAS_OPERATOR_RE.search(direct):
        return direct

    for match in _EXPR_CANDIDATE_RE.finditer(text):
        cand = _normalize_expr(match.group(1))
        if cand and _SAFE_CHARS_RE.match(cand) and _HAS_OPERATOR_RE.search(cand):
            return cand
    return None


def solve_math_question(prompt: str) -> Tuple[Optional[str], Optional[float]]:
    expr = extract_arithmetic_expression(prompt)
    if not expr:
        return None, None
    val = safe_calculate(expr)
    if val is None:
        return None, None
    return expr, val


def verify_reference_answer(
    prompt: str,
    expected_answer: str,
    *,
    tolerance: float = 0.0,
) -> ReferenceCheckResult:
    expr, calc = solve_math_question(prompt)
    if not expr or calc is None:
        return ReferenceCheckResult(
            status="unverified",
            explanation="Expected answer is user-provided and cannot be independently verified by deterministic math.",
        )

    exp_nums = extract_numbers(str(expected_answer or ""))
    if not exp_nums:
        return ReferenceCheckResult(
            status="unverified",
            expression=expr,
            calculated_value=calc,
            explanation=(
                f"Detected math expression `{expr}` = {format_clean_number(calc)}, "
                "but the entered expected answer is not numeric."
            ),
        )

    exp_val = exp_nums[0]
    tol = max(0.0, float(tolerance or 0.0)) + 1e-6
    if abs(exp_val - calc) <= tol:
        return ReferenceCheckResult(
            status="verified",
            expression=expr,
            calculated_value=calc,
            expected_value=exp_val,
            explanation=f"Verified calculation: `{expr}` = {format_clean_number(calc)} (matches expected answer).",
        )

    return ReferenceCheckResult(
        status="mismatch",
        expression=expr,
        calculated_value=calc,
        expected_value=exp_val,
        explanation=(
            f"Reference mismatch: entered expected answer is {format_clean_number(exp_val)}, "
            f"but `{expr}` evaluates to {format_clean_number(calc)}."
        ),
    )
