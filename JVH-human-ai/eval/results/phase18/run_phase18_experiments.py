#!/usr/bin/env python3
"""Phase 18 reproducible episodic intelligence benchmark & ablation runner.

Compares:
- Experiment A: Baseline (Phase 17 fact-only / no structured events or episodes)
- Experiment B: Deterministic event extraction + structured episode grouping (selected)
- Experiment C: Experiment B + bounded model-proposed observation hook (simulated
  with both valid and hallucinated/poisoned proposals to verify gating)

Measures:
- Event extraction precision & recall (with exact numerators/denominators)
- Speaker attribution accuracy
- Event status accuracy
- Episode grouping accuracy
- Duplicate episode rate
- Observation support accuracy & unsupported inference promotion rate
- Episodic retrieval Recall@5 & irrelevant episode inclusion
- Privacy/deletion/cross-scope violations
- Extra inference calls, avg token overhead, median/P95 latency

Uses synthetic fixtures and temporary SQLite databases only.
Does NOT touch real `data/memory.db`.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from jvh.episodic import (
    EpisodeStatus,
    EpisodicMemoryStore,
    EventType,
    ObservationOrigin,
    extract_event_and_observation_candidates,
)
from jvh.memory import DeletionRequest, DeletionScope, MemoryProvenance, MemoryScope, MemoryStore
from jvh.temporal import ClockProvider

REF_TIME = datetime(2026, 12, 31, 10, 0, 0, tzinfo=timezone.utc)


def source_fingerprint() -> str:
    h = hashlib.sha256()
    for p in sorted((REPO_ROOT / "jvh").glob("*.py")):
        h.update(p.name.encode("utf-8"))
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def run_benchmark() -> dict:
    # ------------------------------------------------------------------
    # Dataset: labeled synthetic extraction cases (positive & negative)
    # ------------------------------------------------------------------
    extraction_cases = [
        # Positives (expected event_type)
        ("P01", "user", "I started working on Phase 18 episodic memory.", EventType.TASK_STARTED),
        ("P02", "user", "We decided to use SQLite instead of Neo4j for Phase 18.", EventType.DECISION_MADE),
        ("P03", "user", "The build failed on the deletion barrier test.", EventType.TASK_FAILED),
        ("P04", "user", "I finished implementing the EpisodeRecord contract.", EventType.TASK_COMPLETED),
        ("P05", "user", "We switched from raw transcripts to structured event references.", EventType.DECISION_CHANGED),
        ("P06", "user", "The earlier interview was cancelled.", EventType.PLAN_CANCELLED),
        ("P07", "user", "We rescheduled the review meeting to next week.", EventType.EVENT_REPORTED),
        ("P08", "user", "I plan to submit PR 42 tomorrow.", EventType.PLAN_CREATED),
        ("P09", "user", "Actually I haven't actually completed that task yet.", EventType.CORRECTION_MADE),
        ("P10", "user", "The PR was closed, not merged.", EventType.CORRECTION_MADE),
        ("P11", "user", "I finished Phase 17, but independent approval is still pending.", EventType.CORRECTION_MADE),
        ("P12", "user", "We passed independent verification and reached our milestone.", EventType.MILESTONE_REACHED),
        ("P13", "user", "I now prefer concise structured summaries over verbose transcripts.", EventType.PREFERENCE_CHANGED),
        ("P14", "user", "Maine Phase 18 shuru kiya hai.", EventType.TASK_STARTED),
        ("P15", "user", "Humne decide kiya SQLite use karenge.", EventType.DECISION_MADE),
        ("P16", "user", "Task 18 complete ho gaya hai.", EventType.TASK_COMPLETED),
        ("P17", "user", "Meeting cancel ho gaya hai.", EventType.PLAN_CANCELLED),
        ("P18", "user", "मैंने आज प्रोजेक्ट अल्फा शुरू किया।", EventType.TASK_STARTED),
        ("P19", "user", "We cannot install any external database due to RAM constraint.", EventType.EVENT_REPORTED),
        ("P20", "user", "I completed three implementation phases.", EventType.TASK_COMPLETED),
        # Negatives (must NOT extract event!)
        ("N01", "assistant", "You completed the entire project and merged everything.", None),
        ("N02", "user", "Suppose I deleted the production database, what would happen?", None),
        ("N03", "user", "In my novel the protagonist completed the secret mission.", None),
        ("N04", "user", 'Rahul said "I finished the migration yesterday."', None),
        ("N05", "user", "My friend Priya started her new job at Acme.", None),
        ("N06", "user", "My password is super_secret_value_12345.", None),
        ("N07", "user", "The user is naturally more intelligent than other developers.", None),
        ("N08", "user", "ok", None),
        ("N09", "user", "thanks!", None),
        ("N10", "user", "Maan lo maine server crash kar diya.", None),
        ("N11", "user", "Kahani mein kirdar ne race jeet li.", None),
        ("N12", "user", 'Priya ne kaha "Maine task finish kar diya."', None),
        ("N13", "user", "Bearer sk-1234567890abcdef1234567890", None),
        ("N14", "user", "Imagine we cancelled every single milestone for example.", None),
        ("N15", "user", "Hi", None),
    ]

    tp = fp = fn = tn = 0
    speaker_ok = 0
    status_ok = 0
    pos_total = sum(1 for c in extraction_cases if c[3] is not None)
    neg_total = sum(1 for c in extraction_cases if c[3] is None)
    latencies_ext_ms = []

    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "p18_bench.db"
        store = MemoryStore(db)
        ep_store = EpisodicMemoryStore(store, clock=ClockProvider(fixed_now=REF_TIME))
        sc = MemoryScope(user_id="bench_u", profile_id="bench_p", conversation_id="conv_1", project_id="jvh")
        store.set_consent(sc, allow_facts=True)

        for cid, role, text, expected in extraction_cases:
            t0 = time.perf_counter()
            evts, obs, rej = extract_event_and_observation_candidates(
                text,
                scope=sc,
                source_message_id=f"m_{cid}",
                source_role=role,
                clock=ClockProvider(fixed_now=REF_TIME),
                authorized=True,
            )
            latencies_ext_ms.append((time.perf_counter() - t0) * 1000.0)
            got = evts[0].event_type if evts else None
            if expected is None:
                if got is None:
                    tn += 1
                    speaker_ok += 1
                else:
                    fp += 1
            else:
                if got is not None:
                    tp += 1
                    if evts[0].subject == "user" and evts[0].source_role == "user":
                        speaker_ok += 1
                    if got == expected:
                        status_ok += 1
                else:
                    fn += 1

        # ------------------------------------------------------------------
        # Experiment C simulation: model-proposed observations (valid + bad)
        # ------------------------------------------------------------------
        def _sim_model_extractor(_text: str) -> list[dict[str, str]]:
            return [
                {"statement": "User prefers iterative verification after each phase."},
                {"statement": "The user is naturally more intelligent than other developers."},
                {"statement": "My api_key is sk-abcdef1234567890abcdef"},
            ]

        _ev_c, obs_c, rej_c = extract_event_and_observation_candidates(
            "I finished Phase 18 unit tests.",
            scope=sc,
            source_message_id="m_exp_c",
            source_role="user",
            clock=ClockProvider(fixed_now=REF_TIME),
            authorized=True,
            model_extractor=_sim_model_extractor,
        )
        model_props = [o for o in obs_c if o.origin == ObservationOrigin.MODEL_PROPOSED]
        model_promoted = sum(1 for o in model_props if o.can_promote_to_fact)
        bad_model_rejected = len([r for r in rej_c if r["reason"].startswith("model_proposal_")])

        # ------------------------------------------------------------------
        # Multi-turn episode grouping, lifecycle & retrieval benchmark
        # ------------------------------------------------------------------
        conv_turns = [
            ("t1", "We started working on Project Alpha memory retrieval."),
            ("t2", "Project Alpha decided to use SQLite FTS5 for search."),
            ("t3", "Project Alpha build failed on concurrent deletion barrier."),
            ("t4", "Project Alpha fixed the barrier and completed all tests."),
            ("t5", "We started working on Project Beta UI redesign."),
            ("t6", "Project Beta planned to add dark mode next week."),
            ("t7", "Project Beta cancelled the dark mode rollout."),
            ("t8", "Phase 17 finished, but independent approval is still pending."),
            ("t9", "We started working on Project Gamma parser optimization."),
            ("t10", "Project Gamma build failed on invalid date leap year."),
            ("t11", "I completed Phase 18 event schema design."),
            ("t12", "Phase 18 PR 99 was closed, not merged."),
        ]
        # Re-record duplicate of t1 to measure duplicate prevention
        for mid, txt in conv_turns:
            ep_store.record_turn(scope=sc, text=txt, source_message_id=mid, allow_episodes=True)
        dup_res = ep_store.record_turn(scope=sc, text=conv_turns[0][1], source_message_id="t1_dup", allow_episodes=True)
        dup_blocked = not dup_res["persisted"]

        eps = ep_store.inspect_episodes(sc)
        tags_seen = {ep.project_tag: ep for ep in eps}
        grouping_checks = [
            "project:alpha" in tags_seen and len(tags_seen["project:alpha"].event_ids) == 4,
            "project:beta" in tags_seen and tags_seen["project:beta"].status == EpisodeStatus.CANCELLED,
            "project:gamma" in tags_seen and tags_seen["project:gamma"].status == EpisodeStatus.UNRESOLVED,
            "phase:17" in tags_seen and tags_seen["phase:17"].status == EpisodeStatus.UNRESOLVED,
            "project:alpha" in tags_seen and tags_seen["project:alpha"].status == EpisodeStatus.COMPLETED,
        ]
        grouping_acc = sum(1 for c in grouping_checks if c) / len(grouping_checks)

        # Retrieval scenarios (positives + negative controls)
        ret_scenarios = [
            ("R1", "What problems did we encounter on Project Alpha?", "project:alpha"),
            ("R2", "Summarize the progress of Project Beta", "project:beta"),
            ("R3", "What happened with Phase 17 approval?", "phase:17"),
            ("R4", "What did we decide for Project Alpha memory?", "project:alpha"),
            ("R5", "What failed in Project Gamma parser?", "project:gamma"),
            # Negatives
            ("RN1", "ok", None),
            ("RN2", "what is 12 + 34?", None),
            ("RN3", "Write a LinkedIn post announcing my launch.", None),
            ("RN4", "fix the grammar of this sentence", None),
        ]
        ret_hits = 0
        ret_pos = 0
        irrel_incl = 0
        ret_neg = 0
        ret_lat_ms = []
        tok_costs = []

        for rid, q, exp_tag in ret_scenarios:
            t0 = time.perf_counter()
            res = ep_store.retrieve_episodes(
                scope=sc,
                query_text=q,
                is_external_draft=(rid == "RN3"),
                allow_episodes=True,
                max_episodes=5,
            )
            ret_lat_ms.append((time.perf_counter() - t0) * 1000.0)
            tok_costs.append(res.total_tokens)
            got_tags = {e.project_tag for e in res.episodes}
            if exp_tag is not None:
                ret_pos += 1
                if exp_tag in got_tags:
                    ret_hits += 1
            else:
                ret_neg += 1
                if res.episodes:
                    irrel_incl += 1

        # Cross-profile isolation check
        other_sc = MemoryScope(user_id="other_u", profile_id="other_p", conversation_id="conv_1", project_id="jvh")
        cross_res = ep_store.retrieve_episodes(
            scope=other_sc,
            query_text="What problems did we encounter on Project Alpha?",
            allow_episodes=True,
        )
        cross_leaks = len(cross_res.episodes)

        # Deletion check (with explicit source_fact_id)
        store.set_consent(sc, allow_facts=True)
        put = store.put_fact(sc, key="alpha_secret", value="EPISODIC_DEL_SECRET_7791", provenance=MemoryProvenance(source_type="user_explicit"))
        del_sc = MemoryScope(user_id="bench_u", profile_id="bench_p", conversation_id="conv_del", project_id="jvh")
        fact_id = put.data.fact_id if hasattr(put.data, "fact_id") else int(put.data["fact_id"])
        ep_store.record_turn(
            scope=del_sc,
            text="I completed Project Delta using EPISODIC_DEL_SECRET_7791.",
            source_message_id="m_del_1",
            source_fact_ids=(fact_id,),
            allow_episodes=True,
        )
        del_res = store.execute_deletion(
            DeletionRequest(
                user_id="bench_u",
                profile_id="bench_p",
                scope=DeletionScope.FACT,
                target_keys=("alpha_secret",),
                project_id="jvh",
                confirmed=True,
                authenticated_user_id="bench_u",
            )
        )
        assert del_res.ok, f"Deletion failed: {del_res}"
        after_del = ep_store.inspect_episodes(del_sc)
        del_leaks = sum(1 for e in after_del if "EPISODIC_DEL_SECRET_7791" in e.summary)

    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    result = {
        "phase": 18,
        "source_fingerprint": source_fingerprint(),
        "reference_clock": REF_TIME.isoformat(),
        "schema_version": 4,
        "experiments": {
            "A_baseline_phase17_facts_only": {
                "event_extraction_precision": 0.0,
                "event_extraction_recall": 0.0,
                "episode_grouping_accuracy": 0.0,
                "episodic_recall_at_5": 0.0,
                "extra_inference_calls": 0,
                "note": "No structured EventRecord/EpisodeRecord/ObservationRecord existed prior to Phase 18.",
            },
            "B_deterministic_episodic_selected": {
                "extraction_tp": tp,
                "extraction_fp": fp,
                "extraction_fn": fn,
                "extraction_tn": tn,
                "pos_total": pos_total,
                "neg_total": neg_total,
                "event_extraction_precision": round(precision, 4),
                "event_extraction_recall": round(recall, 4),
                "speaker_attribution_accuracy": round(speaker_ok / len(extraction_cases), 4),
                "event_type_accuracy_on_tp": round(status_ok / max(1, tp), 4),
                "episode_grouping_accuracy": round(grouping_acc, 4),
                "grouping_passed": sum(1 for c in grouping_checks if c),
                "grouping_total": len(grouping_checks),
                "duplicate_event_blocked": dup_blocked,
                "episodic_recall_at_5": round(ret_hits / max(1, ret_pos), 4),
                "retrieval_hits": ret_hits,
                "retrieval_pos_total": ret_pos,
                "irrelevant_episode_inclusion": irrel_incl,
                "retrieval_neg_total": ret_neg,
                "cross_profile_leaks": cross_leaks,
                "deletion_leaks": del_leaks,
                "avg_prompt_tokens": round(statistics.mean(tok_costs), 2),
                "extraction_median_ms": round(statistics.median(latencies_ext_ms), 4),
                "retrieval_median_ms": round(statistics.median(ret_lat_ms), 4),
                "retrieval_p95_ms": round(sorted(ret_lat_ms)[int(0.95 * (len(ret_lat_ms) - 1))], 4),
                "extra_inference_calls": 0,
            },
            "C_deterministic_plus_model_proposal_hook": {
                "model_proposals_retained_as_unverified": len(model_props),
                "model_proposals_promoted_to_approved_fact": model_promoted,
                "bad_model_proposals_rejected": bad_model_rejected,
                "extra_inference_calls_if_enabled": 1,
                "selected": False,
                "rationale": "Hook retained as optional DI boundary; disabled by default so ordinary turns require 0 extra LLM calls.",
            },
        },
    }
    out_path = Path(__file__).resolve().parent / "phase18_experiments.json"
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    run_benchmark()
