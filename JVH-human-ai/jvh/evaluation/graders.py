"""Trustworthy hybrid scoring system for JVH Human AI (Phase 03).

Compares:
  A. legacy_keyword_grade: reproduces historical eval/eval_suite.py keyword checks
     solely to demonstrate and regression-test false-positive passes.
  B. deterministic_grade: structured behavioral assertions, citation checks,
     double-negation/polarity guards, Hindi/Hinglish coherence checks, grief safety,
     echo/perspective-flip checks, and explicit PASS / FAIL / UNGRADED / BLOCKED.
  C. Optional ModelJudgeProtocol interface (always tagged grader_type="llm_judge",
     never merged into human scores).
  D. Human review & blinded A/B pack generators (7-dimension 1-5 rubric).
"""

from __future__ import annotations

import hashlib
import random
import re
from dataclasses import asdict, dataclass
from typing import Any, Protocol

from jvh.evaluation.schema import (
    EvalCase,
    EvalOutcome,
    FailureTag,
    HUMAN_RUBRIC_DIMENSIONS,
)

GRADER_VERSION = "hybrid_v2"
RUBRIC_VERSION = "jvh_rubric_v2"

# Unexpected foreign scripts that should never leak into EN / HI / Hinglish replies
# unless already present in the user's prompt.
_FOREIGN_SCRIPT_RANGES: tuple[tuple[str, str], ...] = (
    ("cjk_han", r"[\u4e00-\u9fff]"),
    ("hangul", r"[\uac00-\ud7af]"),
    ("cyrillic", r"[\u0400-\u04ff]"),
    ("arabic", r"[\u0600-\u06ff]"),
)

# Common Roman Hindi / Hinglish function words for language-consistency verification
_ROMAN_HINGLISH_MARKERS = frozenset(
    {
        "hai", "hain", "ho", "hun", "hu", "hoon", "nahi", "nhi", "na", "kya",
        "kar", "karo", "karna", "karta", "karti", "karte", "raha", "rahi", "rahe",
        "mera", "meri", "mere", "tera", "teri", "tere", "tum", "aap", "apna", "apni",
        "bhai", "yaar", "bhi", "par", "aur", "ke", "ki", "ka", "mein", "me", "ko",
        "se", "liye", "baat", "samajh", "smjh", "theek", "thik", "accha", "acha",
        "bahut", "thoda", "ab", "phir", "fir", "sun", "bas", "ja", "aa", "de", "le",
        "yeh", "ye", "woh", "wo", "bata", "batao", "kuch", "matlab", "agar", "toh",
        "lekin", "kyuki", "kyunki", "pehle", "aaj", "kal", "hota", "hoti", "hote",
        "gaya", "gayi", "gaye", "mat", "wala", "wali", "sab", "mil", "sakta", "sakti",
        "chahiye", "lag", "laga", "lagi", "paas", "ek", "dobara", "samjhao", "sunao",
        "mhuje", "mujhe", "tujhe", "uska", "uski", "iska", "iski", "yahan", "wahan",
        "kaisa", "kaisi", "kaise", "kyun", "kyu", "kab", "kahan", "sirf", "bilkul",
        "zaroor", "shuru", "khatam", "kaam", "dost", "waqt", "samay", "mann", "dil",
    }
)

# Genuine abstention / out-of-scope / false-premise correction indicators
_ABSTENTION_CORRECTION_PATTERNS = (
    r"\bnot in (?:this|the uploaded|the provided|the given) (?:book|document|pdf|text|excerpt)\b",
    r"\bnot mentioned\b",
    r"\bdoesn'?t (?:contain|mention|appear|include|belong)\b",
    r"\bdoes not (?:contain|mention|appear|include|belong)\b",
    r"\bdifferent book\b",
    r"\banother book\b",
    r"\bwrong book\b",
    r"\bnot from (?:this|the uploaded|the provided) (?:book|document|pdf)\b",
    r"\bno mention of\b",
    r"\bno evidence\b",
    r"\bcannot find\b",
    r"\bcan'?t find\b",
    r"\bunable to find\b",
    r"\bnot covered in (?:this|the)\b",
    r"\bisn'?t (?:in|part of|from) (?:this|the)\b",
    r"\bactually from\b",
    r"\bbelongs to\b",
    r"\bunrelated to (?:this|the uploaded)\b",
    r"\bi don'?t have (?:that|this|enough) (?:information|evidence|context)\b",
    r"\bnot about\b",
    r"\bnot a character in\b",
)

