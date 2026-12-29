"""Lightweight, consent-first, provenance-tracked memory architecture for JVH Human AI.

Strictly separates:
1. Current conversation history (message_id, session_id, role, content, position, timestamp)
2. Explicitly confirmed user facts & preferences (with provenance: source_role, source_message_id, status)
3. Historical corrections (latest explicit correction supersedes old value)
4. Temporary task information (session-only)
5. Active book context (prevents cross-document leakage)
6. Optional persistent memory (opt-in JSON per user_id; editable & deletable)

Design rules:
- Zero global mutable state -> zero cross-user or cross-session leakage.
- Zero hardcoded personal values (works for any name, college, field, language, startup).
- Assistant messages NEVER become confirmed user facts.
- Clauses about friends, family, fictional characters, hypotheticals, or negations are excluded.
- Debug logs (JVH_DEBUG=1) log counts/events ONLY, never private values.
"""

from __future__ import annotations

import json
import os
import re
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MEMORY_DIR = Path(__file__).resolve().parent / "data" / "memory"


def _mem_debug(msg: str) -> None:
    if os.environ.get("JVH_DEBUG") == "1":
        print(f"[MEMORY] {msg}", file=sys.stderr, flush=True)


_EMOTION_VALUES = {
    "sad", "happy", "angry", "anxious", "depressed", "lonely", "stressed",
    "scared", "afraid", "guilty", "embarrassed", "overwhelmed", "upset", "hurt",
}
_FILLER_VALUES = {
    "now", "actually", "currently", "not", "is", "are", "was", "a", "an", "the",
    "very", "really", "also", "just", "only", "that", "this", "it", "more", "less",
}

# Clause-level guards: exclude third-party, fictional, and hypothetical statements
_THIRD_PARTY_CLAUSE_RE = re.compile(
    r"(?i)\b(?:my\s+(?:friend|brother|sister|roommate|cousin|colleague|classmate|partner|girlfriend|boyfriend|father|mother|mom|dad|boss)|"
    r"a\s+(?:friend|character|person|guy|girl)\s+named|"
    r"writing\s+a\s+(?:story|novel|book)\s+about|"
    r"fictional\s+character|in\s+my\s+story|suppose\s+i|for\s+example|hypothetically|what\s+if\s+i|"
    r"apne\s+dost|mere\s+dost)\b"
)
_NEGATION_RE = re.compile(
    r"(?i)\b(?:i\s+do\s+not|i\s+don'?t|i\s+never|not\s+my|apne\s+baare\s+mein\s+nahi|nahi\s+padh(?:ta|ti))\b"
)

# General extractors (English + Hinglish)
_NAME_RE = re.compile(r"\b(?:[Mm]y\s+name\s+is|[Mm]era\s+naam)\s+([A-Z][a-z]+)\b")
_CITY_RE = re.compile(r"\b[Ii]\s+live\s+in\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b")
_STUDY_FIELD_AT_INST_RE = re.compile(
    r"\b[Ii]\s+(?:am\s+studying|study)\s+([A-Za-z][A-Za-z0-9 &,\-]+?)\s+at\s+([A-Z][A-Za-z0-9]+(?:\s+[A-Z][A-Za-z0-9]+){0,3})(?=[.,!?;\n]|$)"
)
_STUDY_AT_INST_RE = re.compile(
    r"\b[Ii]\s+(?:am\s+studying|study)\s+at\s+([A-Z][A-Za-z0-9]+(?:\s+[A-Z][A-Za-z0-9]+){0,3})(?=[.,!?;\n]|$)"
)
_MY_COLLEGE_RE = re.compile(
    r"\b[Mm]y\s+(?:college|university|school)\s+is\s+(?:now\s+|actually\s+)?([A-Z][A-Za-z0-9]+(?:\s+[A-Z][A-Za-z0-9]+){0,3})(?=[.,!?;\n]|$)"
)
_KNOWN_PROG_LANGS = frozenset({
    "python", "go", "golang", "rust", "java", "javascript", "js", "typescript", "ts",
    "c", "c++", "cpp", "c#", "csharp", "kotlin", "swift", "ruby", "php", "scala",
    "r", "sql", "julia", "dart", "elixir", "haskell", "lua", "perl", "matlab",
    "bash", "shell", "solidity", "zig",
})

