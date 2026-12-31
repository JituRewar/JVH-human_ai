"""Comprehensive Phase 16 tests: temporal reasoning, calendar arithmetic,
timezone awareness, safe deterministic tools, context-aware routing,
privacy/deletion, and multilingual Hinglish temporal parsing.
"""

from __future__ import annotations

import sys
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jvh.memory import MemoryScope
from jvh.memory_gate import extract_candidates
from jvh.temporal import (
    ClockProvider,
    EventStatus,
    TemporalCertainty,
    TemporalPrecision,
    add_days_to_date,
    build_temporal_fact_from_statement,
    build_valid_date,
    calendar_days_between,
    check_local_time_ambiguity,
    classify_event_status,
    convert_timezone,
    elapsed_hours_between,
    is_leap_year,
    is_time_sensitive_external_query,
    parse_relative_date,
    resolve_overdue_event_status,
    weekday_of_date,
)
from jvh.tools import (
    GuardrailAction,
    RunContext,
    SideEffectClass,
    TOOL_REGISTRY,
    ToolContract,
    ToolGuardrailError,
    evaluate_tool_guardrail,
    safe_eval_math,
    safe_eval_math_detailed,
    should_suppress_deterministic_tool,
    try_deterministic_tool,
    validate_tool_result_in_answer,
)


class TestPhase16CalendarAndLeapYear(unittest.TestCase):
    def test_historical_feb28_mar1_2024_is_two_days(self) -> None:
        res = try_deterministic_tool("How many days are between February 28 and March 1, 2024?")
        self.assertIsNotNone(res)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["exact_value"], "2")
        self.assertIn("2 days", res["answer"])
        self.assertIn("2024", res["answer"])

    def test_hinglish_feb28_mar1_2024_is_two_days(self) -> None:
        res = try_deterministic_tool("2024 ke February 28 se March 1 tak kitne din hue?")
        self.assertIsNotNone(res)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["exact_value"], "2")

    def test_non_leap_year_2025_is_one_day_singular_grammar(self) -> None:
        res = try_deterministic_tool("How many days are between February 28, 2025 and March 1, 2025?")
        self.assertIsNotNone(res)
        self.assertEqual(res["exact_value"], "1")
        self.assertIn("1 day ", res["answer"])

    def test_yearless_date_diff_asks_clarification(self) -> None:
        res = try_deterministic_tool("How many days are between Feb 28 and Mar 1?")
        self.assertIsNotNone(res)
        self.assertEqual(res["status"], "clarification_needed")
        self.assertIsNone(res["exact_value"])
        self.assertIn("year", res["answer"].lower())

    def test_cross_year_interval(self) -> None:
        res = try_deterministic_tool("How many days are between December 30, 2024 and January 2, 2025?")
        self.assertIsNotNone(res)
        self.assertEqual(res["exact_value"], "3")

    def test_invalid_dates_rejected_explicitly(self) -> None:
        d, err = build_valid_date(2025, 2, 29)
        self.assertIsNone(d)
        self.assertIn("not a leap year", err.lower())
        res = try_deterministic_tool("How many days are between February 29, 2025 and March 1, 2025?")
        self.assertEqual(res["status"], "invalid_input")
        d2, err2 = build_valid_date(2024, 4, 31)
        self.assertIsNone(d2)
        self.assertIn("30 days", err2)

    def test_leap_year_weekday_add_days_and_days_until(self) -> None:
        self.assertTrue(is_leap_year(2024))
        self.assertFalse(is_leap_year(2025))
        self.assertFalse(is_leap_year(1900))
        self.assertTrue(is_leap_year(2000))
        self.assertEqual(weekday_of_date(date(2024, 2, 29)), "Thursday")
        self.assertEqual(add_days_to_date(date(2024, 2, 25), 10), date(2024, 3, 6))
        clk = ClockProvider(fixed_now=datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc), default_tz="UTC")
        res = try_deterministic_tool("How many days until 2027-01-01?", clock=clk)
        self.assertEqual(res["exact_value"], "4")
        wk = try_deterministic_tool("What day of the week was 2024-02-29?")
        self.assertEqual(wk["exact_value"], "Thursday")


