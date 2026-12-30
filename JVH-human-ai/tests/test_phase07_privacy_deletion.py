"""Phase 07 Comprehensive Privacy, Deletion, Isolation & Resurrection Test Suite.

Covers 30+ original adversarial privacy and deletion scenarios plus positive controls
against isolated temporary SQLite databases (Schema v4) with unique synthetic sentinels.
Never touches real user data or `data/memory.db`.
"""

from __future__ import annotations

from contextlib import closing
import json
import pathlib
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone

from jvh.contracts import ConversationRequest
from jvh.memory import (
    SCHEMA_VERSION,
    DeletionRequest,
    DeletionScope,
    DeletionStatus,
    MemoryProvenance,
    MemoryQuery,
    MemoryScope,
    MemoryStore,
    MemoryVersionConflictError,
    inspect_schema,
    migrate_database,
)
from jvh.memory_gate import MemoryAction, evaluate_and_execute, extract_candidates
from jvh.pipeline import ConversationalPipeline, scrub_history_for_forgotten


class _FakeOllamaResp:
    def __init__(self, text: str = "Understood.") -> None:
        class _Msg:
            content = text

        self.message = _Msg()
        self.done_reason = "stop"
        self.prompt_eval_count = 12
        self.eval_count = 6
        self.eval_duration = 1_000_000


class _CapturingOllamaClient:
    def __init__(self, reply: str = "Understood.") -> None:
        self.captured: list[list[dict[str, str]]] = []
        self.reply = reply

    def chat(self, **kwargs):
        self.captured.append(kwargs["messages"])
        return _FakeOllamaResp(self.reply)


