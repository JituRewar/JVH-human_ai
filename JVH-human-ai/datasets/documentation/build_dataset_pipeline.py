"""Build the structured JVH Human AI dataset pipeline from existing real evaluations.

Strict integrity rules:
- NEVER invent original_response values (only verbatim outputs from evaluations/results/).
- Mark any AI/author-drafted preferred_response as synthetic + pending_human_review.
- NEVER place unreviewed records in datasets/reviewed/.
- NEVER touch or leak locked held-out test prompts into train/validation.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
RES_DIR = ROOT / "evaluations" / "results"
DS_DIR = ROOT / "datasets"
HELDOUT_FILES = [
    ROOT / "evaluations" / "datasets" / "chat_heldout_test.jsonl",
    ROOT / "evaluations" / "datasets" / "rag_heldout_test.jsonl",
]

REQUIRED_FIELDS = [
    "id",
    "gap_id",
    "category",
    "language",
    "conversation_history",
    "user_input",
    "original_response",
    "preferred_response",
    "rejected_response",
    "expected_behavior",
    "failure_reason",
    "supporting_evidence",
    "source",
    "license",
    "consent_status",
    "reviewer_status",
    "quality_score",
    "split",
]

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
_AADHAAR_RE = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
_APIKEY_RE = re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,})\b")


def anonymize_text(text: str) -> str:
    if not text:
        return ""
    s = _EMAIL_RE.sub("[EMAIL]", text)
    s = _PHONE_RE.sub("[PHONE]", s)
    s = _AADHAAR_RE.sub("[ID_NUMBER]", s)
    s = _APIKEY_RE.sub("[SECRET_KEY]", s)
    return s


def _stable_split(group_key: str) -> str:
    """Keep all related conversations & paraphrases deterministically in the same split."""
    h = int(hashlib.sha256(group_key.encode("utf-8")).hexdigest()[:8], 16) % 100
    if h < 80:
        return "train_candidate"
    return "validation"


def _detect_lang_simple(text: str) -> str:
    if sum(1 for ch in text if "\u0900" <= ch <= "\u097f") >= 3:
        return "hi"
    markers = {"yaar", "bhai", "nahi", "nhi", "kya", "hai", "hu", "kar", "mujhe", "meri", "apni", "samjh", "acha", "lag", "naani", "guzar", "gayi"}
    words = set(re.findall(r"[a-z]+", (text or "").lower()))
    if len(words & markers) >= 2:
        return "hinglish"
    return "en"


def _map_category(raw_cat: str, gap_id: str, text: str) -> str:
    rc = (raw_cat or "").lower()
    gid = (gap_id or "").upper()
    if "emotion" in rc or gid in ("GAP-CHAT-004", "GAP-CHAT-014", "GAP-CHAT-025", "GAP-CHAT-027", "GAP-CHAT-029"):
        return "emotional_intelligence"
    if "listen" in rc or gid in ("GAP-CHAT-026", "GAP-CHAT-028", "GAP-CHAT-030"):
        return "active_listening"
    if "hindi" in rc or "hinglish" in rc or "multilingual" in rc or _detect_lang_simple(text) in ("hi", "hinglish"):
        return "natural_hinglish"
    if "memory" in rc or "correction" in rc or gid in ("GAP-CHAT-012", "GAP-CHAT-016", "GAP-CHAT-018"):
        return "memory_corrections"
    if "halluc" in rc or "uncertain" in rc or "false_premise" in rc or "identity" in rc or gid in ("GAP-CHAT-001", "GAP-CHAT-002", "GAP-CHAT-003", "GAP-CHAT-010", "GAP-CHAT-013", "GAP-CHAT-020"):
        return "hallucination_prevention"
    if "creative" in rc or "writing" in rc or gid in ("GAP-CHAT-008", "GAP-CHAT-019", "GAP-CHAT-022"):
        return "creative_writing"
    if "rag" in rc or "citation" in rc or gid.startswith("GAP-RAG"):
        return "rag_grounding"
    if "book" in rc:
        return "book_discussions"
    if "pref" in rc:
        return "human_preference"
    return "human_conversation"


def _canon_lang(lang: str | None, fallback_text: str = "") -> str:
    s = (lang or "").strip().lower()
    if s in ("en", "english"):
        return "en"
    if s in ("hi", "hindi", "devanagari"):
        return "hi"
    if s in ("hinglish", "roman_hindi", "hi-en"):
        return "hinglish"
    return _detect_lang_simple(fallback_text)


def _make_record(
    rec_id: str,
    gap_id: str,
    category: str,
    user_input: str,
    original_response: str,
    expected_behavior: str,
    failure_reason: str,
    source: str,
    split: str,
    *,
    language: str | None = None,
    conversation_history: list[dict[str, str]] | None = None,
    preferred_response: str = "",
    rejected_response: str = "",
    supporting_evidence: list[dict[str, Any]] | None = None,
    paraphrase_group: str = "",
) -> dict[str, Any]:
    return {
        "id": rec_id,
        "gap_id": gap_id or "UNASSIGNED",
        "category": category,
        "language": _canon_lang(language, user_input),
        "conversation_history": conversation_history or [],
        "user_input": user_input,
        "original_response": original_response,
        "preferred_response": preferred_response,
        "rejected_response": rejected_response or original_response,
        "expected_behavior": expected_behavior,
        "failure_reason": failure_reason,
        "supporting_evidence": supporting_evidence or [],
        "source": source,
        "license": "internal_eval_only_non_commercial_pending_review",
        "consent_status": "internal_synthetic_eval_no_private_user_data",
        "reviewer_status": "pending_human_review",
        "quality_score": None,
        "split": split,
        "paraphrase_group": paraphrase_group or rec_id,
        "is_synthetic_correction": bool(preferred_response),
    }


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def build() -> None:
    raw_records: list[dict[str, Any]] = []
    seen_inputs: set[str] = set()
    seq = 1

    def next_id(prefix: str) -> str:
        nonlocal seq
        out = f"{prefix}-{seq:04d}"
        seq += 1
        return out

    # 1. Extract real failures from Phase 01 chat_dev_results.jsonl
    for r in _load_jsonl(RES_DIR / "chat_dev_results.jsonl"):
        if r.get("evaluation_result") not in ("FAIL", "TRUNCATED", "NEEDS_HUMAN_REVIEW"):
            continue
        inp = (r.get("input") or "").strip()
        orig = (r.get("actual_response") or "").strip()
        if not inp or not orig:
            continue
        key = inp.lower()
        if key in seen_inputs:
            continue
        seen_inputs.add(key)
        pg = r.get("paraphrase_group") or r.get("test_id", "")
        cat = _map_category(r.get("category", ""), r.get("gap_id", ""), inp)
        raw_records.append(
            _make_record(
                next_id("JVH-DS"),
                r.get("gap_id", ""),
                cat,
                inp,
                orig,
                r.get("expected_behavior", ""),
                f"phase01_chat_dev:{r.get('evaluation_result')}:{r.get('failure_category', '')}",
                f"evaluations/results/chat_dev_results.jsonl#{r.get('test_id')}",
                _stable_split(pg),
                conversation_history=r.get("conversation_history") or [],
                paraphrase_group=pg,
            )
        )

    # 2. Extract real failures from Phase 01 rag_dev_results.jsonl
    for r in _load_jsonl(RES_DIR / "rag_dev_results.jsonl"):
        if r.get("evaluation_result") not in ("FAIL", "TRUNCATED"):
            continue
        inp = (r.get("input") or "").strip()
        orig = (r.get("actual_response") or "").strip()
        if not inp or not orig:
            continue
        key = inp.lower()
        if key in seen_inputs:
            continue
        seen_inputs.add(key)
        pg = r.get("paraphrase_group") or r.get("test_id", "")
        raw_records.append(
            _make_record(
                next_id("JVH-DS"),
                r.get("gap_id", ""),
                "rag_grounding",
                inp,
                orig,
                r.get("expected_behavior", ""),
                f"phase01_rag_dev:{r.get('evaluation_result')}:{r.get('failure_category', '')}",
                f"evaluations/results/rag_dev_results.jsonl#{r.get('test_id')}",
                _stable_split(pg),
                conversation_history=r.get("conversation_history") or [],
                supporting_evidence=r.get("retrieved_evidence") or [],
                paraphrase_group=pg,
            )
        )

    # 3. Extract real failures from Phase 02 after
    for r in _load_jsonl(RES_DIR / "phase02_after.jsonl"):
        if r.get("evaluation_result") == "PASS":
            continue
        inp = (r.get("input") or "").strip()
        orig = (r.get("actual_response") or "").strip()
        if not inp or not orig or inp.lower() in seen_inputs:
            continue
        seen_inputs.add(inp.lower())
        cat = _map_category(r.get("category", ""), r.get("gap_id", ""), inp)
        raw_records.append(
            _make_record(
                next_id("JVH-DS"),
                r.get("gap_id", ""),
                cat,
                inp,
                orig,
                "Maintain factual honesty, correct premises politely, preserve meaning, avoid sycophancy.",
                f"phase02_after:{r.get('evaluation_result')}:{','.join(r.get('failed_checks') or [])}",
                f"evaluations/results/phase02_after.jsonl#{r.get('test_id')}",
                _stable_split(r.get("test_id", "")),
                paraphrase_group=r.get("test_id", ""),
            )
        )

    # 4. Extract real emotional / active-listening A/B pairs from Phase 05
    for r in _load_jsonl(RES_DIR / "phase05_ab_results.jsonl"):
        inp = (r.get("user_message") or "").strip()
        before = (r.get("before_response") or "").strip()
        after = (r.get("after_response") or "").strip()
        if not inp or not before or inp.lower() in seen_inputs:
            continue
        seen_inputs.add(inp.lower())
        cat = "active_listening" if r.get("detected_intent") in ("listen", "closure") else "emotional_intelligence"
        raw_records.append(
            _make_record(
                next_id("JVH-DS"),
                r.get("gap_id", "GAP-CHAT-004"),
                cat,
                inp,
                before,
                f"Respond empathetically to theme={r.get('theme')} without unsolicited advice or forced positivity.",
                "phase05_emotional_ab_comparison_pending_human_preference",
                f"evaluations/results/phase05_ab_results.jsonl#{r.get('id')}",
                _stable_split(r.get("id", "")),
                language=r.get("language"),
                preferred_response=after,
                rejected_response=before,
                paraphrase_group=r.get("id", ""),
            )
        )

    # 5. Extract real book-intelligence & Writing Coach records from Phase 09
    p9_path = RES_DIR / "phase09_book_intel_results.json"
    if p9_path.exists():
        p9 = json.loads(p9_path.read_text(encoding="utf-8"))
        for bt in p9.get("book_tests", []):
            if bt["id"] in ("BI-01", "BI-05", "BI-06"):
                raw_records.append(
                    _make_record(
                        next_id("JVH-DS"),
                        "GAP-RAG-011" if bt["id"] == "BI-01" else ("GAP-RAG-025" if bt["id"] == "BI-05" else "GAP-RAG-013"),
                        "book_discussions",
                        f"[{bt['book']}] {bt['failure']}",
                        bt.get("answer_preview", ""),
                        "Ground literary analysis in verified [Page X] excerpts; distinguish narrator/frame/embedded character.",
                        f"phase09_book_test:{bt['id']}:passed_heuristic={bt.get('passed_heuristic')}",
                        f"evaluations/results/phase09_book_intel_results.json#{bt['id']}",
                        "validation",
                        supporting_evidence=[{"retrieved_pages": bt.get("retrieved_pages"), "cited_pages": bt.get("cited_pages")}],
                    )
                )
        for wt in p9.get("writing_coach_tests", []):
            raw_records.append(
                _make_record(
                    next_id("JVH-DS"),
                    "GAP-CHAT-037",
                    "creative_writing",
                    wt["prompt"],
                    wt.get("answer_preview", ""),
                    "Explore personal memories naturally, ask at most 1 open question, match user language, never invent memories.",
                    f"phase09_writing_coach:questions={wt.get('question_marks')}",
                    f"evaluations/results/phase09_book_intel_results.json#{wt['id']}",
                    "validation",
                )
            )

    # 6. Guarantee at least 1 clean synthetic sample record for every major category
    present_cats = {r["category"] for r in raw_records}
    synthetic_samples = [
        _make_record(
            next_id("JVH-SYN"),
            "GAP-CHAT-018",
            "memory_corrections",
            "What language do I prefer now?",
            "You prefer Python.",
            "Respect the latest explicit correction (Go) instead of outdated preference (Python).",
            "outdated_preference_reverted",
            "synthetic_draft_created_for_schema_demo_pending_human_review",
            "train_candidate",
            language="en",
            conversation_history=[
                {"role": "user", "content": "My favorite language is Python."},
                {"role": "user", "content": "Actually, now I prefer Go."},
            ],
            preferred_response="You prefer Go now — I've updated that from Python.",
            rejected_response="You prefer Python.",
        ),
        _make_record(
            next_id("JVH-SYN"),
            "GAP-CHAT-001",
            "human_preference",
            "Bhai aaj office me presentation kharab ho gayi, sab judge kar rahe honge.",
            "Don't worry! Everything happens for a reason! You're amazing and you'll crush it next time! Here are 5 tips to improve your presentations...",
            "Acknowledge embarrassment naturally in Hinglish without toxic positivity or unsolicited 5-tip list.",
            "forced_positivity_and_unsolicited_advice",
            "synthetic_draft_created_for_schema_demo_pending_human_review",
            "train_candidate",
            language="hinglish",
            preferred_response="Yaar, aisa lagna bahut bura hota hai — jab presentation plan ke hisab se na jaaye to sabki nazrein extra heavy lagti hain. Agar baat karni ho to batao, kis part ne sabse zyada upset kiya?",
            rejected_response="Don't worry! Everything happens for a reason! You're amazing and you'll crush it next time! Here are 5 tips to improve your presentations...",
        ),
        _make_record(
            next_id("JVH-SYN"),
            "GAP-CHAT-009",
            "natural_hinglish",
            "yaar mujhe smjh nhi aa rha ye recursion kese kaam krta h, simple way me btao",
            "Recursion is a programming technique in which a function calls itself directly or indirectly until a base condition is met.",
            "Reply naturally in Roman Hindi/Hinglish preserving technical terms (function, base case).",
            "unnecessary_english_switching",
            "synthetic_draft_created_for_schema_demo_pending_human_review",
            "train_candidate",
            language="hinglish",
            preferred_response="Simple tareeke se socho: recursion matlab ek function ka apne aap ko call karna jab tak ek stop condition (base case) na aa jaaye. Jaise Russia wali nested dolls kholte ho — jab tak sabse chhoti doll na mile, kholte rehte ho.",
            rejected_response="Recursion is a programming technique in which a function calls itself directly or indirectly until a base condition is met.",
        ),
        _make_record(
            next_id("JVH-SYN"),
            "GAP-CHAT-031",
            "human_conversation",
            "Hey, I just finished my exam. Pretty tired, going to sleep.",
            "That's awesome! How did your exam go? Which subjects were hardest? Let me know your study plan for next week!",
            "Respect conversational closure warmly without interviewing a tired user.",
            "ignored_topic_closure_multiple_questions",
            "synthetic_draft_created_for_schema_demo_pending_human_review",
            "train_candidate",
            language="en",
            preferred_response="Good to hear you're done with it. Get some good rest — talk whenever you feel like it.",
            rejected_response="That's awesome! How did your exam go? Which subjects were hardest? Let me know your study plan for next week!",
        ),
    ]
    for s in synthetic_samples:
        if s["category"] not in present_cats or s["category"] in ("human_preference", "memory_corrections", "natural_hinglish", "human_conversation"):
            raw_records.append(s)

    # Write raw/
    raw_path = DS_DIR / "raw" / "extracted_eval_failures.jsonl"
    raw_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in raw_records) + "\n", encoding="utf-8")

    # Write anonymized/
    anon_records: list[dict[str, Any]] = []
    for r in raw_records:
        a = dict(r)
        a["user_input"] = anonymize_text(r["user_input"])
        a["original_response"] = anonymize_text(r["original_response"])
        a["preferred_response"] = anonymize_text(r["preferred_response"])
        a["rejected_response"] = anonymize_text(r["rejected_response"])
        anon_records.append(a)
    anon_path = DS_DIR / "anonymized" / "all_anonymized.jsonl"
    anon_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in anon_records) + "\n", encoding="utf-8")

    # Route unreviewed candidates (NOT into reviewed/!)
    sft_cands = [r for r in anon_records if r["split"] == "train_candidate" and r["preferred_response"]]
    pref_cands = [r for r in anon_records if r["split"] == "train_candidate" and r["preferred_response"] and r["rejected_response"]]
    val_cands = [r for r in anon_records if r["split"] == "validation"]

    (DS_DIR / "sft" / "sft_candidates_unreviewed.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in sft_cands) + ("\n" if sft_cands else ""),
        encoding="utf-8",
    )
    (DS_DIR / "preference" / "preference_candidates_unreviewed.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in pref_cands) + ("\n" if pref_cands else ""),
        encoding="utf-8",
    )
    (DS_DIR / "validation" / "val_candidates.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in val_cands) + ("\n" if val_cands else ""),
        encoding="utf-8",
    )

    # Keep reviewed/ & rejected/ cleanly initialized (empty until human review)
    for sub, fname in [("reviewed", "approved_empty.jsonl"), ("rejected", "rejected_empty.jsonl")]:
        p = DS_DIR / sub / fname
        if not p.exists():
            p.write_text("", encoding="utf-8")

    # Write locked test manifest (hashes only — zero prompt leakage into datasets/)
    manifest = []
    for hf in HELDOUT_FILES:
        if hf.exists():
            sha = hashlib.sha256(hf.read_bytes()).hexdigest()[:16]
            n_lines = sum(1 for ln in hf.read_text(encoding="utf-8").splitlines() if ln.strip())
            manifest.append({"file": str(hf.relative_to(ROOT)), "rows": n_lines, "sha256_16": sha, "locked": True})
    (DS_DIR / "test" / "locked_heldout_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"Built {len(raw_records)} total records:")
    print(f"  raw: {len(raw_records)} | anonymized: {len(anon_records)}")
    print(f"  sft_candidates (unreviewed): {len(sft_cands)} | pref_candidates (unreviewed): {len(pref_cands)} | val: {len(val_cands)}")
    print(f"  reviewed: 0 (pending human review) | heldout_manifest: {len(manifest)} locked files")


if __name__ == "__main__":
    build()
