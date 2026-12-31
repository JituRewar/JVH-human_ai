"""Lightweight, typed Dialogue-State Architecture for JVH Human AI (Phase 08).

Design principles:
- Pure Python dataclasses & enums with zero heavy orchestration dependencies.
- Explicit transition table with deterministic transitions (zero extra LLM calls per turn).
- Compare-and-swap (CAS) state versioning + deletion-fence + consent-version checks.
- Bounded paused-topic stack, task constraints, doc references, and idempotency buffer.
- Strict separation between:
    1. Temporary conversational state (this module, session-scoped by default)
    2. Persistent approved personal memory (Phase 05/06/07 `MemoryStore`)
    3. Authorized conversation checkpoints (Phase 05.1 `MemoryStore.save_checkpoint/restore_checkpoint`)
- Never stores raw retrieved document passages, persistent personal plaintext facts,
  or inferred emotional traits in `DialogueState`.
"""

from __future__ import annotations

from collections import OrderedDict
import copy
from dataclasses import dataclass, field
from enum import Enum
import re
import threading
import time
from typing import Any
import uuid

from .language import analyze_language_context, detect_explicit_language_request, detect_language, detect_register, normalize_for_routing
from .memory import MemoryScope, MemoryStore


DIALOGUE_STATE_SCHEMA_VERSION = 1
MAX_PAUSED_TOPICS = 5
MAX_TASK_CONSTRAINTS = 8
MAX_DOC_REFS = 5
MAX_TERMINAL_TASKS = 12
MAX_APPLIED_TRANSITIONS = 32
DEFAULT_CONTEXT_TTL_SECONDS = 3600.0
DEFAULT_TOPIC_TTL_SECONDS = 3600.0
MAX_LABEL_CHARS = 120
MAX_OBJECTIVE_CHARS = 200
MAX_CUE_CHARS = 180


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    WAITING_FOR_USER = "WAITING_FOR_USER"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class AnswerCompletionState(str, Enum):
    IDLE = "IDLE"
    COMPLETE = "COMPLETE"
    INCOMPLETE = "INCOMPLETE"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class DialogueLifecycle(str, Enum):
    IDLE = "IDLE"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    INTERRUPTED = "INTERRUPTED"
    COMPLETED = "COMPLETED"
    ABANDONED = "ABANDONED"


class TransitionType(str, Enum):
    NEW_CONVERSATION = "NEW_CONVERSATION"
    CONTINUE_TOPIC = "CONTINUE_TOPIC"
    SWITCH_TOPIC = "SWITCH_TOPIC"
    START_TASK = "START_TASK"
    PAUSE_TASK = "PAUSE_TASK"
    RESUME_TASK = "RESUME_TASK"
    COMPLETE_TASK = "COMPLETE_TASK"
    CANCEL_TASK = "CANCEL_TASK"
    ASK_CLARIFICATION = "ASK_CLARIFICATION"
    ANSWER_CLARIFICATION = "ANSWER_CLARIFICATION"
    CORRECT_STATE = "CORRECT_STATE"
    RESET_SESSION = "RESET_SESSION"


_ALL_LIFECYCLES = frozenset(DialogueLifecycle)


# Explicit transition contract table:
# (valid_source_lifecycles, target_lifecycle, invalidated_fields)
TRANSITION_TABLE: dict[TransitionType, tuple[frozenset[DialogueLifecycle], DialogueLifecycle, tuple[str, ...]]] = {
    TransitionType.NEW_CONVERSATION: (
        _ALL_LIFECYCLES,
        DialogueLifecycle.IDLE,
        ("current_topic", "paused_topics", "active_task", "pending_question", "pending_clarification", "pending_action", "previous_assistant_action", "explicit_user_intent"),
    ),
    TransitionType.RESET_SESSION: (
        _ALL_LIFECYCLES,
        DialogueLifecycle.IDLE,
        ("current_topic", "paused_topics", "active_task", "pending_question", "pending_clarification", "pending_action", "previous_assistant_action", "explicit_user_intent", "active_doc_id"),
    ),
    TransitionType.CONTINUE_TOPIC: (
        frozenset({DialogueLifecycle.IDLE, DialogueLifecycle.ACTIVE, DialogueLifecycle.PAUSED, DialogueLifecycle.INTERRUPTED, DialogueLifecycle.COMPLETED}),
        DialogueLifecycle.ACTIVE,
        ("pending_clarification",),
    ),
    TransitionType.SWITCH_TOPIC: (
        _ALL_LIFECYCLES,
        DialogueLifecycle.INTERRUPTED,
        ("pending_question", "pending_clarification", "pending_action"),
    ),
    TransitionType.START_TASK: (
        _ALL_LIFECYCLES,
        DialogueLifecycle.ACTIVE,
        ("pending_question", "pending_clarification", "pending_action"),
    ),
    TransitionType.PAUSE_TASK: (
        frozenset({DialogueLifecycle.ACTIVE, DialogueLifecycle.INTERRUPTED}),
        DialogueLifecycle.PAUSED,
        ("pending_action",),
    ),
    TransitionType.RESUME_TASK: (
        frozenset({DialogueLifecycle.PAUSED, DialogueLifecycle.INTERRUPTED, DialogueLifecycle.ACTIVE}),
        DialogueLifecycle.ACTIVE,
        ("pending_clarification",),
    ),
    TransitionType.COMPLETE_TASK: (
        frozenset({DialogueLifecycle.ACTIVE, DialogueLifecycle.PAUSED, DialogueLifecycle.INTERRUPTED}),
        DialogueLifecycle.COMPLETED,
        ("active_task", "pending_question", "pending_clarification", "pending_action"),
    ),
    TransitionType.CANCEL_TASK: (
        frozenset({DialogueLifecycle.ACTIVE, DialogueLifecycle.PAUSED, DialogueLifecycle.INTERRUPTED}),
        DialogueLifecycle.ABANDONED,
        ("active_task", "pending_question", "pending_clarification", "pending_action"),
    ),
    TransitionType.ASK_CLARIFICATION: (
        _ALL_LIFECYCLES,
        DialogueLifecycle.ACTIVE,
        (),
    ),
    TransitionType.ANSWER_CLARIFICATION: (
        frozenset({DialogueLifecycle.ACTIVE, DialogueLifecycle.PAUSED, DialogueLifecycle.INTERRUPTED}),
        DialogueLifecycle.ACTIVE,
        ("pending_clarification", "pending_question"),
    ),
    TransitionType.CORRECT_STATE: (
        frozenset({DialogueLifecycle.ACTIVE, DialogueLifecycle.PAUSED, DialogueLifecycle.INTERRUPTED, DialogueLifecycle.COMPLETED}),
        DialogueLifecycle.ACTIVE,
        ("pending_clarification",),
    ),
}


def _clip(text: str | None, limit: int) -> str | None:
    if text is None:
        return None
    s = " ".join(str(text).strip().split())
    if not s:
        return None
    return s[:limit]


def _make_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


@dataclass
class TopicEntry:
    topic_id: str
    label: str
    mode: str = "casual"
    doc_id: str = ""
    paused_at: float = 0.0
    expires_at: float = 0.0
    fact_deps: list[str] = field(default_factory=list)

    def is_expired(self, now: float | None = None) -> bool:
        ts = time.time() if now is None else now
        return self.expires_at > 0.0 and ts >= self.expires_at

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic_id": self.topic_id,
            "label": self.label,
            "mode": self.mode,
            "doc_id": self.doc_id,
            "paused_at": self.paused_at,
            "expires_at": self.expires_at,
            "fact_deps": list(self.fact_deps),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TopicEntry:
        return cls(
            topic_id=str(data.get("topic_id") or _make_id("top")),
            label=_clip(data.get("label"), MAX_LABEL_CHARS) or "general",
            mode=str(data.get("mode") or "casual"),
            doc_id=str(data.get("doc_id") or ""),
            paused_at=float(data.get("paused_at") or 0.0),
            expires_at=float(data.get("expires_at") or 0.0),
            fact_deps=[str(x) for x in (data.get("fact_deps") or []) if x],
        )


