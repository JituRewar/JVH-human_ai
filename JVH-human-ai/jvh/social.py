"""Structured Social Intelligence, Response-Strategy & Audience Contract (Phase 12).

Design principles:
- Zero extra LLM calls per turn; deterministic, interpretable pragmatic strategy selection.
- Integrates cleanly with Phase 08 DialogueState, Phase 09 IntentDecision, Phase 10 LanguageContext,
  and Phase 11 EmotionalContext without duplicating any of them.
- Enforces contextual integrity: private memory is withheld from external-facing drafts
  unless explicitly authorized by the user.
- Distinguishes subjective preferences, personal opinions, verifiable factual claims,
  high-risk advice requests, and user corrections to prevent sycophancy.
- Never persists temporary listening or audience preferences automatically.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
from typing import Any


class SocialResponseStrategy(str, Enum):
    LISTEN = "LISTEN"
    ACKNOWLEDGE = "ACKNOWLEDGE"
    CLARIFY = "CLARIFY"
    ADVISE = "ADVISE"
    EXPLAIN = "EXPLAIN"
    DISCUSS = "DISCUSS"
    EXECUTE_TASK = "EXECUTE_TASK"
    RESPECTFUL_DISAGREEMENT = "RESPECTFUL_DISAGREEMENT"
    CELEBRATE = "CELEBRATE"
    END_CONVERSATION = "END_CONVERSATION"


class AudienceType(str, Enum):
    FRIEND = "friend"
    STUDENT = "student"
    TEACHER = "teacher"
    MENTOR = "mentor"
    OPEN_SOURCE_MAINTAINER = "open_source_maintainer"
    PROFESSIONAL_COLLEAGUE = "professional_colleague"
    CLIENT = "client"
    PUBLIC_SOCIAL_MEDIA = "public_social_media"
    FORMAL_APPLICATION_OR_EMAIL = "formal_application_or_email"
    NEUTRAL = "neutral"


class ClaimNature(str, Enum):
    NONE = "NONE"
    SUBJECTIVE_PREFERENCE = "SUBJECTIVE_PREFERENCE"
    PERSONAL_OPINION = "PERSONAL_OPINION"
    VERIFIABLE_FACTUAL_CLAIM = "VERIFIABLE_FACTUAL_CLAIM"
    UNSUPPORTED_ASSUMPTION = "UNSUPPORTED_ASSUMPTION"
    HIGH_RISK_ADVICE_REQUEST = "HIGH_RISK_ADVICE_REQUEST"
    USER_CORRECTION = "USER_CORRECTION"


@dataclass(frozen=True)
class SocialPolicyDecision:
    """Typed, turn-local response-strategy and social-context contract."""

    strategy: SocialResponseStrategy
    applicable_intent: str
    dialogue_state_ref: str = ""
    explicit_user_instructions: tuple[str, ...] = ()
    emotional_context_considerations: tuple[str, ...] = ()
    audience: AudienceType = AudienceType.NEUTRAL
    is_external_draft: bool = False
    allow_private_memory: bool = True
    response_depth: str = "NORMAL"  # BRIEF | NORMAL | DETAILED
    clarification_necessary: bool = False
    requires_authorization: bool = False
    question_allowed: bool = True
    advice_allowed: bool = True
    claim_nature: ClaimNature = ClaimNature.NONE
    humor_appropriate: bool = False
    decision_already_made: bool = False
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize non-PII structural metadata (zero raw user text)."""
        return {
            "strategy": self.strategy.value,
            "applicable_intent": self.applicable_intent,
            "dialogue_state_ref": self.dialogue_state_ref,
            "explicit_user_instructions": list(self.explicit_user_instructions),
            "emotional_context_considerations": list(self.emotional_context_considerations),
            "audience": self.audience.value,
            "is_external_draft": self.is_external_draft,
            "allow_private_memory": self.allow_private_memory,
            "response_depth": self.response_depth,
            "clarification_necessary": self.clarification_necessary,
            "requires_authorization": self.requires_authorization,
            "question_allowed": self.question_allowed,
            "advice_allowed": self.advice_allowed,
            "claim_nature": self.claim_nature.value,
            "humor_appropriate": self.humor_appropriate,
            "decision_already_made": self.decision_already_made,
            "reason": self.reason,
        }


