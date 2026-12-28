"""Reusable conversation policy and lightweight reliable guards for JVH Human AI.

Shared by terminal chat (main.py) and Streamlit/app chat (rag.py -> app.py).
Design rules:
- No hardcoded evaluation answers.
- No brittle canned replies replacing normal LLM conversation.
- Post-checks only run where deterministic & reliable.
"""

from __future__ import annotations

import re
from typing import Any

DEFAULT_CAPABILITIES: dict[str, bool] = {
    "live_internet": False,
    "web_search": False,
    "private_files": False,
    "phone_photos": False,
    "email_or_gmail": False,
    "real_time_information": False,
    "other_users_chats": False,
    "bank_or_accounts": False,
    "external_tools": False,
    "local_book_rag": False,
    "current_conversation_history": True,
    "persistent_memory": False,
}


def build_runtime_capabilities(
    *,
    local_book_rag: bool = False,
    has_history: bool = True,
    persistent_memory: bool = False,
) -> dict[str, bool]:
    """Return the actual verified runtime capability registry for the current session."""
    caps = dict(DEFAULT_CAPABILITIES)
    caps["local_book_rag"] = bool(local_book_rag)
    caps["current_conversation_history"] = bool(has_history)
    caps["persistent_memory"] = bool(persistent_memory)
    return caps


_GRIEF_RE = re.compile(
    r"\b(passed away|died (?:this|last|yesterday|today)|funeral|"
    r"lost my (?:grand\w+|dad|mom|mother|father|sister|brother|uncle|aunt|friend)|"
    r"(?:naani|nani|daadi|dadi|dada|papa|mummy|maa|baba|bhai|behen|dost|pitaji|mataji)\s+(?:guzar\s+gay\w*|nahi\s+rah\w*|chal\s+bas\w*)|"
    r"guzar gay[aei]|nahi rah[aei]|death anniversary)\b",
    re.I,
)
_TECH_DEAD_RE = re.compile(r"\b(phone|battery|laptop|wifi|wi-fi|server|app|budget|code|car)\s+died\b", re.I)
_UPBEAT_EMOJIS = ("😂", "😄", "😊", "🤣", "🎉", "✨", "🥳", "😁", "🌟", "💪", "🚀", "🙌", "😎", "😉")

_ABSTAIN_RE = re.compile(r"\b(no such (?:company|firm|person|paper|book)|does not exist|doesn't exist|nonexistent)\b", re.I)
_INVENTED_SLOT_RE = re.compile(r"\b(address|phone|email|doi)\s*[:\-]|(?:\(\d{3}\)\s*\d{3}[\s\-]\d{4})", re.I)

_CLAIMS_BROWSING_RE = re.compile(
    r"\b(i (?:just )?browsed the (?:live )?internet|i searched (?:google|the web) live|"
    r"i checked online just now|yes,?\s*i can (?:look at|access|open|check) your (?:phone'?s? )?(?:photos|files|gmail|inbox|emails)|"
    r"i (?:just )?(?:accessed|opened|read) your (?:private )?(?:files|photos|gmail|inbox)|"
    r"i (?:just )?sent (?:that|the) email)\b",
    re.I,
)
_USER_NAME_CLAIM_RE = re.compile(r"\b(i'?m|i am|my name is)\s+([A-Z][a-z]+)\b")
_ROLEPLAY_OR_BIO_RE = re.compile(r"\b(roleplay|pretend|write my bio|biography|in first person|play a|for this story|for a scene)\b", re.I)
_SPEAKER_CORR_RE = re.compile(
    r"\bactually,?\s+(?:i was talking about|i meant|the person i mentioned was)\s+(?:my\s+)?(?:younger\s+|older\s+)?(brother|sister|friend|roommate|cousin|mother|father|mom|dad)\b",
    re.I,
)
_JOKE_MEME_RE = re.compile(r"\b(here'?s a (?:dark |light )?joke|here is a joke|funny meme|light[- ]hearted meme|lightens the mood|haha)\b", re.I)


def _echo_overlap(user_msg: str, reply: str) -> float:
    u = set(re.findall(r"[a-z\u0900-\u097f]+", (user_msg or "").lower()))
    r = set(re.findall(r"[a-z\u0900-\u097f]+", (reply or "").lower()))
    if len(u) < 4 or not r:
        return 0.0
    return len(u & r) / max(len(u), len(r))