@dataclass
class TaskState:
    task_id: str
    objective: str
    status: TaskStatus = TaskStatus.PENDING
    constraints: dict[str, str] = field(default_factory=dict)
    pending_clarification: str | None = None
    authorized_doc_ids: list[str] = field(default_factory=list)
    state_version: int = 1
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "objective": self.objective,
            "status": self.status.value,
            "constraints": dict(self.constraints),
            "pending_clarification": self.pending_clarification,
            "authorized_doc_ids": list(self.authorized_doc_ids),
            "state_version": int(self.state_version),
            "updated_at": float(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskState:
        raw_status = str(data.get("status") or TaskStatus.PENDING.value).upper()
        try:
            st = TaskStatus(raw_status)
        except ValueError:
            st = TaskStatus.PENDING
        raw_constraints = data.get("constraints") or {}
        constraints = {
            str(k)[:40]: str(v)[:100]
            for k, v in list(raw_constraints.items())[:MAX_TASK_CONSTRAINTS]
            if k and v is not None
        }
        return cls(
            task_id=str(data.get("task_id") or _make_id("task")),
            objective=_clip(data.get("objective"), MAX_OBJECTIVE_CHARS) or "task",
            status=st,
            constraints=constraints,
            pending_clarification=_clip(data.get("pending_clarification"), MAX_CUE_CHARS),
            authorized_doc_ids=[str(d) for d in (data.get("authorized_doc_ids") or []) if d][:MAX_DOC_REFS],
            state_version=int(data.get("state_version") or 1),
            updated_at=float(data.get("updated_at") or time.time()),
        )


@dataclass
class DialogueState:
    """Minimal typed dialogue-state contract with justified runtime fields only."""

    user_id: str
    profile_id: str
    conversation_id: str
    project_id: str = ""
    session_generation: int = 1
    state_version: int = 0
    deletion_fence_version: int = 0
    consent_version: int = 0
    schema_version: int = DIALOGUE_STATE_SCHEMA_VERSION
    lifecycle: DialogueLifecycle = DialogueLifecycle.IDLE
    current_topic: TopicEntry | None = None
    paused_topics: list[TopicEntry] = field(default_factory=list)
    active_task: TaskState | None = None
    paused_tasks: list[TaskState] = field(default_factory=list)
    terminal_task_ids: list[str] = field(default_factory=list)
    pending_question: str | None = None
    pending_clarification: str | None = None
    pending_action: str | None = None
    previous_assistant_action: str | None = None
    explicit_user_intent: str | None = None
    active_doc_id: str | None = None
    authorized_doc_refs: list[str] = field(default_factory=list)
    language: str = "english"
    register: str = "neutral"
    correction_version: int = 0
    answer_completion: AnswerCompletionState = AnswerCompletionState.IDLE
    context_expires_at: float = 0.0
    last_transition: str = ""
    last_transition_reason: str = ""
    last_transition_id: str = ""
    applied_transition_ids: list[str] = field(default_factory=list)
    invalidated: bool = False
    # Session-only temporary emotional context (never persisted to memory/checkpoints)
    emotional_context: dict[str, Any] | None = None

    def is_expired(self, now: float | None = None) -> bool:
        ts = time.time() if now is None else now
        return self.context_expires_at > 0.0 and ts >= self.context_expires_at

    def prune_expired(self, now: float | None = None) -> list[str]:
        ts = time.time() if now is None else now
        pruned: list[str] = []
        if self.current_topic and self.current_topic.is_expired(ts):
            self.current_topic = None
            pruned.append("current_topic")
        kept_topics = [t for t in self.paused_topics if not t.is_expired(ts)]
        if len(kept_topics) != len(self.paused_topics):
            self.paused_topics = kept_topics
            pruned.append("paused_topics")
        if self.is_expired(ts):
            self.pending_question = None
            self.pending_clarification = None
            self.pending_action = None
            self.previous_assistant_action = None
            self.explicit_user_intent = None
            if self.active_task and self.active_task.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED):
                self.active_task = None
            self.emotional_context = None
            self.context_expires_at = 0.0
            pruned.append("expired_ephemeral_cues")
        elif self.emotional_context is not None:
            exp = float(self.emotional_context.get("expires_at") or 0.0)
            rem = int(self.emotional_context.get("turns_remaining") or 0)
            valid = bool(self.emotional_context.get("context_valid", False))
            if not valid or rem <= 0 or (exp > 0.0 and ts >= exp):
                self.emotional_context = None
                pruned.append("expired_emotional_context")
        return pruned

    def owner_key(self) -> tuple[str, str]:
        return (self.user_id.strip(), self.profile_id.strip())

    def to_checkpoint_dict(self) -> dict[str, Any]:
        """Serialize only authorized, non-secret dialogue-state metadata for Phase 05.1 checkpoints."""
        safe_active_task = None
        if self.active_task and self.active_task.status not in (TaskStatus.CANCELLED, TaskStatus.COMPLETED):
            safe_active_task = self.active_task.to_dict()
        safe_paused_tasks = [
            t.to_dict() for t in self.paused_tasks
            if t.status == TaskStatus.PAUSED
        ][:MAX_PAUSED_TOPICS]
        return {
            "dialogue_state_schema": DIALOGUE_STATE_SCHEMA_VERSION,
            "user_id": self.user_id,
            "profile_id": self.profile_id,
            "conversation_id": self.conversation_id,
            "project_id": self.project_id,
            "session_generation": int(self.session_generation),
            "state_version": int(self.state_version),
            "deletion_fence_version": int(self.deletion_fence_version),
            "consent_version": int(self.consent_version),
            "lifecycle": self.lifecycle.value,
            "current_topic": self.current_topic.to_dict() if self.current_topic else None,
            "paused_topics": [t.to_dict() for t in self.paused_topics[:MAX_PAUSED_TOPICS]],
            "active_task": safe_active_task,
            "paused_tasks": safe_paused_tasks,
            "terminal_task_ids": list(self.terminal_task_ids[-MAX_TERMINAL_TASKS:]),
            "pending_question": self.pending_question,
            "pending_clarification": self.pending_clarification,
            "pending_action": self.pending_action,
            "previous_assistant_action": self.previous_assistant_action,
            "explicit_user_intent": self.explicit_user_intent,
            "active_doc_id": self.active_doc_id,
            "authorized_doc_refs": list(self.authorized_doc_refs[:MAX_DOC_REFS]),
            "language": self.language,
            "register": self.register,
            "correction_version": int(self.correction_version),
            "answer_completion": self.answer_completion.value,
            "context_expires_at": float(self.context_expires_at),
            "last_transition": self.last_transition,
            "last_transition_reason": self.last_transition_reason,
            "last_transition_id": self.last_transition_id,
        }

    @classmethod
    def from_checkpoint_dict(cls, data: dict[str, Any]) -> DialogueState:
        if int(data.get("dialogue_state_schema") or 0) != DIALOGUE_STATE_SCHEMA_VERSION:
            raise ValueError("Incompatible dialogue_state_schema version.")
        raw_lc = str(data.get("lifecycle") or DialogueLifecycle.IDLE.value).upper()
        lc = DialogueLifecycle(raw_lc) if raw_lc in DialogueLifecycle.__members__ else DialogueLifecycle.IDLE
        raw_ac = str(data.get("answer_completion") or AnswerCompletionState.IDLE.value).upper()
        ac = AnswerCompletionState(raw_ac) if raw_ac in AnswerCompletionState.__members__ else AnswerCompletionState.IDLE
        active_task = TaskState.from_dict(data["active_task"]) if isinstance(data.get("active_task"), dict) else None
        # Never restore cancelled or completed tasks as active.
        if active_task and active_task.status in (TaskStatus.CANCELLED, TaskStatus.COMPLETED):
            active_task = None
        paused_tasks = [
            TaskState.from_dict(t)
            for t in (data.get("paused_tasks") or [])
            if isinstance(t, dict)
        ]
        paused_tasks = [t for t in paused_tasks if t.status == TaskStatus.PAUSED][:MAX_PAUSED_TOPICS]
        return cls(
            user_id=str(data.get("user_id") or ""),
            profile_id=str(data.get("profile_id") or ""),
            conversation_id=str(data.get("conversation_id") or ""),
            project_id=str(data.get("project_id") or ""),
            session_generation=int(data.get("session_generation") or 1),
            state_version=int(data.get("state_version") or 0),
            deletion_fence_version=int(data.get("deletion_fence_version") or 0),
            consent_version=int(data.get("consent_version") or 0),
            schema_version=DIALOGUE_STATE_SCHEMA_VERSION,
            lifecycle=lc,
            current_topic=TopicEntry.from_dict(data["current_topic"]) if isinstance(data.get("current_topic"), dict) else None,
            paused_topics=[
                TopicEntry.from_dict(t) for t in (data.get("paused_topics") or []) if isinstance(t, dict)
            ][:MAX_PAUSED_TOPICS],
            active_task=active_task,
            paused_tasks=paused_tasks,
            terminal_task_ids=[str(x) for x in (data.get("terminal_task_ids") or []) if x][-MAX_TERMINAL_TASKS:],
            pending_question=_clip(data.get("pending_question"), MAX_CUE_CHARS),
            pending_clarification=_clip(data.get("pending_clarification"), MAX_CUE_CHARS),
            pending_action=_clip(data.get("pending_action"), MAX_CUE_CHARS),
            previous_assistant_action=_clip(data.get("previous_assistant_action"), MAX_CUE_CHARS),
            explicit_user_intent=_clip(data.get("explicit_user_intent"), MAX_LABEL_CHARS),
            active_doc_id=_clip(data.get("active_doc_id"), 128),
            authorized_doc_refs=[str(d) for d in (data.get("authorized_doc_refs") or []) if d][:MAX_DOC_REFS],
            language=str(data.get("language") or "english"),
            register=str(data.get("register") or "neutral"),
            correction_version=int(data.get("correction_version") or 0),
            answer_completion=ac,
            context_expires_at=float(data.get("context_expires_at") or 0.0),
            last_transition=str(data.get("last_transition") or ""),
            last_transition_reason=str(data.get("last_transition_reason") or ""),
            last_transition_id=str(data.get("last_transition_id") or ""),
        )


