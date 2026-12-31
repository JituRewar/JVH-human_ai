"""Comprehensive Phase 08 tests for typed DialogueState, transitions, concurrency, checkpoints & privacy."""

from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from jvh.contracts import ConversationRequest
from jvh.dialogue_state import (
    AnswerCompletionState,
    DIALOGUE_STATE_SCHEMA_VERSION,
    DialogueLifecycle,
    DialogueState,
    DialogueStateStore,
    MAX_PAUSED_TOPICS,
    TaskState,
    TaskStatus,
    TopicEntry,
    TransitionProposal,
    TransitionType,
    apply_transition,
    classify_transition,
    render_dialogue_state_context,
)
from jvh.memory import MemoryScope, MemoryStore
from jvh.pipeline import ConversationalPipeline


class _FakeOllamaClient:
    def __init__(self, reply: str = "Here is a helpful response.", done_reason: str = "stop") -> None:
        self.reply = reply
        self.done_reason = done_reason
        self.calls: list[dict] = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            message=SimpleNamespace(content=self.reply),
            prompt_eval_count=25,
            eval_count=12,
            done_reason=self.done_reason,
            eval_duration=100_000_000,
        )


class TestPhase08DialogueState(unittest.TestCase):
    def _base_state(self, uid: str = "u1", pid: str = "p1", cid: str = "c1") -> DialogueState:
        return DialogueState(user_id=uid, profile_id=pid, conversation_id=cid)

    # 1. Schema & Bounds
    def test_01_greeting_after_book_preserves_context(self) -> None:
        st = self._base_state()
        r1 = apply_transition(st, classify_transition(st, "Explain chapter 3 of the book", route_mode="book_question", active_doc_id="doc_1"))
        self.assertTrue(r1.ok)
        self.assertEqual(r1.state.current_topic.doc_id, "doc_1")
        r2 = apply_transition(r1.state, classify_transition(r1.state, "Hi", is_short_social=True))
        self.assertTrue(r2.ok)
        self.assertIsNotNone(r2.state.current_topic)
        self.assertEqual(r2.state.current_topic.doc_id, "doc_1")
        # Short social message must not inject dialogue state block into prompt
        self.assertEqual(render_dialogue_state_context(r2.state, is_short_social=True), "")

    # 2. Short acknowledgment without losing state
    def test_02_short_acknowledgment_preserves_state_and_hinglish(self) -> None:
        for ack in ("Okay", "Thanks", "Achha", "Haan"):
            st = self._base_state()
            r1 = apply_transition(st, classify_transition(st, "Write a short essay about rivers", route_mode="creative_writing"))
            r2 = apply_transition(r1.state, classify_transition(r1.state, ack, is_short_social=True))
            self.assertTrue(r2.ok)
            self.assertIsNotNone(r2.state.active_task)
            self.assertEqual(r2.state.active_task.status, TaskStatus.ACTIVE)

    # 3. Context-sensitive "Continue" pairs
    def test_03_continue_context_sensitive_pairs(self) -> None:
        # (a) Continue after incomplete answer
        st_inc = self._base_state()
        st_inc.lifecycle = DialogueLifecycle.ACTIVE
        st_inc.answer_completion = AnswerCompletionState.INCOMPLETE
        st_inc.current_topic = TopicEntry(topic_id="t1", label="book", mode="book_question")
        p_inc = classify_transition(st_inc, "Continue")
        self.assertEqual(p_inc.transition, TransitionType.CONTINUE_TOPIC)
        self.assertEqual(p_inc.explicit_intent, "continue_incomplete")

        # (b) Continue after completed task -> asks clarification (never reactivates!)
        st_done = self._base_state()
        r1 = apply_transition(st_done, classify_transition(st_done, "Write a tagline for my app"))
        r2 = apply_transition(r1.state, TransitionProposal(transition=TransitionType.COMPLETE_TASK, reason="done"))
        self.assertIsNone(r2.state.active_task)
        p_done = classify_transition(r2.state, "Continue")
        self.assertEqual(p_done.transition, TransitionType.ASK_CLARIFICATION)

        # (c) Continue after cancelled task -> asks clarification (never reactivates!)
        r_can = apply_transition(r1.state, TransitionProposal(transition=TransitionType.CANCEL_TASK, reason="cancelled"))
        self.assertIsNone(r_can.state.active_task)
        p_can = classify_transition(r_can.state, "Continue")
        self.assertEqual(p_can.transition, TransitionType.ASK_CLARIFICATION)

        # (d) Continue with no antecedent -> asks clarification
        st_empty = self._base_state()
        p_empty = classify_transition(st_empty, "Continue")
        self.assertEqual(p_empty.transition, TransitionType.ASK_CLARIFICATION)

    # 4. Full 7-step active task interruption & resumption sequence
    def test_04_interrupted_writing_task_lifecycle(self) -> None:
        st = self._base_state()
        # 1. User starts a writing task
        r = apply_transition(st, classify_transition(st, "Write an essay about clean energy"))
        self.assertEqual(r.state.active_task.status, TaskStatus.ACTIVE)
        # 2. Assistant requests missing information
        r = apply_transition(r.state, TransitionProposal(transition=TransitionType.ASK_CLARIFICATION, reason="missing_audience", pending_clarification="Who is the audience?"))
        self.assertEqual(r.state.active_task.status, TaskStatus.WAITING_FOR_USER)
        # 3. User supplies required information
        r = apply_transition(r.state, classify_transition(r.state, "High school students"))
        self.assertEqual(r.state.active_task.status, TaskStatus.ACTIVE)
        # 4. User temporarily changes the topic
        r = apply_transition(r.state, classify_transition(r.state, "What is 2 + 2?", route_mode="general_knowledge"))
        self.assertEqual(r.state.lifecycle, DialogueLifecycle.INTERRUPTED)
        self.assertIsNone(r.state.active_task)
        self.assertEqual(len(r.state.paused_tasks), 1)
        # 5. User returns to the writing task
        r = apply_transition(r.state, classify_transition(r.state, "Go back to the previous task"))
        self.assertIsNotNone(r.state.active_task)
        self.assertEqual(r.state.active_task.status, TaskStatus.ACTIVE)
        self.assertIn("clean energy", r.state.active_task.objective.lower())

    # 5. Multiple paused topics bounded
    def test_05_paused_topics_bounded(self) -> None:
        st = self._base_state()
        for i in range(MAX_PAUSED_TOPICS + 4):
            res = apply_transition(
                st,
                TransitionProposal(
                    transition=TransitionType.SWITCH_TOPIC,
                    reason=f"switch_{i}",
                    topic_label=f"topic_{i}",
                    topic_mode="general_knowledge",
                ),
            )
            st = res.state
        self.assertLessEqual(len(st.paused_topics), MAX_PAUSED_TOPICS)

    # 6. Ambiguous reference asks clarification
    def test_06_ambiguous_reference_without_antecedent(self) -> None:
        st = self._base_state()
        for msg in ("Why?", "Explain that again.", "Make it shorter.", "What about the second one?"):
            prop = classify_transition(st, msg)
            self.assertEqual(prop.transition, TransitionType.ASK_CLARIFICATION, f"Failed on: {msg}")

    # 7. Hinglish resumption & follow-up
    def test_07_hinglish_resumption_and_followup(self) -> None:
        st = self._base_state()
        r1 = apply_transition(st, classify_transition(st, "Explain chapter 3 of the book", route_mode="book_question", active_doc_id="bk1"))
        r2 = apply_transition(r1.state, classify_transition(r1.state, "What is 15 + 27?", route_mode="general_knowledge"))
        p_res = classify_transition(r2.state, "Pichli wali baat continue karo.")
        self.assertEqual(p_res.transition, TransitionType.CONTINUE_TOPIC)
        self.assertEqual(p_res.explicit_intent, "resume_topic")
        r3 = apply_transition(r2.state, p_res)
        self.assertEqual(r3.state.current_topic.doc_id, "bk1")

    # 8. Conversational correction
    def test_08_conversational_correction_updates_constraints(self) -> None:
        st = self._base_state()
        r1 = apply_transition(st, classify_transition(st, "Write an essay with ten examples"))
        r2 = apply_transition(r1.state, classify_transition(r1.state, "I asked for three examples, not ten."))
        self.assertEqual(r2.state.last_transition, TransitionType.CORRECT_STATE.value)
        self.assertEqual(r2.state.correction_version, 1)
        self.assertEqual(r2.state.active_task.constraints.get("example_count"), "three")

        r3 = apply_transition(r2.state, classify_transition(r2.state, "Actually, explain it in Hindi."))
        self.assertEqual(r3.state.language, "hindi")
        self.assertEqual(r3.state.correction_version, 2)

    # 9. Invalid transitions rejected cleanly
    def test_09_invalid_transitions_rejected(self) -> None:
        st = self._base_state()
        for tr in (TransitionType.PAUSE_TASK, TransitionType.RESUME_TASK, TransitionType.COMPLETE_TASK, TransitionType.CANCEL_TASK):
            res = apply_transition(st, TransitionProposal(transition=tr, reason="invalid_from_idle"))
            self.assertFalse(res.ok)
            self.assertEqual(res.status, "invalid_transition")

    # 10. Duplicate transition replay is idempotent no-op
    def test_10_duplicate_transition_replay(self) -> None:
        st = self._base_state()
        prop = TransitionProposal(transition=TransitionType.START_TASK, reason="start", transition_id="tr_dup_1", task_objective="Write a poem")
        r1 = apply_transition(st, prop)
        self.assertTrue(r1.ok and r1.applied)
        r2 = apply_transition(r1.state, prop)
        self.assertTrue(r2.ok)
        self.assertFalse(r2.applied)
        self.assertEqual(r2.status, "duplicate_noop")
        self.assertEqual(r2.state.state_version, r1.state.state_version)

    # 11. CAS concurrency & stale fence rejection
    def test_11_cas_version_conflict_and_fence_stale(self) -> None:
        store = DialogueStateStore()
        s0 = store.get_state(user_id="u1", profile_id="p1", conversation_id="c1", deletion_fence_version=0, consent_version=1)
        # First update wins
        r1 = store.commit_transition(
            TransitionProposal(transition=TransitionType.START_TASK, reason="t1", task_objective="Draft A"),
            user_id="u1", profile_id="p1", conversation_id="c1",
            expected_state_version=s0.state_version,
            expected_deletion_fence=0, expected_consent_version=1,
            live_deletion_fence=0, live_consent_version=1,
        )
        self.assertTrue(r1.ok)
        # Stale concurrent update loses
        r2 = store.commit_transition(
            TransitionProposal(transition=TransitionType.START_TASK, reason="t2", task_objective="Draft B"),
            user_id="u1", profile_id="p1", conversation_id="c1",
            expected_state_version=s0.state_version,
            expected_deletion_fence=0, expected_consent_version=1,
            live_deletion_fence=0, live_consent_version=1,
        )
        self.assertFalse(r2.ok)
        self.assertEqual(r2.status, "version_conflict")
        # Fence moved -> rejected
        r3 = store.commit_transition(
            TransitionProposal(transition=TransitionType.CANCEL_TASK, reason="cancel"),
            user_id="u1", profile_id="p1", conversation_id="c1",
            expected_state_version=r1.state.state_version,
            expected_deletion_fence=0, expected_consent_version=1,
            live_deletion_fence=1, live_consent_version=1,
        )
        self.assertFalse(r3.ok)
        self.assertEqual(r3.status, "fence_stale")

    # 12. Document switching & removal invalidation
    def test_12_document_removal_invalidates_doc_refs(self) -> None:
        store = DialogueStateStore()
        s0 = store.get_state(user_id="u1", profile_id="p1", conversation_id="c1", active_doc_id="doc_A")
        store.commit_transition(
            TransitionProposal(transition=TransitionType.SWITCH_TOPIC, reason="book", topic_label="chapter 1", topic_mode="book_question", doc_id="doc_A"),
            user_id="u1", profile_id="p1", conversation_id="c1",
            expected_state_version=s0.state_version,
            expected_deletion_fence=0, expected_consent_version=0,
            live_deletion_fence=0, live_consent_version=0,
        )
        touched = store.invalidate_document("u1", "p1", removed_doc_id="doc_A")
        self.assertEqual(touched, 1)
        after = store.get_state(user_id="u1", profile_id="p1", conversation_id="c1")
        self.assertIsNone(after.active_doc_id)
        self.assertNotIn("doc_A", after.authorized_doc_refs)
        self.assertIsNone(after.current_topic)

    # 13. Forgotten info scrubbed from paused topics, task summary & cues
    def test_13_deletion_invalidates_sensitive_state_fields(self) -> None:
        store = DialogueStateStore()
        s0 = store.get_state(user_id="u1", profile_id="p1", conversation_id="c1")
        r1 = store.commit_transition(
            TransitionProposal(
                transition=TransitionType.START_TASK,
                reason="start",
                task_objective="Write bio for SecretZephyr99",
                topic_label="SecretZephyr99 bio",
                pending_question="Include SecretZephyr99 hobbies?",
            ),
            user_id="u1", profile_id="p1", conversation_id="c1",
            expected_state_version=s0.state_version,
            expected_deletion_fence=0, expected_consent_version=0,
            live_deletion_fence=0, live_consent_version=0,
        )
        self.assertTrue(r1.ok)
        store.invalidate_for_deletion("u1", "p1", new_fence_version=1, redaction_terms=("SecretZephyr99",))
        after = store.get_state(user_id="u1", profile_id="p1", conversation_id="c1")
        self.assertIsNone(after.active_task)
        self.assertIsNone(after.current_topic)
        self.assertIsNone(after.pending_question)
        self.assertEqual(after.deletion_fence_version, 1)

    # 14. Authorized checkpoint save/restore + corrupt, stale fence, cross-profile & cancelled task guards
    def test_14_checkpoint_restoration_security_guards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mem = MemoryStore(db_path=Path(td) / "mem.db")
            scope = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            mem.set_consent(scope, allow_facts=True, allow_checkpoints=True)
            _, cv = mem.authorize_channel(scope, "allow_checkpoints", request_permission=True)

            store = DialogueStateStore()
            s0 = store.get_state(user_id="u1", profile_id="p1", conversation_id="c1", deletion_fence_version=0, consent_version=cv)
            store.commit_transition(
                TransitionProposal(transition=TransitionType.START_TASK, reason="task", task_objective="Write a story", doc_id="doc_ok"),
                user_id="u1", profile_id="p1", conversation_id="c1",
                expected_state_version=s0.state_version,
                expected_deletion_fence=0, expected_consent_version=cv,
                live_deletion_fence=0, live_consent_version=cv,
            )
            saved = store.save_authorized_checkpoint(mem, scope, expected_fence_version=0, request_permission=True)
            self.assertTrue(saved["ok"])

            # Valid restore
            fresh = DialogueStateStore()
            ok_res = fresh.restore_authorized_checkpoint(mem, scope, live_deletion_fence=0, live_consent_version=cv, authorized_doc_ids={"doc_ok"})
            self.assertTrue(ok_res["ok"])
            self.assertEqual(ok_res["state"].active_task.objective, "Write a story")

            # Stale fence rejected
            stale_res = fresh.restore_authorized_checkpoint(mem, scope, live_deletion_fence=2, live_consent_version=cv)
            self.assertFalse(stale_res["ok"])
            self.assertEqual(stale_res["status"], "stale_fence")

            # Cross-profile restore denied
            other_scope = MemoryScope(user_id="u2", profile_id="p2", conversation_id="c1")
            cross_res = fresh.restore_authorized_checkpoint(mem, other_scope, live_deletion_fence=0, live_consent_version=cv)
            self.assertFalse(cross_res["ok"])

            # Incompatible schema rejected
            mem.save_checkpoint(scope, {"dialogue_state_schema": 999}, request_permission=True)
            bad_schema = fresh.restore_authorized_checkpoint(mem, scope, live_deletion_fence=0, live_consent_version=cv)
            self.assertFalse(bad_schema["ok"])
            self.assertEqual(bad_schema["status"], "incompatible_schema")

    # 15. End-to-end runtime pipeline integration + zero extra LLM calls + guarded dispatch
    def test_15_pipeline_integration_and_zero_extra_calls(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mem = MemoryStore(db_path=Path(td) / "mem.db")
            pipe = ConversationalPipeline(user_id="u_pipe", profile_id="p_pipe", memory_store=mem)
            fake = _FakeOllamaClient(reply="Sure, who is the target audience?")
            pipe._client = fake

            r1 = pipe.handle(ConversationRequest(
                message="Write an essay about space exploration",
                user_id="u_pipe",
                profile_id="p_pipe",
                conversation_id="conv_1",
            ))
            self.assertEqual(len(fake.calls), 1)
            self.assertEqual(r1.metrics["extra_calls"], 0)
            self.assertEqual(r1.metrics["dialogue_state"]["last_transition"], "START_TASK")
            self.assertEqual(r1.metrics["dialogue_state"]["transition_status"], "applied")

            # Second turn: short greeting preserves active task without wiping state
            r2 = pipe.handle(ConversationRequest(
                message="Hi",
                user_id="u_pipe",
                profile_id="p_pipe",
                conversation_id="conv_1",
            ))
            self.assertEqual(r2.mode, "greeting")
            self.assertEqual(r2.metrics["dialogue_state"]["active_task_status"], "ACTIVE")
            self.assertEqual(len(fake.calls), 2)

            # Third turn: cancel task
            r3 = pipe.handle(ConversationRequest(
                message="Cancel this task",
                user_id="u_pipe",
                profile_id="p_pipe",
                conversation_id="conv_1",
            ))
            self.assertEqual(r3.metrics["dialogue_state"]["last_transition"], "CANCEL_TASK")
            self.assertIsNone(r3.metrics["dialogue_state"]["active_task_status"])

    # 16. Two concurrent threads updating same conversation state
    def test_16_concurrent_threads_no_silent_overwrite(self) -> None:
        store = DialogueStateStore()
        s0 = store.get_state(user_id="u_c", profile_id="p_c", conversation_id="conv_c")
        results: list[str] = []
        barrier = threading.Barrier(2)

        def _worker(obj: str) -> None:
            barrier.wait()
            res = store.commit_transition(
                TransitionProposal(transition=TransitionType.START_TASK, reason="race", task_objective=obj),
                user_id="u_c", profile_id="p_c", conversation_id="conv_c",
                expected_state_version=s0.state_version,
                expected_deletion_fence=0, expected_consent_version=0,
                live_deletion_fence=0, live_consent_version=0,
            )
            results.append(res.status)

        t1 = threading.Thread(target=_worker, args=("Task A",))
        t2 = threading.Thread(target=_worker, args=("Task B",))
        t1.start(); t2.start()
        t1.join(); t2.join()
        self.assertCountEqual(results, ["applied", "version_conflict"])

    # 17. Expiration prunes stale context
    def test_17_ttl_expiration_prunes_stale_context(self) -> None:
        st = self._base_state()
        now = time.time()
        st.current_topic = TopicEntry(topic_id="t1", label="old", expires_at=now - 10)
        st.paused_topics = [TopicEntry(topic_id="t2", label="old_paused", expires_at=now - 5)]
        st.pending_question = "Old question?"
        st.context_expires_at = now - 1
        pruned = st.prune_expired(now=now)
        self.assertIn("current_topic", pruned)
        self.assertIn("paused_topics", pruned)
        self.assertIsNone(st.current_topic)
        self.assertEqual(st.paused_topics, [])
        self.assertIsNone(st.pending_question)

    # 18. ADV-08-01: Same-turn NL FORGET refreshes dialogue_state_block & avoids stale leak
    def test_18_same_turn_forget_refreshes_dialogue_state_block(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mem = MemoryStore(db_path=Path(td) / "adv08_01.db")
            scope = MemoryScope(user_id="u_s", profile_id="p_s", conversation_id="c_s")
            mem.set_consent(scope, allow_facts=True, allow_checkpoints=True)
            mem.set_memory("u_s", "p_s", "startup_name", "SecretZephyr991", require_consent=True, request_permission=True)
            pipe = ConversationalPipeline(user_id="u_s", profile_id="p_s", memory_store=mem)
            fake = _FakeOllamaClient(reply="Ok.")
            pipe._client = fake

            pipe.handle(ConversationRequest(
                message="Write an essay about SecretZephyr991 launch",
                user_id="u_s", profile_id="p_s", conversation_id="c_s", memory_consent=True,
            ))
            fake.calls.clear()
            r2 = pipe.handle(ConversationRequest(
                message="Please forget my startup name",
                user_id="u_s", profile_id="p_s", conversation_id="c_s", memory_consent=True,
            ))
            payload = str(fake.calls[0]["messages"])
            self.assertNotIn("SecretZephyr991", payload)
            self.assertNotIn("dialogue_state_commit:version_conflict", r2.warnings)
            self.assertEqual(mem.get_memories("u_s", "p_s", require_consent=True, request_permission=True), {})

    # 19. ADV-08-02 & ADV-08-03: Checkpoint expiration and falsy consent_version=0 rejected
    def test_19_checkpoint_expired_and_falsy_consent_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mem = MemoryStore(db_path=Path(td) / "adv08_02.db")
            scope = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            mem.set_consent(scope, allow_facts=True, allow_checkpoints=True)
            expired_payload = DialogueState(
                user_id="u1", profile_id="p1", conversation_id="c1",
                deletion_fence_version=0, consent_version=1,
                lifecycle=DialogueLifecycle.ACTIVE,
                pending_question="Old?",
                context_expires_at=time.time() - 600,
            ).to_checkpoint_dict()
            mem.save_checkpoint(scope, expired_payload, expected_fence_version=0, require_consent=True, request_permission=True)
            store = DialogueStateStore()
            res_exp = store.restore_authorized_checkpoint(
                mem, scope, live_deletion_fence=0, live_consent_version=1, request_permission=True
            )
            self.assertFalse(res_exp["ok"])
            self.assertEqual(res_exp["status"], "expired")

            zero_cv_payload = DialogueState(
                user_id="u1", profile_id="p1", conversation_id="c1",
                deletion_fence_version=0, consent_version=0,
                lifecycle=DialogueLifecycle.ACTIVE,
                context_expires_at=time.time() + 3600,
            ).to_checkpoint_dict()
            mem.save_checkpoint(scope, zero_cv_payload, expected_fence_version=0, require_consent=True, request_permission=True)
            res_cv = store.restore_authorized_checkpoint(
                mem, scope, live_deletion_fence=0, live_consent_version=3, request_permission=True
            )
            self.assertFalse(res_cv["ok"])
            self.assertEqual(res_cv["status"], "stale_consent")

    # 20. ADV-08-04: Nested task doc_ids and pending_clarification scrubbed on invalidation & restore
    def test_20_nested_task_doc_and_redaction_scrubbed(self) -> None:
        store = DialogueStateStore()
        s0 = store.get_state(user_id="u1", profile_id="p1", conversation_id="c1", active_doc_id="docA")
        r1 = store.commit_transition(
            TransitionProposal(transition=TransitionType.START_TASK, reason="t", task_objective="Summarize", doc_id="docA"),
            user_id="u1", profile_id="p1", conversation_id="c1",
            expected_state_version=s0.state_version, expected_deletion_fence=0, expected_consent_version=0,
            live_deletion_fence=0, live_consent_version=0,
        )
        store.commit_transition(
            TransitionProposal(transition=TransitionType.ASK_CLARIFICATION, reason="c", pending_clarification="Mention SecretOrg77?"),
            user_id="u1", profile_id="p1", conversation_id="c1",
            expected_state_version=r1.state.state_version, expected_deletion_fence=0, expected_consent_version=0,
            live_deletion_fence=0, live_consent_version=0,
        )
        store.invalidate_for_deletion("u1", "p1", new_fence_version=1, doc_id="docA", redaction_terms=("SecretOrg77",))
        st_after = store.get_state(user_id="u1", profile_id="p1", conversation_id="c1")
        self.assertIsNotNone(st_after.active_task)
        self.assertEqual(st_after.active_task.authorized_doc_ids, [])
        self.assertIsNone(st_after.active_task.pending_clarification)

    # 21. ADV-08-06: Unrelated info query during WAITING_FOR_USER not stuffed into user_input
    def test_21_unrelated_query_during_waiting_for_user(self) -> None:
        st_wait = DialogueState(
            user_id="u1", profile_id="p1", conversation_id="c1",
            lifecycle=DialogueLifecycle.ACTIVE,
            active_task=TaskState(task_id="t1", objective="Write an email", status=TaskStatus.WAITING_FOR_USER),
            pending_clarification="Who is the recipient?",
        )
        prop = classify_transition(st_wait, "Tell me about the history of the Roman Empire")
        self.assertNotEqual(prop.transition, TransitionType.ANSWER_CLARIFICATION)

    # 22. ADV-08-07: Cancel without active_task never destroys paused_tasks
    def test_22_cancel_without_active_task_preserves_paused_task(self) -> None:
        st_paused = DialogueState(
            user_id="u1", profile_id="p1", conversation_id="c1",
            lifecycle=DialogueLifecycle.INTERRUPTED,
            active_task=None,
            paused_tasks=[TaskState(task_id="t_p", objective="Paused draft", status=TaskStatus.PAUSED)],
        )
        res = apply_transition(st_paused, classify_transition(st_paused, "Cancel this task"))
        self.assertFalse(res.ok)
        self.assertEqual(res.status, "invalid_transition")
        self.assertEqual(len(res.state.paused_tasks), 1)

    # 23. ADV-08-08: DialogueStateStore enforces bounded LRU eviction
    def test_23_store_lru_eviction(self) -> None:
        store = DialogueStateStore(max_sessions=32)
        for i in range(60):
            store.get_state(user_id=f"u{i}", profile_id="p", conversation_id=f"c{i}")
        self.assertEqual(len(store._states), 32)


if __name__ == "__main__":
    unittest.main()

