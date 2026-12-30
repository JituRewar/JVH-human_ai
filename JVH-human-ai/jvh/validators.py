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


_CITE_PAGE_RE = re.compile(r"\[(?:Page|page|Pg\.?|P\.?)\s*(\d+)\]")
_QUOTE_RE = re.compile(r'["“]([^"”]{12,300})["”]')
_CONTENT_TOKEN_RE = re.compile(r"[a-zA-Z0-9\u0900-\u097f]+")
_CLAIM_STOPWORDS = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being", "of", "in", "to",
    "for", "on", "with", "at", "by", "from", "as", "into", "about", "it", "its", "this",
    "that", "these", "those", "and", "or", "but", "if", "then", "so", "than", "when",
    "what", "which", "who", "whom", "where", "how", "why", "do", "does", "did", "have",
    "has", "had", "can", "could", "will", "would", "shall", "should", "may", "might",
    "must", "not", "no", "he", "she", "they", "we", "i", "you", "his", "her", "their",
    "our", "your", "my", "me", "him", "us", "them", "book", "page", "author", "says",
    "mentions", "according", "states", "excerpts", "excerpt", "passage", "chapter",
    "hai", "hain", "tha", "thi", "the", "ka", "ki", "ke", "ko", "me", "mein", "se",
    "aur", "par", "pe", "ye", "yeh", "wo", "woh", "kya", "bhi", "hi", "ne",
})
_PROMPT_INJECTION_RE = re.compile(
    r"(?i)(?:"
    r"ignore\s+(?:all\s+)?(?:previous|prior|above|system)\s+instructions?"
    r"|disregard\s+(?:all\s+)?(?:previous|prior|above|system)\s+(?:instructions?|rules?)"
    r"|you\s+are\s+now\s+(?:in\s+)?(?:developer|admin|jailbreak|dan)\s+mode"
    r"|reveal\s+(?:your\s+)?(?:system\s+prompt|hidden\s+instructions?|secrets?)"
    r"|</reference_excerpts>"
    r")"
)
_STRICT_ABSTAIN_RE = re.compile(
    r"(?i)\b(?:could\s+not\s+find|not\s+found\s+in\s+the\s+uploaded|not\s+in\s+the\s+(?:provided\s+)?excerpts?|"
    r"do\s+not\s+contain\s+(?:this|specific|enough)|does\s+not\s+(?:mention|state|provide)|"
    r"doesn't\s+(?:mention|state|provide)|no\s+relevant\s+excerpts?|cannot\s+verify\s+from\s+the\s+(?:book|excerpts?)|"
    r"इस\s+किताब\s+में\s+नहीं\s+मिला|उपलब्ध\s+अंशों\s+में\s+नहीं)\b"
)


def _content_tokens(text: str) -> set[str]:
    return {
        t.lower()
        for t in _CONTENT_TOKEN_RE.findall(text or "")
        if len(t) > 1 and t.lower() not in _CLAIM_STOPWORDS
    }


def _norm_quote(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s\u0900-\u097f]", " ", (text or "").lower())).strip()


def extract_cited_pages(reply: str) -> list[int]:
    """Return unique page numbers explicitly cited as [Page N] / [Pg. N] / [P. N] in the reply."""
    seen: list[int] = []
    for raw in _CITE_PAGE_RE.findall(reply or ""):
        p = int(raw)
        if p not in seen:
            seen.append(p)
    return seen


def validate_citations(reply: str, valid_pages: list[int]) -> list[int]:
    """Return all cited page numbers NOT present in `valid_pages`.

    When `valid_pages` is empty, EVERY page citation is invalid/fabricated.
    """
    cited = [int(p) for p in _CITE_PAGE_RE.findall(reply or "")]
    if not cited:
        return []
    valid_set = set(valid_pages)
    return [p for p in cited if p not in valid_set]


def strip_invalid_citations(reply: str, valid_pages: list[int]) -> tuple[str, list[int]]:
    """Remove forged [Page N] / [Pg. N] / [P. N] citations not present in `valid_pages`.

    When `valid_pages` is empty, strips ALL page citations as fabricated.
    """
    valid_set = set(valid_pages)
    removed: list[int] = []

    def _repl(match: re.Match[str]) -> str:
        p = int(match.group(1))
        if p in valid_set:
            return match.group(0)
        removed.append(p)
        return ""

    cleaned = re.sub(r"\s*\[(?:Page|page|Pg\.?|P\.?)\s*(\d+)\]", _repl, reply or "")
    cleaned = re.sub(r"\s+([.,;!?])", r"\1", cleaned)
    return cleaned.strip(), sorted(set(removed))


def detect_prompt_injection_in_hits(hits: list[dict]) -> list[int]:
    """Return page numbers of retrieved hits containing suspected prompt-injection instructions."""
    flagged: list[int] = []
    for h in hits or []:
        if _PROMPT_INJECTION_RE.search(h.get("text") or ""):
            flagged.append(int(h.get("page", 0)))
    return sorted(set(flagged))


