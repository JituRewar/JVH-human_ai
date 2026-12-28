"""Modular retrieval, PDF cleaning, BM25+RRF hybrid search, query rewriting,
neighbor expansion, and claim-to-source citation verification for JVH Human AI.

Phase 08 — zero external dependencies beyond stdlib + numpy.
"""

from __future__ import annotations

import collections
import math
import re
import unicodedata
from typing import Any

# ---------------------------------------------------------------------------
# 1. PDF Cleaning & Structure-Aware Chunking (Experiment B)
# ---------------------------------------------------------------------------

_CHAPTER_RE = re.compile(
    r"^(?:BOOK|PART|CHAPTER|EPILOGUE|PROLOGUE|SECTION)\s+(?:[IVXLCDM]+|\d+)\b[^\n]{0,80}$",
    re.IGNORECASE | re.MULTILINE,
)

# Common eBook watermark / header patterns (conservative — only match boilerplate lines)
_WATERMARK_RE = re.compile(
    r"(?i)^(?:"
    r"free\s+ebooks\s+at\s+planet\s+ebook\.com"
    r"|download\s+free\s+ebooks\s+of\s+classic\s+literature.*"
    r"|novels\s+at\s+planet\s+ebook\..*"
    r"|and\s+email\s+newsletter\."
    r"|planet\s+ebook\.com.*"
    r"|page\s+\d+(?:\s+of\s+\d+)?"
    r"|\d{1,4}"
    r")$"
)

# Unicode Private Use Area (e.g. \uf645, \uf646 found in Planet eBook PDFs)
_PUA_RE = re.compile(r"[\ue000-\uf8ff]")

# Broken hyphenated words across line breaks OR soft hyphens (\u00ad) OR inline PDF line-wrap hyphens
_HYPHEN_BREAK_RE = re.compile(r"([A-Za-z]{2,})[\-\u00ad]\s*\n\s*([a-z]{2,})")
_SOFT_HYPHEN_RE = re.compile(r"([A-Za-z]{2,})\u00ad\s*([a-z]{2,})")
_BOOK_PAGE_HEADER_RE = re.compile(r"^(?:War and Peace|The Brothers Karamazov)\s+\d{1,4}\b\s*", re.IGNORECASE)
_PAGE_WATERMARK_PREFIX_RE = re.compile(r"^\d{1,4}\s+Free eBooks at Planet eBook\.com\s*", re.IGNORECASE)

# Opening dialogue quotes or em-dash speech markers
_DIALOGUE_START_RE = re.compile(r"^\s*[\"'“‘—–-]")


def detect_repeated_lines(pages_text: list[str], min_pages_ratio: float = 0.08, min_count: int = 4) -> set[str]:
    """Find running headers/footers repeated across many pages of a book."""
    if len(pages_text) < min_count:
        return set()
    page_freq: collections.Counter[str] = collections.Counter()
    for page in pages_text:
        lines = [ln.strip() for ln in (page or "").splitlines() if ln.strip()]
        # Only inspect top 3 and bottom 3 non-empty lines per page
        edge_lines = set(lines[:3] + lines[-3:])
        for ln in edge_lines:
            # Normalize trailing/leading page numbers for template matching
            norm = re.sub(r"\s+", " ", ln).strip()
            if 3 <= len(norm) <= 95:
                page_freq[norm] += 1
    threshold = max(min_count, int(len(pages_text) * min_pages_ratio))
    repeated = set()
    for ln, cnt in page_freq.items():
        if cnt >= threshold:
            # Guard: do NOT strip ultra-short common words like "I", "He", "The", "But"
            words = ln.split()
            if len(words) >= 2 or len(ln) >= 12 or re.fullmatch(r"\d+", ln):
                repeated.add(ln)
    return repeated


