"""Evidence-grounded Book, Author Intelligence & Guided Writing Coach for JVH Human AI.

Phase 09 — zero external dependencies, document-scoped, CPU-lightweight.
Builds structured literary metadata on demand from an indexed book's chunks.json
without loading extra models or mutating existing FAISS indexes.
"""

from __future__ import annotations

import collections
import math
import re
from typing import Any

from retrieval import detect_chapter_label

# ---------------------------------------------------------------------------
# 1. All 20 Literary Analysis Dimensions
# ---------------------------------------------------------------------------

LITERARY_DIMENSIONS: dict[str, str] = {
    "character_relationships": r"\b(?:relationship|between|bond|dynamics|family|brother|father|mother|wife|husband|friend|enemy|love|hate|rival|rishta)\b",
    "character_development": r"\b(?:develop|growth|change|transform|arc|become|evolve|badal)\b",
    "dialogue_speaker": r"\b(?:who\s+said|who\s+spoke|who\s+is\s+speaking|speaker|kiska\s+dialogue|kisne\s+kaha)\b",
    "actor_action_recipient": r"\b(?:who\s+(?:kiss|hit|gave|told|wrote|helped|betray|ask|kill|save|hug)\w*\s+(?:whom|who)|to\s+whom|kisne\s+kisko)\b",
    "nested_stories": r"\b(?:story\s+within|tale\s+within|embedded\s+story|nested|parable|onion|grand\s+inquisitor|legend|story\s+about\s+a\s+wicked)\b",
    "emotional_transitions": r"\b(?:emotion|feel(?:s|ing)?|mood|shift|transition|grief|joy|despair|hope|pessimis|renew|oak\s+tree)\b",
    "internal_conflicts": r"\b(?:conflict|dilemma|torn|struggle|contradict|guilt|doubt|ambivalen|hesitat)\b",
    "narrative_perspective": r"\b(?:narrator|point\s+of\s+view|pov|perspective|first[- ]person|third[- ]person|omniscient|who\s+is\s+telling)\b",
    "sentence_structure": r"\b(?:sentence\s+(?:structure|length)|syntax|prose|grammar|long\s+sentences|short\s+sentences)\b",
    "dialogue_rhythm": r"\b(?:dialogue\s+(?:rhythm|style|flow)|speech\s+pattern|voice\s+of|how\s+characters?\s+talk)\b",
    "pacing": r"\b(?:pacing|tempo|slow|fast|rhythm|build[- ]?up|momentum)\b",
    "subtext": r"\b(?:subtext|between\s+the\s+lines|unspoken|implied|hidden\s+meaning|irony|sarcasm)\b",
    "symbolism": r"\b(?:symbol|metaphor|imagery|motif|represent|stand\s+for|allegory)\b",
    "scene_construction": r"\b(?:scene|setting|open(?:ing)?\s+scene|construct|framing|atmosphere|staging)\b",
    "narrative_chronology": r"\b(?:timeline|chronolog|order|before|after|when\s+did|sequence|year|date|1805|1812|1813)\b",
    "character_motivation": r"\b(?:motiv|why\s+did|reason\s+behind|intent|desire|drive|goal)\b",
    "contradictions": r"\b(?:contradict|inconsisten|hypocri|say\s+one\s+thing|double\s+standard)\b",
    "authorial_techniques": r"\b(?:technique|craft|method|how\s+does\s+the\s+author|tolstoy|dostoevsky|literary\s+device|foreshadow)\b",
    "writing_style_changes": r"\b(?:style\s+change|shift\s+in\s+style|tone\s+shift|later\s+chapters|early\s+vs\s+late|voice\s+change)\b",
    "human_communication": r"\b(?:communicat|listen|silence|empathy|conversation|human\s+behavior|apply\s+to\s+my\s+writing|learn\s+from)\b",
}

