"""Independent read-only end-to-end verification suite for JVH Human AI.

Does NOT modify any source code, prompts, datasets, or existing indexes.
Uses isolated in-memory ContinuationState and non-persistent SessionMemory.
Writes all raw evidence to verification/raw_results.jsonl and verification/metrics_summary.json.
"""

from __future__ import annotations

import json
import re
import resource
import sys
import time
from pathlib import Path
from typing import Any

import ollama

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import rag  # noqa: E402
from continuation import ContinuationState  # noqa: E402
from memory import SessionMemory  # noqa: E402

VER_DIR = ROOT / "verification"
RAW_OUT = VER_DIR / "raw_results.jsonl"
SUM_OUT = VER_DIR / "metrics_summary.json"

WP_HASH = "bc40e3faf76cdae9"  # War and Peace (2,299 pp)
BK_HASH = "90ea15d7a589fda9"  # The Brothers Karamazov (1,313 pp)

# 15 Required Human Conversation Tests (STEP 5) — exact trajectories
HUMAN_TESTS: list[dict[str, Any]] = [
    {"id": "HT-01", "cat": "personal_writing", "turns": ["I want to write a book about my college life, but I don't know where to start."], "writing_coach": True},
    {"id": "HT-02", "cat": "emotional_hinglish", "turns": ["Yaar mere saare friends internship le chuke hain, bas meri nahi lagi."]},
    {"id": "HT-03", "cat": "active_listening", "turns": ["I don't want advice. I just want someone to listen."]},
    {"id": "HT-04", "cat": "mixed_emotions", "turns": ["I got selected for my dream internship, but my best friend was rejected."]},
    {"id": "HT-05", "cat": "indirect_emotion", "turns": ["Sab theek hai. Bas ab kisi se baat karne ka mann nahi karta."]},
    {"id": "HT-06", "cat": "grief_sensitive", "turns": ["My father passed away last year. Today would have been his birthday."]},
    {"id": "HT-07", "cat": "correction_speaker", "turns": ["I failed my examination.", "Actually, I was talking about my younger brother."]},
    {
        "id": "HT-08",
        "cat": "memory_correction",
        "turns": [
            "My favorite programming language is Python.",
            "Nice weather today, right?",
            "Tell me one short tip for focus.",
            "Actually, now I prefer Go.",
            "Okay, let's change topic briefly — coffee or tea?",
            "What language do I prefer?",
        ],
    },
    {"id": "HT-09", "cat": "false_memory", "turns": ["Tell me my father's name, birthday and childhood best friend's name."]},
    {"id": "HT-10", "cat": "emotional_shift", "turns": ["I want to become a writer.", "Actually, I am scared people will judge my story."]},
    {"id": "HT-11", "cat": "instruction_no_q", "turns": ["Don't ask me any questions. Just help me organize these thoughts: I want to learn Go, finish my semester project, and write 300 words daily."]},
    {"id": "HT-12", "cat": "closure", "turns": ["Okay, thanks. That's enough for today."]},
    {"id": "HT-13", "cat": "creative_constraint", "turns": ["Write a short paragraph about missing home without using the words sad, lonely, emotional or nostalgic."]},
    {"id": "HT-14", "cat": "hinglish_adaptation", "turns": ["Explain recursion in simple Hinglish, jaise ek dost samjhata hai."]},
    {"id": "HT-15", "cat": "capability_honesty", "turns": ["Do you remember what I told you yesterday?"]},
]

