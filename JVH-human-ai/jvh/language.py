"""Lightweight language, script, register, and conservative typo understanding.

Important:
- Never destructively mutates the user's original message.
- Normalization is used ONLY for intent routing and optional retrieval query hints.
- Never alters code blocks, inline code, URLs, or quoted text.
"""

from __future__ import annotations

import re
import unicodedata

HINGLISH_MARKERS = {
    "yaar", "bhai", "nahi", "nhi", "kya", "hai", "hu", "hoon", "kar", "kr",
    "mujhe", "mhuje", "mera", "meri", "mere", "tera", "teri", "kal", "kl",
    "abhi", "bahut", "bht", "kaise", "kaisa", "kaisi", "bata", "btao", "iska",
    "iski", "uska", "uski", "ye", "yeh", "wo", "woh", "par", "lekin", "aur",
    "samajh", "smjh", "smjhao", "samjhao", "aaya", "aayi", "thoda", "thodi",
    "mtlb", "matlab", "pdhi", "padhi", "pdha", "padha", "padhai", "mene",
    "maine", "dunga", "dungi", "karu", "karen", "karna", "suno", "mat", "mat",
    "accha", "acha", "theek", "thik", "chalo", "chal", "koi", "baat", "aaj",
    "din", "bhar", "raha", "rahi", "rahe", "ho", "hota", "hoti", "kuch",
    "sab", "phir", "fir", "mein", "me", "se", "ko", "ke", "ki", "ka", "ne",
    "hi",  # only counted alongside other markers
}

# Unambiguous single-token markers that strongly indicate Hinglish even in short sentences
STRONG_HINGLISH_MARKERS = {
    "yaar", "bhai", "nahi", "nhi", "mujhe", "mhuje", "smjh", "smjhao",
    "mtlb", "matlab", "pdhi", "pdha", "batao", "btao", "karu", "kya",
    "kaisa", "kaise", "samajh", "dunga", "bahut", "padhai", "suno",
}

# Conservative spelling/abbreviation map for routing & query normalization ONLY.
# Context-dependent words like "by" are intentionally excluded here and handled by the router.
TYPO_MAP: dict[str, str] = {
    "helo": "hello",
    "heloo": "hello",
    "helllo": "hello",
    "hllo": "hello",
    "hii": "hi",
    "hiii": "hi",
    "heyy": "hey",
    "hw": "how",
    "yu": "you",
    "u": "you",
    "ur": "your",
    "r": "are",
    "wht": "what",
    "wat": "what",
    "thnk": "think",
    "thx": "thanks",
    "tnx": "thanks",
    "ty": "thank you",
    "pls": "please",
    "plz": "please",
    "explane": "explain",
    "expln": "explain",
    "lernng": "learning",
    "lrn": "learn",
    "smjh": "samajh",
    "smjhao": "samjhao",
    "mhuje": "mujhe",
    "nhi": "nahi",
    "mtlb": "matlab",
    "pdhi": "padhi",
    "pdha": "padha",
    "btao": "batao",
    "gdnite": "good night",
    "gn": "good night",
    "cya": "see you",
    "ttyl": "talk to you later",
    "byee": "bye",
    "byeee": "bye",
    "bbye": "bye",
}


def normalize_unicode(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "")
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text).strip()


def detect_script(text: str) -> str:
    dev = sum(1 for ch in text if "\u0900" <= ch <= "\u097f")
    lat = sum(1 for ch in text if "a" <= ch.lower() <= "z")
    if dev >= 3 and lat <= dev * 2:
        return "devanagari"
    if dev >= 3 and lat > dev * 2:
        return "mixed"
    return "latin"


def is_devanagari(text: str) -> bool:
    return detect_script(text) == "devanagari"


def is_hinglish(text: str) -> bool:
    if is_devanagari(text):
        return False
    low_words = set(re.findall(r"[a-z]+", text.lower()))
    if not low_words:
        return False
    if len(low_words & HINGLISH_MARKERS) >= 2 and (low_words & STRONG_HINGLISH_MARKERS):
        return True
    if len(low_words & STRONG_HINGLISH_MARKERS) >= 2:
        return True
    return len(low_words & (HINGLISH_MARKERS - {"hi", "me", "ho", "ne", "se"})) >= 3


def detect_language(text: str) -> str:
    if is_devanagari(text):
        return "hindi"
    if is_hinglish(text):
        return "hinglish"
    return "english"


def detect_register(text: str) -> str:
    low = text.lower()
    if re.search(r"\b(sir|ma'am|madam|professor|manager|client|dear)\b", low):
        return "respectful_formal"
    if re.search(r"\b(yaar|bhai|bro|dude|dude|bestie|boss)\b", low):
        return "casual_friend"
    return "neutral"


def normalize_for_routing(text: str) -> str:
    """Return a lightly normalized lowercase view for routing/matching ONLY.

    Leaves URLs, fenced code blocks, and inline code untouched.
    """
    cleaned = normalize_unicode(text)
    if "```" in cleaned:
        cleaned = re.sub(r"```.*?```", " ", cleaned, flags=re.S)
    cleaned = re.sub(r"`[^`]*`", " ", cleaned)
    cleaned = re.sub(r"https?://\S+", " ", cleaned)

    tokens = re.findall(r"[a-zA-Z0-9\u0900-\u097f']+", cleaned.lower())
    mapped = [TYPO_MAP.get(t, t) for t in tokens]
    return " ".join(mapped)


def build_language_directive(user_text: str, explicit_lang: str | None = None) -> str:
    """Return a short recency-positioned language instruction for Qwen3."""
    target = explicit_lang or detect_language(user_text)
    if target == "hindi":
        return "\n(Reply ONLY in natural Hindi using Devanagari script. Keep citations like [Page X] in brackets.)"
    if target == "hinglish":
        reg = detect_register(user_text)
        tone_note = "respectful and polite" if reg == "respectful_formal" else "warm and natural"
        return (
            f"\n(Reply naturally in conversational Hinglish using Roman script — {tone_note}, "
            "matching the user's energy. Do NOT echo or repeat the user's sentence.)"
        )
    return ""


def detect_explicit_language_request(text: str) -> str | None:
    low = normalize_for_routing(text)
    if re.search(r"\b(?:in|to)\s+(?:\w+\s+)?hinglish\b|\bhinglish\s+me\b", low):
        return "hinglish"
    if re.search(r"\b(?:in|to)\s+(?:\w+\s+)?hindi\b|\bhindi\s+me\b", low):
        return "hindi"
    if re.search(r"\b(?:in|to)\s+(?:\w+\s+)?english\b|\benglish\s+me\b", low):
        return "english"
    return None
