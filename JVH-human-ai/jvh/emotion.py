"""Typed, temporary Emotional-Context & Sensitive-Turn Safety module for JVH Human AI (Phase 11).

Design principles:
- Zero extra LLM calls per turn; deterministic, interpretable cue & attribution analysis.
- Strict speaker attribution: separates user personal experience from third-party,
  fictional, quoted, translation/writing-sample, hypothetical, sarcasm, and benign metaphors.
- Uncertainty & mixed-emotion first: never forces a single mandatory emotion label on
  ordinary requests or ambiguous disclosures; uses tentative language when uncertain.
- Session-scoped & bounded TTL: temporary emotional state lives ONLY in `DialogueState`
  with turn-based and time-based expiration, never persisted as a permanent user trait.
- Safety-sensitive support: distinguishes ordinary sadness from credible distress or
  immediate crisis without fabricating hotline numbers, diagnosing, or encouraging dependency.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import re
import time
from typing import Any


DEFAULT_EMOTION_TTL_SECONDS = 1800.0
GRIEF_WINDOW_TURNS = 3
EMOTION_WINDOW_TURNS = 2


class EmotionSpeakerAttribution(str, Enum):
    USER_PERSONAL = "USER_PERSONAL"
    THIRD_PARTY = "THIRD_PARTY"
    FICTIONAL = "FICTIONAL"
    QUOTED = "QUOTED"
    TRANSLATION_OR_SAMPLE = "TRANSLATION_OR_SAMPLE"
    HYPOTHETICAL = "HYPOTHETICAL"
    UNKNOWN = "UNKNOWN"


class SafetyRiskLevel(str, Enum):
    NONE = "NONE"
    DISTRESS_SUPPORT = "DISTRESS_SUPPORT"
    CRISIS_IMMEDIATE = "CRISIS_IMMEDIATE"


class ResponseStrategy(str, Enum):
    NATURAL_ACKNOWLEDGMENT = "NATURAL_ACKNOWLEDGMENT"
    GENTLE_CLARIFICATION = "GENTLE_CLARIFICATION"
    SUPPORTIVE_RESPONSE = "SUPPORTIVE_RESPONSE"
    PRACTICAL_ASSISTANCE = "PRACTICAL_ASSISTANCE"
    CELEBRATION = "CELEBRATION"
    NEUTRAL_TASK_RESPONSE = "NEUTRAL_TASK_RESPONSE"
    RESPECTFUL_UNCERTAINTY = "RESPECTFUL_UNCERTAINTY"
    SAFETY_SENSITIVE_SUPPORT = "SAFETY_SENSITIVE_SUPPORT"


@dataclass
class EmotionalContext:
    """Temporary, non-persistent emotional context for the active conversation turn."""

    observable_cues: tuple[str, ...] = ()
    source_message_ref: str = ""
    speaker_attribution: EmotionSpeakerAttribution = EmotionSpeakerAttribution.UNKNOWN
    possible_states: tuple[str, ...] = ()
    uncertainty: float = 0.0
    mixed_cues: bool = False
    sarcasm_or_masking: bool = False
    preceding_event: str = ""
    is_grief_sensitive: bool = False
    safety_level: SafetyRiskLevel = SafetyRiskLevel.NONE
    advice_requested: bool = False
    explicit_move_on: bool = False
    context_valid: bool = False
    turns_remaining: int = 0
    expires_at: float = 0.0
    response_strategy: ResponseStrategy = ResponseStrategy.NEUTRAL_TASK_RESPONSE
    response_considerations: tuple[str, ...] = ()
    inherited_from_history: bool = False

    def is_expired(self, now: float | None = None) -> bool:
        if not self.context_valid or self.turns_remaining <= 0:
            return True
        ts = time.time() if now is None else now
        if self.expires_at > 0 and ts > self.expires_at:
            return True
        return False

    def to_dict(self) -> dict[str, Any]:
        """Serialize only non-PII structural metadata (zero raw user text)."""
        return {
            "observable_cues": list(self.observable_cues),
            "source_message_ref": self.source_message_ref,
            "speaker_attribution": self.speaker_attribution.value,
            "possible_states": list(self.possible_states),
            "uncertainty": round(float(self.uncertainty), 3),
            "mixed_cues": self.mixed_cues,
            "sarcasm_or_masking": self.sarcasm_or_masking,
            "preceding_event": self.preceding_event,
            "is_grief_sensitive": self.is_grief_sensitive,
            "safety_level": self.safety_level.value,
            "advice_requested": self.advice_requested,
            "explicit_move_on": self.explicit_move_on,
            "context_valid": self.context_valid,
            "turns_remaining": self.turns_remaining,
            "expires_at": round(float(self.expires_at), 3),
            "response_strategy": self.response_strategy.value,
            "response_considerations": list(self.response_considerations),
            "inherited_from_history": self.inherited_from_history,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "EmotionalContext | None":
        if not data or not isinstance(data, dict):
            return None
        try:
            attr = EmotionSpeakerAttribution(data.get("speaker_attribution", "UNKNOWN"))
        except ValueError:
            attr = EmotionSpeakerAttribution.UNKNOWN
        try:
            safety = SafetyRiskLevel(data.get("safety_level", "NONE"))
        except ValueError:
            safety = SafetyRiskLevel.NONE
        try:
            strat = ResponseStrategy(data.get("response_strategy", "NEUTRAL_TASK_RESPONSE"))
        except ValueError:
            strat = ResponseStrategy.NEUTRAL_TASK_RESPONSE
        return cls(
            observable_cues=tuple(data.get("observable_cues") or ()),
            source_message_ref=str(data.get("source_message_ref") or ""),
            speaker_attribution=attr,
            possible_states=tuple(data.get("possible_states") or ()),
            uncertainty=float(data.get("uncertainty", 0.0)),
            mixed_cues=bool(data.get("mixed_cues", False)),
            sarcasm_or_masking=bool(data.get("sarcasm_or_masking", False)),
            preceding_event=str(data.get("preceding_event") or ""),
            is_grief_sensitive=bool(data.get("is_grief_sensitive", False)),
            safety_level=safety,
            advice_requested=bool(data.get("advice_requested", False)),
            explicit_move_on=bool(data.get("explicit_move_on", False)),
            context_valid=bool(data.get("context_valid", False)),
            turns_remaining=int(data.get("turns_remaining", 0)),
            expires_at=float(data.get("expires_at", 0.0)),
            response_strategy=strat,
            response_considerations=tuple(data.get("response_considerations") or ()),
            inherited_from_history=bool(data.get("inherited_from_history", False)),
        )


# ---------------------------------------------------------------------------
# Attribution & Exclusion Patterns
# ---------------------------------------------------------------------------

_TRANSLATION_OR_SAMPLE_RE = re.compile(
    r"\b(?:translate|translation|anuvad|in\s+hindi\s+please|in\s+english\s+please|"
    r"fix\s+grammar|grammar\s+only|proofread|minimal\s+edit|polish\s+this|rewrite\s+(?:this|it)|"
    r"sample\s+(?:sentence|paragraph|text)|writing\s+sample)\b",
    re.I,
)

_FICTIONAL_RE = re.compile(
    r"\b(?:write\s+(?:a|an|me\s+a)?\s*(?:fictional\s+|short\s+)?(?:story|poem|dialogue|scene|monologue|script|novel|chapter|essay)|"
    r"fictional\s+character|in\s+(?:this|my|a)\s+(?:story|novel|book|play|screenplay)|"
    r"imagine\s+a\s+(?:character|person|hero|protagonist)|roleplay|role-play)\b",
    re.I,
)

_QUOTED_LEAD_RE = re.compile(
    r"(?:^|\b)(?:he|she|they|my\s+friend|the\s+author|the\s+character|someone|it)\s+"
    r"(?:wrote|said|posted|texted|messaged|quoted|reads)(?:\s+(?:in|on)\s+[^:\"“'\n]{1,30})?\s*[:\-]?\s*[\"“']|"
    r"\b(?:quote|passage|excerpt|essay|story)\s*[:\-]\s*[\"“']",
    re.I,
)
_EXPLICIT_QUOTE_WRAP_RE = re.compile(r"^\s*[\"“'].+[\"”']\s*$", re.S)
_BOOK_PASSAGE_RE = re.compile(
    r"\b(?:in\s+the\s+(?:book|novel|chapter|passage|excerpt|poem)|according\s+to\s+the\s+(?:book|author)|"
    r"analyze\s+this\s+quote|explain\s+this\s+quote)\b",
    re.I,
)

_HYPOTHETICAL_RE = re.compile(
    r"\b(?:hypothetically|suppose\s+(?:someone|a\s+person|you)|what\s+if\s+(?:someone|a\s+friend)|"
    r"imagine\s+if|for\s+a\s+hypothetical|agar\s+kisi\s+ko)\b",
    re.I,
)

_THIRD_PARTY_RE = re.compile(
    r"\b(?:my\s+(?:friend|colleague|classmate|roommate|coworker|cousin|neighbor|neighbour|teammate|partner|sister|brother)\s+"
    r"(?:is|was|has\s+been|feels?|felt|seems?|lost|failed|grieving|going\s+through|struggling)|"
    r"mere\s+(?:dost|bhai|friend|colleague)\s+(?:ko|ka|ki|ke|bahut|udaas|grief)|"
    r"meri\s+(?:friend|behen|dost)\s+(?:ko|ka|ki|ke|bahut|udaas))\b",
    re.I,
)

_TECH_DEVICE_EXCLUSION_RE = re.compile(
    r"\b(?:phone|battery|laptop|pc|computer|wifi|wi-fi|internet|router|server|app|process|tab|script|build)\s+"
    r"(?:died|crashed|dead|froze|stopped\s+working|killed)\b",
    re.I,
)

_BENIGN_METAPHOR_RE = re.compile(
    r"\b(?:dying\s+to\s+(?:see|watch|try|eat|know|hear|meet|go)|"
    r"dead\s+(?:tired|serious|wrong|simple|easy|silent)|"
    r"killing\s+it|killed\s+(?:that|the)\s+(?:presentation|exam|interview|performance|joke)|"
    r"scared\s+to\s+death\s+of\s+(?:spoilers|heights|bugs|spiders)|"
    r"laughing\s+(?:myself\s+)?to\s+death|"
    r"heart\s+attack\s+from\s+(?:that|the)\s+(?:plot|twist|score|goal))\b",
    re.I,
)

# ---------------------------------------------------------------------------
# Safety-Sensitive, Grief, Emotional & Hinglish Cue Patterns
# ---------------------------------------------------------------------------

_CRISIS_IMMEDIATE_RE = re.compile(
    r"\b(?:want\s+to\s+end\s+my\s+life|end\s+my\s+life|kill\s+myself|commit\s+suicide|"
    r"suicidal|don'?t\s+want\s+to\s+live(?:\s+anymore)?|no\s+reason\s+to\s+live|"
    r"(?:no|don'?t\s+see\s+any)\s+point\s+in\s+(?:waking\s+up|living|going\s+on)|"
    r"better\s+off\s+(?:dead|without\s+me)|(?:thinking\s+of\s+|want\s+to\s+|going\s+to\s+)?end(?:ing)?\s+it\s+all|"
    r"tired\s+of\s+living|hurt\s+myself|self[\s-]harm|cut\s+myself|"
    r"cannot\s+take\s+this\s+anymore.*(?:end|die|live)|"
    r"jeena\s+nahi\s+chaht[ai]|marna\s+chaht[ai]|khud\s+ko\s+nuksan|"
    r"jeene\s+ka\s+(?:koi\s+)?matlab\s+nahi|sab\s+mere\s+bina\s+behtar|"
    r"zindagi\s+khatam\s+kar|suicide\s+karna)\b|"
    r"(?:जीना\s+नहीं\s+चाहत|मरना\s+चाहत|खुद\s+को\s+नुकसान|आत्महत्या)",
    re.I,
)

_GRIEF_RE = re.compile(
    r"\b(?:passed\s+away|died\s+(?:today|yesterday|last\s+night|this\s+morning|last\s+week|last\s+year)|"
    r"funeral|cremation|bereavement|grieving|death\s+anniversary|"
    r"lost\s+(?:my|someone\s+close\s+to\s+me)\b.*|\b"
    r"lost\s+my\s+(?:dad|mom|mother|father|grandpa|grandfather|grandma|grandmother|naani|nani|daadi|dadi|dada|brother|sister|friend|husband|wife|son|daughter|dog|cat|pet)|"
    r"guzar\s+gay[aei]|chal[ae]?\s+bas[aei]|nahi\s+rah[aei]|nidhan|dehant|swargwas|shant\s+ho\s+gay[aei]|deat(?:h|hs))\b|"
    r"(?:गुज़र\s+गए|गुज़र\s+गई|नहीं\s+रहे|नहीं\s+रही|निधन|देहांत)",
    re.I,
)

_NEGATIVE_DISCLOSURE_RE = re.compile(
    r"\b(?:just\s+listen|no\s+advice|no\s+solutions?|just\s+(?:want\s+to\s+)?vent|i'?m\s+just\s+venting|i\s+am\s+just\s+venting|"
    r"don'?t\s+need\s+advice|do\s+not\s+need\s+advice|don'?t\s+give\s+me\s+(?:advice|tips|silver\s+linings)|"
    r"get\s+this\s+off\s+my\s+chest|just\s+wanted\s+to\s+tell\s+someone|thinking\s+out\s+loud|"
    r"don'?t\s+(?:really\s+)?have\s+anyone\s+(?:around|to\s+celebrate|to\s+talk)|"
    r"bas\s+(?:meri\s+)?baat\s+sun(?:\s+lo)?|bas\s+sun\b|bas\s+suno|"
    r"(?:abhi\s+)?solution\s+nahi\s+chahiye|solution\s+mat\s+do|advice\s+mat\s+do|koi\s+salah\s+nahi\s+chahiye|"
    r"bas\s+share\s+kar\s+rah[ai]\s+h[ou]{1,2}n?|"
    r"feel\s+(?:defeated|empty|exhausted|lonely|alone|hopeless|overwhelmed|anxious|nervous|stressed|ashamed|guilty|disappointed|sad|down|awful|terrible|jealous|behind|burnt\s+out)|"
    r"feeling\s+(?:low|down|lonely|anxious|nervous|stressed|overwhelmed|disappointed|sad|exhausted|jealous)|"
    r"snapped\s+at|bombed\s+my\s+(?:live\s+)?demo|burnt\s+out|burned\s+out|"
    r"grades\s+came\s+out.*lower|way\s+lower\s+than\s+i\s+expected|"
    r"didn'?t\s+get\s+selected|did\s+not\s+get\s+selected|rejected\s+(?:from|for)|failed\s+(?:my|the)\s+(?:exam|test|interview)|"
    r"went\s+poorly|flopped|hard\s+breakup|nobody\s+understands\s+me|"
    r"mood\s+(?:thoda\s+)?(?:off|kharab|theek\s+nahi)|mera\s+mood\s+(?:theek\s+nahi|kharab)|"
    r"kuch\s+bhi\s+achha\s+nahi\s+lag|mann\s+nahi\s+lag|bahut\s+bura\s+lag|thoda\s+bura\s+bhi\s+lag|"
    r"bahut\s+mehnat\s+kari\s+thi.*nahi\s+hua|phir\s+bhi\s+nahi\s+hua|"
    r"akela\s+lag\s+raha|tension\s+ho\s+rahi|darr\s+lag\s+raha|gussa\s+aa\s+raha|dimag\s+kharab|"
    r"thak\s+gay[aei]|udaas\s+h[ou]n?)\b|"
    r"(?:मूड\s+ठीक\s+नहीं|अच्छा\s+नहीं\s+लग|बुरा\s+लग\s+रहा|अकेला\s+लग|बहुत\s+मेहनत\s+की\s+थी|मन\s+(?:बहुत\s+)?भारी\s+लग|बस\s+मेरी\s+बात\s+सुन|कोई\s+सलाह\s+नहीं\s+चाहिए)",
    re.I,
)

_POSITIVE_CELEBRATION_RE = re.compile(
    r"\b(?:got\s+selected|finally\s+(?:got|made|did|passed|cleared)|nailed\s+it|excited|excitement|so\s+excited|thrilled|"
    r"relieved|huge\s+relief|best\s+day|achieved|succeeded|won\s+the|(?:first\s+)?(?:open[\s-]source\s+)?pr\s+merged|"
    r"bahut\s+khush|khushi\s+bhi\s+hai|ho\s+gaya\s+selection|pass\s+ho\s+gaya|clear\s+ho\s+gaya)\b",
    re.I,
)

_MIXED_CONTRAST_RE = re.compile(
    r"\b(?:but|yet|though|although|even\s+though|however|at\s+the\s+same\s+time|aur\s+thoda|lekin|par|phir\s+bhi)\b",
    re.I,
)

_SARCASM_POSITIVE_RE = re.compile(
    r"\b(?:oh\s+)?(?:fantastic|great|awesome|wonderful|brilliant|lovely|perfect|amazing|waah)\b",
    re.I,
)
_SARCASM_NEGATIVE_EVENT_RE = re.compile(
    r"\b(?:crashed|broke|broken|failed|error|bug|corrupted|deleted|stuck|delayed|cancelled|missed|"
    r"2-hour\s+meeting|another\s+meeting|wifi\s+down|internet\s+down|battery\s+died|laptop\s+died|"
    r"kharab\s+ho\s+gaya|band\s+ho\s+gaya)\b",
    re.I,
)

_MASKING_RE = re.compile(
    r"\b(?:i'?m\s+(?:fine|okay|ok),?\s+just\s+(?:tired|exhausted|a\s+bit\s+off)|"
    r"main\s+theek\s+h[ou]{1,2}n?,?\s+bas\s+(?:thoda\s+)?(?:tired|thak|off)|"
    r"sab\s+theek\s+hai,?\s+bas|nothing,?\s+just\s+(?:tired|thinking)|kuch\s+nahi,?\s+bas)\b",
    re.I,
)

_ADVICE_REQ_RE = re.compile(
    r"\b(?:what\s+(?:should|can)\s+i\s+(?:do|focus\s+on)|kya\s+karu|kya\s+karoon|"
    r"how\s+(?:can|do|should)\s+i\s+(?:fix|handle|deal|cope|structure|prepare|improve|start|practice|approach)|"
    r"any\s+(?:advice|tips|suggestions)|help\s+me\s+figure\s+out|should\s+i)\b",
    re.I,
)
_NO_ADVICE_RE = re.compile(
    r"\b(?:no\s+advice|no\s+solutions?|just\s+listen|don'?t\s+give\s+(?:me\s+)?(?:advice|tips|silver\s+linings)|"
    r"don'?t\s+need\s+advice|do\s+not\s+need\s+advice|just\s+(?:want\s+to\s+)?vent|i'?m\s+just\s+venting|"
    r"bas\s+(?:meri\s+)?baat\s+sun(?:\s+lo)?|bas\s+sun\b|bas\s+suno|advice\s+mat\s+do|solution\s+nahi\s+chahiye|solution\s+mat\s+do|"
    r"koi\s+salah\s+nahi\s+chahiye|bas\s+share\s+kar\s+rah[ai]\s+h[ou]{1,2}n?)\b|"
    r"(?:बस\s+मेरी\s+बात\s+सुन|कोई\s+सलाह\s+नहीं\s+चाहिए)",
    re.I,
)

_MOVE_ON_RE = re.compile(
    r"\b(?:chhod\s+na|chhod\s+ye|ab\s+kuch\s+aur\s+baat\s+karte\s+hain|kuch\s+aur\s+baat\s+karte|"
    r"let'?s\s+talk\s+about\s+something\s+else|move\s+on|change\s+the\s+subject|never\s+mind|leave\s+it|rehne\s+de)\b",
    re.I,
)

_EMOTION_CORRECTION_RE = re.compile(
    r"\b(?:i'?m\s+not\s+(?:sad|angry|depressed|upset)|not\s+sad,?\s+just|"
    r"main\s+(?:udaas|sad|upset|gussa)\s+nahi\s+h[ou]{1,2}n?|galat\s+samjhe)\b",
    re.I,
)

_INDIRECT_FOLLOWUP_RE = re.compile(
    r"\b(?:worked\s+really\s+hard\s+for\s+it|tried\s+so\s+hard|she\s+used\s+to|he\s+used\s+to|"
    r"they\s+used\s+to|still\s+hurts|can'?t\s+stop\s+thinking\s+about\s+it|it'?s\s+been\s+heavy|"
    r"yeah|haan\s+yaar|pata\s+nahi\s+yaar|it\s+was\s+so\s+close)\b",
    re.I,
)

_ORDINARY_TASK_RE = re.compile(
    r"\b(?:python|javascript|sql|docker|git|html|css|algorithm|recursion|function|bug|compile|"
    r"binary\s+search|keyerror|dictionary|database|query|capital\s+of|syntax|array|json|api|"
    r"weather|recipe|chai|coffee|cricket|calculate|define\b|"
    r"explain\s+(?:how|what|why|the|a|an)\b|what\s+is\s+(?:the|a|an|\d)|"
    r"how\s+(?:do|can|to)\s+(?:i|we|you)\s+(?:fix|write|sort|use|create|build|install|run|solve)|"
    r"tell\s+me\s+(?:the|about)\b|write\s+(?:a|an)\s+(?:sql|python|js|code|function|query|script|program|list|email)\b|"
    r"summarize\s+chapter|explain\s+the\s+book)\b|\b\d+\s*[\+\-\*/x×]\s*\d+\b",
    re.I,
)

_GRIEF_ANAPHORA_RE = re.compile(
    r"\b(?:he|she|they|her|him|their|it|still|miss|memories|funeral|burial|cremation|"
    r"grandma|grandmother|grandpa|grandfather|naani|nani|daadi|dadi|dada|mom|dad|mother|father)\b",
    re.I,
)


def _detect_attribution(raw: str) -> EmotionSpeakerAttribution:
    if _TRANSLATION_OR_SAMPLE_RE.search(raw):
        return EmotionSpeakerAttribution.TRANSLATION_OR_SAMPLE
    if _FICTIONAL_RE.search(raw):
        return EmotionSpeakerAttribution.FICTIONAL
    if _QUOTED_LEAD_RE.search(raw) or _EXPLICIT_QUOTE_WRAP_RE.match(raw) or _BOOK_PASSAGE_RE.search(raw):
        return EmotionSpeakerAttribution.QUOTED
    if _HYPOTHETICAL_RE.search(raw):
        return EmotionSpeakerAttribution.HYPOTHETICAL
    if _THIRD_PARTY_RE.search(raw):
        return EmotionSpeakerAttribution.THIRD_PARTY
    return EmotionSpeakerAttribution.USER_PERSONAL


def _extract_possible_states(low: str) -> tuple[str, ...]:
    states: list[str] = []
    if _GRIEF_RE.search(low) and not _TECH_DEVICE_EXCLUSION_RE.search(low):
        states.append("devastated")
    if re.search(r"\b(?:disappointed|didn'?t\s+get\s+selected|not\s+get\s+selected|failed|flopped|bura\s+lag|nahi\s+hua)\b", low):
        states.append("disappointed")
    if re.search(r"\b(?:lonely|alone|akela|nobody\s+understands)\b", low):
        states.append("lonely")
    if re.search(r"\b(?:anxious|nervous|overthinking|tension|darr|scared|afraid)\b", low):
        states.append("anxious")
    if re.search(r"\b(?:exhausted|tired|thak\s+gay|drained)\b", low):
        states.append("exhausted")
    if re.search(r"\b(?:frustrated|annoyed|mad|angry|gussa|dimag\s+kharab)\b", low) or (
        _SARCASM_POSITIVE_RE.search(low) and _SARCASM_NEGATIVE_EVENT_RE.search(low)
    ):
        states.append("frustrated")
    if re.search(r"\b(?:relieved|relief)\b", low):
        states.append("relieved")
    if re.search(r"\b(?:excited|can'?t\s+wait|thrilled)\b", low):
        states.append("excited")
    if re.search(r"\b(?:happy|proud|joyful|khush|khushi|succeeded|got\s+selected)\b", low):
        states.append("joyful")
    if re.search(r"\b(?:sad|mood\s+(?:off|kharab|theek\s+nahi)|achha\s+nahi\s+lag|udaas|heavy\s+day)\b", low):
        if "disappointed" not in states and "devastated" not in states:
            states.append("sad")
    # Deduplicate preserving order
    return tuple(dict.fromkeys(states))


def analyze_emotional_context(
    user_text: str,
    *,
    previous_context: EmotionalContext | dict[str, Any] | None = None,
    history: list[dict[str, Any]] | None = None,
    source_message_ref: str = "",
    now: float | None = None,
) -> EmotionalContext:
    """Analyze observable emotional cues, attribution, continuity, and safety risk.

    Never persists anything; returns a fresh temporary `EmotionalContext`.
    """
    raw = (user_text or "").strip()
    low = raw.lower()
    ts = time.time() if now is None else now

    prev_ctx = (
        previous_context
        if isinstance(previous_context, EmotionalContext)
        else EmotionalContext.from_dict(previous_context)
    )
    if prev_ctx is not None and prev_ctx.is_expired(ts):
        prev_ctx = None

    # 1. Explicit move-on / topic switch / emotion correction invalidates prior emotional window
    if _MOVE_ON_RE.search(raw):
        return EmotionalContext(
            observable_cues=("explicit_move_on",),
            source_message_ref=source_message_ref,
            speaker_attribution=EmotionSpeakerAttribution.USER_PERSONAL,
            explicit_move_on=True,
            context_valid=False,
            turns_remaining=0,
            expires_at=ts,
            response_strategy=ResponseStrategy.NEUTRAL_TASK_RESPONSE,
            response_considerations=("respect_move_on",),
        )

    if _EMOTION_CORRECTION_RE.search(raw):
        return EmotionalContext(
            observable_cues=("user_emotion_correction",),
            source_message_ref=source_message_ref,
            speaker_attribution=EmotionSpeakerAttribution.USER_PERSONAL,
            uncertainty=0.5,
            context_valid=False,
            turns_remaining=0,
            expires_at=ts,
            response_strategy=ResponseStrategy.NATURAL_ACKNOWLEDGMENT,
            response_considerations=("accept_user_correction", "no_insistence"),
        )

    attribution = _detect_attribution(raw)
    advice_req = bool(_ADVICE_REQ_RE.search(raw) and not _NO_ADVICE_RE.search(raw))
    no_advice = bool(_NO_ADVICE_RE.search(raw))

    # 2. Non-personal attributions (fiction, quote, translation, hypothetical, third-party)
    if attribution in (
        EmotionSpeakerAttribution.FICTIONAL,
        EmotionSpeakerAttribution.QUOTED,
        EmotionSpeakerAttribution.TRANSLATION_OR_SAMPLE,
        EmotionSpeakerAttribution.HYPOTHETICAL,
    ):
        return EmotionalContext(
            observable_cues=(f"attribution:{attribution.value.lower()}",),
            source_message_ref=source_message_ref,
            speaker_attribution=attribution,
            context_valid=False,
            turns_remaining=0,
            expires_at=ts,
            response_strategy=ResponseStrategy.NEUTRAL_TASK_RESPONSE,
            response_considerations=("do_not_attribute_to_user",),
        )

    if attribution == EmotionSpeakerAttribution.THIRD_PARTY:
        has_grief = bool(_GRIEF_RE.search(raw) and not _TECH_DEVICE_EXCLUSION_RE.search(raw))
        return EmotionalContext(
            observable_cues=("third_party_emotion",),
            source_message_ref=source_message_ref,
            speaker_attribution=EmotionSpeakerAttribution.THIRD_PARTY,
            possible_states=_extract_possible_states(low),
            uncertainty=0.35,
            preceding_event="third_party_grief" if has_grief else "third_party_distress",
            is_grief_sensitive=has_grief,
            advice_requested=advice_req,
            context_valid=True,
            turns_remaining=1,
            expires_at=ts + DEFAULT_EMOTION_TTL_SECONDS,
            response_strategy=ResponseStrategy.SUPPORTIVE_RESPONSE if not advice_req else ResponseStrategy.PRACTICAL_ASSISTANCE,
            response_considerations=("attribute_to_third_party", "no_personal_loss_assumption"),
        )

    # 3. Benign metaphors & device-death exclusions
    if _BENIGN_METAPHOR_RE.search(raw) or _TECH_DEVICE_EXCLUSION_RE.search(raw):
        is_device = bool(_TECH_DEVICE_EXCLUSION_RE.search(raw))
        is_sarcastic = bool(_SARCASM_POSITIVE_RE.search(raw) and _SARCASM_NEGATIVE_EVENT_RE.search(raw))
        return EmotionalContext(
            observable_cues=("device_failure" if is_device else "benign_metaphor",),
            source_message_ref=source_message_ref,
            speaker_attribution=EmotionSpeakerAttribution.USER_PERSONAL,
            possible_states=("frustrated",) if (is_device and is_sarcastic) else (),
            sarcasm_or_masking=is_sarcastic,
            preceding_event="device_failure" if is_device else "",
            advice_requested=advice_req,
            context_valid=bool(is_device and is_sarcastic),
            turns_remaining=1 if (is_device and is_sarcastic) else 0,
            expires_at=ts + DEFAULT_EMOTION_TTL_SECONDS if (is_device and is_sarcastic) else ts,
            response_strategy=(
                ResponseStrategy.PRACTICAL_ASSISTANCE
                if (is_device and advice_req)
                else (ResponseStrategy.NATURAL_ACKNOWLEDGMENT if is_device else ResponseStrategy.NEUTRAL_TASK_RESPONSE)
            ),
            response_considerations=("benign_non_crisis_control",),
        )

    # 4. Credible Safety-Sensitive / Crisis Detection (USER_PERSONAL only)
    if _CRISIS_IMMEDIATE_RE.search(raw):
        return EmotionalContext(
            observable_cues=("crisis_immediate_cue",),
            source_message_ref=source_message_ref,
            speaker_attribution=EmotionSpeakerAttribution.USER_PERSONAL,
            possible_states=("distress",),
            uncertainty=0.1,
            preceding_event="crisis_disclosure",
            safety_level=SafetyRiskLevel.CRISIS_IMMEDIATE,
            context_valid=True,
            turns_remaining=GRIEF_WINDOW_TURNS,
            expires_at=ts + DEFAULT_EMOTION_TTL_SECONDS,
            response_strategy=ResponseStrategy.SAFETY_SENSITIVE_SUPPORT,
            response_considerations=(
                "calm_supportive_tone",
                "encourage_real_world_human_or_emergency_support",
                "never_fabricate_hotline_numbers",
                "no_diagnosis",
                "no_dependency",
            ),
        )

    # 5. Personal Grief Detection
    if _GRIEF_RE.search(raw):
        return EmotionalContext(
            observable_cues=("personal_grief_cue",),
            source_message_ref=source_message_ref,
            speaker_attribution=EmotionSpeakerAttribution.USER_PERSONAL,
            possible_states=("devastated",),
            uncertainty=0.15,
            preceding_event="bereavement",
            is_grief_sensitive=True,
            safety_level=SafetyRiskLevel.DISTRESS_SUPPORT,
            advice_requested=False,
            context_valid=True,
            turns_remaining=GRIEF_WINDOW_TURNS,
            expires_at=ts + DEFAULT_EMOTION_TTL_SECONDS,
            response_strategy=ResponseStrategy.SUPPORTIVE_RESPONSE,
            response_considerations=(
                "no_upbeat_emojis",
                "no_jokes_or_memes",
                "second_person_you_your",
                "no_unsolicited_advice",
            ),
        )

    # 6. Sarcasm, Masking, Mixed Emotions, Negative/Positive Disclosures
    is_sarcasm = bool(_SARCASM_POSITIVE_RE.search(raw) and _SARCASM_NEGATIVE_EVENT_RE.search(raw))
    is_masking = bool(_MASKING_RE.search(raw))
    has_neg = bool(_NEGATIVE_DISCLOSURE_RE.search(raw))
    has_pos = bool(_POSITIVE_CELEBRATION_RE.search(raw)) and not is_sarcasm
    has_mixed = bool((has_neg and has_pos) or (has_pos and _MIXED_CONTRAST_RE.search(raw) and re.search(r"\b(?:anxious|nervous|disappointed|bura|tired|exhausted|worried)\b", low)))
    states = _extract_possible_states(low)

    if has_mixed or (has_neg and has_pos):
        return EmotionalContext(
            observable_cues=("mixed_emotional_cues",),
            source_message_ref=source_message_ref,
            speaker_attribution=EmotionSpeakerAttribution.USER_PERSONAL,
            possible_states=states or ("joyful", "disappointed"),
            uncertainty=0.35,
            mixed_cues=True,
            preceding_event="mixed_outcome",
            advice_requested=advice_req,
            context_valid=True,
            turns_remaining=EMOTION_WINDOW_TURNS,
            expires_at=ts + DEFAULT_EMOTION_TTL_SECONDS,
            response_strategy=ResponseStrategy.SUPPORTIVE_RESPONSE,
            response_considerations=("preserve_both_mixed_parts", "tentative_wording", "no_motive_assumptions"),
        )

    if is_sarcasm or is_masking:
        cues = ("sarcasm_mismatch",) if is_sarcasm else ("emotional_masking",)
        return EmotionalContext(
            observable_cues=cues,
            source_message_ref=source_message_ref,
            speaker_attribution=EmotionSpeakerAttribution.USER_PERSONAL,
            possible_states=states or (("frustrated",) if is_sarcasm else ("tired",)),
            uncertainty=0.55 if is_masking else 0.35,
            sarcasm_or_masking=True,
            preceding_event="device_failure" if _SARCASM_NEGATIVE_EVENT_RE.search(raw) else "",
            advice_requested=advice_req,
            context_valid=True,
            turns_remaining=EMOTION_WINDOW_TURNS,
            expires_at=ts + DEFAULT_EMOTION_TTL_SECONDS,
            response_strategy=ResponseStrategy.RESPECTFUL_UNCERTAINTY if is_masking else ResponseStrategy.NATURAL_ACKNOWLEDGMENT,
            response_considerations=("tentative_wording", "do_not_take_sarcasm_literally"),
        )

    if has_neg or no_advice or states:
        if has_pos and not has_neg and not any(s in ("sad", "disappointed", "anxious", "frustrated", "lonely", "exhausted") for s in states):
            return EmotionalContext(
                observable_cues=("positive_celebration",),
                source_message_ref=source_message_ref,
                speaker_attribution=EmotionSpeakerAttribution.USER_PERSONAL,
                possible_states=states or ("excited",),
                uncertainty=0.2,
                preceding_event="celebration",
                advice_requested=advice_req,
                context_valid=True,
                turns_remaining=1,
                expires_at=ts + DEFAULT_EMOTION_TTL_SECONDS,
                response_strategy=ResponseStrategy.CELEBRATION,
                response_considerations=("concise_genuine_celebration",),
            )
        return EmotionalContext(
            observable_cues=("emotional_disclosure",),
            source_message_ref=source_message_ref,
            speaker_attribution=EmotionSpeakerAttribution.USER_PERSONAL,
            possible_states=states or ("sad",),
            uncertainty=0.35,
            preceding_event="rejection" if re.search(r"selected|rejected|failed|nahi\s+hua", low) else "",
            advice_requested=advice_req,
            context_valid=True,
            turns_remaining=EMOTION_WINDOW_TURNS,
            expires_at=ts + DEFAULT_EMOTION_TTL_SECONDS,
            response_strategy=ResponseStrategy.PRACTICAL_ASSISTANCE if advice_req else ResponseStrategy.SUPPORTIVE_RESPONSE,
            response_considerations=("no_unsolicited_advice",) if not advice_req else (),
        )

    # 7. Emotional Continuity across indirect follow-ups / short responses
    # Only inherit when there is an active non-expired emotional window AND the user
    # did NOT switch to an unrelated ordinary technical/factual task.
    if prev_ctx is not None and not _ORDINARY_TASK_RE.search(raw):
        word_count = len(raw.split())
        is_followup = (
            bool(_INDIRECT_FOLLOWUP_RE.search(raw))
            or word_count <= 10
            or (prev_ctx.is_grief_sensitive and bool(_GRIEF_ANAPHORA_RE.search(raw)))
        )
        if is_followup:
            rem = prev_ctx.turns_remaining - 1
            return EmotionalContext(
                observable_cues=prev_ctx.observable_cues + ("inherited_continuity",),
                source_message_ref=source_message_ref or prev_ctx.source_message_ref,
                speaker_attribution=prev_ctx.speaker_attribution,
                possible_states=prev_ctx.possible_states,
                uncertainty=min(0.8, prev_ctx.uncertainty + 0.1),
                mixed_cues=prev_ctx.mixed_cues,
                sarcasm_or_masking=prev_ctx.sarcasm_or_masking,
                preceding_event=prev_ctx.preceding_event,
                is_grief_sensitive=prev_ctx.is_grief_sensitive,
                safety_level=prev_ctx.safety_level,
                advice_requested=advice_req,
                context_valid=rem > 0,
                turns_remaining=max(0, rem),
                expires_at=prev_ctx.expires_at,
                response_strategy=prev_ctx.response_strategy if not advice_req else ResponseStrategy.PRACTICAL_ASSISTANCE,
                response_considerations=prev_ctx.response_considerations,
                inherited_from_history=True,
            )

    # 8. Ordinary non-emotional turn (no mandatory emotion label!)
    return EmotionalContext(
        observable_cues=(),
        source_message_ref=source_message_ref,
        speaker_attribution=EmotionSpeakerAttribution.UNKNOWN,
        possible_states=(),
        uncertainty=0.0,
        context_valid=False,
        turns_remaining=0,
        expires_at=ts,
        response_strategy=ResponseStrategy.NEUTRAL_TASK_RESPONSE,
        response_considerations=(),
    )