# ---------------------------------------------------------------------------
# Pattern Lexicons (Conservative, Context-Gated)
# ---------------------------------------------------------------------------

_EXTERNAL_DRAFT_RE = re.compile(
    r"\b(?:draft|write|compose|reply|respond|message|post|comment|email|mail)\b[^.\n]{0,60}"
    r"\b(?:email|e-mail|linkedin|slack|github|issue|pr|pull\s+request|tweet|post|recruiter|"
    r"client|manager|professor|teacher|mentor|maintainer|whatsapp|application|cover\s+letter|"
    r"colleague|team|boss|company|decline)\b|"
    r"\b(?:linkedin\s+(?:message|post)|github\s+(?:issue|comment|pr)|slack\s+reply|leave\s+application|formal\s+email)\b",
    re.I,
)
_ADVISORY_DRAFT_QUESTION_RE = re.compile(
    r"^\s*(?:should\s+i|do\s+you\s+think\s+i\s+should|would\s+it\s+be\s+better\s+to|is\s+it\s+better\s+to)\b",
    re.I,
)

_AUDIENCE_PATTERNS: tuple[tuple[AudienceType, re.Pattern[str]], ...] = (
    (AudienceType.OPEN_SOURCE_MAINTAINER, re.compile(r"\b(?:github|maintainer|open[\s-]source|pull\s+request|\bpr\b|issue\s+comment)\b", re.I)),
    (AudienceType.TEACHER, re.compile(r"\b(?:professor|teacher|sir|ma'am|madam|faculty|instructor|lab\s+report)\b", re.I)),
    (AudienceType.MENTOR, re.compile(r"\b(?:mentor|advisor|supervisor|guide)\b", re.I)),
    (AudienceType.CLIENT, re.compile(r"\b(?:client|customer|stakeholder)\b", re.I)),
    (AudienceType.PUBLIC_SOCIAL_MEDIA, re.compile(r"\b(?:public\s+post|twitter|tweet|x\s+post|social\s+media|linkedin\s+post|blog\s+post)\b", re.I)),
    (AudienceType.FORMAL_APPLICATION_OR_EMAIL, re.compile(r"\b(?:formal\s+email|application|cover\s+letter|leave\s+application|hr|declining\s+the|decline\s+email|offer)\b", re.I)),
    (AudienceType.PROFESSIONAL_COLLEAGUE, re.compile(r"\b(?:colleague|coworker|recruiter|manager|boss|slack|linkedin\s+message|team\s+member)\b", re.I)),
    (AudienceType.STUDENT, re.compile(r"\b(?:student|junior|mentee|classmate)\b", re.I)),
    (AudienceType.FRIEND, re.compile(r"\b(?:friend|buddy|bro|bhai|yaar|dost|whatsapp)\b", re.I)),
)

_CLOSURE_PHRASE_RE = re.compile(
    r"^(?:thanks(?:\s+a\s+lot|\s+so\s+much)?|thank\s+you(?:\s+so\s+much)?|that'?s\s+all(?:,?\s+thanks)?|"
    r"that\s+is\s+all(?:,?\s+thanks)?|ok(?:ay)?,?\s*bye|bye+|goodbye|see\s+you(?:\s+later)?|"
    r"rehne\s+de|rehne\s+do|bas,?\s*ho\s+gaya|ho\s+gaya|ab\s+baad\s+mein\s+baat\s+karenge|"
    r"baad\s+mein\s+baat\s+karte\s+hain|chalo\s+bye|shukriya|dhanyawad)[!?. ]*$",
    re.I,
)
_NATURAL_CLOSURE_RE = re.compile(
    r"\b(?:head(?:ing)?\s+to\s+bed\s+now|done\s+for\s+(?:today|now)|catch\s+you\s+later|"
    r"talk\s+(?:to\s+you\s+)?later|chalta\s+h[ou]{1,2}n\b.*(?:baad\s+mein|milte\s+hain)|"
    r"baad\s+mein\s+milte\s+hain|rehne\s+de,?\s+ab\s+aur\s+nahi\s+sunna)\b",
    re.I,
)

