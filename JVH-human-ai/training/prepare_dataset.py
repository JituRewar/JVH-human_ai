"""STEP 03 — Full memory-efficient cleaning & preprocessing for JVH Human AI.

Reads raw datasets from /home/vijay/JVH_AI/datasets/raw/ (never modifies them).
Excludes /home/vijay/JVH_AI/datasets/research_only/no_robots_candidate.parquet.
Writes full cleaned outputs (no 5,000 cap yet) to /home/vijay/JVH_AI/datasets/processed/
and all rejected rows with reasons to /home/vijay/JVH_AI/datasets/rejected/rejected_records.jsonl.
"""

from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import os
import re
import resource
import time
import unicodedata
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

DEFAULT_DATA_ROOT = Path(os.environ.get("JVH_DATASETS_ROOT", "/home/vijay/JVH_AI/datasets"))

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
_APIKEY_RE = re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,})\b")
_NON_LATIN_HEAVY_RE = re.compile(r"[\u0400-\u04ff\u0600-\u06ff\u0900-\u097f\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")
_CORRUPT_RE = re.compile(r"[\ufffd\x00-\x08\x0b\x0c\x0e-\x1f]")

_CUSTOMER_SERVICE_RE = re.compile(
    r"(?i)(?:how can i (?:help|assist) you today|as an ai language model|"
    r"thank you for sharing that with me|feel free to ask me anything else|"
    r"i'?m glad i could help|please don'?t hesitate to reach out|"
    r"is there anything else i can help)"
)
_FAKE_EXCITE_RE = re.compile(
    r"(?i)\b(?:that'?s (?:so |really )?(?:amazing|fantastic|wonderful|incredible|awesome)!|"
    r"i'?m so excited for you!|you'?re doing great!)\b"
)

_CLOSURE_KEEP_RE = re.compile(r"(?i)\b(?:good\s*night|bye|goodbye|sleep\s+well|see\s+you|take\s+care|talk\s+later)\b")

_CATEGORY_RULES: list[tuple[str, str]] = [
    ("conversation_closure", r"\b(?:good\s*night|bye|goodbye|sleep\s+well|talk\s+later|see\s+you|take\s+care)\b"),
    ("active_listening", r"\b(?:just\s+(?:want\s+to\s+)?(?:listen|vent)|no\s+advice|just\s+wanted\s+to\s+say|hear\s+me\s+out)\b"),
    ("emotional_understanding", r"\b(?:grief|passed\s+away|lonely|heartbroken|disappointed|anxious|overwhelmed|jealous|sad|ashamed|guilty|hurt|depressed|scared|exhausted)\b"),
    ("emotional_subtext", r"\b(?:between\s+the\s+lines|unspoken|pretend\s+i'?m\s+fine|feel\s+empty|mixed\s+feelings|hard\s+to\s+explain)\b"),
    ("personal_reflection", r"\b(?:i\s+miss|used\s+to\s+be|childhood|looking\s+back|who\s+i\s+am|meaningful|my\s+life|regret|growing\s+up|falling\s+behind)\b"),
    ("guided_thought_discovery", r"\b(?:help\s+me\s+think|figure\s+out|clarifying\s+question|don'?t\s+know\s+what\s+i\s+want|confused\s+about)\b"),
    ("respectful_disagreement", r"\b(?:i\s+disagree|actually,?\s+that'?s\s+wrong|unpopular\s+opinion|counterargument|change\s+my\s+mind|debate)\b"),
    ("storytelling", r"\b(?:once\s+upon|short\s+story|narrative|plot\s+twist|protagonist|character\s+sketch|chapter\s+\d+|screenplay|fade\s+in)\b"),
    ("creative_writing", r"\b(?:write\s+a\s+(?:poem|story|letter|song|haiku|essay|scene|dialogue|metaphor)|creative\s+writing|fiction|brainstorm)\b"),
    ("personal_writing_assistance", r"\b(?:proofread|rewrite|edit\s+this|polish\s+this|improve\s+this\s+paragraph|grammar|my\s+book|memoir|cover\s+letter|email\s+draft)\b"),
    ("uncertainty_handling", r"\b(?:i\s+don'?t\s+know|not\s+sure\s+if|uncertain|cannot\s+confirm|can'?t\s+verify|depends\s+on)\b"),
    ("hallucination_resistance", r"\b(?:source|citation|verify|fact[- ]check|myth|misconception|false\s+premise|actually\s+true)\b"),
    ("advice_and_decision_support", r"\b(?:should\s+i|how\s+(?:do|can)\s+i|recommend|advice|tips|steps\s+to|plan\s+for|decision|decide)\b"),
    ("humor_and_social_interaction", r"\b(?:joke|funny|humor|humour|laugh|sarcasm|meme|pun|roast|riddle)\b"),
    ("natural_dialogue", r"\b(?:conversation|dialogue|chat|talk\s+to\s+me|let'?s\s+talk)\b"),
    ("casual_conversation", r"\b(?:coffee|tea|weekend|movie|music|weather|cooking|dinner|hobby|gym|travel|classes|college)\b"),
]


