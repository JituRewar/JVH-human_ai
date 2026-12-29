"""Lightweight adaptive conversational behavior layer for JVH Human AI.

Supports 10 core user intentions (+ natural closure):
- casual
- active_listening
- emotional_support
- advice
- brainstorming
- guided_reflection
- creative_writing
- editing
- factual
- book_discussion
- closure

Design rules:
- Pure Python, zero heavy deps, compatible with qwen3:1.7b on 16 GB CPU.
- Does NOT mechanically ban phrases — gives situation-aware tone & pacing guidance.
- Never invents personal human experiences or forces empathy/humor/questions.
"""

from __future__ import annotations

import re

INTENT_GUIDANCE: dict[str, str] = {
    "closure": "Style: brief natural goodbye, 1 short line, zero questions.",
    "active_listening": "Style: acknowledge quietly in 1–2 plain sentences; no advice, no lists, no questions.",
    "emotional_support": "Style: respond to the specific situation in 1–3 calm plain sentences; no slogans, no forced positivity, no advice unless asked.",
    "guided_reflection": "Style: acknowledge briefly and ask one thoughtful open question.",
    "brainstorming": "Style: give 3–5 concise, varied ideas.",
    "advice": "Style: practical, direct steps tailored to the situation; skip fluff.",
    "creative_writing": "Style: concrete imagery, varied rhythm, no clichés.",
    "editing": "Style: minimal edits preserving exact meaning, negations, and voice.",
    "factual": "Style: answer directly and concisely in plain English.",
    "book_discussion": "Style: thoughtful reading partner grounded in the text; natural prose.",
    "casual": "Style: keep it natural and brief (1–2 plain sentences); no praise for ordinary updates, no emojis, no forced questions.",
}

# Soft diagnostic patterns for evaluation (NOT hard output bans!)
ROBOTIC_OPENERS = (
    "that's a great question",
    "great question",
    "absolutely!",
    "absolutely,",
    "i completely understand",
    "that's a beautiful journey",
    "you are incredibly brave",
    "certainly!",
    "of course!",
)


def detect_intent(user_msg: str, in_book_mode: bool = False) -> str:
    """Classify the user's primary conversational intent using lightweight cues."""
    low = user_msg.strip().lower()

    # Natural conversation closure (EN + Hinglish + Hindi Devanagari)
    if (
        re.search(r"\b(good\s*night|bye|goodbye|ttyl|gotta go|going to sleep|need to sleep|so raha|sone ja raha|kal milte|talk later|leave me alone for now)\b", low)
        or any(p in user_msg for p in ("शुभ रात्रि", "सोने जा रहा", "अच्छा चलता"))
    ):
        return "closure"

    # Explicit editing / rewriting (EN + Hinglish + Hindi)
    if (
        re.search(r"\b(fix grammar|proofread|polish this|rewrite|edit this|make it polite|translate)\b", low)
        or any(p in user_msg for p in ("स्पष्ट हिंदी में लिखो", "सरल हिंदी में", "अनुवाद"))
    ):
        return "editing"

    # Explicit creative writing
    if re.search(r"\b(write a .*story|micro-story|poem|opening sentence|dialogue between|describe a .*without)\b", low):
        return "creative_writing"

    # Active listening (venting / no advice / wanting quiet)
    if (
        re.search(
            r"\b(just listen|no advice|no solutions|just want to vent|just wanted to say|thinking out loud|"
            r"bas sun|advice mat|baat karne ka mann nahi|kisi se baat karne ka)\b",
            low,
        )
        or any(p in user_msg for p in ("बस सुनो", "सलाह मत दो"))
    ):
        return "active_listening"

    # Brainstorming
    if re.search(r"\b(brainstorm|give me \d* ?ideas|hackathon ideas|name ideas|options for|ideas de)\b", low):
        return "brainstorming"

    # Guided personal reflection (EN + Hinglish + Hindi)
    if (
        re.search(
            r"\b(don't know what makes my story|feel stuck|ask .*one .*question|help me think|"
            r"confused about my career|clarifying question|ek sawaal pooch|samajh nahi aa raha)\b",
            low,
        )
        or any(p in user_msg for p in ("एक सवाल पूछो", "मुझे नहीं पता"))
    ):
        return "guided_reflection"

    # Explicit advice / how-to (EN + Hinglish + Hindi)
    if (
        re.search(r"\b(what should i do|how do i|how can i|give me .*steps|advise me|kya karu|kya karoon|kaise likhu)\b", low)
        or any(p in user_msg for p in ("उपाय", "क्या करूँ", "सुझाव दो"))
    ):
        return "advice"

    # Emotional support (direct, mixed, indirect, sarcasm, loss, pressure, boundaries)
    if (
        re.search(
            r"\b(feel (?:empty|alone|awful|crushed|scared|lost|exhausted|overwhelmed|guilty|sad|anxious|depressed|embarrassed)|"
            r"passed away|guzar gay\w*|nahi rah\w*|chal bas\w*|heartbroken|missed the cutoff|failed my|"
            r"got selected.*didn't|achieved everything.*empty|birthday.*passed|fantastic.*crashed|oh great.*meeting|"
            r"parents want me to|said no to my|bura lag raha|darr lag raha|darr lg rha|exhausting|heavy day|"
            r"two marks|pariksha rah|mehnat.*result nahi)\b",
            low,
        )
        or any(p in user_msg for p in ("परीक्षा रह गई", "मेहनत की थी", "बुरा लग रहा", "थकान", "दुख", "उदास"))
    ):
        return "emotional_support"

    # Book discussion
    if in_book_mode:
        if re.search(r"\b(kya scene|discuss|theme|character|journey|summarize|chapter|what happens)\b", low):
            return "book_discussion"
        return "factual"

    # Factual / direct lookup (EN + Hindi)
    if (low.endswith("?") and re.search(r"^(what|who|when|where|which|how many|is|does|are|can)\b", low)) or "क्या है?" in user_msg:
        return "factual"

    return "casual"