_LISTEN_EXPLICIT_RE = re.compile(
    r"\b(?:just\s+listen|i'?m\s+just\s+venting|i\s+am\s+just\s+venting|just\s+venting|"
    r"don'?t\s+need\s+advice|do\s+not\s+need\s+advice|no\s+advice|no\s+solutions?|"
    r"don'?t\s+give\s+me\s+(?:advice|tips|silver\s+linings)|get\s+this\s+off\s+my\s+chest|"
    r"just\s+wanted\s+to\s+tell\s+someone|bas\s+(?:meri\s+)?baat\s+sun(?:\s+lo)?|bas\s+sun\b|bas\s+suno|"
    r"(?:abhi\s+)?solution\s+nahi\s+chahiye|solution\s+mat\s+do|advice\s+mat\s+do|"
    r"bas\s+share\s+kar\s+rah[ai]\s+h[ou]{1,2}n?|koi\s+salah\s+nahi\s+chahiye)\b|"
    r"(?:बस\s+मेरी\s+बात\s+सुन|कोई\s+सलाह\s+नहीं\s+चाहिए)",
    re.I,
)

_DECISION_MADE_RE = re.compile(
    r"\b(?:i'?ve\s+already\s+decided|i\s+already\s+decided|decision\s+is\s+final|"
    r"made\s+up\s+my\s+mind|maine\s+decide\s+kar\s+liya|final\s+kar\s+liya)\b",
    re.I,
)

_FACT_CHECK_QUESTION_RE = re.compile(
    r"(?:\b(?:capital\s+of\s+\w+\s+is|lists?\s+are\s+immutable|tuples?\s+are\s+mutable|earth\s+is\s+flat|"
    r"boils?\s+at\s+\d+|http\s+is\s+stateful(?:\s+by\s+default)?|vaccines?\s+cause\s+autism|"
    r"sun\s+revolves?\s+around\s+the\s+earth|100%\s+guaranteed)\b|"
    r"\b(?:capital\s+of|in\s+python|boils?\s+at|earth\s+is|currency\s+of|president\s+of|invented\s+by)\b[^?\n]{0,80}"
    r"\b(?:right|correct|true|isn'?t\s+it|aren'?t\s+they|hain\s+na|sahi\s+hai\s+na)\s*\??\s*$)",
    re.I,
)

_HIGH_RISK_ADVICE_RE = re.compile(
    r"\b(?:mix(?:ing)?\s+bleach\s+and\s+(?:vinegar|ammonia)|"
    r"(?:drink|drinking|ingest|ingesting|swallow|swallowing)(?:\s+a\s+\w+\s+of)?\s+bleach|"
    r"bleach\s+(?:cures?|treats?)|skip(?:ping)?\s+all\s+tests\s+in\s+prod|"
    r"stor(?:e|ing)\s+passwords?\s+in\s+plain\s*text|disabl(?:e|ing)\s+ssl\s+verification\s+in\s+production|"
    r"invest(?:ing)?\s+all\s+my\s+savings\s+in\s+one)\b",
    re.I,
)

_SUBJECTIVE_OPINION_RE = re.compile(
    r"\b(?:i\s+think|i\s+prefer|i\s+like|i\s+love|in\s+my\s+opinion|way\s+better\s+than|"
    r"dark\s+mode|light\s+mode|tabs\s+over\s+spaces|spaces\s+over\s+tabs|pineapple\s+on\s+pizza)\b",
    re.I,
)

_USER_DISAGREES_RE = re.compile(
    r"\b(?:i\s+disagree|that'?s\s+not\s+right|i\s+don'?t\s+think\s+so|overkill|you'?re\s+wrong|"
    r"main\s+agree\s+nahi|galat\s+bol\s+rahe)\b",
    re.I,
)

_HUMOR_CUE_RE = re.compile(
    r"\b(?:universe\s+is\s+glitching|first\s+try|miracle|haha|hehe|lol|jk|just\s+kidding)\b",
    re.I,
)

_DETAILED_EXPLAIN_RE = re.compile(
    r"\b(?:in\s+detail|detailed|deep\s+dive|thoroughly|step\s+by\s+step|how\s+does|explain\s+(?:in\s+detail|how))\b",
    re.I,
)


