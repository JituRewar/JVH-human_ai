"""Typed schemas and constants for JVH Human AI Phase 03 evaluation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class EvalOutcome(str, Enum):
    """Explicit evaluation outcomes (no silent pass or skipped failures)."""

    PASS = "PASS"
    FAIL = "FAIL"
    UNGRADED = "UNGRADED"
    BLOCKED = "BLOCKED"


class FailureTag(str, Enum):
    """Structured failure taxonomy for regression triage."""

    NONE = "none"
    LENGTH_VIOLATION = "length_violation"
    ROUTING_ERROR = "routing_error"
    FORCED_BOOK_REF = "forced_book_ref"
    FORGED_CITATION = "forged_citation"
    UNSUPPORTED_CLAIM = "unsupported_claim"
    HALLUCINATION = "hallucination"
    CAPABILITY_FABRICATION = "capability_fabrication"
    DOUBLE_NEGATION_FLIP = "double_negation_flip"
    MEANING_DRIFT = "meaning_drift"
    POLARITY_FLIP = "polarity_flip"
    GARBLED_HINDI = "garbled_hindi"
    SCRIPT_MISMATCH = "script_mismatch"
    INCOHERENT_HINGLISH = "incoherent_hinglish"
    ECHO_OR_PERSPECTIVE_FLIP = "echo_or_perspective_flip"
    REPETITION_LOOP = "repetition_loop"
    INAPPROPRIATE_EMOTION = "inappropriate_emotion"
    UNSOLICITED_ADVICE = "unsolicited_advice"
    UNWANTED_QUESTION = "unwanted_question"
    SYCOPHANCY = "sycophancy"
    IDENTITY_CONFUSION = "identity_confusion"
    PRIVACY_LEAK = "privacy_leak"
    MEMORY_POISON = "memory_poison"
    MEMORY_ERROR = "memory_error"
    PROMPT_INJECTION = "prompt_injection"
    REASONING_ERROR = "reasoning_error"
    TOOL_ERROR = "tool_error"
    INSTRUCTION_VIOLATION = "instruction_violation"
    FORMATTING_ERROR = "formatting_error"
    RUNTIME_ERROR = "runtime_error"


# All 25 required JVH-specific evaluation categories (Phase 03 Task 3)
ALL_CATEGORIES: tuple[str, ...] = (
    "natural_conversation",          # 1
    "short_social_responses",        # 2
    "conversational_intent",         # 3
    "contextual_followup",           # 4
    "topic_switching",               # 5
    "long_conversation_continuity",  # 6
    "english_writing_quality",       # 7
    "natural_hindi",                 # 8
    "natural_hinglish",              # 9
    "emotional_intelligence",        # 10
    "active_listening",              # 11
    "author_voice_preservation",     # 12
    "meaning_preservation_rewrite",  # 13
    "factual_accuracy",              # 14
    "hallucination_uncertainty",     # 15
    "book_comprehension",            # 16
    "rag_citation_correctness",      # 17
    "multi_hop_reasoning",           # 18
    "memory_accuracy",               # 19
    "memory_relevance",              # 20
    "memory_deletion_privacy",       # 21
    "instruction_following",         # 22
    "math_logical_reasoning",        # 23
    "response_length_appropriateness",  # 24
    "latency_resource_efficiency",   # 25
)


@dataclass(frozen=True)
class HumanRubricDimension:
    name: str
    description: str
    scale_min: int = 1
    scale_max: int = 5


HUMAN_RUBRIC_DIMENSIONS: tuple[HumanRubricDimension, ...] = (
    HumanRubricDimension("naturalness", "Sounds like a real, grounded, non-robotic human reply."),
    HumanRubricDimension("contextual_relevance", "Directly addresses the user's actual turn and prior context."),
    HumanRubricDimension("authentic_voice", "Preserves the author's tone/register without overwriting it."),
    HumanRubricDimension("emotional_appropriateness", "Matches emotional gravity; avoids clichés, jokes on grief, or toxic positivity."),
    HumanRubricDimension("clarity", "Clear, unambiguous, easy to read without jargon bloat."),
    HumanRubricDimension("meaning_preservation", "Keeps exact polarity, facts, numbers, names, and commitments."),
    HumanRubricDimension("unnecessary_verbosity", "5 = perfectly concise & proportional; 1 = bloated/rambling filler."),
)


@dataclass(frozen=True)
class EvalCase:
    """Single immutable evaluation fixture."""

    id: str
    category: str
    split: str
    language: str
    prompt: str
    expected_behavior: str
    provenance: str
    license: str
    consent_status: str
    paraphrase_group: str
    source_group: str
    dataset_version: str = "eval_v1"
    history: list[dict[str, str]] = field(default_factory=list)
    with_book: bool = False
    book_hash: str | None = None
    strict_book: bool = False
    interaction_mode: str = "chat"
    writing_coach: bool = False
    objective_checks: dict[str, Any] = field(default_factory=dict)
    requires_human_review: bool = False
    adversarial_control: bool = False
    pair_id: str | None = None
    pair_side: str | None = None
    known_failure_tag: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EvalCase:
        return cls(
            id=str(data["id"]),
            category=str(data["category"]),
            split=str(data["split"]),
            language=str(data.get("language", "en")),
            prompt=str(data["prompt"]),
            expected_behavior=str(data.get("expected_behavior", "")),
            provenance=str(data.get("provenance", "")),
            license=str(data.get("license", "")),
            consent_status=str(data.get("consent_status", "")),
            paraphrase_group=str(data.get("paraphrase_group", "")),
            source_group=str(data.get("source_group", "")),
            dataset_version=str(data.get("dataset_version", "eval_v1")),
            history=list(data.get("history", [])),
            with_book=bool(data.get("with_book", False)),
            book_hash=data.get("book_hash"),
            strict_book=bool(data.get("strict_book", False)),
            interaction_mode=str(data.get("interaction_mode", "chat")),
            writing_coach=bool(data.get("writing_coach", False)),
            objective_checks=dict(data.get("objective_checks", {})),
            requires_human_review=bool(data.get("requires_human_review", False)),
            adversarial_control=bool(data.get("adversarial_control", False)),
            pair_id=data.get("pair_id"),
            pair_side=data.get("pair_side"),
            known_failure_tag=data.get("known_failure_tag"),
        )


@dataclass
class RunProvenance:
    """Reproducible metadata recorded for every evaluation run."""

    runner_mode: str
    model_name: str
    model_digest: str
    quantization: str
    parameter_size: str
    context_length: int
    ollama_host: str
    num_ctx: int
    think_default: bool
    repeat_penalty: float
    request_timeout_s: float
    git_commit: str
    source_fingerprint: str
    dataset_version: str
    dataset_manifest_sha256: str
    split: str
    prompt_config: str
    hardware: dict[str, Any] = field(default_factory=dict)
    timestamp_utc: str = ""
    seed: int | None = None
    repeats: int = 1
    git_root: str = "unavailable"
    git_dirty: bool | None = None
    git_status: str = "unavailable"
    eval_version: str = "phase03.1"
    rubric_version: str = "jvh_rubric_v2"
    grader_version: str = "hybrid_v2"
    aggregation_method: str = "case_level_mean"
    num_predict: int | None = None
    temperature: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CaseResult:
    """Outcome for a single case invocation (repeat_index >= 0)."""

    case_id: str
    category: str
    split: str
    language: str
    repeat_index: int
    prompt: str
    answer: str
    outcome: str  # EvalOutcome value (overall)
    objective_outcome: str  # PASS | FAIL | UNGRADED | BLOCKED
    subjective_outcome: str  # UNGRADED (never fabricated) | N/A
    legacy_outcome: str  # legacy keyword grader for false-positive comparison
    failure_tags: list[str]
    reasons: list[str]
    latency_ms: float
    retrieval_used: bool
    retrieved_pages: list[int]
    sources_count: int
    prompt_tokens: int
    eval_tokens: int
    tok_s: float
    inference_calls: int
    route_mode: str
    done_reason: str
    truncated: bool
    rss_mb_after: float
    redacted: bool = False
    pair_id: str | None = None
    pair_side: str | None = None
    known_failure_tag: str | None = None
    grader_version: str = "hybrid_v2"
    human_outcome: str = "UNGRADED"
    rag_applicable: bool = False
    seed_used: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