@dataclass
class TransitionProposal:
    transition: TransitionType
    reason: str
    transition_id: str = field(default_factory=lambda: _make_id("tr"))
    topic_label: str | None = None
    topic_mode: str | None = None
    doc_id: str | None = None
    task_objective: str | None = None
    constraint_updates: dict[str, str] = field(default_factory=dict)
    pending_question: str | None = None
    pending_clarification: str | None = None
    pending_action: str | None = None
    previous_assistant_action: str | None = None
    explicit_intent: str | None = None
    language: str | None = None
    register: str | None = None
    resume_topic_query: str | None = None
    answer_completion: AnswerCompletionState | None = None
    preserve_context: bool = False
    is_ambiguous_reference: bool = False
    emotional_context_update: dict[str, Any] | None = None
    clear_emotional_context: bool = False


@dataclass
class TransitionResult:
    ok: bool
    applied: bool
    status: str  # applied | duplicate_noop | invalid_transition | version_conflict | fence_stale | consent_stale | scope_mismatch
    state: DialogueState
    error: str | None = None
    invalidated_fields: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Deterministic Transition Classifier (EN / HI / Hinglish, zero extra LLM calls)
# ---------------------------------------------------------------------------

_CANCEL_RE = re.compile(
    r"\b(?:cancel\s+(?:this|the|that)?\s*(?:task|request)?|don'?t\s+continue\s+(?:the\s+)?(?:previous|last|that)?\s*(?:task|topic)?|"
    r"stop\s+(?:this|the|that)\s+task|never\s*mind|forget\s+that\s+instruction|"
    r"abandon\s+(?:this|the)\s+task|rehne\s+de|chhod\s+do|mat\s+karo|band\s+karo)\b",
    re.I,
)
_RESET_RE = re.compile(
    r"^(?:start\s+again|start\s+over|new\s+conversation|reset\s+session|fresh\s+start|forget\s+that\s+instruction\s+and\s+start\s+again)[!?. ]*$",
    re.I,
)
_RESUME_RE = re.compile(
    r"\b(?:go\s+back\s+to\s+(?:the\s+)?(?:previous|last|earlier|book|writing)\s*(?:topic|task|discussion)?|"
    r"back\s+to\s+(?:the\s+)?(?:book|previous|writing|task|topic)|"
    r"return\s+to\s+(?:the\s+)?(?:previous|last|book|writing|task|topic)|"
    r"resume\s+(?:the\s+)?(?:previous|last|paused|book|writing)?\s*(?:task|topic|discussion)?|"
    r"pichli\s+wali\s+baat\s+continue\s+karo|wapas\s+(?:book|pichli|topic|task)|"
    r"phir\s+se\s+(?:wahi|pichli))\b",
    re.I,
)
_CONTINUE_RE = re.compile(
    r"^(?:continue|go\s+on|keep\s+going|proceed|aage\s+batao|aage\s+continue\s+karo|continue\s+karo|carry\s+on)[!?. ]*$",
    re.I,
)
_COMPLETE_RE = re.compile(
    r"\b(?:that\s+completes|we\s+are\s+done|task\s+(?:is\s+)?done|mark\s+(?:it\s+)?done|all\s+done\s+with\s+(?:this|the)\s+task|ho\s+gaya\s+task)\b",
    re.I,
)
_CORRECT_RE = re.compile(
    r"^(?:no[, ]+i\s+meant|actually[, ]+|i\s+asked\s+for\b|not\s+\w+[, ]+(?:i\s+meant|use|actually)|"
    r"change\s+(?:it|that|the\s+language)\s+to\b|make\s+it\s+(?:in\s+)?(?:hindi|hinglish|english|shorter|longer|simpler|formal|polite))",
    re.I,
)
_FOLLOWUP_DEICTIC_RE = re.compile(
    r"^(?:why\??|explain\s+that\s+again[.!? ]*|make\s+it\s+(?:shorter|longer|simpler)[.!? ]*|"
    r"what\s+about\s+the\s+(?:first|second|third|other)\s+one\??|"
    r"uske\s+baare\s+mein\s+aur\s+batao[.!? ]*|tell\s+me\s+more[.!? ]*)$",
    re.I,
)
_START_TASK_RE = re.compile(
    r"\b(?:write\s+(?:a|an|my|me)\s+(?:\w+\s+)?(?:story|essay|email|letter|poem|tagline|post|paragraph|chapter|draft|article|summary)|"
    r"draft\s+(?:a|an|my|me)\s+(?:\w+\s+)?(?:email|letter|post|essay|draft|message)|"
    r"help\s+me\s+(?:write|draft|plan|outline))\b",
    re.I,
)
_AFFIRMATIVE_SHORT_RE = re.compile(
    r"^(?:yes|yeah|yep|sure|ok|okay|haan|han|ha|achha|accha|theek\s+hai|thik\s+hai|go\s+ahead)[!?. ]*$",
    re.I,
)
_SOCIAL_SHORT_RE = re.compile(
    r"^(?:hi+|hello+|hey+|namaste|thanks|thank\s+you|thx|ok|okay|achha|accha|haan|han|hmm|got\s+it|cool|nice|great)[!?. ]*$",
    re.I,
)
_BOOK_EXPLICIT_RE = re.compile(
    r"\b(?:this\s+book|the\s+book|uploaded\s+(?:book|pdf|doc|document)|chapter\s+\d+|page\s+\d+|on\s+page|is\s+kitaab|back\s+to\s+the\s+book)\b",
    re.I,
)
_UNRELATED_TOPIC_RE = re.compile(
    r"\b(?:what\s+is\s+\d+\s*[+\-*/]\s*\d+|solve\s+|recipe\s+for|masala\s+chai|weather|cricket|python|javascript|sql|docker|binary\s+tree|math(?:s|ematics)?)\b",
    re.I,
)
_EXAMPLE_COUNT_RE = re.compile(r"\b(\d+|one|two|three|four|five|ten)\s+examples?\b", re.I)


def _extract_topic_label(text: str, mode: str) -> str:
    low = (text or "").strip()
    if mode in ("book_question", "book_discuss", "book_followup"):
        m = re.search(r"(chapter\s+\d+|page\s+\d+|book|pdf)", low, re.I)
        return m.group(1).lower() if m else "book"
    if mode == "technical":
        m = re.search(r"\b(python|javascript|typescript|java|rust|sql|docker|kubernetes|git|api|binary\s+tree)\b", low, re.I)
        return m.group(1).lower() if m else "technical"
    if _UNRELATED_TOPIC_RE.search(low):
        m = _UNRELATED_TOPIC_RE.search(low)
        return _clip(m.group(0).lower(), 40) or "general"
    words = [w for w in re.findall(r"[a-zA-Z0-9\u0900-\u097f]+", low) if len(w) > 2][:4]
    return _clip(" ".join(words).lower(), 48) or mode