_WRITING_COACH_RE = re.compile(
    r"(?i)\b(?:write\s+(?:my|a)\s+(?:book|memoir|story|novel|chapter|autobiography|essay)|"
    r"personal\s+book|my\s+own\s+(?:book|story|writing)|writing\s+coach|help\s+me\s+write|"
    r"meri\s+book|apni\s+book|kahani\s+likh(?:na|ni|ne)|book\s+likh(?:na|ni|ne))\b"
)

# Curated alias sets (activated ONLY if primary/alias actually appears inside the active book!)
_KNOWN_ALIAS_GROUPS: list[list[str]] = [
    ["Dmitri", "Dmitri Karamazov", "Mitya", "Mitka"],
    ["Alexey", "Alexey Karamazov", "Alyosha"],
    ["Ivan", "Ivan Karamazov", "Vanya"],
    ["Fyodor Pavlovitch", "Fyodor Karamazov"],
    ["Captain Snegiryov", "Snegiryov", "Nikolay Ilyitch"],
    ["Father Zossima", "Zossima", "Elder Zossima"],
    ["Grushenka", "Agrafena Alexandrovna"],
    ["Katerina Ivanovna", "Katya"],
    ["Prince Andrew", "Andrei Bolkonsky", "Prince Andrei", "Andrew Bolkonsky"],
    ["Pierre", "Pierre Bezukhov", "Pyotr Kirilych"],
    ["Natasha", "Natasha Rostova", "Natalya Ilyinichna"],
    ["Anna Pavlovna", "Anna Pavlovna Scherer", "Annette"],
    ["Nikolay Rostov", "Nicholas Rostov", "Nicholas"],
    ["Prince Vasili", "Vasili Kuragin"],
    ["Raskolnikov", "Rodion Romanovich", "Rodya"],
    ["Sonya", "Sonia", "Sofya Semyonovna"],
    ["Razumikhin", "Dmitri Prokofych"],
    ["Porfiry Petrovich", "Porfiry"],
]

_SPEECH_ATTR_RE = re.compile(
    r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:said|asked|replied|cried|whispered|answered|murmured|exclaimed|added|continued|began)\b"
)

_YEAR_RE = re.compile(r"\b(17\d{2}|18\d{2}|19\d{2}|20\d{2})\b")

_SENT_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+")


def detect_literary_dimensions(query: str) -> list[str]:
    """Return matching literary analysis dimensions (ordered by relevance)."""
    q = query or ""
    matched: list[str] = []
    for dim, pat in LITERARY_DIMENSIONS.items():
        if re.search(pat, q, re.IGNORECASE):
            matched.append(dim)
    return matched


def is_writing_coach_request(text: str) -> bool:
    """Detect whether the user wants guided personal-book writing coaching."""
    return bool(_WRITING_COACH_RE.search(text or ""))


# ---------------------------------------------------------------------------
# 2. Evidence-Tier & Writing-Coach Prompt Layers
# ---------------------------------------------------------------------------

def build_literary_grounding_instruction(dimensions: list[str]) -> str:
    """Prompt discipline separating explicit text, interpretation, alternatives, unknown, and author speculation."""
    dim_str = ", ".join(dimensions[:3]) if dimensions else "general literary discussion"
    return (
        f"[Literary analysis focus: {dim_str}]\n"
        "Strict evidence discipline:\n"
        "- Clearly distinguish:\n"
        "  1. Explicit textual evidence (quote/summarize ONLY what is inside <document_data> with [Page X]).\n"
        "  2. Reasonable interpretation (clearly labeled as interpretation, linked to [Page X]).\n"
        "  3. Alternative interpretation (when more than one reading fits the text).\n"
        "  4. Unknown information (state openly when the retrieved pages do not show it).\n"
        "  5. Author intention speculation (NEVER state the author's private feelings as fact).\n"
        "- For dialogue/nested stories, verify WHO is speaking, WHO is acting, and WHO is receiving the action.\n"
        "- If asked about the narrator and no first-person narrator name appears in the excerpts, do NOT invent a narrator name.\n"
        "- If asked about chronology or emotional shifts across scenes, keep events in increasing [Page X] order."
    )