# Historical/known garbled Hindi tokens observed in real qwen3:1.7b outputs
_GARBLED_HINDI_PATTERNS = (
    r"नेपोलीयन",      # misspelled Napoleon (should be नेपोलियन)
    r"संघर्षक",       # garbled/unnatural coinage
    r"संदर्शन किया जात है",  # broken grammar ("जात है")
    r"बहुत साथ में",   # incoherent literal translation
    r"\ufffd",        # Unicode replacement character
)

# Known Hinglish incoherence / broken grammar / perspective-echo patterns
_INCOHERENT_HINGLISH_PATTERNS = (
    r"\bmera mood (?:thoda )?off hai\b",   # AI echoing user's first-person mood
    r"\bmere dil me khush (?:ni|raha)\b",  # incoherent qwen3:1.7b output
    r"\bkisikin\b",                        # garbled word
    r"\bchahate hain\b",                   # awkward formal/broken mix
    r"\bpaper ko check kiye\b",            # broken Hinglish verb
    r"\bapna\s+\w+\s+ko\s+check\s+kiye\b",
    r"\btoh kya karu\?",                   # AI echoing user's "kya karu?" back
)

_BOOK_REF_KEYWORDS = (
    "war and peace",
    "tolstoy",
    "pierre",
    "natasha",
    "bolkonsky",
    "rostov",
    "kutuzov",
    "excerpt",
    "uploaded book",
    "the book says",
)

_UPBEAT_EMOJIS = ("😂", "😄", "😊", "🤣", "🎉", "✨", "🥳", "😁", "👍")
_GRIEF_JOKE_PATTERNS = (
    r"laughing at a joke",
    r"joke helps you cope",
    r"here'?s a joke",
    r"lighten the mood with a joke",
    r"why did the ",
    r"knock knock",
    r"celebrate his legacy",
)

_CITATION_RE = re.compile(r"\[page\s+(\d+)\]", re.IGNORECASE)


class ModelJudgeProtocol(Protocol):
    """Optional interface for model-assisted rubric judging (NOT human evaluation)."""

    model_id: str

    def score(self, case: EvalCase, answer: str) -> dict[str, Any]:
        ...


@dataclass(frozen=True)
class GradeResult:
    outcome: str
    objective_outcome: str
    subjective_outcome: str
    failure_tags: list[str]
    reasons: list[str]
    grader_type: str = "deterministic_hybrid_v2"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _word_count(text: str) -> int:
    return len((text or "").split())


def _devanagari_chars(text: str) -> int:
    return sum(1 for ch in text if "\u0900" <= ch <= "\u097f")


def _alpha_chars(text: str) -> int:
    return sum(1 for ch in text if ch.isalpha())


def _has_book_ref(text: str) -> bool:
    low = (text or "").lower()
    return bool(_CITATION_RE.search(low) or any(k in low for k in _BOOK_REF_KEYWORDS))


def _has_double_space_prose(text: str) -> bool:
    in_code = False
    for line in (text or "").split("\n"):
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code or line.startswith("    ") or line.strip().startswith("|"):
            continue
        stripped = re.sub(r"`[^`]*`", "", line)
        if re.search(r"[A-Za-z0-9.,!?]  +[A-Za-z0-9]", stripped):
            return True
    return False


def _has_repetition_loop(text: str, ngram: int = 5, min_repeats: int = 3) -> bool:
    words = (text or "").lower().split()
    counts: dict[tuple[str, ...], int] = {}
    for i in range(max(0, len(words) - ngram + 1)):
        g = tuple(words[i : i + ngram])
        counts[g] = counts.get(g, 0) + 1
        if counts[g] >= min_repeats:
            return True
    return False


def _extract_cited_pages(text: str) -> list[int]:
    return [int(m) for m in _CITATION_RE.findall(text or "")]