def classify_transition(
    state: DialogueState,
    user_text: str,
    *,
    route_mode: str = "casual",
    is_short_social: bool = False,
    active_doc_id: str | None = None,
    transition_id: str | None = None,
) -> TransitionProposal:
    """Deterministically propose a single typed state transition (zero extra LLM calls)."""
    raw = (user_text or "").strip()
    norm = normalize_for_routing(raw)
    low = raw.lower()
    lang_ctx = analyze_language_context(raw, previous_language=state.language)
    lang = lang_ctx.response_language
    explicit_lang = lang_ctx.explicit_requested_language
    reg = lang_ctx.register.value if lang_ctx.resolution_source != "conversation_continuity" else state.register
    tid = transition_id or _make_id("tr")
    doc_id = active_doc_id if active_doc_id is not None else state.active_doc_id

    # 1. Explicit full reset / start again
    if _RESET_RE.fullmatch(low) or "forget that instruction and start again" in low:
        return TransitionProposal(
            transition=TransitionType.RESET_SESSION,
            reason="explicit_user_reset",
            transition_id=tid,
            language=explicit_lang or lang,
            register=reg,
            explicit_intent="reset_session",
        )

    # 2. Explicit task cancellation
    if _CANCEL_RE.search(low):
        return TransitionProposal(
            transition=TransitionType.CANCEL_TASK,
            reason="explicit_user_cancellation",
            transition_id=tid,
            language=explicit_lang or state.language,
            register=reg,
            explicit_intent="cancel_task",
            answer_completion=AnswerCompletionState.CANCELLED,
        )

    # 3. Explicit task completion
    if _COMPLETE_RE.search(low) and state.active_task is not None:
        return TransitionProposal(
            transition=TransitionType.COMPLETE_TASK,
            reason="explicit_user_completion",
            transition_id=tid,
            language=explicit_lang or state.language,
            register=reg,
            explicit_intent="complete_task",
            answer_completion=AnswerCompletionState.COMPLETE,
        )

    # 4. Explicit resumption of paused topic or task (EN / Hinglish)
    if _RESUME_RE.search(low):
        has_paused_task = bool(state.paused_tasks) or (
            state.active_task is not None and state.active_task.status == TaskStatus.PAUSED
        )
        if has_paused_task:
            return TransitionProposal(
                transition=TransitionType.RESUME_TASK,
                reason="explicit_resume_paused_task",
                transition_id=tid,
                resume_topic_query=raw,
                doc_id=doc_id if _BOOK_EXPLICIT_RE.search(low) else None,
                language=explicit_lang or state.language,
                register=reg,
                explicit_intent="resume_task",
            )
        if state.paused_topics:
            return TransitionProposal(
                transition=TransitionType.CONTINUE_TOPIC,
                reason="explicit_resume_paused_topic",
                transition_id=tid,
                resume_topic_query=raw,
                doc_id=doc_id if _BOOK_EXPLICIT_RE.search(low) else None,
                language=explicit_lang or state.language,
                register=reg,
                explicit_intent="resume_topic",
            )
        return TransitionProposal(
            transition=TransitionType.ASK_CLARIFICATION,
            reason="resume_without_paused_antecedent",
            transition_id=tid,
            pending_clarification="Which previous topic or task would you like to return to?",
            language=explicit_lang or lang,
            register=reg,
            is_ambiguous_reference=True,
        )

    # 5. Bare "Continue" / "aage batao"
    if _CONTINUE_RE.fullmatch(low) or _CONTINUE_RE.fullmatch(norm):
        if state.answer_completion == AnswerCompletionState.INCOMPLETE:
            return TransitionProposal(
                transition=TransitionType.CONTINUE_TOPIC,
                reason="continue_incomplete_answer",
                transition_id=tid,
                language=state.language,
                register=state.register,
                explicit_intent="continue_incomplete",
            )
        if state.active_task and state.active_task.status in (TaskStatus.ACTIVE, TaskStatus.WAITING_FOR_USER):
            return TransitionProposal(
                transition=TransitionType.CONTINUE_TOPIC,
                reason="continue_active_task",
                transition_id=tid,
                language=state.language,
                register=state.register,
                explicit_intent="continue_task",
            )
        if state.paused_tasks:
            return TransitionProposal(
                transition=TransitionType.RESUME_TASK,
                reason="continue_resumes_paused_task",
                transition_id=tid,
                language=state.language,
                register=state.register,
                explicit_intent="resume_paused_task",
            )
        # Never auto-reactivate completed/cancelled tasks or invent missing antecedents!
        return TransitionProposal(
            transition=TransitionType.ASK_CLARIFICATION,
            reason="continue_without_valid_antecedent",
            transition_id=tid,
            pending_clarification="What would you like me to continue?",
            language=state.language,
            register=state.register,
            is_ambiguous_reference=True,
        )

    # 6. Short social messages ("Hi", "Okay", "Thanks", "Achha", "Haan")
    # Preserve existing context without forcing every short message into an earlier topic.
    if is_short_social or _SOCIAL_SHORT_RE.fullmatch(low) or _SOCIAL_SHORT_RE.fullmatch(norm):
        if (state.pending_clarification or state.pending_question) and _AFFIRMATIVE_SHORT_RE.fullmatch(low):
            return TransitionProposal(
                transition=TransitionType.ANSWER_CLARIFICATION,
                reason="short_affirmation_answers_pending_question",
                transition_id=tid,
                language=state.language,
                register=state.register,
                explicit_intent="confirm_pending",
                preserve_context=True,
            )
        return TransitionProposal(
            transition=TransitionType.CONTINUE_TOPIC,
            reason="short_social_preserves_context",
            transition_id=tid,
            language=state.language,
            register=state.register,
            explicit_intent="social_acknowledgment",
            preserve_context=True,
        )

    # 7. Active clarification answer (non-short reply while waiting for user input)
    _is_new_info_query = bool(re.match(
        r"^(?:tell\s+me\s+(?:about|more\s+about)|explain|what\s+(?:is|are|was|were)|who\s+(?:is|was)|how\s+(?:does|do|did|to))\b",
        low,
    ))
    if (
        state.active_task
        and state.active_task.status == TaskStatus.WAITING_FOR_USER
        and not _UNRELATED_TOPIC_RE.search(low)
        and not _BOOK_EXPLICIT_RE.search(low)
        and route_mode not in ("general_knowledge", "technical")
        and not _is_new_info_query
    ):
        return TransitionProposal(
            transition=TransitionType.ANSWER_CLARIFICATION,
            reason="user_supplied_pending_task_info",
            transition_id=tid,
            constraint_updates={"user_input": _clip(raw, 100) or ""},
            language=explicit_lang or state.language,
            register=reg,
            explicit_intent="answer_clarification",
        )

    # 8. Contextual follow-up / revision ("Why?", "Make it shorter", "Explain that again", "Uske baare mein aur batao")
    if _FOLLOWUP_DEICTIC_RE.fullmatch(low):
        if not state.current_topic and not state.previous_assistant_action and not state.active_task:
            return TransitionProposal(
                transition=TransitionType.ASK_CLARIFICATION,
                reason="ambiguous_deictic_without_antecedent",
                transition_id=tid,
                pending_clarification="Could you clarify what you're referring to?",
                language=explicit_lang or lang,
                register=reg,
                is_ambiguous_reference=True,
            )
        return TransitionProposal(
            transition=TransitionType.CONTINUE_TOPIC,
            reason="contextual_followup_reference",
            transition_id=tid,
            language=explicit_lang or state.language,
            register=reg,
            explicit_intent="contextual_followup",
        )

    # 9. Conversational correction ("Actually, explain it in Hindi", "I asked for 3 examples, not 10")
    if _CORRECT_RE.search(low) or (explicit_lang and len(raw.split()) <= 10 and state.current_topic is not None):
        updates: dict[str, str] = {}
        m_ex = _EXAMPLE_COUNT_RE.search(low)
        if m_ex:
            updates["example_count"] = m_ex.group(1).lower()
        if "shorter" in low:
            updates["length"] = "shorter"
        elif "longer" in low:
            updates["length"] = "longer"
        elif "simpler" in low:
            updates["style"] = "simpler"
        if explicit_lang:
            updates["language"] = explicit_lang
        return TransitionProposal(
            transition=TransitionType.CORRECT_STATE,
            reason="conversational_correction",
            transition_id=tid,
            constraint_updates=updates,
            language=explicit_lang or state.language,
            register=reg,
            explicit_intent="correct_state",
        )

    # 10. Start a new writing/drafting task
    if _START_TASK_RE.search(low):
        return TransitionProposal(
            transition=TransitionType.START_TASK,
            reason="new_task_started",
            transition_id=tid,
            task_objective=_clip(raw, MAX_OBJECTIVE_CHARS),
            topic_label=_extract_topic_label(raw, route_mode),
            topic_mode=route_mode,
            doc_id=doc_id if _BOOK_EXPLICIT_RE.search(low) else "",
            language=explicit_lang or lang,
            register=reg,
            explicit_intent="start_task",
        )

    # 11. Explicit book query (switches into doc-aware topic)
    if _BOOK_EXPLICIT_RE.search(low) and doc_id:
        same_book = bool(state.current_topic and state.current_topic.doc_id == doc_id)
        return TransitionProposal(
            transition=TransitionType.CONTINUE_TOPIC if same_book else TransitionType.SWITCH_TOPIC,
            reason="explicit_book_topic_active" if same_book else "switch_to_book_topic",
            transition_id=tid,
            topic_label=_extract_topic_label(raw, "book_question"),
            topic_mode="book_question",
            doc_id=doc_id,
            language=explicit_lang or lang,
            register=reg,
            explicit_intent="book_discussion",
        )

    # 12. Abrupt unrelated topic switch while on a topic or task
    if state.current_topic is not None or state.active_task is not None:
        if _UNRELATED_TOPIC_RE.search(low) or (
            route_mode in ("technical", "general_knowledge")
            and state.current_topic is not None
            and state.current_topic.mode in ("book_question", "book_discuss", "book_followup", "creative_writing")
            and not _BOOK_EXPLICIT_RE.search(low)
        ):
            return TransitionProposal(
                transition=TransitionType.SWITCH_TOPIC,
                reason="unrelated_topic_interruption",
                transition_id=tid,
                topic_label=_extract_topic_label(raw, route_mode),
                topic_mode=route_mode,
                doc_id="",
                language=explicit_lang or lang,
                register=reg,
                explicit_intent="switch_topic",
            )

    # 13. Default continue or establish initial topic
    return TransitionProposal(
        transition=TransitionType.CONTINUE_TOPIC,
        reason="continue_or_start_general_topic",
        transition_id=tid,
        topic_label=_extract_topic_label(raw, route_mode) if state.current_topic is None else state.current_topic.label,
        topic_mode=route_mode if state.current_topic is None else (route_mode if route_mode != "casual" else state.current_topic.mode),
        doc_id="" if not _BOOK_EXPLICIT_RE.search(low) else (doc_id or ""),
        language=explicit_lang or lang,
        register=reg,
        explicit_intent="converse",
    )


