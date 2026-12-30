"""Phase 02 regression & integration tests for JVH's unified execution pipeline."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jvh.config import (
    ModelCapabilities,
    RuntimeConfig,
    RuntimeConfigError,
    get_runtime_config,
)
from jvh.contracts import ConversationRequest, ConversationResponse
from jvh.doctor import run_doctor
from jvh.memory import MemoryStore
from jvh.pipeline import ConversationalPipeline
import rag


def _fake_ollama_resp(content: str, done_reason: str = "stop") -> SimpleNamespace:
    return SimpleNamespace(
        message=SimpleNamespace(content=content),
        done_reason=done_reason,
        prompt_eval_count=20,
        eval_count=10,
        eval_duration=500_000_000,
    )


class TestUnifiedPipelinePhase02(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test_memory.db"
        self.memory = MemoryStore(db_path=self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _make_pipe(self, *, chat_fn=None, retrieve_fn=None, metadata_fn=None, config=None, caps=None) -> ConversationalPipeline:
        pipe = ConversationalPipeline(
            config=config,
            capabilities=caps,
            memory_store=self.memory,
            retrieve_fn=retrieve_fn or (lambda bh, q, k: [{"page": 7, "text": "Pierre visited Moscow.", "score": 0.03, "dense_score": 0.65}]),
            metadata_fn=metadata_fn or (lambda bh, q: f"Metadata for {bh}: 100 pages."),
        )
        if chat_fn is not None:
            pipe._client = SimpleNamespace(chat=chat_fn)
        else:
            pipe._client = SimpleNamespace(chat=lambda **kw: _fake_ollama_resp("Hello there!"))
        return pipe

    def test_single_routing_decision_per_request(self) -> None:
        pipe = self._make_pipe()
        with patch("jvh.pipeline.route_message", wraps=__import__("jvh.router", fromlist=["route_message"]).route_message) as spy:
            req = ConversationRequest(
                message="Explain what the author means in chapter 1",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                book_hash="hash_abc",
                book_name="sample.pdf",
                interaction_mode="pdf",
            )
            resp = pipe.handle(req)
        self.assertIsInstance(resp, ConversationResponse)
        self.assertEqual(spy.call_count, 1)
        self.assertIsNotNone(resp.routing)
        self.assertEqual(resp.evidence.book_hash, "hash_abc")

    def test_identity_scope_and_consent_propagation(self) -> None:
        pipe = self._make_pipe()
        req = ConversationRequest(
            message="Hi",
            user_id="alice",
            profile_id="work",
            conversation_id="conv_99",
            memory_consent=True,
            interaction_mode="chat",
            book_hash=None,
        )
        resp = pipe.handle(req)
        self.assertEqual(resp.user_id, "alice")
        self.assertEqual(resp.profile_id, "work")
        self.assertEqual(resp.conversation_id, "conv_99")
        self.assertTrue(resp.memory_consent)
        self.assertEqual(resp.interaction_mode, "chat")
        d = resp.to_dict()
        self.assertEqual(d["user_id"], "alice")
        self.assertEqual(d["profile_id"], "work")
        self.assertEqual(d["conversation_id"], "conv_99")
        self.assertTrue(d["memory_consent"])

    def test_user_memory_isolation_across_requests(self) -> None:
        from jvh.memory import MemoryScope

        pipe = self._make_pipe()
        pipe.memory.set_consent(MemoryScope("u_alice", "p1"), allow_facts=True)
        pipe.memory.set_consent(MemoryScope("u_bob", "p1"), allow_facts=True)
        pipe.handle(ConversationRequest(message="/remember city=Jaipur", user_id="u_alice", profile_id="p1", memory_consent=True))
        pipe.handle(ConversationRequest(message="/remember city=Delhi", user_id="u_bob", profile_id="p1", memory_consent=True))

        r_alice = pipe.handle(ConversationRequest(message="/memories", user_id="u_alice", profile_id="p1", memory_consent=True))
        r_bob = pipe.handle(ConversationRequest(message="/memories", user_id="u_bob", profile_id="p1", memory_consent=True))
        self.assertIn("Jaipur", r_alice.answer)
        self.assertNotIn("Delhi", r_alice.answer)
        self.assertIn("Delhi", r_bob.answer)
        self.assertNotIn("Jaipur", r_bob.answer)

    def test_pdf_metadata_routed_inside_pipeline(self) -> None:
        called = {}

        def fake_meta(bh: str, q: str) -> str:
            called["bh"] = bh
            called["q"] = q
            return "Fake PDF has 42 indexed pages."

        pipe = self._make_pipe(metadata_fn=fake_meta)
        resp = pipe.handle(
            ConversationRequest(
                message="How many pages are in this PDF?",
                book_hash="doc_42",
                interaction_mode="pdf",
            )
        )
        self.assertEqual(resp.mode, "document_metadata")
        self.assertEqual(resp.answer, "Fake PDF has 42 indexed pages.")
        self.assertEqual(called["bh"], "doc_42")
        self.assertFalse(resp.evidence.retrieval_used)

    def test_writing_coach_prompt_injected_even_with_pdf(self) -> None:
        captured: dict = {}

        def fake_chat(**kw):
            captured["messages"] = kw["messages"]
            return _fake_ollama_resp("Tell me more about what motivates this character.")

        pipe = self._make_pipe(chat_fn=fake_chat)
        resp = pipe.handle(
            ConversationRequest(
                message="Help me think through my protagonist's motivation",
                book_hash="doc_1",
                interaction_mode="writing_coach",
                writing_coach=True,
            )
        )
        sys_msg = captured["messages"][0]["content"]
        self.assertIn("Guided Writing Coach", sys_msg)
        self.assertEqual(resp.interaction_mode, "writing_coach")

    def test_deterministic_tool_path(self) -> None:
        pipe = self._make_pipe()
        resp = pipe.handle(ConversationRequest(message="What is 15 * 4 + 2?"))
        self.assertEqual(resp.mode, "deterministic_tool")
        self.assertEqual(resp.answer, "62")
        self.assertEqual(resp.tool, "math_eval")

    def test_invalid_request_rejected(self) -> None:
        pipe = self._make_pipe()
        with self.assertRaises(ValueError):
            pipe.handle(ConversationRequest(message="Hi", top_k=0))
        with self.assertRaises(ValueError):
            pipe.handle(ConversationRequest(message="Hi", interaction_mode="invalid_mode"))
        with self.assertRaises(ValueError):
            pipe.handle(ConversationRequest(message="Hi", user_id="   "))

    def test_invalid_runtime_config_rejected_at_init(self) -> None:
        with self.assertRaises(RuntimeConfigError):
            ConversationalPipeline(
                config=RuntimeConfig(num_ctx=99999, repeat_penalty=0.0, request_timeout_s=-5.0),
                memory_store=self.memory,
            )

    def test_invalid_bool_env_raises(self) -> None:
        with patch.dict(os.environ, {"JVH_THINK": "maybe"}):
            with self.assertRaises(RuntimeConfigError):
                get_runtime_config()

    def test_timeout_and_unavailable_error_handling(self) -> None:
        def raise_timeout(**kw):
            raise TimeoutError("request timed out after 90s")

        def raise_conn(**kw):
            raise ConnectionError("connection refused")

        p_to = self._make_pipe(chat_fn=raise_timeout)
        r_to = p_to.handle(ConversationRequest(message="Hi"))
        self.assertIn("timed out", r_to.answer.lower())
        self.assertTrue(any(w.startswith("ollama_timeout:") for w in r_to.warnings))

        p_conn = self._make_pipe(chat_fn=raise_conn)
        r_conn = p_conn.handle(ConversationRequest(message="Hi"))
        self.assertIn("unable to reach ollama", r_conn.answer.lower())
        self.assertTrue(any(w.startswith("ollama_unavailable:") for w in r_conn.warnings))

    def test_selective_thinking_flag_wired(self) -> None:
        seen_think: list[bool | None] = []

        def fake_chat(**kw):
            seen_think.append(kw.get("think"))
            return _fake_ollama_resp("Answer.")

        caps = ModelCapabilities(model_name="qwen3:1.7b", installed=True, supports_thinking=True)
        cfg = RuntimeConfig(think_default=False, enable_selective_thinking=True)
        pipe = self._make_pipe(chat_fn=fake_chat, config=cfg, caps=caps)

        pipe.handle(ConversationRequest(message="Hi"))
        pipe.handle(ConversationRequest(message="Explain Python recursion and algorithm complexity"))
        self.assertEqual(seen_think[0], False)
        self.assertEqual(seen_think[1], True)

    def test_legacy_rag_wrappers_delegate_to_unified_pipeline(self) -> None:
        pipe = self._make_pipe()
        with patch.object(rag, "_get_pipeline", return_value=pipe):
            r1 = rag.chat_general("Hi", state="ignored_state", memory="ignored_mem", user_id="u_leg", memory_consent=True)
            r2 = rag.ask_book("doc_9", "What happened in chapter 1?", state="ignored_state", memory="ignored_mem", user_id="u_leg", writing_coach=True)
        self.assertEqual(r1["user_id"], "u_leg")
        self.assertTrue(r1["memory_consent"])
        self.assertEqual(r2["book_hash"], "doc_9")
        self.assertEqual(r2["interaction_mode"], "writing_coach")

    def test_app_py_has_no_duplicate_legacy_routing_and_clears_on_chat_pdf_switch(self) -> None:
        root = Path(__file__).resolve().parent.parent
        app_src = (root / "app.py").read_text(encoding="utf-8")
        self.assertNotIn("from conversation_style import", app_src)
        self.assertNotIn("from multilingual import", app_src)
        self.assertIn("from jvh.contracts import ConversationRequest", app_src)
        self.assertIn("handle_request(req)", app_src)
        chat_upload_block = app_src.split("# 1. Handle direct PDF upload")[1].split("if not raw_text:")[0]
        self.assertIn('st.session_state["messages"] = []', chat_upload_block)

    def test_doctor_offline_runs_cleanly(self) -> None:
        report = run_doctor(offline=True)
        self.assertTrue(report["ok"], f"Doctor failed: {report['errors']}")
        self.assertTrue(report["dependencies"]["core"]["ollama"])


if __name__ == "__main__":
    unittest.main()