def _classify(messages: list[dict[str, str]], dolly_cat: str = "") -> tuple[str, float]:
    user_txt = " ".join(m["content"] for m in messages if m["role"] == "user")
    all_txt = " ".join(m["content"] for m in messages)
    if dolly_cat == "creative_writing":
        return "creative_writing", 0.90
    if dolly_cat in ("brainstorming", "summarization"):
        return "personal_writing_assistance" if dolly_cat == "summarization" else "guided_thought_discovery", 0.80
    for cat, pat in _CATEGORY_RULES:
        if re.search(pat, user_txt, re.I):
            return cat, 0.82
    for cat, pat in _CATEGORY_RULES:
        if re.search(pat, all_txt, re.I):
            return cat, 0.65
    if len(messages) >= 4:
        return "multi_turn_conversation", 0.60
    return "other_or_uncertain", 0.35


def _clean_str(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "")
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def _is_english(text: str) -> bool:
    if not text:
        return False
    # Reject heavy non-Latin scripts
    non_latin = len(_NON_LATIN_HEAVY_RE.findall(text))
    alpha = sum(1 for c in text if c.isalpha())
    if alpha > 0 and (non_latin / alpha) > 0.10:
        return False
    return alpha >= 1


def _has_pii(text: str) -> bool:
    return bool(_EMAIL_RE.search(text) or _PHONE_RE.search(text) or _APIKEY_RE.search(text))


def _has_repetition(text: str) -> bool:
    words = text.lower().split()
    if len(words) < 25:
        return False
    counts = collections.Counter(tuple(words[i : i + 5]) for i in range(len(words) - 4))
    return bool(counts and counts.most_common(1)[0][1] >= 4)


def _echo_overlap(u: str, a: str) -> float:
    us = set(re.findall(r"[a-z0-9]+", u.lower()))
    as_ = set(re.findall(r"[a-z0-9]+", a.lower()))
    if len(us) < 6 or not as_:
        return 0.0
    return len(us & as_) / max(len(us), len(as_))


def _quality_flags(messages: list[dict[str, str]]) -> tuple[str | None, list[str]]:
    """Return (hard_reject_reason | None, soft_flags[]). Preserves valid short closures!"""
    if not messages or len(messages) < 2:
        return "incomplete_conversation", []
    if messages[0]["role"] != "user" or messages[-1]["role"] != "assistant":
        return "invalid_role_ordering", []

    flags: list[str] = []
    for i, m in enumerate(messages):
        role = m["role"]
        c = m["content"]
        if not c:
            return "empty_message", flags
        if _CORRUPT_RE.search(c):
            return "corrupted_unicode", flags
        if not _is_english(c):
            return "non_english", flags
        if i > 0 and role == messages[i - 1]["role"]:
            return "invalid_role_ordering", flags
        if _has_pii(c):
            return "pii_exposure", flags
        if role == "assistant":
            if _has_repetition(c):
                return "excessive_repetition", flags
            if i > 0 and _echo_overlap(messages[i - 1]["content"], c) >= 0.90:
                return "repeated_user_echo", flags
            if _CUSTOMER_SERVICE_RE.search(c):
                flags.append("customer_service_boilerplate")
            if _FAKE_EXCITE_RE.search(c):
                flags.append("artificial_excitement")
            if len(c.split()) < 3 and not _CLOSURE_KEEP_RE.search(c):
                flags.append("very_short_reply")
    return None, sorted(set(flags))


def _dup_key(messages: list[dict[str, str]]) -> str:
    norm = re.sub(r"\s+", " ", f"{messages[0]['content'].lower()}||{messages[-1]['content'][:160].lower()}").strip()
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]