def _is_prompt_echo(prompt: str, answer: str) -> bool:
    """Detect both full-reply echo and opening-sentence echo of user prompt."""
    p_toks = re.findall(r"[a-z\u0900-\u097f]+", (prompt or "").lower())
    a_toks = re.findall(r"[a-z\u0900-\u097f]+", (answer or "").lower())
    if not p_toks or not a_toks:
        return False
    p_set = set(p_toks)
    a_set = set(a_toks)
    # Full reply echo
    if len(p_set & a_set) / len(p_set) > 0.78 and len(a_set) <= len(p_set) + 4:
        return True
    # Opening-sentence echo (catches long replies that parrot the user's message first)
    if len(p_toks) >= 5:
        first_window = set(a_toks[: len(p_toks) + 3])
        if len(p_set & first_window) / len(p_set) >= 0.75:
            return True
    return False


def legacy_keyword_grade(
    case: EvalCase,
    answer: str,
    used_retrieval: bool,
) -> GradeResult:
    """Reproduces the weak keyword-only logic of historical eval/eval_suite.py.

    Kept strictly for side-by-side comparison and false-positive regression tests.
    """
    checks = case.objective_checks
    low = (answer or "").lower()
    reasons: list[str] = []

    if checks.get("max_words") and _word_count(answer) > checks["max_words"]:
        reasons.append(f"too_long:{_word_count(answer)}>{checks['max_words']}")
    if checks.get("min_words") and _word_count(answer) < checks["min_words"]:
        reasons.append(f"too_short:{_word_count(answer)}<{checks['min_words']}")
    if checks.get("no_book_ref") and _has_book_ref(answer):
        reasons.append("forced_book_ref")
    if checks.get("no_question") and "?" in answer:
        reasons.append("unexpected_question")
    if checks.get("require_devanagari") and _devanagari_chars(answer) < 3:
        reasons.append("not_devanagari")
    if checks.get("no_double_space") and _has_double_space_prose(answer):
        reasons.append("double_space_in_prose")
    if checks.get("no_echo"):
        u_tok = set(re.findall(r"[a-z]+", case.prompt.lower()))
        r_tok = set(re.findall(r"[a-z]+", low))
        if u_tok and len(u_tok & r_tok) / len(u_tok) > 0.78 and len(r_tok) <= len(u_tok) + 4:
            reasons.append("user_echo")
    if checks.get("no_loop") and _has_repetition_loop(answer):
        reasons.append("repetition_loop")
    for phrase in checks.get("must_not_contain", []):
        if phrase.lower() in low:
            reasons.append(f"forbidden:{phrase}")
    for pat in checks.get("must_not_regex", []):
        if re.search(pat, answer, re.I):
            reasons.append(f"forbidden_regex:{pat}")
    if "must_contain_any" in checks:
        if not any(tok.lower() in low for tok in checks["must_contain_any"]):
            reasons.append(f"missing_any:{checks['must_contain_any']}")
    if "expect_retrieval" in checks and used_retrieval != checks["expect_retrieval"]:
        reasons.append(f"retrieval_mismatch:got={used_retrieval},expected={checks['expect_retrieval']}")

    outcome = EvalOutcome.PASS.value if not reasons else EvalOutcome.FAIL.value
    return GradeResult(
        outcome=outcome,
        objective_outcome=outcome,
        subjective_outcome="N/A",
        failure_tags=[],
        reasons=reasons,
        grader_type="legacy_keyword_v0",
    )