class TestPhase16ClockAndTimezone(unittest.TestCase):
    def test_relative_dates_en_hi_hinglish_frozen_clock(self) -> None:
        clk = ClockProvider(fixed_now=datetime(2026, 5, 15, 12, 0, tzinfo=timezone.utc), default_tz="Asia/Kolkata")
        self.assertEqual(parse_relative_date("today", clock=clk).normalized_value, "2026-05-15")
        self.assertEqual(parse_relative_date("aaj", clock=clk).normalized_value, "2026-05-15")
        self.assertEqual(parse_relative_date("yesterday", clock=clk).normalized_value, "2026-05-14")
        self.assertEqual(parse_relative_date("tomorrow", clock=clk).normalized_value, "2026-05-16")
        self.assertEqual(parse_relative_date("the day after tomorrow", clock=clk).normalized_value, "2026-05-17")
        self.assertEqual(parse_relative_date("two days ago", clock=clk).normalized_value, "2026-05-13")
        self.assertEqual(parse_relative_date("do din pehle", clock=clk).normalized_value, "2026-05-13")
        self.assertEqual(parse_relative_date("teen hafte baad", clock=clk).start_date, "2026-06-01")
        self.assertEqual(parse_relative_date("next month", clock=clk).normalized_value, "2026-06")
        self.assertEqual(parse_relative_date("agle mahine", clock=clk).normalized_value, "2026-06")
        self.assertEqual(parse_relative_date("last month", clock=clk).normalized_value, "2026-04")
        self.assertEqual(parse_relative_date("last year", clock=clk).normalized_value, "2025")
        self.assertEqual(parse_relative_date("next year", clock=clk).normalized_value, "2027")

    def test_ambiguous_kal_and_parso(self) -> None:
        clk = ClockProvider(fixed_now=datetime(2026, 5, 15, 12, 0, tzinfo=timezone.utc), default_tz="Asia/Kolkata")
        kal_past = parse_relative_date("Kal interview tha.", clock=clk)
        self.assertFalse(kal_past.is_ambiguous)
        self.assertEqual(kal_past.normalized_value, "2026-05-14")

        kal_fut = parse_relative_date("Kal interview hai.", clock=clk)
        self.assertFalse(kal_fut.is_ambiguous)
        self.assertEqual(kal_fut.normalized_value, "2026-05-16")

        kal_amb = parse_relative_date("kal meeting", clock=clk)
        self.assertTrue(kal_amb.is_ambiguous)
        self.assertEqual(kal_amb.certainty, TemporalCertainty.AMBIGUOUS)
        self.assertIsNone(kal_amb.normalized_value)

        parso_amb = parse_relative_date("parso milte", clock=clk)
        self.assertTrue(parso_amb.is_ambiguous)

    def test_midnight_rollover_and_dst(self) -> None:
        conv = convert_timezone(datetime(2026, 6, 1, 22, 0), "UTC", "Asia/Kolkata")
        self.assertTrue(conv["date_rollover"])
        self.assertIn("2026-06-02T03:30:00", conv["target"])

        # US fall-back DST ambiguous fold: 2024-11-03 01:30 America/New_York
        fold = check_local_time_ambiguity(datetime(2024, 11, 3, 1, 30), "America/New_York")
        self.assertTrue(fold["ambiguous_fold"])
        self.assertFalse(fold["nonexistent_gap"])

        # US spring-forward DST nonexistent gap: 2024-03-10 02:30 America/New_York
        gap = check_local_time_ambiguity(datetime(2024, 3, 10, 2, 30), "America/New_York")
        self.assertTrue(gap["nonexistent_gap"])

        # Elapsed hours vs calendar days across DST spring forward
        t1 = datetime(2024, 3, 10, 0, 0, tzinfo=timezone.utc)
        t2 = datetime(2024, 3, 11, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(elapsed_hours_between(t1, t2), 24.0)
        self.assertEqual(calendar_days_between(t1.date(), t2.date()), 1)


class TestPhase16TemporalLifecycleAndMemoryGate(unittest.TestCase):
    def test_lifecycle_statuses_and_no_auto_supersede(self) -> None:
        cases = [
            ("I currently live in Jaipur.", EventStatus.CURRENT, True),
            ("I used to live in Delhi.", EventStatus.PAST, False),
            ("I might move to Mumbai next month.", EventStatus.TENTATIVE, False),
            ("I am moving to Bengaluru next week.", EventStatus.PLANNED, False),
            ("I cancelled my Bengaluru plan.", EventStatus.CANCELLED, False),
            ("I moved to Mumbai yesterday.", EventStatus.COMPLETED, True),
            ("Main pehle Jaipur mein rehta tha.", EventStatus.PAST, False),
            ("Ab Mumbai mein rehta hoon.", EventStatus.CURRENT, True),
            ("Agli month Delhi jane ka plan hai.", EventStatus.PLANNED, False),
            ("Delhi wala plan cancel ho gaya.", EventStatus.CANCELLED, False),
            ("I have an interview on Monday.", EventStatus.SCHEDULED, False),
            ("Actually, it got moved to Wednesday.", EventStatus.SCHEDULED, False),
            ("Imagine I moved to Tokyo.", EventStatus.HYPOTHETICAL, False),
        ]
        for text, expected_status, expected_sup in cases:
            status, _cert, may_sup = classify_event_status(text)
            self.assertEqual(status, expected_status, f"Failed for {text!r}")
            self.assertEqual(may_sup, expected_sup, f"Supersede flag failed for {text!r}")

    def test_overdue_planned_event_becomes_unknown_not_completed(self) -> None:
        clk_plan = ClockProvider(fixed_now=datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc))
        fact = build_temporal_fact_from_statement(
            "I am moving to Bengaluru next week.",
            predicate="city_plan",
            value="Bengaluru",
            clock=clk_plan,
        )
        self.assertEqual(fact.status, EventStatus.PLANNED)
        # Advance clock past the planned week
        clk_later = ClockProvider(fixed_now=datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc))
        self.assertEqual(resolve_overdue_event_status(fact, clock=clk_later), EventStatus.UNKNOWN)

    def test_memory_gate_strips_yesterday_from_moved_city(self) -> None:
        sc = MemoryScope(user_id="u_p16", profile_id="p_p16", conversation_id="c1")
        cands = extract_candidates("I moved to Mumbai yesterday.", sc, existing_facts={"city": "Jaipur"})
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0].predicate, "city")
        self.assertEqual(cands[0].proposed_value, "Mumbai")


