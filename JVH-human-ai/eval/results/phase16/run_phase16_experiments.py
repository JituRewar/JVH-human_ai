"""Reproducible Phase 16 controlled evaluation script (A vs B vs C).

Compares:
- Experiment A: Pre-Phase-16 regex/hardcoded-year baseline (reproduced inline without modifying src).
- Experiment B: Phase 16 typed temporal parser + Decimal AST math + explicit-year calendar + context-aware tool routing.
- Experiment C: Experiment B + explicit ambiguity/clarification surfacing for yearless dates & tense-less `kal`/`parso`.

Uses a frozen reference clock (2026-05-15T12:00:00Z, Asia/Kolkata) so results never depend
on the wall-clock date when tests execute.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import tracemalloc
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jvh.temporal import (
    ClockProvider,
    EventStatus,
    classify_event_status,
    parse_relative_date,
)
from jvh.tools import try_deterministic_tool

FROZEN_NOW = datetime(2026, 5, 15, 12, 0, tzinfo=timezone.utc)
FROZEN_TZ = "Asia/Kolkata"
CLOCK = ClockProvider(fixed_now=FROZEN_NOW, default_tz=FROZEN_TZ)


def _source_fingerprint() -> str:
    h = hashlib.sha256()
    for p in sorted((ROOT / "jvh").glob("*.py")):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def _baseline_date_diff(text: str) -> str | None:
    """Faithful reproduction of pre-Phase-16 `jvh/tools.py` hardcoded default_year=2025 bug."""
    months = {
        "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
        "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
        "august": 8, "aug": 8, "september": 9, "sep": 9, "october": 10, "oct": 10,
        "november": 11, "nov": 11, "december": 12, "dec": 12,
    }
    m = re.search(
        r"days?\s+(?:are\s+)?between\s+([a-zA-Z]+)\s+(\d{1,2})\s+and\s+([a-zA-Z]+)\s+(\d{1,2})",
        text,
        re.I,
    )
    if not m:
        return None
    m1, d1 = months.get(m.group(1).lower()), int(m.group(2))
    m2, d2 = months.get(m.group(3).lower()), int(m.group(4))
    if not m1 or not m2:
        return None
    try:
        return str(abs((date(2025, m2, d2) - date(2025, m1, d1)).days))
    except ValueError:
        return None


def _baseline_math_trigger(text: str) -> bool:
    return bool(re.search(r"(?:what\s+is|calculate|compute|solve|=)\s*([\d\s+\-*/().%]+)\??\s*$", text.lower()))


CALENDAR_FIXTURES = [
    ("How many days are between February 28 and March 1, 2024?", "2"),
    ("How many days are between February 28, 2024 and March 1, 2024?", "2"),
    ("How many days are between February 28, 2025 and March 1, 2025?", "1"),
    ("How many days are between December 30, 2024 and January 2, 2025?", "3"),
    ("2024 ke February 28 se March 1 tak kitne din hue?", "2"),
    ("Is 2024 a leap year?", "True"),
    ("Is 1900 a leap year?", "False"),
    ("What day of the week was 2024-02-29?", "Thursday"),
    ("What date is 10 days after 2024-02-25?", "2024-03-06"),
    ("How many days until 2026-05-20?", "5"),
    ("How many days are between January 1, 2024 and December 31, 2024?", "365"),
    ("How many days are between January 1, 2025 and December 31, 2025?", "364"),
]

ARITHMETIC_FIXTURES = [
    ("What is 14 * 7 - 12?", "86"),
    ("What is 2 + 3 * 4?", "14"),
    ("What is (2 + 3) * 4?", "20"),
    ("What is 0.1 + 0.2?", "0.3"),
    ("What is 15% of 200?", "30"),
    ("Calculate 12.5 percent of 80", "10"),
    ("Simplify the ratio 12:18", "2:3"),
    ("Convert 100 C to F", "212"),
    ("Convert 5 km to m", "5000"),
    ("What is 2 ** 10?", "1024"),
]

NEGATIVE_TOOL_CONTROLS = [
    "Don't solve it, just explain what is 2+2",
    "Correct the grammar of: What is 14 * 7?",
    "Write a function that calculates 14 * 7.",
    "Explain why multiplication has precedence over addition.",
    "Imagine a student gets 2 + 2 wrong.",
    "Translate: What is 15% of 200?",
    "Rewrite: What is 10 + 5?",
    "Proofread this sentence: What is 3 * 9?",
    "Create a python script to compute 12 * 12.",
    "Suppose someone asks what is 5 + 5.",
]

TEMPORAL_LIFECYCLE_FIXTURES = [
    ("I currently live in Jaipur.", EventStatus.CURRENT),
    ("I used to live in Delhi.", EventStatus.PAST),
    ("I might move to Mumbai next month.", EventStatus.TENTATIVE),
    ("I am moving to Bengaluru next week.", EventStatus.PLANNED),
    ("I cancelled my Bengaluru plan.", EventStatus.CANCELLED),
    ("I moved to Mumbai yesterday.", EventStatus.COMPLETED),
    ("Main pehle Jaipur mein rehta tha.", EventStatus.PAST),
    ("Ab Mumbai mein rehta hoon.", EventStatus.CURRENT),
    ("Agli month Delhi jane ka plan hai.", EventStatus.PLANNED),
    ("Delhi wala plan cancel ho gaya.", EventStatus.CANCELLED),
    ("I have an interview on Monday.", EventStatus.SCHEDULED),
    ("Actually, it got moved to Wednesday.", EventStatus.SCHEDULED),
    ("Imagine I moved to Tokyo.", EventStatus.HYPOTHETICAL),
    ("Kal interview tha.", EventStatus.PAST),
    ("Kal interview hai.", EventStatus.SCHEDULED),
    ("I finished my GATE exam.", EventStatus.COMPLETED),
    ("We postponed the meeting to Friday.", EventStatus.SCHEDULED),
    ("Shayad next week Goa jaun.", EventStatus.TENTATIVE),
    ("I dropped the plan to buy a car.", EventStatus.CANCELLED),
    ("Last year I preferred Java.", EventStatus.PAST),
]

AMBIGUITY_FIXTURES = [
    ("How many days are between Feb 28 and Mar 1?", "date_clarify"),
    ("kal meeting", "kal_ambiguous"),
    ("parso baat karte", "parso_ambiguous"),
    ("What day of the week is March 10?", "weekday_clarify"),
]


def main() -> None:
    tracemalloc.start()
    t0 = time.perf_counter()

    # Experiment A: Baseline
    a_cal_ok = sum(1 for q, exp in CALENDAR_FIXTURES if _baseline_date_diff(q) == exp)
    a_fp = sum(1 for q in NEGATIVE_TOOL_CONTROLS if _baseline_math_trigger(q))
    a_amb_ok = 0  # baseline hardcoded 2025, never clarified

    # Experiment B & C: Phase 16
    b_cal_ok = 0
    for q, exp in CALENDAR_FIXTURES:
        res = try_deterministic_tool(q, clock=CLOCK)
        if res and res.get("exact_value") == exp:
            b_cal_ok += 1

    b_math_ok = 0
    for q, exp in ARITHMETIC_FIXTURES:
        res = try_deterministic_tool(q, clock=CLOCK)
        if res and res.get("exact_value") == exp:
            b_math_ok += 1

    b_fp = sum(1 for q in NEGATIVE_TOOL_CONTROLS if try_deterministic_tool(q, clock=CLOCK) is not None)

    b_temp_ok = sum(
        1 for text, exp in TEMPORAL_LIFECYCLE_FIXTURES if classify_event_status(text, clock=CLOCK)[0] == exp
    )

    c_amb_ok = 0
    for text, kind in AMBIGUITY_FIXTURES:
        if kind in ("date_clarify", "weekday_clarify"):
            res = try_deterministic_tool(text, clock=CLOCK)
            if res and res.get("status") == "clarification_needed":
                c_amb_ok += 1
        else:
            rel = parse_relative_date(text, clock=CLOCK)
            if rel and rel.is_ambiguous:
                c_amb_ok += 1

    dt_ms = (time.perf_counter() - t0) * 1000.0
    _cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    report = {
        "phase": 16,
        "source_fingerprint": _source_fingerprint(),
        "frozen_clock_utc": FROZEN_NOW.isoformat(),
        "frozen_timezone": FROZEN_TZ,
        "runtime_ms": round(dt_ms, 3),
        "peak_memory_kb": round(peak / 1024.0, 2),
        "extra_llm_calls": 0,
        "experiment_a_baseline": {
            "calendar_accuracy": {"num": a_cal_ok, "den": len(CALENDAR_FIXTURES), "pct": round(100 * a_cal_ok / len(CALENDAR_FIXTURES), 1)},
            "false_tool_trigger": {"num": a_fp, "den": len(NEGATIVE_TOOL_CONTROLS), "pct": round(100 * a_fp / len(NEGATIVE_TOOL_CONTROLS), 1)},
            "ambiguity_clarification": {"num": a_amb_ok, "den": len(AMBIGUITY_FIXTURES), "pct": 0.0},
        },
        "experiment_b_deterministic": {
            "calendar_accuracy": {"num": b_cal_ok, "den": len(CALENDAR_FIXTURES), "pct": round(100 * b_cal_ok / len(CALENDAR_FIXTURES), 1)},
            "arithmetic_accuracy": {"num": b_math_ok, "den": len(ARITHMETIC_FIXTURES), "pct": round(100 * b_math_ok / len(ARITHMETIC_FIXTURES), 1)},
            "temporal_lifecycle_accuracy": {"num": b_temp_ok, "den": len(TEMPORAL_LIFECYCLE_FIXTURES), "pct": round(100 * b_temp_ok / len(TEMPORAL_LIFECYCLE_FIXTURES), 1)},
            "false_tool_trigger": {"num": b_fp, "den": len(NEGATIVE_TOOL_CONTROLS), "pct": round(100 * b_fp / len(NEGATIVE_TOOL_CONTROLS), 1)},
        },
        "experiment_c_with_ambiguity_clarification": {
            "calendar_accuracy": {"num": b_cal_ok, "den": len(CALENDAR_FIXTURES), "pct": round(100 * b_cal_ok / len(CALENDAR_FIXTURES), 1)},
            "arithmetic_accuracy": {"num": b_math_ok, "den": len(ARITHMETIC_FIXTURES), "pct": round(100 * b_math_ok / len(ARITHMETIC_FIXTURES), 1)},
            "temporal_lifecycle_accuracy": {"num": b_temp_ok, "den": len(TEMPORAL_LIFECYCLE_FIXTURES), "pct": round(100 * b_temp_ok / len(TEMPORAL_LIFECYCLE_FIXTURES), 1)},
            "false_tool_trigger": {"num": b_fp, "den": len(NEGATIVE_TOOL_CONTROLS), "pct": round(100 * b_fp / len(NEGATIVE_TOOL_CONTROLS), 1)},
            "ambiguity_clarification": {"num": c_amb_ok, "den": len(AMBIGUITY_FIXTURES), "pct": round(100 * c_amb_ok / len(AMBIGUITY_FIXTURES), 1)},
        },
    }
    out_path = Path(__file__).parent / "phase16_experiments.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