def clean_pdf_text(text: str, repeated_lines: set[str] | None = None) -> str:
    """Clean PDF text: remove PUA glyphs, watermarks, repeated headers/footers, and rejoin hyphenated words."""
    s = unicodedata.normalize("NFC", text or "")
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", s)
    s = _PUA_RE.sub("", s)
    s = s.replace("\r\n", "\n").replace("\r", "\n")

    # Strip repeated running headers/footers and eBook watermarks line by line
    rep = repeated_lines or set()
    out_lines: list[str] = []
    for raw_ln in s.split("\n"):
        ln = re.sub(r"[ \t]+", " ", raw_ln).strip()
        if not ln:
            out_lines.append("")
            continue
        if ln in rep or _WATERMARK_RE.match(ln):
            continue
        # Strip inline page-number prefixes like "3 Free eBooks at Planet eBook.com"
        ln = _PAGE_WATERMARK_PREFIX_RE.sub("", ln).strip()
        ln = _BOOK_PAGE_HEADER_RE.sub("", ln).strip()
        if not ln:
            continue
        if re.search(r"(?i)free\s+ebooks\s+at\s+planet\s+ebook\.com", ln):
            continue
        out_lines.append(ln)

    s = "\n".join(out_lines)
    # Rejoin hyphenated line breaks & soft hyphens safely: "phi-\nlosophy" / "din\xad ners" -> "philosophy" / "dinners"
    s = _HYPHEN_BREAK_RE.sub(r"\1\2", s)
    s = _SOFT_HYPHEN_RE.sub(r"\1\2", s)
    s = s.replace("\u00ad", "")
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s


def detect_chapter_label(text: str) -> str | None:
    """Return the first BOOK/PART/CHAPTER/PROLOGUE/EPILOGUE heading in a text block."""
    m = _CHAPTER_RE.search(text or "")
    if m:
        return re.sub(r"\s+", " ", m.group(0)).strip()[:90]
    return None


def is_low_info_chunk(text: str, min_words: int = 12) -> bool:
    """Detect tiny fragment chunks (excluding chapter headings handled by merge)."""
    words = re.findall(r"[\w\u0900-\u097f]+", text or "")
    return len(words) < min_words


def is_dialogue_continuation(prev_text: str, next_text: str) -> bool:
    """Heuristic: true if prev chunk likely ends mid-quote or next starts with speech attribution."""
    p = (prev_text or "").rstrip()
    n = (next_text or "").lstrip()
    if not p or not n:
        return False
    # Unclosed straight or curly quote in previous chunk
    if p.count('"') % 2 == 1:
        return True
    if p.count("“") > p.count("”"):
        return True
    if re.match(r"^(?:he|she|they|i|we)\s+(?:said|asked|replied|cried|whispered|answered|murmured|exclaimed)\b", n, re.I):
        return True
    if _DIALOGUE_START_RE.match(n) and p.endswith((",", "—", "–", ":")):
        return True
    return False


def merge_tiny_chunks(chunks: list[dict[str, Any]], min_words: int = 12, max_words: int = 160) -> list[dict[str, Any]]:
    """Merge tiny fragment chunks into an adjacent chunk on the same page (or carry chapter label)."""
    if not chunks:
        return []
    merged: list[dict[str, Any]] = []
    pending_prefix = ""
    pending_chapter: str | None = None

    for ch in chunks:
        text = (ch.get("text") or "").strip()
        if not text:
            continue
        chapter = ch.get("chapter") or detect_chapter_label(text) or pending_chapter
        if pending_prefix:
            text = (pending_prefix + "\n" + text).strip()
            pending_prefix = ""
            pending_chapter = None

        wcount = len(text.split())
        if wcount < min_words:
            # Prefer merging backward into previous chunk on same page if room permits
            if (
                merged
                and merged[-1]["page"] == ch["page"]
                and len(merged[-1]["text"].split()) + wcount <= max_words
            ):
                merged[-1]["text"] = merged[-1]["text"] + "\n" + text
                if chapter and not merged[-1].get("chapter"):
                    merged[-1]["chapter"] = chapter
            else:
                # Otherwise carry forward into next chunk (don't drop chapter headings!)
                pending_prefix = text
                pending_chapter = chapter
            continue

        item = dict(ch)
        item["text"] = text
        if chapter:
            item["chapter"] = chapter
        merged.append(item)

    if pending_prefix:
        if merged:
            merged[-1]["text"] = merged[-1]["text"] + "\n" + pending_prefix
        else:
            merged.append({"page": chunks[-1]["page"], "text": pending_prefix, "chapter": pending_chapter})
    return merged