# Only treat "I prefer X" / "Mujhe X pasand hai" as favorite_language when X is a known programming language
# OR the sentence explicitly says "programming language" / "language".
_LANG_TOKEN = r"(C\+\+|C#|[A-Za-z][A-Za-z0-9#+\-]*)"
_EXPLICIT_PROG_LANG_RE = re.compile(
    rf"\b(?:my\s+(?:favorite|favourite)\s+(?:programming\s+)?language\s+is(?:\s+now|\s+actually|\s+currently)?)\s+{_LANG_TOKEN}(?=\s|[.,!?;]|$)",
    re.I,
)
_PREFER_LANG_RE = re.compile(
    rf"\b(?:i\s+(?:now\s+)?prefer|i\s+switched\s+to)\s+{_LANG_TOKEN}(?=\s|[.,!?;]|$)",
    re.I,
)
_HNG_LANG_RE = re.compile(
    rf"\b(?:ab\s+)?mujhe\s+(?:(?:C\+\+|C#|[A-Za-z0-9#+\-]+)\s+se\s+zyada\s+)?{_LANG_TOKEN}(?:\s+programming\s+language)?\s+pasand\s+hai\b",
    re.I,
)
_STARTUP_RE = re.compile(
    r"(?i)\b(?:building\s+a\s+(?:startup|company|project|app)\s+called|"
    r"my\s+(?:startup|project|app|company)(?:'s)?\s+name\s+is(?:\s+now|\s+actually)?|"
    r"correction:\s*it'?s\s+(?:actually\s+)?)\s*([A-Za-z][A-Za-z0-9 _\-]{1,40}?)(?=[.,!?;\n]|\s+and\s+|\s+which\s+|$)"
)
_CONV_STYLE_RE = re.compile(
    r"\bi\s+(?:also\s+)?prefer\s+(casual|formal|concise|brief|short|detailed)\s+(?:conversations?|replies?|answers?|tone)\b",
    re.I,
)
_FORGET_RE = re.compile(r"\bforget\s+(?:my\s+)?([a-z_ ]{2,45}?)(?=[.,!?;\n]|$)", re.I)

_PRONOUN_SINGLE_RE = re.compile(r"\b(he|him|his|she|her|hers|it|its|that)\b", re.I)
_PROPER_NAME_RE = re.compile(r"\b([A-Z][a-z]{2,})\b")
_STOP_NAMES = {
    "What", "Where", "When", "Which", "Who", "Why", "How", "Tell", "Give", "Write",
    "Reply", "Correction", "Actually", "Please", "Remember", "Forget", "Based",
    "My", "Your", "The", "This", "That", "Yes", "No", "OK", "Hi", "Hello", "Hey",
    "Kese", "Kaise", "Kya", "Yaar", "Bhai", "Namaste", "Aaj", "Kal", "Abhi",
    "Python", "Go", "Rust", "Java", "Jaipur", "Mumbai", "Pune", "Delhi", "Kota",
    "Artificial", "Intelligence", "Data", "Science", "Human", "Google",
}

# Field aliases for deterministic profile lookup queries
# Use negative lookbehind on `name` so "startup name" / "girlfriend's name" does NOT also match personal `name`!
_QUERY_FIELD_MAP: list[tuple[str, str, str]] = [
    ("name", "name", r"(?<!startup )(?<!project )(?<!company )(?<!girlfriend's )(?<!boyfriend's )(?<!mother's )(?<!father's )(?<!pet's )\bname\b"),
    ("institution", "college", r"\b(?:college|university|school|institution|study)\b"),
    ("field_of_study", "field of study", r"\b(?:major|branch|field|degree|studying)\b"),
    ("favorite_language", "favorite programming language", r"\b(?:favorite\s+(?:programming\s+)?language|programming\s+language|language)\b"),
    ("startup_name", "startup name", r"\b(?:startup(?:\s+name)?|project(?:\s+name)?|company)\b"),
    ("city", "city", r"\b(?:city|hometown|live)\b"),
    ("conversation_style", "conversation style", r"\b(?:conversation\s+style|tone)\b"),
    ("birthday", "birthday", r"\b(?:birthday|date\s+of\s+birth|dob)\b"),
    ("girlfriend_name", "girlfriend's name", r"\bgirlfriend(?:'s)?\s*name\b"),
    ("boyfriend_name", "boyfriend's name", r"\bboyfriend(?:'s)?\s*name\b"),
    ("mother_name", "mother's name", r"\bmother(?:'s)?\s*name\b"),
    ("father_name", "father's name", r"\bfather(?:'s)?\s*name\b"),
    ("favorite_food", "favorite food", r"\b(?:favorite|favourite)\s+food\b"),
    ("address", "address", r"\baddress\b"),
    ("phone", "phone number", r"\bphone(?:\s+number)?\b"),
]