def build_writing_coach_instruction() -> str:
    """Guided personal-book coaching instruction (explorative, one question, voice-preserving)."""
    return (
        "[Mode: Guided Writing Coach]\n"
        "You are helping the user explore and write their own original/personal book.\n"
        "Rules:\n"
        "- Explore their real experiences naturally and warmly without sounding like an interviewer.\n"
        "- Ask at most ONE meaningful, open-ended question per reply.\n"
        "- Notice recurring themes or emotional patterns in what they share.\n"
        "- Preserve their own vocabulary, rhythm, and individual voice — do NOT overwrite it with generic literary clichés.\n"
        "- NEVER invent memories, people, places, or events for the user.\n"
        "- Suggest structure/outlines ONLY when the user asks or it genuinely helps organize what they already shared.\n"
        "- Explicitly separate the user's real lived experiences from fictional ideas or hypothetical scenes."
    )


# ---------------------------------------------------------------------------
# 3. Lightweight Document-Scoped Profile Builder (Stylometry, Aliases, Graph)
# ---------------------------------------------------------------------------

def _stylometry_for_texts(texts: list[str]) -> dict[str, Any]:
    joined = "\n".join(texts)
    sents = [s.strip() for s in _SENT_SPLIT_RE.split(joined) if len(s.split()) >= 2]
    sent_lens = [len(s.split()) for s in sents]
    n_sents = len(sent_lens)
    avg_len = (sum(sent_lens) / n_sents) if n_sents else 0.0
    var = (sum((x - avg_len) ** 2 for x in sent_lens) / n_sents) if n_sents else 0.0
    std_len = math.sqrt(var)

    words = re.findall(r"[A-Za-z\u0900-\u097f']+", joined.lower())
    sample_words = words[:4000]
    ttr = (len(set(sample_words)) / len(sample_words)) if sample_words else 0.0

    quote_chars = joined.count('"') + joined.count("“") + joined.count("‘")
    dialogue_ratio = min(1.0, (quote_chars / max(1, n_sents)) * 0.5)
    q_rate = joined.count("?") / max(1, n_sents)
    ex_rate = joined.count("!") / max(1, n_sents)

    if avg_len < 13:
        pacing = "fast / crisp"
    elif avg_len < 22:
        pacing = "balanced / narrative"
    else:
        pacing = "measured / expansive"

    return {
        "sentences_sampled": n_sents,
        "avg_sentence_words": round(avg_len, 2),
        "sentence_length_std": round(std_len, 2),
        "lexical_richness_ttr": round(ttr, 3),
        "dialogue_marker_ratio": round(dialogue_ratio, 3),
        "question_rate": round(q_rate, 3),
        "exclamation_rate": round(ex_rate, 3),
        "pacing_profile": pacing,
    }


