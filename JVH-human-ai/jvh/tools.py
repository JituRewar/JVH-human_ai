"""Safe, bounded, context-aware deterministic tools for JVH Human AI (Phase 16).

Design principles:
- Never uses eval(), exec(), shell execution, or arbitrary generated Python code.
- Explicit typed `ToolContract` and `ToolRegistry` (pure read-only deterministic tools).
- `RunContext` split from LLM-visible content, 3-way `ToolGuardrail` (`allow`/`reject`/`raise`),
  and idempotency key support for state-modifying tools if ever added.
- Exact `Decimal` / `Fraction` AST arithmetic with strict length, depth, node, size, and exponent bounds.
- Explicit-year, leap-year, cross-year, invalid-date, and ambiguity-aware calendar tools via `jvh.temporal`.
- Context-aware tool routing respects Phase 09 intent, Phase 14 writing tasks, quotes, code tasks,
  conceptual questions, and hypotheticals.
"""

from __future__ import annotations

import ast
import operator
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, DivisionByZero, InvalidOperation, ROUND_HALF_UP
from enum import Enum
from typing import Any

from .temporal import (
    ClockProvider,
    _MONTHS,
    add_days_to_date,
    build_valid_date,
    calendar_days_between,
    convert_timezone,
    format_day_unit,
    is_leap_year,
    parse_explicit_date_token,
    resolve_timezone,
    weekday_of_date,
)

# ---------------------------------------------------------------------------
# Resource Limits (Task 10)
# ---------------------------------------------------------------------------

MAX_EXPR_LENGTH = 120
MAX_AST_NODES = 64
MAX_AST_DEPTH = 12
MAX_EXPONENT = 20
MAX_NUMBER_DIGITS = 30
MAX_DECIMAL_MAGNITUDE = Decimal("1e30")


# ---------------------------------------------------------------------------
# Typed Tool Contracts, RunContext & Guardrail (Task 12 / FEAT-120..124)
# ---------------------------------------------------------------------------


class SideEffectClass(str, Enum):
    PURE_READ_ONLY = "pure_read_only"
    STATE_MUTATING = "state_mutating"


class GuardrailAction(str, Enum):
    ALLOW = "allow"
    REJECT = "reject"
    RAISE = "raise"


@dataclass(frozen=True)
class RunContext:
    """Internal execution context — NEVER blindly injected into LLM-visible prompts."""

    user_id: str = ""
    profile_id: str = ""
    conversation_id: str = ""
    turn_id: str = ""
    timezone_name: str = "UTC"
    authorized_scopes: tuple[str, ...] = ("deterministic_tools",)
    clock: ClockProvider | None = None

    def idempotency_key(self, action: str) -> str:
        return f"{self.conversation_id}:{self.turn_id}:{action}"


@dataclass(frozen=True)
class ToolContract:
    tool_id: str
    purpose: str
    input_schema: dict[str, str]
    output_schema: dict[str, str]
    required_auth: str = "none"
    supported_operations: tuple[str, ...] = ()
    validation_rules: tuple[str, ...] = ()
    resource_limits: dict[str, Any] = field(default_factory=dict)
    error_behavior: str = "return_explicit_error_message"
    side_effect_class: SideEffectClass = SideEffectClass.PURE_READ_ONLY
    replay_safe: bool = True
    requires_confirmation: bool = False


class ToolGuardrailError(PermissionError):
    """Raised when a tool invocation violates authorization or contract guardrails."""


def evaluate_tool_guardrail(
    contract: ToolContract,
    run_context: RunContext | None,
    *,
    raise_on_violation: bool = False,
) -> GuardrailAction:
    """3-way ToolGuardrail (`allow` / `reject` / `raise`)."""
    if contract.side_effect_class == SideEffectClass.STATE_MUTATING:
        if run_context is None or contract.required_auth not in run_context.authorized_scopes:
            if raise_on_violation:
                raise ToolGuardrailError(f"Unauthorized side-effecting tool: {contract.tool_id}")
            return GuardrailAction.REJECT
    if contract.required_auth != "none":
        if run_context is None or contract.required_auth not in run_context.authorized_scopes:
            if raise_on_violation:
                raise ToolGuardrailError(f"Missing required auth '{contract.required_auth}' for {contract.tool_id}")
            return GuardrailAction.REJECT
    return GuardrailAction.ALLOW