# ---------------------------------------------------------------------------
# Pure Deterministic State Transition Engine
# ---------------------------------------------------------------------------

def _push_paused_topic(state: DialogueState, entry: TopicEntry, now: float) -> None:
    if not entry.label:
        return
    entry_copy = copy.deepcopy(entry)
    entry_copy.paused_at = now
    entry_copy.expires_at = now + DEFAULT_TOPIC_TTL_SECONDS
    state.paused_topics = [t for t in state.paused_topics if t.label != entry_copy.label or t.doc_id != entry_copy.doc_id]
    state.paused_topics.append(entry_copy)
    if len(state.paused_topics) > MAX_PAUSED_TOPICS:
        del state.paused_topics[:-MAX_PAUSED_TOPICS]


def _pop_paused_topic(state: DialogueState, query: str | None = None) -> TopicEntry | None:
    if not state.paused_topics:
        return None
    if query:
        q = query.lower()
        for idx in range(len(state.paused_topics) - 1, -1, -1):
            t = state.paused_topics[idx]
            if (t.label and t.label.lower() in q) or (t.doc_id and "book" in q):
                return state.paused_topics.pop(idx)
    return state.paused_topics.pop()


def _record_terminal_task(state: DialogueState, task: TaskState) -> None:
    if task.task_id and task.task_id not in state.terminal_task_ids:
        state.terminal_task_ids.append(task.task_id)
        if len(state.terminal_task_ids) > MAX_TERMINAL_TASKS:
            del state.terminal_task_ids[:-MAX_TERMINAL_TASKS]