# ---------------------------------------------------------------------------
# 2. Pure-Python Okapi BM25 + RRF Hybrid Retrieval (Experiment C)
# ---------------------------------------------------------------------------

_STOPWORDS = frozenset({
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "of", "in", "to", "for", "on", "with", "at", "by", "from", "as", "into",
    "about", "it", "its", "this", "that", "these", "those", "and", "or", "but",
    "if", "then", "so", "than", "when", "what", "which", "who", "whom", "where",
    "how", "why", "do", "does", "did", "have", "has", "had", "can", "could",
    "will", "would", "shall", "should", "may", "might", "must", "not", "no",
    "my", "your", "his", "her", "our", "their", "me", "you", "him", "us", "them",
    "he", "she", "they", "we", "i",
    # Common Hinglish/Hindi stopwords
    "hai", "hain", "tha", "thi", "the", "ka", "ki", "ke", "ko", "me", "mein",
    "se", "pe", "par", "aur", "ya", "bhi", "hi", "ne", "ye", "yeh", "wo", "woh",
    "kya", "kaise", "kahan", "kab", "kyun", "kiska", "kiski", "bata", "batao",
    "है", "हैं", "था", "थी", "थे", "का", "की", "के", "को", "में", "से", "पर", "और", "या", "भी", "क्या", "कैसे", "कहाँ", "कब", "क्यों",
})

_TOKEN_RE = re.compile(r"[a-z0-9\u0900-\u097f]+", re.IGNORECASE)
_PROPER_ENTITY_RE = re.compile(r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})*)\b")


def bm25_tokenize(text: str, drop_stopwords: bool = True) -> list[str]:
    """Tokenize English, Roman Hindi, and Devanagari text for BM25."""
    toks = [t.lower() for t in _TOKEN_RE.findall(text or "")]
    if drop_stopwords:
        filtered = [t for t in toks if t not in _STOPWORDS and len(t) > 1]
        return filtered if filtered else toks
    return toks


def extract_query_entities(query: str) -> list[str]:
    """Extract capitalized proper-name phrases from a query (excluding leading sentence word if generic)."""
    entities: list[str] = []
    generic_starts = {
        "What", "Where", "When", "Who", "Which", "Why", "How", "Does", "Did", "Is",
        "Are", "Was", "Were", "Can", "Could", "Tell", "Explain", "Describe", "List",
        "Compare", "Summarize", "According", "Based", "Give", "Show", "Find", "Name",
    }
    for m in _PROPER_ENTITY_RE.finditer(query or ""):
        phrase = m.group(1).strip()
        first = phrase.split()[0]
        if first in generic_starts:
            rest = phrase.split()[1:]
            if rest:
                entities.append(" ".join(rest))
            continue
        entities.append(phrase)
    return list(dict.fromkeys(entities))