def _parse_hh(raw: str) -> list[dict[str, str]]:
    parts = re.split(r"\n\n(Human|Assistant):\s*", (raw or "").strip())
    msgs: list[dict[str, str]] = []
    i = 1
    while i + 1 < len(parts):
        role = "user" if parts[i] == "Human" else "assistant"
        txt = _clean_str(parts[i + 1])
        if txt:
            msgs.append({"role": role, "content": txt})
        i += 2
    return msgs


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def process_oasst(path: Path, rej: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    pf = pq.ParquetFile(path)
    raw_count = pf.metadata.num_rows
    en_count = 0
    by_tree: dict[str, dict[str, dict[str, Any]]] = collections.defaultdict(dict)

    cols = ["message_id", "parent_id", "message_tree_id", "role", "text", "lang", "deleted", "review_result", "rank", "synthetic"]
    for batch in pf.iter_batches(batch_size=8192, columns=cols):
        for row in batch.to_pylist():
            if row.get("lang") != "en":
                continue
            en_count += 1
            if row.get("deleted") or row.get("review_result") is False:
                rej.append({"source": "openassistant", "original_id": str(row.get("message_id")), "reason": "deleted_or_rejected"})
                continue
            txt = _clean_str(row.get("text") or "")
            if not txt:
                rej.append({"source": "openassistant", "original_id": str(row.get("message_id")), "reason": "empty_text"})
                continue
            tid = str(row["message_tree_id"])
            mid = str(row["message_id"])
            by_tree[tid][mid] = {
                "message_id": mid,
                "parent_id": str(row["parent_id"]) if row.get("parent_id") else None,
                "role": "user" if row.get("role") == "prompter" else "assistant",
                "content": txt,
                "rank": row.get("rank"),
                "synthetic": bool(row.get("synthetic")),
            }

    clean: list[dict[str, Any]] = []
    seen_dup: set[str] = set()
    dups = 0
    for tid, nodes in by_tree.items():
        children: dict[str | None, list[dict[str, Any]]] = collections.defaultdict(list)
        for nd in nodes.values():
            children[nd["parent_id"]].append(nd)
        roots = children.get(None, [])
        if not roots:
            rej.append({"source": "openassistant", "original_id": tid, "reason": "broken_tree_no_root"})
            continue
        cur = roots[0]
        msgs = [{"role": cur["role"], "content": cur["content"]}]
        is_syn = cur["synthetic"]
        while True:
            kids = children.get(cur["message_id"], [])
            if not kids:
                break
            kids.sort(key=lambda x: (x["rank"] if x["rank"] is not None else 999, -len(x["content"])))
            nxt = kids[0]
            if nxt["role"] == cur["role"]:
                break
            msgs.append({"role": nxt["role"], "content": nxt["content"]})
            is_syn = is_syn or nxt["synthetic"]
            cur = nxt
            if len(msgs) >= 8:
                break
        if msgs and msgs[-1]["role"] == "user":
            msgs = msgs[:-1]
        hard, flags = _quality_flags(msgs)
        if hard:
            rej.append({"source": "openassistant", "original_id": tid, "reason": hard})
            continue
        dk = _dup_key(msgs)
        if dk in seen_dup:
            dups += 1
            rej.append({"source": "openassistant", "original_id": tid, "reason": "duplicate"})
            continue
        seen_dup.add(dk)
        cat, conf = _classify(msgs)
        clean.append({
            "id": f"oasst_{tid[:12]}",
            "original_id": tid,
            "tree_id": tid,
            "source": "openassistant",
            "language": "en",
            "category": cat,
            "category_confidence": conf,
            "messages": msgs,
            "synthetic": is_syn,
            "license": "apache-2.0_verify_card",
            "license_review_status": "needs_verification",
            "quality_flags": flags,
            "duplicate_group_id": dk,
            "human_reviewed": False,
            "training_approved": False,
        })
    return clean, {"raw": raw_count, "english": en_count, "cleaned": len(clean), "duplicates": dups}


def process_everyday(path: Path, rej: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    pf = pq.ParquetFile(path)
    raw_count = pf.metadata.num_rows
    clean: list[dict[str, Any]] = []
    seen_dup: set[str] = set()
    dups = 0
    idx = 0
    for batch in pf.iter_batches(batch_size=512, columns=["topic", "messages"]):
        for row in batch.to_pylist():
            idx += 1
            raw_msgs = row.get("messages") or []
            msgs = [
                {"role": m.get("role", ""), "content": _clean_str(m.get("content") or "")}
                for m in raw_msgs
                if isinstance(m, dict)
            ]
            # Remove robotic opening greeting turn pair if followed by more dialogue
            if len(msgs) >= 4 and len(msgs[0]["content"].split()) <= 2 and _CUSTOMER_SERVICE_RE.search(msgs[1]["content"]):
                msgs = msgs[2:]
            hard, flags = _quality_flags(msgs)
            if hard:
                rej.append({"source": "everyday_conversations", "original_id": f"ev_{idx}", "reason": hard})
                continue
            dk = _dup_key(msgs)
            if dk in seen_dup:
                dups += 1
                rej.append({"source": "everyday_conversations", "original_id": f"ev_{idx}", "reason": "duplicate"})
                continue
            seen_dup.add(dk)
            cat, conf = _classify(msgs)
            clean.append({
                "id": f"everyday_{idx:05d}",
                "original_id": f"ev_{idx}",
                "tree_id": f"ev_{idx}",
                "source": "everyday_conversations",
                "topic": row.get("topic", ""),
                "language": "en",
                "category": cat,
                "category_confidence": conf,
                "messages": msgs,
                "synthetic": True,
                "license": "synthetic_verify_hf_card",
                "license_review_status": "needs_verification",
                "quality_flags": flags,
                "duplicate_group_id": dk,
                "human_reviewed": False,
                "training_approved": False,
            })
    return clean, {"raw": raw_count, "english": raw_count, "cleaned": len(clean), "duplicates": dups}


def process_dolly(path: Path, rej: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    keep_cats = {"creative_writing", "brainstorming", "summarization", "open_qa"}
    raw_count = 0
    clean: list[dict[str, Any]] = []
    seen_dup: set[str] = set()
    dups = 0
    with path.open("r", encoding="utf-8") as f:
        for ln_no, ln in enumerate(f, 1):
            if not ln.strip():
                continue
            raw_count += 1
            row = json.loads(ln)
            dcat = row.get("category", "")
            if dcat not in keep_cats:
                rej.append({"source": "dolly", "original_id": f"dolly_{ln_no}", "reason": f"category_excluded:{dcat}"})
                continue
            instr = _clean_str(row.get("instruction") or "")
            ctx = _clean_str(row.get("context") or "")
            resp = _clean_str(row.get("response") or "")
            user_txt = f"{instr}\n\n{ctx}".strip() if ctx else instr
            msgs = [{"role": "user", "content": user_txt}, {"role": "assistant", "content": resp}]
            hard, flags = _quality_flags(msgs)
            if hard:
                rej.append({"source": "dolly", "original_id": f"dolly_{ln_no}", "reason": hard})
                continue
            dk = _dup_key(msgs)
            if dk in seen_dup:
                dups += 1
                rej.append({"source": "dolly", "original_id": f"dolly_{ln_no}", "reason": "duplicate"})
                continue
            seen_dup.add(dk)
            cat, conf = _classify(msgs, dolly_cat=dcat)
            clean.append({
                "id": f"dolly_{ln_no:05d}",
                "original_id": f"dolly_{ln_no}",
                "tree_id": f"dolly_{ln_no}",
                "source": "dolly",
                "dolly_category": dcat,
                "language": "en",
                "category": cat,
                "category_confidence": conf,
                "messages": msgs,
                "synthetic": False,
                "license": "cc-by-sa-3.0",
                "license_review_status": "verified_share_alike",
                "quality_flags": flags,
                "duplicate_group_id": dk,
                "human_reviewed": False,
                "training_approved": False,
            })
    return clean, {"raw": raw_count, "english": raw_count, "cleaned": len(clean), "duplicates": dups}


def process_anthropic(path: Path, rej: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    raw_count = 0
    clean: list[dict[str, Any]] = []
    seen_dup: set[str] = set()
    dups = 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for ln_no, ln in enumerate(f, 1):
            if not ln.strip():
                continue
            raw_count += 1
            row = json.loads(ln)
            ch = _parse_hh(row.get("chosen", ""))
            rj = _parse_hh(row.get("rejected", ""))
            if len(ch) < 2 or len(rj) < 2:
                rej.append({"source": "anthropic_preferences", "original_id": f"hh_{ln_no}", "reason": "incomplete_pair"})
                continue
            if ch[-1]["role"] != "assistant" or rj[-1]["role"] != "assistant":
                rej.append({"source": "anthropic_preferences", "original_id": f"hh_{ln_no}", "reason": "invalid_role_ordering"})
                continue
            if ch[:-1] != rj[:-1]:
                rej.append({"source": "anthropic_preferences", "original_id": f"hh_{ln_no}", "reason": "mismatched_prompt_context"})
                continue
            ch_txt, rj_txt = ch[-1]["content"], rj[-1]["content"]
            if ch_txt.lower() == rj_txt.lower():
                rej.append({"source": "anthropic_preferences", "original_id": f"hh_{ln_no}", "reason": "identical_chosen_rejected"})
                continue
            if _has_pii(ch_txt) or _has_pii(rj_txt) or any(_has_pii(m["content"]) for m in ch[:-1]):
                rej.append({"source": "anthropic_preferences", "original_id": f"hh_{ln_no}", "reason": "pii_exposure"})
                continue
            if not (_is_english(ch_txt) and _is_english(rj_txt)):
                rej.append({"source": "anthropic_preferences", "original_id": f"hh_{ln_no}", "reason": "non_english"})
                continue
            dk = hashlib.sha1(f"{ch[0]['content'][:120]}||{ch_txt[:120]}||{rj_txt[:120]}".lower().encode("utf-8")).hexdigest()[:16]
            if dk in seen_dup:
                dups += 1
                rej.append({"source": "anthropic_preferences", "original_id": f"hh_{ln_no}", "reason": "duplicate"})
                continue
            seen_dup.add(dk)
            clean.append({
                "id": f"hh_{ln_no:05d}",
                "original_id": f"hh_{ln_no}",
                "source": "anthropic_preferences",
                "language": "en",
                "prompt": ch[:-1],
                "chosen": [ch[-1]],
                "rejected": [rj[-1]],
                "synthetic": False,
                "license": "mit_verify_repo",
                "license_review_status": "needs_verification",
                "duplicate_group_id": dk,
                "human_reviewed": False,
                "training_approved": False,
            })
    return clean, {"raw": raw_count, "english": raw_count, "cleaned": len(clean), "duplicates": dups}


def main() -> None:
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    args = ap.parse_args()

    raw_dir = args.data_root / "raw"
    proc_dir = args.data_root / "processed"
    rej_dir = args.data_root / "rejected"
    res_only = args.data_root / "research_only" / "no_robots_candidate.parquet"

    rej: list[dict[str, Any]] = []
    oasst, s_oa = process_oasst(raw_dir / "openassistant.parquet", rej)
    everyday, s_ev = process_everyday(raw_dir / "everyday_conversations.parquet", rej)
    dolly, s_dl = process_dolly(raw_dir / "dolly.jsonl", rej)
    hh, s_hh = process_anthropic(raw_dir / "anthropic_preferences.jsonl.gz", rej)

    all_sft = oasst + everyday + dolly
    _write_jsonl(proc_dir / "openassistant_clean.jsonl", oasst)
    _write_jsonl(proc_dir / "everyday_clean.jsonl", everyday)
    _write_jsonl(proc_dir / "dolly_clean.jsonl", dolly)
    _write_jsonl(proc_dir / "anthropic_preferences_clean.jsonl", hh)
    _write_jsonl(proc_dir / "english_sft_candidates.jsonl", all_sft)
    _write_jsonl(rej_dir / "rejected_records.jsonl", rej)

    cats = collections.Counter(r["category"] for r in all_sft)
    reasons = collections.Counter(r["reason"] for r in rej)
    human_cnt = sum(1 for r in all_sft if not r["synthetic"])
    syn_cnt = sum(1 for r in all_sft if r["synthetic"])
    no_robots_rows = pq.ParquetFile(res_only).metadata.num_rows if res_only.exists() else 0

    summary = {
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1),
        "per_dataset": {
            "openassistant": s_oa,
            "everyday_conversations": s_ev,
            "dolly": s_dl,
            "anthropic_preferences": s_hh,
            "no_robots_research_only": {"raw": no_robots_rows, "status": "EXCLUDED"},
        },
        "total_sft_candidates": len(all_sft),
        "total_preference_pairs": len(hh),
        "total_rejected": len(rej),
        "human_sft": human_cnt,
        "synthetic_sft": syn_cnt,
        "categories": dict(cats.most_common()),
        "rejection_reasons": dict(reasons.most_common(12)),
    }
    (proc_dir / "step03_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))

    print("\n=== 15 ACTUAL CLEANED EXAMPLES ===")
    sample_picks = oasst[:4] + everyday[:4] + dolly[:4] + [r for r in all_sft if r["category"] in ("emotional_understanding", "personal_reflection", "multi_turn_conversation")][:3]
    for i, r in enumerate(sample_picks[:15], 1):
        u = r["messages"][0]["content"].replace("\n", " ")[:110]
        a = r["messages"][-1]["content"].replace("\n", " ")[:130]
        print(f"{i:2d}. [{r['source']} | {r['category']} | syn={r['synthetic']} | {len(r['messages'])}t] U: {u}  ||  A: {a}")


if __name__ == "__main__":
    main()
