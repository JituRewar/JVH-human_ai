"""Phase 01 regression tests for authoritative runtime config & capability validation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from jvh.config import (
    MODEL_NAME,
    NUM_CTX,
    OLLAMA_HOST,
    ModelCapabilities,
    RuntimeConfig,
    RuntimeConfigError,
    build_chat_options,
    get_runtime_config,
    probe_ollama_runtime,
    validate_ollama_host,
    validate_runtime_config,
)
from jvh.memory import MemoryStore
from jvh.pipeline import ConversationalPipeline


class TestRuntimeConfigValidation(unittest.TestCase):
    def test_invalid_ollama_endpoint(self) -> None:
        self.assertIsNotNone(validate_ollama_host(""))
        self.assertIsNotNone(validate_ollama_host("localhost:11434"))
        self.assertIsNotNone(validate_ollama_host("ftp://localhost:11434"))
        self.assertIsNone(validate_ollama_host("http://localhost:11434"))
        self.assertIsNone(validate_ollama_host("https://ollama.local:11434"))

        with self.assertRaises(RuntimeConfigError):
            ConversationalPipeline(ollama_host="bad-endpoint-no-scheme")

    def test_missing_model_probe_and_pipeline_failure(self) -> None:
        fake_client = MagicMock()
        fake_client.list.return_value = SimpleNamespace(
            models=[SimpleNamespace(model="other:1b", digest="abc123def456", size=500)]
        )
        caps = probe_ollama_runtime(fake_client, "missing-model:7b")
        self.assertFalse(caps.installed)
        self.assertIn("not found", caps.error)

        ok, errors, _warnings = validate_runtime_config(
            RuntimeConfig(model_name="missing-model:7b"),
            caps,
        )
        self.assertFalse(ok)
        self.assertTrue(any("not installed" in e for e in errors))

        with tempfile.TemporaryDirectory() as tmp:
            pipe = ConversationalPipeline(
                model="missing-model:7b",
                memory_store=MemoryStore(db_path=Path(tmp) / "mem.db"),
            )
            pipe._client = MagicMock()
            pipe._client.chat.side_effect = Exception("model 'missing-model:7b' not found, try pulling it first (status code: 404)")
            res = pipe.respond("Hello")
            self.assertIn("not available", res["answer"])
            self.assertTrue(any(w.startswith("model_not_found:") for w in res["warnings"]))
            self.assertEqual(res["metrics"]["done_reason"], "error")

    def test_unsupported_thinking_mode_rejected(self) -> None:
        caps_no_think = ModelCapabilities(
            model_name="plain:3b",
            installed=True,
            context_length=8192,
            supports_thinking=False,
        )
        cfg = RuntimeConfig(model_name="plain:3b", think_default=True)
        ok, errors, _ = validate_runtime_config(cfg, caps_no_think)
        self.assertFalse(ok)
        self.assertTrue(any("thinking" in e.lower() for e in errors))

        with tempfile.TemporaryDirectory() as tmp:
            pipe = ConversationalPipeline(
                model="plain:3b",
                capabilities=caps_no_think,
                memory_store=MemoryStore(db_path=Path(tmp) / "mem.db"),
            )
            pipe._client = MagicMock()
            with self.assertRaises(RuntimeConfigError):
                pipe.respond("Solve 2+2? Explain why.", think=True)

            # When think=False on non-thinking model, `think` kwarg must NOT be sent
            pipe._client.chat.return_value = SimpleNamespace(
                message=SimpleNamespace(content="Hi there."),
                done_reason="stop",
                prompt_eval_count=20,
                eval_count=5,
                eval_duration=100_000_000,
            )
            pipe.respond("Hello", think=False)
            sent_kwargs = pipe._client.chat.call_args.kwargs
            self.assertNotIn("think", sent_kwargs)

    def test_conflicting_configuration_and_safe_limits(self) -> None:
        caps = ModelCapabilities(
            model_name="qwen3:1.7b",
            installed=True,
            size_bytes=14 * 1024**3,  # Simulate huge 14 GiB model
            context_length=4096,
            supports_thinking=True,
        )
        bad_cfg = RuntimeConfig(
            model_name="qwen3:1.7b",
            num_ctx=8192,  # Exceeds caps.context_length
            request_timeout_s=-1.0,
            repeat_penalty=0.0,
            top_p=1.5,
            top_k=0,
        )
        ok, errors, warnings = validate_runtime_config(bad_cfg, caps, available_ram_mb=8500.0)
        self.assertFalse(ok)
        self.assertTrue(any("context_length" in e for e in errors))
        self.assertTrue(any("request_timeout_s" in e for e in errors))
        self.assertTrue(any("repeat_penalty" in e for e in errors))
        self.assertTrue(any("top_p" in e for e in errors))
        self.assertTrue(any("top_k" in e for e in errors))
        self.assertTrue(any("Tight RAM headroom" in w for w in warnings))

        huge_ctx_cfg = RuntimeConfig(num_ctx=65536)
        ok2, errors2, _ = validate_runtime_config(huge_ctx_cfg)
        self.assertFalse(ok2)
        self.assertTrue(any("safe host limit" in e for e in errors2))

    def test_generation_stopping_behavior(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pipe = ConversationalPipeline(memory_store=MemoryStore(db_path=Path(tmp) / "mem.db"))
            pipe._client = MagicMock()
            pipe._client.chat.return_value = SimpleNamespace(
                message=SimpleNamespace(content="Partial answer cut off"),
                done_reason="length",
                prompt_eval_count=30,
                eval_count=64,
                eval_duration=2_000_000_000,
            )
            res = pipe.respond("Hi")
            self.assertTrue(res["truncated"])
            self.assertEqual(res["metrics"]["done_reason"], "length")
            self.assertAlmostEqual(res["metrics"]["tok_s"], 32.0, places=1)

            pipe._client.chat.return_value = SimpleNamespace(
                message=SimpleNamespace(content="Complete answer."),
                done_reason="stop",
                prompt_eval_count=30,
                eval_count=4,
                eval_duration=100_000_000,
            )
            res2 = pipe.respond("Hi")
            self.assertFalse(res2["truncated"])
            self.assertEqual(res2["metrics"]["done_reason"], "stop")

    def test_runtime_configuration_parity(self) -> None:
        cfg = get_runtime_config()
        self.assertEqual(cfg.model_name, MODEL_NAME)
        self.assertEqual(cfg.ollama_host, OLLAMA_HOST)
        self.assertEqual(cfg.num_ctx, NUM_CTX)
        self.assertFalse(cfg.think_default)

        opts = build_chat_options("greeting", cfg)
        self.assertEqual(opts["num_ctx"], cfg.num_ctx)
        self.assertEqual(opts["repeat_penalty"], cfg.repeat_penalty)
        self.assertEqual(opts["repeat_last_n"], cfg.repeat_last_n)
        self.assertEqual(opts["num_predict"], cfg.mode_budgets["greeting"][0])

        import rag
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            temp_store = MemoryStore(db_path=Path(tmp) / "parity_mem.db")
            old_singleton = rag._PIPELINE_SINGLETON
            rag._PIPELINE_SINGLETON = None
            try:
                with patch("jvh.pipeline.MemoryStore", return_value=temp_store):
                    rag_pipe = rag._get_pipeline()
                self.assertEqual(rag_pipe.model, cfg.model_name)
                self.assertEqual(rag_pipe.ollama_host, cfg.ollama_host)
                self.assertEqual(rag_pipe.config.num_ctx, cfg.num_ctx)
                self.assertEqual(rag_pipe.config.repeat_penalty, cfg.repeat_penalty)
            finally:
                rag._PIPELINE_SINGLETON = old_singleton


if __name__ == "__main__":
    unittest.main()

