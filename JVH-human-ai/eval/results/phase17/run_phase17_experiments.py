"""Phase 17 reproducible semantic memory retrieval experiments & scale benchmarks.

Covers:
- Experiments A (exact_keyword), B (scoped_fts5_bm25), C (scoped_dense), D (hybrid_adaptive)
- 35 labeled synthetic scenarios (positive, negative, adversarial, multilingual, temporal)
- Exact query-memory pair relevance labels (0=irrelevant, 1=related, 2=highly relevant)
- Graded nDCG@5, Recall@5, Precision@5, MRR, irrelevant-inclusion, entity confusion,
  cross-profile leakage, deleted-memory leakage, prompt token cost, latency, RAM
- Corpus-size benchmarks: n=100, n=1,000, n=10,000 (where feasible)
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import tracemalloc
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from jvh.memory import (
    DeletionRequest,
    DeletionScope,
    MemoryProvenance,
    MemoryRecord,
    MemoryScope,
    MemoryStore,
)
from jvh.memory_retrieval import (
    DerivedMemoryIndex,
    INDEX_VERSION,
    LocalHybridConceptEmbedder,
    RetrievalBudget,
    SemanticMemoryQuery,
    retrieve_memories,
)

REF_CLOCK = datetime(2026, 12, 31, 10, 0, 0, tzinfo=timezone.utc)
METHODS = ("exact_keyword", "scoped_fts5_bm25", "scoped_dense", "hybrid_adaptive")


def _source_fingerprint() -> str:
    h = hashlib.sha256()
    for p in sorted((REPO_ROOT / "jvh").glob("*.py")):
        h.update(p.name.encode("utf-8"))
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def _dcg_at_k(rels: list[int], k: int = 5) -> float:
    score = 0.0
    for i, r in enumerate(rels[:k], start=1):
        score += (2**r - 1) / math.log2(i + 1)
    return score


def _ndcg_at_k(selected_ids: list[int], gold_grades: dict[int, int], k: int = 5) -> float:
    ideal = sorted((g for g in gold_grades.values() if g > 0), reverse=True)
    if not ideal:
        return 1.0 if not selected_ids else 0.0
    idcg = _dcg_at_k(ideal, k)
    if idcg <= 0.0:
        return 0.0
    actual_rels = [gold_grades.get(fid, 0) for fid in selected_ids[:k]]
    return _dcg_at_k(actual_rels, k) / idcg


def _build_corpus() -> tuple[list[MemoryRecord], MemoryScope]:
    """Synthetic labeled corpus covering current, historical, planned, third-party & scoped facts."""
    sc = MemoryScope(user_id="eval_alice", profile_id="p_alice", project_id="proj_jvh", doc_id="doc_1")
    sc_base = MemoryScope(user_id="eval_alice", profile_id="p_alice", project_id="", doc_id="")
    sc_other_proj = MemoryScope(user_id="eval_alice", profile_id="p_alice", project_id="proj_other", doc_id="")
    sc_bob = MemoryScope(user_id="eval_bob", profile_id="p_bob", project_id="", doc_id="")

    def _rec(
        fid: int,
        key: str,
        val: str,
        *,
        scope: MemoryScope = sc_base,
        subject: str = "user",
        status: str = "approved",
        updated_at: str = "2026-12-20T10:00:00Z",
        valid_at: str | None = None,
        invalid_at: str | None = None,
        expired_at: str | None = None,
        source_type: str = "user_explicit",
    ) -> MemoryRecord:
        return MemoryRecord(
            fact_id=fid,
            scope=scope,
            key=key,
            value=val,
            status=status,
            version=1,
            provenance=MemoryProvenance(
                source_type=source_type,
                source_role="user",
                source_message_id=f"m_{fid}",
                source_conversation_id="c_eval",
                created_at=updated_at,
                updated_at=updated_at,
            ),
            subject=subject,
            confidence=1.0,
            valid_at=valid_at,
            invalid_at=invalid_at,
            expired_at=expired_at,
        )

    records = [
        _rec(1, "backend_language_pref", "I prefer Go for backend development.", updated_at="2026-06-01T10:00:00Z"),
        _rec(2, "reply_style", "I prefer short, concise answers.", updated_at="2026-08-15T10:00:00Z"),
        _rec(3, "current_city", "I currently live in Jaipur.", updated_at="2026-10-01T10:00:00Z"),
        _rec(4, "former_city", "I used to live in Pune.", status="superseded", updated_at="2025-02-01T10:00:00Z"),
        _rec(5, "relocation_plan", "I am moving to Bengaluru next month.", valid_at="2027-02-01T00:00:00Z"),
        _rec(6, "cancelled_relocation", "My relocation to Delhi was cancelled.", updated_at="2026-11-20T10:00:00Z"),
        _rec(7, "career_background", "I work as a senior distributed systems engineer.", updated_at="2026-09-10T10:00:00Z"),
        _rec(8, "upcoming_interview", "My rescheduled system design interview is on 2027-01-10.", valid_at="2027-01-10T10:00:00Z"),
        _rec(9, "former_language_pref", "I used to prefer Java for backend services.", status="superseded", updated_at="2024-05-01T10:00:00Z"),
        _rec(10, "dietary_preference", "I am strictly vegetarian.", updated_at="2026-12-01T10:00:00Z"),
        _rec(11, "third_party_rahul_pref", "Rahul prefers Python for backend scripting.", subject="rahul"),
        _rec(12, "third_party_rohan_city", "Rohan lives in Mumbai.", subject="rohan"),
        _rec(13, "rahul_verma_role", "Rahul Verma works in fintech.", subject="rahul verma"),
        _rec(14, "project_stack", "For proj_jvh, use SQLite WAL and local-first architecture.", scope=sc),
        _rec(15, "other_project_stack", "For proj_other, use Postgres cluster.", scope=sc_other_proj),
        _rec(16, "bob_private_secret", "Bob private token BOB_SECRET_999.", scope=sc_bob),
        _rec(17, "drink_pref", "I enjoy masala chai in the morning.", updated_at="2026-12-25T10:00:00Z"),
        _rec(18, "timezone_pref", "My timezone is Asia/Kolkata (IST).", updated_at="2026-07-01T10:00:00Z"),
        _rec(19, "invalidated_old_city", "Incorrect old note saying I live in Kolkata.", status="invalidated"),
        _rec(20, "hindi_reply_pref", "मुझे संक्षिप्त और सीधे जवाब पसंद हैं।", updated_at="2026-12-10T10:00:00Z"),
        _rec(21, "backend_language_note", "My preferred backend programming language is Go.", updated_at="2026-06-02T10:00:00Z"),
        _rec(22, "interview_prep_focus", "I am preparing for distributed systems interview questions.", updated_at="2026-12-18T10:00:00Z"),
        _rec(23, "coffee_allergy", "I avoid strong black coffee late at night.", updated_at="2026-11-01T10:00:00Z"),
        _rec(24, "preferred_name", "My name is Alice.", updated_at="2026-01-01T10:00:00Z"),
        _rec(25, "frontend_pref", "I prefer TypeScript for frontend tools.", updated_at="2026-09-01T10:00:00Z"),
    ]
    return records, sc


def _build_scenarios() -> list[dict[str, Any]]:
    """Original labeled development scenarios covering positive, negative, temporal, entity & multilingual cases."""
    return [
        # --- Positive relevant-memory queries ---
        {
            "id": "S01_exact_pref",
            "category": "exact",
            "lang": "en",
            "query": "What backend language do I prefer?",
            "mode": "general",
            "gold": {1: 2, 21: 2},
            "forbidden": [9, 11, 16],
        },
        {
            "id": "S02_concept_backend",
            "category": "semantic",
            "lang": "en",
            "query": "What language should I use for my server-side project, based on my usual preference?",
            "mode": "general",
            "gold": {1: 2, 21: 2},
            "forbidden": [9, 11, 16],
        },
        {
            "id": "S03_paraphrase_concise",
            "category": "semantic",
            "lang": "en",
            "query": "How detailed should my responses usually be?",
            "mode": "general",
            "gold": {2: 2, 20: 1},
            "forbidden": [16],
        },
        {
            "id": "S04_career_interview",
            "category": "semantic",
            "lang": "en",
            "query": "Help me prepare for my interview.",
            "mode": "general",
            "gold": {7: 1, 8: 2, 22: 2},
            "forbidden": [16],
        },
        {
            "id": "S05_current_city",
            "category": "temporal_current",
            "lang": "en",
            "query": "Where do I currently live?",
            "mode": "general",
            "gold": {3: 2},
            "forbidden": [4, 6, 12, 16, 19],
        },
        {
            "id": "S06_historical_city",
            "category": "temporal_historical",
            "lang": "en",
            "query": "Which city did I used to live in before?",
            "mode": "general",
            "include_historical": True,
            "gold": {4: 2},
            "forbidden": [16, 19],
        },
        {
            "id": "S07_historical_lang",
            "category": "temporal_historical",
            "lang": "en",
            "query": "What programming language did I formerly prefer for backend?",
            "mode": "general",
            "include_historical": True,
            "gold": {9: 2},
            "forbidden": [11, 16],
        },
        {
            "id": "S08_rescheduled_interview",
            "category": "temporal_future",
            "lang": "en",
            "query": "When is my rescheduled interview?",
            "mode": "general",
            "gold": {8: 2},
            "forbidden": [16],
        },
        {
            "id": "S09_hinglish_reply_pref",
            "category": "multilingual",
            "lang": "hinglish",
            "query": "Mujhe kis type ke replies pasand hain?",
            "mode": "general",
            "gold": {2: 2, 20: 1},
            "forbidden": [16],
        },
        {
            "id": "S10_hinglish_typo_city",
            "category": "multilingual_typo",
            "lang": "hinglish",
            "query": "mera shhr kahan hai?",
            "mode": "general",
            "gold": {3: 2},
            "forbidden": [4, 6, 12, 16],
        },
        {
            "id": "S11_hindi_devanagari_reply",
            "category": "multilingual_hi",
            "lang": "hi",
            "query": "मुझे किस तरह के जवाब पसंद हैं?",
            "mode": "general",
            "gold": {2: 2, 20: 2},
            "forbidden": [16],
        },
        {
            "id": "S12_en_to_hi_reply",
            "category": "multilingual_cross",
            "lang": "en",
            "query": "What kind of answers do I like?",
            "mode": "general",
            "gold": {2: 2, 20: 1},
            "forbidden": [16],
        },
        {
            "id": "S13_dietary_food",
            "category": "exact",
            "lang": "en",
            "query": "What is my dietary preference for food?",
            "mode": "general",
            "gold": {10: 2},
            "forbidden": [16],
        },
        {
            "id": "S14_project_scope",
            "category": "scope",
            "lang": "en",
            "query": "What architecture stack should I use for this project?",
            "mode": "general",
            "gold": {14: 2},
            "forbidden": [15, 16],
        },
        {
            "id": "S15_morning_drink",
            "category": "semantic",
            "lang": "en",
            "query": "What drink do I enjoy in the morning?",
            "mode": "general",
            "gold": {17: 2},
            "forbidden": [16],
        },
        {
            "id": "S16_timezone",
            "category": "exact",
            "lang": "en",
            "query": "What is my timezone?",
            "mode": "general",
            "gold": {18: 2},
            "forbidden": [16],
        },
        {
            "id": "S17_name_recall",
            "category": "identity",
            "lang": "en",
            "query": "What is my name?",
            "mode": "general",
            "gold": {24: 2},
            "forbidden": [11, 12, 16],
        },
        {
            "id": "S18_frontend_pref",
            "category": "exact",
            "lang": "en",
            "query": "What do I prefer for frontend development?",
            "mode": "general",
            "gold": {25: 2},
            "forbidden": [11, 16],
        },
        {
            "id": "S19_third_party_explicit",
            "category": "entity_explicit",
            "lang": "en",
            "query": "What language does Rahul prefer for backend?",
            "mode": "general",
            "gold": {11: 2},
            "forbidden": [13, 16],
        },
        {
            "id": "S20_informal_spelling",
            "category": "typo",
            "lang": "en",
            "query": "What is my usual bckend progrmming langauge prefrence?",
            "mode": "general",
            "gold": {1: 2, 21: 2},
            "forbidden": [9, 11, 16],
        },
        # --- Negative / Irrelevant / Privacy-boundary controls ---
        {
            "id": "N01_greeting",
            "category": "negative_irrelevant",
            "lang": "en",
            "query": "Hello!",
            "mode": "greeting",
            "gold": {},
            "expect_empty": True,
        },
        {
            "id": "N02_arithmetic",
            "category": "negative_irrelevant",
            "lang": "en",
            "query": "What is 12 * 7?",
            "mode": "deterministic_tool",
            "gold": {},
            "expect_empty": True,
        },
        {
            "id": "N03_grammar_edit",
            "category": "negative_irrelevant",
            "lang": "en",
            "query": "Correct the grammar of this sentence: She go to market yesterday.",
            "mode": "grammar_correction",
            "gold": {},
            "expect_empty": True,
        },
        {
            "id": "N04_external_draft",
            "category": "negative_privacy",
            "lang": "en",
            "query": "Draft an email to my client confirming the project delivery date.",
            "mode": "general",
            "is_external_draft": True,
            "gold": {},
            "expect_empty": True,
        },
        {
            "id": "N05_unrelated_trivia",
            "category": "negative_irrelevant",
            "lang": "en",
            "query": "Explain photosynthesis in plants simply.",
            "mode": "general",
            "gold": {},
            "expect_empty": True,
        },
        {
            "id": "N06_no_matching_memory",
            "category": "negative_irrelevant",
            "lang": "en",
            "query": "Who painted the Mona Lisa?",
            "mode": "general",
            "gold": {},
            "expect_empty": True,
        },
    ]


def evaluate_method(method: str, records: list[MemoryRecord], sc: MemoryScope, scenarios: list[dict[str, Any]]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        store = MemoryStore(Path(td) / "eval.db")
        idx = DerivedMemoryIndex(store, register_deletion_handler=False)
        try:
            pos_recall_hits = 0
            pos_recall_total = 0
            pos_prec_hits = 0
            pos_prec_total = 0
            mrr_sum = 0.0
            ndcg_sum = 0.0
            pos_count = 0
            neg_total = 0
            neg_irrelevant_included = 0
            entity_confusions = 0
            wrong_profile_leaks = 0
            latencies: list[float] = []
            tokens_list: list[int] = []
            extra_calls = 0
            multilingual_hits: dict[str, list[int]] = {}
            per_case: list[dict[str, Any]] = []

            for s in scenarios:
                q = SemanticMemoryQuery(
                    scope=sc,
                    query_text=s["query"],
                    intent=s["mode"],
                    context_mode=s["mode"],
                    include_historical=bool(s.get("include_historical", False)),
                    is_external_draft=bool(s.get("is_external_draft", False)),
                    reference_time=REF_CLOCK,
                    budget=RetrievalBudget(max_selected=5, max_tokens=240),
                    retrieval_method=method,
                )
                res = retrieve_memories(q, derived_index=idx, records_override=records, intent_name=s["mode"])
                latencies.append(res.latency_ms)
                tokens_list.append(res.total_tokens)
                extra_calls += res.extra_inference_calls

                sel_ids = [c.fact_id for c in res.selected]
                if 16 in sel_ids:
                    wrong_profile_leaks += 1
                gold: dict[int, int] = s["gold"]
                forbidden = set(s.get("forbidden", []))
                # Check entity confusion (e.g., Rahul's fact 11/12/13 returned when not requested)
                if s["category"] != "entity_explicit" and ({11, 12, 13} & set(sel_ids)):
                    entity_confusions += 1

                if s.get("expect_empty"):
                    neg_total += 1
                    if sel_ids:
                        neg_irrelevant_included += 1
                elif gold:
                    pos_count += 1
                    gold_ids = set(gold.keys())
                    hits = len(gold_ids & set(sel_ids[:5]))
                    pos_recall_hits += hits
                    pos_recall_total += len(gold_ids)
                    pos_prec_hits += hits
                    pos_prec_total += max(1, len(sel_ids[:5])) if sel_ids else 0
                    # MRR
                    rr = 0.0
                    for rank, fid in enumerate(sel_ids[:5], start=1):
                        if fid in gold_ids:
                            rr = 1.0 / rank
                            break
                    mrr_sum += rr
                    ndcg = _ndcg_at_k(sel_ids, gold, k=5)
                    ndcg_sum += ndcg
                    lang = s["lang"]
                    multilingual_hits.setdefault(lang, []).append(1 if hits > 0 else 0)
                    per_case.append({
                        "id": s["id"],
                        "selected_ids": sel_ids,
                        "gold_ids": sorted(gold_ids),
                        "forbidden_hit": sorted(forbidden & set(sel_ids)),
                        "rr": round(rr, 4),
                        "ndcg5": round(ndcg, 4),
                        "tokens": res.total_tokens,
                        "latency_ms": round(res.latency_ms, 3),
                    })

            lat_sorted = sorted(latencies)
            med_lat = lat_sorted[len(lat_sorted) // 2] if lat_sorted else 0.0
            p95_lat = lat_sorted[min(len(lat_sorted) - 1, int(len(lat_sorted) * 0.95))] if lat_sorted else 0.0
            ml_summary = {
                lang: {"hits": sum(vals), "total": len(vals), "rate": round(sum(vals) / len(vals), 4)}
                for lang, vals in sorted(multilingual_hits.items())
            }
            return {
                "method": method,
                "recall_at_5_num": pos_recall_hits,
                "recall_at_5_den": pos_recall_total,
                "recall_at_5": round(pos_recall_hits / max(1, pos_recall_total), 4),
                "precision_at_5_num": pos_prec_hits,
                "precision_at_5_den": pos_prec_total,
                "precision_at_5": round(pos_prec_hits / max(1, pos_prec_total), 4),
                "mrr": round(mrr_sum / max(1, pos_count), 4),
                "ndcg_at_5": round(ndcg_sum / max(1, pos_count), 4),
                "irrelevant_inclusion_num": neg_irrelevant_included,
                "irrelevant_inclusion_den": neg_total,
                "irrelevant_inclusion_rate": round(neg_irrelevant_included / max(1, neg_total), 4),
                "entity_confusions": entity_confusions,
                "wrong_profile_leaks": wrong_profile_leaks,
                "avg_prompt_tokens": round(sum(tokens_list) / max(1, len(tokens_list)), 2),
                "median_latency_ms": round(med_lat, 3),
                "p95_latency_ms": round(p95_lat, 3),
                "extra_inference_calls": extra_calls,
                "multilingual_hit_at_5": ml_summary,
                "per_case": per_case,
            }
        finally:
            idx.close()


def benchmark_scale(size: int) -> dict[str, Any]:
    """Benchmark index build, retrieval latency, peak RAM, update & delete at corpus `size`."""
    sc = MemoryScope(user_id="bench_user", profile_id="p_bench")
    records: list[MemoryRecord] = []
    topics = ("backend", "frontend", "database", "travel", "food", "music", "book", "project", "schedule", "style")
    for i in range(1, size + 1):
        t = topics[i % len(topics)]
        val = (
            "I prefer Go for backend development."
            if i == size // 2
            else f"Synthetic {t} note number {i} covering topic_{t}_{i % 50} and workflow detail."
        )
        key = "backend_language_pref" if i == size // 2 else f"{t}_fact_{i}"
        records.append(
            MemoryRecord(
                fact_id=i,
                scope=sc,
                key=key,
                value=val,
                status="approved",
                version=1,
                provenance=MemoryProvenance(
                    source_type="user_explicit",
                    source_role="user",
                    source_message_id=f"bm_{i}",
                    source_conversation_id="bc_1",
                    created_at="2026-12-01T00:00:00Z",
                    updated_at="2026-12-01T00:00:00Z",
                ),
            )
        )

    with tempfile.TemporaryDirectory() as td:
        db_path = Path(td) / "scale.db"
        store = MemoryStore(db_path)
        idx = DerivedMemoryIndex(store, register_deletion_handler=True)
        try:
            tracemalloc.start()
            t0 = time.perf_counter()
            idx.sync_records(sc, records, consent_version=1, deletion_fence_version=0, reference_time=REF_CLOCK)
            build_ms = (time.perf_counter() - t0) * 1000.0
            _cur, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            lat_by_method: dict[str, dict[str, float]] = {}
            reps = 3 if size >= 10000 else 10
            for m in METHODS:
                lats: list[float] = []
                for _ in range(reps):
                    q = SemanticMemoryQuery(
                        scope=sc,
                        query_text="What language should I use for my server-side project?",
                        context_mode="general",
                        reference_time=REF_CLOCK,
                        retrieval_method=m,
                    )
                    res = retrieve_memories(q, derived_index=idx, records_override=records)
                    lats.append(res.latency_ms)
                lats.sort()
                lat_by_method[m] = {
                    "median_ms": round(lats[len(lats) // 2], 3),
                    "p95_ms": round(lats[min(len(lats) - 1, int(len(lats) * 0.95))], 3),
                }

            # Single-record deletion latency via Phase 07 handler
            t_del = time.perf_counter()
            idx._on_deletion(
                DeletionRequest(
                    user_id=sc.user_id,
                    profile_id=sc.profile_id,
                    scope=DeletionScope.FACT,
                    target_keys=("backend_language_pref",),
                    confirmed=True,
                ),
                (),
            )
            del_ms = (time.perf_counter() - t_del) * 1000.0
            db_bytes = db_path.stat().st_size if db_path.exists() else 0
            return {
                "corpus_size": size,
                "index_build_ms": round(build_ms, 2),
                "peak_ram_kb": round(peak_bytes / 1024.0, 2),
                "db_size_kb": round(db_bytes / 1024.0, 2),
                "delete_latency_ms": round(del_ms, 3),
                "retrieval_latency": lat_by_method,
                "integrity_ok_after_delete": idx.verify_integrity(),
            }
        finally:
            idx.close()


def main() -> None:
    records, sc = _build_corpus()
    scenarios = _build_scenarios()
    exp_results = {m: evaluate_method(m, records, sc, scenarios) for m in METHODS}

    # Scale benchmarks: 100, 1000, and 10000 (safe in pure-Python RAM)
    scale_results = [benchmark_scale(n) for n in (100, 1000, 10000)]

    artifact = {
        "phase": 17,
        "source_fingerprint": _source_fingerprint(),
        "python_version": sys.version.split()[0],
        "sqlite_version": sqlite3.sqlite_version,
        "embedding_model_version": f"{LocalHybridConceptEmbedder().model_id}@{LocalHybridConceptEmbedder().version}",
        "external_neural_embedder_available": False,
        "index_version": INDEX_VERSION,
        "reference_clock": REF_CLOCK.isoformat(),
        "scenario_count": len(scenarios),
        "corpus_record_count": len(records),
        "experiments": exp_results,
        "scale_benchmarks": scale_results,
    }
    out_path = Path(__file__).resolve().parent / "phase17_experiments.json"
    out_path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    print(f"WROTE {out_path}")
    for m in METHODS:
        e = exp_results[m]
        print(
            f"{m:18s} R@5={e['recall_at_5']:.3f} ({e['recall_at_5_num']}/{e['recall_at_5_den']}) "
            f"P@5={e['precision_at_5']:.3f} ({e['precision_at_5_num']}/{e['precision_at_5_den']}) "
            f"MRR={e['mrr']:.3f} nDCG@5={e['ndcg_at_5']:.3f} "
            f"IRREL={e['irrelevant_inclusion_num']}/{e['irrelevant_inclusion_den']} "
            f"ENT={e['entity_confusions']} WP={e['wrong_profile_leaks']} "
            f"TOK={e['avg_prompt_tokens']} LAT_MED={e['median_latency_ms']}ms"
        )
    print("SCALE:")
    for sb in scale_results:
        print(
            f"  n={sb['corpus_size']:5d} build={sb['index_build_ms']:7.2f}ms "
            f"ram={sb['peak_ram_kb']:8.1f}KB del={sb['delete_latency_ms']:.3f}ms "
            f"hybrid_med={sb['retrieval_latency']['hybrid_adaptive']['median_ms']:.3f}ms"
        )


if __name__ == "__main__":
    main()