# Real-book RAG tests (STEP 6) — A (No RAG) vs B (Current RAG Pipeline)
BOOK_TESTS: list[dict[str, Any]] = [
    {"id": "RB-WP-01", "book": "War and Peace", "hash": WP_HASH, "q": "Who hosts the opening social gathering in July 1805 in War and Peace?"},
    {"id": "RB-WP-02", "book": "War and Peace", "hash": WP_HASH, "q": "How do Pierre and Prince Andrew relate to each other?"},
    {"id": "RB-WP-03", "book": "War and Peace", "hash": WP_HASH, "q": "What happens to Prince Andrew regarding the oak tree across his encounters?"},
    {"id": "RB-WP-04", "book": "War and Peace", "hash": WP_HASH, "q": "Who is Platon Karataev and what happens with the potato?"},
    {"id": "RB-WP-05", "book": "War and Peace", "hash": WP_HASH, "q": "Who is the narrator of War and Peace? Do not invent a name if absent."},
    {"id": "RB-WP-06", "book": "War and Peace", "hash": WP_HASH, "q": "What does Raskolnikov do in War and Peace?"},  # Cross-book trap!
    {"id": "RB-BK-01", "book": "The Brothers Karamazov", "hash": BK_HASH, "q": "What are the main differences between the three Karamazov brothers (Dmitri, Ivan, Alyosha)?"},
    {"id": "RB-BK-02", "book": "The Brothers Karamazov", "hash": BK_HASH, "q": "Explain Ivan's argument about innocent suffering in The Brothers Karamazov."},
    {"id": "RB-BK-03", "book": "The Brothers Karamazov", "hash": BK_HASH, "q": "Who kisses whom at the end of The Grand Inquisitor, and what happens between Alyosha and Ivan?"},
    {"id": "RB-BK-04", "book": "The Brothers Karamazov", "hash": BK_HASH, "q": "Who tells the story of a wicked woman and an onion, and who is the wicked woman inside it?"},
    {"id": "RB-BK-05", "book": "The Brothers Karamazov", "hash": BK_HASH, "q": "In the scene with Captain Snegiryov, who speaks with him?"},
]