def get_style_instruction(intent: str) -> str:
    return INTENT_GUIDANCE.get(intent, INTENT_GUIDANCE["casual"])


def compute_style_metrics(response: str, intent: str) -> dict[str, object]:
    """Objective surface-style diagnostics (NOT a substitute for human judgment)."""
    low = response.strip().lower()
    words = len(response.split())
    has_robotic_opener = any(low.startswith(op) for op in ROBOTIC_OPENERS)
    has_bullets_or_headings = bool(re.search(r"(?m)^\s*(?:###|---|\d+[.)]|[-*]\s+)", response))
    q_count = response.count("?")
    return {
        "intent": intent,
        "word_count": words,
        "robotic_opener": has_robotic_opener,
        "formatted_list_or_heading": has_bullets_or_headings,
        "question_count": q_count,
    }


# ---------------------------------------------------------------------------
# Intelligent Intent-Based Conversation Router (no extra LLM call, CPU-light)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Lightweight Informal English & Spelling-Tolerant Normalization
# (Context-aware: NEVER rewrites "Who is this book by?" -> "bye"!)
# ---------------------------------------------------------------------------

_INFORMAL_WORD_MAP: dict[str, str] = {
    "hii": "hi", "hiii": "hi", "heyy": "hey", "heyyy": "hey", "helo": "hello", "hlo": "hello",
    "u": "you", "r": "are", "ur": "your", "wat": "what", "wht": "what", "whats": "what is",
    "abot": "about", "abt": "about", "bokk": "book", "bk": "book", "descrip": "describe",
    "desribe": "describe", "summry": "summary", "sumry": "summary", "authar": "author",
    "auther": "author", "chepter": "chapter", "chpter": "chapter", "chp": "chapter",
    "pagess": "pages", "pgs": "pages", "hlp": "help", "pls": "please", "plz": "please",
    "frnds": "friends", "frnd": "friend", "clg": "college", "fealing": "feeling",
    "perpose": "propose", "propos": "propose", "thx": "thanks", "thanx": "thanks", "ty": "thanks",
    "nite": "night", "gn": "good night", "gm": "good morning", "idk": "i don't know",
    "wdym": "what do you mean", "dont": "don't", "no": "no", "im": "i'm", "okk": "ok",
    "byee": "bye", "byeee": "bye", "byyyy": "bye", "byyy": "bye",
    "wanna": "want to", "gonna": "going to", "lets": "let's", "btw": "by the way",
}

_STANDALONE_BY_RE = re.compile(r"^\s*by+\s*[.!?]*\s*$", re.I)
_INFORMAL_WORD_RE = re.compile(r"\b[a-zA-Z]+\b")