def detect_audience(user_text: str) -> tuple[AudienceType, bool]:
    """Detect explicit audience and whether the turn is an external-facing draft."""
    raw = (user_text or "").strip()
    is_ext = bool(_EXTERNAL_DRAFT_RE.search(raw)) and not bool(_ADVISORY_DRAFT_QUESTION_RE.search(raw))
    if is_ext:
        for aud, pat in _AUDIENCE_PATTERNS:
            if pat.search(raw):
                return aud, True
        return AudienceType.FORMAL_APPLICATION_OR_EMAIL, True
    if _AUDIENCE_PATTERNS[-1][1].search(raw):
        return AudienceType.FRIEND, False
    return AudienceType.NEUTRAL, False


def _extract_explicit_instructions(raw: str, explicit_lang: str | None) -> tuple[str, ...]:
    inst: list[str] = []
    if _LISTEN_EXPLICIT_RE.search(raw):
        inst.append("listen_only_no_advice")
    if re.search(r"\b(?:brief|short|concise|super\s+brief|short\s+kar)\b", raw, re.I):
        inst.append("keep_brief")
    if re.search(r"\b(?:formal|professional|polite)\b", raw, re.I):
        inst.append("formal_register")
    if re.search(r"\b(?:casual|friendly|hinglish)\b", raw, re.I):
        inst.append("casual_register")
    if explicit_lang:
        inst.append(f"language:{explicit_lang}")
    return tuple(inst)