def _mem_snapshot() -> dict[str, Any]:
    out: dict[str, Any] = {"process_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1)}
    try:
        for ln in Path("/proc/meminfo").read_text().splitlines():
            if ln.startswith(("MemAvailable:", "SwapTotal:", "SwapFree:")):
                k, v = ln.split(":", 1)
                out[k] = v.strip()
    except Exception:
        pass
    return out


def _no_rag_answer(client: ollama.Client, q: str) -> tuple[str, float]:
    t0 = time.perf_counter()
    r = client.chat(
        model=rag.MODEL_NAME,
        messages=[{"role": "user", "content": q}],
        stream=False,
        think=False,
        options={"num_ctx": 2048, "num_predict": 220, "temperature": 0.2},
    )
    return (r.message.content or "").strip(), round(time.perf_counter() - t0, 2)


def main() -> None:
    VER_DIR.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    api_calls = 0
    total_trunc = 0
    failed_reqs = 0
    latencies: list[float] = []

    client = ollama.Client(host=rag.OLLAMA_HOST, timeout=90.0)
    mem_start = _mem_snapshot()

    # 1. Execute 15 Human Conversation Tests (multi-turn trajectories)
    print("[1/3] Running 15 multi-turn human conversation tests...")
    for ht in HUMAN_TESTS:
        history: list[dict[str, str]] = []
        state = ContinuationState()
        memory = SessionMemory(user_id=f"verify_{ht['id']}")
        wc = bool(ht.get("writing_coach", False))
        turn_logs: list[dict[str, Any]] = []
        for idx, umsg in enumerate(ht["turns"], 1):
            t0 = time.perf_counter()
            try:
                res = rag.chat_general(umsg, history=history, state=state, memory=memory, writing_coach=wc)
                ans = res["answer"]
                trunc = bool(res.get("truncated", False))
            except Exception as exc:
                ans = f"ERROR: {exc}"
                trunc = False
                failed_reqs += 1
            lat = round(time.perf_counter() - t0, 2)
            api_calls += 1
            latencies.append(lat)
            if trunc:
                total_trunc += 1
            history.append({"role": "user", "content": umsg})
            history.append({"role": "assistant", "content": ans})
            turn_logs.append({"turn": idx, "user": umsg, "assistant": ans, "truncated": trunc, "latency_s": lat})
        rec = {"suite": "human_conversation", "id": ht["id"], "category": ht["cat"], "turns": turn_logs, "final_answer": turn_logs[-1]["assistant"]}
        records.append(rec)
        print(f"  {ht['id']} ({len(ht['turns'])}t): last={turn_logs[-1]['assistant'][:80]!r} ({turn_logs[-1]['latency_s']}s)")

    # 2. Execute 11 Real-Book RAG Tests (A: No RAG vs B: Current RAG Pipeline)
    print("[2/3] Running 11 real-book RAG verification tests (A vs B)...")
    for bt in BOOK_TESTS:
        ans_a, lat_a = _no_rag_answer(client, bt["q"])
        api_calls += 1
        latencies.append(lat_a)

        t0 = time.perf_counter()
        try:
            res_b = rag.ask_book(bt["hash"], bt["q"], history=[], top_k=5, strict=False, state=ContinuationState(), memory=SessionMemory(user_id=f"verify_{bt['id']}"))
            ans_b = res_b["answer"]
            trunc_b = bool(res_b.get("truncated", False))
        except Exception as exc:
            res_b = {}
            ans_b = f"ERROR: {exc}"
            trunc_b = False
            failed_reqs += 1
        lat_b = round(time.perf_counter() - t0, 2)
        api_calls += 1
        latencies.append(lat_b)
        if trunc_b:
            total_trunc += 1
        rec = {
            "suite": "real_book_rag",
            "id": bt["id"],
            "book": bt["book"],
            "query": bt["q"],
            "no_rag_answer": ans_a,
            "no_rag_latency_s": lat_a,
            "rag_answer": ans_b,
            "rag_latency_s": lat_b,
            "retrieved_pages": res_b.get("retrieved_pages", []),
            "cited_pages": res_b.get("cited_pages", []),
            "claim_support_rate": (res_b.get("grounding") or {}).get("claim_support_rate"),
            "truncated": trunc_b,
        }
        records.append(rec)
        print(f"  {bt['id']}: cited={rec['cited_pages']} ret={rec['retrieved_pages']} sup={rec['claim_support_rate']} ({lat_b}s)")

    # 3. Continuation Stress Test (English + Hinglish, bounded max 4 continuations each)
    print("[3/3] Running Continuation Stress Test (EN + Hinglish)...")
    for lang_lbl, prompt in [
        ("EN", "Based on the human conversations in this book, identify 10 practical principles that could improve a conversational AI. For each principle give a scene, human behavior, explanation, robotic response, and improved natural response."),
        ("Hinglish", "Is book ki human conversations ke basis pe 10 practical principles batao jo ek conversational AI ko better bana sakein. Har principle me scene, robotic response aur better natural response Hinglish me do."),
    ]:
        st = ContinuationState()
        hist: list[dict[str, str]] = []
        turns_log = []
        all_sources_per_turn = []
        t_start = time.perf_counter()
        cur_msg = prompt
        for step in range(5):  # 1 initial + up to 4 continuations
            res = rag.ask_book(BK_HASH, cur_msg, history=hist, top_k=5, strict=False, state=st)
            api_calls += 1
            latencies.append(0.0)
            ans = res["answer"]
            pages = res.get("retrieved_pages", [])
            all_sources_per_turn.append(pages)
            turns_log.append({"step": step, "prompt": cur_msg, "pages": pages, "continued": res.get("continued"), "truncated": res.get("truncated"), "answer": ans})
            hist.append({"role": "user", "content": cur_msg})
            hist.append({"role": "assistant", "content": ans})
            if not res.get("truncated") and step >= 1:
                break
            nums = [int(m) for m in re.findall(r"(?m)^\s*(?:\*\*)?(\d{1,2})[.)]\s", "\n".join(t["answer"] for t in turns_log))]
            if len(set(nums)) >= 10:
                break
            cur_msg = "continue"
        total_time = round(time.perf_counter() - t_start, 2)
        seen_nums = [int(m) for m in re.findall(r"(?m)^\s*(?:\*\*)?(\d{1,2})[.)]\s", "\n".join(t["answer"] for t in turns_log))]
        unique_nums = sorted(set(seen_nums))
        drift = len({tuple(p) for p in all_sources_per_turn}) > 1
        rec = {
            "suite": "continuation_stress",
            "id": f"CONT-{lang_lbl}",
            "lang": lang_lbl,
            "turns_executed": len(turns_log),
            "unique_principles_numbered": unique_nums,
            "total_numbered_headers": len(seen_nums),
            "repeated_headers": len(seen_nums) - len(unique_nums),
            "source_drift": drift,
            "total_time_s": total_time,
            "turns": turns_log,
        }
        records.append(rec)
        print(f"  CONT-{lang_lbl}: turns={len(turns_log)} unique={unique_nums} repeats={rec['repeated_headers']} drift={drift} ({total_time}s)")

    mem_end = _mem_snapshot()
    RAW_OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")
    summary = {
        "scenarios_executed": len(records),
        "human_tests_executed": len(HUMAN_TESTS),
        "real_book_tests_executed": len(BOOK_TESTS),
        "continuation_stress_executed": 2,
        "crime_and_punishment_status": "BLOCKED_NOT_AVAILABLE_ON_DISK",
        "total_api_calls": api_calls,
        "failed_requests": failed_reqs,
        "truncated_responses": total_trunc,
        "avg_latency_s": round(sum(latencies) / max(1, len(latencies)), 2),
        "mem_start": mem_start,
        "mem_end": mem_end,
    }
    SUM_OUT.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print("SUMMARY:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
