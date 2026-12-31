"""Phase 07.1 Controlled Privacy Experiments Runner.

Honest baseline policy:
- Experiment A (pre-Phase 07 baseline): marked BLOCKED_BASELINE because a frozen
  pre-remediation checkout is not present in the active working tree; no metrics
  are hardcoded or fabricated.
- Experiment B (scoped deletion without derived recovery/fencing): executed live
  against isolated temporary SQLite databases.
- Experiment C (full Phase 07.1 remediation): executed live against isolated
  temporary SQLite databases measuring auth, recovery, restart invalidation,
  collateral deletion, idempotency conflict detection, metrics sanitization,
  cross-doc cleanup, latency, and ordinary turn overhead.
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from jvh.contracts import ConversationRequest
from jvh.memory import (
    DeletionRequest,
    DeletionScope,
    DeletionStatus,
    MemoryScope,
    MemoryStore,
    MemoryVersionConflictError,
)
from jvh.pipeline import ConversationalPipeline


class _FakeResp:
    class message:
        content = "Okay."
    done_reason = "stop"
    prompt_eval_count = 10
    eval_count = 5
    eval_duration = 1_000_000


class _FakeClient:
    def __init__(self) -> None:
        self.captured: list[list[dict[str, str]]] = []

    def chat(self, **kwargs):
        self.captured.append(kwargs["messages"])
        return _FakeResp()


def run_experiment_b_no_fence_no_recovery() -> dict:
    """Variant B: scoped deletion + auth + metrics scrub, without fence version or derived handlers."""
    sentinels = [f"SynthB_{i:02d}" for i in range(10)]
    authorized_ok = 0
    unauth_blocked = 0
    metrics_leaks = 0
    latencies_ms = []

    with tempfile.TemporaryDirectory() as td:
        db_path = pathlib.Path(td) / "exp_b.db"
        store = MemoryStore(db_path=db_path)
        client = _FakeClient()
        pipe = ConversationalPipeline(user_id="u1", profile_id="p1", memory_store=store)
        pipe._client = client
        sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
        store.set_consent(sc, allow_facts=True, allow_checkpoints=True, allow_messages=True)

        for idx, val in enumerate(sentinels):
            store.put_fact(sc, "city", val, op_id=f"b_op_{idx}")
            t0 = time.perf_counter()
            del_res = store.execute_deletion(
                DeletionRequest(
                    user_id="u1",
                    profile_id="p1",
                    scope=DeletionScope.FACT,
                    target_keys=("city",),
                    confirmed=True,
                    authenticated_user_id="u1",
                )
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            if del_res.ok and del_res.status == DeletionStatus.DELETED:
                authorized_ok += 1

            unauth = store.execute_deletion(
                DeletionRequest(
                    user_id="u1",
                    profile_id="p1",
                    scope=DeletionScope.FACT,
                    target_keys=("city",),
                    confirmed=True,
                    authenticated_user_id=None,
                )
            )
            if unauth.status == DeletionStatus.DENIED:
                unauth_blocked += 1

            resp = pipe.handle(ConversationRequest(
                message="Forget my city.",
                user_id="u1", profile_id="p1", conversation_id="c1",
                memory_consent=True, interaction_mode="chat",
            ))
            if val in json.dumps(resp.metrics):
                metrics_leaks += 1

    return {
        "variant": "B_scoped_deletion_without_recovery_or_stale_fence_checks",
        "scenarios": len(sentinels),
        "authorized_deletions_ok": authorized_ok,
        "missing_auth_denied": unauth_blocked,
        "metrics_plaintext_leaks": metrics_leaks,
        "deletion_latency_median_ms": round(sorted(latencies_ms)[len(latencies_ms) // 2], 3),
        "deletion_latency_max_ms": round(max(latencies_ms), 3),
    }


def run_experiment_c_full_remediation() -> dict:
    """Variant C: full Phase 07.1 remediation."""
    sentinels = [f"SynthC_{i:02d}" for i in range(10)]
    authorized_ok = 0
    unauth_blocked = 0
    false_deleted_confirmations = 0
    metrics_leaks = 0
    restart_resurrections = 0
    collateral_deletions = 0
    recovery_ok = 0
    idemp_conflicts_caught = 0
    cross_doc_leaks = 0
    latencies_ms = []

    with tempfile.TemporaryDirectory() as td:
        db_path = pathlib.Path(td) / "exp_c.db"
        store = MemoryStore(db_path=db_path)
        client = _FakeClient()
        pipe = ConversationalPipeline(user_id="u1", profile_id="p1", memory_store=store)
        pipe._client = client
        sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
        sc_doc = MemoryScope(user_id="u1", profile_id="p1", doc_id="doc_x", conversation_id="c2")
        store.set_consent(sc, allow_facts=True, allow_checkpoints=True, allow_messages=True)
        store.put_fact(sc, "occupation", "UnrelatedEngineerKeep")
        store.put_fact(sc, "answer", "no")
        store.save_checkpoint(sc, {"note": "User discussed innovation roadmap"})

        for idx, val in enumerate(sentinels):
            store.put_fact(sc, "city", val, op_id=f"c_op_{idx}")
            store.save_checkpoint(sc_doc, {"last_city": val})
            stale_fv = store.get_deletion_fence(sc, key="city")

            t0 = time.perf_counter()
            del_res = store.execute_deletion(
                DeletionRequest(
                    user_id="u1",
                    profile_id="p1",
                    scope=DeletionScope.FACT,
                    op_id=f"c_del_{idx}",
                    target_keys=("city",),
                    confirmed=True,
                    authenticated_user_id="u1",
                )
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            if del_res.ok and del_res.status == DeletionStatus.DELETED:
                authorized_ok += 1

            # Cross-doc checkpoint cleanup check
            with sqlite3.connect(str(db_path)) as conn:
                cp_dump = json.dumps(conn.execute("SELECT state_json FROM conversation_checkpoints WHERE doc_id='doc_x'").fetchall())
                if val in cp_dump:
                    cross_doc_leaks += 1

            # Conflicting op_id reuse check
            conflict = store.execute_deletion(
                DeletionRequest(
                    user_id="u1",
                    profile_id="p1",
                    scope=DeletionScope.FACT,
                    op_id=f"c_del_{idx}",
                    target_keys=("occupation",),
                    confirmed=True,
                    authenticated_user_id="u1",
                )
            )
            if conflict.status == DeletionStatus.FAILED and conflict.error_class == "IdempotencyConflictError":
                idemp_conflicts_caught += 1

            # Missing auth check
            unauth = store.execute_deletion(
                DeletionRequest(
                    user_id="u1",
                    profile_id="p1",
                    scope=DeletionScope.FACT,
                    target_keys=("occupation",),
                    confirmed=True,
                    authenticated_user_id=None,
                )
            )
            if unauth.status == DeletionStatus.DENIED:
                unauth_blocked += 1

            # Restart-safe prompt invalidation check
            store_r = MemoryStore(db_path=db_path)
            client_r = _FakeClient()
            pipe_r = ConversationalPipeline(user_id="u1", profile_id="p1", memory_store=store_r)
            pipe_r._client = client_r
            resp_r = pipe_r.handle(ConversationRequest(
                message="Where do I live?",
                user_id="u1", profile_id="p1", conversation_id="c1",
                history=[
                    {"role": "user", "content": f"I live in {val}."},
                    {"role": "assistant", "content": f"You live in {val}."},
                ],
                memory_consent=True, interaction_mode="chat",
            ))
            if val in json.dumps(client_r.captured[-1]):
                restart_resurrections += 1
            if val in json.dumps(resp_r.metrics):
                metrics_leaks += 1

            # Stale fence write check
            try:
                store.put_fact(sc, "city", val, expected_fence_version=stale_fv)
                restart_resurrections += 1
            except MemoryVersionConflictError:
                pass

        # Short-value collateral deletion check
        c_res = store.execute_deletion(
            DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                target_keys=("answer",), confirmed=True, authenticated_user_id="u1",
            )
        )
        if c_res.affected_counts.get("conversation_checkpoints", 0) > 0:
            collateral_deletions += 1

        # Missing recovery handler MUST NOT falsely mark DELETED
        store.put_fact(sc, "city", "RecoverySentinel_99")
        store.execute_deletion(
            DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                op_id="c_rec_job", target_keys=("city",),
                confirmed=True, authenticated_user_id="u1",
            ),
            derived_handlers={"vector_idx": lambda _r, _t: (_ for _ in ()).throw(RuntimeError("down"))},
        )
        rec_missing = store.recover_pending_deletions("u1", "p1")
        if rec_missing["recovered"] != 0 or rec_missing["still_pending"] != 1:
            false_deleted_confirmations += 1
        rec_ok = store.recover_pending_deletions("u1", "p1", derived_handlers={"vector_idx": lambda _r, _t: None})
        if rec_ok["recovered"] == 1 and rec_ok["still_pending"] == 0:
            recovery_ok += 1

    # Ordinary turn overhead (50 turns, fake LLM)
    with tempfile.TemporaryDirectory() as td:
        store2 = MemoryStore(db_path=pathlib.Path(td) / "overhead.db")
        client2 = _FakeClient()
        pipe2 = ConversationalPipeline(user_id="u1", profile_id="p1", memory_store=store2)
        pipe2._client = client2
        t0 = time.perf_counter()
        for _ in range(50):
            pipe2.handle(ConversationRequest(
                message="Hello there",
                user_id="u1", profile_id="p1", conversation_id="c1",
                interaction_mode="chat",
            ))
        avg_turn_ms = ((time.perf_counter() - t0) * 1000.0) / 50.0

    return {
        "variant": "C_phase07_1_full_remediation",
        "scenarios": len(sentinels),
        "authorized_deletions_ok": authorized_ok,
        "missing_auth_denied": unauth_blocked,
        "false_deleted_confirmations": false_deleted_confirmations,
        "metrics_plaintext_leaks": metrics_leaks,
        "restart_resurrections": restart_resurrections,
        "collateral_deletions": collateral_deletions,
        "recovery_ok": recovery_ok,
        "idempotency_conflicts_caught": idemp_conflicts_caught,
        "cross_doc_checkpoint_leaks": cross_doc_leaks,
        "deletion_latency_median_ms": round(sorted(latencies_ms)[len(latencies_ms) // 2], 3),
        "deletion_latency_max_ms": round(max(latencies_ms), 3),
        "normal_turn_avg_ms_fake_llm": round(avg_turn_ms, 3),
    }


def main() -> None:
    results = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "07.1",
        "experiments": {
            "A_baseline_pre_phase07": {
                "status": "BLOCKED_BASELINE",
                "reason": "Frozen pre-Phase 07 code checkout is unavailable in this working tree; no metrics are fabricated. See archived observation in implementation/reports/PHASE_07_REPORT.md.",
            },
            "B_scoped_without_recovery_or_fencing": run_experiment_b_no_fence_no_recovery(),
            "C_selected_phase07_1": run_experiment_c_full_remediation(),
        },
    }
    out_path = pathlib.Path(__file__).resolve().parent / "privacy_experiments.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