class BM25Index:
    """Lightweight Okapi BM25 index over chunk texts with zero external deps."""

    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.n_docs = len(texts)
        self.doc_lens: list[int] = []
        self.postings: dict[str, list[tuple[int, int]]] = collections.defaultdict(list)

        total_len = 0
        for idx, txt in enumerate(texts):
            toks = bm25_tokenize(txt)
            dlen = len(toks)
            self.doc_lens.append(dlen)
            total_len += dlen
            tf = collections.Counter(toks)
            for term, freq in tf.items():
                self.postings[term].append((idx, freq))

        self.avgdl = (total_len / self.n_docs) if self.n_docs > 0 else 1.0
        self.idf: dict[str, float] = {}
        for term, plist in self.postings.items():
            df = len(plist)
            self.idf[term] = math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))

    def score_all(self, query: str) -> dict[int, float]:
        q_toks = bm25_tokenize(query)
        if not q_toks:
            return {}
        scores: dict[int, float] = collections.defaultdict(float)
        for term in set(q_toks):
            plist = self.postings.get(term)
            if not plist:
                continue
            idf = self.idf[term]
            for doc_idx, tf in plist:
                dlen = self.doc_lens[doc_idx]
                denom = tf + self.k1 * (1.0 - self.b + self.b * dlen / self.avgdl)
                scores[doc_idx] += idf * (tf * (self.k1 + 1.0)) / denom
        return dict(scores)

    def top_k(self, query: str, k: int = 20) -> list[tuple[int, float]]:
        scores = self.score_all(query)
        return sorted(scores.items(), key=lambda x: x[1], reverse=True)[:k]