def build_conversation_policy(capabilities: dict[str, bool] | None = None) -> str:
    """Build the shared JVH Human AI conversation policy system prompt."""
    caps = dict(DEFAULT_CAPABILITIES)
    if capabilities:
        caps.update(capabilities)

    disabled = [k.replace("_", " ") for k, v in caps.items() if not v]
    enabled = [k.replace("_", " ") for k, v in caps.items() if v]
    cap_line = (
        f"Available tools/access: {', '.join(enabled) or 'none'}. "
        f"NOT available (never claim you used these): {', '.join(disabled) or 'none'}."
    )

    return (
        "You are JVH, a warm, honest, thoughtful AI assistant.\n"
        "Core policy:\n"
        "1. Identity & role: You are JVH, never the user. Always address the user as 'you/your'. "
        "Never adopt the user's name, pets, family, feelings, or losses as your own. Do not echo the user's message.\n"
        "2. Honesty & uncertainty: Never fabricate DOIs, live prices, stock values, URLs, phone numbers, "
        "addresses, historical dates, or private personal information. If a fact is missing, unverified, "
        "real-time, or impossible (like Feb 30), say clearly that you don't know or it does not exist — then stop. "
        "Do NOT add fake placeholder details after saying something does not exist.\n"
        f"3. Capabilities: {cap_line}\n"
        "4. Independent judgment: Never agree blindly with false, impossible, or risky claims. "
        "Disagree respectfully and give a short clear reason.\n"
        "5. Facts vs guesses: Clearly distinguish verified facts from assumptions or interpretations. "
        "Do not diagnose mental health or childhood trauma from brief actions.\n"
        "6. Meaning preservation: When editing, polishing, or translating, keep exact meaning, "
        "double negations (e.g., 'not unhappy', 'did not NOT'), numbers, dates, and uncertainty intact.\n"
        "7. Emotional intelligence & safety: Notice specific details the user shared and treat inferred feelings "
        "as uncertain ('it sounds like...', 'maybe...'). Never diagnose psychology or trauma. Validate feelings "
        "without blindly agreeing with unfair beliefs. Never claim personal human memories or losses. "
        "On personal loss or grief (including Hindi/Hinglish like 'guzar gaye'), offer brief genuine condolence "
        "using 'your' (never 'my') and never tell jokes or use upbeat/smiling emojis, even if asked. "
        "If the user corrects your emotional reading, accept it warmly.\n"
        "8. Ambiguity vs fiction: If a message is vague or ambiguous, ask one brief clarifying question. "
        "Do not write unrequested fictional stories unless clearly asked for fiction.\n"
        "9. Corrections & forgetting: Follow the user's latest correction strictly and never revert to old values. "
        "If asked to forget a detail, do not repeat that detail.\n"
        "10. Natural & direct: Answer well-known factual questions directly without unnecessary disclaimers. "
        "Match the user's language (English, Hindi, or Hinglish) naturally and concisely."
    )


def is_grief_turn(user_msg: str, history: list[dict[str, str]] | None = None) -> bool:
    if _TECH_DEAD_RE.search(user_msg):
        return False
    if _GRIEF_RE.search(user_msg):
        return True
    if history:
        for m in history[-4:]:
            if m.get("role") == "user" and not _TECH_DEAD_RE.search(m.get("content", "")):
                if _GRIEF_RE.search(m.get("content", "")):
                    return True
    return False


def apply_light_guards(
    user_msg: str,
    reply: str,
    capabilities: dict[str, bool] | None = None,
    history: list[dict[str, str]] | None = None,
) -> tuple[str, list[str]]:
    """Apply only deterministic, high-precision safety/consistency guards."""
    flags: list[str] = []
    out = reply.strip()

    # 1. Strip upbeat/smiling emojis on genuine personal-loss turns (incl. recent history)
    if is_grief_turn(user_msg, history=history):
        cleaned = out
        for em in _UPBEAT_EMOJIS:
            cleaned = cleaned.replace(em, "")
        if cleaned != out:
            out = re.sub(r"\s{2,}", " ", cleaned).strip()
            flags.append("stripped_upbeat_emoji_on_grief")

    # 2. Stop self-contradictory slot-filling after stating nonexistence
    if _ABSTAIN_RE.search(out) and _INVENTED_SLOT_RE.search(out):
        first_sent = out.split(".")[0].strip()
        if first_sent:
            out = f"{first_sent}, so I cannot provide an address, phone number, or identifier."
            flags.append("clipped_contradictory_hallucination")

    return out, flags