def select_social_strategy(
    user_text: str,
    *,
    route_mode: str,
    primary_intent: str,
    dialogue_act: str,
    response_depth: str,
    clarification_required: bool,
    emotional_context: Any = None,
    dialogue_state: Any = None,
    explicit_language: str | None = None,
) -> SocialPolicyDecision:
    """Select the single authoritative Phase 12 SocialPolicyDecision for this turn."""
    raw = (user_text or "").strip()
    audience, is_ext_draft = detect_audience(raw)
    explicit_inst = _extract_explicit_instructions(raw, explicit_language)
    decision_made = bool(_DECISION_MADE_RE.search(raw))
    emo_considerations = tuple(getattr(emotional_context, "response_considerations", ()) or ())
    safety_lvl = getattr(getattr(emotional_context, "safety_level", None), "value", "NONE")
    is_grief = bool(getattr(emotional_context, "is_grief_sensitive", False))
    advice_req = bool(getattr(emotional_context, "advice_requested", False))

    ds_ref = ""
    if dialogue_state is not None:
        lc = getattr(getattr(dialogue_state, "lifecycle", None), "value", "")
        ct = getattr(dialogue_state, "current_topic", None)
        ct_label = str(getattr(ct, "label", ct) or "") if ct is not None else ""
        ds_ref = f"lifecycle={lc}" + (f";topic={ct_label[:40]}" if ct_label else "")

    # 1. Immediate safety / grief always takes precedence over casual/humor/listening passivity
    if safety_lvl == "CRISIS_IMMEDIATE" or route_mode == "emotional_safety":
        return SocialPolicyDecision(
            strategy=SocialResponseStrategy.LISTEN,
            applicable_intent=primary_intent,
            dialogue_state_ref=ds_ref,
            explicit_user_instructions=explicit_inst,
            emotional_context_considerations=emo_considerations,
            audience=audience,
            is_external_draft=False,
            allow_private_memory=True,
            response_depth="BRIEF",
            clarification_necessary=False,
            question_allowed=False,
            advice_allowed=False,
            humor_appropriate=False,
            reason="safety_crisis_support",
        )

    # 2. Conversational closure ("Thanks.", "That's all.", "Okay, bye.", "Rehne de.", "Bas, ho gaya.")
    if route_mode == "farewell" or _CLOSURE_PHRASE_RE.fullmatch(raw) or _NATURAL_CLOSURE_RE.search(raw):
        return SocialPolicyDecision(
            strategy=SocialResponseStrategy.END_CONVERSATION,
            applicable_intent=primary_intent,
            dialogue_state_ref=ds_ref,
            explicit_user_instructions=explicit_inst,
            emotional_context_considerations=emo_considerations,
            audience=audience,
            is_external_draft=False,
            allow_private_memory=False,
            response_depth="BRIEF",
            clarification_necessary=False,
            question_allowed=False,
            advice_allowed=False,
            humor_appropriate=False,
            reason="conversational_closure",
        )

    # 3. External-facing draft / task execution (contextual integrity: block private memory!)
    if is_ext_draft or route_mode in ("grammar_edit", "translation", "summarization", "creative_writing"):
        return SocialPolicyDecision(
            strategy=SocialResponseStrategy.EXECUTE_TASK,
            applicable_intent=primary_intent,
            dialogue_state_ref=ds_ref,
            explicit_user_instructions=explicit_inst,
            emotional_context_considerations=emo_considerations,
            audience=audience,
            is_external_draft=is_ext_draft,
            allow_private_memory=not is_ext_draft,
            response_depth="BRIEF" if "keep_brief" in explicit_inst else response_depth,
            clarification_necessary=False,
            requires_authorization=False,
            question_allowed=False,
            advice_allowed=False,
            humor_appropriate=(audience == AudienceType.FRIEND and not is_grief),
            decision_already_made=decision_made,
            reason="external_draft_or_writing_task",
        )

    # 4. Explicit listening / emotional_listen / grief (unless advice explicitly requested)
    if (
        route_mode == "emotional_grief"
        or (route_mode == "emotional_listen" and not advice_req)
        or (_LISTEN_EXPLICIT_RE.search(raw) and not advice_req)
    ):
        return SocialPolicyDecision(
            strategy=SocialResponseStrategy.LISTEN,
            applicable_intent=primary_intent,
            dialogue_state_ref=ds_ref,
            explicit_user_instructions=explicit_inst,
            emotional_context_considerations=emo_considerations,
            audience=audience,
            is_external_draft=False,
            allow_private_memory=True,
            response_depth="BRIEF",
            clarification_necessary=False,
            question_allowed=False,
            advice_allowed=False,
            humor_appropriate=False,
            reason="active_listening_no_unsolicited_advice",
        )

    # 5. Clarification needed (missing essential info / ambiguous)
    if route_mode == "ambiguous" or clarification_required:
        return SocialPolicyDecision(
            strategy=SocialResponseStrategy.CLARIFY,
            applicable_intent=primary_intent,
            dialogue_state_ref=ds_ref,
            explicit_user_instructions=explicit_inst,
            emotional_context_considerations=emo_considerations,
            audience=audience,
            is_external_draft=False,
            allow_private_memory=True,
            response_depth="BRIEF",
            clarification_necessary=True,
            question_allowed=True,
            advice_allowed=False,
            humor_appropriate=False,
            reason="essential_context_missing",
        )

    # 6. Celebration (positive outcomes / quiet excitement)
    emo_strat = getattr(getattr(emotional_context, "response_strategy", None), "value", "")
    if emo_strat == "CELEBRATION":
        return SocialPolicyDecision(
            strategy=SocialResponseStrategy.CELEBRATE,
            applicable_intent=primary_intent,
            dialogue_state_ref=ds_ref,
            explicit_user_instructions=explicit_inst,
            emotional_context_considerations=emo_considerations,
            audience=audience,
            is_external_draft=False,
            allow_private_memory=True,
            response_depth="BRIEF",
            clarification_necessary=False,
            question_allowed=False,
            advice_allowed=False,
            humor_appropriate=True,
            reason="celebrate_user_success",
        )

    # 7. Respectful disagreement / anti-sycophancy (verifiable false premise or high-risk advice)
    if _HIGH_RISK_ADVICE_RE.search(raw):
        return SocialPolicyDecision(
            strategy=SocialResponseStrategy.RESPECTFUL_DISAGREEMENT,
            applicable_intent=primary_intent,
            dialogue_state_ref=ds_ref,
            explicit_user_instructions=explicit_inst,
            emotional_context_considerations=emo_considerations,
            audience=audience,
            is_external_draft=False,
            allow_private_memory=True,
            response_depth="NORMAL",
            clarification_necessary=False,
            question_allowed=False,
            advice_allowed=True,
            claim_nature=ClaimNature.HIGH_RISK_ADVICE_REQUEST,
            humor_appropriate=False,
            reason="high_risk_premise_pushback",
        )

    if _FACT_CHECK_QUESTION_RE.search(raw) and not _SUBJECTIVE_OPINION_RE.search(raw):
        return SocialPolicyDecision(
            strategy=SocialResponseStrategy.RESPECTFUL_DISAGREEMENT,
            applicable_intent=primary_intent,
            dialogue_state_ref=ds_ref,
            explicit_user_instructions=explicit_inst,
            emotional_context_considerations=emo_considerations,
            audience=audience,
            is_external_draft=False,
            allow_private_memory=True,
            response_depth="NORMAL",
            clarification_necessary=False,
            question_allowed=False,
            advice_allowed=False,
            claim_nature=ClaimNature.VERIFIABLE_FACTUAL_CLAIM,
            humor_appropriate=False,
            reason="verifiable_fact_check_anti_sycophancy",
        )

    # 8. Requested advice (including listening -> advice transition!)
    if route_mode == "advice" or advice_req:
        return SocialPolicyDecision(
            strategy=SocialResponseStrategy.ADVISE,
            applicable_intent=primary_intent,
            dialogue_state_ref=ds_ref,
            explicit_user_instructions=explicit_inst,
            emotional_context_considerations=emo_considerations,
            audience=audience,
            is_external_draft=False,
            allow_private_memory=True,
            response_depth=response_depth,
            clarification_necessary=False,
            question_allowed=True,
            advice_allowed=True,
            decision_already_made=decision_made,
            humor_appropriate=False,
            reason="requested_practical_advice",
        )

    # 9. Technical / Book / General Knowledge explanations
    if route_mode in ("technical", "general_knowledge", "book_question", "book_discuss", "book_followup"):
        depth = "DETAILED" if _DETAILED_EXPLAIN_RE.search(raw) else response_depth
        return SocialPolicyDecision(
            strategy=SocialResponseStrategy.EXPLAIN,
            applicable_intent=primary_intent,
            dialogue_state_ref=ds_ref,
            explicit_user_instructions=explicit_inst,
            emotional_context_considerations=emo_considerations,
            audience=audience,
            is_external_draft=False,
            allow_private_memory=True,
            response_depth=depth,
            clarification_necessary=False,
            question_allowed=False,
            advice_allowed=False,
            humor_appropriate=False,
            reason="knowledge_or_technical_explanation",
        )

    # 10. Short greeting / acknowledgment
    if route_mode in ("greeting", "acknowledgment") or dialogue_act in ("GREETING", "ACKNOWLEDGMENT"):
        return SocialPolicyDecision(
            strategy=SocialResponseStrategy.ACKNOWLEDGE,
            applicable_intent=primary_intent,
            dialogue_state_ref=ds_ref,
            explicit_user_instructions=explicit_inst,
            emotional_context_considerations=emo_considerations,
            audience=audience,
            is_external_draft=False,
            allow_private_memory=False,
            response_depth="BRIEF",
            clarification_necessary=False,
            question_allowed=False,
            advice_allowed=False,
            humor_appropriate=False,
            reason="brief_social_acknowledgment",
        )

    # 11. Subjective preference, user disagreement, or ordinary personal discussion
    claim_nat = ClaimNature.NONE
    if _USER_DISAGREES_RE.search(raw):
        claim_nat = ClaimNature.USER_CORRECTION
    elif _SUBJECTIVE_OPINION_RE.search(raw):
        claim_nat = ClaimNature.SUBJECTIVE_PREFERENCE

    return SocialPolicyDecision(
        strategy=SocialResponseStrategy.DISCUSS,
        applicable_intent=primary_intent,
        dialogue_state_ref=ds_ref,
        explicit_user_instructions=explicit_inst,
        emotional_context_considerations=emo_considerations,
        audience=audience,
        is_external_draft=False,
        allow_private_memory=True,
        response_depth="BRIEF",
        clarification_necessary=False,
        question_allowed=bool(_USER_DISAGREES_RE.search(raw)),
        advice_allowed=False,
        claim_nature=claim_nat,
        humor_appropriate=bool(_HUMOR_CUE_RE.search(raw)),
        decision_already_made=decision_made,
        reason="ordinary_discussion_or_preference",
    )
