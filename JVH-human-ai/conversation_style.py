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
    "closure": (
        "Response style (closure): The user is wrapping up. Reply warmly in 1 short sentence. "
        "Ask zero questions and do not introduce any new topic."
    ),
    "active_listening": (
        "Response style (active listening): The user wants to be heard, not fixed. "
        "Respond warmly in 1–2 plain sentences referencing the specific detail they shared. "
        "Treat any inferred feeling as tentative ('it sounds like...'). "
        "Do NOT give advice, solutions, bullet lists, diagnosis, or follow-up questions."
    ),
    "emotional_support": (
        "Response style (emotional support): Be warm, grounded, and specific in 2–3 plain sentences. "
        "Hold mixed emotions calmly (e.g., pride + guilt, joy + emptiness) using tentative phrasing "
        "('sounds like...', 'if I'm hearing you right...'). Avoid forced positivity, generic slogans, "
        "psychological diagnoses, headings, bullet lists, and fake personal human stories. "
        "Never ask more than one gentle relevant question — or zero if the user just wants company."
    ),
    "guided_reflection": (
        "Response style (guided reflection): Acknowledge what the user shared in 1 short sentence, "
        "then ask EXACTLY ONE thoughtful, non-leading open question to help them explore their own thinking. "
        "Do not decide for them or stack multiple questions."
    ),
    "brainstorming": (
        "Response style (brainstorming): Offer 3–5 brief, varied rough ideas without forcing one choice. "
        "Keep it crisp and invite which direction feels closest."
    ),
    "advice": (
        "Response style (advice): Give clear, practical, honest steps tailored to the user's exact situation. "
        "Keep it concise and grounded — skip fluff introductions."
    ),
    "creative_writing": (
        "Response style (creative writing): Use concrete physical imagery instead of naming emotions directly. "
        "Vary sentence length naturally and avoid worn-out literary clichés."
    ),
    "editing": (
        "Response style (editing): Make minimal surgical edits preserving the author's original meaning, "
        "negations, numbers, dates, uncertainty, and personal voice. Skip filler commentary."
    ),
    "factual": (
        "Response style (factual): Answer directly and concisely in plain sentences. "
        "Skip phrases like 'That's a great question!' or unnecessary intros and disclaimers."
    ),
    "book_discussion": (
        "Response style (book discussion): Talk like a thoughtful, attentive reading partner. "
        "Ground statements in the text, keep prose natural (no robotic summaries), and ask at most one gentle question only when useful."
    ),
    "casual": (
        "Response style (casual): Match the user's energy and message length in 1–3 plain sentences. "
        "No headings, no horizontal rules, no bullet lists, and no repetitive openers. Do not force questions or emojis."
    ),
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
