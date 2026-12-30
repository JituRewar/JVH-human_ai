"""Focused Phase 07.1 Remediation & Adversarial Regression Tests.

Covers all findings from implementation/reports/PHASE_07_INDEPENDENT_REVIEW.md:
- P0-01: Missing recovery handlers never produce false DELETED; incomplete deletions block memory reads.
- P0-02: Fail-closed deletion authorization (missing/blank/conflicting authenticated_user_id => DENIED).
- P0-03: Zero deleted plaintext in public ConversationResponse.metrics["memory_events"].
- P1-01: Restart-safe deletion-fence invalidation of unverifiable stale caller-supplied history.
- P1-02: Structured dependency matching eliminates short/common-word collateral deletion.
- P1-03: Deletion op_id scope/target fingerprint detects conflicting reuse.
- P1-04: Cross-doc checkpoint cleanup on global FACT forget + symmetric app.py doc-switch reset.
- P2-01: PROJECT_MEMORY and DOCUMENT_STATE deletions redact idempotency_ops metadata.
"""

from __future__ import annotations

from contextlib import closing
import json
import pathlib
import sqlite3
import tempfile
import unittest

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


class TestPhase071Remediation(unittest.TestCase):
    # --- P0-01: Recoverable deletion lifecycle ---

    def test_p0_01_missing_recovery_handler_stays_partial_and_retries(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "p01.db"
            store = MemoryStore(db_path=db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            store.set_consent(sc, allow_facts=True)
            store.put_fact(sc, "city", "VecSentinel_101")

            res = store.execute_deletion(
                DeletionRequest(
                    user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                    op_id="op_rec_1", target_keys=("city",),
                    confirmed=True, authenticated_user_id="u1",
                ),
                derived_handlers={"vec_idx": lambda _r, _t: (_ for _ in ()).throw(RuntimeError("offline"))},
            )
            self.assertEqual(res.status, DeletionStatus.PARTIAL)
            self.assertTrue(store.has_incomplete_deletion("u1", "p1"))

            # Restart with missing handler MUST NOT mark DELETED
            store2 = MemoryStore(db_path=db)
            r_miss = store2.recover_pending_deletions("u1", "p1")
            self.assertEqual(r_miss, {"recovered": 0, "still_pending": 1})
            self.assertTrue(store2.has_incomplete_deletion("u1", "p1"))

            # Pipeline MUST withhold memory_block while deletion job is incomplete
            store2.put_fact(sc, "note", "KeepButHoldDuringPartial")
            client = _FakeClient()
            pipe = ConversationalPipeline(user_id="u1", profile_id="p1", memory_store=store2)
            pipe._client = client
            resp = pipe.handle(ConversationRequest(
                message="What are my saved notes?",
                user_id="u1", profile_id="p1", conversation_id="c1",
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertNotIn("KeepButHoldDuringPartial", json.dumps(client.captured[-1]))
            self.assertIn("incomplete_deletion_blocks_memory_read", resp.warnings)

            # Handler becomes available -> recovery succeeds & is idempotent on repeat
            called = []
            r_ok = store2.recover_pending_deletions(
                "u1", "p1", derived_handlers={"vec_idx": lambda _r, _t: called.append("ok")}
            )
            self.assertEqual(r_ok, {"recovered": 1, "still_pending": 0})
            self.assertEqual(called, ["ok"])
            self.assertFalse(store2.has_incomplete_deletion("u1", "p1"))

            # Repeated recovery is a no-op
            r_again = store2.recover_pending_deletions(
                "u1", "p1", derived_handlers={"vec_idx": lambda _r, _t: called.append("again")}
            )
            self.assertEqual(r_again, {"recovered": 0, "still_pending": 0})
            self.assertEqual(called, ["ok"])

    # --- P0-02: Fail-closed deletion authorization ---

    def test_p0_02_missing_and_invalid_auth_denied_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "p02.db"
            store = MemoryStore(db_path=db)
            sc = MemoryScope(user_id="victim", profile_id="vp1", conversation_id="c1")
            store.set_consent(sc, allow_facts=True)
            store.put_fact(sc, "city", "ProtectedCity")

            for bad_auth in (None, "", "   ", "default", "attacker", "\u200b"):
                res = store.execute_deletion(
                    DeletionRequest(
                        user_id="victim", profile_id="vp1", scope=DeletionScope.FACT,
                        target_keys=("city",), confirmed=True,
                        authenticated_user_id=bad_auth,
                    )
                )
                self.assertEqual(res.status, DeletionStatus.DENIED)
                self.assertFalse(res.ok)
            self.assertEqual(store.get_memories("victim", "vp1").get("city"), "ProtectedCity")

            # Authenticated owner CAN delete even after opting out
            store.set_consent(sc, allow_facts=False, allow_checkpoints=False, allow_messages=False)
            ok_res = store.execute_deletion(
                DeletionRequest(
                    user_id="victim", profile_id="vp1", scope=DeletionScope.FACT,
                    target_keys=("city",), confirmed=True,
                    authenticated_user_id="victim",
                )
            )
            self.assertTrue(ok_res.ok)
            self.assertEqual(ok_res.status, DeletionStatus.DELETED)

    # --- P0-03: Zero deleted plaintext in public metrics ---

    def test_p0_03_deleted_plaintext_absent_from_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "p03.db"
            store = MemoryStore(db_path=db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            store.set_consent(sc, allow_facts=True)
            sentinel = "TopSecretCity_48291"
            store.put_fact(sc, "city", sentinel)
            client = _FakeClient()
            pipe = ConversationalPipeline(user_id="u1", profile_id="p1", memory_store=store)
            pipe._client = client
            resp = pipe.handle(ConversationRequest(
                message="Forget my city.",
                user_id="u1", profile_id="p1", conversation_id="c1",
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertNotIn(sentinel, json.dumps(resp.metrics))
            self.assertNotIn("ephemeral_redaction_tokens", json.dumps(resp.metrics))
            self.assertEqual(resp.metrics["memory_events"][0]["action"], "FORGET")
            self.assertEqual(resp.metrics["memory_events"][0]["status"], "DELETED")

    # --- P1-01: Restart-safe deletion-fence invalidation ---

    def test_p1_01_restart_invalidates_unverified_stale_history_but_allows_reauth(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "p11.db"
            store = MemoryStore(db_path=db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            store.set_consent(sc, allow_facts=True)
            sentinel = "RestartGuard_8831"
            store.put_fact(sc, "city", sentinel)
            pipe1 = ConversationalPipeline(user_id="u1", profile_id="p1", memory_store=store)
            pipe1._client = _FakeClient()
            pipe1.handle(ConversationRequest(
                message="/forget city",
                user_id="u1", profile_id="p1", conversation_id="c1",
                memory_consent=True, interaction_mode="chat",
            ))

            # Restart: new store & pipeline instance
            store2 = MemoryStore(db_path=db)
            client2 = _FakeClient()
            pipe2 = ConversationalPipeline(user_id="u1", profile_id="p1", memory_store=store2)
            pipe2._client = client2
            resp = pipe2.handle(ConversationRequest(
                message="Where do I live?",
                user_id="u1", profile_id="p1", conversation_id="c1",
                history=[
                    {"role": "user", "content": f"I live in {sentinel}."},
                    {"role": "assistant", "content": f"You live in {sentinel}."},
                ],
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertNotIn(sentinel, json.dumps(client2.captured[-1]))
            self.assertIn("stale_history_invalidated_by_deletion_fence", resp.warnings)

            # Explicit reauthorization with fresh fence version succeeds; stale fence blocked
            new_fv = store2.get_deletion_fence(sc, key="city")
            with self.assertRaises(MemoryVersionConflictError):
                store2.put_fact(sc, "city", "OldStale", expected_fence_version=0)
            reauth = store2.put_fact(sc, "city", "NewDelhi", expected_fence_version=new_fv)
            self.assertEqual(reauth.status, "written")

    # --- P1-02: No short/common-word collateral deletion ---

    def test_p1_02_short_common_word_and_unicode_no_collateral_delete(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "p12.db"
            store = MemoryStore(db_path=db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            store.set_consent(sc, allow_facts=True, allow_checkpoints=True)
            store.put_fact(sc, "answer", "no")
            store.save_checkpoint(sc, {"note": "User discussed innovation and technology roadmap"})
            with closing(sqlite3.connect(str(db))) as conn:
                conn.execute(
                    """INSERT INTO episodes (episode_id, user_id, profile_id, conversation_id, project_id, summary, metadata_json, status, created_at, updated_at)
                       VALUES ('ep_rel', 'u1', 'p1', 'c1', '', 'We noted the architecture plan.', '{}', 'active', '2026-12-30T00:00:00Z', '2026-12-30T00:00:00Z')"""
                )
                conn.commit()
            res = store.execute_deletion(
                DeletionRequest(
                    user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                    target_keys=("answer",), confirmed=True, authenticated_user_id="u1",
                )
            )
            self.assertEqual(res.affected_counts["memory_facts"], 1)
            self.assertEqual(res.affected_counts["conversation_checkpoints"], 0)
            self.assertEqual(res.affected_counts["episodes"], 0)

    # --- P1-03: Deletion op_id conflict detection ---

    def test_p1_03_deletion_op_id_conflict_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "p13.db"
            store = MemoryStore(db_path=db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            store.set_consent(sc, allow_facts=True)
            store.put_fact(sc, "city", "Jaipur")
            store.put_fact(sc, "occupation", "Engineer")

            r1 = store.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                op_id="same_op", target_keys=("city",),
                confirmed=True, authenticated_user_id="u1",
            ))
            self.assertEqual(r1.status, DeletionStatus.DELETED)

            # Exact replay => ALREADY_ABSENT
            r_replay = store.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                op_id="same_op", target_keys=("city",),
                confirmed=True, authenticated_user_id="u1",
            ))
            self.assertEqual(r_replay.status, DeletionStatus.ALREADY_ABSENT)

            # Different target_keys with same op_id => explicit conflict
            r_conflict = store.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                op_id="same_op", target_keys=("occupation",),
                confirmed=True, authenticated_user_id="u1",
            ))
            self.assertFalse(r_conflict.ok)
            self.assertEqual(r_conflict.status, DeletionStatus.FAILED)
            self.assertEqual(r_conflict.error_class, "IdempotencyConflictError")
            self.assertEqual(store.get_memories("u1", "p1").get("occupation"), "Engineer")

    # --- P1-04: Cross-doc checkpoint cleanup + app.py helper ---

    def test_p1_04_global_fact_forget_cleans_cross_doc_checkpoint_and_app_helper(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "p14.db"
            store = MemoryStore(db_path=db)
            sc_global = MemoryScope(user_id="u1", profile_id="p1", doc_id="", conversation_id="c1")
            sc_doc = MemoryScope(user_id="u1", profile_id="p1", doc_id="doc_A", conversation_id="c2")
            sc_doc2 = MemoryScope(user_id="u1", profile_id="p1", doc_id="doc_A", conversation_id="c3")
            store.set_consent(sc_global, allow_facts=True, allow_checkpoints=True)
            sentinel = "CrossDocVal_5521"
            store.put_fact(sc_global, "city", sentinel)
            store.save_checkpoint(sc_doc, {"last_city": sentinel})
            store.save_checkpoint(sc_doc2, {"unrelated_topic": "quantum mechanics"})

            res = store.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                target_keys=("city",), doc_id="",
                confirmed=True, authenticated_user_id="u1",
            ))
            self.assertEqual(res.affected_counts["conversation_checkpoints"], 1)
            with closing(sqlite3.connect(str(db))) as conn:
                rows = conn.execute("SELECT state_json FROM conversation_checkpoints").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertNotIn(sentinel, rows[0][0])

        app_src = (pathlib.Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn("def _reset_document_session(", app_src)
        self.assertGreaterEqual(app_src.count("_reset_document_session("), 4)

    # --- P2-01: PROJECT_MEMORY and DOCUMENT_STATE redact idempotency_ops ---

    def test_p2_01_project_and_doc_delete_redact_idempotency_ops(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "p21.db"
            store = MemoryStore(db_path=db)
            sc_p = MemoryScope(user_id="u1", profile_id="p1", project_id="projA", doc_id="doc1", conversation_id="c1")
            store.set_consent(sc_p, allow_facts=True, allow_checkpoints=True)
            store.put_fact(sc_p, "codename", "Alpha", op_id="op_p1")
            rp = store.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.PROJECT_MEMORY,
                project_id="projA", confirmed=True, authenticated_user_id="u1",
            ))
            self.assertEqual(rp.affected_counts["idempotency_ops_redacted"], 1)

            sc_d = MemoryScope(user_id="u1", profile_id="p1", project_id="projB", doc_id="doc2", conversation_id="c2")
            store.put_fact(sc_d, "codename", "Beta", op_id="op_d1")
            rd = store.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.DOCUMENT_STATE,
                doc_id="doc2", confirmed=True, authenticated_user_id="u1",
            ))
            self.assertEqual(rd.affected_counts["idempotency_ops_redacted"], 1)


if __name__ == "__main__":
    unittest.main()
