"""Comprehensive unit & integration tests for Phase 15 context engineering."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import types
import unittest

from jvh.config import NUM_CTX, RAG_MAX_CONTEXT_TOKENS, RuntimeConfig
from jvh.context_budget import (
    ContextBudgetManager,
    ContextComponent,
    ContextComponentType,
    ContextPriority,
    TokenEstimator,
    allocate_document_evidence,
    build_static_prefix_cache_key,
    classify_context_mode,
    compress_text_extractive,
    select_relevant_history,
    select_relevant_memories,
)
from jvh.contracts import ConversationRequest
from jvh.memory import MemoryScope, MemoryStore


class _StubResp:
    def __init__(self, content: str = "Okay, noted.", prompt_eval_count: int = 120) -> None:
        self.message = types.SimpleNamespace(content=content)
        self.done_reason = "stop"
        self.prompt_eval_count = prompt_eval_count
        self.eval_count = 12
        self.eval_duration = 200_000_000


class _RecordingOllamaClient:
    def __init__(self, host: str = "http://localhost:11434", timeout: float = 90.0) -> None:
        self.calls: list[dict] = []
        self.on_chat = None

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        if self.on_chat is not None:
            self.on_chat(len(self.calls), kwargs)
        return _StubResp()


def _install_ollama_stub():
    prev = sys.modules.get("ollama")
    stub = types.SimpleNamespace(Client=_RecordingOllamaClient)
    sys.modules["ollama"] = stub
    return prev


def _restore_ollama_stub(prev):
    if prev is None:
        sys.modules.pop("ollama", None)
    else:
        sys.modules["ollama"] = prev


class TestContextBudgetModule(unittest.TestCase):
    def test_token_estimator_and_calibration(self):
        est = TokenEstimator()
        en_tok, src = est.count("Hello world, this is a simple test.")
        hi_tok, _ = est.count("नमस्ते दुनिया, यह एक सरल परीक्षण है।")
        self.assertEqual(src, "estimated")
        self.assertGreater(en_tok, 0)
        self.assertGreater(hi_tok, en_tok)  # Devanagari conservatively costs more

        est.record_runtime_observation(100, 140)
        self.assertEqual(est.source_label, "runtime_calibrated")
        self.assertGreater(est.calibration_factor, 1.0)
        self.assertGreaterEqual(est.recommended_safety_margin(), 64)

        meas_est = TokenEstimator(tokenizer_fn=lambda s: len(s.split()))
        c, m_src = meas_est.count("one two three")
        self.assertEqual(c, 3)
        self.assertEqual(m_src, "measured_tokenizer")

    def test_budget_manager_output_and_template_reservation(self):
        mgr = ContextBudgetManager()
        info = mgr.compute_available_input_budget(num_ctx=4096, num_predict=512, msg_count=4, think=False)
        self.assertLess(info["available_input_tokens"], 4096 - 512)
        self.assertGreater(info["template_overhead_tokens"], 0)
        self.assertGreater(info["safety_margin_tokens"], 0)

        info_think = mgr.compute_available_input_budget(num_ctx=4096, num_predict=512, msg_count=4, think=True)
        self.assertGreater(info_think["thinking_reservation_tokens"], 0)
        self.assertLess(info_think["available_input_tokens"], info["available_input_tokens"])

    def test_component_priority_and_dependencies_and_overflow(self):
        mgr = ContextBudgetManager()
        comps = [
            ContextComponent("pol", ContextComponentType.MANDATORY_POLICY, "Mandatory rules.", "spec", required=True, priority=ContextPriority.MANDATORY, token_cost=50),
            ContextComponent("usr", ContextComponentType.CURRENT_USER_MESSAGE, "Help me.", "user", required=True, priority=ContextPriority.CRITICAL_TASK, token_cost=20),
            ContextComponent("ev", ContextComponentType.DOCUMENT_EVIDENCE, "Important page.", "book:p1", required=False, priority=ContextPriority.ESSENTIAL_EVIDENCE, token_cost=120),
            ContextComponent("bg", ContextComponentType.RECENT_HISTORY, "Old chat.", "hist:0", required=False, priority=ContextPriority.OPTIONAL_BACKGROUND, token_cost=400),
            ContextComponent("dep", ContextComponentType.TOOL_RESULT, "Needs bg.", "tool", required=False, priority=ContextPriority.CONTEXTUAL_ANCHOR, token_cost=10, dependencies=("bg",)),
        ]
        kept, bd = mgr.plan_components(comps, num_ctx=512, num_predict=128, safety_margin=32)
        kept_ids = {c.component_id for c in kept}
        self.assertIn("pol", kept_ids)
        self.assertIn("usr", kept_ids)
        self.assertIn("ev", kept_ids)
        self.assertNotIn("bg", kept_ids)
        self.assertNotIn("dep", kept_ids)  # dependency dropped -> dependent dropped
        self.assertFalse(bd.overflow_detected)

        # Required writing source exceeding budget flags overflow honestly
        big_src = ContextComponent("src", ContextComponentType.WRITING_SOURCE, "word " * 2000, "user", required=True, priority=ContextPriority.CRITICAL_TASK, token_cost=2500)
        _kept2, bd2 = mgr.plan_components([comps[0], comps[1], big_src], num_ctx=1024, num_predict=256)
        self.assertTrue(bd2.overflow_detected)
        self.assertEqual(bd2.overflow_reason, "required_writing_source_exceeds_budget")

    def test_paired_history_selection_keeps_early_instruction_and_dedups(self):
        hist = [
            {"role": "assistant", "content": "Orphan leading assistant message"},
            {"role": "user", "content": "Always respond in concise bullets and mention OMEGA-42."},
            {"role": "assistant", "content": "Got it, I will use bullets and mention OMEGA-42."},
            {"role": "user", "content": "Random trivia about oceans " * 30},
            {"role": "assistant", "content": "Oceans are vast and deep " * 30},
            {"role": "user", "content": "Duplicate question"},
            {"role": "assistant", "content": "Duplicate answer"},
            {"role": "user", "content": "Duplicate question"},
            {"role": "assistant", "content": "Duplicate answer"},
        ]
        kept, meta = select_relevant_history(
            hist,
            "Explain indexing now.",
            budget_tokens=240,
            context_mode="general",
            enable_dedup=True,
        )
        self.assertGreater(meta["deduped_pairs"], 0)
        self.assertEqual(len(kept) % 2, 0)  # zero half-turns
        self.assertEqual(kept[0]["role"], "user")
        combined = "\n".join(m["content"] for m in kept)
        self.assertIn("OMEGA-42", combined)

    def test_memory_selection_blocks_irrelevant_and_external_drafts(self):
        mems = {
            "name": "Riya",
            "salary": "PRIVATE_99999",
            "city": "Jaipur",
            "project": "JVH-Context",
        }
        greet_sel, greet_drop = select_relevant_memories(mems, "Hi!", context_mode="greeting")
        self.assertEqual(greet_sel, {})
        self.assertEqual(greet_drop, 4)

        ext_sel, _ = select_relevant_memories(
            mems, "Polish my client email about JVH-Context", context_mode="grammar_correction", is_external_draft=True
        )
        self.assertEqual(ext_sel, {})

        rel_sel, _ = select_relevant_memories(mems, "Help me review JVH-Context", context_mode="general")
        self.assertIn("project", rel_sel)
        self.assertNotIn("salary", rel_sel)

    def test_evidence_allocation_diversity_and_rag_cap(self):
        hits = [
            {"page": 10, "doc_id": "d1", "score": 0.60, "bm25_score": 5.0, "text": "Primary hit on page 10 about caching latency. " * 25},
            {"page": 10, "doc_id": "d1", "score": 0.59, "bm25_score": 4.9, "text": "Same page duplicate hit about caching latency. " * 25},
            {"page": 25, "doc_id": "d1", "score": 0.54, "bm25_score": 5.5, "text": "Secondary hit on page 25 about memory limits. " * 12},
            {"page": 40, "doc_id": "d1", "score": 0.48, "bm25_score": 4.5, "text": "Tertiary hit on page 40 about fallback rules. " * 12},
        ]
        kept, meta = allocate_document_evidence(hits, "caching latency memory limits fallback", budget_tokens=2000, max_rag_tokens=RAG_MAX_CONTEXT_TOKENS)
        pages = [h["page"] for h in kept]
        self.assertIn(10, pages)
        self.assertIn(25, pages)
        self.assertIn(40, pages)
        self.assertLessEqual(meta["tokens_used"], RAG_MAX_CONTEXT_TOKENS)
        self.assertTrue(meta["reordered"])

    def test_extractive_compression_preserves_protected_facts(self):
        text = (
            "It was a really nice day with lots of fluff words and nothing important happening at all. "
            "In March 2025, Priya agreed not to delete 42 production records. "
            "Everyone enjoyed chatting loosely about weather and snacks in the lounge. "
            "The office smelled like fresh coffee and warm bread all afternoon long."
        )
        compressed, did_c = compress_text_extractive(text, target_tokens=25)
        self.assertTrue(did_c)
        self.assertIn("2025", compressed)
        self.assertIn("Priya", compressed)
        self.assertIn("not", compressed)
        self.assertIn("42", compressed)

    def test_static_prefix_cache_key_isolation(self):
        k1 = build_static_prefix_cache_key(model_name="qwen3:1.7b", num_ctx=4096, context_mode="general", static_policy_text="Rule A")
        k2 = build_static_prefix_cache_key(model_name="qwen3:1.7b", num_ctx=4096, context_mode="general", static_policy_text="Rule A")
        k3 = build_static_prefix_cache_key(model_name="qwen3:1.7b", num_ctx=4096, context_mode="greeting", static_policy_text="Rule A")
        self.assertEqual(k1, k2)
        self.assertNotEqual(k1, k3)

    def test_classify_context_mode(self):
        self.assertEqual(classify_context_mode("greeting"), "greeting")
        self.assertEqual(classify_context_mode("deterministic_tool"), "deterministic_tool")
        self.assertEqual(classify_context_mode("memory_command"), "memory_operation")
        self.assertEqual(classify_context_mode("emotional_grief"), "emotional")
        self.assertEqual(classify_context_mode("book_question"), "document_qa")
        self.assertEqual(classify_context_mode("casual", is_retry=True), "corrective_retry")


class TestPipelinePhase15Integration(unittest.TestCase):
    def test_pipeline_overflow_does_not_silently_truncate_writing_source(self):
        prev = _install_ollama_stub()
        try:
            import importlib
            import jvh.pipeline as pipe_mod
            importlib.reload(pipe_mod)
            with tempfile.TemporaryDirectory() as tmp:
                store = MemoryStore(Path(tmp) / "mem.db")
                cfg = RuntimeConfig(model_name="qwen3:1.7b", num_ctx=512)
                pipe = pipe_mod.ConversationalPipeline(config=cfg, memory_store=store)
                huge_src = "This is a long paragraph that must never be silently truncated. " * 120
                req = ConversationRequest(
                    message=f'Fix grammar only: "{huge_src}"',
                    user_id="u_p15",
                    profile_id="p_p15",
                    conversation_id="c_p15",
                )
                resp = pipe.handle(req)
                self.assertTrue(any("context_budget_overflow" in w for w in resp.warnings))
                self.assertEqual(len(pipe._client.calls), 0)
                self.assertTrue(resp.metrics["context_budget"]["overflow_detected"])
        finally:
            _restore_ollama_stub(prev)

    def test_pipeline_greeting_drops_irrelevant_memory_and_calibrates_estimator(self):
        prev = _install_ollama_stub()
        try:
            import importlib
            import jvh.pipeline as pipe_mod
            importlib.reload(pipe_mod)
            with tempfile.TemporaryDirectory() as tmp:
                store = MemoryStore(Path(tmp) / "mem.db")
                scope = MemoryScope(user_id="u_p15g", profile_id="p_p15g", conversation_id="c_p15g")
                store.set_consent(scope, allow_facts=True, allow_messages=False, allow_checkpoints=False)
                store.set_memory("u_p15g", "p_p15g", "salary", "SYNTH_SECRET_777", conversation_id="c_p15g")
                pipe = pipe_mod.ConversationalPipeline(
                    config=RuntimeConfig(model_name="qwen3:1.7b", num_ctx=NUM_CTX),
                    memory_store=store,
                )
                resp = pipe.handle(
                    ConversationRequest(
                        message="Hi!",
                        user_id="u_p15g",
                        profile_id="p_p15g",
                        conversation_id="c_p15g",
                        memory_consent=True,
                    )
                )
                payload = str(pipe._client.calls[0]["messages"])
                self.assertNotIn("SYNTH_SECRET_777", payload)
                self.assertEqual(resp.metrics["context_budget"]["memories_kept"], 0)
                self.assertEqual(pipe.budget_manager.estimator.source_label, "runtime_calibrated")
        finally:
            _restore_ollama_stub(prev)


if __name__ == "__main__":
    unittest.main()