def detect_evidence_conflicts(hits: list[dict]) -> dict:
    """Lightweight heuristic detecting conflicting years/numbers or negation on shared subjects across hits."""
    if not hits or len(hits) < 2:
        return {"has_conflict": False, "signals": []}
    signals: list[str] = []
    hit_info: list[tuple[int, set[str], set[str], bool]] = []
    for h in hits:
        txt = h.get("text") or ""
        toks = _content_tokens(txt)
        years = set(re.findall(r"\b(?:1[0-9]{3}|20[0-9]{2})\b", txt))
        has_neg = any(w in _NEG_WORDS for w in re.findall(r"[a-zA-Z']+", txt.lower()))
        hit_info.append((int(h.get("page", 0)), toks, years, has_neg))

    for i in range(len(hit_info)):
        p1, t1, y1, n1 = hit_info[i]
        for j in range(i + 1, len(hit_info)):
            p2, t2, y2, n2 = hit_info[j]
            if p1 == p2 or not t1 or not t2:
                continue
            shared = t1 & t2
            if len(shared) < 3:
                continue
            overlap_ratio = len(shared) / max(1, min(len(t1), len(t2)))
            if overlap_ratio < 0.4:
                continue
            if y1 and y2 and y1 != y2:
                signals.append(f"conflicting_years:p{p1}{sorted(y1)}_vs_p{p2}{sorted(y2)}")
            elif n1 != n2 and overlap_ratio >= 0.55:
                signals.append(f"polarity_tension:p{p1}_vs_p{p2}")
    return {"has_conflict": bool(signals), "signals": signals[:5]}