_DOC_METADATA_RE = re.compile(
    r"(?i)(?:how\s+many\s+(?:pages?|chapters?|chunks?)\b|"
    r"(?:total|number\s+of)\s+(?:pages?|chapters?|chunks?)\b|"
    r"^\s*pages?\s*\??\s*$|"
    r"what\s+is\s+the\s+(?:file\s*name|page\s+count|chapter\s+count))"
)
_GREETING_ONLY_RE = re.compile(
    r"^\s*(?:hi+|hello+|hey+|hlo|yo|namaste|namaskar|hola|good\s+(?:morning|afternoon|evening)|"
    r"how\s+are\s+you|how\s+r\s+u|sup|howdy|kya\s+haal(?:\s+hai)?|kaise\s+ho|kese\s+ho|kaisa\s+hai|kesa\s+hai)\s*[.!?]*\s*$",
    re.I,
)
_CLOSURE_ROUTE_RE = re.compile(
    r"(?i)\b(?:good\s*night|good\s*nite|gn|bye+|byee+|byyyy+|goodbye|ttyl|gotta\s+go|going\s+to\s+sleep|"
    r"need\s+to\s+sleep|take\s+care|so\s+raha|sone\s+ja\s+raha|kal\s+milte|talk\s+later|"
    r"that'?s\s+enough\s+for\s+today)\b"
)
_ACK_ONLY_RE = re.compile(r"^\s*(?:thanks?|thx|thanx|ty|ok(?:ay|k)?|hmm+|ohh?|yeah|yep|nope|cool|got\s+it)\s*[.!?]*\s*$", re.I)
_SHORT_FOLLOWUP_RE = re.compile(
    r"^\s*(?:why|how|really|then|and|explain\s+more|tell\s+me\s+more|shorter|brief|more\s+detail|which\s+one|what\s+about\s+(?:him|her|it|that))\s*[.!?]*\s*$",
    re.I,
)
_PUNCT_ONLY_RE = re.compile(r"^\s*[?!.]+\s*$")
_EXIT_BOOK_RE = re.compile(
    r"(?i)\b(?:forget\s+(?:about\s+)?the\s+(?:book|pdf|doc|document)|not\s+about\s+the\s+(?:book|pdf)|"
    r"leave\s+the\s+(?:book|pdf)|aside\s+from\s+the\s+(?:book|pdf)|switch\s+to\s+normal\s+chat|"
    r"let'?s\s+talk\s+about\s+something\s+else|change\s+(?:the\s+)?topic)\b"
)
_RETURN_BOOK_RE = re.compile(
    r"(?i)\b(?:return\s+to\s+the\s+(?:uploaded\s+)?(?:book|pdf|document)|back\s+to\s+the\s+(?:book|pdf|document)|"
    r"in\s+the\s+(?:uploaded\s+)?(?:book|pdf|document|doc)|from\s+the\s+(?:uploaded\s+)?(?:book|pdf|document)|"
    r"according\s+to\s+the\s+(?:book|pdf|document|text|author)|this\s+(?:book|pdf|document|story)|"
    r"uploaded\s+(?:book|pdf|document|file)|page\s+\d+|chapter\s+\d+|first\s+page|last\s+page|"
    r"described\s+in\s+the\s+(?:book|pdf|document)|preferred\s+and\s+rejected)\b"
)
_DOC_ANALYSIS_RE = re.compile(
    r"(?i)\b(?:compare|analyz|analys|explain\s+the\s+difference|techniques?\s+described|"
    r"improve\s+this\s+paragraph|themes?\s+in\s+the|character\s+development|writing\s+style|"
    r"describe\s+this\s+book|summarize\s+(?:the|this)\s+(?:book|pdf|chapter|document|page)|"
    r"summary\s+of\s+this\s+book)\b"
)
_DOC_QUESTION_RE = re.compile(
    r"(?i)\b(?:who\s+wrote|who\s+is\s+the\s+author|author\s+of|what\s+is\s+the\s+title|first\s+page|page\s+\d+|"
    r"chapter\s+\d+|what\s+happens?\s+in|what\s+is\s+this\s+story\s+about|narrator\s+of|opening\s+scene|uploaded\s+doc)\b"
)
_DOC_FOLLOWUP_RE = re.compile(
    r"(?i)\b(?:what\s+does\s+(?:it|the\s+text|that\s+section|this\s+chapter)\s+say|"
    r"does\s+it\s+mention|where\s+does\s+it\s+say|cite\s+the\s+page|which\s+page|"
    r"more\s+about\s+(?:that|this)\s+(?:page|chapter|section|scene|passage))\b"
)
_PERSONAL_MEM_ROUTE_RE = re.compile(
    r"(?i)\b(?:what\s+do\s+you\s+(?:remember|know)\s+about\s+me|what\s+have\s+i\s+(?:explicitly\s+)?told\s+you|"
    r"tell\s+me\s+what\s+you\s+(?:know|remember)\s+about\s+me|"
    r"tell\s+me\s+my\s+(?:name|college|startup|favorite|birthday|city|food)|"
    r"what\s+is\s+my\s+(?:name|college|startup|favorite|language|city)|"
    r"forget\s+my\s+|do\s+you\s+remember\s+what\s+i\s+told)\b"
)
_WRITING_ROUTE_RE = re.compile(
    r"(?i)\b(?:write\s+(?:a|my)\s+(?:book|novel|story|memoir|chapter|essay)|"
    r"become\s+a\s+writer|want\s+to\s+write|personal\s+book|book\s+about\s+my|"
    r"help\s+me\s+write|apni\s+book|meri\s+book|kahani\s+likh)\b"
)
_LISTEN_ROUTE_RE = re.compile(
    r"(?i)\b(?:don'?t\s+(?:need|want)\s+(?:a\s+)?(?:solution|advice)|just\s+(?:want\s+to\s+)?(?:listen|talk|vent)|"
    r"no\s+advice|bas\s+sun|advice\s+mat)\b"
)
_EMOTION_ROUTE_RE = re.compile(
    r"(?i)\b(?:difficult\s+day|hard\s+day|exhausting|exhausted|mann\s+nahi|mood\s+(?:off|kharab)|"
    r"feeling\s+(?:low|down|bad|empty|alone|lost|overwhelmed|sad|stressed|anxious)|"
    r"feel\s+(?:empty|alone|lost|overwhelmed|sad|down|stressed|anxious|burnt\s*out|low|bad)|"
    r"passed\s+away|guzar\s+gay\w*|nahi\s+rah\w*|failed\s+(?:my|again)|rejected|heartbroken|"
    r"don'?t\s+know\s+what\s+to\s+do|bura\s+lag\s+raha|kuch\s+(?:bhi\s+)?karne\s+ka\s+mann|i\s+wish\s+someone\s+understood)\b"
)
_CASUAL_PERSONAL_RE = re.compile(
    r"(?i)\b(?:came\s+(?:back\s+)?from|finished\s+my\s+classes|made\s+(?:myself\s+)?(?:some\s+)?coffee|"
    r"made\s+(?:some\s+)?tea|having\s+chai|college\s+friends|make\s+friends|propose\s+a|ask\s+someone\s+out|"
    r"my\s+day|my\s+weekend|i\s+like\s+coffee|i\s+prefer\s+casual|kese\s+ho|kaise\s+ho|kya\s+chal\s+raha)\b"
)
_CONT_ROUTE_RE = re.compile(
    r"^\s*(?:please\s+)?(?:continue(?:\s+karo)?|go\s+on|keep\s+going|aage(?:\s+(?:batao|bolo))?|aur(?:\s+(?:batao|bolo))?|resume|finish\s+it)(?:\s+in\s+(?:english|hindi|hinglish))?\s*[.!?]*\s*$",
    re.I,
)