TOOL_REGISTRY: dict[str, ToolContract] = {
    "math_eval": ToolContract(
        tool_id="math_eval",
        purpose="Evaluate safe bounded arithmetic expressions using Decimal AST evaluation.",
        input_schema={"expression": "str"},
        output_schema={"tool": "str", "answer": "str", "exact_value": "str|None", "status": "str"},
        supported_operations=("+", "-", "*", "/", "//", "%", "**", "percent_of", "ratio"),
        validation_rules=("allowlisted_chars", "max_length", "max_ast_nodes", "max_ast_depth", "max_exponent"),
        resource_limits={
            "max_expr_length": MAX_EXPR_LENGTH,
            "max_ast_nodes": MAX_AST_NODES,
            "max_ast_depth": MAX_AST_DEPTH,
            "max_exponent": MAX_EXPONENT,
            "max_digits": MAX_NUMBER_DIGITS,
        },
        side_effect_class=SideEffectClass.PURE_READ_ONLY,
        replay_safe=True,
    ),
    "unit_convert": ToolContract(
        tool_id="unit_convert",
        purpose="Deterministic conversion between common length, mass, and temperature units.",
        input_schema={"value": "Decimal", "from_unit": "str", "to_unit": "str"},
        output_schema={"tool": "str", "answer": "str", "exact_value": "str", "status": "str"},
        supported_operations=("km<->m", "km<->miles", "kg<->g", "kg<->lbs", "c<->f"),
        side_effect_class=SideEffectClass.PURE_READ_ONLY,
        replay_safe=True,
    ),
    "date_diff": ToolContract(
        tool_id="date_diff",
        purpose="Exact calendar-day difference with explicit year propagation and leap-year accuracy.",
        input_schema={"start_date": "date", "end_date": "date"},
        output_schema={"tool": "str", "answer": "str", "exact_value": "str|None", "status": "str"},
        supported_operations=("days_between", "days_until", "weekday", "add_days", "tz_convert"),
        validation_rules=("valid_gregorian_date", "clarify_missing_year"),
        side_effect_class=SideEffectClass.PURE_READ_ONLY,
        replay_safe=True,
    ),
    "char_count": ToolContract(
        tool_id="char_count",
        purpose="Count occurrences of a character inside a target word.",
        input_schema={"word": "str", "letter": "str"},
        output_schema={"tool": "str", "answer": "str", "exact_value": "str", "status": "str"},
        side_effect_class=SideEffectClass.PURE_READ_ONLY,
        replay_safe=True,
    ),
    "word_count": ToolContract(
        tool_id="word_count",
        purpose="Count whitespace-separated words in quoted text.",
        input_schema={"text": "str"},
        output_schema={"tool": "str", "answer": "str", "exact_value": "str", "status": "str"},
        side_effect_class=SideEffectClass.PURE_READ_ONLY,
        replay_safe=True,
    ),
    "literal_contains": ToolContract(
        tool_id="literal_contains",
        purpose="Check exact word presence in quoted text.",
        input_schema={"word": "str", "sentence": "str"},
        output_schema={"tool": "str", "answer": "str", "exact_value": "str", "status": "str"},
        side_effect_class=SideEffectClass.PURE_READ_ONLY,
        replay_safe=True,
    ),
    "word_arithmetic": ToolContract(
        tool_id="word_arithmetic",
        purpose="Solve bounded room-count word problems deterministically.",
        input_schema={"start": "int", "left": "int", "entered": "int"},
        output_schema={"tool": "str", "answer": "str", "exact_value": "str", "status": "str"},
        side_effect_class=SideEffectClass.PURE_READ_ONLY,
        replay_safe=True,
    ),
}


# ---------------------------------------------------------------------------
# Safe Decimal AST Arithmetic Evaluator (Task 10)
# ---------------------------------------------------------------------------

