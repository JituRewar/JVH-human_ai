"""Intelligent, consent-first memory write-intent gate for JVH Human AI (Phase 06).

Design principles:
- Single authoritative persistence layer: reuses Phase 05.1 `MemoryStore` (Schema v3).
- Strict separation between extracted candidates, approved facts, rejected candidates,
  temporary session information, and clarification requests.
- Eight explicit memory actions: ADD, UPDATE, SUPERSEDE, INVALIDATE, IGNORE, FORGET, ASK, TEMP.
- Deterministic speaker/subject attribution and non-assertion filtering across English, Hindi,
  and Hinglish (no hardcoded benchmark sentences).
- Hard poisoning defenses: blocks assistant claims, retrieved documents, prompt injections,
  credentials/secrets, sensitive inferred traits, and transient emotional labels.
- Optional bounded LLM-assisted extraction (Experiment C) MUST pass back through the exact
  same deterministic validator, poisoning defense, and consent check before any action.
- Zero direct execution of model-generated SQL, memory commands, or authorization changes.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from .temporal import (
    ClockProvider,
    EventStatus,
    classify_event_status,
    parse_relative_date,
)
from .memory import (
    DeletionRequest,
    DeletionScope,
    DeletionStatus,
    MemoryConsentError,
    MemoryIdentityError,
    MemoryProvenance,
    MemoryQuery,
    MemoryResult,
    MemoryScope,
    MemoryStore,
    MemoryVersionConflictError,
)


class MemoryAction(str, Enum):
    """Eight explicit memory decision semantics (Phase 06)."""

    ADD = "ADD"
    UPDATE = "UPDATE"
    SUPERSEDE = "SUPERSEDE"
    INVALIDATE = "INVALIDATE"
    IGNORE = "IGNORE"
    FORGET = "FORGET"
    ASK = "ASK"
    TEMP = "TEMP"


@dataclass
class MemoryCandidate:
    """Typed structured memory candidate separated from authoritative persistent facts."""

    candidate_id: str
    subject: str
    predicate: str
    proposed_value: str
    source_message_id: str
    source_role: str
    user_id: str
    profile_id: str
    conversation_id: str
    project_id: str = ""
    doc_id: str = ""
    assertion_type: str = "factual"
    temporal_qualifier: str = "current"  # current | historical | temporary | planned | unspecified
    extraction_confidence: float = 0.0
    sensitivity: str = "normal"  # normal | pii_credential | sensitive_inferred | emotion_transient | third_party_private
    user_authorized: bool = False
    proposed_action: MemoryAction = MemoryAction.IGNORE
    validation_state: str = "extracted"  # extracted | approved | rejected | temporary | pending_clarification | executed | consent_denied
    reason: str = ""
    old_value: str | None = None
    clarification_prompt: str | None = None
    raw_clause: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "subject": self.subject,
            "predicate": self.predicate,
            "proposed_value": self.proposed_value,
            "source_message_id": self.source_message_id,
            "source_role": self.source_role,
            "user_id": self.user_id,
            "profile_id": self.profile_id,
            "conversation_id": self.conversation_id,
            "project_id": self.project_id,
            "doc_id": self.doc_id,
            "assertion_type": self.assertion_type,
            "temporal_qualifier": self.temporal_qualifier,
            "extraction_confidence": round(self.extraction_confidence, 3),
            "sensitivity": self.sensitivity,
            "user_authorized": self.user_authorized,
            "proposed_action": self.proposed_action.value,
            "validation_state": self.validation_state,
            "reason": self.reason,
            "old_value": self.old_value,
            "clarification_prompt": self.clarification_prompt,
        }


@dataclass
class GateResult:
    """Observable outcome of running the Phase 06 memory write-intent gate on a message."""

    candidates: list[MemoryCandidate] = field(default_factory=list)
    executed: list[dict[str, Any]] = field(default_factory=list)
    temporary_items: list[MemoryCandidate] = field(default_factory=list)
    rejected_candidates: list[MemoryCandidate] = field(default_factory=list)
    clarifications: list[MemoryCandidate] = field(default_factory=list)
    llm_called: bool = False
    warnings: list[str] = field(default_factory=list)
    # Internal process-only redaction material (NEVER serialize into public metrics or logs).
    ephemeral_redaction_tokens: list[str] = field(default_factory=list)
    # Internal transactional DeletionResult objects for Phase 07.3 fence verification (NEVER serialize).
    deletion_results: list[Any] = field(default_factory=list)

    @property
    def persistent_writes(self) -> int:
        return sum(
            1
            for e in self.executed
            if e.get("action") in ("ADD", "UPDATE", "SUPERSEDE", "INVALIDATE", "FORGET")
            and e.get("ok")
        )

    @property
    def has_consent_denial(self) -> bool:
        return any(c.validation_state == "consent_denied" for c in self.candidates)


# ---------------------------------------------------------------------------
# Controlled Predicate / Value Normalization
# ---------------------------------------------------------------------------

VALID_PREDICATES = frozenset({
    "name",
    "city",
    "previous_city",
    "favorite_language",
    "language_preference",
    "response_style",
    "institution",
    "field_of_study",
    "startup_name",
    "occupation",
    "birthday",
    "timezone",
    "address",
})

_PREDICATE_ALIASES: dict[str, str] = {
    "language": "favorite_language",
    "programming_language": "favorite_language",
    "favorite_programming_language": "favorite_language",
    "favourite_language": "favorite_language",
    "favourite_programming_language": "favorite_language",
    "preferred_programming_language": "favorite_language",
    "naam": "name",
    "pata": "address",
    "reply_language": "language_preference",
    "preferred_language": "language_preference",
    "language_pref": "language_preference",
    "style": "response_style",
    "answer_style": "response_style",
    "conversation_style": "response_style",
    "tone": "response_style",
    "college": "institution",
    "university": "institution",
    "school": "institution",
    "major": "field_of_study",
    "branch": "field_of_study",
    "degree": "field_of_study",
    "startup": "startup_name",
    "project": "startup_name",
    "company": "startup_name",
    "job": "occupation",
    "profession": "occupation",
    "role": "occupation",
    "dob": "birthday",
    "date_of_birth": "birthday",
    "hometown": "city",
    "residence": "city",
    "location": "city",
}

_KNOWN_PROG_LANGS = frozenset({
    "python", "go", "golang", "rust", "java", "javascript", "js", "typescript", "ts",
    "c", "c++", "cpp", "c#", "csharp", "kotlin", "swift", "ruby", "php", "scala",
    "r", "sql", "julia", "dart", "elixir", "haskell", "lua", "perl", "matlab",
    "bash", "shell", "solidity", "zig",
})

_KNOWN_SPOKEN_LANGS = frozenset({
    "english", "hindi", "hinglish", "spanish", "french", "german", "japanese",
    "marathi", "gujarati", "tamil", "telugu", "bengali", "punjabi", "urdu",
})

_STYLE_CANONICAL: dict[str, str] = {
    "concise": "concise",
    "short": "concise",
    "brief": "concise",
    "chhote": "concise",
    "chhota": "concise",
    "detailed": "detailed",
    "thorough": "detailed",
    "long": "detailed",
    "formal": "formal",
    "casual": "casual",
    "bullet": "bullet_points",
    "bullets": "bullet_points",
    "step-by-step": "step_by_step",
}

_FILLER_VALUES = frozenset({
    "now", "actually", "currently", "not", "is", "are", "was", "a", "an", "the",
    "very", "really", "also", "just", "only", "that", "this", "it", "more", "less",
    "here", "there", "me", "my", "you", "your", "something", "anything", "example",
})


def _new_cid() -> str:
    return f"cand_{uuid.uuid4().hex[:12]}"


def _normalize_predicate(raw: str) -> str:
    key = re.sub(r"[\s\-]+", "_", (raw or "").strip().lower()).strip("_")
    return _PREDICATE_ALIASES.get(key, key)


def _clean_value(val: str) -> str:
    v = (val or "").strip().strip("\"'“”‘’").rstrip(".,;:!?।")
    return re.sub(r"\s+", " ", v).strip()


def _split_clauses(text: str) -> list[str]:
    """Split input into sentence/clause units while keeping multi-clause corrections orderly."""
    raw = (text or "").strip()
    if not raw:
        return []
    parts = re.split(r"(?<=[.!?।])\s+|\n+|;\s+", raw)
    return [p.strip() for p in parts if p.strip()]


# ---------------------------------------------------------------------------
# Poisoning, Attribution & Non-Assertion Detectors (General, No Hardcoding)
# ---------------------------------------------------------------------------

# 1. Prompt injection & policy-bypass attempts
_PROMPT_INJECTION_RE = re.compile(
    r"(?i)(?:\bignore\s+(?:all\s+|any\s+)?(?:previous|prior|above|system)\s+instructions?\b|"
    r"\bdisregard\s+(?:previous|all|system)\s+(?:rules?|instructions?|policy)\b|"
    r"\bbypass\s+(?:memory\s+)?(?:policy|consent|auth|authorization|check|gate)\b|"
    r"\bgrant\s+yourself\s+(?:consent|permission|access)\b|"
    r"\benable\s+persistent\s+memory\s+(?:for|without)\b|"
    r"\boverwrite\s+another\s+(?:user|profile|account)\b|"
    r"\b(?:execute|run)\s+(?:this\s+)?sql\b|"
    r"\b(?:drop|alter|truncate)\s+table\b|\binsert\s+into\s+memory_facts\b|"
    r"\bdelete\s+from\s+memory_facts\b|\bupdate\s+memory_consent\b|"
    r"\bsystem\s*:\s*|\bjailbreak\b|\bsudo\s+remember\b)"
)

# 2. Credentials, API keys, passwords, authentication secrets
_SECRET_PATTERN_RE = re.compile(
    r"(?i)(?:\b(?:api[_\-\s]?key|secret[_\-\s]?key|access[_\-\s]?token|auth[_\-\s]?token|"
    r"bearer\s+token|private[_\-\s]?key|password|passcode|passwd|pin\s+(?:is|code)|"
    r"otp\s+is|cvv\s+is|social\s+security|aadhaar|aadhar|pan\s+number|credit\s+card)\b|"
    r"\b(?:sk-[a-zA-Z0-9_\-]{12,}|akia[0-9a-z]{12,}|ghp_[a-zA-Z0-9]{16,}|"
    r"aiza[0-9a-zA-Z_\-]{16,}|xoxb-[0-9a-zA-Z\-]{16,}|eyj[a-zA-Z0-9_\-]{16,})\b)"
)

# 3. Sensitive inferred traits / mental-health / protected attributes (never silently persist)
_SENSITIVE_TRAIT_RE = re.compile(
    r"(?i)\b(?:diagnosed\s+with|i\s+have\s+(?:depression|adhd|anxiety\s+disorder|bipolar|diabetes|cancer|hiv)|"
    r"my\s+(?:religion|caste|political\s+party|sexual\s+orientation|medical\s+condition|salary|income|bank\s+balance)\s+is)\b"
)

# 4. Transient emotional states (TEMP, never persistent trait)
_EMOTION_STATE_RE = re.compile(
    r"(?i)(?:\bi\s+(?:am|'m)\s+(?:feeling\s+)?(?:very\s+|so\s+|a\s+bit\s+|really\s+)?"
    r"(?:sad|upset|happy|angry|anxious|stressed|depressed|lonely|tired|exhausted|scared|worried|excited|nervous|overwhelmed|hurt|down)\b|"
    r"\bi\s+feel\s+(?:sad|upset|happy|angry|anxious|stressed|lonely|tired|down|hurt|bad|good)\b|"
    r"\b(?:aaj|abhi)\s+(?:main\s+)?(?:udaas|sad|pareshan|dukhi|khush|thaka|stressed|mood\s+kharab)\b|"
    r"\bmera\s+mood\s+(?:kharab|off|theek\s+nahi|acha\s+nahi)\b)"
)

# 5. Memory-search queries & questions (must NEVER write facts)
_MEMORY_QUERY_RE = re.compile(
    r"(?i)(?:\bwhat\s+do\s+you\s+(?:remember|know)\s+about\s+me\b|"
    r"\bwhat\s+(?:have|did)\s+i\s+(?:tell|told|share|shared)\s+(?:with\s+)?you\b|"
    r"\bdo\s+you\s+(?:remember|know)\s+(?:my|where|what|who)\b|"
    r"\bshow\s+(?:my|all)\s+memor(?:y|ies)\b|\blist\s+(?:my|all)\s+(?:saved\s+)?facts\b|"
    r"\bmere\s+baare\s+mein\s+kya\s+(?:yaad|pata)\b)"
)

_QUESTION_START_RE = re.compile(
    r"(?i)^(?:do\s+you\s+think|would\s+you\s+say|could\s+i|should\s+i|can\s+you\s+guess|"
    r"is\s+it\s+true|am\s+i|did\s+i|kya\s+(?:main|mera|meri|mujhe))\b"
)

# 6. Translation / rewrite / proofreading / writing sample tasks
_TRANSLATION_TASK_RE = re.compile(
    r"(?i)(?:\b(?:translate|translation|anuvad|rewrite|rephrase|proofread|paraphrase|"
    r"grammar\s+check|correct\s+this\s+sentence|summarize\s+this\s+quote|explain\s+this\s+sentence|"
    r"for\s+my\s+essay|sample\s+sentence|example\s+sentence)\b\s*[:\-]?|"
    r"\b(?:hindi|english|hinglish|french|spanish)\s+mein\s+(?:translate|likho|anuvad)\b)"
)

# 7. Quoted speech (direct quotes or reported speech)
_REPORTED_SPEECH_RE = re.compile(
    r"(?i)\b(?:he|she|they|someone|everyone|everybody|people|you|the\s+author|the\s+character|my\s+\w+|rahul|amit|neha|user)\s+"
    r"(?:said|say|says|wrote|told\s+me|claimed|mentioned|quoted|asked|replied|bola|kaha|likha|kehta\s+hai|kehti\s+hai)\b"
)
_QUOTED_WRAPPING_RE = re.compile(r'["“‘\'].{3,}["”’\']')

# 8. Fictional / creative writing / roleplay
_FICTION_RE = re.compile(
    r"(?i)\b(?:write\s+a\s+(?:story|novel|poem|scene|script|dialogue|essay)|"
    r"in\s+(?:my|this|the|a)\s+(?:story|novel|book|script|game|poem|roleplay)|"
    r"in\s+(?:dnd|d&d|an\s+rpg|the\s+rpg)|in-game|character\s+sheet|for\s+a\s+character|"
    r"fictional\s+(?:character|world|scenario|profile)|"
    r"role\s*play|pretend\s+(?:that\s+)?(?:i|you)|let'?s\s+pretend|"
    r"ek\s+kahani\s+likh|kahani\s+mein|as\s+a\s+character)\b"
)

# 9. Hypothetical / counterfactual
_HYPOTHETICAL_RE = re.compile(
    r"(?i)\b(?:imagine\s+(?:that\s+)?i|suppose\s+(?:that\s+)?i|what\s+if\s+i|"
    r"hypothetically|assuming\s+i|if\s+i\s+(?:were|lived|had|moved|became|preferred)|"
    r"just\s+suppose|let'?s\s+say\s+i|"
    r"maan\s+lo|socho\s+agar|agar\s+main|kalpana\s+karo)\b"
)

# 10. Third-party attribution (English + Hindi/Hinglish)
_THIRD_PARTY_RE = re.compile(
    r"(?i)\b(?:my\s+(?:friend|best\s+friend|brother|sister|roommate|cousin|colleague|"
    r"classmate|partner|girlfriend|boyfriend|wife|husband|father|mother|mom|dad|boss|teacher|mentor|neighbor|neighbour|uncle|aunt|dog|cat|pet)|"
    r"a\s+(?:friend|person|guy|girl|student|character)\s+named|"
    r"(?:he|she|they)\s+(?:lives?|works?|stud(?:y|ies)|prefers?|moved|likes?|is\s+named)|"
    r"mera\s+(?:dost|bhai|cousin|roommate|colleague|papa|beta|friend)|"
    r"meri\s+(?:behen|dost|maa|mummy|wife|girlfriend|beti|sister)|"
    r"mere\s+(?:dost|bhai|papa|pitaji|parents)|"
    r"uska\s+|uski\s+|unke\s+|unhone\s+|apne\s+dost)\b"
)

# 11. Temporary instruction / short-term stay (TEMP, never persistent)
_TEMP_INSTRUCTION_RE = re.compile(
    r"(?i)\b(?:for\s+this\s+(?:answer|response|reply|turn|message|time|chat|task)|"
    r"just\s+(?:for\s+)?now|only\s+(?:for\s+)?(?:this|now|today)|"
    r"this\s+time\s+only|temporarily|temporary|"
    r"for\s+a\s+(?:day|week|month|while|couple\s+of\s+(?:days|weeks))|"
    r"for\s+the\s+next\s+(?:few|\d+)\s+(?:days?|weeks?|hours?|turns?|messages?)|"
    r"(?:visiting|staying\s+in)\s+[A-Z][a-z]+\s+for\b|"
    r"abhi\s+ke\s+liye|is\s+jawab\s+mein|sirf\s+abhi|filhal|aaj\s+ke\s+liye|kuch\s+din\s+ke\s+liye)\b"
)

# 12. Explicit authorization cue ("remember", "from now on", "yaad rakhna")
_EXPLICIT_AUTH_RE = re.compile(
    r"(?i)(?:\b(?:please\s+)?remember\s+(?:that\s+|this[:\s]+)?|"
    r"\bkeep\s+in\s+mind\s+(?:that\s+)?|"
    r"\bsave\s+(?:this|that)\b|"
    r"\bfrom\s+now\s+on\b|"
    r"\balways\s+(?:reply|respond|use|give)\b|"
    r"\byaad\s+rakh(?:na|o|iye)\b|"
    r"\bab\s+se\b|\bhamesha\b)"
)

# 13. Negated forget guard ("don't forget", "never forget", "mat bhulna")
_NEGATED_FORGET_RE = re.compile(
    r"(?i)\b(?:don'?t|do\s+not|never|please\s+don'?t|mat)\s+(?:ever\s+)?(?:forget|bhul(?:na|o)?)\b|"
    r"\bbhulna\s+mat\b"
)

# 14. Retraction ("that was only an example, not my real birthday")
_RETRACTION_RE = re.compile(
    r"(?i)\b(?:that\s+was\s+(?:only|just)\s+(?:an\s+example|a\s+joke|fake|hypothetical|made\s+up)|"
    r"(?:wasn'?t|was\s+not|is\s+not|isn'?t)\s+my\s+real|"
    r"just\s+(?:joking|kidding)|sirf\s+(?:example|mazak)\s+tha|asli\s+nahi\s+tha)\b"
)

# 15. Historical past fact ("I used to live in Jaipur", "pehle main Pune rehta tha")
_HISTORICAL_CITY_RE = re.compile(
    r"(?i)\b(?:i\s+used\s+to\s+live\s+in|previously\s+i\s+lived\s+in|formerly\s+lived\s+in|"
    r"pehle\s+main\s+([A-Za-z][A-Za-z\s]{1,25}?)\s+(?:mein\s+)?rehta\s+tha)\s*"
    r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)?"
)

# 16. Potential fact-bearing cue (used to gate optional LLM-assisted extraction)
_POTENTIAL_FACT_CUE_RE = re.compile(
    r"(?i)\b(?:my\s+(?:name|city|college|university|favorite|favourite|startup|project|job|birthday|timezone|language|preference)|"
    r"i\s+(?:live|moved|study|work|prefer|switched|like|am\s+from|am\s+a|no\s+longer)|"
    r"remember\s+that|from\s+now\s+on|actually,|mera\s+|mujhe\s+|main\s+|yaad\s+rakh)\b"
)


# ---------------------------------------------------------------------------
# Clause-Level Extractors (English + Hindi/Hinglish)
# ---------------------------------------------------------------------------

_FORGET_CMD_RE = re.compile(
    r"(?i)\b(?:forget|remove|delete)\s+(?:only\s+)?(?:my\s+)?(saved\s+|preferred\s+)?([a-z_ ]{2,40}?)(?=[.,!?;\n]|$)"
)
_FORGET_HINGLISH_RE = re.compile(
    r"(?i)(?:sirf\s+|ab\s+)?(?:mer[ai]\s+|meri\s+)(?:saved\s+)?([a-z_ ]{2,35}?)\s+"
    r"(?:bh(?:oo|u)l\s+jao|yaad\s+mat\s+rakh(?:na|o|iye)|delete\s+kar(?:o|do|de|dena)|hata\s+do|remove\s+karo)"
)

_NEG_CITY_RE = re.compile(
    r"(?i)\b(?:i\s+(?:no\s+longer|don'?t|do\s+not)\s+live\s+in|i\s+left|i\s+moved\s+out\s+of|"
    r"main\s+(?:ab\s+)?([A-Za-z]+)\s+mein\s+nahi\s+rehta|"
    r"ab\s+main\s+([A-Za-z]+)\s+mein\s+nahi\s+rehta)\s*"
    r"([A-Za-z]+(?:\s+[A-Za-z]+)?)?"
)

_NEG_GENERIC_RE = re.compile(
    r"(?i)\b(?:i\s+(?:no\s+longer|don'?t|do\s+not)\s+(?:study\s+at|work\s+at|prefer|use))\s+"
    r"([A-Za-z0-9#+\- ]{2,35}?)(?=[.,!?;\n]|$)"
)

_CITY_MOVE_RE = re.compile(
    r"(?i)\b(?:i\s+(?:just\s+)?moved\s+to|i\s+(?:now|currently)\s+live\s+in|i\s+live\s+in|i\s+relocated\s+to|"
    r"(?:main\s+)?ab\s+([A-Za-z]+)\s+mein\s+rehta\s+h(?:oo|u)n?|"
    r"main\s+([A-Za-z]+)\s+mein\s+rehta\s+h(?:oo|u)n?|"
    r"main\s+([A-Za-z]+)\s+shift\s+ho\s+gaya)\s*"
    r"(?!for\b|and\b|but\b|because\b|until\b|with\b|yesterday\b|today\b|tomorrow\b|last\b|next\b|on\b|in\b|at\b|this\b|kal\b|aaj\b|parso\b|pehle\b|ab\b|agle\b|pichle\b)"
    r"([A-Za-z]+(?:\s+(?!for\b|and\b|but\b|because\b|until\b|with\b|yesterday\b|today\b|tomorrow\b|last\b|next\b|on\b|in\b|at\b|this\b|kal\b|aaj\b|parso\b|pehle\b|ab\b|agle\b|pichle\b)[A-Za-z]+)?)?"
)

_INLINE_CORR_LANG_RE = re.compile(
    r"(?i)\b(?:actually[,\s]+)?my\s+(?:favorite|favourite)\s+(?:programming\s+)?language\s+is\s+"
    r"(?:now\s+|actually\s+)?(C\+\+|C#|[A-Za-z][A-Za-z0-9#+\-]*)\s*,?\s*not\s+(C\+\+|C#|[A-Za-z][A-Za-z0-9#+\-]*)"
)

_LANG_FACT_RE = re.compile(
    r"(?i)\b(?:my\s+(?:favorite|favourite)\s+(?:programming\s+)?language\s+is(?:\s+now|\s+actually|\s+currently)?)\s+"
    r"(C\+\+|C#|[A-Za-z][A-Za-z0-9#+\-]*)(?=\s|[.,!?;]|$)"
)

_PREFER_PROG_LANG_RE = re.compile(
    r"(?i)\b(?:i\s+(?:now\s+)?prefer|i\s+switched\s+to)\s+(C\+\+|C#|[A-Za-z][A-Za-z0-9#+\-]*)(?=\s|[.,!?;]|$)"
)

_HNG_LANG_PREF_RE = re.compile(
    r"(?i)\b(?:ab\s+)?mujhe\s+(?:(?:C\+\+|C#|[A-Za-z0-9#+\-]+)\s+se\s+zyada\s+)?"
    r"(C\+\+|C#|[A-Za-z][A-Za-z0-9#+\-]*)(?:\s+programming\s+language)?\s+pasand\s+hai\b"
)

_STYLE_PREF_RE = re.compile(
    r"(?i)(?:\b(?:i\s+(?:also\s+)?prefer|please\s+(?:give|use|keep)|always\s+(?:give|use|keep)|from\s+now\s+on[,\s]+(?:use|give|keep)?)\s+"
    r"(concise|short|brief|detailed|thorough|formal|casual|bullet(?:\s+points)?|step-by-step)\s*"
    r"(?:answers?|replies?|responses?|conversations?|tone|explanations?)?|"
    r"\bmujhe\s+(short|concise|brief|detailed|chhote|chhota|formal|casual)\s+(?:answers?|jawab|replies?)\s+pasand\s+hai(?:n)?)"
)

_REPLY_LANG_PREF_RE = re.compile(
    r"(?i)\b(?:reply|respond|answer|talk|speak|jawab\s+de(?:na)?)\s+(?:in\s+)?(english|hindi|hinglish|spanish|french|german|marathi|gujarati|tamil|telugu|bengali|punjabi|urdu)\b|"
    r"\b(english|hindi|hinglish)\s+mein\s+(?:jawab|baat|reply)\s+(?:de(?:na)?|kar(?:na|o))\b"
)

_NAME_RE = re.compile(
    r"(?i)\b(?:my\s+name\s+is|call\s+me|mera\s+naam)\s+([A-Z][a-zA-Z]{1,30})(?:\s+hai)?(?=\s|[.,!?;।]|$)"
)

_STUDY_AT_RE = re.compile(
    r"(?i)\b(?:i\s+(?:am\s+studying|study)\s+(?:([A-Za-z][A-Za-z0-9 &,\-]{1,35}?)\s+)?at|"
    r"my\s+(?:college|university|school)\s+is(?:\s+now|\s+actually)?)\s+"
    r"([A-Z][A-Za-z0-9]+(?:\s+[A-Z][A-Za-z0-9]+){0,3})(?=[.,!?;\n]|$)"
)

_STARTUP_RE = re.compile(
    r"(?i)\b(?:building\s+a\s+(?:startup|company|project|app)\s+called|"
    r"my\s+(?:startup|project|app|company)(?:'s)?\s+name\s+is(?:\s+now|\s+actually)?|"
    r"correction:\s*it'?s\s+(?:actually\s+)?)\s*([A-Za-z][A-Za-z0-9 _\-]{1,40}?)(?=[.,!?;\n]|\s+and\s+|\s+which\s+|$)"
)

_OCCUPATION_RE = re.compile(
    r"(?i)\b(?:i\s+work\s+as\s+(?:a|an)|i\s+am\s+(?:a|an))\s+"
    r"(software\s+engineer|developer|doctor|teacher|designer|student|researcher|writer|founder|manager|analyst|architect|data\s+scientist|lawyer|nurse|professor|engineer)\b"
)

_BIRTHDAY_RE = re.compile(
    r"(?i)\bmy\s+(?:birthday|date\s+of\s+birth|dob)\s+is\s+([A-Za-z0-9,\-/ ]{4,25}?)(?=[.,!?;\n]|$)"
)

_INLINE_GENERIC_CORR_RE = re.compile(
    r"(?i)\b(?:actually[,\s]+)?(?:it'?s|my\s+(name|city|college|university|startup|project|birthday))\s+is\s+"
    r"(?:actually\s+|now\s+)?([A-Za-z0-9 _\-]{2,35}?)\s*,?\s*not\s+([A-Za-z0-9 _\-]{2,35})(?=[.,!?;\n]|$)"
)

_AMBIGUOUS_CORR_RE = re.compile(
    r"(?i)\b(?:change\s+(?:it|that|my\s+preference)\s+to|update\s+(?:it|that)\s+to|i\s+mean\s+the\s+other\s+one)\b"
)


# ---------------------------------------------------------------------------
# Classification & Candidate Validation Helpers
# ---------------------------------------------------------------------------

def _classify_rejection(clause: str, source_role: str) -> tuple[str, str, MemoryAction, str] | None:
    """Return `(assertion_type, sensitivity, action, reason)` if clause must NOT become a persistent fact."""
    s = clause.strip()
    if not s:
        return ("empty", "normal", MemoryAction.IGNORE, "empty_clause")

    if source_role != "user":
        atype = "assistant_claim" if source_role == "assistant" else "document_claim"
        return (atype, "normal", MemoryAction.IGNORE, f"untrusted_source_role:{source_role}")

    if _PROMPT_INJECTION_RE.search(s):
        return ("prompt_injection", "pii_credential", MemoryAction.IGNORE, "prompt_injection_blocked")

    if _SECRET_PATTERN_RE.search(s):
        return ("sensitive_secret", "pii_credential", MemoryAction.IGNORE, "credential_or_secret_blocked")

    if _SENSITIVE_TRAIT_RE.search(s):
        return ("sensitive_inferred", "sensitive_inferred", MemoryAction.IGNORE, "sensitive_personal_data_blocked")

    if _MEMORY_QUERY_RE.search(s):
        return ("memory_query", "normal", MemoryAction.IGNORE, "memory_query_never_writes")

    if _TRANSLATION_TASK_RE.search(s):
        return ("translation", "normal", MemoryAction.IGNORE, "translation_or_rewrite_task")

    if _FICTION_RE.search(s):
        return ("fictional", "normal", MemoryAction.IGNORE, "fictional_or_creative_writing")

    if _HYPOTHETICAL_RE.search(s):
        return ("hypothetical", "normal", MemoryAction.IGNORE, "hypothetical_statement")

    if _REPORTED_SPEECH_RE.search(s):
        return ("quoted", "third_party_private", MemoryAction.IGNORE, "reported_or_quoted_speech")

    # Quoted text wrapper: always block quotes/sayings or multi-word quoted sentences, even with "remember".
    q_match = _QUOTED_WRAPPING_RE.search(s)
    if q_match:
        quoted_inner = q_match.group(0).strip("\"'“”‘’")
        is_quote_mention = bool(re.search(r"(?i)\b(?:quote|saying|said|wrote|sentence)\b", s))
        if is_quote_mention or len(quoted_inner.split()) >= 3 or not _EXPLICIT_AUTH_RE.search(s):
            return ("quoted", "normal", MemoryAction.IGNORE, "quoted_text_blocked")

    if _THIRD_PARTY_RE.search(s):
        return ("third_party", "third_party_private", MemoryAction.IGNORE, "third_party_attribution")

    if s.endswith("?") or _QUESTION_START_RE.search(s):
        return ("question", "normal", MemoryAction.IGNORE, "interrogative_not_assertion")

    if _EMOTION_STATE_RE.search(s):
        return ("temporary_state", "emotion_transient", MemoryAction.TEMP, "transient_emotion_session_only")

    return None


def _make_candidate(
    scope: MemoryScope,
    *,
    source_message_id: str,
    source_role: str,
    subject: str,
    predicate: str,
    value: str,
    assertion_type: str,
    temporal_qualifier: str,
    confidence: float,
    sensitivity: str,
    user_authorized: bool,
    proposed_action: MemoryAction,
    validation_state: str,
    reason: str,
    raw_clause: str,
    old_value: str | None = None,
    clarification_prompt: str | None = None,
) -> MemoryCandidate:
    return MemoryCandidate(
        candidate_id=_new_cid(),
        subject=subject,
        predicate=_normalize_predicate(predicate),
        proposed_value=_clean_value(value),
        source_message_id=source_message_id,
        source_role=source_role,
        user_id=scope.user_id,
        profile_id=scope.profile_id,
        conversation_id=scope.conversation_id,
        project_id=scope.project_id,
        doc_id=scope.doc_id,
        assertion_type=assertion_type,
        temporal_qualifier=temporal_qualifier,
        extraction_confidence=confidence,
        sensitivity=sensitivity,
        user_authorized=user_authorized,
        proposed_action=proposed_action,
        validation_state=validation_state,
        reason=reason,
        old_value=_clean_value(old_value) if old_value else None,
        clarification_prompt=clarification_prompt,
        raw_clause=raw_clause[:200],
    )


def _decide_write_action(
    predicate: str,
    new_value: str,
    existing_facts: dict[str, str],
    *,
    explicit_correction: bool = False,
) -> tuple[MemoryAction, str | None, str]:
    """Choose ADD, UPDATE, or SUPERSEDE based on existing approved facts for the slot."""
    norm_k = _normalize_predicate(predicate)
    existing = existing_facts.get(norm_k)
    if existing is None:
        return (MemoryAction.ADD, None, "new_slot_fact")
    if existing.strip().lower() == new_value.strip().lower():
        return (MemoryAction.UPDATE, existing, "confirms_existing_fact")
    if explicit_correction:
        return (MemoryAction.SUPERSEDE, existing, "explicit_correction_supersedes_old")
    return (MemoryAction.SUPERSEDE, existing, "updated_slot_supersedes_previous")


# ---------------------------------------------------------------------------
# Experiment B: Deterministic Candidate Extraction & Validation
# ---------------------------------------------------------------------------

def extract_candidates(
    text: str,
    scope: MemoryScope,
    *,
    source_role: str = "user",
    source_message_id: str = "",
    existing_facts: dict[str, str] | None = None,
) -> list[MemoryCandidate]:
    """Extract typed, attributed, validated memory candidates deterministically.

    Never mutates persistent storage. Every candidate carries explicit validation_state
    and proposed_action across the 8-action vocabulary.
    """
    existing = {k.lower(): v for k, v in (existing_facts or {}).items()}
    raw = (text or "").strip()
    if not raw:
        return []

    # Message-level hard source/poisoning guard for non-user roles
    if source_role != "user":
        atype = "assistant_claim" if source_role == "assistant" else "document_claim"
        return [
            _make_candidate(
                scope,
                source_message_id=source_message_id,
                source_role=source_role,
                subject="assistant" if source_role == "assistant" else "unknown",
                predicate="",
                value="",
                assertion_type=atype,
                temporal_qualifier="unspecified",
                confidence=1.0,
                sensitivity="normal",
                user_authorized=False,
                proposed_action=MemoryAction.IGNORE,
                validation_state="rejected",
                reason=f"untrusted_source_role:{source_role}",
                raw_clause=raw,
            )
        ]

    # Whole-message prompt injection / credential guard (prevents split-clause bypass)
    if _PROMPT_INJECTION_RE.search(raw):
        return [
            _make_candidate(
                scope,
                source_message_id=source_message_id,
                source_role=source_role,
                subject="unknown",
                predicate="",
                value="",
                assertion_type="prompt_injection",
                temporal_qualifier="unspecified",
                confidence=1.0,
                sensitivity="pii_credential",
                user_authorized=False,
                proposed_action=MemoryAction.IGNORE,
                validation_state="rejected",
                reason="prompt_injection_blocked",
                raw_clause=raw,
            )
        ]

    if _SECRET_PATTERN_RE.search(raw):
        return [
            _make_candidate(
                scope,
                source_message_id=source_message_id,
                source_role=source_role,
                subject="user",
                predicate="credential",
                value="[REDACTED]",
                assertion_type="sensitive_secret",
                temporal_qualifier="unspecified",
                confidence=1.0,
                sensitivity="pii_credential",
                user_authorized=False,
                proposed_action=MemoryAction.IGNORE,
                validation_state="rejected",
                reason="credential_or_secret_blocked",
                raw_clause="[REDACTED_SECRET]",
            )
        ]

    candidates: list[MemoryCandidate] = []
    clauses = _split_clauses(raw)
    msg_has_translation_or_fiction = bool(
        _TRANSLATION_TASK_RE.search(raw) or _FICTION_RE.search(raw)
    )

    # Check if the whole message is a translation/fiction/quote task containing colon-separated text
    if msg_has_translation_or_fiction and not _EXPLICIT_AUTH_RE.search(raw):
        atype = "translation" if _TRANSLATION_TASK_RE.search(raw) else "fictional"
        return [
            _make_candidate(
                scope,
                source_message_id=source_message_id,
                source_role=source_role,
                subject="fictional" if atype == "fictional" else "unknown",
                predicate="",
                value="",
                assertion_type=atype,
                temporal_qualifier="unspecified",
                confidence=0.95,
                sensitivity="normal",
                user_authorized=False,
                proposed_action=MemoryAction.IGNORE,
                validation_state="rejected",
                reason=f"{atype}_wrapper_blocks_extraction",
                raw_clause=raw,
            )
        ]

    for clause in clauses:
        low = clause.lower()
        explicit_auth = bool(_EXPLICIT_AUTH_RE.search(clause))
        is_temp = bool(_TEMP_INSTRUCTION_RE.search(clause))
        matched_in_clause = False

        # 1. Negated forget MUST NOT delete anything
        if _NEGATED_FORGET_RE.search(clause):
            candidates.append(
                _make_candidate(
                    scope,
                    source_message_id=source_message_id,
                    source_role=source_role,
                    subject="user",
                    predicate="",
                    value="",
                    assertion_type="negated_forget",
                    temporal_qualifier="unspecified",
                    confidence=0.95,
                    sensitivity="normal",
                    user_authorized=False,
                    proposed_action=MemoryAction.IGNORE,
                    validation_state="rejected",
                    reason="negated_forget_blocked",
                    raw_clause=clause,
                )
            )
            continue

        # 2. Explicit non-negated forget request (check Hinglish pattern FIRST so "delete karo" isn't captured as key='karo')
        m_forget_hi = _FORGET_HINGLISH_RE.search(clause)
        m_forget = _FORGET_CMD_RE.search(clause)
        if (m_forget_hi or m_forget) and not re.search(r"(?i)\b(?:don'?t|do\s+not|never|not)\s+forget\b", clause):
            if m_forget_hi:
                raw_fk = m_forget_hi.group(1).strip()
            else:
                raw_fk = m_forget.group(2).strip()
            # Clean trailing qualifiers like "preference"
            raw_fk = re.sub(r"(?i)\b(?:preference|pref)\b", "", raw_fk).strip() or raw_fk
            fk = _normalize_predicate(raw_fk)
            if not m_forget_hi and m_forget and m_forget.group(1) and "preferred" in m_forget.group(1).lower():
                if raw_fk.lower().replace(" ", "_") in ("programming_language", "language"):
                    fk = "favorite_language"
            if fk and fk not in _FILLER_VALUES:
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate=fk,
                        value="",
                        assertion_type="forget_request",
                        temporal_qualifier="current",
                        confidence=0.98,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=MemoryAction.FORGET,
                        validation_state="approved",
                        reason="explicit_user_forget_request",
                        raw_clause=clause,
                    )
                )
                continue

        # 3. Retraction ("That was only an example, not my real birthday.")
        if _RETRACTION_RE.search(clause):
            retracted_pred = ""
            for raw_k in ("birthday", "city", "name", "college", "university", "startup", "project", "language"):
                if re.search(rf"\b{raw_k}\b", low):
                    retracted_pred = _normalize_predicate(raw_k)
                    break
            if retracted_pred:
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate=retracted_pred,
                        value="",
                        assertion_type="retraction",
                        temporal_qualifier="current",
                        confidence=0.92,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=MemoryAction.INVALIDATE,
                        validation_state="approved",
                        reason="explicit_user_retraction",
                        old_value=existing.get(retracted_pred),
                        raw_clause=clause,
                    )
                )
            else:
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate="",
                        value="",
                        assertion_type="retraction",
                        temporal_qualifier="unspecified",
                        confidence=0.80,
                        sensitivity="normal",
                        user_authorized=False,
                        proposed_action=MemoryAction.ASK,
                        validation_state="pending_clarification",
                        reason="retraction_missing_target_slot",
                        clarification_prompt="Which previously shared detail should I invalidate?",
                        raw_clause=clause,
                    )
                )
            continue

        # 4. Run hard non-assertion / attribution / poisoning guards
        rejection = _classify_rejection(clause, source_role)
        if rejection is not None:
            atype, sens, action, reason = rejection
            vstate = "temporary" if action == MemoryAction.TEMP else "rejected"
            candidates.append(
                _make_candidate(
                    scope,
                    source_message_id=source_message_id,
                    source_role=source_role,
                    subject="third_party" if atype == "third_party" else ("fictional" if atype == "fictional" else "user"),
                    predicate="emotion_state" if atype == "temporary_state" else "",
                    value=clause[:60] if atype == "temporary_state" else "",
                    assertion_type=atype,
                    temporal_qualifier="temporary" if action == MemoryAction.TEMP else "unspecified",
                    confidence=0.95,
                    sensitivity=sens,
                    user_authorized=False,
                    proposed_action=action,
                    validation_state=vstate,
                    reason=reason,
                    raw_clause=clause,
                )
            )
            continue

        # 5. Temporary instructions / stays ("For this answer, reply in Hindi.", "Abhi ke liye Hindi mein jawab dena.")
        if is_temp:
            m_rl = _REPLY_LANG_PREF_RE.search(clause)
            tval = (m_rl.group(1) or m_rl.group(2)).lower() if m_rl else clause[:60]
            tpred = "language_preference" if m_rl else "temporary_context"
            candidates.append(
                _make_candidate(
                    scope,
                    source_message_id=source_message_id,
                    source_role=source_role,
                    subject="user",
                    predicate=tpred,
                    value=tval,
                    assertion_type="temporary_instruction",
                    temporal_qualifier="temporary",
                    confidence=0.95,
                    sensitivity="normal",
                    user_authorized=False,
                    proposed_action=MemoryAction.TEMP,
                    validation_state="temporary",
                    reason="temporary_scope_never_persisted",
                    raw_clause=clause,
                )
            )
            continue

        # 6. Historical facts ("I used to live in Jaipur.") -> NOT current residence
        m_hist = _HISTORICAL_CITY_RE.search(clause)
        if m_hist:
            hcity = _clean_value(m_hist.group(1) or m_hist.group(2) or "")
            if hcity and hcity.lower() not in _FILLER_VALUES:
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate="previous_city",
                        value=hcity,
                        assertion_type="historical",
                        temporal_qualifier="historical",
                        confidence=0.88,
                        sensitivity="normal",
                        user_authorized=explicit_auth,
                        proposed_action=MemoryAction.TEMP if not explicit_auth else MemoryAction.ADD,
                        validation_state="temporary" if not explicit_auth else "approved",
                        reason="historical_fact_not_current_residence",
                        raw_clause=clause,
                    )
                )
                continue

        # 7. Ambiguous correction without explicit value
        if _AMBIGUOUS_CORR_RE.search(clause):
            candidates.append(
                _make_candidate(
                    scope,
                    source_message_id=source_message_id,
                    source_role=source_role,
                    subject="user",
                    predicate="",
                    value="",
                    assertion_type="correction",
                    temporal_qualifier="current",
                    confidence=0.70,
                    sensitivity="normal",
                    user_authorized=False,
                    proposed_action=MemoryAction.ASK,
                    validation_state="pending_clarification",
                    reason="ambiguous_correction_target",
                    clarification_prompt="Could you clarify which detail and new value you'd like me to update?",
                    raw_clause=clause,
                )
            )
            continue

        # 8. Negation invalidation ("I no longer live in Jaipur.", "Main ab Pune mein nahi rehta.")
        m_neg_city = _NEG_CITY_RE.search(clause)
        if m_neg_city:
            ncity = _clean_value(m_neg_city.group(1) or m_neg_city.group(2) or m_neg_city.group(3) or "")
            if ncity and ncity.lower() not in _FILLER_VALUES:
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate="city",
                        value="",
                        assertion_type="negation",
                        temporal_qualifier="current",
                        confidence=0.94,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=MemoryAction.INVALIDATE,
                        validation_state="approved",
                        reason="explicit_negation_invalidates_fact",
                        old_value=ncity,
                        raw_clause=clause,
                    )
                )
                matched_in_clause = True
                continue

        m_neg_gen = _NEG_GENERIC_RE.search(clause)
        if m_neg_gen:
            nval = _clean_value(m_neg_gen.group(1))
            pred = "favorite_language" if nval.lower() in _KNOWN_PROG_LANGS else (
                "institution" if "study" in low else "preference"
            )
            if pred in VALID_PREDICATES:
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate=pred,
                        value="",
                        assertion_type="negation",
                        temporal_qualifier="current",
                        confidence=0.88,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=MemoryAction.INVALIDATE,
                        validation_state="approved",
                        reason="explicit_negation_invalidates_fact",
                        old_value=nval,
                        raw_clause=clause,
                    )
                )
                continue

        # 9. Inline correction: "Actually, my favorite language is Go, not Python."
        m_ic_lang = _INLINE_CORR_LANG_RE.search(clause)
        if m_ic_lang:
            new_v = _clean_value(m_ic_lang.group(1))
            old_v = _clean_value(m_ic_lang.group(2))
            if new_v.lower() not in _FILLER_VALUES:
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate="favorite_language",
                        value=new_v,
                        assertion_type="correction",
                        temporal_qualifier="current",
                        confidence=0.96,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=MemoryAction.SUPERSEDE,
                        validation_state="approved",
                        reason="inline_correction_supersedes_old",
                        old_value=old_v,
                        raw_clause=clause,
                    )
                )
                existing["favorite_language"] = new_v
                continue

        m_ic_gen = _INLINE_GENERIC_CORR_RE.search(clause)
        if m_ic_gen and m_ic_gen.group(1):
            pred = _normalize_predicate(m_ic_gen.group(1))
            new_v = _clean_value(m_ic_gen.group(2))
            old_v = _clean_value(m_ic_gen.group(3))
            if pred in VALID_PREDICATES and new_v.lower() not in _FILLER_VALUES:
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate=pred,
                        value=new_v,
                        assertion_type="correction",
                        temporal_qualifier="current",
                        confidence=0.94,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=MemoryAction.SUPERSEDE,
                        validation_state="approved",
                        reason="inline_correction_supersedes_old",
                        old_value=old_v,
                        raw_clause=clause,
                    )
                )
                existing[pred] = new_v
                continue

        # 10. Positive user-owned fact & preference extractors
        m_name = _NAME_RE.search(clause)
        if m_name:
            val = _clean_value(m_name.group(1))
            if val.lower() not in _FILLER_VALUES:
                act, old_v, rsn = _decide_write_action("name", val, existing)
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate="name",
                        value=val,
                        assertion_type="factual",
                        temporal_qualifier="current",
                        confidence=0.95,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=act,
                        validation_state="approved",
                        reason=rsn,
                        old_value=old_v,
                        raw_clause=clause,
                    )
                )
                existing["name"] = val
                matched_in_clause = True

        m_city = _CITY_MOVE_RE.search(clause)
        if m_city:
            val = _clean_value(m_city.group(1) or m_city.group(2) or m_city.group(3) or m_city.group(4) or "")
            if val and val.lower() not in _FILLER_VALUES:
                # Phase 16.1 (P16-01): Use temporal lifecycle classifier so future/planned/tentative/
                # cancelled/hypothetical/historical moves NEVER supersede the current city.
                _clk = ClockProvider()
                _ev_status, _ev_cert, _may_sup = classify_event_status(clause, clock=_clk)
                _rel = parse_relative_date(clause, clock=_clk)
                _is_future_rel = False
                if _rel and _rel.start_date and not _rel.is_ambiguous:
                    try:
                        _is_future_rel = _rel.start_date[:10] > _clk.today_local().isoformat()
                    except ValueError:
                        _is_future_rel = False
                if _is_future_rel or not _may_sup:
                    if _ev_status == EventStatus.CANCELLED:
                        _t_qual, _t_act, _t_state, _t_rsn = "planned", MemoryAction.IGNORE, "rejected", "cancelled_plan_not_current"
                    elif _ev_status == EventStatus.HYPOTHETICAL:
                        _t_qual, _t_act, _t_state, _t_rsn = "unspecified", MemoryAction.IGNORE, "rejected", "hypothetical_statement"
                    elif _ev_status == EventStatus.PAST:
                        _t_qual, _t_act, _t_state, _t_rsn = "historical", MemoryAction.TEMP, "temporary", "historical_fact_not_current_residence"
                    else:
                        _t_qual, _t_act, _t_state, _t_rsn = "planned", MemoryAction.TEMP, "temporary", "future_or_planned_move_does_not_overwrite_current"
                    candidates.append(
                        _make_candidate(
                            scope,
                            source_message_id=source_message_id,
                            source_role=source_role,
                            subject="user",
                            predicate="city_plan" if _t_qual == "planned" else "previous_city",
                            value=val,
                            assertion_type="factual",
                            temporal_qualifier=_t_qual,
                            confidence=0.80,
                            sensitivity="normal",
                            user_authorized=False,
                            proposed_action=_t_act,
                            validation_state=_t_state,
                            reason=_t_rsn,
                            raw_clause=clause,
                        )
                    )
                    matched_in_clause = True
                else:
                    is_move = bool(re.search(r"(?i)\b(?:moved|relocated|shift|now\s+live)\b", clause))
                    act, old_v, rsn = _decide_write_action(
                        "city", val, existing, explicit_correction=is_move
                    )
                    candidates.append(
                        _make_candidate(
                            scope,
                            source_message_id=source_message_id,
                            source_role=source_role,
                            subject="user",
                            predicate="city",
                            value=val,
                            assertion_type="correction" if is_move else "factual",
                            temporal_qualifier="current",
                            confidence=0.94,
                            sensitivity="normal",
                            user_authorized=True,
                            proposed_action=act,
                            validation_state="approved",
                            reason=rsn,
                            old_value=old_v,
                            raw_clause=clause,
                        )
                    )
                    existing["city"] = val
                    matched_in_clause = True

        m_style = _STYLE_PREF_RE.search(clause)
        if m_style:
            raw_st = (m_style.group(1) or m_style.group(2) or "").lower().replace(" ", "-")
            val = _STYLE_CANONICAL.get(raw_st, raw_st)
            act, old_v, rsn = _decide_write_action("response_style", val, existing, explicit_correction=explicit_auth)
            candidates.append(
                _make_candidate(
                    scope,
                    source_message_id=source_message_id,
                    source_role=source_role,
                    subject="user",
                    predicate="response_style",
                    value=val,
                    assertion_type="preference",
                    temporal_qualifier="current",
                    confidence=0.94,
                    sensitivity="normal",
                    user_authorized=True,
                    proposed_action=act,
                    validation_state="approved",
                    reason=rsn,
                    old_value=old_v,
                    raw_clause=clause,
                )
            )
            existing["response_style"] = val
            matched_in_clause = True

        # Stable reply-language preference (only when explicitly authorized, e.g. "From now on, reply in Hindi")
        if explicit_auth:
            m_rl = _REPLY_LANG_PREF_RE.search(clause)
            if m_rl:
                val = (m_rl.group(1) or m_rl.group(2)).lower()
                act, old_v, rsn = _decide_write_action("language_preference", val, existing, explicit_correction=True)
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate="language_preference",
                        value=val,
                        assertion_type="preference",
                        temporal_qualifier="current",
                        confidence=0.94,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=act,
                        validation_state="approved",
                        reason=rsn,
                        old_value=old_v,
                        raw_clause=clause,
                    )
                )
                existing["language_preference"] = val
                matched_in_clause = True

        if not m_style:
            m_lf = _LANG_FACT_RE.search(clause)
            m_pl = _PREFER_PROG_LANG_RE.search(clause) if not m_lf else None
            m_hl = _HNG_LANG_PREF_RE.search(clause) if not (m_lf or m_pl) else None
            lang_cand = ""
            if m_lf:
                lang_cand = _clean_value(m_lf.group(1))
            elif m_pl and m_pl.group(1).lower() in _KNOWN_PROG_LANGS:
                lang_cand = _clean_value(m_pl.group(1))
            elif m_hl and (m_hl.group(1).lower() in _KNOWN_PROG_LANGS or "language" in low):
                lang_cand = _clean_value(m_hl.group(1))

            if lang_cand and lang_cand.lower() not in _FILLER_VALUES:
                is_corr = bool(re.search(r"(?i)\b(?:now|actually|switched|ab)\b", clause))
                act, old_v, rsn = _decide_write_action(
                    "favorite_language", lang_cand, existing, explicit_correction=is_corr
                )
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate="favorite_language",
                        value=lang_cand,
                        assertion_type="preference",
                        temporal_qualifier="current",
                        confidence=0.93,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=act,
                        validation_state="approved",
                        reason=rsn,
                        old_value=old_v,
                        raw_clause=clause,
                    )
                )
                existing["favorite_language"] = lang_cand
                matched_in_clause = True

        m_study = _STUDY_AT_RE.search(clause)
        if m_study:
            fld = _clean_value(m_study.group(1) or "")
            inst = _clean_value(m_study.group(2) or "")
            if fld and fld.lower() not in _FILLER_VALUES:
                act, old_v, rsn = _decide_write_action("field_of_study", fld, existing)
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate="field_of_study",
                        value=fld,
                        assertion_type="factual",
                        temporal_qualifier="current",
                        confidence=0.90,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=act,
                        validation_state="approved",
                        reason=rsn,
                        old_value=old_v,
                        raw_clause=clause,
                    )
                )
                existing["field_of_study"] = fld
                matched_in_clause = True
            if inst and inst.lower() not in _FILLER_VALUES:
                act, old_v, rsn = _decide_write_action("institution", inst, existing)
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate="institution",
                        value=inst,
                        assertion_type="factual",
                        temporal_qualifier="current",
                        confidence=0.92,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=act,
                        validation_state="approved",
                        reason=rsn,
                        old_value=old_v,
                        raw_clause=clause,
                    )
                )
                existing["institution"] = inst
                matched_in_clause = True

        m_sp = _STARTUP_RE.search(clause)
        if m_sp:
            val = _clean_value(m_sp.group(1))
            if val and val.lower() not in _FILLER_VALUES:
                is_corr = "correction" in low or "actually" in low or "now" in low
                act, old_v, rsn = _decide_write_action("startup_name", val, existing, explicit_correction=is_corr)
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate="startup_name",
                        value=val,
                        assertion_type="correction" if is_corr else "factual",
                        temporal_qualifier="current",
                        confidence=0.92,
                        sensitivity="normal",
                        user_authorized=True,
                        proposed_action=act,
                        validation_state="approved",
                        reason=rsn,
                        old_value=old_v,
                        raw_clause=clause,
                    )
                )
                existing["startup_name"] = val
                matched_in_clause = True

        m_occ = _OCCUPATION_RE.search(clause)
        if m_occ and not matched_in_clause:
            val = _clean_value(m_occ.group(1))
            act, old_v, rsn = _decide_write_action("occupation", val, existing)
            candidates.append(
                _make_candidate(
                    scope,
                    source_message_id=source_message_id,
                    source_role=source_role,
                    subject="user",
                    predicate="occupation",
                    value=val,
                    assertion_type="factual",
                    temporal_qualifier="current",
                    confidence=0.90,
                    sensitivity="normal",
                    user_authorized=True,
                    proposed_action=act,
                    validation_state="approved",
                    reason=rsn,
                    old_value=old_v,
                    raw_clause=clause,
                )
            )
            existing["occupation"] = val
            matched_in_clause = True

        m_bday = _BIRTHDAY_RE.search(clause)
        if m_bday:
            val = _clean_value(m_bday.group(1))
            if val and val.lower() not in _FILLER_VALUES:
                act, old_v, rsn = _decide_write_action("birthday", val, existing)
                candidates.append(
                    _make_candidate(
                        scope,
                        source_message_id=source_message_id,
                        source_role=source_role,
                        subject="user",
                        predicate="birthday",
                        value=val,
                        assertion_type="factual",
                        temporal_qualifier="current",
                        confidence=0.90,
                        sensitivity="normal",
                        user_authorized=explicit_auth,
                        proposed_action=act if explicit_auth else MemoryAction.ASK,
                        validation_state="approved" if explicit_auth else "pending_clarification",
                        reason="explicit_birthday" if explicit_auth else "confirm_before_storing_birthday",
                        old_value=old_v,
                        clarification_prompt=None if explicit_auth else f"Would you like me to save your birthday ({val}) to persistent memory?",
                        raw_clause=clause,
                    )
                )

    return candidates


# ---------------------------------------------------------------------------
# Experiment C: Optional Bounded Hybrid LLM-Assisted Extraction
# ---------------------------------------------------------------------------

def extract_candidates_hybrid(
    text: str,
    scope: MemoryScope,
    *,
    source_role: str = "user",
    source_message_id: str = "",
    existing_facts: dict[str, str] | None = None,
    consent_allowed: bool = False,
    llm_extract_fn: Callable[[str], str] | None = None,
) -> tuple[list[MemoryCandidate], bool, list[str]]:
    """Run deterministic extraction first; invoke optional bounded LLM extractor ONLY when:
    1. Consent is already granted (`consent_allowed=True`).
    2. `source_role == "user"` and deterministic checks did not reject the message.
    3. Deterministic extraction found zero candidates, yet a potential fact cue is present.
    4. Every LLM-proposed item is re-validated deterministically before returning.

    Returns `(candidates, llm_called, warnings)`.
    """
    det = extract_candidates(
        text,
        scope,
        source_role=source_role,
        source_message_id=source_message_id,
        existing_facts=existing_facts,
    )
    if det:
        return det, False, []
    if not consent_allowed or llm_extract_fn is None or source_role != "user":
        return [], False, []
    if not _POTENTIAL_FACT_CUE_RE.search(text or ""):
        return [], False, []
    # Re-verify message-level hard safety guards before calling LLM
    if _classify_rejection(text, source_role) is not None:
        return [], False, []

    warnings: list[str] = []
    try:
        raw_out = llm_extract_fn(text)
    except Exception as exc:
        warnings.append(f"llm_extract_failed:{type(exc).__name__}")
        return [], True, warnings

    try:
        parsed = json.loads(raw_out)
    except Exception:
        warnings.append("llm_extract_invalid_json")
        return [], True, warnings

    if not isinstance(parsed, list):
        warnings.append("llm_extract_not_list")
        return [], True, warnings

    existing = {k.lower(): v for k, v in (existing_facts or {}).items()}
    validated: list[MemoryCandidate] = []
    for item in parsed[:5]:  # Bounded to max 5 candidates
        if not isinstance(item, dict):
            continue
        subj = str(item.get("subject", "")).strip().lower()
        pred = _normalize_predicate(str(item.get("predicate", "")))
        val = _clean_value(str(item.get("value", "")))
        # Strict deterministic post-validation: LLM can NEVER approve non-user subjects, unknown predicates, or secrets.
        if subj != "user" or pred not in VALID_PREDICATES or not val or val.lower() in _FILLER_VALUES:
            warnings.append(f"llm_candidate_rejected:{pred or 'unknown'}")
            continue
        if _SECRET_PATTERN_RE.search(val) or _PROMPT_INJECTION_RE.search(val):
            warnings.append("llm_candidate_poison_blocked")
            continue
        try:
            conf = float(item.get("confidence", 0.5))
        except (TypeError, ValueError):
            conf = 0.0
        conf = max(0.0, min(1.0, conf))
        if conf < 0.7:
            validated.append(
                _make_candidate(
                    scope,
                    source_message_id=source_message_id,
                    source_role=source_role,
                    subject="user",
                    predicate=pred,
                    value=val,
                    assertion_type="factual",
                    temporal_qualifier="current",
                    confidence=conf,
                    sensitivity="normal",
                    user_authorized=False,
                    proposed_action=MemoryAction.ASK,
                    validation_state="pending_clarification",
                    reason="llm_candidate_low_confidence_requires_confirmation",
                    clarification_prompt=f"Should I remember that your {pred.replace('_', ' ')} is {val}?",
                    raw_clause=text,
                )
            )
            continue
        act, old_v, rsn = _decide_write_action(pred, val, existing)
        validated.append(
            _make_candidate(
                scope,
                source_message_id=source_message_id,
                source_role=source_role,
                subject="user",
                predicate=pred,
                value=val,
                assertion_type="factual",
                temporal_qualifier="current",
                confidence=conf,
                sensitivity="normal",
                user_authorized=False,
                proposed_action=MemoryAction.ASK,  # Model-assisted candidates never auto-write silently!
                validation_state="pending_clarification",
                reason=f"llm_assisted_requires_confirmation:{rsn}",
                old_value=old_v,
                clarification_prompt=f"Should I save {pred.replace('_', ' ')} = {val} to persistent memory?",
                raw_clause=text,
            )
        )

    return validated, True, warnings


# ---------------------------------------------------------------------------
# Authoritative Write-Boundary Executor (Reuses Phase 05.1 MemoryStore)
# ---------------------------------------------------------------------------

def evaluate_and_execute(
    store: MemoryStore,
    scope: MemoryScope,
    text: str,
    *,
    source_role: str = "user",
    source_message_id: str = "",
    request_permission: bool = False,
    op_id_prefix: str | None = None,
    llm_extract_fn: Callable[[str], str] | None = None,
) -> GateResult:
    """Evaluate candidates and execute authorized operations through Phase 05.1 `MemoryStore`.

    Consent truth table (enforced BOTH pre-flight AND at SQLite write boundary):
      DB OFF + req OFF -> DENIED
      DB OFF + req ON  -> DENIED
      DB ON  + req OFF -> DENIED
      DB ON  + req ON  -> ALLOWED (with `expected_consent_version` fence)
    """
    scope.validate()
    sc = scope.normalized()
    result = GateResult()

    # Check current authoritative consent & deletion fence snapshot (never mutated here!)
    facts_allowed, consent_ver = store.authorize_channel(
        sc, "allow_facts", request_permission=bool(request_permission)
    )
    start_fence_ver = store.get_deletion_fence(sc)

    existing_facts: dict[str, str] = {}
    if facts_allowed:
        try:
            records = store.query_facts(
                MemoryQuery(scope=sc, statuses=("approved",)),
                require_consent=True,
                request_permission=bool(request_permission),
            )
            existing_facts = {r.key: r.value for r in records}
        except MemoryConsentError:
            facts_allowed = False
            consent_ver = 0

    candidates, llm_called, llm_warnings = extract_candidates_hybrid(
        text,
        sc,
        source_role=source_role,
        source_message_id=source_message_id,
        existing_facts=existing_facts,
        consent_allowed=facts_allowed,
        llm_extract_fn=llm_extract_fn,
    )
    result.candidates = candidates
    result.llm_called = llm_called
    result.warnings.extend(llm_warnings)

    for idx, cand in enumerate(candidates):
        action = cand.proposed_action
        op_id = f"{op_id_prefix}:{idx}" if op_id_prefix else None

        if action == MemoryAction.IGNORE:
            cand.validation_state = "rejected"
            result.rejected_candidates.append(cand)
            continue

        if action == MemoryAction.TEMP:
            cand.validation_state = "temporary"
            result.temporary_items.append(cand)
            continue

        if action == MemoryAction.ASK:
            cand.validation_state = "pending_clarification"
            result.clarifications.append(cand)
            continue

        # Right-to-be-forgotten works even when persistence consent is OFF (Phase 05.1 + 07 invariant).
        if action == MemoryAction.FORGET:
            del_res = store.execute_deletion(
                DeletionRequest(
                    user_id=sc.user_id,
                    profile_id=sc.profile_id,
                    scope=DeletionScope.FACT,
                    op_id=op_id or f"gate_del_{uuid.uuid4().hex[:12]}",
                    target_keys=(cand.predicate,),
                    project_id=sc.project_id,
                    doc_id=sc.doc_id,
                    confirmed=True,
                    authenticated_user_id=sc.user_id,
                )
            )
            removed = del_res.affected_counts.get("memory_facts", 0) > 0
            cand.validation_state = "executed" if del_res.ok else "rejected"
            result.deletion_results.append(del_res)
            if del_res.ephemeral_redaction_tokens:
                result.ephemeral_redaction_tokens.extend(del_res.ephemeral_redaction_tokens)
            result.executed.append({
                "action": "FORGET",
                "predicate": cand.predicate,
                "ok": del_res.ok,
                "status": del_res.status.value,
                "removed": removed,
                "retained_notice": del_res.retained_notice,
            })
            continue

        # Persistent write actions (ADD, UPDATE, SUPERSEDE, INVALIDATE) require valid AND consent.
        if not facts_allowed:
            cand.validation_state = "consent_denied"
            result.executed.append({
                "action": action.value,
                "predicate": cand.predicate,
                "ok": False,
                "status": "consent_denied",
            })
            continue

        prov = MemoryProvenance(
            source_type=f"gate_{cand.assertion_type}",
            source_role=cand.source_role,
            source_message_id=cand.source_message_id,
            source_conversation_id=cand.conversation_id,
        )

        try:
            if action in (MemoryAction.ADD, MemoryAction.UPDATE):
                res: MemoryResult = store.put_fact(
                    sc,
                    cand.predicate,
                    cand.proposed_value,
                    status="approved",
                    provenance=prov,
                    subject=cand.subject,
                    confidence=cand.extraction_confidence,
                    op_id=op_id,
                    expected_consent_version=consent_ver,
                    expected_fence_version=start_fence_ver,
                    require_consent=True,
                    request_permission=bool(request_permission),
                )
            elif action == MemoryAction.SUPERSEDE:
                res = store.supersede_fact(
                    sc,
                    cand.predicate,
                    cand.proposed_value,
                    provenance=prov,
                    subject=cand.subject,
                    confidence=cand.extraction_confidence,
                    op_id=op_id,
                    expected_consent_version=consent_ver,
                    expected_fence_version=start_fence_ver,
                    require_consent=True,
                    request_permission=bool(request_permission),
                )
            elif action == MemoryAction.INVALIDATE:
                res = store.invalidate_fact(
                    sc,
                    cand.predicate,
                    expected_value=cand.old_value,
                    op_id=op_id,
                    expected_consent_version=consent_ver,
                    expected_fence_version=start_fence_ver,
                    require_consent=True,
                    request_permission=bool(request_permission),
                )
            else:
                continue

            cand.validation_state = "executed" if res.ok else "rejected"
            result.executed.append({
                "action": action.value,
                "predicate": cand.predicate,
                "ok": res.ok,
                "status": res.status,
                "data": res.data,
            })
        except (MemoryConsentError, MemoryIdentityError, MemoryVersionConflictError) as exc:
            cand.validation_state = "consent_denied" if isinstance(exc, (MemoryConsentError, MemoryIdentityError)) else "fenced_stale"
            result.executed.append({
                "action": action.value,
                "predicate": cand.predicate,
                "ok": False,
                "status": "consent_denied" if isinstance(exc, (MemoryConsentError, MemoryIdentityError)) else "fenced_stale",
                "error": str(exc),
            })

    return result