def rrf_fuse(
    dense_ranked: list[tuple[int, float]],
    bm25_ranked: list[tuple[int, float]],
    k: int = 60,
    dense_weight: float = 1.0,
    bm25_weight: float = 1.0,
) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion combining dense and BM25 rankings."""
    fused: dict[int, float] = {}
    for rank, (doc_idx, _sc) in enumerate(dense_ranked, start=1):
        fused[doc_idx] = fused.get(doc_idx, 0.0) + dense_weight / (k + rank)
    for rank, (doc_idx, _sc) in enumerate(bm25_ranked, start=1):
        fused[doc_idx] = fused.get(doc_idx, 0.0) + bm25_weight / (k + rank)
    return sorted(fused.items(), key=lambda x: x[1], reverse=True)


_OPENING_QUERY_RE = re.compile(
    r"\b(?:opening\s+(?:scene|gathering|chapter|pages?)|first\s+chapter|beginning\s+of\s+the\s+book|start\s+of\s+the\s+book)\b",
    re.IGNORECASE,
)


def entity_boost_scores(
    candidates: list[tuple[int, float]],
    chunks: list[dict[str, Any]],
    query: str,
    full_match_bonus: float = 0.008,
    partial_mismatch_penalty: float = 0.004,
) -> list[tuple[int, float]]:
    """Gently boost chunks containing exact multi-word entities from the query;
    also boost early pages (<=15) for explicit opening-scene/first-chapter queries."""
    entities = extract_query_entities(query)
    multi_word = [e for e in entities if " " in e]
    is_opening = bool(_OPENING_QUERY_RE.search(query or ""))
    if not multi_word and not is_opening:
        return candidates

    adjusted: list[tuple[int, float]] = []
    for doc_idx, score in candidates:
        txt_low = (chunks[doc_idx].get("text") or "").lower()
        pg = int(chunks[doc_idx].get("page", 9999))
        bonus = 0.0
        for ent in multi_word:
            el = ent.lower()
            parts = el.split()
            if el in txt_low:
                bonus += full_match_bonus
            elif len(parts) >= 2 and parts[0] in txt_low and parts[-1] not in txt_low:
                bonus -= partial_mismatch_penalty
        if is_opening and pg <= 15:
            bonus += 0.015
        adjusted.append((doc_idx, score + bonus))
    return sorted(adjusted, key=lambda x: x[1], reverse=True)


# ---------------------------------------------------------------------------
# 3. Conditional Conversational Query Rewriting & Neighbor Expansion (Exp D)
# ---------------------------------------------------------------------------

_PRONOUN_REF_RE = re.compile(
    r"\b(?:he|him|his|she|her|hers|it|its|they|them|their|that|this|those|these|"
    r"previous|earlier|same|above|uska|uski|unke|unki|iska|iski|woh|wo|ye|yeh)\b",
    re.IGNORECASE,
)


def needs_query_rewrite(query: str, history: list[dict[str, str]] | None) -> bool:
    """Trigger rewriting ONLY when history exists AND the query contains an unresolved pronoun/reference."""
    if not history:
        return False
    q = (query or "").strip()
    if len(q.split()) > 16 and extract_query_entities(q):
        return False
    if _PRONOUN_REF_RE.search(q):
        return True
    # Very short follow-ups like "And his age?" / "What about leave?"
    if len(q.split()) <= 5 and not extract_query_entities(q):
        return True
    return False


def _recent_entities_from_history(history: list[dict[str, str]]) -> list[str]:
    """Scan recent turns (newest first) for salient proper-name entities."""
    found: list[str] = []
    for msg in reversed(history[-6:]):
        content = msg.get("content") or ""
        # Prefer multi-word proper nouns first
        ents = extract_query_entities(content)
        multi = [e for e in ents if " " in e]
        single = [e for e in ents if " " not in e and len(e) >= 4]
        for e in multi + single:
            if e not in found:
                found.append(e)
        if multi:
            break
    return found


def rewrite_query_from_history(query: str, history: list[dict[str, str]] | None) -> tuple[str, bool]:
    """Deterministically rewrite a coreferential follow-up query using recent entities (no extra LLM call!)."""
    if not needs_query_rewrite(query, history):
        return query, False
    entities = _recent_entities_from_history(history or [])
    if not entities:
        return query, False
    anchor = entities[0]
    # Avoid duplicating if already present
    if anchor.lower() in query.lower():
        return query, False
    rewritten = f"{anchor} — {query}"
    return rewritten, True


def expand_with_neighbors(
    hits: list[dict[str, Any]],
    all_chunks: list[dict[str, Any]],
    hit_indices: list[int],
    max_extra_words: int = 90,
) -> list[dict[str, Any]]:
    """Optionally attach brief adjacent text from prev/next chunk on the SAME page
    to recover split multi-fact passages (GAP-RAG-004) or dialogue attribution (GAP-RAG-024)."""
    if not hits or not all_chunks or len(hit_indices) != len(hits):
        return hits
    expanded: list[dict[str, Any]] = []
    for hit, idx in zip(hits, hit_indices):
        item = dict(hit)
        base_text = item.get("text") or ""
        page = item.get("page")
        doc_id = item.get("doc_id")
        parts: list[str] = []
        extra_used = 0

        # Check previous chunk on same page/doc if dialogue continuation or short chunk
        if idx > 0:
            prev_c = all_chunks[idx - 1]
            if prev_c.get("page") == page and prev_c.get("doc_id") == doc_id:
                if is_dialogue_continuation(prev_c.get("text", ""), base_text) or len(base_text.split()) < 40:
                    snippet = " ".join(prev_c.get("text", "").split()[-35:])
                    if snippet and snippet not in base_text:
                        parts.append(snippet)
                        extra_used += len(snippet.split())

        parts.append(base_text)

        # Check next chunk on same page/doc if budget remains
        if idx + 1 < len(all_chunks) and extra_used < max_extra_words:
            next_c = all_chunks[idx + 1]
            if next_c.get("page") == page and next_c.get("doc_id") == doc_id:
                budget = max_extra_words - extra_used
                snippet = " ".join(next_c.get("text", "").split()[:min(budget, 45)])
                if snippet and snippet not in base_text:
                    parts.append(snippet)

        item["text"] = "\n".join(parts).strip()
        item["expanded"] = len(parts) > 1
        expanded.append(item)
    return expanded


def check_evidence_sufficiency(hits: list[dict[str, Any]], min_dense_score: float = 0.25) -> dict[str, Any]:
    """Conservative evidence-sufficiency signal — never a hardcoded universal threshold."""
    if not hits:
        return {"sufficient": False, "max_score": 0.0, "reason": "no_hits"}
    max_dense = max(float(h.get("dense_score", h.get("score", 0.0))) for h in hits)
    if max_dense < min_dense_score:
        return {"sufficient": False, "max_score": round(max_dense, 4), "reason": "low_dense_score"}
    return {"sufficient": True, "max_score": round(max_dense, 4), "reason": "ok"}


# ---------------------------------------------------------------------------
# 4. Citation & Claim-to-Source Grounding Validation (Experiment E)
# ---------------------------------------------------------------------------

_CITE_PAGE_RE = re.compile(r"\[(?:Page|page|Pg\.?|P\.?)\s*(\d+)\]")


def extract_cited_pages(answer: str) -> list[int]:
    """Return unique page numbers actually cited in the model's answer (separate from retrieved pages)."""
    seen: list[int] = []
    for m in _CITE_PAGE_RE.finditer(answer or ""):
        p = int(m.group(1))
        if p not in seen:
            seen.append(p)
    return seen