class TestPhase16SafeMathAndToolSelection(unittest.TestCase):
    def test_safe_arithmetic_precedence_percent_ratio_units(self) -> None:
        self.assertEqual(safe_eval_math("14 * 7 - 12"), 86)
        self.assertEqual(safe_eval_math("2 + 3 * 4"), 14)
        self.assertEqual(safe_eval_math("(2 + 3) * 4"), 20)
        self.assertEqual(safe_eval_math("0.1 + 0.2"), 0.3)
        self.assertEqual(try_deterministic_tool("What is 15% of 200?")["exact_value"], "30")
        self.assertEqual(try_deterministic_tool("Simplify the ratio 12:18")["exact_value"], "2:3")
        self.assertEqual(try_deterministic_tool("Convert 100 C to F")["exact_value"], "212")

    def test_safe_math_rejects_code_div_zero_and_limits(self) -> None:
        val, err = safe_eval_math_detailed("__import__('os').system('ls')")
        self.assertIsNone(val)
        self.assertIsNotNone(err)
        self.assertIn("unsupported", err.lower())

        res_dz = try_deterministic_tool("What is 10 / 0?")
        self.assertEqual(res_dz["status"], "error")
        self.assertIn("zero", res_dz["answer"].lower())

        res_pow = try_deterministic_tool("What is 2 ** 100?")
        self.assertEqual(res_pow["status"], "error")
        self.assertIn("limit", res_pow["answer"].lower())

        res_len = safe_eval_math_detailed("1+" * 80 + "1")
        self.assertIsNone(res_len[0])
        self.assertIn("length", res_len[1].lower())

    def test_context_aware_tool_suppression_no_quote_fps(self) -> None:
        negatives = [
            "Don't solve it, just explain what is 2+2",
            "Correct the grammar of: What is 14 * 7?",
            "Write a function that calculates 14 * 7.",
            "Explain why multiplication has precedence over addition.",
            "Imagine a student gets 2 + 2 wrong.",
            "Translate: What is 15% of 200?",
        ]
        for msg in negatives:
            res = try_deterministic_tool(msg)
            self.assertIsNone(res, f"False tool trigger on: {msg!r} -> {res}")

    def test_tool_registry_guardrail_and_post_validation(self) -> None:
        mutating = ToolContract(
            tool_id="fake_delete",
            purpose="test",
            input_schema={},
            output_schema={},
            required_auth="admin_write",
            side_effect_class=SideEffectClass.STATE_MUTATING,
        )
        self.assertEqual(evaluate_tool_guardrail(mutating, RunContext()), GuardrailAction.REJECT)
        with self.assertRaises(ToolGuardrailError):
            evaluate_tool_guardrail(mutating, RunContext(), raise_on_violation=True)
        self.assertEqual(
            evaluate_tool_guardrail(TOOL_REGISTRY["math_eval"], RunContext()),
            GuardrailAction.ALLOW,
        )

        tool_res = {"tool": "math_eval", "exact_value": "86", "answer": "86"}
        ok, ans = validate_tool_result_in_answer("The answer is 88.", tool_res)
        self.assertFalse(ok)
        self.assertEqual(ans, "86")
        ok2, ans2 = validate_tool_result_in_answer("The answer is 86.", tool_res)
        self.assertTrue(ok2)
        self.assertEqual(ans2, "The answer is 86.")

    def test_time_sensitive_external_query_boundary(self) -> None:
        self.assertTrue(is_time_sensitive_external_query("What is today's weather in Jaipur?"))
        self.assertTrue(is_time_sensitive_external_query("Who is the current CEO of OpenAI?"))
        self.assertTrue(is_time_sensitive_external_query("What is the latest stock price of TCS?"))
        self.assertFalse(is_time_sensitive_external_query("Who won the 1983 Cricket World Cup?"))


if __name__ == "__main__":
    unittest.main()
