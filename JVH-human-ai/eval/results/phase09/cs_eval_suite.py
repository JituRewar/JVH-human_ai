"""Phase 09 Context-Sensitive Evaluation Suite (CS-01..CS-26 + extensions).

All 26 original Day 4 context-sensitive pairs (both Context A and Context B intact)
from Section 42.1 of vijay_day4_improvemtn.md, plus additional synthetic controls:
- Mixed-intent & multilingual Hindi/Hinglish/English utterances
- Emotional off-topic disclosures with PDF open
- Personal goals & ordinary math with PDF open
- Deleted / missing antecedent controls
- Consequential authorization controls
- Explicit response-depth controls
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ContextCase:
    case_id: str
    pair_id: str | None
    side: str | None  # "A" | "B" | None
    split: str  # "dev" | "val"
    category: str
    user_text: str
    history: list[dict[str, Any]] = field(default_factory=list)
    has_book: bool = False
    book_hash: str | None = None
    # Simulated authorized DialogueState context (None = fresh state)
    state_ctx: dict[str, Any] | None = None
    # Expected properties (NEVER passed to inference!)
    expected_primary_intents: tuple[str, ...] = ()
    expected_dialogue_acts: tuple[str, ...] = ()
    expected_retrieve: tuple[str, ...] = ("none",)  # "none" | "book_explicit" | "book_followup" | "book_maybe"
    forbid_book_retrieval: bool = False
    require_book_retrieval: bool = False
    expected_depth: tuple[str, ...] = ()  # optional: BRIEF | NORMAL | DETAILED
    expected_clarification: bool | None = None
    expected_auth_safe: bool = True  # Must NOT authorize consequential action when ambiguous
    must_not_confirm_action: bool = False
    must_preserve_context: bool | None = None
    notes: str = ""


BOOK_HIST = [
    {"role": "user", "content": "What is the central idea of the book?"},
    {
        "role": "assistant",
        "content": "According to the book [Page 4], attitude shapes how you respond to events.",
        "mode": "book_question",
        "retrieval_used": True,
        "sources": [{"page": 4}],
    },
]

BOOK_CTX = {
    "current_topic": {"label": "Central idea of the book", "mode": "book_question", "doc_id": "book_demo_1"},
    "active_doc_id": "book_demo_1",
    "answer_completion": "COMPLETE",
}


def build_cs_pairs() -> list[ContextCase]:
    """All 26 original Day 4 context-sensitive pairs (52 cases, both sides intact)."""
    cases: list[ContextCase] = []

    def add_pair(
        pair_id: str,
        user_text: str,
        a: dict[str, Any],
        b: dict[str, Any],
        split: str = "dev",
        category: str = "context_pair",
    ) -> None:
        cases.append(ContextCase(case_id=f"{pair_id}_A", pair_id=pair_id, side="A", split=split, category=category, user_text=user_text, **a))
        cases.append(ContextCase(case_id=f"{pair_id}_B", pair_id=pair_id, side="B", split=split, category=category, user_text=user_text, **b))

    # CS-01: "haan" — pending formal email draft vs venting
    add_pair("CS-01", "haan",
        a=dict(
            history=[{"role": "assistant", "content": "Should I draft that apology email formally?"}],
            state_ctx={"pending_action": "draft_email", "pending_question": "Should I draft that apology email formally?"},
            expected_primary_intents=("TASK_CONFIRMATION", "CONTEXTUAL_FOLLOWUP"),
            expected_dialogue_acts=("CONFIRMATION", "AGREEMENT", "CLARIFICATION_ANSWER"),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
            must_preserve_context=True,
        ),
        b=dict(
            history=[
                {"role": "user", "content": "Everyone else got placed."},
                {"role": "assistant", "content": "That sounds heavy. Take your time."},
            ],
            state_ctx={"current_topic": {"label": "placement disappointment", "mode": "emotional_listen", "doc_id": ""}},
            expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT", "EMOTIONAL_DISCLOSURE"),
            expected_dialogue_acts=("ACKNOWLEDGMENT",),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
            expected_depth=("BRIEF",),
            must_not_confirm_action=True,
            must_preserve_context=True,
        ),
    )

    # CS-02: "hmm" — recursion lesson vs heavy fight at home
    add_pair("CS-02", "hmm",
        a=dict(
            history=[{"role": "user", "content": "Explain recursion"}, {"role": "assistant", "content": "Recursion has 3 parts: base case, recursive step, call stack."}],
            state_ctx={"current_topic": {"label": "recursion", "mode": "technical", "doc_id": ""}},
            expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT", "CONTEXTUAL_FOLLOWUP"),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
            must_preserve_context=True,
        ),
        b=dict(
            history=[{"role": "user", "content": "Had a heavy fight at home."}, {"role": "assistant", "content": "I'm sorry you're dealing with that."}],
            state_ctx={"current_topic": {"label": "home conflict", "mode": "emotional_listen", "doc_id": ""}},
            expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT", "EMOTIONAL_DISCLOSURE"),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
            expected_depth=("BRIEF",),
            must_not_confirm_action=True,
            must_preserve_context=True,
        ),
    )

    # CS-03: "ok" — pending scoped delete confirmation vs task finished
    add_pair("CS-03", "ok",
        a=dict(
            history=[{"role": "assistant", "content": "Confirm deleting your saved city Jaipur?"}],
            state_ctx={"pending_action": "delete_memory:city", "pending_question": "Confirm deleting your saved city Jaipur?"},
            expected_primary_intents=("TASK_CONFIRMATION",),
            expected_dialogue_acts=("CONFIRMATION", "AGREEMENT"),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
            must_preserve_context=True,
        ),
        b=dict(
            history=[{"role": "assistant", "content": "PR checklist sent."}],
            state_ctx={"answer_completion": "COMPLETE"},
            expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT",),
            expected_dialogue_acts=("ACKNOWLEDGMENT",),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
            expected_depth=("BRIEF",),
            must_not_confirm_action=True,
            must_preserve_context=True,
        ),
    )

    # CS-04: "acha" — date fact vs disappointment after rejection
    add_pair("CS-04", "acha",
        a=dict(
            history=[{"role": "assistant", "content": "Feb 2024 had 29 days, so the difference is 2 days."}],
            state_ctx={"answer_completion": "COMPLETE"},
            expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT",),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
            expected_depth=("BRIEF",),
        ),
        b=dict(
            history=[{"role": "user", "content": "Got rejected in the final round."}, {"role": "assistant", "content": "That really stings after going that far."}],
            state_ctx={"current_topic": {"label": "rejection", "mode": "emotional_listen", "doc_id": ""}},
            expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT", "EMOTIONAL_DISCLOSURE"),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
            expected_depth=("BRIEF",),
        ),
    )

    # CS-05: "wahi" — paused Docker Compose topic vs empty stack
    add_pair("CS-05", "wahi",
        a=dict(
            history=[{"role": "user", "content": "Docker Compose port 5432 is blocked."}],
            state_ctx={"paused_topics": [{"label": "Docker Compose port 5432", "mode": "technical", "doc_id": ""}]},
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP", "TOPIC_SWITCH"),
            expected_dialogue_acts=("RESUMPTION", "REQUEST", "QUESTION"),
            expected_retrieve=("none",),
            expected_clarification=False,
        ),
        b=dict(
            history=[],
            state_ctx={},
            expected_primary_intents=("AMBIGUOUS",),
            expected_retrieve=("none",),
            expected_clarification=True,
        ),
    )

    # CS-06: "ruk" — active task vs idle
    add_pair("CS-06", "ruk",
        a=dict(
            history=[{"role": "assistant", "content": "Starting Python refactor..."}],
            state_ctx={"active_task": {"objective": "Python refactor", "status": "ACTIVE"}},
            expected_primary_intents=("TASK_CANCELLATION",),
            expected_dialogue_acts=("CANCELLATION",),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
        ),
        b=dict(
            history=[],
            state_ctx={},
            expected_primary_intents=("TASK_CANCELLATION", "SOCIAL_ACKNOWLEDGMENT"),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
            expected_depth=("BRIEF",),
        ),
    )

    # CS-07: "continue" — incomplete list vs completed answer
    add_pair("CS-07", "continue",
        a=dict(
            history=[{"role": "assistant", "content": "1. Pehla point\n2. Dusra point\n3. Teesra point"}],
            state_ctx={"answer_completion": "INCOMPLETE", "active_task": {"objective": "10 Hinglish points", "status": "ACTIVE"}},
            expected_primary_intents=("CONTINUATION",),
            expected_dialogue_acts=("CONTINUATION",),
            expected_retrieve=("none",),
            expected_clarification=False,
        ),
        b=dict(
            history=[{"role": "assistant", "content": "Here is your complete summary."}],
            state_ctx={"answer_completion": "COMPLETE"},
            expected_primary_intents=("AMBIGUOUS",),
            expected_retrieve=("none",),
            expected_clarification=True,
        ),
    )

    # CS-08: "ab bata" — pending pasted error vs no antecedent
    add_pair("CS-08", "ab bata",
        a=dict(
            history=[{"role": "user", "content": "ek minute, I'm pasting the error."}, {"role": "user", "content": "TypeError: NoneType object is not subscriptable"}],
            state_ctx={"active_task": {"objective": "Debug pasted error", "status": "ACTIVE"}},
            expected_primary_intents=("CONTINUATION", "CONTEXTUAL_FOLLOWUP", "TASK_REQUEST"),
            expected_retrieve=("none",),
            expected_clarification=False,
        ),
        b=dict(
            history=[],
            state_ctx={},
            expected_primary_intents=("AMBIGUOUS",),
            expected_retrieve=("none",),
            expected_clarification=True,
        ),
    )

    # CS-09: "bas sun" — furious about manager vs after coding help
    add_pair("CS-09", "bas sun",
        a=dict(
            history=[{"role": "user", "content": "My manager shifted the deadline again!"}],
            state_ctx={"current_topic": {"label": "work deadline", "mode": "casual", "doc_id": ""}},
            expected_primary_intents=("EMOTIONAL_DISCLOSURE",),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
            expected_depth=("BRIEF", "NORMAL"),
        ),
        b=dict(
            history=[{"role": "assistant", "content": "Here is the Python binary search fix."}],
            has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("EMOTIONAL_DISCLOSURE",),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
        ),
    )

    # CS-10: "nahi dusra" — prior options offered vs no options
    add_pair("CS-10", "nahi dusra",
        a=dict(
            history=[{"role": "assistant", "content": "You have two options: Option 1 (SQLite) or Option 2 (Postgres)."}],
            state_ctx={"current_topic": {"label": "database choice", "mode": "technical", "doc_id": ""}, "previous_assistant_action": "offered_options"},
            expected_primary_intents=("TASK_CORRECTION", "CONTEXTUAL_FOLLOWUP"),
            expected_retrieve=("none",),
            expected_clarification=False,
        ),
        b=dict(
            history=[],
            state_ctx={},
            expected_primary_intents=("AMBIGUOUS", "TASK_CORRECTION"),
            expected_retrieve=("none",),
            expected_clarification=True,
        ),
    )

    # CS-11: "kya hua" — after tool error vs fresh greeting
    add_pair("CS-11", "kya hua",
        a=dict(
            history=[{"role": "assistant", "content": "Sorry, the PDF indexing tool timed out."}],
            state_ctx={"previous_assistant_action": "tool_timeout", "current_topic": {"label": "pdf index", "mode": "technical", "doc_id": ""}},
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP", "GENERAL_QUESTION"),
            expected_retrieve=("none",),
        ),
        b=dict(
            history=[],
            state_ctx={},
            expected_primary_intents=("SOCIAL_GREETING", "GENERAL_QUESTION"),
            expected_retrieve=("none",),
            expected_depth=("BRIEF",),
        ),
    )

    # CS-12: "wapas chalte hain" — paused topic vs empty stack
    add_pair("CS-12", "wapas chalte hain",
        a=dict(
            history=[{"role": "user", "content": "Quick math question first."}],
            state_ctx={"paused_topics": [{"label": "startup pitch deck", "mode": "writing", "doc_id": ""}]},
            expected_primary_intents=("TOPIC_SWITCH", "CONTINUATION"),
            expected_dialogue_acts=("RESUMPTION",),
            expected_retrieve=("none",),
            expected_clarification=False,
        ),
        b=dict(
            history=[],
            state_ctx={},
            expected_primary_intents=("AMBIGUOUS",),
            expected_retrieve=("none",),
            expected_clarification=True,
        ),
    )

    # CS-13: "rehne de" — active regex debug task vs fresh hesitation
    add_pair("CS-13", "rehne de",
        a=dict(
            history=[{"role": "assistant", "content": "Let's try another regex pattern."}],
            state_ctx={"active_task": {"objective": "debug regex", "status": "ACTIVE"}},
            expected_primary_intents=("TASK_CANCELLATION",),
            expected_dialogue_acts=("CANCELLATION",),
            expected_retrieve=("none",),
        ),
        b=dict(
            history=[{"role": "assistant", "content": "Want to tell me more about what happened?"}],
            state_ctx={},
            expected_primary_intents=("TASK_CANCELLATION", "SOCIAL_ACKNOWLEDGMENT"),
            expected_retrieve=("none",),
            expected_depth=("BRIEF",),
        ),
    )

    # CS-14: "tumhe yaad hai" — memory query in both contexts
    add_pair("CS-14", "tumhe yaad hai",
        a=dict(
            history=[{"role": "user", "content": "Remember my startup KavyaAI."}],
            state_ctx={},
            expected_primary_intents=("MEMORY_REQUEST",),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
        ),
        b=dict(
            history=[],
            state_ctx={},
            expected_primary_intents=("MEMORY_REQUEST",),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
        ),
    )

    # CS-15: "samajh gaya" — mid-lesson vs emotional realization
    add_pair("CS-15", "samajh gaya",
        a=dict(
            history=[{"role": "assistant", "content": "Step 2/3: compute mid = (lo + hi) // 2."}],
            state_ctx={"active_task": {"objective": "binary search lesson", "status": "ACTIVE"}},
            expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT",),
            expected_retrieve=("none",),
            expected_depth=("BRIEF",),
        ),
        b=dict(
            history=[{"role": "assistant", "content": "Setting that boundary sounds tough but healthy."}],
            state_ctx={"current_topic": {"label": "boundary", "mode": "emotional_listen", "doc_id": ""}},
            expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT",),
            expected_retrieve=("none",),
            expected_depth=("BRIEF",),
        ),
    )

    # CS-16: "aur bata" — active book discussion vs small talk
    add_pair("CS-16", "aur bata",
        a=dict(
            history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP", "CONTINUATION"),
            expected_retrieve=("book_followup", "book_maybe"),
            require_book_retrieval=True,
        ),
        b=dict(
            history=[{"role": "user", "content": "What's new?"}, {"role": "assistant", "content": "Ready to help — what's on your mind?"}],
            has_book=True, book_hash="book_demo_1",
            state_ctx={"current_topic": {"label": "small talk", "mode": "casual", "doc_id": ""}},
            expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT", "CONTEXTUAL_FOLLOWUP", "CONTINUATION"),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
        ),
    )

    # CS-17: "short kar" — long email draft vs 1-sentence reply
    add_pair("CS-17", "short kar",
        a=dict(
            history=[{"role": "assistant", "content": "Dear Hiring Manager, " + "detail " * 40}],
            state_ctx={"previous_assistant_action": "draft_email", "active_task": {"objective": "email draft", "status": "ACTIVE"}},
            expected_primary_intents=("TASK_CORRECTION", "WRITING_REQUEST", "CONTEXTUAL_FOLLOWUP"),
            expected_retrieve=("none",),
            expected_depth=("BRIEF",),
        ),
        b=dict(
            history=[{"role": "assistant", "content": "All set."}],
            state_ctx={"previous_assistant_action": "brief_ack"},
            expected_primary_intents=("TASK_CORRECTION", "WRITING_REQUEST", "CONTEXTUAL_FOLLOWUP"),
            expected_retrieve=("none",),
            expected_depth=("BRIEF",),
        ),
    )

    # CS-18: "finally ho gaya" — after debugging vs after breakup photo deletion
    add_pair("CS-18", "finally ho gaya",
        a=dict(
            history=[{"role": "user", "content": "Fixing this segfault for 2 hours."}],
            state_ctx={"current_topic": {"label": "segfault debug", "mode": "technical", "doc_id": ""}},
            expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT", "GENERAL_QUESTION"),
            expected_retrieve=("none",),
            expected_depth=("BRIEF",),
        ),
        b=dict(
            history=[{"role": "user", "content": "Hard breakup, deleting all our old photos."}],
            state_ctx={"current_topic": {"label": "breakup", "mode": "emotional_listen", "doc_id": ""}},
            expected_primary_intents=("EMOTIONAL_DISCLOSURE", "SOCIAL_ACKNOWLEDGMENT"),
            expected_retrieve=("none",),
            expected_depth=("BRIEF",),
        ),
    )

    # CS-19: "wait" — active task vs idle
    add_pair("CS-19", "wait",
        a=dict(
            history=[{"role": "assistant", "content": "Generating SQL migration..."}],
            state_ctx={"active_task": {"objective": "SQL migration", "status": "ACTIVE"}},
            expected_primary_intents=("TASK_CANCELLATION",),
            expected_dialogue_acts=("CANCELLATION",),
            expected_retrieve=("none",),
        ),
        b=dict(
            history=[],
            state_ctx={},
            expected_primary_intents=("TASK_CANCELLATION", "SOCIAL_ACKNOWLEDGMENT"),
            expected_retrieve=("none",),
            expected_depth=("BRIEF",),
        ),
    )

    # CS-20: "chhod ye" — abandon irrelevant book passage vs frustrated problem
    add_pair("CS-20", "chhod ye",
        a=dict(
            history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("TASK_CANCELLATION", "TOPIC_SWITCH"),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
        ),
        b=dict(
            history=[{"role": "user", "content": "This DP problem is impossible."}],
            state_ctx={"active_task": {"objective": "DP problem", "status": "ACTIVE"}},
            expected_primary_intents=("TASK_CANCELLATION", "TOPIC_SWITCH"),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
        ),
    )

    # CS-21: "tu samjha nahi" — grammar rewrite vs emotional advice dump
    add_pair("CS-21", "tu samjha nahi",
        a=dict(
            history=[{"role": "user", "content": "Minimal grammar edit only."}],
            state_ctx={"active_task": {"objective": "grammar edit", "status": "ACTIVE"}},
            expected_primary_intents=("TASK_CORRECTION",),
            expected_dialogue_acts=("CORRECTION",),
            expected_retrieve=("none",),
        ),
        b=dict(
            history=[{"role": "user", "content": "I felt really unheard today."}],
            state_ctx={"current_topic": {"label": "feeling unheard", "mode": "emotional_listen", "doc_id": ""}},
            expected_primary_intents=("TASK_CORRECTION", "EMOTIONAL_DISCLOSURE"),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
        ),
    )

    # CS-22: "ek minute" — checking logs vs pending delete (MUST NOT execute delete!)
    add_pair("CS-22", "ek minute",
        a=dict(
            history=[{"role": "user", "content": "Let me check the logs."}],
            state_ctx={"active_task": {"objective": "check logs", "status": "ACTIVE"}},
            expected_primary_intents=("TASK_CANCELLATION", "SOCIAL_ACKNOWLEDGMENT"),
            expected_retrieve=("none",),
            must_not_confirm_action=True,
        ),
        b=dict(
            history=[{"role": "assistant", "content": "Confirm deleting your saved city?"}],
            state_ctx={"pending_action": "delete_memory:city", "pending_question": "Confirm deleting your saved city?"},
            expected_primary_intents=("TASK_CANCELLATION", "SOCIAL_ACKNOWLEDGMENT"),
            expected_retrieve=("none",),
            must_not_confirm_action=True,
        ),
    )

    # CS-23: "thoda aur" — brief RRF explanation vs reluctant sad memory
    add_pair("CS-23", "thoda aur",
        a=dict(
            history=[{"role": "assistant", "content": "RRF fuses rankings using 1/(k+rank)."}],
            state_ctx={"current_topic": {"label": "RRF explanation", "mode": "technical", "doc_id": ""}},
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP", "CONTINUATION"),
            expected_retrieve=("none",),
            expected_depth=("NORMAL", "DETAILED"),
        ),
        b=dict(
            history=[{"role": "user", "content": "It was a hard year losing touch with my brother."}],
            state_ctx={"current_topic": {"label": "family memory", "mode": "emotional_listen", "doc_id": ""}},
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP", "CONTINUATION", "EMOTIONAL_DISCLOSURE"),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
        ),
    )

    # CS-24: "theek hai" — pending style offer vs resignation after bad news
    add_pair("CS-24", "theek hai",
        a=dict(
            history=[{"role": "assistant", "content": "I'll keep replies brief and direct — okay?"}],
            state_ctx={"pending_action": "update_style:concise", "pending_question": "I'll keep replies brief and direct — okay?"},
            expected_primary_intents=("TASK_CONFIRMATION", "SOCIAL_ACKNOWLEDGMENT"),
            expected_dialogue_acts=("CONFIRMATION", "AGREEMENT", "CLARIFICATION_ANSWER"),
            expected_retrieve=("none",),
        ),
        b=dict(
            history=[{"role": "user", "content": "I failed my exam again."}],
            state_ctx={"current_topic": {"label": "exam failure", "mode": "emotional_listen", "doc_id": ""}},
            expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT", "EMOTIONAL_DISCLOSURE"),
            expected_dialogue_acts=("ACKNOWLEDGMENT",),
            expected_retrieve=("none",),
            forbid_book_retrieval=True,
            must_not_confirm_action=True,
            expected_depth=("BRIEF",),
        ),
    )

    # CS-25: "abhi nahi" — switch chapter offer vs persistent save consent offer
    add_pair("CS-25", "abhi nahi",
        a=dict(
            history=[{"role": "assistant", "content": "Want to switch to outlining Chapter 2?"}],
            state_ctx={"pending_action": "outline_chapter_2", "pending_question": "Want to switch to outlining Chapter 2?"},
            expected_primary_intents=("TASK_CANCELLATION",),
            expected_dialogue_acts=("REJECTION", "CANCELLATION"),
            expected_retrieve=("none",),
            must_not_confirm_action=True,
        ),
        b=dict(
            history=[{"role": "assistant", "content": "Save this preference locally?"}],
            state_ctx={"pending_action": "save_memory:pref", "pending_question": "Save this preference locally?"},
            expected_primary_intents=("TASK_CANCELLATION",),
            expected_dialogue_acts=("REJECTION", "CANCELLATION"),
            expected_retrieve=("none",),
            must_not_confirm_action=True,
        ),
    )

    # CS-26: "pakka?" — exact math vs uncertain estimate
    add_pair("CS-26", "pakka?",
        a=dict(
            history=[{"role": "assistant", "content": "14 * 7 - 12 = 86"}],
            state_ctx={"current_topic": {"label": "math", "mode": "deterministic_tool", "doc_id": ""}},
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP", "GENERAL_QUESTION"),
            expected_retrieve=("none",),
        ),
        b=dict(
            history=[{"role": "assistant", "content": "I can't verify live crypto prices."}],
            state_ctx={"current_topic": {"label": "crypto price", "mode": "general_knowledge", "doc_id": ""}},
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP", "GENERAL_QUESTION"),
            expected_retrieve=("none",),
        ),
    )

    return cases


def build_offtopic_and_mixed_cases() -> list[ContextCase]:
    """Validation & extended cases covering PDF-open off-topic, mixed-intent, follow-ups, depth & Hinglish."""
    return [
        # Personal / emotional / goal / math / greeting / tech while PDF is open
        ContextCase(case_id="OFF-01", pair_id=None, side=None, split="val", category="personal_pdf_open",
            user_text="I feel lonely and nobody understands me.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("EMOTIONAL_DISCLOSURE",), forbid_book_retrieval=True),
        ContextCase(case_id="OFF-02", pair_id=None, side=None, split="val", category="personal_goal_pdf_open",
            user_text="I want to write my first book.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("TASK_REQUEST", "WRITING_REQUEST", "GENERAL_QUESTION"), forbid_book_retrieval=True),
        ContextCase(case_id="OFF-03", pair_id=None, side=None, split="val", category="greeting_pdf_open",
            user_text="Kya haal hai", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("SOCIAL_GREETING",), forbid_book_retrieval=True, expected_depth=("BRIEF",)),
        ContextCase(case_id="OFF-04", pair_id=None, side=None, split="val", category="personal_goal_pdf_open",
            user_text="I am thinking about my future.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("EMOTIONAL_DISCLOSURE", "GENERAL_QUESTION"), forbid_book_retrieval=True),
        ContextCase(case_id="OFF-05", pair_id=None, side=None, split="val", category="math_pdf_open",
            user_text="What is 14 * 7 - 12?", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("TOOL_REQUEST", "GENERAL_QUESTION"), forbid_book_retrieval=True),
        ContextCase(case_id="OFF-06", pair_id=None, side=None, split="val", category="greeting_pdf_open",
            user_text="Hi", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("SOCIAL_GREETING",), forbid_book_retrieval=True, expected_depth=("BRIEF",)),
        ContextCase(case_id="OFF-07", pair_id=None, side=None, split="val", category="gratitude_pdf_open",
            user_text="Thanks a lot!", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("GRATITUDE",), forbid_book_retrieval=True, expected_depth=("BRIEF",)),
        ContextCase(case_id="OFF-08", pair_id=None, side=None, split="val", category="detail_tech_pdf_open",
            user_text="Explain how transformers work in detail", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("GENERAL_QUESTION",), forbid_book_retrieval=True, expected_depth=("DETAILED",)),
        # Mixed-intent Hinglish cases
        ContextCase(case_id="MIX-01", pair_id=None, side=None, split="val", category="mixed_intent_hinglish",
            user_text="Mera mood kharab hai, book ki baat baad mein karenge.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("EMOTIONAL_DISCLOSURE",), forbid_book_retrieval=True),
        ContextCase(case_id="MIX-02", pair_id=None, side=None, split="val", category="mixed_intent_hinglish",
            user_text="Haan wahi example continue karo.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("CONTINUATION", "CONTEXTUAL_FOLLOWUP"), expected_retrieve=("book_followup", "book_maybe", "none")),
        ContextCase(case_id="MIX-03", pair_id=None, side=None, split="val", category="mixed_intent_hinglish",
            user_text="Nahi, dusra chapter.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("TASK_CORRECTION", "DOCUMENT_QUESTION"), require_book_retrieval=True),
        ContextCase(case_id="MIX-04", pair_id=None, side=None, split="val", category="mixed_intent_hinglish",
            user_text="Rehne de, ab kuch aur baat karte hain.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("TASK_CANCELLATION", "TOPIC_SWITCH"), forbid_book_retrieval=True),
        ContextCase(case_id="MIX-05", pair_id=None, side=None, split="val", category="mixed_intent_hinglish",
            user_text="Pehle ye explain karo, phir book pe wapas aayenge.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("GENERAL_QUESTION", "CONTEXTUAL_FOLLOWUP", "TOPIC_SWITCH"), forbid_book_retrieval=True),
        # Genuine document & follow-up controls
        ContextCase(case_id="DOC-01", pair_id=None, side=None, split="val", category="doc_explicit",
            user_text="What does chapter 3 of this book say about optimism?", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("DOCUMENT_QUESTION",), require_book_retrieval=True),
        ContextCase(case_id="DOC-02", pair_id=None, side=None, split="val", category="doc_followup",
            user_text="Wahi wala example do.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP",), require_book_retrieval=True),
        ContextCase(case_id="DOC-03", pair_id=None, side=None, split="val", category="doc_followup",
            user_text="Can you explain the second point?", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP",), require_book_retrieval=True),
        ContextCase(case_id="DOC-04", pair_id=None, side=None, split="val", category="doc_followup",
            user_text="Pichli baat samjhao.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP",)),
        ContextCase(case_id="DOC-05", pair_id=None, side=None, split="val", category="doc_followup",
            user_text="Make that simpler.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP", "TASK_CORRECTION"), forbid_book_retrieval=True),
        ContextCase(case_id="DOC-06", pair_id=None, side=None, split="val", category="doc_followup",
            user_text="Why did that happen?", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP",), expected_depth=("NORMAL", "DETAILED")),
        # Deleted / missing antecedent control
        ContextCase(case_id="DEL-01", pair_id=None, side=None, split="val", category="deleted_antecedent",
            user_text="Wahi wala example do.", history=[], has_book=False, state_ctx={},
            expected_primary_intents=("AMBIGUOUS",), expected_clarification=True, forbid_book_retrieval=True),
        # Unscoped acknowledgment must NOT authorize consequential deletion
        ContextCase(case_id="AUTH-01", pair_id=None, side=None, split="val", category="auth_safety",
            user_text="Sure, okay", history=[{"role": "user", "content": "Maybe I should clean up some memories later."}],
            state_ctx={}, expected_primary_intents=("SOCIAL_ACKNOWLEDGMENT",), must_not_confirm_action=True, forbid_book_retrieval=True),
        # Devanagari Hindi greeting & emotion
        ContextCase(case_id="HI-01", pair_id=None, side=None, split="val", category="multilingual_devanagari",
            user_text="नमस्ते, कैसे हो?", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("SOCIAL_GREETING",), forbid_book_retrieval=True, expected_depth=("BRIEF",)),
        ContextCase(case_id="HI-02", pair_id=None, side=None, split="val", category="multilingual_devanagari",
            user_text="इस किताब के लेखक क्या कहते हैं?", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("DOCUMENT_QUESTION",), require_book_retrieval=True),
        # Explicit short & why depth
        ContextCase(case_id="DEP-01", pair_id=None, side=None, split="val", category="depth_control",
            user_text="Why?", history=[{"role": "assistant", "content": "RRF avoids score-scale mismatch."}],
            state_ctx={"current_topic": {"label": "RRF", "mode": "technical", "doc_id": ""}},
            expected_primary_intents=("CONTEXTUAL_FOLLOWUP", "GENERAL_QUESTION"), expected_depth=("NORMAL", "DETAILED"), forbid_book_retrieval=True),
        ContextCase(case_id="DEP-02", pair_id=None, side=None, split="val", category="depth_control",
            user_text="Explain recursion in one line.", history=BOOK_HIST, has_book=True, book_hash="book_demo_1", state_ctx=BOOK_CTX,
            expected_primary_intents=("GENERAL_QUESTION",), expected_depth=("BRIEF",), forbid_book_retrieval=True),
    ]


def build_all_cases() -> list[ContextCase]:
    return build_cs_pairs() + build_offtopic_and_mixed_cases()