def validate_citations_and_claims(
    answer: str,
    hits: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate BOTH structural citation IDs AND lexical/numeric claim-to-source support.

    Never treats a valid page number as proof of a supported claim.
    """
    retrieved_pages = sorted({int(h["page"]) for h in hits})
    cited_pages = extract_cited_pages(answer)
    valid_cited = [p for p in cited_pages if p in retrieved_pages]
    invalid_cited = [p for p in cited_pages if p not in retrieved_pages]

    by_page: dict[int, str] = collections.defaultdict(str)
    for h in hits:
        by_page[int(h["page"])] += "\n" + (h.get("text") or "")

    # Split answer into sentences containing citations
    sents = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", (answer or "").strip()) if s.strip()]
    claim_checks: list[dict[str, Any]] = []
    for sent in sents:
        pages_in_sent = extract_cited_pages(sent)
        if not pages_in_sent:
            continue
        clean_sent = _CITE_PAGE_RE.sub("", sent)
        claim_toks = set(bm25_tokenize(clean_sent))
        claim_nums = set(re.findall(r"\b\d+(?:[.,]\d+)?\b", clean_sent))
        # Aggregate text of ONLY the pages cited in THIS sentence
        src_text = "\n".join(by_page.get(p, "") for p in pages_in_sent if p in retrieved_pages)
        src_toks = set(bm25_tokenize(src_text))
        src_nums = set(re.findall(r"\b\d+(?:[.,]\d+)?\b", src_text))

        if not src_text.strip():
            claim_checks.append({
                "sentence": sent,
                "cited_pages": pages_in_sent,
                "supported": False,
                "reason": "invalid_page_id",
                "overlap": 0.0,
            })
            continue

        # Numbers in claim must appear in cited source (catches fabricated stats/dates/ages!)
        missing_nums = [n for n in claim_nums if n not in src_nums and len(n) >= 2]
        overlap = (len(claim_toks & src_toks) / max(1, len(claim_toks))) if claim_toks else 0.0
        supported = (overlap >= 0.25) and (not missing_nums)
        reason = "supported" if supported else ("unsupported_number" if missing_nums else "low_lexical_overlap")
        claim_checks.append({
            "sentence": sent,
            "cited_pages": pages_in_sent,
            "supported": supported,
            "reason": reason,
            "overlap": round(overlap, 3),
            "missing_numbers": missing_nums,
        })

    n_claims = len(claim_checks)
    n_supported = sum(1 for c in claim_checks if c["supported"])
    return {
        "retrieved_pages": retrieved_pages,
        "cited_pages": cited_pages,
        "valid_cited_pages": valid_cited,
        "invalid_cited_pages": invalid_cited,
        "citation_id_valid": len(invalid_cited) == 0,
        "claim_count": n_claims,
        "supported_claim_count": n_supported,
        "claim_support_rate": round(n_supported / n_claims, 4) if n_claims > 0 else None,
        "claim_checks": claim_checks,
    }