def normalize_informal_english(text: str) -> tuple[str, bool]:
    """Context-aware normalization for routing & intent ONLY (original user text preserved).

    Handles standalone 'by'/'byyyy' -> 'bye' WITHOUT breaking 'Who is this book by?'.
    Collapses elongated letters gently ('heyyy' -> 'hey', 'byyyy' -> 'bye').
    """
    raw = (text or "").strip()
    if not raw:
        return "", False
    if _STANDALONE_BY_RE.match(raw):
        return "bye", True

    changed = False

    def _repl(match: re.Match[str]) -> str:
        nonlocal changed
        tok = match.group(0)
        low = tok.lower()
        if low in _INFORMAL_WORD_MAP:
            mapped = _INFORMAL_WORD_MAP[low]
            if mapped != low:
                changed = True
            return mapped
        # Collapse 3+ repeated trailing letters conservatively (e.g. 'heyyyy' -> 'hey')
        collapsed = re.sub(r"([a-z])\1{2,}$", r"\1", low)
        if collapsed != low and collapsed in _INFORMAL_WORD_MAP:
            changed = True
            return _INFORMAL_WORD_MAP[collapsed]
        if collapsed in ("hi", "hey", "bye", "ok", "oh", "hmm", "yeah", "no", "yo") and collapsed != low:
            changed = True
            return collapsed
        return tok

    norm = _INFORMAL_WORD_RE.sub(_repl, raw)
    # Fix "i dont no" -> "i don't know" only in that specific phrase
    norm2 = re.sub(r"(?i)\bdon'?t\s+no\b", "don't know", norm)
    if norm2 != norm:
        changed = True
        norm = norm2
    return norm, changed


