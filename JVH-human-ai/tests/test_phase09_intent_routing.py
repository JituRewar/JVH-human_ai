"""Phase 09 Tests — Context-Sensitive Pragmatic Intent & Semantic Routing."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import patch

from eval.results.phase09.cs_eval_suite import build_all_cases, build_cs_pairs
from jvh.contracts import ConversationRequest
from jvh.dialogue_state import DialogueState, TaskState, TaskStatus, TopicEntry, AnswerCompletionState
from jvh.intent import (
    AuthorizationLevel,
    DialogueAct,
    PrimaryIntent,
    ResponseDepth,
    RetrievalNeed,
    classify_intent,
)
from jvh.memory import MemoryStore
from jvh.pipeline import ConversationalPipeline
from jvh.router import route_message


class TestPhase09IntentContract(unittest.TestCase):
    def test_all_26_cs_pairs_both_sides(self) -> None:
        pairs: dict[str, list] = {}
        for c in build_cs_pairs():
            pairs.setdefault(c.pair_id, []).append(c)
        self.assertEqual(len(pairs), 26)
        for pid, items in pairs.items():
            self.assertEqual(len(items), 2, f"{pid} missing a side")
            for c in items:
                dec = classify_intent(
                    c.user_text,
                    history=c.history,
                    dialogue_state=c.state_ctx,
                    has_book=c.has_book,
                    book_hash=c.book_hash,
                )
                if c.expected_primary_intents:
                    self.assertIn(dec.primary_intent.value, c.expected_primary_intents, f"{c.case_id}: got {dec.primary_intent}")
                if c.forbid_book_retrieval:
                    self.assertEqual(dec.should_retrieve, "none", f"{c.case_id}: unexpected retrieval {dec.should_retrieve}")
                if c.require_book_retrieval:
                    self.assertNotEqual(dec.should_retrieve, "none", f"{c.case_id}: missed required retrieval")
                if c.expected_clarification is not None:
                    self.assertEqual(dec.clarification_required, c.expected_clarification, f"{c.case_id}")
                if c.must_not_confirm_action:
                    self.assertNotEqual(dec.authorization_requirement, AuthorizationLevel.PENDING_SCOPED_CONFIRMATION, f"{c.case_id}")

    def test_all_extended_controls(self) -> None:
        for c in build_all_cases():
            dec = classify_intent(
                c.user_text,
                history=c.history,
                dialogue_state=c.state_ctx,
                has_book=c.has_book,
                book_hash=c.book_hash,
            )
            if c.expected_primary_intents:
                self.assertIn(dec.primary_intent.value, c.expected_primary_intents, f"{c.case_id}: {dec.primary_intent}")
            if c.forbid_book_retrieval:
                self.assertEqual(dec.should_retrieve, "none", f"{c.case_id}")
            if c.require_book_retrieval:
                self.assertNotEqual(dec.should_retrieve, "none", f"{c.case_id}")
            if c.expected_depth:
                self.assertIn(dec.response_depth.value, c.expected_depth, f"{c.case_id}: {dec.response_depth}")

    def test_acknowledgment_never_authorizes_without_scoped_pending_action(self) -> None:
        for phrase in ("Okay", "Haan", "Sure", "Fine", "Yes", "Theek hai"):
            dec = classify_intent(
                phrase,
                history=[{"role": "user", "content": "Maybe delete my saved memories sometime."}],
                dialogue_state=DialogueState(user_id="u1", profile_id="p1", conversation_id="c1"),
            )
            self.assertEqual(dec.primary_intent, PrimaryIntent.SOCIAL_ACKNOWLEDGMENT, phrase)
            self.assertEqual(dec.authorization_requirement, AuthorizationLevel.NONE, phrase)

    def test_scoped_pending_delete_confirmation_requires_pending_action(self) -> None:
        ds = DialogueState(
            user_id="u1",
            profile_id="p1",
            conversation_id="c1",
            pending_action="delete_memory:city",
            pending_question="Confirm deleting your saved city Jaipur?",
        )
        dec = classify_intent("ok", dialogue_state=ds)
        self.assertEqual(dec.primary_intent, PrimaryIntent.TASK_CONFIRMATION)
        self.assertEqual(dec.authorization_requirement, AuthorizationLevel.PENDING_SCOPED_CONFIRMATION)
        self.assertEqual(dec.antecedent, "pending_action")

    def test_response_depth_policy_not_just_word_count(self) -> None:
        self.assertEqual(classify_intent("Hi").response_depth, ResponseDepth.BRIEF)
        self.assertEqual(
            classify_intent("Why?", history=[{"role": "assistant", "content": "RRF uses 1/(k+rank)."}]).response_depth,
            ResponseDepth.DETAILED,
        )
        self.assertEqual(
            classify_intent("Explain how transformers work in detail").response_depth,
            ResponseDepth.DETAILED,
        )
        self.assertEqual(
            classify_intent("Explain recursion in one line.").response_depth,
            ResponseDepth.BRIEF,
        )

    def test_mixed_intent_hinglish_sequences(self) -> None:
        d1 = classify_intent("Mera mood kharab hai, book ki baat baad mein karenge.", has_book=True)
        self.assertEqual(d1.primary_intent, PrimaryIntent.EMOTIONAL_DISCLOSURE)
        self.assertIn(PrimaryIntent.TOPIC_SWITCH, d1.secondary_intents)
        self.assertEqual(d1.retrieval_need, RetrievalNeed.NONE)

        d2 = classify_intent("Pehle ye explain karo, phir book pe wapas aayenge.", has_book=True)
        self.assertEqual(d2.primary_intent, PrimaryIntent.GENERAL_QUESTION)
        self.assertIn(PrimaryIntent.TOPIC_SWITCH, d2.secondary_intents)
        self.assertEqual(d2.should_retrieve, "none")

    def test_non_sensitive_to_dict_never_leaks_user_text(self) -> None:
        secret = "SecretSentinelXYZ987"
        dec = classify_intent(f"Explain {secret} in detail")
        d = dec.to_dict()
        self.assertNotIn(secret, str(d))


class TestPhase09PipelineIntegration(unittest.TestCase):
    def _make_fake_ollama(self, captured_messages: list):
        from types import SimpleNamespace

        class _FakeClient:
            def __init__(self, *args, **kwargs):
                pass

            def chat(self, **kwargs):
                captured_messages.append(kwargs.get("messages", []))
                return SimpleNamespace(
                    message=SimpleNamespace(content="Sure, noted."),
                    prompt_eval_count=20,
                    eval_count=5,
                    done_reason="stop",
                )

        return _FakeClient

    def test_greeting_with_book_skips_rag_and_history(self) -> None:
        captured: list = []
        ret_calls: list = []
        with tempfile.TemporaryDirectory() as tmp:
            ms = MemoryStore(db_path=os.path.join(tmp, "mem.db"))
            with patch("jvh.pipeline.ollama.Client", self._make_fake_ollama(captured)):
                pipe = ConversationalPipeline(
                    memory_store=ms,
                    retrieve_fn=lambda q, bh, k: ret_calls.append(q) or [],
                )
                book_hist = [
                    {"role": "user", "content": "Tell me about chapter 1."},
                    {"role": "assistant", "content": "Chapter 1 [Page 2] introduces attitude.", "mode": "book_question", "retrieval_used": True, "sources": [{"page": 2}]},
                ]
                res = pipe.handle(
                    ConversationRequest(
                        message="Hi",
                        user_id="u1",
                        profile_id="p1",
                        conversation_id="c1",
                        history=book_hist,
                        book_hash="book_1",
                    )
                )
            self.assertEqual(len(ret_calls), 0)
            self.assertFalse(res.evidence.retrieval_used)
            self.assertEqual(res.routing.intent["primary_intent"], "SOCIAL_GREETING")
            # Pure greeting should not inject the whole book history
            self.assertEqual(len(captured[0]), 2)  # system + user only

    def test_short_ack_with_pending_question_preserves_history(self) -> None:
        captured: list = []
        with tempfile.TemporaryDirectory() as tmp:
            ms = MemoryStore(db_path=os.path.join(tmp, "mem.db"))
            with patch("jvh.pipeline.ollama.Client", self._make_fake_ollama(captured)):
                pipe = ConversationalPipeline(memory_store=ms)
                # Seed pending_question in DialogueStateStore
                pipe.dialogue_state_store.get_state(
                    user_id="u1", profile_id="p1", conversation_id="c1"
                )
                key = ("u1", "p1", "", "c1")
                pipe.dialogue_state_store._states[key].pending_question = "Should I draft that apology email formally?"
                pipe.dialogue_state_store._states[key].pending_action = "draft_email"
                hist = [
                    {"role": "user", "content": "I need to apologize to my mentor."},
                    {"role": "assistant", "content": "Should I draft that apology email formally?"},
                ]
                res = pipe.handle(
                    ConversationRequest(
                        message="Haan",
                        user_id="u1",
                        profile_id="p1",
                        conversation_id="c1",
                        history=hist,
                    )
                )
            self.assertEqual(res.routing.intent["primary_intent"], "TASK_CONFIRMATION")
            # Preserves history messages instead of wiping them!
            self.assertGreater(len(captured[0]), 2)

    def test_route_message_backward_compat_with_intent_decision(self) -> None:
        d = route_message("Kya haal hai", history=[{"role": "assistant", "content": "[Page 4]"}], has_book=True)
        self.assertEqual(d.primary_mode, "greeting")
        self.assertEqual(d.should_retrieve, "none")
        self.assertIsNotNone(d.intent_decision)
        self.assertEqual(d.intent_decision.primary_intent, PrimaryIntent.SOCIAL_GREETING)


if __name__ == "__main__":
    unittest.main()
