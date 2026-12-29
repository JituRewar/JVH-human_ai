"""Safe, bounded deterministic tools for arithmetic, dates, counts, and literal checks.

Never uses eval() or executes arbitrary user-provided code.
"""

from __future__ import annotations

import ast
import operator
import re
from datetime import date
from typing import Any

_BIN_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_MONTHS: dict[str, int] = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}


def safe_eval_math(expr: str) -> float | int | None:
    """Safely evaluate a basic arithmetic expression using AST."""
    if not expr or len(expr) > 100:
        return None
    if not re.fullmatch(r"[\d\s+\-*/().%]+", expr):
        return None
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None

    def _eval(node: ast.AST) -> float | int:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 20:
                raise ValueError("exponent too large")
            return _BIN_OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](_eval(node.operand))
        raise ValueError("unsupported syntax")

    try:
        val = _eval(tree)
    except Exception:
        return None
    if isinstance(val, float) and val.is_integer():
        return int(val)
    return round(val, 6) if isinstance(val, float) else val


def count_letter(word: str, letter: str) -> int:
    return word.lower().count(letter.lower())


def count_words(text: str) -> int:
    return len(text.split())


def contains_exact_word(sentence: str, word: str) -> bool:
    return bool(re.search(rf"\b{re.escape(word)}\b", sentence, re.I))


def _parse_month_day(month_str: str, day_str: str, default_year: int = 2025) -> date | None:
    m = _MONTHS.get(month_str.lower())
    if not m:
        return None
    try:
        return date(default_year, m, int(day_str))
    except ValueError:
        return None


def try_deterministic_tool(user_text: str) -> dict[str, Any] | None:
    """Attempt to answer exact math/date/count/literal-condition questions deterministically."""
    s = user_text.strip()
    low = s.lower()

    # 1. Exact literal word check: "If the exact word 'apple' is in 'I ate a banana', reply YES; otherwise NO"
    m_cond = re.search(
        r"(?:exact\s+word|word)\s+['\"]([^'\"]+)['\"]\s+(?:is\s+)?(?:in|inside)\s+['\"]([^'\"]+)['\"]",
        s,
        re.I,
    )
    if m_cond:
        target, haystack = m_cond.group(1), m_cond.group(2)
        found = contains_exact_word(haystack, target)
        if re.search(r"\byes\b.*\bno\b", low):
            ans = "YES" if found else "NO"
        else:
            ans = (
                f"YES — the exact word '{target}' appears in that text."
                if found
                else f"NO — the exact word '{target}' does not appear in that text."
            )
        return {"tool": "literal_contains", "answer": ans}

    # 2. Letter / character count: "How many 'r's are in strawberry?" / "How many 's' letters are in 'Mississippi'?"
    m_char = re.search(
        r"how\s+many\s+['\"]([a-zA-Z])['\"]?(?:s|\s+letters?)?\s+(?:are\s+)?in\s+(?:the\s+word\s+)?['\"]?([a-zA-Z]+)['\"]?",
        s,
        re.I,
    )
    if m_char:
        ch, word = m_char.group(1), m_char.group(2)
        cnt = count_letter(word, ch)
        return {
            "tool": "char_count",
            "answer": f"There are {cnt} '{ch}' letters in '{word}'.",
        }

    # 3. Date difference: "How many days are between June 2 and June 10?"
    m_date = re.search(
        r"days?\s+(?:are\s+)?between\s+([a-zA-Z]+)\s+(\d{1,2})\s+and\s+([a-zA-Z]+)\s+(\d{1,2})",
        s,
        re.I,
    )
    if m_date:
        d1 = _parse_month_day(m_date.group(1), m_date.group(2))
        d2 = _parse_month_day(m_date.group(3), m_date.group(4))
        if d1 and d2:
            diff = abs((d2 - d1).days)
            return {
                "tool": "date_diff",
                "answer": f"There are {diff} days between {m_date.group(1).title()} {m_date.group(2)} and {m_date.group(3).title()} {m_date.group(4)}.",
            }

    # 4. Simple room-count word problem: "10 people. 3 leave and 2 enter. How many remain?"
    m_room = re.search(
        r"(\d+)\s+people.*?(\d+)\s+leave.*?(\d+)\s+enter.*?(?:how\s+many\s+remain|left)",
        low,
    )
    if m_room:
        start, left, entered = int(m_room.group(1)), int(m_room.group(2)), int(m_room.group(3))
        rem = start - left + entered
        return {
            "tool": "word_arithmetic",
            "answer": f"{rem} people remain ({start} - {left} + {entered} = {rem}).",
        }

    # 5. Direct arithmetic: "What is 14 * 7 - 12?" / "Calculate 17*6"
    m_math = re.search(r"(?:what\s+is|calculate|compute|solve|=)\s*([\d\s+\-*/().%]+)\??\s*$", low)
    if m_math:
        expr = m_math.group(1).strip()
        if any(op in expr for op in ("+", "-", "*", "/", "%")):
            val = safe_eval_math(expr)
            if val is not None:
                return {"tool": "math_eval", "answer": f"{val}"}

    # 6. Word count on quoted text
    m_wc = re.search(r"how\s+many\s+words\s+(?:are\s+)?in\s+['\"]([^'\"]+)['\"]", s, re.I)
    if m_wc:
        wc = count_words(m_wc.group(1))
        return {"tool": "word_count", "answer": f"There are {wc} words."}

    return None

