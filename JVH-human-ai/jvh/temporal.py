"""Temporal intelligence, controllable clock, timezone-aware calendar arithmetic,
and bi-temporal fact/event lifecycle for JVH Human AI (Phase 16).

Design principles:
- Pure Python standard library (`datetime`, `zoneinfo`, `calendar`, `re`, `dataclasses`, `enum`).
- Zero heavy dependencies, zero graph databases, zero extra LLM calls on the deterministic path.
- Controllable `ClockProvider` for deterministic, date-independent testing.
- Separates recording/message time from event occurrence/validity time (bitemporal model
  inspired by TimeML, Allen's interval algebra, and Graphiti — implemented inside the
  existing Phase 05.1/06 `MemoryStore` without creating a second authoritative store).
- Explicit ambiguity preservation (e.g. Hindi/Hinglish "kal" / "parso", yearless dates).
- Never auto-promotes planned/scheduled events to completed merely because the date passed.
- Never supersedes a current fact due to a tentative or future plan.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time as dt_time, timedelta, timezone
from enum import Enum
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


# ---------------------------------------------------------------------------
# Enumerations & Typed Contracts (Task 4)
# ---------------------------------------------------------------------------


class EventStatus(str, Enum):
    """Lifecycle status of a temporal fact or event."""

    PAST = "PAST"
    CURRENT = "CURRENT"
    PLANNED = "PLANNED"
    TENTATIVE = "TENTATIVE"
    SCHEDULED = "SCHEDULED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    SUPERSEDED = "SUPERSEDED"
    HYPOTHETICAL = "HYPOTHETICAL"
    UNKNOWN = "UNKNOWN"


class TemporalPrecision(str, Enum):
    EXACT_TIMESTAMP = "exact_timestamp"
    DATE = "date"
    MONTH = "month"
    YEAR = "year"
    WEEK = "week"
    RANGE = "range"
    UNSPECIFIED = "unspecified"


class TemporalCertainty(str, Enum):
    CONFIRMED = "confirmed"
    LIKELY = "likely"
    TENTATIVE = "tentative"
    AMBIGUOUS = "ambiguous"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class TemporalFact:
    """Minimal typed temporal representation attached to facts/events (bitemporal).

    Distinguishes:
    - `recorded_at`: when the user told JVH / when recorded (transaction time)
    - `event_start` / `event_end`: when the described event occurred or is planned (event time)
    - `valid_at` / `invalid_at`: interval during which the fact holds true (valid time)
    - `reference_time` + `timezone`: anchor clock used to normalize relative expressions
    """

    subject: str = "user"
    predicate: str = ""
    value: str = ""
    source_message_id: str = ""
    time_expression: str = ""
    normalized_value: str | None = None
    reference_time: str = ""
    timezone_name: str = "UTC"
    event_start: str | None = None
    event_end: str | None = None
    precision: TemporalPrecision = TemporalPrecision.UNSPECIFIED
    status: EventStatus = EventStatus.UNKNOWN
    certainty: TemporalCertainty = TemporalCertainty.UNKNOWN
    valid_at: str | None = None
    invalid_at: str | None = None
    recorded_at: str = ""
    supersedes_fact_id: str | None = None
    authorized_scope: tuple[str, str, str] = ("", "", "")  # (user_id, profile_id, project_id)
    provenance: str = ""
    is_ambiguous: bool = False
    ambiguity_options: tuple[str, ...] = ()
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "predicate": self.predicate,
            "value": self.value,
            "source_message_id": self.source_message_id,
            "time_expression": self.time_expression,
            "normalized_value": self.normalized_value,
            "reference_time": self.reference_time,
            "timezone": self.timezone_name,
            "event_start": self.event_start,
            "event_end": self.event_end,
            "precision": self.precision.value,
            "status": self.status.value,
            "certainty": self.certainty.value,
            "valid_at": self.valid_at,
            "invalid_at": self.invalid_at,
            "recorded_at": self.recorded_at,
            "supersedes_fact_id": self.supersedes_fact_id,
            "provenance": self.provenance,
            "is_ambiguous": self.is_ambiguous,
            "ambiguity_options": list(self.ambiguity_options),
            "notes": self.notes,
        }


# ---------------------------------------------------------------------------
# Controllable Clock & Timezone Provider (Task 8)
# ---------------------------------------------------------------------------


def resolve_timezone(tz_name: str | None) -> tuple[ZoneInfo, bool, str]:
    """Return `(ZoneInfo, is_explicit, note)`. Falls back to UTC if missing/invalid."""
    if not tz_name or not tz_name.strip():
        return ZoneInfo("UTC"), False, "timezone_not_specified_assuming_utc"
    clean = tz_name.strip()
    try:
        return ZoneInfo(clean), True, "explicit_timezone"
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        return ZoneInfo("UTC"), False, f"invalid_timezone:{clean}:fallback_utc"


class ClockProvider:
    """Injectable clock with explicit timezone support for deterministic reasoning."""

    def __init__(
        self,
        *,
        fixed_now: datetime | None = None,
        default_tz: str = "UTC",
    ) -> None:
        self._fixed_now = fixed_now
        self._tz, self._tz_explicit, self._tz_note = resolve_timezone(default_tz)
        self.default_tz_name = self._tz.key

    @property
    def timezone_explicit(self) -> bool:
        return self._tz_explicit

    @property
    def timezone_note(self) -> str:
        return self._tz_note

    def now_utc(self) -> datetime:
        if self._fixed_now is not None:
            dt = self._fixed_now
            if dt.tzinfo is None:
                return dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        return datetime.now(timezone.utc)

    def now_local(self, tz_name: str | None = None) -> datetime:
        tz = self._tz if tz_name is None else resolve_timezone(tz_name)[0]
        return self.now_utc().astimezone(tz)

    def today_local(self, tz_name: str | None = None) -> date:
        return self.now_local(tz_name).date()

    def iso_now_utc(self) -> str:
        return self.now_utc().isoformat()


def check_local_time_ambiguity(
    local_dt: datetime,
    tz_name: str,
) -> dict[str, Any]:
    """Detect DST fold (ambiguous) or gap (nonexistent) wall-clock times in IANA timezone."""
    tz, explicit, note = resolve_timezone(tz_name)
    naive = local_dt.replace(tzinfo=None)
    dt0 = naive.replace(tzinfo=tz, fold=0)
    dt1 = naive.replace(tzinfo=tz, fold=1)
    # Gap check: round-trip through UTC changes wall clock
    rt0 = dt0.astimezone(timezone.utc).astimezone(tz)
    nonexistent = rt0.replace(tzinfo=None) != naive
    # Fold check: fold=0 and fold=1 produce different UTC offsets
    ambiguous = (not nonexistent) and (dt0.utcoffset() != dt1.utcoffset())
    return {
        "timezone": tz.key,
        "explicit": explicit,
        "note": note,
        "local_input": naive.isoformat(),
        "ambiguous_fold": ambiguous,
        "nonexistent_gap": nonexistent,
        "utc_fold_0": dt0.astimezone(timezone.utc).isoformat() if not nonexistent else None,
        "utc_fold_1": dt1.astimezone(timezone.utc).isoformat() if ambiguous else None,
    }


def convert_timezone(
    dt: datetime,
    from_tz: str,
    to_tz: str,
) -> dict[str, Any]:
    """Convert a wall-clock or aware datetime between two IANA timezones."""
    src_tz, src_ok, src_note = resolve_timezone(from_tz)
    dst_tz, dst_ok, dst_note = resolve_timezone(to_tz)
    if dt.tzinfo is None:
        aware_src = dt.replace(tzinfo=src_tz)
    else:
        aware_src = dt.astimezone(src_tz)
    aware_dst = aware_src.astimezone(dst_tz)
    date_rollover = aware_dst.date() != aware_src.date()
    return {
        "source": aware_src.isoformat(),
        "source_tz": src_tz.key,
        "target": aware_dst.isoformat(),
        "target_tz": dst_tz.key,
        "utc": aware_src.astimezone(timezone.utc).isoformat(),
        "date_rollover": date_rollover,
        "source_tz_explicit": src_ok,
        "target_tz_explicit": dst_ok,
        "notes": [n for n in (src_note, dst_note) if n != "explicit_timezone"],
    }


# ---------------------------------------------------------------------------
# Calendar Calculations (Task 9)
# ---------------------------------------------------------------------------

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

_NUMBER_WORDS: dict[str, int] = {
    "a": 1, "an": 1, "one": 1, "ek": 1,
    "two": 2, "do": 2,
    "three": 3, "teen": 3,
    "four": 4, "char": 4, "chaar": 4,
    "five": 5, "paanch": 5, "panch": 5,
    "six": 6, "chhe": 6, "che": 6,
    "seven": 7, "saat": 7,
    "eight": 8, "aath": 8,
    "nine": 9, "nau": 9,
    "ten": 10, "das": 10,
}


def is_leap_year(year: int) -> bool:
    return calendar.isleap(year)


def build_valid_date(year: int, month: int, day: int) -> tuple[date | None, str | None]:
    """Validate and construct a Gregorian calendar date with explicit error reason."""
    if not (1 <= year <= 9999):
        return None, f"Year {year} is out of supported range (1-9999)."
    if not (1 <= month <= 12):
        return None, f"Month {month} is invalid (must be 1-12)."
    max_day = calendar.monthrange(year, month)[1]
    if not (1 <= day <= max_day):
        month_name = calendar.month_name[month]
        if month == 2 and day == 29 and not is_leap_year(year):
            return None, f"Invalid date: February 29, {year} does not exist because {year} is not a leap year."
        return None, f"Invalid date: {month_name} {day}, {year} does not exist ({month_name} {year} has {max_day} days)."
    return date(year, month, day), None


def calendar_days_between(d1: date, d2: date) -> int:
    """Exact calendar-day difference |d2 - d1| (never approximates months/years)."""
    return abs((d2 - d1).days)


def signed_calendar_days(d1: date, d2: date) -> int:
    """Signed calendar-day difference (d2 - d1)."""
    return (d2 - d1).days


def elapsed_hours_between(dt1: datetime, dt2: datetime) -> float:
    """Exact elapsed UTC hours between two timezone-aware datetimes."""
    u1 = dt1.astimezone(timezone.utc) if dt1.tzinfo else dt1.replace(tzinfo=timezone.utc)
    u2 = dt2.astimezone(timezone.utc) if dt2.tzinfo else dt2.replace(tzinfo=timezone.utc)
    return round((u2 - u1).total_seconds() / 3600.0, 6)


def add_days_to_date(d: date, days: int) -> date:
    return d + timedelta(days=days)


def weekday_of_date(d: date) -> str:
    return d.strftime("%A")


def format_day_unit(n: int) -> str:
    return "day" if abs(n) == 1 else "days"


def parse_explicit_date_token(text: str) -> tuple[int | None, int | None, int | None]:
    """Parse `(year_or_None, month, day)` from strings like 'Feb 28, 2024', '28 Feb 2024', '2024-02-28'."""
    s = (text or "").strip()
    m_iso = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m_iso:
        return int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
    m_mdy = re.fullmatch(r"([a-zA-Z]+)\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s*,?\s*(\d{4}))?", s)
    if m_mdy and m_mdy.group(1).lower() in _MONTHS:
        yr = int(m_mdy.group(3)) if m_mdy.group(3) else None
        return yr, _MONTHS[m_mdy.group(1).lower()], int(m_mdy.group(2))
    m_dmy = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-zA-Z]+)(?:\s*,?\s*(\d{4}))?", s)
    if m_dmy and m_dmy.group(2).lower() in _MONTHS:
        yr = int(m_dmy.group(3)) if m_dmy.group(3) else None
        return yr, _MONTHS[m_dmy.group(2).lower()], int(m_dmy.group(1))
    return None, None, None


# ---------------------------------------------------------------------------
# Relative Date Parser (EN / HI / Hinglish, Task 7)
# ---------------------------------------------------------------------------

_PAST_TENSE_CUE_RE = re.compile(
    r"\b(?:was|were|did|had|went|moved|told|happened|finished|completed|cancelled|canceled|"
    r"tha|thi|the|gaya|gayi|gaye|hua|hui|hue|kiya|kiye|diya|mila|mili|aaya|aayi|bata|bataya)\b",
    re.I,
)
_FUTURE_TENSE_CUE_RE = re.compile(
    r"\b(?:will|shall|going\s+to|gonna|plan(?:ning)?\s+to|might|maybe|probably|hope\s+to|"
    r"hai|hoga|hogi|honge|jaunga|jaungi|jaunga|karunga|karungi|aaunga|aayega|aayegi|milenge)\b",
    re.I,
)

_MONTH_PATTERN = r"(?:january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sept|sep|october|oct|november|nov|december|dec)"


def _parse_count_word(tok: str) -> int | None:
    t = (tok or "").strip().lower()
    if t.isdigit():
        return int(t)
    return _NUMBER_WORDS.get(t)


def _shift_month(ref: date, months: int) -> tuple[str, str]:
    total = (ref.year * 12 + (ref.month - 1)) + months
    yr = total // 12
    mo = (total % 12) + 1
    last_day = calendar.monthrange(yr, mo)[1]
    return date(yr, mo, 1).isoformat(), date(yr, mo, last_day).isoformat()


def _shift_week(ref: date, weeks: int) -> tuple[str, str]:
    monday = ref - timedelta(days=ref.weekday()) + timedelta(weeks=weeks)
    sunday = monday + timedelta(days=6)
    return monday.isoformat(), sunday.isoformat()


@dataclass(frozen=True)
class ParsedRelativeTime:
    expression: str
    normalized_value: str | None
    start_date: str | None
    end_date: str | None
    precision: TemporalPrecision
    certainty: TemporalCertainty
    reference_date: str
    timezone_name: str
    is_ambiguous: bool = False
    ambiguity_options: tuple[str, ...] = ()
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "expression": self.expression,
            "normalized_value": self.normalized_value,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "precision": self.precision.value,
            "certainty": self.certainty.value,
            "reference_date": self.reference_date,
            "timezone": self.timezone_name,
            "is_ambiguous": self.is_ambiguous,
            "ambiguity_options": list(self.ambiguity_options),
            "note": self.note,
        }


def parse_relative_date(
    text: str,
    *,
    clock: ClockProvider | None = None,
    tz_name: str | None = None,
) -> ParsedRelativeTime | None:
    """Resolve English, Hindi, and Hinglish relative date expressions using `clock` and `tz_name`."""
    clk = clock or ClockProvider()
    tz, _explicit, _tz_note = resolve_timezone(tz_name or clk.default_tz_name)
    ref = clk.today_local(tz.key)
    ref_iso = ref.isoformat()
    s = (text or "").strip()
    low = s.lower()

    def _exact_day(expr: str, d: date, note: str = "") -> ParsedRelativeTime:
        iso = d.isoformat()
        return ParsedRelativeTime(
            expression=expr,
            normalized_value=iso,
            start_date=iso,
            end_date=iso,
            precision=TemporalPrecision.DATE,
            certainty=TemporalCertainty.CONFIRMED,
            reference_date=ref_iso,
            timezone_name=tz.key,
            note=note,
        )

    # Multi-word expressions first
    if re.search(r"\b(?:the\s+)?day\s+after\s+tomorrow\b", low):
        return _exact_day("day after tomorrow", ref + timedelta(days=2))
    if re.search(r"\b(?:the\s+)?day\s+before\s+yesterday\b", low):
        return _exact_day("day before yesterday", ref - timedelta(days=2))

    # Numeric/word offsets EN: "two days ago", "3 days ago", "in three weeks", "in 5 days"
    m_ago = re.search(r"\b(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)\s+(day|days|week|weeks|month|months|year|years)\s+ago\b", low)
    if m_ago:
        n = _parse_count_word(m_ago.group(1))
        unit = m_ago.group(2)
        if n is not None:
            if unit.startswith("day"):
                return _exact_day(m_ago.group(0), ref - timedelta(days=n))
            if unit.startswith("week"):
                st, en = _shift_week(ref, -n)
                return ParsedRelativeTime(m_ago.group(0), f"{st}..{en}", st, en, TemporalPrecision.WEEK, TemporalCertainty.CONFIRMED, ref_iso, tz.key)
            if unit.startswith("month"):
                st, en = _shift_month(ref, -n)
                return ParsedRelativeTime(m_ago.group(0), st[:7], st, en, TemporalPrecision.MONTH, TemporalCertainty.CONFIRMED, ref_iso, tz.key)
            if unit.startswith("year"):
                yr = ref.year - n
                return ParsedRelativeTime(m_ago.group(0), str(yr), f"{yr}-01-01", f"{yr}-12-31", TemporalPrecision.YEAR, TemporalCertainty.CONFIRMED, ref_iso, tz.key)

    m_in = re.search(r"\bin\s+(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)\s+(day|days|week|weeks|month|months|year|years)\b", low)
    if m_in:
        n = _parse_count_word(m_in.group(1))
        unit = m_in.group(2)
        if n is not None:
            if unit.startswith("day"):
                return _exact_day(m_in.group(0), ref + timedelta(days=n))
            if unit.startswith("week"):
                st, en = _shift_week(ref, n)
                return ParsedRelativeTime(m_in.group(0), f"{st}..{en}", st, en, TemporalPrecision.WEEK, TemporalCertainty.CONFIRMED, ref_iso, tz.key)
            if unit.startswith("month"):
                st, en = _shift_month(ref, n)
                return ParsedRelativeTime(m_in.group(0), st[:7], st, en, TemporalPrecision.MONTH, TemporalCertainty.CONFIRMED, ref_iso, tz.key)
            if unit.startswith("year"):
                yr = ref.year + n
                return ParsedRelativeTime(m_in.group(0), str(yr), f"{yr}-01-01", f"{yr}-12-31", TemporalPrecision.YEAR, TemporalCertainty.CONFIRMED, ref_iso, tz.key)

    # Hinglish offsets: "do din pehle", "teen hafte baad", "2 din pehle"
    m_hi_ago = re.search(r"\b(\d+|ek|do|teen|char|chaar|paanch|panch|chhe|saat|aath|nau|das)\s+(din|hafte|hafta|mahine|mahina|saal)\s+pehle\b", low)
    if m_hi_ago:
        n = _parse_count_word(m_hi_ago.group(1))
        unit = m_hi_ago.group(2)
        if n is not None:
            if unit == "din":
                return _exact_day(m_hi_ago.group(0), ref - timedelta(days=n), note="hinglish_offset")
            if unit in ("hafte", "hafta"):
                st, en = _shift_week(ref, -n)
                return ParsedRelativeTime(m_hi_ago.group(0), f"{st}..{en}", st, en, TemporalPrecision.WEEK, TemporalCertainty.CONFIRMED, ref_iso, tz.key, note="hinglish_offset")
            if unit in ("mahine", "mahina"):
                st, en = _shift_month(ref, -n)
                return ParsedRelativeTime(m_hi_ago.group(0), st[:7], st, en, TemporalPrecision.MONTH, TemporalCertainty.CONFIRMED, ref_iso, tz.key, note="hinglish_offset")
            if unit == "saal":
                yr = ref.year - n
                return ParsedRelativeTime(m_hi_ago.group(0), str(yr), f"{yr}-01-01", f"{yr}-12-31", TemporalPrecision.YEAR, TemporalCertainty.CONFIRMED, ref_iso, tz.key, note="hinglish_offset")

    m_hi_after = re.search(r"\b(\d+|ek|do|teen|char|chaar|paanch|panch|chhe|saat|aath|nau|das)\s+(din|hafte|hafta|mahine|mahina|saal)\s+baad\b", low)
    if m_hi_after:
        n = _parse_count_word(m_hi_after.group(1))
        unit = m_hi_after.group(2)
        if n is not None:
            if unit == "din":
                return _exact_day(m_hi_after.group(0), ref + timedelta(days=n), note="hinglish_offset")
            if unit in ("hafte", "hafta"):
                st, en = _shift_week(ref, n)
                return ParsedRelativeTime(m_hi_after.group(0), f"{st}..{en}", st, en, TemporalPrecision.WEEK, TemporalCertainty.CONFIRMED, ref_iso, tz.key, note="hinglish_offset")
            if unit in ("mahine", "mahina"):
                st, en = _shift_month(ref, n)
                return ParsedRelativeTime(m_hi_after.group(0), st[:7], st, en, TemporalPrecision.MONTH, TemporalCertainty.CONFIRMED, ref_iso, tz.key, note="hinglish_offset")
            if unit == "saal":
                yr = ref.year + n
                return ParsedRelativeTime(m_hi_after.group(0), str(yr), f"{yr}-01-01", f"{yr}-12-31", TemporalPrecision.YEAR, TemporalCertainty.CONFIRMED, ref_iso, tz.key, note="hinglish_offset")

    # Week / month / year (EN + Hinglish)
    if re.search(r"\b(?:last\s+week|pichle\s+hafte|pichhle\s+hafte)\b", low):
        st, en = _shift_week(ref, -1)
        return ParsedRelativeTime("last week", f"{st}..{en}", st, en, TemporalPrecision.WEEK, TemporalCertainty.CONFIRMED, ref_iso, tz.key)
    if re.search(r"\b(?:next\s+week|agle\s+hafte|agli\s+hafta)\b", low):
        st, en = _shift_week(ref, 1)
        return ParsedRelativeTime("next week", f"{st}..{en}", st, en, TemporalPrecision.WEEK, TemporalCertainty.CONFIRMED, ref_iso, tz.key)
    if re.search(r"\b(?:last\s+month|pichle\s+mahine|pichhle\s+mahine)\b", low):
        st, en = _shift_month(ref, -1)
        return ParsedRelativeTime("last month", st[:7], st, en, TemporalPrecision.MONTH, TemporalCertainty.CONFIRMED, ref_iso, tz.key)
    if re.search(r"\b(?:next\s+month|agle\s+mahine|agli\s+month|agle\s+month)\b", low):
        st, en = _shift_month(ref, 1)
        return ParsedRelativeTime("next month", st[:7], st, en, TemporalPrecision.MONTH, TemporalCertainty.CONFIRMED, ref_iso, tz.key)
    if re.search(r"\b(?:last\s+year|pichle\s+saal|pichhle\s+saal)\b", low):
        yr = ref.year - 1
        return ParsedRelativeTime("last year", str(yr), f"{yr}-01-01", f"{yr}-12-31", TemporalPrecision.YEAR, TemporalCertainty.CONFIRMED, ref_iso, tz.key)
    if re.search(r"\b(?:next\s+year|agle\s+saal)\b", low):
        yr = ref.year + 1
        return ParsedRelativeTime("next year", str(yr), f"{yr}-01-01", f"{yr}-12-31", TemporalPrecision.YEAR, TemporalCertainty.CONFIRMED, ref_iso, tz.key)

    # Unambiguous single-word EN / Hinglish
    if re.search(r"\b(?:today|aaj)\b", low):
        return _exact_day("today", ref)
    if re.search(r"\byesterday\b", low):
        return _exact_day("yesterday", ref - timedelta(days=1))
    if re.search(r"\btomorrow\b", low):
        return _exact_day("tomorrow", ref + timedelta(days=1))

    # Ambiguous Hindi/Hinglish: "kal" (yesterday vs tomorrow) and "parso" (2 days ago vs 2 days ahead)
    if re.search(r"\bkal\b", low):
        has_past = bool(_PAST_TENSE_CUE_RE.search(low))
        has_future = bool(_FUTURE_TENSE_CUE_RE.search(low))
        yest = (ref - timedelta(days=1)).isoformat()
        tmrw = (ref + timedelta(days=1)).isoformat()
        if has_past and not has_future:
            return ParsedRelativeTime(
                expression="kal",
                normalized_value=yest,
                start_date=yest,
                end_date=yest,
                precision=TemporalPrecision.DATE,
                certainty=TemporalCertainty.LIKELY,
                reference_date=ref_iso,
                timezone_name=tz.key,
                is_ambiguous=False,
                note="kal_resolved_past_by_tense",
            )
        if has_future and not has_past:
            return ParsedRelativeTime(
                expression="kal",
                normalized_value=tmrw,
                start_date=tmrw,
                end_date=tmrw,
                precision=TemporalPrecision.DATE,
                certainty=TemporalCertainty.LIKELY,
                reference_date=ref_iso,
                timezone_name=tz.key,
                is_ambiguous=False,
                note="kal_resolved_future_by_tense",
            )
        return ParsedRelativeTime(
            expression="kal",
            normalized_value=None,
            start_date=None,
            end_date=None,
            precision=TemporalPrecision.DATE,
            certainty=TemporalCertainty.AMBIGUOUS,
            reference_date=ref_iso,
            timezone_name=tz.key,
            is_ambiguous=True,
            ambiguity_options=(f"yesterday:{yest}", f"tomorrow:{tmrw}"),
            note="kal_ambiguous_yesterday_or_tomorrow",
        )

    if re.search(r"\bparso\b", low):
        has_past = bool(_PAST_TENSE_CUE_RE.search(low))
        has_future = bool(_FUTURE_TENSE_CUE_RE.search(low))
        d_past = (ref - timedelta(days=2)).isoformat()
        d_fut = (ref + timedelta(days=2)).isoformat()
        if has_past and not has_future:
            return ParsedRelativeTime(
                expression="parso",
                normalized_value=d_past,
                start_date=d_past,
                end_date=d_past,
                precision=TemporalPrecision.DATE,
                certainty=TemporalCertainty.LIKELY,
                reference_date=ref_iso,
                timezone_name=tz.key,
                is_ambiguous=False,
                note="parso_resolved_past_by_tense",
            )
        if has_future and not has_past:
            return ParsedRelativeTime(
                expression="parso",
                normalized_value=d_fut,
                start_date=d_fut,
                end_date=d_fut,
                precision=TemporalPrecision.DATE,
                certainty=TemporalCertainty.LIKELY,
                reference_date=ref_iso,
                timezone_name=tz.key,
                is_ambiguous=False,
                note="parso_resolved_future_by_tense",
            )
        return ParsedRelativeTime(
            expression="parso",
            normalized_value=None,
            start_date=None,
            end_date=None,
            precision=TemporalPrecision.DATE,
            certainty=TemporalCertainty.AMBIGUOUS,
            reference_date=ref_iso,
            timezone_name=tz.key,
            is_ambiguous=True,
            ambiguity_options=(f"day_before_yesterday:{d_past}", f"day_after_tomorrow:{d_fut}"),
            note="parso_ambiguous_past_or_future",
        )

    return None


# ---------------------------------------------------------------------------
# Temporal Lifecycle Classifier (Tasks 5, 6, 14, 15)
# ---------------------------------------------------------------------------

_CANCEL_RE = re.compile(
    r"\b(?:cancel(?:led|ed|ing)?|called\s+off|scrapped|dropped\s+the\s+plan|plan\s+cancel\s+ho\s+gaya|radd\s+ho\s+gaya|nahi\s+ja\s+raha)\b",
    re.I,
)
_RESCHEDULE_RE = re.compile(
    r"\b(?:reschedul(?:ed|e)|postponed\s+to|shifted\s+to|pushed\s+to|"
    r"actually[,\s]+it\s+(?:got\s+)?(?:moved|changed|shifted)|"
    r"(?:it|meeting|interview|flight|appointment|plan|event)\s+(?:got\s+|was\s+)?moved\s+to)\b",
    re.I,
)
_HYPOTHETICAL_RE = re.compile(
    r"\b(?:imagine|suppose|if\s+i\s+(?:were|had|moved|went)|hypothetical(?:ly)?|in\s+a\s+story|fictional|what\s+if)\b",
    re.I,
)
_TENTATIVE_RE = re.compile(
    r"\b(?:might|maybe|probably|thinking\s+(?:of|about)|considering|possibly|shayad|soch\s+raha|soch\s+rahi|plan\s+hai\s+shayad)\b",
    re.I,
)
_PLANNED_FUTURE_RE = re.compile(
    r"\b(?:am\s+moving|will\s+move|going\s+to\s+move|moving\s+to|planning\s+to|plan\s+to|have\s+an?\s+(?:interview|meeting|flight|trip)|scheduled\s+for|jane\s+ka\s+plan|ja\s+raha\s+hoon\s+agle|jaungi\s+agle|jaunga\s+agle|will\s+go|going\s+to\s+visit)\b",
    re.I,
)
_HISTORICAL_RE = re.compile(
    r"\b(?:used\s+to|previously|formerly|earlier\s+i|in\s+the\s+past|pehle\s+main|pehle\s+\w+\s+mein\s+rehta\s+tha|rehta\s+tha|rehti\s+thi|last\s+year\s+i\s+preferred|last\s+year\s+i\s+lived|last\s+year\s+i\s+worked)\b",
    re.I,
)
_COMPLETED_RE = re.compile(
    r"\b(?:moved\s+to|completed|finished|done\s+with|attended|already\s+went|visited|shifted\s+to|ho\s+gaya\s+complete|kar\s+liya)\b",
    re.I,
)
_CURRENT_RE = re.compile(
    r"\b(?:currently|right\s+now|at\s+present|now\s+i\s+(?:live|use|work|prefer)|i\s+live\s+in|ab\s+main|ab\s+\w+\s+mein\s+rehta\s+hoon|rehta\s+hoon|rehti\s+hoon)\b",
    re.I,
)


def classify_event_status(
    text: str,
    *,
    clock: ClockProvider | None = None,
    tz_name: str | None = None,
) -> tuple[EventStatus, TemporalCertainty, bool]:
    """Classify the temporal lifecycle status of a statement.

    Returns `(EventStatus, TemporalCertainty, may_supersede_current_fact)`.
    Core invariants:
    - Hypothetical, tentative, planned, scheduled, and cancelled statements NEVER supersede current facts.
    - Historical statements ("used to", "pehle ... tha") NEVER supersede current facts.
    - Only confirmed CURRENT / COMPLETED updates or explicit corrections may supersede.
    """
    low = (text or "").strip().lower()
    if not low:
        return EventStatus.UNKNOWN, TemporalCertainty.UNKNOWN, False

    if _HYPOTHETICAL_RE.search(low):
        return EventStatus.HYPOTHETICAL, TemporalCertainty.UNKNOWN, False

    if _CANCEL_RE.search(low):
        return EventStatus.CANCELLED, TemporalCertainty.CONFIRMED, False

    if _TENTATIVE_RE.search(low):
        return EventStatus.TENTATIVE, TemporalCertainty.TENTATIVE, False

    if _RESCHEDULE_RE.search(low):
        return EventStatus.SCHEDULED, TemporalCertainty.CONFIRMED, False

    if _HISTORICAL_RE.search(low):
        return EventStatus.PAST, TemporalCertainty.CONFIRMED, False

    if _PLANNED_FUTURE_RE.search(low):
        # "I have an interview on Monday" -> SCHEDULED; "planning to / moving next week" -> PLANNED
        if re.search(r"\b(?:have\s+an?\s+(?:interview|meeting|flight|exam|appointment)|scheduled\s+for)\b", low):
            return EventStatus.SCHEDULED, TemporalCertainty.CONFIRMED, False
        return EventStatus.PLANNED, TemporalCertainty.LIKELY, False

    if _CURRENT_RE.search(low):
        return EventStatus.CURRENT, TemporalCertainty.CONFIRMED, True

    if _COMPLETED_RE.search(low):
        # Check whether it's actually a future plan disguised with "moved" (e.g. "getting moved next week")
        if re.search(r"\b(?:will|next\s+week|next\s+month|tomorrow)\b", low):
            return EventStatus.PLANNED, TemporalCertainty.LIKELY, False
        return EventStatus.COMPLETED, TemporalCertainty.CONFIRMED, True

    # Fallback: check Hinglish "kal ... tha" vs "kal ... hai"
    rel = parse_relative_date(text, clock=clock, tz_name=tz_name)
    if rel is not None:
        if rel.is_ambiguous:
            return EventStatus.UNKNOWN, TemporalCertainty.AMBIGUOUS, False
        if rel.note.endswith("past_by_tense"):
            return EventStatus.PAST, TemporalCertainty.LIKELY, False
        if rel.note.endswith("future_by_tense"):
            return EventStatus.SCHEDULED, TemporalCertainty.LIKELY, False

    return EventStatus.UNKNOWN, TemporalCertainty.UNKNOWN, False


def build_temporal_fact_from_statement(
    text: str,
    *,
    subject: str = "user",
    predicate: str = "",
    value: str = "",
    source_message_id: str = "",
    clock: ClockProvider | None = None,
    tz_name: str | None = None,
    authorized_scope: tuple[str, str, str] = ("", "", ""),
) -> TemporalFact:
    """Construct a bitemporal `TemporalFact` keeping event time strictly separate from recording time."""
    clk = clock or ClockProvider()
    tz, _explicit, tz_note = resolve_timezone(tz_name or clk.default_tz_name)
    now_iso = clk.iso_now_utc()
    status, certainty, _may_sup = classify_event_status(text, clock=clk, tz_name=tz.key)
    rel = parse_relative_date(text, clock=clk, tz_name=tz.key)
    return TemporalFact(
        subject=subject,
        predicate=predicate,
        value=value,
        source_message_id=source_message_id,
        time_expression=rel.expression if rel else "",
        normalized_value=rel.normalized_value if rel else None,
        reference_time=now_iso,
        timezone_name=tz.key,
        event_start=rel.start_date if rel else None,
        event_end=rel.end_date if rel else None,
        precision=rel.precision if rel else TemporalPrecision.UNSPECIFIED,
        status=status,
        certainty=TemporalCertainty.AMBIGUOUS if (rel and rel.is_ambiguous) else certainty,
        valid_at=rel.start_date if (rel and status in (EventStatus.CURRENT, EventStatus.COMPLETED)) else None,
        invalid_at=None,
        recorded_at=now_iso,
        authorized_scope=authorized_scope,
        provenance=f"msg:{source_message_id}" if source_message_id else "turn_statement",
        is_ambiguous=bool(rel and rel.is_ambiguous),
        ambiguity_options=rel.ambiguity_options if rel else (),
        notes=rel.note if rel else tz_note,
    )


def resolve_overdue_event_status(event: TemporalFact, *, clock: ClockProvider | None = None) -> EventStatus:
    """Never auto-mark a PLANNED/SCHEDULED event as COMPLETED just because its date has passed."""
    clk = clock or ClockProvider()
    if event.status in (EventStatus.PLANNED, EventStatus.SCHEDULED, EventStatus.TENTATIVE):
        if event.event_end:
            try:
                end_d = date.fromisoformat(event.event_end[:10])
                if end_d < clk.today_local(event.timezone_name):
                    return EventStatus.UNKNOWN
            except ValueError:
                pass
    return event.status


# ---------------------------------------------------------------------------
# Time-Sensitive External Knowledge Detector (Task 16)
# ---------------------------------------------------------------------------

_TIME_SENSITIVE_EXTERNAL_RE = re.compile(
    r"(?i)(?:\b(?:current|latest|today(?:'s)?|right\s+now|live)\s+(?:weather|stock\s+price|market\s+price|share\s+price|bitcoin\s+price|price\s+of|news|exchange\s+rate|score|software\s+release|version\s+of)\b|"
    r"\bwho\s+is\s+the\s+current\s+(?:president|prime\s+minister|ceo|pm|cm|governor|mayor)\b|"
    r"\bwhat\s+happened\s+in\s+the\s+news\s+today\b|"
    r"\baaj\s+ka\s+(?:mausam|weather|news|price|rate)\b|"
    r"\bcurrent\s+officeholder\b)"
)


def is_time_sensitive_external_query(text: str) -> bool:
    """Detect questions requiring live/current external knowledge unavailable offline."""
    return bool(_TIME_SENSITIVE_EXTERNAL_RE.search(text or ""))