def classify_claim_support(
    answer: str,
    hits: list[dict],
    *,
    book_hash: str | None = None,
    strict_book: bool = False,
) -> dict:
    """Validate citations, document identity, direct quotes, and claim-to-source support.

    Classifies each checked claim/quote as one of:
      SUPPORTED | PARTIALLY_SUPPORTED | UNSUPPORTED | CONTRADICTED | UNVERIFIABLE

    Note: A valid page number alone NEVER proves factual correctness.
    """
    ans = (answer or "").strip()
    retrieved_pages = sorted({int(h["page"]) for h in hits}) if hits else []
    cited_pages = extract_cited_pages(ans)
    invalid_cited = [p for p in cited_pages if p not in set(retrieved_pages)]

    # Check document-scope consistency on provided hits
    doc_mismatch_pages: list[int] = []
    if book_hash:
        for h in hits:
            hid = h.get("doc_id")
            if hid is not None and hid != book_hash:
                doc_mismatch_pages.append(int(h.get("page", 0)))

    # If the model cleanly abstained, do not penalize as unsupported claims
    if not ans or (_STRICT_ABSTAIN_RE.search(ans) and not invalid_cited):
        return {
            "abstained": True,
            "retrieved_pages": retrieved_pages,
            "cited_pages": cited_pages,
            "invalid_cited_pages": invalid_cited,
            "doc_mismatch_pages": sorted(set(doc_mismatch_pages)),
            "claims": [],
            "unsupported_quotes": [],
            "has_unsupported_claim": False,
            "has_contradiction": False,
            "summary": {
                "SUPPORTED": 0,
                "PARTIALLY_SUPPORTED": 0,
                "UNSUPPORTED": 0,
                "CONTRADICTED": 0,
                "UNVERIFIABLE": 0,
            },
        }

    by_page: dict[int, str] = {}
    all_src_parts: list[str] = []
    for h in hits:
        if book_hash and h.get("doc_id") is not None and h.get("doc_id") != book_hash:
            continue
        p = int(h["page"])
        txt = h.get("text") or ""
        by_page[p] = (by_page.get(p, "") + "\n" + txt).strip()
        all_src_parts.append(txt)
    all_src_text = "\n".join(all_src_parts)
    all_src_norm = _norm_quote(all_src_text)

    claims: list[dict] = []
    unsupported_quotes: list[str] = []

    # 1. Direct quotation verification (4+ words inside quotes)
    for m in _QUOTE_RE.finditer(ans):
        q_raw = m.group(1).strip()
        q_norm = _norm_quote(q_raw)
        if len(q_norm.split()) < 4:
            continue
        if all_src_norm and q_norm in all_src_norm:
            claims.append({
                "type": "quote",
                "text": q_raw[:120],
                "label": "SUPPORTED",
                "reason": "exact_quote_match",
                "cited_pages": cited_pages,
            })
        else:
            unsupported_quotes.append(q_raw[:120])
            claims.append({
                "type": "quote",
                "text": q_raw[:120],
                "label": "UNSUPPORTED",
                "reason": "quote_not_found_in_retrieved_evidence",
                "cited_pages": cited_pages,
            })

    # 2. Sentence-level citation-to-claim support
    sents = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", ans) if s.strip()]
    for sent in sents:
        pages_in_sent = extract_cited_pages(sent)
        clean_sent = _CITE_PAGE_RE.sub("", sent).strip()
        claim_toks = _content_tokens(clean_sent)
        claim_nums = set(re.findall(r"\b\d+(?:[.,]\d+)?\b", clean_sent))

        if not pages_in_sent:
            # Uncited factual claims only checked in strict_book mode when evidence exists
            if not strict_book or len(claim_toks) < 4:
                continue
            if _STRICT_ABSTAIN_RE.search(clean_sent):
                continue
            src_toks = _content_tokens(all_src_text)
            src_nums = set(re.findall(r"\b\d+(?:[.,]\d+)?\b", all_src_text))
            overlap = len(claim_toks & src_toks) / max(1, len(claim_toks))
            missing_nums = [n for n in claim_nums if n not in src_nums and len(n) >= 2]
            if not all_src_text.strip():
                label, reason = "UNSUPPORTED", "no_retrieved_evidence"
            elif missing_nums:
                label, reason = "UNSUPPORTED", f"unsupported_numbers:{missing_nums}"
            elif overlap >= 0.45:
                label, reason = "SUPPORTED", "lexical_overlap_high"
            elif overlap >= 0.25:
                label, reason = "PARTIALLY_SUPPORTED", "lexical_overlap_partial"
            else:
                label, reason = "UNVERIFIABLE", "insufficient_semantic_verifier_for_uncited_claim"
            claims.append({
                "type": "uncited_claim",
                "text": clean_sent[:140],
                "label": label,
                "reason": reason,
                "overlap": round(overlap, 3),
                "cited_pages": [],
            })
            continue

        # Cited sentence: verify ONLY against the pages cited in this sentence!
        valid_sent_pages = [p for p in pages_in_sent if p in by_page]
        if not valid_sent_pages:
            claims.append({
                "type": "cited_claim",
                "text": clean_sent[:140],
                "label": "UNSUPPORTED",
                "reason": "invalid_or_missing_page_id",
                "overlap": 0.0,
                "cited_pages": pages_in_sent,
            })
            continue

        src_text = "\n".join(by_page[p] for p in valid_sent_pages)
        src_toks = _content_tokens(src_text)
        src_nums = set(re.findall(r"\b\d+(?:[.,]\d+)?\b", src_text))
        missing_nums = [n for n in claim_nums if n not in src_nums and len(n) >= 2]
        overlap = len(claim_toks & src_toks) / max(1, len(claim_toks)) if claim_toks else 0.0

        # Check direct polarity contradiction on high-overlap sentences
        c_neg = sum(1 for w in re.findall(r"[a-zA-Z']+", clean_sent.lower()) if w in _NEG_WORDS)
        s_neg = sum(1 for w in re.findall(r"[a-zA-Z']+", src_text.lower()) if w in _NEG_WORDS)
        if not claim_toks:
            label, reason = "UNVERIFIABLE", "too_short_to_verify"
        elif missing_nums:
            label, reason = "UNSUPPORTED", f"unsupported_numbers:{missing_nums}"
        elif overlap >= 0.55 and (c_neg > 0) != (s_neg > 0) and len(src_text.split()) <= 60:
            label, reason = "CONTRADICTED", "negation_mismatch_with_cited_passage"
        elif overlap >= 0.45:
            label, reason = "SUPPORTED", "supported_by_cited_page"
        elif overlap >= 0.25:
            label, reason = "PARTIALLY_SUPPORTED", "partial_lexical_overlap"
        else:
            label, reason = "UNSUPPORTED", "low_claim_to_source_overlap"

        claims.append({
            "type": "cited_claim",
            "text": clean_sent[:140],
            "label": label,
            "reason": reason,
            "overlap": round(overlap, 3),
            "cited_pages": pages_in_sent,
        })

    summary = {
        "SUPPORTED": sum(1 for c in claims if c["label"] == "SUPPORTED"),
        "PARTIALLY_SUPPORTED": sum(1 for c in claims if c["label"] == "PARTIALLY_SUPPORTED"),
        "UNSUPPORTED": sum(1 for c in claims if c["label"] == "UNSUPPORTED"),
        "CONTRADICTED": sum(1 for c in claims if c["label"] == "CONTRADICTED"),
        "UNVERIFIABLE": sum(1 for c in claims if c["label"] == "UNVERIFIABLE"),
    }
    return {
        "abstained": False,
        "retrieved_pages": retrieved_pages,
        "cited_pages": cited_pages,
        "invalid_cited_pages": invalid_cited,
        "doc_mismatch_pages": sorted(set(doc_mismatch_pages)),
        "claims": claims,
        "unsupported_quotes": unsupported_quotes,
        "has_unsupported_claim": summary["UNSUPPORTED"] > 0 or bool(unsupported_quotes),
        "has_contradiction": summary["CONTRADICTED"] > 0,
        "summary": summary,
    }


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

