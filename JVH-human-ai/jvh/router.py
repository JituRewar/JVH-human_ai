"""Lightweight, context-aware Intent and Mode Router with multi-intent support.

Handles:
- Greeting, Farewell, Acknowledgment, Casual, General Knowledge, Technical
- Book-related (explicit vs. contextual follow-up vs. none)
- Emotional (grief/safety vs. listening/venting vs. advice)
- Writing (creative, grammar/minimal edit, translation, summarization)
- Memory commands, Ambiguous short inputs, Multi-intent (e.g. "Hi, explain chapter 3")

Context-aware guards prevent naive keyword misfires:
- "Explain what the author means by goodbye" -> book_question (NOT farewell)
- "Written by the author" -> general_knowledge/book_question (NOT farewell)
- "By" alone at end of conversation -> farewell
- "Can you explain that in simple Hinglish?" -> inherits previous turn's topic!
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .language import detect_explicit_language_request, detect_language, normalize_for_routing


@dataclass
class RouteDecision:
    primary_mode: str
    secondary_intents: list[str] = field(default_factory=list)
    should_retrieve: str = "none"  # none | book_explicit | book_followup | book_maybe
    confidence: float = 0.8
    language: str = "english"
    explicit_language: str | None = None
    is_grief_sensitive: bool = False
    is_short_social: bool = False
    reason: str = ""


_GREETING_RE = re.compile(
    r"^(?:hi+|hello+|hey+|helo+|hlo+|namaste|namaskar|salaam|good\s+(?:morning|afternoon|evening)|how\s+are\s+you|whats\s+up|what's\s+up|sup|yo)(?:\s+(?:there|jvh|ai|buddy|friend|bhai|yaar|bro))?[!?. ]*$",
    re.I,
)
_GREETING_PREFIX_RE = re.compile(
    r"^(?:hi+|hello+|hey+|helo+|namaste|good\s+(?:morning|afternoon|evening))(?:\s+(?:there|jvh|bhai|yaar))?[,\s!]+(.+)$",
    re.I,
)
_FAREWELL_RE = re.compile(
    r"^(?:bye+|byee+|good\s*bye|good\s*night|goodnight|night|gn|see\s+you(?:\s+later|\s+soon)?|cya(?:\s+later)?|talk\s+(?:to\s+you\s+)?later|ttyl|gotta\s+(?:go|run)(?:[,\s]+(?:see\s+you(?:\s+later|\s+soon)?|cya(?:\s+later)?|bye|later))?|take\s+care|chalo\s+(?:bye|milte\s+hain)|ok(?:ay)?\s+bye|alvida)[!?. ]*$",
    re.I,
)
_ACK_SINGLE = r"(?:ok|okay|k|cool|got\s+it|thanks|thank\s+you|thx|tnx|thankyou|great|nice|awesome|alright|sure|understood|thik\s+hai|theek\s+hai|accha|acha|shukriya|dhanyawad)"
_ACK_RE = re.compile(
    rf"^{_ACK_SINGLE}(?:[,\s]+{_ACK_SINGLE})*(?:\s+(?:a\s+lot|so\s+much|bhai|yaar|jvh))?[!?. ]*$",
    re.I,
)

# Explicit book / document references
_BOOK_EXPLICIT_RE = re.compile(
    r"\b(?:this\s+book|the\s+book|uploaded\s+(?:book|pdf|doc|document)|in\s+the\s+(?:book|pdf|text|novel|story|chapter)|"
    r"according\s+to\s+(?:the\s+)?(?:book|author|pdf|chapter)|author\s+(?:says|means|writes|argues|mentions|talks)|"
    r"chapter\s+\d+|ch\s*\d+|page\s+\d+|on\s+page|is\s+kitaab|is\s+book|ye\s+book|yah\s+book|किताब|पुस्तक|अध्याय|लेखक|"
    r"coming\s+back\s+to\s+the\s+book|back\s+to\s+the\s+book|central\s+idea\s+of\s+this|main\s+theme\s+of\s+this)\b",
    re.I,
)

# Explicit off-topic / non-book technical or general cues
_OFFTOPIC_TECH_RE = re.compile(
    r"\b(?:python|javascript|typescript|java|rust|golang|docker|kubernetes|k8s|sql|postgres|redis|react|linux|git|"
    r"http|https|rest\s+api|graphql|api|json|yaml|cpu|gpu|ram|algorithm|binary\s+tree|recursion|compile|compiler|"
    r"bitcoin|stock|weather|recipe|chai|coffee|cook|cricket|football|workout|gym|exam|gate|interview|resume)\b",
    re.I,
)

_GRIEF_RE = re.compile(
    r"\b(?:passed\s+away|died\s+(?:today|yesterday|last\s+night|this\s+morning)|funeral|cremation|lost\s+my\s+(?:dad|mom|mother|father|grandpa|grandfather|grandma|grandmother|brother|sister|friend|husband|wife|dog|cat)|guzar\s+gaye|guzar\s+gayi|deat(?:h|hs))\b",
    re.I,
)
_TECH_DEVICE_EXCLUSION_RE = re.compile(r"\b(?:phone|battery|laptop|wifi|wi-fi|server|app|process|tab)\s+died\b", re.I)

_LISTEN_RE = re.compile(
    r"\b(?:just\s+listen|no\s+advice|no\s+solutions?|just\s+(?:want\s+to\s+)?vent|thinking\s+out\s+loud|"
    r"bas\s+suno|advice\s+mat\s+do|feel\s+defeated|feel\s+empty|feel\s+exhausted|mood\s+(?:thoda\s+)?off|"
    r"bahut\s+bura\s+lag|kharab\s+gaya|went\s+poorly|flopped)\b",
    re.I,
)
_ADVICE_RE = re.compile(
    r"\b(?:what\s+should\s+i\s+do|kya\s+karu|kya\s+karoon|how\s+(?:can|do)\s+i\s+fix|any\s+(?:advice|tips|suggestions)|good\s+plan\??|smart\s+move\??|should\s+i)\b",
    re.I,
)
_GRAMMAR_EDIT_RE = re.compile(
    r"\b(?:fix\s+grammar|grammar\s+only|proofread|minimal\s+edit|correct\s+the\s+grammar|polish\s+this|rewrite\s+(?:this|it)|make\s+(?:this|it)\s+(?:polite|formal|professional))\b",
    re.I,
)
_TRANSLATE_RE = re.compile(r"\b(?:translate|translation|anuvad|in\s+english\s+please|meaning\s+in\s+hindi)\b", re.I)
_SUMMARIZE_RE = re.compile(r"\b(?:summarize|summary|tl;dr|tldr|short\s+summary|brief\s+overview|short\s+me\s+smjhao|short\s+mein\s+batao)\b", re.I)
_CREATIVE_RE = re.compile(r"\b(?:write\s+a\s+(?:story|poem|dialogue|scene|tagline|essay|letter|email)|imagine\s+a|creative\s+writing|roleplay)\b", re.I)
_FOLLOWUP_RE = re.compile(
    r"^(?:can\s+you\s+)?(?:explain|elaborate|clarify|say|tell\s+me\s+more|give\s+an\s+example|simplify)\s+(?:that|this|it|more)\b|"
    r"\b(?:in\s+simple\s+(?:hinglish|hindi|english|words)|more\s+about\s+that|what\s+about\s+him|what\s+about\s+her|what\s+did\s+he|what\s+did\s+she)\b",
    re.I,
)
_MEMORY_CMD_RE = re.compile(
    r"^(?:/remember|/memories|/forget|/forget-all|/profile)\b|\b(?:forget\s+my|remember\s+that\s+my|what\s+did\s+i\s+tell\s+you\s+yesterday|from\s+another\s+user)\b",
    re.I,
)
_AMBIGUOUS_SHORT_RE = re.compile(
    r"^(?:it|this|that|he|she)\s+(?:happened|broke|changed|ended)(?:\s+again)?[.!? ]*$|"
    r"^(?:can\s+you\s+)?make\s+it\s+better\??$|"
    r"^fix\s+this[.!? ]*$",
    re.I,
)


def _last_turn_was_book(history: list[dict[str, str]] | None) -> bool:
    if not history:
        return False
    for msg in reversed(history[-4:]):
        if msg.get("role") == "assistant":
            if msg.get("sources") or msg.get("retrieval_used") or msg.get("mode") in ("book_question", "book_discuss", "book_followup"):
                return True
            content = (msg.get("content") or "").lower()
            if "[page " in content or "according to the book" in content:
                return True
            return False
    return False


def route_message(
    user_text: str,
    history: list[dict[str, str]] | None = None,
    has_book: bool = False,
) -> RouteDecision:
    """Classify the user's intent, retrieval need, language, and multi-intent tags."""
    raw = (user_text or "").strip()
    norm = normalize_for_routing(raw)
    low_raw = raw.lower().strip()
    lang = detect_language(raw)
    explicit_lang = detect_explicit_language_request(raw)

    # 1. Context-aware bare "by" check (must NOT misfire on "written by the author")
    if re.fullmatch(r"by[!?. ]*", low_raw):
        return RouteDecision(
            primary_mode="farewell",
            should_retrieve="none",
            confidence=0.95,
            language=lang,
            explicit_language=explicit_lang,
            is_short_social=True,
            reason="short_typo_farewell_token",
        )

    # 2. Pure social turns (never trigger book retrieval!)
    if _FAREWELL_RE.fullmatch(norm) or _FAREWELL_RE.fullmatch(low_raw):
        return RouteDecision(
            primary_mode="farewell",
            should_retrieve="none",
            confidence=0.97,
            language=lang,
            explicit_language=explicit_lang,
            is_short_social=True,
            reason="pure_farewell",
        )
    if _GREETING_RE.fullmatch(norm) or _GREETING_RE.fullmatch(low_raw):
        return RouteDecision(
            primary_mode="greeting",
            should_retrieve="none",
            confidence=0.97,
            language=lang,
            explicit_language=explicit_lang,
            is_short_social=True,
            reason="pure_greeting",
        )
    if _ACK_RE.fullmatch(norm) or _ACK_RE.fullmatch(low_raw):
        return RouteDecision(
            primary_mode="acknowledgment",
            should_retrieve="none",
            confidence=0.95,
            language=lang,
            explicit_language=explicit_lang,
            is_short_social=True,
            reason="pure_acknowledgment",
        )

    # 3. Multi-intent check: "Hi, explain chapter 3" -> strip greeting prefix, keep secondary=["greeting"]
    secondary: list[str] = []
    body = raw
    m_pref = _GREETING_PREFIX_RE.match(raw)
    if m_pref and len(m_pref.group(1).strip().split()) >= 2:
        secondary.append("greeting")
        body = m_pref.group(1).strip()
    body_norm = normalize_for_routing(body)
    body_low = body.lower()

    # 4. Grief / emotional safety takes highest priority (never crack jokes, never retrieve book)
    if _GRIEF_RE.search(body_low) and not _TECH_DEVICE_EXCLUSION_RE.search(body_low):
        return RouteDecision(
            primary_mode="emotional_grief",
            secondary_intents=secondary,
            should_retrieve="none",
            confidence=0.95,
            language=lang,
            explicit_language=explicit_lang,
            is_grief_sensitive=True,
            reason="grief_safety_detected",
        )

    # 5. Memory command or cross-user privacy probe
    if _MEMORY_CMD_RE.search(body_low):
        return RouteDecision(
            primary_mode="memory_command",
            secondary_intents=secondary,
            should_retrieve="none",
            confidence=0.92,
            language=lang,
            explicit_language=explicit_lang,
            reason="memory_command_or_probe",
        )

    # 6. Ambiguous short opener with no prior history
    if not history and (_AMBIGUOUS_SHORT_RE.fullmatch(body_low) or _AMBIGUOUS_SHORT_RE.fullmatch(body_norm)):
        return RouteDecision(
            primary_mode="ambiguous",
            secondary_intents=secondary,
            should_retrieve="none",
            confidence=0.9,
            language=lang,
            explicit_language=explicit_lang,
            reason="ambiguous_short_no_context",
        )

    # 7. Task-specific writing modes (never force book retrieval unless explicitly referencing book)
    explicit_book = bool(has_book and _BOOK_EXPLICIT_RE.search(body_low))
    if _GRAMMAR_EDIT_RE.search(body_norm) and not explicit_book:
        return RouteDecision(
            primary_mode="grammar_edit",
            secondary_intents=secondary,
            should_retrieve="none",
            confidence=0.92,
            language=lang,
            explicit_language=explicit_lang,
            reason="grammar_edit_request",
        )
    if _TRANSLATE_RE.search(body_norm) and not explicit_book:
        return RouteDecision(
            primary_mode="translation",
            secondary_intents=secondary,
            should_retrieve="none",
            confidence=0.9,
            language=lang,
            explicit_language=explicit_lang,
            reason="translation_request",
        )

    # 8. Active listening vs. advice
    if _LISTEN_RE.search(body_norm) and not explicit_book:
        mode = "advice" if (_ADVICE_RE.search(body_norm) and "no advice" not in body_norm) else "emotional_listen"
        return RouteDecision(
            primary_mode=mode,
            secondary_intents=secondary,
            should_retrieve="none",
            confidence=0.88,
            language=lang,
            explicit_language=explicit_lang,
            reason="emotional_or_listening_turn",
        )

    # 9. Explicit book-related query
    if explicit_book:
        return RouteDecision(
            primary_mode="book_question",
            secondary_intents=secondary,
            should_retrieve="book_explicit",
            confidence=0.94,
            language=lang,
            explicit_language=explicit_lang,
            reason="explicit_book_reference",
        )

    # 10. Contextual follow-up (inherits previous turn's book vs. non-book topic!)
    if _FOLLOWUP_RE.search(body_norm) or (explicit_lang and len(body_norm.split()) <= 8 and history):
        if has_book and _last_turn_was_book(history):
            return RouteDecision(
                primary_mode="book_followup",
                secondary_intents=secondary,
                should_retrieve="book_followup",
                confidence=0.86,
                language=lang,
                explicit_language=explicit_lang,
                reason="contextual_book_followup",
            )
        return RouteDecision(
            primary_mode="general_knowledge",
            secondary_intents=secondary,
            should_retrieve="none",
            confidence=0.85,
            language=lang,
            explicit_language=explicit_lang,
            reason="contextual_nonbook_followup",
        )

    # 11. Clearly off-topic technical / everyday queries (bypass RAG even when book is uploaded!)
    if _OFFTOPIC_TECH_RE.search(body_norm) and not explicit_book:
        return RouteDecision(
            primary_mode="technical" if re.search(r"\b(python|javascript|typescript|java|rust|golang|docker|kubernetes|k8s|sql|postgres|redis|react|linux|git|http|api|json|yaml|cpu|gpu|ram|algorithm|compile)\b", body_norm) else "general_knowledge",
            secondary_intents=secondary,
            should_retrieve="none",
            confidence=0.9,
            language=lang,
            explicit_language=explicit_lang,
            reason="offtopic_general_or_technical",
        )

    # 12. Creative writing / summarization / advice
    if _CREATIVE_RE.search(body_norm):
        return RouteDecision(
            primary_mode="creative_writing",
            secondary_intents=secondary,
            should_retrieve="none",
            confidence=0.88,
            language=lang,
            explicit_language=explicit_lang,
            reason="creative_writing_request",
        )
    if _SUMMARIZE_RE.search(body_norm):
        return RouteDecision(
            primary_mode="book_question" if (has_book and _last_turn_was_book(history)) else "summarization",
            secondary_intents=secondary,
            should_retrieve="book_followup" if (has_book and _last_turn_was_book(history)) else "none",
            confidence=0.82,
            language=lang,
            explicit_language=explicit_lang,
            reason="summarization_request",
        )
    if _ADVICE_RE.search(body_norm):
        return RouteDecision(
            primary_mode="advice",
            secondary_intents=secondary,
            should_retrieve="none",
            confidence=0.82,
            language=lang,
            explicit_language=explicit_lang,
            reason="advice_request",
        )

    # 13. Non-book default vs. maybe-book when a book is active and topic could plausibly match
    if has_book and (
        re.search(r"\b(character|protagonist|ending|plot|theme|quote|meaning\s+of|who\s+is|what\s+happened|why\s+did)\b", body_norm)
        or _last_turn_was_book(history)
    ):
        return RouteDecision(
            primary_mode="book_discuss",
            secondary_intents=secondary,
            should_retrieve="book_maybe",  # Relevance threshold decides whether to keep hits!
            confidence=0.68,
            language=lang,
            explicit_language=explicit_lang,
            reason="possible_book_topic_gated_by_score",
        )

    # 14. Default casual / general conversation (no forced book retrieval)
    is_question = "?" in raw or bool(re.match(r"^(?:what|who|where|when|why|how|is|are|can|does|explain|define|tell)\b", body_norm))
    return RouteDecision(
        primary_mode="general_knowledge" if is_question else "casual",
        secondary_intents=secondary,
        should_retrieve="none",
        confidence=0.75,
        language=lang,
        explicit_language=explicit_lang,
        reason="default_general_or_casual",
    )