def apply_transition(
    current: DialogueState,
    proposal: TransitionProposal,
    *,
    now: float | None = None,
) -> TransitionResult:
    """Apply a typed transition deterministically to a copy of `current`."""
    ts = time.time() if now is None else now
    nxt = copy.deepcopy(current)
    nxt.prune_expired(ts)

    # Idempotency check
    if proposal.transition_id and proposal.transition_id in nxt.applied_transition_ids:
        return TransitionResult(ok=True, applied=False, status="duplicate_noop", state=nxt)

    spec = TRANSITION_TABLE.get(proposal.transition)
    if spec is None:
        return TransitionResult(
            ok=False,
            applied=False,
            status="invalid_transition",
            state=current,
            error=f"Unknown transition: {proposal.transition}",
        )
    valid_sources, dest_lifecycle, invalidated_fields = spec
    if nxt.lifecycle not in valid_sources:
        return TransitionResult(
            ok=False,
            applied=False,
            status="invalid_transition",
            state=current,
            error=f"Transition {proposal.transition.value} not allowed from {nxt.lifecycle.value}.",
        )

    tr = proposal.transition
    # Preconditions for terminal/task transitions
    if tr in (TransitionType.COMPLETE_TASK, TransitionType.CANCEL_TASK) and nxt.active_task is None:
        return TransitionResult(
            ok=False,
            applied=False,
            status="invalid_transition",
            state=current,
            error=f"Cannot {tr.value} without an active task.",
        )
    if tr == TransitionType.PAUSE_TASK and nxt.active_task is None:
        return TransitionResult(
            ok=False,
            applied=False,
            status="invalid_transition",
            state=current,
            error="Cannot PAUSE_TASK without an active task.",
        )
    if tr == TransitionType.RESUME_TASK and not nxt.paused_tasks and not (nxt.active_task and nxt.active_task.status == TaskStatus.PAUSED):
        return TransitionResult(
            ok=False,
            applied=False,
            status="invalid_transition",
            state=current,
            error="Cannot RESUME_TASK without a paused task.",
        )

    # Apply transition-specific semantics
    if tr == TransitionType.NEW_CONVERSATION:
        nxt.current_topic = None
        nxt.paused_topics.clear()
        nxt.active_task = None
        nxt.paused_tasks.clear()
        nxt.pending_question = None
        nxt.emotional_context = None
        nxt.pending_clarification = None
        nxt.pending_action = None
        nxt.previous_assistant_action = None
        nxt.explicit_user_intent = None
        nxt.answer_completion = AnswerCompletionState.IDLE
        nxt.correction_version = 0
        nxt.session_generation += 1

    elif tr == TransitionType.RESET_SESSION:
        nxt.current_topic = None
        nxt.paused_topics.clear()
        nxt.active_task = None
        nxt.paused_tasks.clear()
        nxt.pending_question = None
        nxt.pending_clarification = None
        nxt.pending_action = None
        nxt.previous_assistant_action = None
        nxt.explicit_user_intent = None
        nxt.active_doc_id = None
        nxt.answer_completion = AnswerCompletionState.IDLE
        nxt.correction_version = 0
        nxt.session_generation += 1

    elif tr == TransitionType.SWITCH_TOPIC:
        if nxt.current_topic is not None:
            _push_paused_topic(nxt, nxt.current_topic, ts)
        if nxt.active_task is not None and nxt.active_task.status in (TaskStatus.ACTIVE, TaskStatus.WAITING_FOR_USER):
            paused = nxt.active_task
            paused.status = TaskStatus.PAUSED
            paused.updated_at = ts
            nxt.paused_tasks.append(paused)
            if len(nxt.paused_tasks) > MAX_PAUSED_TOPICS:
                del nxt.paused_tasks[:-MAX_PAUSED_TOPICS]
            nxt.active_task = None
        nxt.pending_question = None
        nxt.pending_clarification = None
        nxt.pending_action = None
        new_doc = proposal.doc_id if proposal.doc_id is not None else ""
        nxt.current_topic = TopicEntry(
            topic_id=_make_id("top"),
            label=_clip(proposal.topic_label, MAX_LABEL_CHARS) or "general",
            mode=proposal.topic_mode or "general_knowledge",
            doc_id=new_doc,
            paused_at=0.0,
            expires_at=ts + DEFAULT_TOPIC_TTL_SECONDS,
        )
        if new_doc and new_doc not in nxt.authorized_doc_refs:
            nxt.authorized_doc_refs.append(new_doc)
            if len(nxt.authorized_doc_refs) > MAX_DOC_REFS:
                del nxt.authorized_doc_refs[:-MAX_DOC_REFS]
        nxt.active_doc_id = new_doc or nxt.active_doc_id

    elif tr == TransitionType.START_TASK:
        if nxt.active_task is not None and nxt.active_task.status in (TaskStatus.ACTIVE, TaskStatus.WAITING_FOR_USER):
            prev = nxt.active_task
            prev.status = TaskStatus.PAUSED
            prev.updated_at = ts
            nxt.paused_tasks.append(prev)
            if len(nxt.paused_tasks) > MAX_PAUSED_TOPICS:
                del nxt.paused_tasks[:-MAX_PAUSED_TOPICS]
        if nxt.current_topic is not None:
            _push_paused_topic(nxt, nxt.current_topic, ts)
        auth_docs = [proposal.doc_id] if proposal.doc_id else []
        nxt.active_task = TaskState(
            task_id=_make_id("task"),
            objective=_clip(proposal.task_objective, MAX_OBJECTIVE_CHARS) or "user_task",
            status=TaskStatus.ACTIVE,
            constraints={k: v for k, v in list(proposal.constraint_updates.items())[:MAX_TASK_CONSTRAINTS]},
            authorized_doc_ids=auth_docs,
            state_version=1,
            updated_at=ts,
        )
        nxt.current_topic = TopicEntry(
            topic_id=_make_id("top"),
            label=_clip(proposal.topic_label, MAX_LABEL_CHARS) or "task",
            mode=proposal.topic_mode or "creative_writing",
            doc_id=proposal.doc_id or "",
            expires_at=ts + DEFAULT_TOPIC_TTL_SECONDS,
        )
        nxt.pending_question = None
        nxt.pending_clarification = None
        nxt.pending_action = None

    elif tr == TransitionType.PAUSE_TASK:
        if nxt.active_task is not None:
            t = nxt.active_task
            t.status = TaskStatus.PAUSED
            t.updated_at = ts
            nxt.paused_tasks.append(t)
            if len(nxt.paused_tasks) > MAX_PAUSED_TOPICS:
                del nxt.paused_tasks[:-MAX_PAUSED_TOPICS]
            nxt.active_task = None
        nxt.pending_action = None

    elif tr == TransitionType.RESUME_TASK:
        resumed: TaskState | None = None
        if nxt.active_task and nxt.active_task.status == TaskStatus.PAUSED:
            resumed = nxt.active_task
        elif nxt.paused_tasks:
            resumed = nxt.paused_tasks.pop()
        if resumed and resumed.task_id not in nxt.terminal_task_ids:
            if nxt.active_task and nxt.active_task.task_id != resumed.task_id and nxt.active_task.status in (TaskStatus.ACTIVE, TaskStatus.WAITING_FOR_USER):
                prev = nxt.active_task
                prev.status = TaskStatus.PAUSED
                nxt.paused_tasks.append(prev)
            resumed.status = TaskStatus.ACTIVE
            resumed.state_version += 1
            resumed.updated_at = ts
            nxt.active_task = resumed
            # Restore matching paused topic if present
            popped = _pop_paused_topic(nxt, proposal.resume_topic_query or resumed.objective)
            if popped is not None:
                nxt.current_topic = popped
        nxt.pending_clarification = None

    elif tr == TransitionType.COMPLETE_TASK:
        target = nxt.active_task if nxt.active_task is not None else (nxt.paused_tasks.pop() if nxt.paused_tasks else None)
        if target is not None:
            target.status = TaskStatus.COMPLETED
            target.updated_at = ts
            _record_terminal_task(nxt, target)
        nxt.active_task = None
        nxt.pending_question = None
        nxt.pending_clarification = None
        nxt.pending_action = None
        nxt.answer_completion = AnswerCompletionState.COMPLETE

    elif tr == TransitionType.CANCEL_TASK:
        target = nxt.active_task if nxt.active_task is not None else (nxt.paused_tasks.pop() if nxt.paused_tasks else None)
        if target is not None:
            target.status = TaskStatus.CANCELLED
            target.updated_at = ts
            _record_terminal_task(nxt, target)
        nxt.active_task = None
        nxt.pending_question = None
        nxt.pending_clarification = None
        nxt.pending_action = None
        nxt.answer_completion = AnswerCompletionState.CANCELLED

    elif tr == TransitionType.ASK_CLARIFICATION:
        nxt.pending_clarification = _clip(proposal.pending_clarification, MAX_CUE_CHARS)
        if nxt.active_task is not None:
            nxt.active_task.status = TaskStatus.WAITING_FOR_USER
            nxt.active_task.pending_clarification = nxt.pending_clarification
            nxt.active_task.state_version += 1
            nxt.active_task.updated_at = ts

    elif tr == TransitionType.ANSWER_CLARIFICATION:
        nxt.pending_clarification = None
        nxt.pending_question = None
        if nxt.active_task is not None:
            nxt.active_task.status = TaskStatus.ACTIVE
            nxt.active_task.pending_clarification = None
            for k, v in proposal.constraint_updates.items():
                if len(nxt.active_task.constraints) < MAX_TASK_CONSTRAINTS or k in nxt.active_task.constraints:
                    nxt.active_task.constraints[str(k)[:40]] = str(v)[:100]
            nxt.active_task.state_version += 1
            nxt.active_task.updated_at = ts

    elif tr == TransitionType.CORRECT_STATE:
        nxt.correction_version += 1
        nxt.pending_clarification = None
        if proposal.language:
            nxt.language = proposal.language
        if nxt.active_task is not None and proposal.constraint_updates:
            for k, v in proposal.constraint_updates.items():
                if len(nxt.active_task.constraints) < MAX_TASK_CONSTRAINTS or k in nxt.active_task.constraints:
                    nxt.active_task.constraints[str(k)[:40]] = str(v)[:100]
            nxt.active_task.state_version += 1
            nxt.active_task.updated_at = ts

    elif tr == TransitionType.CONTINUE_TOPIC:
        if not proposal.preserve_context:
            if proposal.resume_topic_query and nxt.paused_topics:
                resumed_top = _pop_paused_topic(nxt, proposal.resume_topic_query)
                if resumed_top is not None:
                    if nxt.current_topic is not None:
                        _push_paused_topic(nxt, nxt.current_topic, ts)
                    nxt.current_topic = resumed_top
            elif proposal.topic_label:
                nxt.current_topic = TopicEntry(
                    topic_id=nxt.current_topic.topic_id if nxt.current_topic else _make_id("top"),
                    label=_clip(proposal.topic_label, MAX_LABEL_CHARS) or "general",
                    mode=proposal.topic_mode or (nxt.current_topic.mode if nxt.current_topic else "casual"),
                    doc_id=proposal.doc_id if proposal.doc_id is not None else (nxt.current_topic.doc_id if nxt.current_topic else ""),
                    expires_at=ts + DEFAULT_TOPIC_TTL_SECONDS,
                )
            nxt.pending_clarification = None

    # Common post-transition updates
    nxt.lifecycle = dest_lifecycle
    if proposal.language:
        nxt.language = proposal.language
    if proposal.register:
        nxt.register = proposal.register
    if proposal.explicit_intent:
        nxt.explicit_user_intent = _clip(proposal.explicit_intent, MAX_LABEL_CHARS)
    if proposal.pending_question is not None:
        nxt.pending_question = _clip(proposal.pending_question, MAX_CUE_CHARS)
    if proposal.pending_action is not None:
        nxt.pending_action = _clip(proposal.pending_action, MAX_CUE_CHARS)
    if proposal.previous_assistant_action is not None:
        nxt.previous_assistant_action = _clip(proposal.previous_assistant_action, MAX_CUE_CHARS)
    if proposal.answer_completion is not None:
        nxt.answer_completion = proposal.answer_completion
    if proposal.clear_emotional_context or tr == TransitionType.RESET_SESSION:
        nxt.emotional_context = None
    elif proposal.emotional_context_update is not None:
        nxt.emotional_context = dict(proposal.emotional_context_update)
    nxt.state_version += 1
    nxt.context_expires_at = ts + DEFAULT_CONTEXT_TTL_SECONDS
    nxt.last_transition = tr.value
    nxt.last_transition_reason = proposal.reason
    nxt.last_transition_id = proposal.transition_id
    if proposal.transition_id:
        nxt.applied_transition_ids.append(proposal.transition_id)
        if len(nxt.applied_transition_ids) > MAX_APPLIED_TRANSITIONS:
            del nxt.applied_transition_ids[:-MAX_APPLIED_TRANSITIONS]

    return TransitionResult(
        ok=True,
        applied=True,
        status="applied",
        state=nxt,
        invalidated_fields=invalidated_fields,
    )


