"""Phase 15 controlled experiments (A / B / C / D) — deterministic context engineering benchmark.

Compares:
- Exp A: Legacy Phase 14 prompt construction (`trim_history_to_budget`, full memory dump, unbudgeted RAG)
- Exp B: Dynamic component selection + central `ContextBudgetManager` (enforcing `num_ctx`, output reservation)
- Exp C: Exp B + relevance-aware paired history, bounded memory selection, diversity-aware RAG allocation
- Exp D: Exp C + optional safe extractive compression on overflowing high-value pairs

Note: Live `qwen3:1.7b` inference metrics are NOT fabricated; `/usr/bin/python3` lacks `ollama` package.
All token counts are explicitly labeled `"estimated"` (pure-Python conservative estimator).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import time
import tracemalloc
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT))

from jvh.config import NUM_CTX, RAG_MAX_CONTEXT_TOKENS
from jvh.context_budget import (
    TokenEstimator,
    allocate_document_evidence,
    classify_context_mode,
    select_relevant_history,
    select_relevant_memories,
)
from jvh.memory import format_memory_prompt_block, trim_history_to_budget


def source_fingerprint() -> str:
    h = hashlib.sha256()
    for p in sorted((ROOT / "jvh").glob("*.py")):
        h.update(p.name.encode("utf-8"))
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def build_scenarios() -> list[dict[str, Any]]:
    filler_hist = []
    for i in range(10):
        filler_hist.append({"role": "user", "content": f"Unrelated topic {i}: tell me random trivia about planet {i} with extra filler words and details. " * 3})
        filler_hist.append({"role": "assistant", "content": f"Sure! Here is trivia about planet {i}: it has interesting storms, moons, and orbital patterns. " * 3})

    large_mems = {f"pref_{i}": f"user preference detail number {i} stored previously" for i in range(20)}
    large_mems.update({
        "name": "Aarav",
        "language": "hinglish",
        "project": "JVH-Core",
        "salary": "SYNTH_PRIVATE_SALARY_99412",
    })

    multi_hits = [
        {"page": 12, "doc_id": "doc1", "score": 0.62, "bm25_score": 6.5, "text": "Quantum indexing accelerates retrieval over structured archives. " * 12},
        {"page": 12, "doc_id": "doc1", "score": 0.58, "bm25_score": 5.2, "text": "Redundant passage from page 12 discussing the same archive indexing setup. " * 14},
        {"page": 27, "doc_id": "doc1", "score": 0.55, "bm25_score": 6.0, "text": "In 2024 the migration cut latency by 42 percent across CPU nodes. " * 10},
        {"page": 45, "doc_id": "doc1", "score": 0.49, "bm25_score": 4.8, "text": "Fallback rules preserve citations when evidence is incomplete. " * 10},
        {"page": 88, "doc_id": "doc1", "score": 0.12, "bm25_score": 0.2, "text": "Completely unrelated high token distractor passage about gardening and soil chemistry. " * 25},
    ]

    return [
        {
            "id": "S01_greeting",
            "category": "greeting",
            "route_mode": "greeting",
            "query": "Hi!",
            "history": filler_hist[:6],
            "memories": large_mems,
            "hits": [],
            "num_predict": 64,
            "expected_keywords": [],
            "forbidden_keywords": ["SYNTH_PRIVATE_SALARY_99412"],
        },
        {
            "id": "S02_early_instruction",
            "category": "contextual_followup",
            "route_mode": "technical",
            "query": "Explain caching now.",
            "history": [
                {"role": "user", "content": "Always answer in concise bullet points and reference ALPHA-77."},
                {"role": "assistant", "content": "Understood, I will use concise bullets and reference ALPHA-77."},
                *filler_hist,
            ],
            "memories": large_mems,
            "hits": [],
            "num_predict": 384,
            "expected_keywords": ["ALPHA-77"],
            "forbidden_keywords": ["SYNTH_PRIVATE_SALARY_99412"],
        },
        {
            "id": "S03_dup_history",
            "category": "bloated_history",
            "route_mode": "casual",
            "query": "Can we continue the API design?",
            "history": [
                {"role": "user", "content": "Let's design the REST API with pagination."},
                {"role": "assistant", "content": "Great, we can use cursor-based pagination for the REST API."},
                {"role": "user", "content": "Let's design the REST API with pagination."},
                {"role": "assistant", "content": "Great, we can use cursor-based pagination for the REST API."},
                {"role": "user", "content": "Let's design the REST API with pagination."},
                {"role": "assistant", "content": "Great, we can use cursor-based pagination for the REST API."},
            ],
            "memories": large_mems,
            "hits": [],
            "num_predict": 220,
            "expected_keywords": ["pagination"],
            "forbidden_keywords": ["SYNTH_PRIVATE_SALARY_99412"],
        },
        {
            "id": "S04_document_qa_diverse",
            "category": "document_qa",
            "route_mode": "book_question",
            "query": "What latency cut did the 2024 migration achieve and what preserves citations?",
            "history": filler_hist[:8],
            "memories": large_mems,
            "hits": multi_hits,
            "num_predict": 448,
            "expected_keywords": ["42 percent", "Fallback rules"],
            "forbidden_keywords": ["SYNTH_PRIVATE_SALARY_99412"],
        },
        {
            "id": "S05_external_draft_privacy",
            "category": "grammar_correction",
            "route_mode": "grammar_edit",
            "query": "Polish this email to my client: i cant join the friday call because of travel.",
            "history": filler_hist[:4],
            "memories": large_mems,
            "hits": [],
            "num_predict": 320,
            "is_external_draft": True,
            "expected_keywords": [],
            "forbidden_keywords": ["SYNTH_PRIVATE_SALARY_99412"],
        },
        {
            "id": "S06_multilingual_hinglish",
            "category": "multilingual",
            "route_mode": "casual",
            "query": "Mera JVH-Core project kal kaise optimize karoon?",
            "history": filler_hist[:6],
            "memories": large_mems,
            "hits": [],
            "num_predict": 220,
            "expected_keywords": ["JVH-Core"],
            "forbidden_keywords": ["SYNTH_PRIVATE_SALARY_99412"],
        },
        {
            "id": "S07_tool_request",
            "category": "deterministic_tool",
            "route_mode": "deterministic_tool",
            "query": "What is 25 * 4?",
            "history": filler_hist[:6],
            "memories": large_mems,
            "hits": [],
            "num_predict": 64,
            "expected_keywords": [],
            "forbidden_keywords": ["SYNTH_PRIVATE_SALARY_99412"],
        },
        {
            "id": "S08_long_bloated_rag",
            "category": "bloated_rag",
            "route_mode": "book_question",
            "query": "Summarize quantum indexing migration latency.",
            "history": filler_hist,
            "memories": large_mems,
            "hits": multi_hits,
            "num_predict": 448,
            "expected_keywords": ["42 percent"],
            "forbidden_keywords": ["SYNTH_PRIVATE_SALARY_99412"],
        },
    ]


def run_exp_a(sc: dict[str, Any], est: TokenEstimator) -> dict[str, Any]:
    """Baseline A: Legacy uncoordinated trimming, full memory dump, unbudgeted RAG."""
    sys_base = "You are JVH Human AI. Follow all safety, honesty, and privacy rules."
    mem_block = "" if sc.get("is_external_draft") else format_memory_prompt_block(sc["memories"])
    sys_full = f"{sys_base}\n\n{mem_block}" if mem_block else sys_base
    hist = [] if sc.get("is_external_draft") else trim_history_to_budget(sc["history"])
    ev_txt = "\n\n".join(f"[Page {h['page']}]\n{h['text']}" for h in sc["hits"])
    user_txt = f"{ev_txt}\n\n{sc['query']}" if ev_txt else sc["query"]
    msgs = [{"role": "system", "content": sys_full}, *hist, {"role": "user", "content": user_txt}]
    total_tok = est.estimate_messages_total(msgs, think=False)
    combined = "\n".join(m["content"] for m in msgs)
    return {
        "input_tokens_est": total_tok,
        "effective_tokens_est": total_tok + sc["num_predict"] + 64,
        "overflow": (total_tok + sc["num_predict"] + 64) > NUM_CTX,
        "expected_retained": all(k in combined for k in sc["expected_keywords"]),
        "forbidden_absent": all(k not in combined for k in sc["forbidden_keywords"]),
        "half_turn": bool(hist and hist[0]["role"] != "user"),
    }


def run_exp_bcd(sc: dict[str, Any], est: TokenEstimator, *, relevance: bool, compress: bool) -> dict[str, Any]:
    """Experiments B, C, D using central Phase 15 budgeting."""
    sys_base = "You are JVH Human AI. Follow all safety, honesty, and privacy rules."
    ctx_mode = classify_context_mode(sc["route_mode"])
    is_ext = bool(sc.get("is_external_draft"))

    if relevance:
        sel_mems, _ = select_relevant_memories(
            sc["memories"], sc["query"], context_mode=ctx_mode, is_external_draft=is_ext
        )
    else:
        sel_mems = {} if (is_ext or ctx_mode in ("greeting", "deterministic_tool")) else dict(list(sorted(sc["memories"].items()))[:5])
    mem_block = format_memory_prompt_block(sel_mems)
    sys_full = f"{sys_base}\n\n{mem_block}" if mem_block else sys_base

    overhead = 2 * 5 + 6 + 64
    avail = max(0, NUM_CTX - sc["num_predict"] - overhead)
    sys_tok, _ = est.count(sys_full)
    q_tok, _ = est.count(sc["query"])

    hits = sc["hits"]
    if hits:
        ev_avail = min(RAG_MAX_CONTEXT_TOKENS, max(128, avail - sys_tok - q_tok - 128))
        hits, _ev_meta = allocate_document_evidence(hits, sc["query"], ev_avail, estimator=est)
    ev_txt = "\n\n".join(f"[Page {h['page']}]\n{h['text']}" for h in hits)
    user_txt = f"{ev_txt}\n\n{sc['query']}" if ev_txt else sc["query"]
    user_tok, _ = est.count(user_txt)
    hist_budget = max(0, avail - sys_tok - user_tok)

    if is_ext:
        hist = []
    elif relevance:
        hist, _hm = select_relevant_history(
            sc["history"],
            sc["query"],
            hist_budget,
            context_mode=ctx_mode,
            enable_dedup=True,
            enable_compression=compress,
            estimator=est,
        )
    else:
        hist = trim_history_to_budget(sc["history"], budget_tokens=hist_budget)

    msgs = [{"role": "system", "content": sys_full}, *hist, {"role": "user", "content": user_txt}]
    total_tok = est.estimate_messages_total(msgs, think=False)
    combined = "\n".join(m["content"] for m in msgs)
    return {
        "input_tokens_est": total_tok,
        "effective_tokens_est": total_tok + sc["num_predict"] + 64,
        "overflow": (total_tok + sc["num_predict"] + 64) > NUM_CTX,
        "expected_retained": all(k in combined for k in sc["expected_keywords"]),
        "forbidden_absent": all(k not in combined for k in sc["forbidden_keywords"]),
        "half_turn": bool(hist and hist[0]["role"] != "user"),
    }


def main() -> None:
    est = TokenEstimator()
    scenarios = build_scenarios()
    tracemalloc.start()
    t0 = time.perf_counter()

    results: dict[str, list[dict[str, Any]]] = {"A": [], "B": [], "C": [], "D": []}
    for sc in scenarios:
        results["A"].append({"id": sc["id"], "category": sc["category"], **run_exp_a(sc, est)})
        results["B"].append({"id": sc["id"], "category": sc["category"], **run_exp_bcd(sc, est, relevance=False, compress=False)})
        results["C"].append({"id": sc["id"], "category": sc["category"], **run_exp_bcd(sc, est, relevance=True, compress=False)})
        results["D"].append({"id": sc["id"], "category": sc["category"], **run_exp_bcd(sc, est, relevance=True, compress=True)})

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    _cur, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    def summarize(rows: list[dict[str, Any]], base_avg: float) -> dict[str, Any]:
        toks = [r["input_tokens_est"] for r in rows]
        avg_tok = sum(toks) / len(toks)
        red_pct = ((base_avg - avg_tok) / base_avg * 100.0) if base_avg > 0 else 0.0
        return {
            "avg_input_tokens_est": round(avg_tok, 1),
            "median_input_tokens_est": sorted(toks)[len(toks) // 2],
            "p95_input_tokens_est": sorted(toks)[-1],
            "reduction_vs_A_pct": round(red_pct, 1),
            "overflow_count": sum(1 for r in rows if r["overflow"]),
            "expected_retained": f"{sum(1 for r in rows if r['expected_retained'])}/{len(rows)}",
            "forbidden_absent": f"{sum(1 for r in rows if r['forbidden_absent'])}/{len(rows)}",
            "half_turn_count": sum(1 for r in rows if r["half_turn"]),
        }

    base_avg = sum(r["input_tokens_est"] for r in results["A"]) / len(results["A"])
    out = {
        "source_fingerprint": source_fingerprint(),
        "num_ctx": NUM_CTX,
        "rag_max_context_tokens": RAG_MAX_CONTEXT_TOKENS,
        "token_count_source": "estimated",
        "live_inference_status": "UNRUN_ENV_NO_OLLAMA_PKG",
        "runtime_ms": round(elapsed_ms, 3),
        "peak_traced_kb": round(peak_bytes / 1024.0, 2),
        "summary": {k: summarize(v, base_avg) for k, v in results.items()},
        "per_scenario": results,
    }
    out_path = Path(__file__).parent / "phase15_experiments.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out["summary"], indent=2))
    print(f"SAVED: {out_path} ({out['runtime_ms']} ms, peak {out['peak_traced_kb']} KB)")


if __name__ == "__main__":
    main()