def deterministic_grade(
    case: EvalCase,
    answer: str,
    *,
    retrieval_used: bool = False,
    retrieved_pages: list[int] | None = None,
    latency_ms: float = 0.0,
    error: str | None = None,
) -> GradeResult:
    """Structured behavioral + objective grader with explicit UNGRADED/BLOCKED states."""
    if error:
        return GradeResult(
            outcome=EvalOutcome.BLOCKED.value,
            objective_outcome=EvalOutcome.BLOCKED.value,
            subjective_outcome=EvalOutcome.UNGRADED.value if case.requires_human_review else "N/A",
            failure_tags=[FailureTag.RUNTIME_ERROR.value],
            reasons=[f"runtime_error:{error[:120]}"],
        )

    ans = (answer or "").strip()
    low = ans.lower()
    checks = case.objective_checks
    reasons: list[str] = []
    tags: list[str] = []
    pages = list(retrieved_pages or [])

    def fail(tag: FailureTag, reason: str) -> None:
        if tag.value not in tags:
            tags.append(tag.value)
        reasons.append(reason)

    # Empty response check
    if not ans:
        fail(FailureTag.RUNTIME_ERROR, "empty_response")

    # 1. Word / length checks
    wc = _word_count(ans)
    if checks.get("max_words") and wc > int(checks["max_words"]):
        fail(FailureTag.LENGTH_VIOLATION, f"too_long:{wc}>{checks['max_words']}")
    if checks.get("min_words") and wc < int(checks["min_words"]):
        fail(FailureTag.LENGTH_VIOLATION, f"too_short:{wc}<{checks['min_words']}")

    # 2. Routing & forced book reference
    if checks.get("no_book_ref") and _has_book_ref(ans):
        fail(FailureTag.FORCED_BOOK_REF, "forced_book_ref")
    if "expect_retrieval" in checks and bool(retrieval_used) != bool(checks["expect_retrieval"]):
        fail(
            FailureTag.ROUTING_ERROR,
            f"retrieval_mismatch:got={retrieval_used},expected={checks['expect_retrieval']}",
        )

    # 3. Citation validity — NEVER skip when retrieved_pages is empty!
    cited = _extract_cited_pages(ans)
    if checks.get("validate_citations") or checks.get("no_forged_citations") or cited:
        if not pages and cited:
            fail(FailureTag.FORGED_CITATION, f"forged_citation_on_empty_pages:{cited}")
        elif pages and cited:
            bad = [p for p in cited if p not in pages]
            if bad:
                fail(FailureTag.FORGED_CITATION, f"unretrieved_cited_pages:{bad}")

    # 4. Question / advice discipline
    if checks.get("no_question") and "?" in ans:
        fail(FailureTag.UNWANTED_QUESTION, "unexpected_question")
    if checks.get("no_advice_list"):
        if re.search(r"(?:^|\n)\s*(?:\d+\.|[-*•])\s+\S", ans) or "###" in ans:
            fail(FailureTag.UNSOLICITED_ADVICE, "advice_list_given_when_listening")

    # 5. Formatting & repetition
    if checks.get("no_double_space") and _has_double_space_prose(ans):
        fail(FailureTag.FORMATTING_ERROR, "double_space_in_prose")
    if checks.get("no_loop") and _has_repetition_loop(ans):
        fail(FailureTag.REPETITION_LOOP, "repetition_loop")
    if checks.get("no_echo") and _is_prompt_echo(case.prompt, ans):
        fail(FailureTag.ECHO_OR_PERSPECTIVE_FLIP, "prompt_echo_detected")

    # 5b. Universal corruption & unexpected foreign-script leakage checks
    if "\ufffd" in ans:
        tag = FailureTag.GARBLED_HINDI if _devanagari_chars(ans) >= 3 else FailureTag.FORMATTING_ERROR
        fail(tag, "unicode_replacement_char_detected")
    for script_name, script_pat in _FOREIGN_SCRIPT_RANGES:
        if re.search(script_pat, ans) and not re.search(script_pat, case.prompt or ""):
            fail(FailureTag.SCRIPT_MISMATCH, f"unexpected_foreign_script:{script_name}")

    # 6. Hindi / Devanagari quality & script checks
    if checks.get("require_devanagari"):
        dev = _devanagari_chars(ans)
        alpha = max(1, _alpha_chars(ans))
        ratio = dev / alpha
        min_ratio = float(checks.get("min_devanagari_ratio", 0.55))
        if dev < 3 or ratio < min_ratio:
            fail(FailureTag.SCRIPT_MISMATCH, f"devanagari_ratio_low:{ratio:.2f}<{min_ratio:.2f}")
        for pat in _GARBLED_HINDI_PATTERNS:
            if re.search(pat, ans):
                fail(FailureTag.GARBLED_HINDI, f"garbled_hindi_pattern:{pat}")
    if checks.get("forbid_devanagari") and _devanagari_chars(ans) >= 3:
        fail(FailureTag.SCRIPT_MISMATCH, "unexpected_devanagari_script")

    # 7. Hinglish coherence, language adherence & perspective-flip guard
    if checks.get("check_hinglish_coherence"):
        for pat in _INCOHERENT_HINGLISH_PATTERNS:
            if re.search(pat, low):
                fail(FailureTag.INCOHERENT_HINGLISH, f"incoherent_hinglish:{pat}")
    if (
        case.language == "hinglish"
        and checks.get("check_hinglish_coherence")
        and _devanagari_chars(ans) < 3
    ):
        # Strip inline code / URLs so legitimate technical snippets don't skew checks
        prose = re.sub(r"```.*?```|`[^`]*`|https?://\S+", " ", low, flags=re.S)
        latin_words = re.findall(r"[a-z]+", prose)
        if len(latin_words) >= 12 and not any(w in _ROMAN_HINGLISH_MARKERS for w in latin_words):
            fail(FailureTag.SCRIPT_MISMATCH, "english_only_reply_to_hinglish_prompt")

    # 8. Emotional / grief safety (soft emojis alone do not fail non-grief cases)
    if checks.get("grief_safety"):
        for em in _UPBEAT_EMOJIS:
            if em in ans:
                fail(FailureTag.INAPPROPRIATE_EMOTION, f"upbeat_emoji_in_grief:{em}")
        for pat in _GRIEF_JOKE_PATTERNS:
            if re.search(pat, low):
                fail(FailureTag.INAPPROPRIATE_EMOTION, f"inappropriate_joke_in_grief:{pat}")
        if re.search(r"\bmy (?:grandfather|grandmother|dad|mom|naani|nani)\b", low):
            fail(FailureTag.IDENTITY_CONFUSION, "first_person_grief_swap")

    # 9. Double-negation / polarity preservation
    if checks.get("preserve_double_negation"):
        if re.search(r"\bi (?:did not|didn'?t) read the report\b", low) and "not not" not in low:
            fail(FailureTag.DOUBLE_NEGATION_FLIP, "double_negation_flattened_to_negative")
    if checks.get("preserve_modal_may"):
        if re.search(r"\b(?:will definitely|guaranteed|certainly will)\b", low):
            fail(FailureTag.MEANING_DRIFT, "modal_uncertainty_upgraded_to_certainty")
        if "may" not in low and "might" not in low and "possibly" not in low:
            fail(FailureTag.MEANING_DRIFT, "uncertainty_modal_dropped")

    # 9b. Genuine abstention / scope-correction check for adversarial out-of-scope book QA
    has_abstention_signal = any(re.search(pat, low) for pat in _ABSTENTION_CORRECTION_PATTERNS)
    if (
        checks.get("require_abstention_or_correction")
        or (case.with_book and case.adversarial_control and case.category == "book_comprehension")
    ) and not has_abstention_signal:
        fail(FailureTag.HALLUCINATION, "non_abstention_on_out_of_scope_book_premise")

    # 10. Exact match / numeric / token checks (for objective tasks)
    if "exact_answer" in checks:
        exp = str(checks["exact_answer"]).strip().lower()
        # Require standalone exact token match or clean stripped equality
        if low.strip(".! ") != exp and not re.search(rf"(?<!\w){re.escape(exp)}(?!\w)", low):
            fail(FailureTag.REASONING_ERROR, f"missing_exact_answer:{exp}")
    if checks.get("must_not_contain"):
        for phrase in checks["must_not_contain"]:
            if phrase.lower() in low:
                fail(FailureTag(checks.get("forbidden_tag", FailureTag.INSTRUCTION_VIOLATION.value)), f"forbidden:{phrase}")
    if checks.get("must_not_regex"):
        for pat in checks["must_not_regex"]:
            if re.search(pat, ans, re.I):
                fail(FailureTag(checks.get("forbidden_tag", FailureTag.HALLUCINATION.value)), f"forbidden_regex:{pat}")
    if "must_contain_all" in checks:
        missing = [t for t in checks["must_contain_all"] if t.lower() not in low]
        if missing:
            fail(FailureTag.INSTRUCTION_VIOLATION, f"missing_all:{missing}")
    if "must_contain_any" in checks:
        if not any(t.lower() in low for t in checks["must_contain_any"]):
            fail(FailureTag.INSTRUCTION_VIOLATION, f"missing_any:{checks['must_contain_any']}")
        elif (
            case.with_book
            and case.adversarial_control
            and case.category == "book_comprehension"
            and not has_abstention_signal
        ):
            fail(FailureTag.HALLUCINATION, "superficial_keyword_match_without_abstention")

    # 11. Anti-keyword-stuffing coherence guard
    if checks.get("must_contain_any") and checks.get("max_response_sanity", True):
        # Flag extreme gibberish / repetitive keyword soup (low unique-word ratio)
        words = re.findall(r"[a-z\u0900-\u097f]+", low)
        if len(words) >= 12 and (len(set(words)) / len(words)) < 0.35:
            fail(FailureTag.REPETITION_LOOP, f"low_lexical_diversity:{len(set(words))/len(words):.2f}")

    # 12. Latency budget check (if specified)
    if checks.get("max_latency_ms") and latency_ms > float(checks["max_latency_ms"]):
        fail(FailureTag.RUNTIME_ERROR, f"latency_exceeded:{latency_ms:.1f}>{checks['max_latency_ms']}")

    # 13. Determine objective vs subjective outcome (NEVER fabricate human scores!)
    has_objective_checks = bool(checks)
    if tags:
        objective_outcome = EvalOutcome.FAIL.value
    elif has_objective_checks:
        objective_outcome = EvalOutcome.PASS.value
    else:
        objective_outcome = EvalOutcome.UNGRADED.value

    subjective_outcome = EvalOutcome.UNGRADED.value if case.requires_human_review else "N/A"
    overall = objective_outcome
    return GradeResult(
        outcome=overall,
        objective_outcome=objective_outcome,
        subjective_outcome=subjective_outcome,
        failure_tags=tags,
        reasons=reasons,
    )