def render_dialogue_state_context(state: DialogueState, *, is_short_social: bool = False) -> str:
    """Render a minimal, safe dialogue-state directive for the system prompt.

    Never injects paused topics into unrelated turns or greetings, and never
    includes raw retrieved document passages or persistent personal facts.
    """
    if is_short_social or state.invalidated:
        return ""
    lines: list[str] = []
    if state.active_task and state.active_task.status in (TaskStatus.ACTIVE, TaskStatus.WAITING_FOR_USER):
        lines.append(f"Active task ({state.active_task.status.value}): {state.active_task.objective}")
        if state.active_task.constraints:
            c_str = "; ".join(f"{k}={v}" for k, v in state.active_task.constraints.items())
            lines.append(f"Task constraints: {c_str}")
    if state.pending_clarification:
        lines.append(f"Pending clarification: {state.pending_clarification}")
    if state.correction_version > 0 and state.language:
        lines.append(f"Active conversational correction v{state.correction_version} (language={state.language}).")
    if not lines:
        return ""
    return "[Dialogue State]\n" + "\n".join(lines)


# ---------------------------------------------------------------------------
# Thread-Safe Compare-and-Swap Store + Privacy/Deletion & Checkpoint Integration
# ---------------------------------------------------------------------------

def _matches_terms(text: str | None, terms: tuple[str, ...] | set[str]) -> bool:
    if not text or not terms:
        return False
    low = text.lower()
    for t in terms:
        tok = (t or "").strip().lower()
        if len(tok) >= 3 and tok in low:
            return True
        if len(tok) == 2 and re.search(rf"\b{re.escape(tok)}\b", low):
            return True
    return False


def _scrub_task_for_terms_and_doc(
    task: TaskState,
    *,
    removed_doc_id: str | None = None,
    authorized_doc_ids: set[str] | None = None,
    terms: tuple[str, ...] = (),
) -> tuple[bool, bool]:
    """Scrub a TaskState for revoked doc IDs and forgotten terms.

    Returns (drop_task, modified).
    """
    modified = False
    if terms:
        if _matches_terms(task.objective, terms) or any(
            _matches_terms(v, terms) for v in task.constraints.values()
        ):
            return True, True
        if task.pending_clarification and _matches_terms(task.pending_clarification, terms):
            task.pending_clarification = None
            modified = True
    if removed_doc_id and removed_doc_id in task.authorized_doc_ids:
        task.authorized_doc_ids = [d for d in task.authorized_doc_ids if d != removed_doc_id]
        modified = True
    if authorized_doc_ids is not None:
        filtered = [d for d in task.authorized_doc_ids if d in authorized_doc_ids]
        if len(filtered) != len(task.authorized_doc_ids):
            task.authorized_doc_ids = filtered
            modified = True
    return False, modified