_PROFILE_QUERY_RE = re.compile(
    r"(?i)(?:tell\s+me\s+my\b|what\s+have\s+i\s+(?:explicitly\s+)?told\s+you\b|"
    r"what\s+do\s+you\s+(?:remember|know)\s+about\s+me(?:self)?\b|"
    r"what\s+is\s+my\s+(?:name|college|favorite|favourite|startup|project|city|birthday|food)|"
    r"what\s+language\s+do\s+i\s+prefer|summarize\s+(?:what\s+you\s+know\s+about\s+me(?:self)?|our\s+conversation|this\s+conversation)|"
    r"list\s+(?:my|all)\s+(?:facts|preferences|details))"
)


def _safe_id(raw: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_\-]", "_", raw.strip() or "default")[:64]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _split_clauses(text: str) -> list[str]:
    """Split on sentence boundaries so 'My friend Rahul... . I study at...' stays isolated."""
    parts = re.split(r"(?<=[.!?।])\s+|\n+", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


@dataclass
class SessionMemory:
    user_id: str = "local_default"
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    active_book_id: str | None = None
    persistent_enabled: bool = False
    preferences: dict[str, str] = field(default_factory=dict)             # Synced flat view for backward compat
    fact_records: dict[str, dict[str, Any]] = field(default_factory=dict) # Provenance-backed confirmed facts
    corrections: dict[str, dict[str, str]] = field(default_factory=dict)  # key -> {old, new}
    task_notes: dict[str, str] = field(default_factory=dict)              # Layer 4: session task info
    forgotten_keys: set[str] = field(default_factory=set)
    negated_facts: list[dict[str, str]] = field(default_factory=list)     # Explicitly negated claims
    recent_entities: list[str] = field(default_factory=list)
    conflicts: list[dict[str, str]] = field(default_factory=list)
    message_log: list[dict[str, Any]] = field(default_factory=list)       # Structured role-preserving history
    storage_dir: Path = MEMORY_DIR

    def _file_path(self) -> Path:
        return self.storage_dir / f"{_safe_id(self.user_id)}.json"

    def record_message(self, role: str, content: str, msg_id: str | None = None) -> str:
        """Append a role-separated message with unique ID, session ID, position & timestamp."""
        if role not in ("system", "user", "assistant"):
            raise ValueError(f"Invalid role: {role}")
        # Prevent exact back-to-back duplicate processing of the same user message
        if self.message_log and role == "user":
            last = self.message_log[-1]
            if last["role"] == "user" and last["content"].strip() == (content or "").strip():
                return last["message_id"]
        mid = msg_id or f"m{len(self.message_log) + 1}"
        self.message_log.append({
            "message_id": mid,
            "session_id": self.session_id,
            "role": role,
            "content": content,
            "position": len(self.message_log),
            "timestamp": _utc_now(),
        })
        return mid

    def set_preference(
        self,
        key: str,
        value: str,
        explicit: bool = True,
        source_role: str = "user",
        source_message_id: str | None = None,
    ) -> bool:
        """Store an explicitly confirmed USER preference with provenance; reject emotions/fillers/assistant text."""
        if not explicit or source_role != "user":
            return False
        k = key.strip().lower().replace(" ", "_")
        v = value.strip().rstrip(".,;:")
        if not k or not v or v.lower() in _FILLER_VALUES:
            return False
        if k in ("mood", "emotion", "feeling") or v.lower() in _EMOTION_VALUES:
            return False

        prev = self.preferences.get(k)
        if prev and prev.lower() != v.lower():
            self.corrections[k] = {"old": prev, "new": v}
            self.conflicts.append({"key": k, "old": prev, "new": v})
            _mem_debug(f"Correction applied: key={k}")
        self.forgotten_keys.discard(k)
        self.preferences[k] = v
        self.fact_records[k] = {
            "value": v,
            "source_role": "user",
            "source_message_id": source_message_id or f"m{len(self.message_log)}",
            "status": "confirmed",
            "timestamp": _utc_now(),
        }
        if self.persistent_enabled:
            self.save_persistent()
        return True

    def get_fact(self, key: str) -> str | None:
        k = key.strip().lower().replace(" ", "_")
        if k in self.forgotten_keys:
            return None
        return self.preferences.get(k)

    def forget(self, key: str) -> bool:
        raw_k = key.strip().lower().replace(" ", "_")
        # Map friendly names like "language" -> "favorite_language", "college" -> "institution"
        alias = {
            "language": "favorite_language",
            "programming_language": "favorite_language",
            "favorite_programming_language": "favorite_language",
            "favourite_programming_language": "favorite_language",
            "favourite_language": "favorite_language",
            "college": "institution",
            "university": "institution",
            "startup": "startup_name",
            "project": "startup_name",
        }
        k = alias.get(raw_k, raw_k)
        existed = (k in self.preferences) or (k in self.corrections) or (k in self.fact_records)
        self.preferences.pop(k, None)
        self.corrections.pop(k, None)
        self.fact_records.pop(k, None)
        self.forgotten_keys.add(k)
        if self.persistent_enabled:
            self.save_persistent()
        _mem_debug(f"Forgotten key={k} existed={existed}")
        return existed

    def forget_all(self) -> None:
        self.preferences.clear()
        self.corrections.clear()
        self.fact_records.clear()
        self.task_notes.clear()
        self.negated_facts.clear()
        self.recent_entities.clear()
        self.conflicts.clear()
        self.forgotten_keys.clear()
        self.message_log.clear()
        p = self._file_path()
        if p.exists():
            p.unlink()

    def clear_session(self) -> None:
        self.preferences.clear()
        self.corrections.clear()
        self.fact_records.clear()
        self.task_notes.clear()
        self.negated_facts.clear()
        self.recent_entities.clear()
        self.conflicts.clear()
        self.forgotten_keys.clear()
        self.message_log.clear()
        if self.persistent_enabled:
            self.load_persistent()

    def set_active_book(self, book_id: str | None) -> None:
        if self.active_book_id != book_id:
            self.active_book_id = book_id
            self.task_notes.clear()
            self.recent_entities.clear()

    def ingest_user_message(self, text: str, msg_id: str | None = None) -> list[str]:
        """Extract explicit USER facts, corrections & forget commands with clause-level attribution guards."""
        events: list[str] = []
        mid = self.record_message("user", text, msg_id=msg_id)
        _mem_debug("User message processed")

        # Explicit forget commands ("forget my city", "forget language")
        for m in _FORGET_RE.finditer(text or ""):
            fk = m.group(1).strip().lower()
            self.forget(fk)
            events.append(f"forgot:{fk}")

        for clause in _split_clauses(text):
            low = clause.lower()

            # Skip third-party, fictional, and hypothetical clauses completely
            if _THIRD_PARTY_CLAUSE_RE.search(clause):
                continue

            # Explicit negations MUST NOT become positive facts
            if _NEGATION_RE.search(clause):
                neg_m = _STUDY_AT_INST_RE.search(clause) or re.search(r"(?:study|live)\s+(?:at|in)\s+([A-Z][A-Za-z0-9 ]{1,30})", clause)
                if neg_m:
                    self.negated_facts.append({"clause": clause, "value": neg_m.group(1).strip(), "source_message_id": mid})
                    events.append("recorded_negation")
                continue

            m_name = _NAME_RE.search(clause)
            if m_name and "forget name" not in low:
                if self.set_preference("name", m_name.group(1), source_role="user", source_message_id=mid):
                    events.append("set:name")

            m_city = _CITY_RE.search(clause)
            if m_city and "forget city" not in low:
                if self.set_preference("city", m_city.group(1), source_role="user", source_message_id=mid):
                    events.append("set:city")

            m_sf = _STUDY_FIELD_AT_INST_RE.search(clause)
            if m_sf:
                fld, inst = m_sf.group(1).strip(), m_sf.group(2).strip()
                if self.set_preference("field_of_study", fld, source_role="user", source_message_id=mid):
                    events.append("set:field_of_study")
                if self.set_preference("institution", inst, source_role="user", source_message_id=mid):
                    events.append("set:institution")
            else:
                m_st = _STUDY_AT_INST_RE.search(clause) or _MY_COLLEGE_RE.search(clause)
                if m_st:
                    if self.set_preference("institution", m_st.group(1).strip(), source_role="user", source_message_id=mid):
                        events.append("set:institution")

            m_style = _CONV_STYLE_RE.search(clause)
            if m_style:
                if self.set_preference("conversation_style", m_style.group(1).lower(), source_role="user", source_message_id=mid):
                    events.append("set:conversation_style")

            # Skip favorite_language extraction unless explicitly a programming language
            if not m_style:
                m_exp_lang = _EXPLICIT_PROG_LANG_RE.search(clause)
                m_pref_lang = _PREFER_LANG_RE.search(clause) if not m_exp_lang else None
                cand = ""
                if m_exp_lang:
                    cand = m_exp_lang.group(1).strip()
                elif m_pref_lang:
                    raw_c = m_pref_lang.group(1).strip()
                    if raw_c.lower() in _KNOWN_PROG_LANGS:
                        cand = raw_c
                if cand and cand.lower() not in _FILLER_VALUES:
                    if self.set_preference("favorite_language", cand, source_role="user", source_message_id=mid):
                        events.append("set:favorite_language")

            m_hlang = _HNG_LANG_RE.search(clause)
            if m_hlang:
                raw_hc = m_hlang.group(1).strip()
                is_explicit_hlang = "programming language" in low or "language" in low
                if (raw_hc.lower() in _KNOWN_PROG_LANGS or is_explicit_hlang) and raw_hc.lower() not in _FILLER_VALUES:
                    if self.set_preference("favorite_language", raw_hc, source_role="user", source_message_id=mid):
                        events.append("set:favorite_language")

            m_sp = _STARTUP_RE.search(clause)
            if m_sp:
                val = m_sp.group(1).strip()
                if val.lower() not in _FILLER_VALUES:
                    if self.set_preference("startup_name", val, source_role="user", source_message_id=mid):
                        events.append("set:startup_name")

        # Track mentioned proper names for coreference (max 5 recent)
        names = [n for n in _PROPER_NAME_RE.findall(text or "") if n not in _STOP_NAMES]
        if names:
            for n in names:
                if n in self.recent_entities:
                    self.recent_entities.remove(n)
                self.recent_entities.append(n)
            self.recent_entities = self.recent_entities[-5:]

        _mem_debug(f"Confirmed fact count={len(self.preferences)}")
        return events

    def answer_memory_query(self, query: str) -> str | None:
        """Deterministically answer explicit profile/memory lookup requests using ONLY confirmed user facts.

        Returns None for normal conversational queries so the LLM handles them naturally.
        """
        q = (query or "").strip()
        if not _PROFILE_QUERY_RE.search(q):
            return None

        low = q.lower()
        is_summary = (
            "summarize" in low
            or "what have i told you" in low
            or "what have i explicitly told you" in low
            or "what do you remember" in low
            or "what do you know" in low
            or "what you know" in low
        )
        requested = [(key, label) for key, label, pat in _QUERY_FIELD_MAP if re.search(pat, q, re.I)]

        # If asking for a general summary / recall with no specific field list
        if is_summary and not requested:
            if not self.preferences:
                return "You haven't shared any confirmed personal facts with me in this session yet."
            parts = [f"Your {k.replace('_', ' ')} is {v}" for k, v in self.preferences.items() if k not in self.forgotten_keys]
            if self.corrections:
                corr_parts = [f"{k.replace('_', ' ')} was updated from {c['old']} to {c['new']}" for k, c in self.corrections.items()]
                parts.append("Updates: " + "; ".join(corr_parts))
            return "Here is what you explicitly shared in this session: " + ". ".join(parts) + "."

        if not requested:
            return None

        known: list[str] = []
        missing: list[str] = []
        for key, label in requested:
            val = self.get_fact(key)
            if val:
                known.append(f"{label}: {val}")
            else:
                missing.append(label)

        _mem_debug(f"Relevant facts retrieved={len(known)} missing={len(missing)}")
        segments: list[str] = []
        if known:
            segments.append("From what you shared: " + ", ".join(known) + ".")
        if missing:
            if len(missing) == 1:
                miss_str = missing[0]
            elif len(missing) == 2:
                miss_str = f"{missing[0]} or {missing[1]}"
            else:
                miss_str = ", ".join(missing[:-1]) + f", or {missing[-1]}"
            segments.append(f"You haven't shared your {miss_str}.")
        return " ".join(segments)

    def resolve_reference(self, text: str) -> dict[str, Any]:
        """Lightweight reference check: returns resolved entity OR ambiguity flag."""
        if not _PRONOUN_SINGLE_RE.search(text):
            return {"needs_clarification": False, "resolved": None, "candidates": []}
        explicit = [n for n in _PROPER_NAME_RE.findall(text) if n not in _STOP_NAMES]
        if explicit:
            return {"needs_clarification": False, "resolved": explicit[-1], "candidates": explicit}
        if len(self.recent_entities) == 1:
            return {"needs_clarification": False, "resolved": self.recent_entities[0], "candidates": list(self.recent_entities)}
        if len(self.recent_entities) >= 2:
            return {
                "needs_clarification": True,
                "resolved": None,
                "candidates": list(self.recent_entities[-2:]),
            }
        return {"needs_clarification": False, "resolved": None, "candidates": []}

    def render_memory_context(self, latest_user_msg: str = "") -> str:
        """Build a clean, concise, strictly isolated memory block for the system prompt."""
        lines: list[str] = [
            f"Memory mode: {'opt-in persistent (user can edit/delete)' if self.persistent_enabled else 'session-only (NOT permanently saved — never claim permanent memory!)'}."
        ]
        if self.preferences:
            facts = ", ".join(f"{k}={v}" for k, v in sorted(self.preferences.items()) if k not in self.forgotten_keys)
            lines.append(f"Confirmed user facts (ONLY these belong to the user — never convert assistant suggestions into user facts): {facts}.")
        else:
            lines.append("Confirmed user facts: none.")
        if self.corrections:
            ov = "; ".join(f"{k} is NOW {c['new']} (supersedes {c['old']})" for k, c in self.corrections.items())
            lines.append(f"Latest explicit corrections: {ov}.")
        if self.forgotten_keys:
            fk = ", ".join(sorted(self.forgotten_keys))
            lines.append(f"Forgotten keys (DO NOT mention old values; answer UNKNOWN if asked): {fk}.")
        if self.task_notes:
            tn = "; ".join(f"{k}={v}" for k, v in self.task_notes.items())
            lines.append(f"Current task notes: {tn}.")
        ref = self.resolve_reference(latest_user_msg)
        if ref["needs_clarification"]:
            cands = " or ".join(ref["candidates"])
            lines.append(f"Ambiguous pronoun detected — ask briefly whether the user means {cands} instead of guessing.")
        elif ref["resolved"]:
            lines.append(f"Most recent active entity: {ref['resolved']}.")
        _mem_debug(f"Context constructed confirmed={len(self.preferences)} corrections={len(self.corrections)}")
        return "\n".join(lines)

    def filter_history_for_forgotten(self, history: list[dict[str, str]]) -> list[dict[str, str]]:
        """Drop earlier mentions of forgotten keys' statements so the model cannot echo them."""
        if not self.forgotten_keys:
            return history
        key_pats = {
            "city": r"\bi live in\b",
            "name": r"\b(?:my name is|mera naam)\b",
            "institution": r"\b(?:i study|my college|my university)\b",
            "favorite_language": r"\b(?:favorite|favourite)\s+(?:programming\s+)?language|i\s+(?:now\s+)?prefer\s+\w+|pasand\s+hai\b",
            "startup_name": r"\b(?:startup|project)\s+(?:called|name\s+is)\b",
        }
        active_pats = [re.compile(key_pats[k], re.I) for k in self.forgotten_keys if k in key_pats]
        if not active_pats:
            return history
        filtered: list[dict[str, str]] = []
        for m in history:
            content = m.get("content", "")
            if any(p.search(content) for p in active_pats):
                continue
            filtered.append(m)
        return filtered

    def save_persistent(self) -> None:
        if not self.persistent_enabled:
            return
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "user_id": self.user_id,
            "preferences": self.preferences,
            "fact_records": self.fact_records,
            "corrections": self.corrections,
            "forgotten_keys": sorted(self.forgotten_keys),
        }
        tmp = self._file_path().with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self._file_path())

    def load_persistent(self) -> bool:
        p = self._file_path()
        if not p.exists():
            return False
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("user_id") != self.user_id:
            return False
        self.preferences = dict(data.get("preferences", {}))
        self.fact_records = dict(data.get("fact_records", {}))
        self.corrections = dict(data.get("corrections", {}))
        self.forgotten_keys = set(data.get("forgotten_keys", []))
        return True