def route_message(
    user_msg: str,
    *,
    has_pdf: bool = False,
    strict: bool = False,
    history: list[dict[str, str]] | None = None,
    continuation_active: bool = False,
) -> dict[str, object]:
    """Route a message to chat_general vs ask_book vs document_metadata (zero extra LLM call)."""
    raw = (user_msg or "").strip()
    if not raw:
        return {"intent": "casual_chat", "route": "chat_general", "use_retrieval": False, "writing_coach": False, "normalized": "", "norm_applied": False}

    txt, norm_applied = normalize_informal_english(raw)

    def _ret(intent: str, route: str, use_ret: bool, wc: bool = False) -> dict[str, object]:
        return {
            "intent": intent,
            "route": route,
            "use_retrieval": use_ret,
            "writing_coach": wc,
            "normalized": txt,
            "norm_applied": norm_applied,
        }

    # 1. Punctuation-only ambiguous input -> concise clarification without retrieval
    if _PUNCT_ONLY_RE.match(txt):
        return _ret("ambiguous_clarification", "chat_general", False)

    # 2. Explicit continuation command
    if _CONT_ROUTE_RE.match(txt):
        route = "ask_book" if (has_pdf and continuation_active) else "chat_general"
        return _ret("continuation", route, False)

    # 3. Explicit topic exit away from the PDF
    if _EXIT_BOOK_RE.search(txt):
        return _ret("casual_chat", "chat_general", False)

    # 4. Closure / greeting / simple acknowledgement
    if _CLOSURE_ROUTE_RE.search(txt):
        return _ret("conversation_closure", "chat_general", False)
    if _GREETING_ONLY_RE.match(txt):
        return _ret("greeting", "chat_general", False)
    if _ACK_ONLY_RE.match(txt):
        return _ret("casual_chat", "chat_general", False)

    # 5. Personal memory recall always routes to session memory
    if _PERSONAL_MEM_ROUTE_RE.search(txt):
        return _ret("personal_memory", "chat_general", False)

    # 6. Deterministic PDF metadata lookup (page count, chapter count, filename, chunks)
    if has_pdf and _DOC_METADATA_RE.search(txt):
        return _ret("document_metadata", "document_metadata", False)

    # 7. Short context-dependent follow-ups ('why?', 'explain more', 'shorter')
    if _SHORT_FOLLOWUP_RE.match(txt):
        last_asst = next((m for m in reversed((history or [])[-4:]) if m.get("role") == "assistant"), None)
        if has_pdf and last_asst and last_asst.get("sources"):
            return _ret("document_followup", "ask_book", True)
        return _ret("casual_chat", "chat_general", False)

    # 8. Strict Q&A mode preserves full document retrieval for remaining questions
    if has_pdf and strict:
        return _ret("document_question", "ask_book", True)

    # 9. Explicit document references when a PDF is uploaded
    if has_pdf:
        explicit_doc = bool(_RETURN_BOOK_RE.search(txt))
        is_doc_analysis = bool(_DOC_ANALYSIS_RE.search(txt))
        is_doc_q = bool(_DOC_QUESTION_RE.search(txt))
        is_doc_fu = bool(_DOC_FOLLOWUP_RE.search(txt))

        if explicit_doc and is_doc_analysis:
            return _ret("document_analysis", "ask_book", True)
        if is_doc_analysis:
            return _ret("document_analysis", "ask_book", True)
        if explicit_doc or is_doc_q:
            return _ret("document_question", "ask_book", True)
        if is_doc_fu:
            return _ret("document_followup", "ask_book", True)

        if history and not _LISTEN_ROUTE_RE.search(txt) and not _EMOTION_ROUTE_RE.search(txt) and not _CASUAL_PERSONAL_RE.search(txt) and not _WRITING_ROUTE_RE.search(txt):
            last_asst = next((m for m in reversed(history[-4:]) if m.get("role") == "assistant"), None)
            if last_asst and last_asst.get("sources") and re.search(r"(?i)\b(?:it|that|this|he|she|they|more|why|explain|elaborate|example)\b", txt):
                return _ret("document_followup", "ask_book", True)

    # 10. Non-document human conversation routes
    if _LISTEN_ROUTE_RE.search(txt):
        return _ret("active_listening", "chat_general", False)
    if _EMOTION_ROUTE_RE.search(txt):
        return _ret("emotional_sharing", "chat_general", False)
    if _WRITING_ROUTE_RE.search(txt):
        return _ret("writing_assistance", "chat_general", False, wc=True)
    if _CASUAL_PERSONAL_RE.search(txt):
        return _ret("casual_chat", "chat_general", False)

    if txt.endswith("?") and re.search(r"(?i)^(?:what|who|when|where|which|how|why|is|are|can|could|do|does|did)\b", txt):
        return _ret("general_question", "chat_general", False)
    return _ret("casual_chat", "chat_general", False)
