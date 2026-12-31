"""Lightweight language, script, register, and conservative typo understanding.

Implements Phase 10:
- Typed LanguageContext contract separating script, language, register, and explicit requests.
- Robust Roman Hindi / Hinglish detection with disambiguated markers, morphology, and phrase cues.
- Quoted-instruction-safe explicit language request detection.
- Contextual language continuity across terse follow-ups without inferring permanent user traits.
- Non-destructive routing normalization and retrieval-only Hinglish query normalization.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
import re
import unicodedata


class LanguageCategory(str, Enum):
    ENGLISH = "ENGLISH"
    HINDI_DEVANAGARI = "HINDI_DEVANAGARI"
    HINDI_ROMAN = "HINDI_ROMAN"
    HINGLISH = "HINGLISH"
    MIXED_OTHER = "MIXED_OTHER"
    UNKNOWN = "UNKNOWN"


class ScriptType(str, Enum):
    LATIN = "latin"
    DEVANAGARI = "devanagari"
    MIXED = "mixed"
    OTHER = "other"
    UNKNOWN = "unknown"


class RegisterType(str, Enum):
    RESPECTFUL_FORMAL = "respectful_formal"
    CASUAL_FRIEND = "casual_friend"
    NEUTRAL = "neutral"


@dataclass(frozen=True)
class LanguageContext:
    """Typed, PII-free language context for routing, prompting, and validation."""

    detected_language: LanguageCategory
    canonical_language: str  # "english" | "hindi" | "hinglish"
    script: ScriptType
    code_mixing_detected: bool
    code_mixing_ratio: float
    explicit_requested_language: str | None
    previous_conversational_language: str | None
    current_task_language: str | None
    response_language: str  # Resolved target: "english" | "hindi" | "hinglish"
    register: RegisterType
    confidence: float
    normalization_eligible: bool
    is_short_followup: bool
    resolution_source: str

    def to_dict(self) -> dict:
        d = asdict(self)
        d["detected_language"] = self.detected_language.value
        d["script"] = self.script.value
        d["register"] = self.register.value
        return d


# Unambiguous Roman Hindi / Hinglish tokens (not standard English words)
UNAMBIGUOUS_HINGLISH_MARKERS = frozenset({
    "yaar", "bhai", "nahi", "nhi", "nai", "kya", "hai", "hain", "hu", "hun", "hoon",
    "kar", "kr", "karu", "karoon", "karo", "kro", "karna", "krna", "karne", "krne",
    "karke", "krke", "karta", "karti", "karte", "krte", "karenge", "karunga", "karungi",
    "mujhe", "mhuje", "muje", "tujhe", "mera", "meri", "mere", "tera", "teri", "tere",
    "tum", "aap", "apna", "apni", "apne", "hume", "humein", "hame", "hamein",
    "kal", "kl", "aaj", "abhi", "bahut", "bht", "thoda", "thodi", "zyada", "jyada",
    "kaise", "kaisa", "kaisi", "kese", "kyu", "kyun", "kyo", "kyuki", "kyunki",
    "kab", "kahan", "kaun", "konsa", "kaunsa", "kitna", "kitni", "kitne",
    "bata", "batao", "btao", "btado", "bta", "samajh", "smjh", "smajh", "samjhna",
    "samjhao", "smjhao", "samjha", "iska", "iski", "iske", "uska", "uski", "uske",
    "yeh", "woh", "lekin", "aur", "aaya", "aayi", "aaye", "gaya", "gayi", "gaye",
    "mtlb", "matlab", "pdhi", "padhi", "pdha", "padha", "padhai", "pdhai",
    "mene", "maine", "dunga", "dungi", "dena", "lena", "lelo", "dedo",
    "suno", "sunna", "accha", "acha", "achha", "theek", "thik", "chalo", "chal",
    "koi", "baat", "din", "bhar", "raha", "rha", "rahi", "rhi", "rahe", "rhe",
    "hota", "hoti", "hote", "hua", "hui", "hue", "hoga", "hogi", "honge",
    "tha", "thi", "kuch", "sab", "phir", "fir", "mein", "bhi", "toh",
    "rehne", "chhod", "chodo", "chhodo", "ruk", "ruko", "jao", "aao", "dekho",
    "dekh", "dekhenge", "dekhte", "bolo", "bol", "kitaab", "kitab", "kahani",
    "baare", "bare", "shuru", "khatam", "kaam", "waqt", "samay", "dost", "dimaag",
    "kharab", "bilkul", "zaroor", "sirf", "pehle", "baad", "waise", "aise", "jaise",
    "wala", "wali", "wale", "milti", "milta", "milte", "lagta", "lagti", "lagte",
    "chahiye", "sakta", "sakti", "sakte", "paas", "yahan", "wahan", "sabse",
    "agar", "magar", "tabhi", "ab", "se", "ko", "ke", "ki", "ka", "ne",
    "thak", "gya", "gyi", "gye", "pata", "pta", "haan", "han", "ji",
})

# Tokens that are valid in BOTH English and Roman Hindi (require corroboration!)
AMBIGUOUS_ROMAN_TOKENS = frozenset({
    "hi", "me", "ho", "no", "do", "so", "to", "in", "on", "is", "he", "we",
    "by", "or", "an", "at", "as", "be", "if", "it", "my", "of", "up", "us",
    "sun", "bas", "de", "lo", "na", "pe", "ye", "wo", "h", "n", "m", "k",
    "main", "mat", "log", "man", "dil", "kam", "ek", "seen", "the", "par", "hum",
})

# High-signal Hinglish multi-word phrases (for short 2-3 word turns)
_HINGLISH_PHRASE_RE = re.compile(
    r"\b(?:"
    r"bas\s+sun(?:\s+lo)?|rehne\s+de|chhod\s+ye|chhodo\s+ye|ruk\s+ja(?:o)?|"
    r"ho\s+gaya|ho\s+gayi|ho\s+gye|kar\s+raha|kar\s+rahi|kar\s+rha|kr\s+rha|"
    r"btao\s+na|batao\s+na|kya\s+haal|theek\s+hai|thik\s+hai|accha\s+theek|"
    r"ke\s+baare\s+me(?:in)?|kya\s+bataya|kaise\s+explain|samajh\s+(?:nahi|nhi)|"
    r"smjh\s+(?:nhi|nahi)|kyu\s+krna|kyu\s+karna|kyun\s+karna"
    r")\b",
    re.I,
)

# Morphological cues for informal Roman Hindi verbs/contractions
_HINGLISH_MORPH_RE = re.compile(
    r"\b(?:kr(?:na|ne|te|ta|ti|de|do|diya|raha|rha)|smjh(?:a|ao|na)?|"
    r"bt(?:ao|ado|ana)|pdh(?:a|i|na|ai)|mhuje|mujh(?:e|ko)|"
    r"[a-z]+(?:unga|ungi|enge|ega|egi|aaunga|aungi))\b",
    re.I,
)

# Conservative spelling/abbreviation map for routing & query normalization ONLY.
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
    "smajh": "samajh",
    "smjhao": "samjhao",
    "mhuje": "mujhe",
    "muje": "mujhe",
    "nhi": "nahi",
    "nai": "nahi",
    "krna": "karna",
    "krne": "karne",
    "krte": "karte",
    "krde": "karde",
    "kr": "kar",
    "mtlb": "matlab",
    "pdhi": "padhi",
    "pdha": "padha",
    "btao": "batao",
    "btado": "batado",
    "bta": "bata",
    "kyu": "kyun",
    "kyo": "kyun",
    "achha": "accha",
    "acha": "accha",
    "thik": "theek",
    "kese": "kaise",
    "bht": "bahut",
    "kl": "kal",
    "rha": "raha",
    "rhi": "rahi",
    "rhe": "rahe",
    "gya": "gaya",
    "gyi": "gayi",
    "gdnite": "good night",
    "gn": "good night",
    "cya": "see you",
    "ttyl": "talk to you later",
    "byee": "bye",
    "byeee": "bye",
    "bbye": "bye",
}

# Retrieval-only gentle normalization map (preserves technical terms, entities, numbers)
_RETRIEVAL_NORM_MAP: dict[str, str] = {
    "kya": "what", "kaise": "how", "kese": "how", "kab": "when", "kaun": "who",
    "kahan": "where", "kitna": "how much", "kitni": "how many", "kyun": "why",
    "kyu": "why", "kyo": "why", "nahi": "not", "nhi": "not", "nai": "not",
    "smjh": "understand", "samajh": "understand", "samjhao": "explain",
    "smjhao": "explain", "samjha": "explain", "batao": "tell", "btao": "tell",
    "btado": "tell", "bta": "tell", "bataya": "explained", "matlab": "meaning",
    "mtlb": "meaning", "baare": "about", "bare": "about", "ye": "this",
    "yeh": "this", "es": "this", "wo": "that", "woh": "that", "me": "in",
    "mein": "in", "ka": "of", "ki": "of", "ke": "of", "ko": "to", "se": "from",
    "hai": "is", "h": "is", "hain": "are", "tha": "was", "thi": "was",
    "aur": "and", "yaar": "", "bhai": "", "raha": "", "rha": "", "rahi": "",
    "kiya": "did", "karna": "do", "krna": "do", "kitaab": "book", "kitab": "book",
    "kahani": "story",
}

_SHORT_FOLLOWUP_RE = re.compile(
    r"^(?:ok|okay|yes|no|yeah|yep|nope|haan|han|nahi|nhi|theek hai|thik hai|"
    r"accha|acha|achha|continue|go on|go ahead|tell me more|more|next|"
    r"why|how|what|and|then|phir|aur|aage|wahi|wahi wala|dusra|nahi dusra|"
    r"same|both|first|second|1|2|3|a|b|c)[.!?]*$",
    re.I,
)


def normalize_unicode(text: str) -> str:
    """Normalize Unicode to NFC and strip control characters (non-destructive to content)."""
    text = unicodedata.normalize("NFC", text or "")
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text).strip()


def _strip_code_urls_and_quotes(text: str, *, strip_quotes: bool = False) -> str:
    cleaned = normalize_unicode(text)
    if "```" in cleaned:
        cleaned = re.sub(r"```.*?```", " ", cleaned, flags=re.S)
    cleaned = re.sub(r"`[^`]*`", " ", cleaned)
    cleaned = re.sub(r"https?://\S+", " ", cleaned)
    if strip_quotes:
        cleaned = re.sub(r'"[^"]*"', " ", cleaned)
        cleaned = re.sub(r"'[^']*'", " ", cleaned)
        cleaned = re.sub(r"“[^”]*”", " ", cleaned)
    return cleaned


def detect_script(text: str) -> str:
    """Return script string ('devanagari', 'mixed', 'latin', 'other', 'unknown')."""
    if not text or not text.strip():
        return "unknown"
    dev = sum(1 for ch in text if "\u0900" <= ch <= "\u097f")
    lat = sum(1 for ch in text if "a" <= ch.lower() <= "z")
    other = sum(1 for ch in text if ch.isalpha() and not ("\u0900" <= ch <= "\u097f") and not ("a" <= ch.lower() <= "z"))
    if dev >= 3 and lat <= dev * 2:
        return "devanagari"
    if dev >= 3 and lat > dev * 2:
        return "mixed"
    if lat >= 1:
        return "latin"
    if other >= 1:
        return "other"
    return "unknown"


def is_devanagari(text: str) -> bool:
    return detect_script(text) == "devanagari"


def _analyze_roman_hinglish(text: str) -> tuple[bool, float, bool]:
    """Return (is_hinglish, code_mixing_ratio, is_pure_roman_hindi)."""
    cleaned = _strip_code_urls_and_quotes(text, strip_quotes=False)
    words = re.findall(r"[a-z]+", cleaned.lower())
    if not words:
        return False, 0.0, False

    unamb_hits = [w for w in words if w in UNAMBIGUOUS_HINGLISH_MARKERS]
    amb_hits = [w for w in words if w in AMBIGUOUS_ROMAN_TOKENS]
    phrase_hit = bool(_HINGLISH_PHRASE_RE.search(cleaned))
    morph_hits = len(_HINGLISH_MORPH_RE.findall(cleaned))

    unamb_count = len(unamb_hits)
    total = len(words)
    ratio = round((unamb_count + (len(amb_hits) if unamb_count >= 1 else 0)) / max(1, total), 3)

    is_hng = False
    if phrase_hit:
        is_hng = True
    elif unamb_count >= 2:
        is_hng = True
    elif unamb_count >= 1 and (len(amb_hits) >= 1 or morph_hits >= 1 or total <= 4):
        is_hng = True
    elif morph_hits >= 2:
        is_hng = True

    pure_roman_hindi = is_hng and ratio >= 0.75 and unamb_count >= 2
    return is_hng, ratio, pure_roman_hindi


def is_hinglish(text: str) -> bool:
    if is_devanagari(text):
        return False
    is_hng, _, _ = _analyze_roman_hinglish(text)
    return is_hng


def detect_language(text: str) -> str:
    """Backward-compatible canonical language detector ('hindi', 'hinglish', 'english')."""
    if is_devanagari(text):
        return "hindi"
    if detect_script(text) == "mixed":
        # Mixed Devanagari + Latin (e.g. "Python में decorator...")
        return "hindi"
    if is_hinglish(text):
        return "hinglish"
    return "english"


def detect_register(text: str) -> str:
    low = (text or "").lower()
    if re.search(r"\b(sir|ma'am|madam|professor|manager|client|dear|aap)\b", low) or any(
        w in (text or "") for w in ("आप", "कृपया", "महोदय", "धन्यवाद")
    ):
        return "respectful_formal"
    if re.search(r"\b(yaar|bhai|bro|dude|bestie|boss|tu|tera)\b", low):
        return "casual_friend"
    return "neutral"


def normalize_for_routing(text: str) -> str:
    """Return a lightly normalized lowercase view for routing/matching ONLY.

    Leaves URLs, fenced code blocks, and inline code untouched.
    """
    cleaned = _strip_code_urls_and_quotes(text, strip_quotes=False)
    tokens = re.findall(r"[a-zA-Z0-9\u0900-\u097f']+", cleaned.lower())
    mapped = [TYPO_MAP.get(t, t) for t in tokens]
    return " ".join(mapped)


def normalize_query_for_retrieval(query: str) -> str:
    """Create an auxiliary English-friendly query copy for Hinglish/Roman-Hindi retrieval.

    Never mutates the user's original prompt. Preserves exact proper nouns,
    technical terms, numbers, ports, code, and URLs verbatim.
    """
    if detect_language(query) != "hinglish":
        return query
    out: list[str] = []
    for tok in query.split():
        # Preserve URLs, code-like tokens, numbers, and capitalized proper nouns/acronyms
        if (
            tok.startswith(("http://", "https://", "`"))
            or any(c.isdigit() for c in tok)
            or "_" in tok
            or (len(tok) > 1 and tok[0].isupper() and tok not in {"Is", "Kya", "Kaise", "Author", "Chapter"})
        ):
            out.append(tok)
            continue
        low = re.sub(r"[^a-z0-9]", "", tok.lower())
        if low in _RETRIEVAL_NORM_MAP:
            mapped = _RETRIEVAL_NORM_MAP[low]
            if mapped:
                out.append(mapped)
        else:
            out.append(tok)
    cleaned = " ".join(out).strip()
    return cleaned or query


def detect_explicit_language_request(text: str) -> str | None:
    """Detect explicit response-language instructions while ignoring quoted text."""
    unquoted = _strip_code_urls_and_quotes(text, strip_quotes=True)
    if "हिंदी में" in unquoted or "हिन्दी में" in unquoted:
        return "hindi"
    low = normalize_for_routing(unquoted)
    # e.g., "in Hindi", "to English", "reply in Hinglish", "Hinglish mein batao", "Hindi me"
    m = re.search(
        r"\b(?:in|to|into)\s+(?:\w+\s+)?(hinglish|hindi|english)\b|"
        r"\b(hinglish|hindi|english)\s+(?:me|mein|m)\b",
        low,
    )
    if m:
        return (m.group(1) or m.group(2)).lower()
    return None


def analyze_language_context(
    text: str,
    *,
    previous_language: str | None = None,
    task_language: str | None = None,
    saved_preference: str | None = None,
) -> LanguageContext:
    """Build a structured LanguageContext with deterministic priority resolution.

    Priority for response_language:
    1. Explicit current-turn language instruction (outside quotes).
    2. Current task language requirement (if set).
    3. Unambiguous current-turn detected language (or conversation continuity for short follow-ups).
    4. Relevant previous conversational language.
    5. Authorized saved preference.
    6. Safe default ("english").
    """
    raw = normalize_unicode(text)
    scr_str = detect_script(raw)
    script_enum = ScriptType(scr_str) if scr_str in ScriptType._value2member_map_ else ScriptType.UNKNOWN

    explicit_lang = detect_explicit_language_request(raw)
    reg_str = detect_register(raw)
    reg_enum = RegisterType(reg_str)

    is_short = bool(_SHORT_FOLLOWUP_RE.match(raw.strip())) or (
        len(re.findall(r"[a-zA-Z\u0900-\u097f]+", raw)) <= 2 and not explicit_lang
    )

    # Detect current-turn language category independently of explicit request
    if script_enum == ScriptType.DEVANAGARI:
        det_cat = LanguageCategory.HINDI_DEVANAGARI
        canon = "hindi"
        code_mix = False
        mix_ratio = 0.0
        conf = 0.98
    elif script_enum == ScriptType.MIXED:
        det_cat = LanguageCategory.MIXED_OTHER
        canon = "hindi"
        code_mix = True
        mix_ratio = 0.5
        conf = 0.90
    elif script_enum == ScriptType.LATIN:
        is_hng, mix_ratio, pure_roman = _analyze_roman_hinglish(raw)
        if pure_roman:
            det_cat = LanguageCategory.HINDI_ROMAN
            canon = "hinglish"
            code_mix = False
            conf = 0.92
        elif is_hng:
            det_cat = LanguageCategory.HINGLISH
            canon = "hinglish"
            code_mix = True
            conf = 0.90
        else:
            det_cat = LanguageCategory.ENGLISH
            canon = "english"
            code_mix = False
            conf = 0.92 if len(raw.split()) >= 3 else 0.75
    elif script_enum == ScriptType.OTHER:
        det_cat = LanguageCategory.MIXED_OTHER
        canon = "english"
        code_mix = False
        mix_ratio = 0.0
        conf = 0.5
    else:
        det_cat = LanguageCategory.UNKNOWN
        canon = "english"
        code_mix = False
        mix_ratio = 0.0
        conf = 0.3

    # Priority resolution for response_language
    if explicit_lang:
        resp_lang = explicit_lang
        source = "explicit_request"
    elif task_language:
        resp_lang = task_language
        source = "task_requirement"
    elif is_short and det_cat in (LanguageCategory.ENGLISH, LanguageCategory.UNKNOWN) and previous_language in ("hindi", "hinglish", "english"):
        # Short terse reply ("Okay.", "Continue.", "Why?") inherits conversation language
        resp_lang = previous_language
        source = "conversation_continuity"
    elif det_cat in (LanguageCategory.HINDI_DEVANAGARI, LanguageCategory.HINDI_ROMAN, LanguageCategory.HINGLISH, LanguageCategory.MIXED_OTHER):
        resp_lang = canon
        source = "current_turn_detection"
    elif det_cat == LanguageCategory.ENGLISH and len(re.findall(r"[a-zA-Z]+", _strip_code_urls_and_quotes(raw))) >= 3:
        # User switched to English for a multi-word turn
        resp_lang = "english"
        source = "current_turn_detection"
    elif previous_language in ("hindi", "hinglish", "english"):
        resp_lang = previous_language
        source = "conversation_continuity"
    elif saved_preference in ("hindi", "hinglish", "english"):
        resp_lang = saved_preference
        source = "saved_preference"
    else:
        resp_lang = "english"
        source = "safe_default"

    norm_eligible = det_cat in (LanguageCategory.HINDI_ROMAN, LanguageCategory.HINGLISH) and not raw.startswith("```")

    return LanguageContext(
        detected_language=det_cat,
        canonical_language=canon,
        script=script_enum,
        code_mixing_detected=code_mix,
        code_mixing_ratio=mix_ratio,
        explicit_requested_language=explicit_lang,
        previous_conversational_language=previous_language,
        current_task_language=task_language,
        response_language=resp_lang,
        register=reg_enum,
        confidence=round(conf, 3),
        normalization_eligible=norm_eligible,
        is_short_followup=is_short,
        resolution_source=source,
    )


def build_language_directive(
    user_text: str,
    explicit_lang: str | None = None,
    *,
    language_ctx: LanguageContext | None = None,
    target_language: str | None = None,
) -> str:
    """Return a concise recency-positioned language instruction for Qwen3."""
    if language_ctx is not None:
        target = explicit_lang or target_language or language_ctx.response_language
        reg = language_ctx.register.value
    else:
        target = explicit_lang or target_language or detect_language(user_text)
        reg = detect_register(user_text)

    if target == "hindi":
        tone = "आप/सम्मानजनक" if reg == "respectful_formal" else "स्वाभाविक और स्पष्ट"
        return (
            f"\n(Reply ONLY in natural {tone} Hindi using Devanagari script. "
            "Keep technical terms, code, URLs, numbers, and [Page X] citations in their original English/digits — do NOT garble or transliterate technical terms. "
            "Do NOT repeat the user's question.)"
        )
    if target == "hinglish":
        tone_note = (
            "respectful and polite ('aap' tone, no slang)"
            if reg == "respectful_formal"
            else "warm, natural conversational Hinglish (no forced slang, no literal word-by-word translation)"
        )
        return (
            f"\n(Reply in {tone_note} using Roman/Latin letters ONLY — NO Devanagari script. "
            "Keep technical terms, code, URLs, numbers, and [Page X] citations as-is. "
            "Do NOT add English translations in parentheses and do NOT echo the user's sentence.)"
        )
    return ""