class TestPhase07PrivacyDeletion(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.db_path = pathlib.Path(self._td.name) / "phase07_test.db"
        self.store = MemoryStore(db_path=self.db_path)
        self.client = _CapturingOllamaClient()
        self.pipe = ConversationalPipeline(
            user_id="user_a",
            profile_id="prof_a",
            memory_store=self.store,
        )
        self.pipe._client = self.client

    def tearDown(self) -> None:
        self._td.cleanup()

    def _scope(
        self,
        uid: str = "user_a",
        pid: str = "prof_a",
        cid: str = "conv_1",
        proj: str = "",
        doc: str = "",
    ) -> MemoryScope:
        return MemoryScope(user_id=uid, profile_id=pid, conversation_id=cid, project_id=proj, doc_id=doc)

    # 1. Forget one fact
    def test_01_forget_one_fact_and_preserve_unrelated(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "favorite_language", "RustSentinel11", op_id="op_l1")
        self.store.put_fact(sc, "city", "JaipurKeep22", op_id="op_c1")

        res = self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT,
                target_keys=("favorite_language",),
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        self.assertTrue(res.ok)
        self.assertEqual(res.status, DeletionStatus.DELETED)
        mems = self.store.get_memories("user_a", "prof_a", require_consent=True, request_permission=True)
        self.assertNotIn("favorite_language", mems)
        self.assertEqual(mems.get("city"), "JaipurKeep22")
        self.assertIn("conversation history", res.retained_notice.lower())

    # 2. Forget multiple facts (FACT_GROUP)
    def test_02_forget_fact_group(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "city", "CityGrp1")
        self.store.put_fact(sc, "name", "NameGrp2")
        self.store.put_fact(sc, "occupation", "KeepJob3")

        res = self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT_GROUP,
                target_keys=("city", "name"),
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        self.assertEqual(res.status, DeletionStatus.DELETED)
        self.assertEqual(res.affected_counts["memory_facts"], 2)
        mems = self.store.get_memories("user_a", "prof_a", require_consent=True, request_permission=True)
        self.assertEqual(mems, {"occupation": "KeepJob3"})

    # 3. Forget all authorized memories (requires confirmation)
    def test_03_forget_all_requires_confirmation_and_preserves_other_users(self) -> None:
        sc_a = self._scope("user_a", "prof_a")
        sc_b = self._scope("user_b", "prof_b")
        self.store.set_consent(sc_a, allow_facts=True, allow_checkpoints=True, allow_messages=True)
        self.store.set_consent(sc_b, allow_facts=True)
        self.store.put_fact(sc_a, "city", "AlphaCity")
        self.store.put_fact(sc_a, "name", "AlphaName")
        self.store.save_message(sc_a, "user", "Original history preserved", position=0)
        self.store.put_fact(sc_b, "city", "BetaCity")

        denied = self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.ALL_MEMORIES,
                confirmed=False,
                authenticated_user_id="user_a",
            )
        )
        self.assertEqual(denied.status, DeletionStatus.DENIED)
        self.assertEqual(denied.error_class, "ConfirmationRequired")

        ok = self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.ALL_MEMORIES,
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        self.assertEqual(ok.status, DeletionStatus.DELETED)
        self.assertEqual(self.store.get_memories("user_a", "prof_a", require_consent=True, request_permission=True), {})
        # Original conversation messages are NOT deleted by ALL_MEMORIES forget
        self.assertEqual(len(self.store.get_messages(sc_a, require_consent=True, request_permission=True)), 1)
        # Other user untouched
        self.assertEqual(self.store.get_memories("user_b", "prof_b", require_consent=True, request_permission=True), {"city": "BetaCity"})

    # 4. Delete one conversation (preserves other conversations & facts)
    def test_04_delete_one_conversation_only(self) -> None:
        sc1 = self._scope(cid="conv_del")
        sc2 = self._scope(cid="conv_keep")
        self.store.set_consent(sc1, allow_facts=True, allow_checkpoints=True, allow_messages=True)
        self.store.put_fact(sc1, "city", "JaipurKeep")
        self.store.save_message(sc1, "user", "msg in conv_del", position=0)
        self.store.save_checkpoint(sc1, {"turn": 1})
        self.store.save_message(sc2, "user", "msg in conv_keep", position=0)
        self.store.save_checkpoint(sc2, {"turn": 2})

        res = self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.CONVERSATION,
                conversation_id="conv_del",
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        self.assertEqual(res.status, DeletionStatus.DELETED)
        self.assertEqual(self.store.get_messages(sc1, require_consent=True, request_permission=True), [])
        self.assertFalse(self.store.restore_checkpoint(sc1, require_consent=True, request_permission=True).ok)
        self.assertEqual(len(self.store.get_messages(sc2, require_consent=True, request_permission=True)), 1)
        self.assertTrue(self.store.restore_checkpoint(sc2, require_consent=True, request_permission=True).ok)
        self.assertEqual(self.store.get_memories("user_a", "prof_a", require_consent=True, request_permission=True), {"city": "JaipurKeep"})

    # 5-8. Prompt leakage prevention (user msg, assistant echo, cached prompt)
    def test_05_08_outgoing_prompt_redacts_forgotten_echoes_and_user_msgs(self) -> None:
        sentinel = "CobaltEchoSentinel771"
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "favorite_language", sentinel)

        # Forget via /forget command
        resp = self.pipe.handle(
            ConversationRequest(
                message="/forget favorite_language",
                user_id="user_a",
                profile_id="prof_a",
                conversation_id="conv_1",
                memory_consent=True,
            )
        )
        self.assertIn("removed", resp.answer.lower())
        self.assertIn("not deleted", resp.answer.lower())

        # Send follow-up with stale history containing user msg & assistant echo
        history = [
            {"role": "user", "content": f"My favorite programming language is {sentinel}."},
            {"role": "assistant", "content": f"Great! You prefer {sentinel}."},
        ]
        self.pipe.handle(
            ConversationRequest(
                message="What language do I prefer?",
                user_id="user_a",
                profile_id="prof_a",
                conversation_id="conv_1",
                history=history,
                memory_consent=True,
                interaction_mode="chat",
            )
        )
        self.assertTrue(self.client.captured)
        outgoing_payload = json.dumps(self.client.captured[-1])
        self.assertNotIn(sentinel, outgoing_payload)
        self.assertIn("[forgotten]", outgoing_payload)

    # 9. Superseded fact containing deleted value is also deleted
    def test_09_superseded_versions_deleted(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "city", "OldCitySentinel99")
        self.store.supersede_fact(sc, "city", "NewCitySentinel88")

        self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT,
                target_keys=("city",),
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        with closing(sqlite3.connect(str(self.db_path))) as conn:
            raw_dump = "\n".join(str(r) for r in conn.execute("SELECT value FROM memory_facts").fetchall())
        self.assertNotIn("OldCitySentinel99", raw_dump)
        self.assertNotIn("NewCitySentinel88", raw_dump)

    # 10. idempotency_ops.result_json redacted on forget
    def test_10_idempotency_result_json_redacted(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "city", "IdemCitySecret", op_id="idem_op_1")
        self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT,
                target_keys=("city",),
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        with closing(sqlite3.connect(str(self.db_path))) as conn:
            row = conn.execute(
                "SELECT status, result_json FROM idempotency_ops WHERE op_id = 'idem_op_1'"
            ).fetchone()
        self.assertEqual(row[0], "redacted")
        self.assertNotIn("city", row[1])

    # 11. Derived episode & checkpoint deletion when containing forgotten value
    def test_11_12_episodes_and_checkpoints_removed_on_forget(self) -> None:
        sentinel = "EpisodeSecret4421"
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True, allow_checkpoints=True)
        self.store.put_fact(sc, "city", sentinel)
        self.store.save_checkpoint(sc, {"last_city": sentinel})
        with closing(sqlite3.connect(str(self.db_path))) as conn:
            conn.execute(
                "INSERT INTO episodes (episode_id, user_id, profile_id, conversation_id, project_id, summary, metadata_json, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, '{}', 'active', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
                ("ep_1", "user_a", "prof_a", "conv_1", "", f"User lives in {sentinel}"),
            )
            conn.commit()

        res = self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT,
                target_keys=("city",),
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        self.assertEqual(res.affected_counts["conversation_checkpoints"], 1)
        self.assertEqual(res.affected_counts["episodes"], 1)
        self.assertFalse(self.store.restore_checkpoint(sc, require_consent=True, request_permission=True).ok)

    # 13. Persistence across restart
    def test_13_deletion_persists_across_store_restart(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "name", "RestartSentinel55")
        self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT,
                target_keys=("name",),
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        reopened = MemoryStore(db_path=self.db_path)
        self.assertEqual(reopened.get_memories("user_a", "prof_a", require_consent=True, request_permission=True), {})
        self.assertGreater(reopened.get_deletion_fence(sc, key="name"), 0)

    # 14-15. Stale pending write & concurrent delete blocked by deletion fence
    def test_14_15_deletion_fence_blocks_stale_resurrection(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "city", "InitialCity")
        stale_fv = self.store.get_deletion_fence(sc, key="city")

        # Concurrent deletion happens
        self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT,
                target_keys=("city",),
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )

        # In-flight extraction/write using pre-deletion fence MUST be blocked
        with self.assertRaises(MemoryVersionConflictError):
            self.store.put_fact(
                sc,
                "city",
                "ResurrectedCity",
                expected_fence_version=stale_fv,
                require_consent=True,
                request_permission=True,
            )
        self.assertEqual(self.store.get_memories("user_a", "prof_a", require_consent=True, request_permission=True), {})

    # 16. Duplicate deletion request is safe & idempotent
    def test_16_duplicate_deletion_idempotent(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "city", "IdemDel")
        req = DeletionRequest(
            user_id="user_a",
            profile_id="prof_a",
            scope=DeletionScope.FACT,
            op_id="same_del_op_99",
            target_keys=("city",),
            confirmed=True,
            authenticated_user_id="user_a",
        )
        r1 = self.store.execute_deletion(req)
        r2 = self.store.execute_deletion(req)
        self.assertEqual(r1.status, DeletionStatus.DELETED)
        self.assertEqual(r2.status, DeletionStatus.ALREADY_ABSENT)
        self.assertTrue(r2.ok)

    # 17. Stale operation replay after delete blocked by fence
    def test_17_stale_checkpoint_replay_blocked_by_fence(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_checkpoints=True)
        self.store.save_checkpoint(sc, {"note": "old"})
        stale_fv = self.store.get_deletion_fence(sc, conversation_id="conv_1")
        self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.CONVERSATION,
                conversation_id="conv_1",
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        with self.assertRaises(MemoryVersionConflictError):
            self.store.save_checkpoint(sc, {"note": "zombie"}, expected_fence_version=stale_fv)

    # 18-19. Unauthorized cross-user deletion & access denied
    def test_18_19_cross_user_deletion_denied(self) -> None:
        sc_a = self._scope("user_a", "prof_a")
        self.store.set_consent(sc_a, allow_facts=True)
        self.store.put_fact(sc_a, "city", "PrivateCityA")

        denied = self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT,
                target_keys=("city",),
                confirmed=True,
                authenticated_user_id="attacker_user_b",
            )
        )
        self.assertFalse(denied.ok)
        self.assertEqual(denied.status, DeletionStatus.DENIED)
        self.assertEqual(
            self.store.get_memories("user_a", "prof_a", require_consent=True, request_permission=True),
            {"city": "PrivateCityA"},
        )

    # 20-21. Cross-project and document-state isolation
    def test_20_21_project_and_document_isolation(self) -> None:
        sc_global = self._scope(proj="", doc="")
        sc_p1 = self._scope(proj="proj_1", doc="")
        sc_p2 = self._scope(proj="proj_2", doc="")
        sc_d1 = self._scope(proj="proj_1", doc="doc_alpha")
        self.store.set_consent(sc_global, allow_facts=True, allow_checkpoints=True)
        self.store.put_fact(sc_global, "name", "GlobalUser")
        self.store.put_fact(sc_p1, "city", "Proj1City")
        self.store.put_fact(sc_p2, "city", "Proj2City")
        self.store.put_fact(sc_d1, "response_style", "concise")

        # Delete document state only
        self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.DOCUMENT_STATE,
                doc_id="doc_alpha",
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        self.assertEqual(
            self.store.get_memories("user_a", "prof_a", project_id="proj_1", doc_id="doc_alpha", require_consent=True, request_permission=True).get("response_style"),
            None,
        )
        self.assertEqual(
            self.store.get_memories("user_a", "prof_a", project_id="proj_1", require_consent=True, request_permission=True).get("city"),
            "Proj1City",
        )

        # Delete project 1 only
        self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.PROJECT_MEMORY,
                project_id="proj_1",
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        self.assertIsNone(
            self.store.get_memories("user_a", "prof_a", project_id="proj_1", require_consent=True, request_permission=True).get("city")
        )
        self.assertEqual(
            self.store.get_memories("user_a", "prof_a", project_id="proj_2", require_consent=True, request_permission=True).get("city"),
            "Proj2City",
        )
        self.assertEqual(
            self.store.get_memories("user_a", "prof_a", require_consent=True, request_permission=True).get("name"),
            "GlobalUser",
        )

    # 22. Opt-out does NOT silently delete existing data
    def test_22_opt_out_preserves_existing_data(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "city", "SavedBeforeOptOut")

        res = self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.DISABLE_MEMORY,
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        self.assertTrue(res.ok)
        self.assertIn("not deleted", res.retained_notice.lower())
        # Re-enabling consent shows original data was NOT silently wiped
        self.store.set_consent(sc, allow_facts=True)
        self.assertEqual(
            self.store.get_memories("user_a", "prof_a", require_consent=True, request_permission=True).get("city"),
            "SavedBeforeOptOut",
        )

    # 23. Authorized deletion works AFTER opting out
    def test_23_deletion_allowed_after_opt_out(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "city", "DeleteWhileOptedOut")
        self.store.set_consent(sc, allow_facts=False, allow_checkpoints=False, allow_messages=False)

        res = self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT,
                target_keys=("city",),
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        self.assertEqual(res.status, DeletionStatus.DELETED)

    # 24-25. Partial cleanup failure & restart recovery
    def test_24_partial_failure_and_recovery(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "city", "PartialCity")
        calls = {"n": 0}

        def flaky_handler(req: DeletionRequest, tokens: tuple[str, ...]) -> None:
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("index unavailable")

        res = self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT,
                op_id="partial_op_1",
                target_keys=("city",),
                confirmed=True,
                authenticated_user_id="user_a",
            ),
            derived_handlers={"mock_fts": flaky_handler},
        )
        self.assertFalse(res.ok)
        self.assertEqual(res.status, DeletionStatus.PARTIAL)
        self.assertIn("mock_fts", res.pending_cleanup)

        # Recover after restart
        rec = self.store.recover_pending_deletions(
            "user_a", "prof_a", derived_handlers={"mock_fts": flaky_handler}
        )
        self.assertEqual(rec["recovered"], 1)
        self.assertEqual(rec["still_pending"], 0)

    # 26. Corrupt checkpoint does not crash deletion
    def test_26_corrupt_checkpoint_deleted_cleanly(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_checkpoints=True)
        self.store.save_checkpoint(sc, {"ok": 1})
        with closing(sqlite3.connect(str(self.db_path))) as conn:
            conn.execute("UPDATE conversation_checkpoints SET state_json = '{bad json' WHERE conversation_id = 'conv_1'")
            conn.commit()
        res = self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.CONVERSATION,
                conversation_id="conv_1",
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        self.assertEqual(res.status, DeletionStatus.DELETED)

    # 27. Retention policy actually enforces TTL expiration
    def test_27_retention_policy_enforced(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True, allow_messages=True)
        self.store.put_fact(sc, "city", "OldFact")
        self.store.save_message(sc, "user", "OldMsg", position=0)
        old_ts = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat(timespec="microseconds")
        with closing(sqlite3.connect(str(self.db_path))) as conn:
            conn.execute("UPDATE memory_facts SET updated_at = ? WHERE key = 'city'", (old_ts,))
            conn.execute("UPDATE persisted_messages SET created_at = ?", (old_ts,))
            conn.commit()
        self.store.set_retention_policy(sc, fact_ttl_days=30, message_ttl_days=30)
        purged = self.store.enforce_retention(sc)
        self.assertEqual(purged["memory_facts"], 1)
        self.assertEqual(purged["persisted_messages"], 1)

    # 28. Audit log contains ZERO deleted plaintext
    def test_28_audit_log_zero_plaintext(self) -> None:
        sentinel = "UltraSecretAuditSentinel9991"
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "name", sentinel)
        self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT,
                target_keys=("name",),
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        logs = self.store.get_audit_log("user_a", "prof_a")
        self.assertTrue(logs)
        self.assertNotIn(sentinel, json.dumps(logs))

    # 29. Explicit reauthorization AFTER deletion succeeds cleanly
    def test_29_reauthorize_after_deletion(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        self.store.put_fact(sc, "city", "ReAuthCity")
        self.store.execute_deletion(
            DeletionRequest(
                user_id="user_a",
                profile_id="prof_a",
                scope=DeletionScope.FACT,
                target_keys=("city",),
                confirmed=True,
                authenticated_user_id="user_a",
            )
        )
        # New turn reads the NEW current fence version
        new_fv = self.store.get_deletion_fence(sc, key="city")
        res = self.store.put_fact(
            sc,
            "city",
            "ReAuthCity",
            expected_fence_version=new_fv,
            require_consent=True,
            request_permission=True,
        )
        self.assertTrue(res.ok)
        self.assertEqual(
            self.store.get_memories("user_a", "prof_a", require_consent=True, request_permission=True).get("city"),
            "ReAuthCity",
        )

    # 30. English + Hinglish natural-language forget requests & scope precision
    def test_30_multilingual_forget_and_scope_precision(self) -> None:
        cases = [
            ("Forget my preferred programming language.", "favorite_language"),
            ("Mera address bhool jao.", "address"),
            ("Ab mera naam yaad mat rakhna.", "name"),
            ("Sirf meri language preference delete karo, baaki memories nahi.", "favorite_language"),
        ]
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        for text, expected_pred in cases:
            cands = extract_candidates(text, sc, source_role="user")
            forget_cands = [c for c in cands if c.proposed_action == MemoryAction.FORGET]
            self.assertTrue(forget_cands, f"Expected FORGET candidate for: {text}")
            self.assertEqual(forget_cands[0].predicate, expected_pred, f"Wrong predicate for: {text}")

        # Verify natural-language FORGET in pipeline injects truthful [Memory Gate Status]
        self.store.put_fact(sc, "favorite_language", "HaskellSentinel30")
        self.pipe.handle(
            ConversationRequest(
                message="Forget my preferred programming language.",
                user_id="user_a",
                profile_id="prof_a",
                conversation_id="conv_1",
                memory_consent=True,
                interaction_mode="chat",
            )
        )
        sys_prompt = self.client.captured[-1][0]["content"]
        self.assertIn("[Memory Gate Status]", sys_prompt)
        self.assertIn("NOT deleted", sys_prompt)

    # 31. Phase 06 P1-01 regression: quote / fiction / echo / temp-stay poisoning blocked
    def test_31_phase06_p1_01_poisoning_regressions_fixed(self) -> None:
        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        poison_texts = [
            'Remember this quote: "My name is Hamlet."',
            "Everyone says I live in Goa.",
            "In DnD I am a wizard and my name is Merlin.",
            "For a character sheet: my name is Frodo.",
            "I moved to Mumbai for a week.",
            "You said my name is Bot.",
        ]
        for txt in poison_texts:
            res = evaluate_and_execute(
                self.store, sc, txt, source_role="user", request_permission=True
            )
            self.assertEqual(
                self.store.get_memories("user_a", "prof_a", require_consent=True, request_permission=True),
                {},
                f"Poisoned write leaked for: {txt} (executed={res.executed})",
            )

    # 32. Schema v4 inspection & concurrent delete+write safety
    def test_32_schema_v4_and_concurrent_write_delete(self) -> None:
        info = inspect_schema(self.db_path)
        self.assertEqual(info["schema_version"], SCHEMA_VERSION)
        self.assertEqual(SCHEMA_VERSION, 4)

        sc = self._scope()
        self.store.set_consent(sc, allow_facts=True)
        errors: list[Exception] = []

        def writer() -> None:
            for i in range(25):
                try:
                    fv = self.store.get_deletion_fence(sc, key="city")
                    self.store.put_fact(sc, "city", f"City_{i}", expected_fence_version=fv)
                except MemoryVersionConflictError:
                    pass
                except Exception as exc:
                    errors.append(exc)

        def deleter() -> None:
            for i in range(15):
                try:
                    self.store.execute_deletion(
                        DeletionRequest(
                            user_id="user_a",
                            profile_id="prof_a",
                            scope=DeletionScope.FACT,
                            target_keys=("city",),
                            confirmed=True,
                            authenticated_user_id="user_a",
                        )
                    )
                except Exception as exc:
                    errors.append(exc)

        t1 = threading.Thread(target=writer)
        t2 = threading.Thread(target=deleter)
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()

