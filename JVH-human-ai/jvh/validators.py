"""Task-aware response validation and format-preserving prose whitespace normalization."""

from __future__ import annotations

import re

from .capabilities import CapabilityRegistry
from .language import is_devanagari

_UPBEAT_EMOJIS = ("😂", "😄", "😊", "🤣", "🎉", "✨", "🥳", "😁", "👍")
_ABSTAIN_RE = re.compile(
    r"\b(no such (?:company|person|book|organization|firm)|does not exist|doesn't exist|cannot verify)\b",
    re.I,
)
_FAKE_FIELD_RE = re.compile(
    r"\b(address|phone|tel|email|doi|www\.|http|\(\d{2,4}\)\s*\d{3})\s*[:\-]?",
    re.I,
)
_NEG_WORDS = {"not", "no", "never", "cannot", "can't", "don't", "didn't", "won't", "nahi", "mat"}


def normalize_prose_whitespace(text: str) -> str:
    """Collapse unintended consecutive spaces in ordinary prose ONLY.

    Preserves:
    - Fenced code blocks (``` ... ```)
    - Inline code (`...`)
    - Indented code lines (>= 4 leading spaces or tab)
    - Markdown table lines (containing `|` at start/end)
    - URLs
    - Paragraph breaks (\n\n) and line breaks
    """
    if not text:
        return text

    lines = text.split("\n")
    out_lines: list[str] = []
    in_fence = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            out_lines.append(line)
            continue

        if in_fence or line.startswith("    ") or line.startswith("\t") or stripped.startswith("|"):
            out_lines.append(line)
            continue

        # Protect inline code and URLs with placeholders
        placeholders: list[str] = []

        def _protect(match: re.Match[str]) -> str:
            placeholders.append(match.group(0))
            return f"\x00PH{len(placeholders) - 1}\x00"

        protected = re.sub(r"`[^`]*`|https?://\S+", _protect, line)

        # Preserve intentional leading indentation for Markdown lists/blockquotes
        m_lead = re.match(r"^([ \t]*)", protected)
        lead = m_lead.group(1) if m_lead else ""
        body = protected[len(lead):]

        # Collapse 2+ spaces in prose body to a single space
        body = re.sub(r" {2,}", " ", body)

        # Restore protected segments
        for idx, orig in enumerate(placeholders):
            body = body.replace(f"\x00PH{idx}\x00", orig)

        out_lines.append(lead + body)

    return "\n".join(out_lines)


def strip_fake_wordcount(text: str) -> str:
    return re.sub(r"\s*\((?:word count:\s*)?\d+\s*words?\)\s*$", "", text, flags=re.I).strip()


def strip_upbeat_emojis(text: str) -> str:
    for e in _UPBEAT_EMOJIS:
        text = text.replace(e, "")
    return text.strip()


def clean_contradictory_abstention(text: str) -> tuple[str, bool]:
    """Stop immediately after 'does not exist' if the model also emits fake contact fields."""
    if _ABSTAIN_RE.search(text) and _FAKE_FIELD_RE.search(text):
        first = re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=1)[0].rstrip(".")
        return f"{first}, so there are no real address, phone, or contact details.", True
    return text, False


def detect_repetition_loop(text: str, n: int = 5, max_repeats: int = 2) -> bool:
    words = text.lower().split()
    counts: dict[tuple[str, ...], int] = {}
    for i in range(max(0, len(words) - n + 1)):
        gram = tuple(words[i : i + n])
        counts[gram] = counts.get(gram, 0) + 1
        if counts[gram] > max_repeats:
            return True
    return False


def detect_user_echo(user_msg: str, reply: str, mode: str) -> bool:
    if mode in ("grammar_edit", "translation", "summarization"):
        return False
    u_tokens = set(re.findall(r"[a-zA-Z\u0900-\u097f]+", user_msg.lower()))
    r_tokens = set(re.findall(r"[a-zA-Z\u0900-\u097f]+", reply.lower()))
    if len(u_tokens) < 4:
        return False
    overlap = len(u_tokens & r_tokens) / len(u_tokens)
    return overlap > 0.8 and len(r_tokens) <= len(u_tokens) + 5


def detect_identity_theft(reply: str, user_name: str | None) -> bool:
    if not user_name:
        return False
    low, n = reply.lower(), user_name.lower()
    return any(p in low for p in (f"i'm {n}", f"i am {n}", f"my name is {n}"))


def extract_cited_pages(reply: str) -> list[int]:
    """Return unique page numbers explicitly cited as [Page N] in the reply."""
    seen: list[int] = []
    for raw in re.findall(r"\[Page\s+(\d+)\]", reply, re.I):
        p = int(raw)
        if p not in seen:
            seen.append(p)
    return seen


def validate_citations(reply: str, valid_pages: list[int]) -> list[int]:
    if not valid_pages:
        return []
    cited = [int(p) for p in re.findall(r"\[Page\s+(\d+)\]", reply, re.I)]
    valid_set = set(valid_pages)
    return [p for p in cited if p not in valid_set]


def strip_invalid_citations(reply: str, valid_pages: list[int]) -> tuple[str, list[int]]:
    """Remove forged [Page N] citations that are not present in valid_pages."""
    if not valid_pages:
        return reply, []
    valid_set = set(valid_pages)
    removed: list[int] = []

    def _repl(match: re.Match[str]) -> str:
        p = int(match.group(1))
        if p in valid_set:
            return match.group(0)
        removed.append(p)
        return ""

    cleaned = re.sub(r"\s*\[Page\s+(\d+)\]", _repl, reply, flags=re.I)
    return cleaned.strip(), sorted(set(removed))


def check_false_capability_claim(reply: str, caps: CapabilityRegistry) -> bool:
    if not caps.live_internet and re.search(r"\bi\s+(?:just\s+)?(?:browsed|searched|checked)\s+(?:the\s+)?(?:live\s+)?(?:internet|web|google)\b", reply, re.I):
        return True
    return False


def check_meaning_diff(src: str, dst: str) -> list[str]:
    warnings: list[str] = []
    if re.findall(r"\d+", src) != re.findall(r"\d+", dst):
        warnings.append("number_changed_during_edit")
    s_neg = sum(1 for w in re.findall(r"[a-zA-Z']+", src.lower()) if w in _NEG_WORDS)
    d_neg = sum(1 for w in re.findall(r"[a-zA-Z']+", dst.lower()) if w in _NEG_WORDS)
    if (s_neg % 2) != (d_neg % 2):
        warnings.append("negation_polarity_changed")
    return warnings


def check_reversion(reply: str, overrides: dict[str, str]) -> list[str]:
    low = reply.lower()
    return [old for old in overrides if re.search(rf"\b{re.escape(old.lower())}\b", low)]


def detect_script_mismatch(user_msg: str, reply: str, explicit_lang: str | None) -> bool:
    target_hindi = explicit_lang == "hindi" or (explicit_lang is None and is_devanagari(user_msg))
    return target_hindi and not is_devanagari(reply)