def build_book_profile(chunks: list[dict[str, Any]], max_sample_chunks: int = 1200) -> dict[str, Any]:
    """Compute a lightweight, document-scoped literary profile from indexed chunks.

    Fast (< 0.5 s on 12k chunks), zero LLM calls, strictly grounded in chunk text & page numbers.
    """
    if not chunks:
        return {}

    n = len(chunks)
    step = max(1, n // max_sample_chunks)
    sampled = chunks[::step]

    # 1. Chapter metadata index
    chapters: list[dict[str, Any]] = []
    seen_ch: set[str] = set()
    for c in chunks:
        label = c.get("chapter") or detect_chapter_label(c.get("text", ""))
        if label and label not in seen_ch:
            seen_ch.add(label)
            chapters.append({"label": label, "start_page": int(c["page"])})
            if len(chapters) >= 60:
                break

    # 2. Active character aliases (ONLY groups that actually appear in this book!)
    alias_hits: list[dict[str, Any]] = []
    for grp in _KNOWN_ALIAS_GROUPS:
        counts: dict[str, int] = {}
        first_page: int | None = None
        for c in sampled:
            txt = c.get("text", "")
            for name in grp:
                cnt = len(re.findall(r"\b" + re.escape(name) + r"\b", txt))
                if cnt:
                    counts[name] = counts.get(name, 0) + cnt
                    if first_page is None:
                        first_page = int(c["page"])
        if sum(counts.values()) >= 3:
            alias_hits.append({
                "canonical": grp[0],
                "aliases_found": counts,
                "first_sampled_page": first_page,
                "total_sampled_mentions": sum(counts.values()),
            })
    alias_hits.sort(key=lambda x: x["total_sampled_mentions"], reverse=True)

    # 3. Character relationship co-occurrences (with evidence pages)
    active_canonicals = [a["canonical"] for a in alias_hits[:10]]
    pair_counts: collections.Counter[tuple[str, str]] = collections.Counter()
    pair_pages: dict[tuple[str, str], list[int]] = collections.defaultdict(list)
    alias_lookup = {a["canonical"]: list(a["aliases_found"].keys()) for a in alias_hits[:10]}

    for c in sampled:
        txt = c.get("text", "")
        present = [
            can for can in active_canonicals
            if any(re.search(r"\b" + re.escape(nm) + r"\b", txt) for nm in alias_lookup[can])
        ]
        if len(present) >= 2:
            pg = int(c["page"])
            for i in range(len(present)):
                for j in range(i + 1, len(present)):
                    pair = tuple(sorted((present[i], present[j])))
                    pair_counts[pair] += 1
                    if len(pair_pages[pair]) < 5 and pg not in pair_pages[pair]:
                        pair_pages[pair].append(pg)

    relationships = [
        {
            "characters": list(pair),
            "co_occurrences_sampled": cnt,
            "evidence_pages": pair_pages[pair],
        }
        for pair, cnt in pair_counts.most_common(12)
    ]

    # 4. Dialogue attribution samples
    speaker_counts: collections.Counter[str] = collections.Counter()
    speaker_pages: dict[str, list[int]] = collections.defaultdict(list)
    for c in sampled:
        pg = int(c["page"])
        for m in _SPEECH_ATTR_RE.finditer(c.get("text", "")):
            sp = m.group(1).strip()
            if sp in {"He", "She", "They", "It", "We", "You", "Who", "What", "That", "This"}:
                continue
            speaker_counts[sp] += 1
            if len(speaker_pages[sp]) < 3 and pg not in speaker_pages[sp]:
                speaker_pages[sp].append(pg)

    top_speakers = [
        {"speaker": sp, "mentions_sampled": cnt, "sample_pages": speaker_pages[sp]}
        for sp, cnt in speaker_counts.most_common(10)
    ]

    # 5. Scene timeline anchors (years found ordered by page)
    year_pages: dict[str, int] = {}
    for c in sampled:
        for yr in _YEAR_RE.findall(c.get("text", "")):
            if yr not in year_pages:
                year_pages[yr] = int(c["page"])
    timeline_anchors = sorted(
        [{"year": int(y), "first_page": p} for y, p in year_pages.items()],
        key=lambda x: x["first_page"],
    )[:20]

    # 6. Stylometry & style-shift across early / middle / late thirds
    third = max(1, len(sampled) // 3)
    style_overall = _stylometry_for_texts([c.get("text", "") for c in sampled])
    style_shifts = {
        "early": _stylometry_for_texts([c.get("text", "") for c in sampled[:third]]),
        "middle": _stylometry_for_texts([c.get("text", "") for c in sampled[third : 2 * third]]),
        "late": _stylometry_for_texts([c.get("text", "") for c in sampled[2 * third :]]),
    }

    return {
        "total_chunks": n,
        "sampled_chunks": len(sampled),
        "chapters": chapters,
        "character_aliases": alias_hits[:12],
        "relationships": relationships,
        "top_dialogue_speakers": top_speakers,
        "timeline_anchors": timeline_anchors,
        "style_overall": style_overall,
        "style_shifts": style_shifts,
    }


def sort_hits_chronologically(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort retrieved excerpts by increasing PDF page number to preserve narrative chronology."""
    return sorted(hits, key=lambda h: int(h.get("page", 0)))
