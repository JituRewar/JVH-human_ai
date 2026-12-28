"""Lightweight multilingual & Hinglish helper for JVH Human AI.

Supports:
- English
- Hindi (Devanagari)
- Roman Hindi / Natural Hinglish (incl. informal spelling mistakes & tech terms)
- Register detection (neutral_polite / respectful_formal / casual_peer)
- Explicit user language preference override + continuity
- Retrieval-only gentle Hinglish query normalization (preserves technical terms)
- Cross-script repetition loop detection (catches Devanagari & Hinglish loops)
"""

from __future__ import annotations

import re

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")

_HINGLISH_MARKERS = {
    "yaar", "bhai", "nahi", "nhi", "kya", "hai", "hu", "hoon", "kar", "karu",
    "karoon", "mujhe", "mera", "meri", "mere", "tera", "teri", "tere", "tum",
    "aap", "kal", "kl", "aaj", "abhi", "bahut", "thoda", "zyada", "kaise",
    "kese", "seen", "bata", "batao", "btado", "iska", "es",
    "mein", "samjhao", "samjha", "smjh", "smajh", "wale", "safar", "ke",
    "baare", "bare", "aage", "rha", "raha", "rahi", "rahe", "acha", "accha",
    "bura", "lag", "lg", "thik", "theek", "sab", "koi", "kuch", "fir", "phir",
    "par", "lekin", "kyu", "kyuki", "kyunki", "kitna", "kitni", "kahan", "kab",
    "kaun", "konsa", "kaunsa", "pdha", "padha", "kr", "krde", "bhi", "toh",
    "ye", "yeh", "wo", "woh", "dost", "guzar", "gayi", "gaye", "gaya", "matlab",
    "kitaab", "kahani", "shuru", "khatam", "wala", "wali", "tha", "thi",
    "de", "dena", "karna", "hota", "hoti", "h", "ne", "se", "pe",
    "ko", "ka", "ki", "krte", "karte", "hue", "hua", "hui", "lapeti", "chhoda",
    "milti", "milta", "milte", "pasand", "peena", "saal", "din", "naam", "cheez",
    "kaam", "padhai",
}

_STRONG_HINGLISH = {
    "mujhe", "nhi", "nahi", "rha", "raha", "smjh", "kya", "karu", "kese",
    "kaise", "batao", "samjhao", "yaar", "bhai", "acha", "accha", "kyu",
    "kitna", "kitni", "kahan", "kaun", "konsa", "pdha", "guzar", "baare",
    "matlab", "kitaab", "kahani", "theek", "thik", "aage",
}

# Gentle normalization ONLY for retrieval queries (never alters original user prompt shown to user)
_RETRIEVAL_NORM = {
    "kya": "what", "kaise": "how", "kese": "how", "kab": "when", "kaun": "who",
    "kahan": "where", "kitna": "how much", "kitni": "how many", "nahi": "not",
    "nhi": "not", "smjh": "understand", "samjhao": "explain", "samjha": "explain",
    "batao": "tell", "btado": "tell", "bta": "tell", "matlab": "meaning",
    "es": "this", "ye": "this", "yeh": "this", "me": "in", "mein": "in",
    "ka": "of", "ki": "of", "ke": "of", "h": "is", "hai": "is",
    "rha": "", "raha": "", "tha": "", "thi": "", "aur": "and", "yaar": "", "bhai": "",
}

_EXPLICIT_LANG_RE = re.compile(
    r"\b(?:in|reply in|answer in|respond in|speak in|switch to)\s+(english|hindi|hinglish)\b|"
    r"\b(hinglish|hindi|english)\s+(?:mein|me|m)\b",
    re.I,
)


def devanagari_ratio(text: str) -> float:
    alpha = [c for c in text if c.isalpha()]
    if not alpha:
        return 0.0
    return sum(1 for c in alpha if "\u0900" <= c <= "\u097f") / len(alpha)