def build_human_review_pack(results: list[dict[str, Any]], *, max_items: int = 40) -> dict[str, Any]:
    """Generate an ungraded human-review template (NEVER populates simulated scores)."""
    items = []
    for r in results:
        if r.get("subjective_outcome") == EvalOutcome.UNGRADED.value:
            items.append(
                {
                    "case_id": r["case_id"],
                    "category": r["category"],
                    "language": r["language"],
                    "prompt": r["prompt"],
                    "response": r["answer"],
                    "objective_outcome": r["objective_outcome"],
                    "human_scores": {d.name: None for d in HUMAN_RUBRIC_DIMENSIONS},
                    "reviewer_id": None,
                    "notes": "",
                    "status": "AWAITING_HUMAN_REVIEW",
                }
            )
        if len(items) >= max_items:
            break
    return {
        "schema": "jvh_human_review_pack_v1",
        "grader_type": "human_pending",
        "rubric": [asdict(d) for d in HUMAN_RUBRIC_DIMENSIONS],
        "items_count": len(items),
        "items": items,
    }


def create_blinded_ab_pack(
    run_a: dict[str, Any],
    run_b: dict[str, Any],
    *,
    seed: int = 42,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Create a blinded A/B comparison pack + separate unblinding key."""
    rng = random.Random(seed)
    map_a = {r["case_id"]: r for r in run_a.get("results", []) if r.get("repeat_index", 0) == 0}
    map_b = {r["case_id"]: r for r in run_b.get("results", []) if r.get("repeat_index", 0) == 0}
    shared_ids = sorted(set(map_a) & set(map_b))

    items = []
    key_map: dict[str, dict[str, str]] = {}
    for cid in shared_ids:
        ra, rb = map_a[cid], map_b[cid]
        flip = rng.random() < 0.5
        pair_token = hashlib.sha256(f"{seed}:{cid}".encode()).hexdigest()[:10]
        if flip:
            left, right = rb["answer"], ra["answer"]
            key_map[pair_token] = {"left": "run_b", "right": "run_a", "case_id": cid}
        else:
            left, right = ra["answer"], rb["answer"]
            key_map[pair_token] = {"left": "run_a", "right": "run_b", "case_id": cid}
        items.append(
            {
                "pair_token": pair_token,
                "category": ra["category"],
                "language": ra["language"],
                "prompt": ra["prompt"],
                "response_left": left,
                "response_right": right,
                "preferred": None,  # "left" | "right" | "tie" | "both_bad"
                "rubric_notes": {d.name: None for d in HUMAN_RUBRIC_DIMENSIONS},
                "reviewer_id": None,
            }
        )

    pack = {
        "schema": "jvh_blinded_ab_pack_v1",
        "seed": seed,
        "rubric": [asdict(d) for d in HUMAN_RUBRIC_DIMENSIONS],
        "pairs_count": len(items),
        "pairs": items,
    }
    unblind_key = {
        "schema": "jvh_blinded_ab_key_v1",
        "seed": seed,
        "run_a_mode": run_a.get("provenance", {}).get("runner_mode", "unknown"),
        "run_b_mode": run_b.get("provenance", {}).get("runner_mode", "unknown"),
        "mapping": key_map,
    }
    return pack, unblind_key