_DECIMAL_BIN_OPS: dict[type[ast.operator], Any] = {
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


def _format_decimal(val: Decimal) -> str:
    """Format a Decimal cleanly without trailing zeros or silent truncation to zero."""
    if val == 0:
        return "0"
    if val == val.to_integral_value():
        return str(int(val))
    quant = val.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    if quant == 0:
        # Preserve small non-zero values rather than silently rounding to "0" (P16-02).
        norm = val.normalize()
        text = format(norm, "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or format(norm, "e")
    text = format(quant.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def safe_eval_math_detailed(expr: str) -> tuple[Decimal | None, str | None]:
    """Safely evaluate arithmetic using constrained AST + Decimal arithmetic.

    Returns `(value, error_reason)`. Exactly one of them is non-None on valid/invalid input.
    """
    raw = (expr or "").strip()
    if not raw:
        return None, "Empty mathematical expression."
    if len(raw) > MAX_EXPR_LENGTH:
        return None, f"Expression exceeds maximum length of {MAX_EXPR_LENGTH} characters."
    if not re.fullmatch(r"[\d\s+\-*/().%,]+", raw):
        return None, "Expression contains unsupported characters or symbols."
    # Reject accidental comma-tuples (only strip thousands separators like 1,000)
    cleaned = re.sub(r"(?<=\d),(?=\d{3}\b)", "", raw)
    if "," in cleaned:
        return None, "Malformed expression (unexpected comma)."

    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError:
        return None, "Malformed mathematical expression."

    node_count = 0

    def _eval(node: ast.AST, depth: int) -> Decimal:
        nonlocal node_count
        node_count += 1
        if node_count > MAX_AST_NODES:
            raise ValueError(f"Expression complexity exceeds limit ({MAX_AST_NODES} nodes).")
        if depth > MAX_AST_DEPTH:
            raise ValueError(f"Expression nesting exceeds limit ({MAX_AST_DEPTH} levels).")

        if isinstance(node, ast.Expression):
            return _eval(node.body, depth + 1)

        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            s_val = str(node.value)
            digits_only = re.sub(r"[^0-9]", "", s_val)
            if len(digits_only) > MAX_NUMBER_DIGITS:
                raise ValueError(f"Number exceeds maximum digit limit ({MAX_NUMBER_DIGITS}).")
            d = Decimal(s_val)
            if abs(d) > MAX_DECIMAL_MAGNITUDE:
                raise ValueError("Number exceeds safe magnitude limit.")
            return d

        if isinstance(node, ast.BinOp) and type(node.op) in _DECIMAL_BIN_OPS:
            left = _eval(node.left, depth + 1)
            right = _eval(node.right, depth + 1)
            if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
                raise ZeroDivisionError("Cannot divide by zero.")
            if isinstance(node.op, ast.Pow):
                if right != right.to_integral_value():
                    raise ValueError("Fractional exponents are not supported in safe arithmetic.")
                if abs(right) > MAX_EXPONENT:
                    raise ValueError(f"Exponent {int(right)} exceeds safe limit (±{MAX_EXPONENT}).")
                if abs(left) > Decimal("1000000") and abs(right) > 6:
                    raise ValueError("Power result would exceed safe magnitude limit.")
                if left == 0 and right == 0:
                    raise ValueError("0 ** 0 is undefined.")
                res = left ** int(right)
            elif isinstance(node.op, ast.FloorDiv):
                res = left // right
            elif isinstance(node.op, ast.Mod):
                res = left % right
            else:
                res = _DECIMAL_BIN_OPS[type(node.op)](left, right)
            if abs(res) > MAX_DECIMAL_MAGNITUDE:
                raise ValueError("Result exceeds safe magnitude limit.")
            return res

        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](_eval(node.operand, depth + 1))

        raise ValueError("Unsupported syntax in mathematical expression.")

    try:
        val = _eval(tree, 0)
    except ZeroDivisionError:
        return None, "Division by zero is undefined."
    except (ValueError, InvalidOperation, DivisionByZero, OverflowError) as exc:
        return None, str(exc) or "Invalid mathematical operation."
    return val, None


def safe_eval_math(expr: str) -> float | int | None:
    """Backward-compatible wrapper returning `int | float | None`."""
    val, err = safe_eval_math_detailed(expr)
    if err is not None or val is None:
        return None
    if val == val.to_integral_value():
        return int(val)
    return round(float(val), 6)


def count_letter(word: str, letter: str) -> int:
    return word.lower().count(letter.lower())


def count_words(text: str) -> int:
    return len(text.split())


def contains_exact_word(sentence: str, word: str) -> bool:
    return bool(re.search(rf"\b{re.escape(word)}\b", sentence, re.I))


def _convert_units(value: Decimal, from_u: str, to_u: str) -> tuple[Decimal | None, str | None]:
    f = from_u.lower().rstrip("s")
    t = to_u.lower().rstrip("s")
    aliases = {
        "kilometer": "km", "kilometre": "km", "km": "km",
        "meter": "m", "metre": "m", "m": "m",
        "mile": "mi", "mi": "mi",
        "kilogram": "kg", "kg": "kg",
        "gram": "g", "g": "g",
        "pound": "lb", "lb": "lb",
        "c": "c", "celsius": "c",
        "f": "f", "fahrenheit": "f",
    }
    fu, tu = aliases.get(f, f), aliases.get(t, t)
    if fu == tu:
        return value, None
    factors: dict[tuple[str, str], Decimal] = {
        ("km", "m"): Decimal("1000"),
        ("m", "km"): Decimal("0.001"),
        ("km", "mi"): Decimal("0.621371"),
        ("mi", "km"): Decimal("1.60934"),
        ("kg", "g"): Decimal("1000"),
        ("g", "kg"): Decimal("0.001"),
        ("kg", "lb"): Decimal("2.20462"),
        ("lb", "kg"): Decimal("0.453592"),
    }
    if (fu, tu) in factors:
        return value * factors[(fu, tu)], None
    if (fu, tu) == ("c", "f"):
        return (value * Decimal("9") / Decimal("5")) + Decimal("32"), None
    if (fu, tu) == ("f", "c"):
        return (value - Decimal("32")) * Decimal("5") / Decimal("9"), None
    return None, f"Unsupported unit conversion: {from_u} to {to_u}."


# ---------------------------------------------------------------------------
# Context-Aware Tool Suppression Guards (Task 11)
# ---------------------------------------------------------------------------

_CONCEPTUAL_EXPLAIN_RE = re.compile(
    r"(?i)(?:^\s*(?:don'?t|do\s+not)\s+(?:solve|calculate|compute|evaluate|answer)\b|"
    r"\b(?:explain\s+(?:why|how)|just\s+explain|without\s+solving|don'?t\s+solve|do\s+not\s+solve)\b|"
    r"\bwhy\s+(?:does|do)\s+(?:multiplication|division|addition|subtraction|precedence|pemdas|bodmas)\b)"
)
_WRITING_OR_QUOTE_RE = re.compile(
    r"(?i)(?:\b(?:correct|fix|proofread|check|polish|rewrite|rephrase|edit|translate|summarize)\s+"
    r"(?:the\s+)?(?:grammar|spelling|sentence|text|phrase|punctuation|quote|following)\b|"
    r"\bgrammar\s+of\s*:|\btranslate\s*:|\brewrite\s*:|\bquote\s*:|"
    r"\bcorrect\s+the\s+grammar\s+of\b|"
    r"\bhow\s+do\s+you\s+say\s+['\"][^'\"]+['\"]\s+in\b|"
    r"\bwhat\s+does\s+['\"][^'\"]+['\"]\s+mean\b)"
)
_PROGRAMMING_TASK_RE = re.compile(
    r"(?i)(?:\b(?:write|create|implement|code|show|give\s+me)\s+(?:a|an|the)?\s*"
    r"(?:python|js|javascript|java|c\+\+|go|rust|sql|bash)?\s*"
    r"(?:function|script|program|code|snippet|algorithm|class|method|regex)\b|"
    r"\bdef\s+\w+\s*\(|\bfunction\s+\w+\s*\()"
)
_HYPOTHETICAL_EXAMPLE_RE = re.compile(
    r"(?i)(?:\b(?:imagine|suppose|pretend|for\s+example|as\s+an\s+example|in\s+a\s+story|hypothetical(?:ly)?)\b)"
)


def should_suppress_deterministic_tool(
    user_text: str,
    *,
    route_decision: Any = None,
    dialogue_state: Any = None,
    writing_contract: Any = None,
) -> tuple[bool, str]:
    """Return `(suppress, reason)` when user intent is NOT a direct deterministic tool request."""
    s = (user_text or "").strip()
    if writing_contract is not None:
        return True, "writing_task_contract_active"
    if route_decision is not None:
        pm = getattr(route_decision, "primary_mode", "")
        if pm in ("grammar_edit", "rewrite", "translation", "creative_writing", "writing_coach", "summarize"):
            return True, f"route_mode:{pm}"
        if getattr(route_decision, "is_grief_sensitive", False):
            return True, "grief_sensitive_turn"

    if _WRITING_OR_QUOTE_RE.search(s):
        return True, "writing_or_grammar_correction"
    if _PROGRAMMING_TASK_RE.search(s):
        return True, "programming_task"
    if _CONCEPTUAL_EXPLAIN_RE.search(s):
        return True, "conceptual_or_no_solve_instruction"
    if _HYPOTHETICAL_EXAMPLE_RE.search(s):
        return True, "hypothetical_or_example"
    return False, ""


# ---------------------------------------------------------------------------
# Date-Query Parsing Helper (Task 9 / IND-06 Fix)
# ---------------------------------------------------------------------------

_MONTH_NAMES_RE = r"(?:january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sept|sep|october|oct|november|nov|december|dec)"
_DATE_SPAN_RE = rf"({_MONTH_NAMES_RE}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:\s*,?\s*\d{{4}})?|\d{{4}}-\d{{1,2}}-\d{{1,2}}|\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH_NAMES_RE}(?:\s*,?\s*\d{{4}})?)"


def _resolve_date_pair_tool(s: str) -> dict[str, Any] | None:
    """Parse English & Hinglish date-difference questions with explicit-year propagation."""
    # EN: "How many days are between February 28 and March 1, 2024?"
    # Also: "How many days between 2024-02-28 and 2024-03-01?"
    m = re.search(
        rf"days?\s+(?:are\s+)?between\s+{_DATE_SPAN_RE}\s+and\s+{_DATE_SPAN_RE}",
        s,
        re.I,
    )
    if not m:
        # Hinglish: "2024 ke February 28 se March 1 tak kitne din hue?"
        m_hi = re.search(
            rf"(?:(\d{{4}})\s+ke\s+)?{_DATE_SPAN_RE}\s+se\s+{_DATE_SPAN_RE}\s+tak\s+kitne\s+din",
            s,
            re.I,
        )
        if not m_hi:
            return None
        prefix_year = int(m_hi.group(1)) if m_hi.group(1) else None
        raw1, raw2 = m_hi.group(2), m_hi.group(3)
        y1, mo1, day1 = parse_explicit_date_token(raw1)
        y2, mo2, day2 = parse_explicit_date_token(raw2)
        if y1 is None and prefix_year is not None:
            y1 = prefix_year
        if y2 is None and prefix_year is not None:
            y2 = prefix_year
        is_hinglish = True
    else:
        raw1, raw2 = m.group(1), m.group(2)
        y1, mo1, day1 = parse_explicit_date_token(raw1)
        y2, mo2, day2 = parse_explicit_date_token(raw2)
        is_hinglish = False

    if mo1 is None or day1 is None or mo2 is None or day2 is None:
        return None

    # Propagate explicit year across the pair (fixes "February 28 and March 1, 2024")
    if y1 is None and y2 is not None:
        y1 = y2
    elif y2 is None and y1 is not None:
        y2 = y1

    # Ambiguous: NEITHER date has a year — ask for clarification instead of hardcoding 2025!
    if y1 is None or y2 is None:
        if (mo1 == 2 and mo2 == 3) or (mo2 == 2 and mo1 == 3):
            extra = " (In a leap year like 2024 it is 2 days; in a non-leap year it is 1 day.)"
        else:
            extra = ""
        return {
            "tool": "date_diff",
            "status": "clarification_needed",
            "exact_value": None,
            "answer": f"Please specify the year for {raw1} and {raw2} so I can calculate the exact calendar-day difference.{extra}",
        }

    d1, err1 = build_valid_date(y1, mo1, day1)
    if err1:
        return {"tool": "date_diff", "status": "invalid_input", "exact_value": None, "answer": err1}
    d2, err2 = build_valid_date(y2, mo2, day2)
    if err2:
        return {"tool": "date_diff", "status": "invalid_input", "exact_value": None, "answer": err2}
    assert d1 is not None and d2 is not None
    diff = calendar_days_between(d1, d2)
    unit = format_day_unit(diff)
    if is_hinglish:
        ans = f"{d1.isoformat()} se {d2.isoformat()} tak {diff} din hain."
    else:
        verb = "is" if abs(diff) == 1 else "are"
        ans = f"There {verb} {diff} {unit} between {d1.strftime('%B')} {d1.day}, {d1.year} and {d2.strftime('%B')} {d2.day}, {d2.year}."
    return {
        "tool": "date_diff",
        "status": "ok",
        "exact_value": str(diff),
        "answer": ans,
    }


def _resolve_extra_calendar_tools(s: str, clock: ClockProvider | None, tz_name: str | None) -> dict[str, Any] | None:
    clk = clock or ClockProvider()
    tz, _explicit, _note = resolve_timezone(tz_name or clk.default_tz_name)

    # Leap year check: "Is 2024 a leap year?"
    m_leap = re.search(r"\bis\s+(\d{4})\s+a\s+leap\s+year\??", s, re.I)
    if m_leap:
        yr = int(m_leap.group(1))
        leap = is_leap_year(yr)
        return {
            "tool": "date_diff",
            "status": "ok",
            "exact_value": str(leap),
            "answer": f"{yr} {'is' if leap else 'is not'} a leap year.",
        }

    # Weekday: "What day of the week is/was 2024-02-29?"
    m_wk = re.search(rf"\bwhat\s+day\s+(?:of\s+the\s+week\s+)?(?:is|was|will\s+be)\s+{_DATE_SPAN_RE}\??", s, re.I)
    if m_wk:
        yr, mo, dy = parse_explicit_date_token(m_wk.group(1))
        if yr is None or mo is None or dy is None:
            return {
                "tool": "date_diff",
                "status": "clarification_needed",
                "exact_value": None,
                "answer": f"Please specify the year for {m_wk.group(1)} to determine the weekday.",
            }
        d, err = build_valid_date(yr, mo, dy)
        if err:
            return {"tool": "date_diff", "status": "invalid_input", "exact_value": None, "answer": err}
        assert d is not None
        wd = weekday_of_date(d)
        return {
            "tool": "date_diff",
            "status": "ok",
            "exact_value": wd,
            "answer": f"{d.isoformat()} is a {wd}.",
        }

    # Add/subtract days: "What date is 10 days after 2024-02-25?"
    m_add = re.search(rf"\b(\d+)\s+days?\s+(after|before)\s+{_DATE_SPAN_RE}\??", s, re.I)
    if m_add:
        n = int(m_add.group(1))
        direction = 1 if m_add.group(2).lower() == "after" else -1
        yr, mo, dy = parse_explicit_date_token(m_add.group(3))
        if yr is None or mo is None or dy is None:
            return {
                "tool": "date_diff",
                "status": "clarification_needed",
                "exact_value": None,
                "answer": f"Please specify the year for {m_add.group(3)}.",
            }
        d, err = build_valid_date(yr, mo, dy)
        if err:
            return {"tool": "date_diff", "status": "invalid_input", "exact_value": None, "answer": err}
        assert d is not None
        res_d = add_days_to_date(d, direction * n)
        return {
            "tool": "date_diff",
            "status": "ok",
            "exact_value": res_d.isoformat(),
            "answer": f"{n} {format_day_unit(n)} {m_add.group(2).lower()} {d.isoformat()} is {res_d.isoformat()} ({weekday_of_date(res_d)}).",
        }

    # Days until: "How many days until 2027-01-01?"
    m_until = re.search(rf"\bhow\s+many\s+days?\s+until\s+{_DATE_SPAN_RE}\??", s, re.I)
    if m_until:
        yr, mo, dy = parse_explicit_date_token(m_until.group(1))
        if mo is None or dy is None:
            return None
        if yr is None:
            return {
                "tool": "date_diff",
                "status": "clarification_needed",
                "exact_value": None,
                "answer": f"Please specify the year for {m_until.group(1)} to calculate days until that date.",
            }
        d, err = build_valid_date(yr, mo, dy)
        if err:
            return {"tool": "date_diff", "status": "invalid_input", "exact_value": None, "answer": err}
        assert d is not None
        today = clk.today_local(tz.key)
        diff = (d - today).days
        return {
            "tool": "date_diff",
            "status": "ok",
            "exact_value": str(diff),
            "answer": f"From {today.isoformat()} ({tz.key}), {d.isoformat()} is {diff} {format_day_unit(diff)} away.",
        }

    return None


# ---------------------------------------------------------------------------
# Main Context-Aware Tool Entrypoint (Tasks 9, 10, 11, 12)
# ---------------------------------------------------------------------------


def try_deterministic_tool(
    user_text: str,
    *,
    route_decision: Any = None,
    dialogue_state: Any = None,
    writing_contract: Any = None,
    clock: ClockProvider | None = None,
    timezone_name: str | None = None,
    run_context: RunContext | None = None,
) -> dict[str, Any] | None:
    """Attempt to answer exact math/date/count/unit/literal questions deterministically."""
    s = (user_text or "").strip()
    if not s:
        return None
    low = s.lower()

    # Context-aware suppression: never hijack writing, code, quotes, or conceptual explanations
    suppress, _reason = should_suppress_deterministic_tool(
        s,
        route_decision=route_decision,
        dialogue_state=dialogue_state,
        writing_contract=writing_contract,
    )
    if suppress:
        return None

    # Helper enforcing Phase 16 uniform contract guardrail across ALL 7 tools (P16-03)
    def _allowed(tool_id: str) -> bool:
        return evaluate_tool_guardrail(TOOL_REGISTRY[tool_id], run_context) == GuardrailAction.ALLOW

    # 1. Exact literal word check: "If the exact word 'apple' is in 'I ate a banana', reply YES; otherwise NO"
    m_cond = re.search(
        r"(?:exact\s+word|word)\s+['\"]([^'\"]+)['\"]\s+(?:is\s+)?(?:in|inside)\s+['\"]([^'\"]+)['\"]",
        s,
        re.I,
    )
    if m_cond:
        if not _allowed("literal_contains"):
            return None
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
        return {"tool": "literal_contains", "status": "ok", "exact_value": "YES" if found else "NO", "answer": ans}

    # 2. Letter / character count
    m_char = re.search(
        r"how\s+many\s+['\"]([a-zA-Z])['\"]?(?:s|\s+letters?)?\s+(?:are\s+)?in\s+(?:the\s+word\s+)?['\"]?([a-zA-Z]+)['\"]?",
        s,
        re.I,
    )
    if m_char:
        if not _allowed("char_count"):
            return None
        ch, word = m_char.group(1), m_char.group(2)
        cnt = count_letter(word, ch)
        return {
            "tool": "char_count",
            "status": "ok",
            "exact_value": str(cnt),
            "answer": f"There are {cnt} '{ch}' letters in '{word}'.",
        }

    # 3. Exact calendar date calculations (explicit year, leap year, cross-year, invalid, ambiguity)
    date_pair = _resolve_date_pair_tool(s)
    if date_pair is not None:
        return date_pair if _allowed("date_diff") else None

    extra_cal = _resolve_extra_calendar_tools(s, clock=clock, tz_name=timezone_name)
    if extra_cal is not None:
        return extra_cal if _allowed("date_diff") else None

    # 4. Simple room-count word problem
    m_room = re.search(
        r"(\d+)\s+people.*?(\d+)\s+leave.*?(\d+)\s+enter.*?(?:how\s+many\s+remain|left)",
        low,
    )
    if m_room:
        if not _allowed("word_arithmetic"):
            return None
        start, left, entered = int(m_room.group(1)), int(m_room.group(2)), int(m_room.group(3))
        rem = start - left + entered
        return {
            "tool": "word_arithmetic",
            "status": "ok",
            "exact_value": str(rem),
            "answer": f"{rem} people remain ({start} - {left} + {entered} = {rem}).",
        }

    # 5. Percentage calculation: "What is 15% of 200?" / "Calculate 12.5 percent of 1,000"
    m_pct = re.search(
        r"(?:what\s+is|calculate|compute|find)\s+(-?\d+(?:\.\d+)?)\s*(?:%|percent)\s+of\s+(-?[\d,]+(?:\.\d+)?)\??\s*$",
        low,
    )
    if m_pct:
        if not _allowed("math_eval"):
            return None
        pct = Decimal(m_pct.group(1))
        base_raw = re.sub(r"(?<=\d),(?=\d{3}\b)", "", m_pct.group(2))
        if "," in base_raw:
            return {"tool": "math_eval", "status": "invalid_input", "exact_value": None, "answer": "Malformed number in percentage calculation."}
        base = Decimal(base_raw)
        if abs(pct) > MAX_DECIMAL_MAGNITUDE or abs(base) > MAX_DECIMAL_MAGNITUDE:
            return {"tool": "math_eval", "status": "limit_exceeded", "exact_value": None, "answer": "Input number exceeds safe limit."}
        val = (pct / Decimal("100")) * base
        fmt = _format_decimal(val)
        return {"tool": "math_eval", "status": "ok", "exact_value": fmt, "answer": fmt}

    # 6. Ratio simplification: "Simplify the ratio 12:18" / "What is the ratio of 12 to 18?"
    m_ratio = re.search(r"(?:simplify\s+(?:the\s+)?ratio|ratio\s+of)\s+(\d+)\s*(?::|to)\s*(\d+)\??\s*$", low)
    if m_ratio:
        if not _allowed("math_eval"):
            return None
        a, b = int(m_ratio.group(1)), int(m_ratio.group(2))
        if b == 0:
            return {"tool": "math_eval", "status": "invalid_input", "exact_value": None, "answer": "Cannot form a simplified ratio with zero denominator."}
        import math
        g = math.gcd(a, b)
        fmt = f"{a // g}:{b // g}"
        return {"tool": "math_eval", "status": "ok", "exact_value": fmt, "answer": fmt}

    # 7. Unit conversion: "Convert 5 km to miles" / "Convert 100 C to F"
    m_unit = re.search(r"\bconvert\s+(-?\d+(?:\.\d+)?)\s*([a-zA-Z]+)\s+(?:to|in|into)\s+([a-zA-Z]+)\??\s*$", low)
    if m_unit:
        if not _allowed("unit_convert"):
            return None
        val_dec = Decimal(m_unit.group(1))
        res_dec, err = _convert_units(val_dec, m_unit.group(2), m_unit.group(3))
        if err:
            return {"tool": "unit_convert", "status": "invalid_input", "exact_value": None, "answer": err}
        assert res_dec is not None
        fmt = _format_decimal(res_dec)
        out_unit = m_unit.group(3).upper() if m_unit.group(3).lower() in ("c", "f") else m_unit.group(3)
        return {
            "tool": "unit_convert",
            "status": "ok",
            "exact_value": fmt,
            "answer": f"{fmt} {out_unit}",
        }

    # 8. Direct arithmetic: "What is 14 * 7 - 12?" / "Calculate 17*6"
    m_math = re.search(r"^(?:what\s+is|calculate|compute|solve|evaluate)\s+([\d\s+\-*/().%,]+)\??\s*$", low)
    if not m_math:
        m_math = re.search(r"^([\d\s+\-*/().%,]+)=\s*\??\s*$", low)
    if m_math:
        if not _allowed("math_eval"):
            return None
        expr = m_math.group(1).strip()
        # Prevent '%' from silently executing as Python modulo (P16-02).
        if "%" in expr:
            return {
                "tool": "math_eval",
                "status": "clarification_needed",
                "exact_value": None,
                "answer": f"Ambiguous '%' operator in '{expr}'. Use 'X% of Y' for percentages or 'mod' for modulo.",
            }
        if any(op in expr for op in ("+", "-", "*", "/")):
            val, err = safe_eval_math_detailed(expr)
            if err is not None:
                return {
                    "tool": "math_eval",
                    "status": "error",
                    "exact_value": None,
                    "answer": f"Could not evaluate '{expr}': {err}",
                }
            assert val is not None
            fmt = _format_decimal(val)
            return {"tool": "math_eval", "status": "ok", "exact_value": fmt, "answer": fmt}

    # 9. Word count on quoted text
    m_wc = re.search(r"how\s+many\s+words\s+(?:are\s+)?in\s+['\"]([^'\"]+)['\"]", s, re.I)
    if m_wc:
        if not _allowed("word_count"):
            return None
        wc = count_words(m_wc.group(1))
        return {"tool": "word_count", "status": "ok", "exact_value": str(wc), "answer": f"There are {wc} words."}

    return None


# ---------------------------------------------------------------------------
# Post-Generation Verification Guard (Task 13)
# ---------------------------------------------------------------------------


def validate_tool_result_in_answer(answer: str, tool_result: dict[str, Any] | None) -> tuple[bool, str]:
    """Ensure any LLM explanation preserves the verified deterministic `exact_value`.

    Returns `(is_valid, safe_answer)`. On mismatch, returns the verified tool answer conservatively.
    """
    if not tool_result:
        return True, answer
    exact = tool_result.get("exact_value")
    if exact is None:
        return True, answer
    if str(exact).lower() in (answer or "").lower():
        return True, answer
    return False, str(tool_result.get("answer") or exact)