def detect_language(text: str) -> str:
    """Detect explicit preference first, then Devanagari Hindi, then Roman Hinglish, else English."""
    m = _EXPLICIT_LANG_RE.search(text)
    if m:
        return (m.group(1) or m.group(2)).lower()
    if "हिंदी में" in text or "हिन्दी में" in text:
        return "hindi"
    if len(_DEVANAGARI_RE.findall(text)) >= 3:
        return "hindi"
    words = re.findall(r"[a-z]+", text.lower())
    wset = set(words)
    # Require >=2 Hinglish markers, OR 1 strong marker in very short messages (<= 4 words)
    if len(wset & _HINGLISH_MARKERS) >= 2:
        return "hinglish"
    if len(words) <= 4 and (wset & _STRONG_HINGLISH):
        return "hinglish"
    return "english"


def detect_register(text: str) -> str:
    """Keep tone appropriate — never assume every casual user wants heavy slang."""
    low = text.lower()
    if any(w in low for w in ("sir", "ma'am", "mam", "professor", "manager", "client", "aap", "आप", "कृपया")):
        return "respectful_formal"
    if any(w in low for w in ("yaar", "bhai", "bro", "dude", "tu ", "tera ")):
        return "casual_peer"
    return "neutral_polite"


def normalize_query_for_retrieval(query: str) -> str:
    """Create an auxiliary English-friendly query copy for Hinglish retrieval.

    Preserves exact proper nouns, numbers, ports, and technical terms verbatim.
    """
    if detect_language(query) != "hinglish":
        return query
    out: list[str] = []
    for tok in query.split():
        low = re.sub(r"[^a-z0-9]", "", tok.lower())
        if low in _RETRIEVAL_NORM:
            mapped = _RETRIEVAL_NORM[low]
            if mapped:
                out.append(mapped)
        else:
            out.append(tok)
    cleaned = " ".join(out).strip()
    return cleaned or query


def build_language_directive(lang: str, register: str = "neutral_polite") -> str:
    if lang == "hindi":
        tone = "आप/सम्मानजनक" if register == "respectful_formal" else "स्वाभाविक और स्पष्ट"
        return (
            f"\n(Reply concisely in natural {tone} Hindi using Devanagari script. "
            "Keep exact numbers, ports, names, technical terms, and [Page X] citations unchanged. "
            "Do NOT repeat the user's question.)"
        )
    if lang == "hinglish":
        reg_note = (
            "respectful polite Hinglish ('aap' tone, no slang)"
            if register == "respectful_formal"
            else "natural, warm Roman Hinglish (no excessive slang)"
        )
        return (
            f"\n(Reply concisely in {reg_note} using Roman letters ONLY — NO Devanagari script. "
            "Keep English technical terms, numbers, and [Page X] citations as-is. Do NOT echo the user's sentence.\n"
            "Style example: User='mujhe smjh nhi aa rha ye bug kyu aa rha h' -> "
            "Assistant='Lagta hai variable value expect se alag aa rahi hai — ek baar input log karke dekh lo.')"
        )
    return ""


def has_repetition_loop(text: str, n: int = 4, max_repeats: int = 2) -> bool:
    """Catch both Latin/Hinglish and Devanagari repetition loops."""
    tokens = text.lower().split()
    if len(tokens) < n * 2:
        return False
    counts: dict[tuple[str, ...], int] = {}
    for i in range(len(tokens) - n + 1):
        gram = tuple(tokens[i : i + n])
        counts[gram] = counts.get(gram, 0) + 1
        if counts[gram] > max_repeats:
            return True
    return False


def script_matches_language(reply: str, expected_lang: str) -> bool:
    """Deterministic script check (naturalness STILL requires native human review!)."""
    dr = devanagari_ratio(reply)
    if expected_lang == "hindi":
        return dr >= 0.25
    if expected_lang == "hinglish":
        # Roman Hinglish should not switch completely to Devanagari
        return dr < 0.25 and len(reply.strip()) > 0
    return dr < 0.25
