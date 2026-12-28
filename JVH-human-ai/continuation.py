"""Lightweight per-session continuation state manager for JVH Human AI.

Design rules:
- One ContinuationState instance per session (NO global shared state -> zero cross-session leaks).
- Never embeds bare 'continue' as a standalone RAG query.
- Reuses cached retrieved evidence across continuation turns.
- Tracks requested language, completed/remaining numbered items, truncation reason, and bounded count.
- Deduplicates repeated paragraphs and repeated numbered headings across turns.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from multilingual import (
    build_language_directive,
    detect_language as _ml_detect_language,
    detect_register,
)

MAX_CONTINUATIONS = 4

_CONT_EXACT = {
    "continue",
    "continue please",
    "continue karo",
    "go on",
    "keep going",
    "aage",
    "aage batao",
    "aage bolo",
    "aur batao",
    "aur bolo",
    "finish it",
    "resume",
}
_CONT_LANG_RE = re.compile(
    r"^\s*(?:please\s+)?(?:continue(?:\s+karo)?|go on|keep going|aage(?:\s+(?:batao|bolo))?|aur(?:\s+(?:batao|bolo))?)"
    r"(?:\s+in\s+(english|hindi|hinglish))?\s*[.!?]*\s*$",
    re.I,
)
_NUMBERED_ITEM_RE = re.compile(r"(?:^|(?<=\s))(\d{1,2})[.)]\s+(?:\*\*)?([^\n]+?)(?=(?:\s+\d{1,2}[.)]\s|\n|$))", re.M)
_REQUEST_COUNT_RE = re.compile(r"\b(\d{1,2})\s+(?:[a-z]+\s+){0,3}(?:rules|items|points|tips|steps|principles|ideas|reasons|ways|examples)\b", re.I)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")
_HINGLISH_MARKERS = {
    "yaar", "bhai", "nahi", "nhi", "kya", "hai", "hu", "kar", "mujhe", "tera",
    "kal", "abhi", "bahut", "kaise", "seen", "scene", "bata", "batao", "iska",
    "mein", "samjhao", "wale", "safar", "ke", "baare", "aage",
}


def is_continuation_request(text: str) -> bool:
    """True only for short standalone continuation commands (never normal questions)."""
    cleaned = text.strip().lower().rstrip(".!?")
    if cleaned in _CONT_EXACT:
        return True
    return bool(_CONT_LANG_RE.match(text)) and len(cleaned.split()) <= 5


def detect_language(text: str) -> str:
    return _ml_detect_language(text)


def resolve_language(user_msg: str, previous_lang: str | None) -> str:
    """Preserve previous language on bare 'continue' unless user explicitly overrides it."""
    m = _CONT_LANG_RE.match(user_msg)
    if m and m.group(1):
        return m.group(1).lower()
    if is_continuation_request(user_msg) and previous_lang:
        return previous_lang
    return detect_language(user_msg)


def language_directive(lang: str, source_text: str = "") -> str:
    return build_language_directive(lang, detect_register(source_text) if source_text else "neutral_polite")


def parse_requested_total(text: str) -> int | None:
    m = _REQUEST_COUNT_RE.search(text)
    if not m:
        return None
    val = int(m.group(1))
    return val if 2 <= val <= 30 else None


def parse_numbered_items(text: str) -> list[tuple[int, str]]:
    return [(int(num), body.strip()) for num, body in _NUMBERED_ITEM_RE.findall(text)]


@dataclass
class ContinuationState:
    original_request: str = ""
    active_doc_id: str | None = None
    previous_answer: str = ""
    requested_language: str = "english"
    retrieved_evidence: list[dict[str, Any]] = field(default_factory=list)
    completed_numbers: list[int] = field(default_factory=list)
    completed_paragraphs: list[str] = field(default_factory=list)
    target_total: int | None = None
    truncation_reason: str | None = None
    continuation_count: int = 0
    max_continuations: int = MAX_CONTINUATIONS

    def reset(self, active_doc_id: str | None = None) -> None:
        self.original_request = ""
        self.active_doc_id = active_doc_id
        self.previous_answer = ""
        self.requested_language = "english"
        self.retrieved_evidence = []
        self.completed_numbers = []
        self.completed_paragraphs = []
        self.target_total = None
        self.truncation_reason = None
        self.continuation_count = 0

    def remaining_numbers(self) -> list[int]:
        if not self.target_total:
            return []
        done = set(self.completed_numbers)
        return [i for i in range(1, self.target_total + 1) if i not in done]

    def _absorb_answer(self, answer: str) -> None:
        for num, _body in parse_numbered_items(answer):
            if num not in self.completed_numbers:
                self.completed_numbers.append(num)
        self.completed_numbers.sort()
        for para in [p.strip() for p in answer.split("\n\n") if len(p.strip()) > 30]:
            norm = re.sub(r"\W+", " ", para.lower()).strip()
            if norm and norm not in self.completed_paragraphs:
                self.completed_paragraphs.append(norm)

    def start_task(
        self,
        original_request: str,
        active_doc_id: str | None,
        retrieved_evidence: list[dict[str, Any]],
        requested_language: str,
        answer: str,
        done_reason: str | None,
    ) -> None:
        self.reset(active_doc_id=active_doc_id)
        self.original_request = original_request
        self.retrieved_evidence = list(retrieved_evidence)
        self.requested_language = requested_language
        self.target_total = parse_requested_total(original_request)
        self.previous_answer = answer
        self.truncation_reason = done_reason
        self._absorb_answer(answer)

    def record_continuation(self, answer: str, done_reason: str | None) -> None:
        self.continuation_count += 1
        self.previous_answer = (self.previous_answer + "\n\n" + answer).strip()
        self.truncation_reason = done_reason
        self._absorb_answer(answer)

    def is_task_complete(self) -> bool:
        if not self.original_request:
            return True
        if self.target_total is not None:
            return len(self.remaining_numbers()) == 0
        return self.truncation_reason != "length"

    def can_continue(self) -> bool:
        if not self.original_request:
            return False
        if self.continuation_count >= self.max_continuations:
            return False
        return not self.is_task_complete()


def build_continuation_prompt(
    state: ContinuationState,
    hits: list[dict[str, Any]] | None = None,
) -> str:
    ctx_block = ""
    if hits:
        ctx_text = "\n\n---\n\n".join(f"[Page {h['page']}]\n{h['text']}" for h in hits)
        ctx_block = f"<document_data>\n{ctx_text}\n</document_data>\n\n"

    tail = state.previous_answer[-220:].strip()
    rem = state.remaining_numbers()
    if rem:
        done_str = ", ".join(str(n) for n in state.completed_numbers) or "none"
        rem_str = ", ".join(str(n) for n in rem)
        task_line = (
            f"Original task: {state.original_request}\n"
            f"Already completed item numbers (DO NOT repeat these): {done_str}.\n"
            f"Write ONLY the remaining numbered items starting at {rem[0]} ({rem_str}). "
            "Keep each item concise (one short line)."
        )
    else:
        task_line = (
            f"Original task: {state.original_request}\n"
            f"Continue seamlessly right after:\n\"\"\"{tail}\"\"\"\n"
            "Do NOT restart or repeat earlier paragraphs."
        )
    return f"{ctx_block}{task_line}{language_directive(state.requested_language)}"


def deduplicate_continuation(state: ContinuationState, answer: str) -> tuple[str, int]:
    """Remove already-completed numbered items or repeated paragraphs from a continuation reply."""
    removed = 0
    done_nums = set(state.completed_numbers)
    kept_lines: list[str] = []

    for ln in answer.splitlines():
        m = re.match(r"^\s*(\d{1,2})[.)]\s+", ln)
        if m and int(m.group(1)) in done_nums:
            removed += 1
            continue
        kept_lines.append(ln)

    cleaned = "\n".join(kept_lines).strip()
    seen_paras = set(state.completed_paragraphs)
    out_paras: list[str] = []
    for p in cleaned.split("\n\n"):
        ps = p.strip()
        if not ps:
            continue
        norm = re.sub(r"\W+", " ", ps.lower()).strip()
        if len(ps) > 30 and norm in seen_paras:
            removed += 1
            continue
        out_paras.append(ps)
    return "\n\n".join(out_paras).strip(), removed


def graceful_stop_message(state: ContinuationState) -> str:
    if not state.original_request:
        return "There is no unfinished response to continue — feel free to ask a new question."
    if state.continuation_count >= state.max_continuations and not state.is_task_complete():
        return (
            f"Reached the maximum continuation limit ({state.max_continuations}) for this response. "
            "Please ask for the specific remaining section you'd like next."
        )
    return "The previous answer is already complete — nothing more left to continue. Ask anything new whenever you're ready!"