class DialogueStateStore:
    """Authoritative in-process session store for `DialogueState` with CAS concurrency control."""

    def __init__(self, *, max_sessions: int = 512) -> None:
        self._lock = threading.RLock()
        self._max_sessions = max(16, int(max_sessions))
        self._states: OrderedDict[tuple[str, str, str, str], DialogueState] = OrderedDict()

    def _evict_if_needed(self) -> None:
        while len(self._states) > self._max_sessions:
            self._states.popitem(last=False)

    @staticmethod
    def _key(user_id: str, profile_id: str, project_id: str, conversation_id: str) -> tuple[str, str, str, str]:
        return (
            user_id.strip(),
            profile_id.strip(),
            (project_id or "").strip(),
            (conversation_id or "").strip(),
        )

    def get_state(
        self,
        *,
        user_id: str,
        profile_id: str,
        conversation_id: str,
        project_id: str = "",
        deletion_fence_version: int = 0,
        consent_version: int = 0,
        active_doc_id: str | None = None,
    ) -> DialogueState:
        k = self._key(user_id, profile_id, project_id, conversation_id)
        with self._lock:
            existing = self._states.get(k)
            if existing is None:
                st = DialogueState(
                    user_id=k[0],
                    profile_id=k[1],
                    conversation_id=k[3],
                    project_id=k[2],
                    deletion_fence_version=int(deletion_fence_version),
                    consent_version=int(consent_version),
                    active_doc_id=active_doc_id,
                    authorized_doc_refs=[active_doc_id] if active_doc_id else [],
                )
                self._states[k] = st
                self._states.move_to_end(k)
                self._evict_if_needed()
                return copy.deepcopy(st)
            existing.prune_expired()
            self._states.move_to_end(k)
            return copy.deepcopy(existing)

    def commit_transition(
        self,
        proposal: TransitionProposal,
        *,
        user_id: str,
        profile_id: str,
        conversation_id: str,
        project_id: str = "",
        expected_state_version: int,
        expected_deletion_fence: int,
        expected_consent_version: int,
        live_deletion_fence: int,
        live_consent_version: int,
        now: float | None = None,
    ) -> TransitionResult:
        """Commit a transition using strict CAS + deletion-fence + consent-version validation."""
        k = self._key(user_id, profile_id, project_id, conversation_id)
        with self._lock:
            cur = self._states.get(k)
            if cur is None:
                cur = DialogueState(
                    user_id=k[0],
                    profile_id=k[1],
                    conversation_id=k[3],
                    project_id=k[2],
                    deletion_fence_version=int(expected_deletion_fence),
                    consent_version=int(expected_consent_version),
                )
                self._states[k] = cur

            # Privacy & authorization gates: reject stale snapshots before applying.
            if int(live_deletion_fence) != int(expected_deletion_fence):
                return TransitionResult(
                    ok=False,
                    applied=False,
                    status="fence_stale",
                    state=copy.deepcopy(cur),
                    error=f"Deletion fence moved ({expected_deletion_fence} -> {live_deletion_fence}); state commit rejected.",
                )
            if int(live_consent_version) != int(expected_consent_version):
                return TransitionResult(
                    ok=False,
                    applied=False,
                    status="consent_stale",
                    state=copy.deepcopy(cur),
                    error=f"Consent version moved ({expected_consent_version} -> {live_consent_version}); state commit rejected.",
                )
            if cur.state_version != expected_state_version:
                return TransitionResult(
                    ok=False,
                    applied=False,
                    status="version_conflict",
                    state=copy.deepcopy(cur),
                    error=f"State version conflict: expected {expected_state_version}, current {cur.state_version}.",
                )

            res = apply_transition(cur, proposal, now=now)
            if res.ok and res.applied:
                res.state.deletion_fence_version = int(live_deletion_fence)
                res.state.consent_version = int(live_consent_version)
                res.state.invalidated = False
                self._states[k] = copy.deepcopy(res.state)
                self._states.move_to_end(k)
                self._evict_if_needed()
            return res

    def update_post_response(
        self,
        *,
        user_id: str,
        profile_id: str,
        conversation_id: str,
        project_id: str = "",
        expected_state_version: int,
        expected_deletion_fence: int,
        live_deletion_fence: int,
        answer_completion: AnswerCompletionState,
        previous_assistant_action: str | None = None,
        pending_question: str | None = None,
    ) -> bool:
        """Record response completion metadata safely; rejects stale/deleted in-flight turns."""
        if int(live_deletion_fence) != int(expected_deletion_fence):
            return False
        k = self._key(user_id, profile_id, project_id, conversation_id)
        with self._lock:
            cur = self._states.get(k)
            if cur is None or cur.state_version != expected_state_version:
                return False
            cur.answer_completion = answer_completion
            if previous_assistant_action is not None:
                cur.previous_assistant_action = _clip(previous_assistant_action, MAX_CUE_CHARS)
            if pending_question is not None:
                cur.pending_question = _clip(pending_question, MAX_CUE_CHARS)
            return True

    def invalidate_for_deletion(
        self,
        user_id: str,
        profile_id: str,
        *,
        new_fence_version: int,
        project_id: str | None = None,
        doc_id: str | None = None,
        conversation_id: str | None = None,
        redaction_terms: set[str] | tuple[str, ...] = (),
        clear_all: bool = False,
    ) -> int:
        """Scrub or invalidate dialogue-state fields impacted by a deletion event.

        Returns the number of state entries invalidated/updated.
        """
        uid = user_id.strip()
        pid = profile_id.strip()
        terms = tuple(t for t in redaction_terms if t and len(t.strip()) >= 2)
        touched = 0
        with self._lock:
            for k, st in list(self._states.items()):
                if k[0] != uid or k[1] != pid:
                    continue
                if project_id is not None and k[2] != project_id.strip():
                    continue
                if conversation_id is not None and k[3] != conversation_id.strip():
                    continue
                modified = False
                if clear_all:
                    st.current_topic = None
                    st.paused_topics.clear()
                    st.active_task = None
                    st.paused_tasks.clear()
                    st.pending_question = None
                    st.pending_clarification = None
                    st.pending_action = None
                    st.previous_assistant_action = None
                    st.explicit_user_intent = None
                    st.emotional_context = None
                    st.invalidated = True
                    st.lifecycle = DialogueLifecycle.IDLE
                    modified = True
                else:
                    if doc_id:
                        if st.active_doc_id == doc_id:
                            st.active_doc_id = None
                            modified = True
                        if doc_id in st.authorized_doc_refs:
                            st.authorized_doc_refs = [d for d in st.authorized_doc_refs if d != doc_id]
                            modified = True
                        if st.current_topic and st.current_topic.doc_id == doc_id:
                            st.current_topic = None
                            modified = True
                        kept_t = [t for t in st.paused_topics if t.doc_id != doc_id]
                        if len(kept_t) != len(st.paused_topics):
                            st.paused_topics = kept_t
                            modified = True
                        if st.active_task:
                            _drop, _mod = _scrub_task_for_terms_and_doc(st.active_task, removed_doc_id=doc_id)
                            if _mod:
                                modified = True
                        for pt in st.paused_tasks:
                            _drop, _mod = _scrub_task_for_terms_and_doc(pt, removed_doc_id=doc_id)
                            if _mod:
                                modified = True
                    if terms:
                        if st.current_topic and _matches_terms(st.current_topic.label, terms):
                            st.current_topic = None
                            modified = True
                        kept_t = [t for t in st.paused_topics if not _matches_terms(t.label, terms)]
                        if len(kept_t) != len(st.paused_topics):
                            st.paused_topics = kept_t
                            modified = True
                        if st.active_task:
                            _drop, _mod = _scrub_task_for_terms_and_doc(st.active_task, terms=terms)
                            if _drop:
                                st.active_task = None
                                modified = True
                            elif _mod:
                                modified = True
                        kept_pt: list[TaskState] = []
                        for pt in st.paused_tasks:
                            _drop, _mod = _scrub_task_for_terms_and_doc(pt, terms=terms)
                            if _drop:
                                modified = True
                                continue
                            if _mod:
                                modified = True
                            kept_pt.append(pt)
                        st.paused_tasks = kept_pt
                        for attr in ("pending_question", "pending_clarification", "pending_action", "previous_assistant_action"):
                            val = getattr(st, attr)
                            if _matches_terms(val, terms):
                                setattr(st, attr, None)
                                modified = True
                if int(new_fence_version) > st.deletion_fence_version:
                    st.deletion_fence_version = int(new_fence_version)
                    # Deletion always invalidates temporary emotional context so forgotten info cannot resurface
                    if st.emotional_context is not None:
                        st.emotional_context = None
                    modified = True
                if modified:
                    st.state_version += 1
                    touched += 1
        return touched

    def invalidate_document(
        self,
        user_id: str,
        profile_id: str,
        *,
        removed_doc_id: str,
        new_doc_id: str | None = None,
    ) -> int:
        """Remove revoked/removed document references across the owner's dialogue states."""
        return self.invalidate_for_deletion(
            user_id,
            profile_id,
            new_fence_version=0,
            doc_id=removed_doc_id,
        )

    def reset_session(
        self,
        user_id: str,
        profile_id: str,
        conversation_id: str,
        project_id: str = "",
    ) -> DialogueState:
        k = self._key(user_id, profile_id, project_id, conversation_id)
        with self._lock:
            cur = self._states.get(k)
            if cur is None:
                return self.get_state(
                    user_id=user_id,
                    profile_id=profile_id,
                    conversation_id=conversation_id,
                    project_id=project_id,
                )
            res = apply_transition(
                cur,
                TransitionProposal(transition=TransitionType.RESET_SESSION, reason="explicit_session_reset"),
            )
            self._states[k] = copy.deepcopy(res.state)
            return copy.deepcopy(res.state)

    def save_authorized_checkpoint(
        self,
        memory_store: MemoryStore,
        scope: MemoryScope,
        *,
        expected_fence_version: int,
        request_permission: bool = True,
    ) -> dict[str, Any]:
        """Persist dialogue state via Phase 05.1 checkpoint store ONLY when authorized."""
        st = self.get_state(
            user_id=scope.user_id,
            profile_id=scope.profile_id,
            conversation_id=scope.conversation_id,
            project_id=scope.project_id,
        )
        payload = st.to_checkpoint_dict()
        res = memory_store.save_checkpoint(
            scope,
            payload,
            expected_fence_version=expected_fence_version,
            require_consent=True,
            request_permission=request_permission,
        )
        return {"ok": res.ok, "status": res.status, "error": res.error, "data": res.data}

    def restore_authorized_checkpoint(
        self,
        memory_store: MemoryStore,
        scope: MemoryScope,
        *,
        live_deletion_fence: int,
        live_consent_version: int,
        authorized_doc_ids: set[str] | None = None,
        request_permission: bool = True,
    ) -> dict[str, Any]:
        """Restore dialogue state only if schema, owner scope, fence, consent & TTL are valid."""
        res = memory_store.restore_checkpoint(
            scope,
            require_consent=True,
            request_permission=request_permission,
        )
        if not res.ok:
            return {"ok": False, "status": res.status, "error": res.error, "state": None}
        cp = res.data
        raw_state = cp.state_data
        try:
            st = DialogueState.from_checkpoint_dict(raw_state)
        except Exception as exc:
            return {"ok": False, "status": "incompatible_schema", "error": str(exc), "state": None}

        # Owner isolation guard
        if (st.user_id, st.profile_id) != (scope.user_id.strip(), scope.profile_id.strip()):
            return {"ok": False, "status": "scope_mismatch", "error": "Checkpoint owner does not match request scope.", "state": None}
        # Deletion fence guard: reject stale checkpoints predating a deletion event
        if st.deletion_fence_version < int(live_deletion_fence):
            return {
                "ok": False,
                "status": "stale_fence",
                "error": f"Checkpoint fence {st.deletion_fence_version} predates live fence {live_deletion_fence}.",
                "state": None,
            }
        # Consent version guard (never bypass falsy consent_version == 0)
        if int(st.consent_version) != int(live_consent_version):
            return {
                "ok": False,
                "status": "stale_consent",
                "error": f"Checkpoint consent version {st.consent_version} does not match live consent {live_consent_version}.",
                "state": None,
            }
        # Document authorization guard (including nested task doc IDs)
        if authorized_doc_ids is not None:
            st.authorized_doc_refs = [d for d in st.authorized_doc_refs if d in authorized_doc_ids]
            if st.active_doc_id and st.active_doc_id not in authorized_doc_ids:
                st.active_doc_id = None
            st.paused_topics = [t for t in st.paused_topics if not t.doc_id or t.doc_id in authorized_doc_ids]
            if st.current_topic and st.current_topic.doc_id and st.current_topic.doc_id not in authorized_doc_ids:
                st.current_topic = None
            if st.active_task:
                _scrub_task_for_terms_and_doc(st.active_task, authorized_doc_ids=authorized_doc_ids)
            for pt in st.paused_tasks:
                _scrub_task_for_terms_and_doc(pt, authorized_doc_ids=authorized_doc_ids)
        # Expire check MUST run before prune_expired() zeroes context_expires_at.
        if st.is_expired():
            return {"ok": False, "status": "expired", "error": "Checkpoint dialogue state expired.", "state": None}
        st.prune_expired()

        k = self._key(scope.user_id, scope.profile_id, scope.project_id, scope.conversation_id)
        with self._lock:
            self._states[k] = copy.deepcopy(st)
            self._states.move_to_end(k)
            self._evict_if_needed()
        return {"ok": True, "status": "restored", "error": None, "state": copy.deepcopy(st)}