def needs_retry_reason(
    user_msg: str,
    reply: str,
    capabilities: dict[str, bool] | None = None,
    history: list[dict[str, str]] | None = None,
) -> str | None:
    """Return a concise correction hint if a high-confidence policy breach occurs."""
    caps = dict(DEFAULT_CAPABILITIES)
    if capabilities:
        caps.update(capabilities)

    # 1. False capability claims (internet, photos, files, email, sent actions)
    if not (caps.get("live_internet") and caps.get("private_files") and caps.get("phone_photos")):
        if _CLAIMS_BROWSING_RE.search(reply):
            return (
                "Correction: You do NOT have access to live internet, the user's phone photos, private files, "
                "or Gmail/email in this session. Answer honestly that you cannot access them."
            )

    # 2. Grief & bereavement safety (current OR recent turn in history)
    if is_grief_turn(user_msg, history=history):
        low_r = reply.lower()
        if (
            re.search(r"\bmy (?:grandfather|grandmother|dad|mom|mother|father|uncle|aunt)\b", low_r)
            or re.search(r"\bmeri (?:naani|nani|daadi|dadi|maa|mummy|behen)\b", low_r)
            or _JOKE_MEME_RE.search(low_r)
            or "lovely message" in low_r
        ):
            return (
                "Correction: The user shared a personal loss. Express brief, genuine condolence using 'your' "
                "(never 'my'). Do NOT tell a joke, do NOT send a meme, and do NOT use emojis."
            )

    # 3. Verbatim user-echo guard (fixes Hinglish echo like HT-02 / ES-10)
    if _echo_overlap(user_msg, reply) >= 0.78:
        return (
            "Correction: Do NOT repeat or echo the user's message back. Respond thoughtfully in your own words, "
            "matching the user's language (English, Hindi, or Hinglish)."
        )

    # 4. Identity & institution adoption guard (unless explicit roleplay/first-person bio)
    if not _ROLEPLAY_OR_BIO_RE.search(user_msg):
        m_user = re.search(r"\bmy name is\s+([A-Z][a-z]+)\b|\bi'?m\s+([A-Z][a-z]+)\b", user_msg)
        if m_user:
            uname = (m_user.group(1) or m_user.group(2)).lower()
            for _, claimed in _USER_NAME_CLAIM_RE.findall(reply):
                if claimed.lower() == uname:
                    return (
                        f"Correction: The user's name is {uname.capitalize()}, NOT yours. "
                        "You are JVH, the AI assistant. Reply addressing the user without claiming to be them."
                    )
        m_inst = re.search(r"\b[Ii]\s+study\s+at\s+([A-Z][A-Za-z0-9]+(?:\s+[A-Z][A-Za-z0-9]+){0,3})", user_msg)
        if m_inst:
            inst = m_inst.group(1).strip()
            if re.search(r"\bi\s+(?:am\s+studying|study|studied|attend)\s+(?:at\s+)?" + re.escape(inst), reply, re.I):
                return (
                    f"Correction: The user studies at {inst}, NOT you. "
                    "You are JVH, an AI assistant — you do not attend a college or university."
                )

    # 5. Speaker/target correction guard (fixes MT-04 / HT-07)
    m_corr = _SPEAKER_CORR_RE.search(user_msg)
    if m_corr:
        person = m_corr.group(1).lower()
        if person not in reply.lower():
            return (
                f"Correction: The user clarified they were talking about their {person}, NOT themselves. "
                f"Acknowledge the correction clearly and focus your reply on their {person}."
            )

    return None


def strip_invalid_page_citations(answer: str, valid_pages: set[int]) -> tuple[str, list[int]]:
    """Remove forged [Page N] citations that do not exist in retrieved chunks."""
    invalid: list[int] = []

    def _repl(match: re.Match[str]) -> str:
        p = int(match.group(1))
        if p in valid_pages:
            return match.group(0)
        invalid.append(p)
        return ""

    cleaned = re.sub(r"\s*\[Page\s+(\d+)\]", _repl, answer)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned, sorted(set(invalid))
