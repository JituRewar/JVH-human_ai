"""Phase 10 Tests: Hindi/Hinglish, Colloquial Typos, Continuity, Unicode & Multilingual RAG."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import patch

from eval.results.phase10.multilingual_eval_suite import (
    DEV_MULTILINGUAL_CASES,
    ENGLISH_NEGATIVE_CONTROLS,
)
from jvh.contracts import ConversationRequest
from jvh.dialogue_state import DialogueState
from jvh.intent import classify_intent
from jvh.language import (
    LanguageCategory,
    RegisterType,
    ScriptType,
    analyze_language_context,
    build_language_directive,
    detect_explicit_language_request,
    detect_language,
    normalize_for_routing,
    normalize_query_for_retrieval,
)
from jvh.memory import MemoryStore
from jvh.pipeline import ConversationalPipeline
from jvh.validators import detect_repetition_loop, validate_unicode_and_scripts


class TestPhase10LanguageDetection(unittest.TestCase):
    def test_dev_multilingual_suite_accuracy(self) -> None:
        passed = 0
        for case in DEV_MULTILINGUAL_CASES:
            ctx = analyze_language_context(case["text"], previous_language=case.get("prev_lang"))
            if ctx.response_language == case["exp_lang"] and ctx.explicit_requested_language == case["exp_explicit"]:
                passed += 1
        self.assertGreaterEqual(passed / len(DEV_MULTILINGUAL_CASES), 0.95)

    def test_english_negative_controls_low_false_positive(self) -> None:
        fps = []
        for case in ENGLISH_NEGATIVE_CONTROLS:
            ctx = analyze_language_context(case["text"], previous_language=None)
            if ctx.response_language != "english":
                fps.append((case["id"], case["text"], ctx.response_language))
        self.assertLess(len(fps) / len(ENGLISH_NEGATIVE_CONTROLS), 0.02, f"False positives: {fps}")

    def test_informal_hindi_variants_and_interrupts(self) -> None:
        variants = [
            "mhuje smjh nhi aaya",
            "muje ye krna h",
            "btao na kya hua",
            "acha theek hai",
            "kyu krna h?",
            "rehne de bhai",
            "ho gaya kaam",
            "kar raha hu",
            "bas sun lo yaar",
            "ruk jao",
            "chhod ye baat",
        ]
        for msg in variants:
            self.assertEqual(detect_language(msg), "hinglish", f"Missed Hinglish for: {msg!r}")

    def test_quoted_language_instruction_does_not_override(self) -> None:
        msg = 'He said "reply in Hindi" in his email, can you summarize?'
        self.assertIsNone(detect_explicit_language_request(msg))
        ctx = analyze_language_context(msg)
        self.assertEqual(ctx.response_language, "english")
        self.assertEqual(ctx.detected_language, LanguageCategory.ENGLISH)

    def test_language_context_categories_and_register(self) -> None:
        ctx_dev = analyze_language_context("कृपया मुझे यह समझाइए।")
        self.assertEqual(ctx_dev.detected_language, LanguageCategory.HINDI_DEVANAGARI)
        self.assertEqual(ctx_dev.script, ScriptType.DEVANAGARI)
        self.assertEqual(ctx_dev.register, RegisterType.RESPECTFUL_FORMAL)

        ctx_mix = analyze_language_context("Python decorator and async functions में difference क्या है?")
        self.assertEqual(ctx_mix.script, ScriptType.MIXED)
        self.assertTrue(ctx_mix.code_mixing_detected)

        ctx_hng = analyze_language_context("Yaar Docker port 8080 kaise expose karu?")
        self.assertEqual(ctx_hng.detected_language, LanguageCategory.HINGLISH)
        self.assertEqual(ctx_hng.register, RegisterType.CASUAL_FRIEND)
        self.assertTrue(ctx_hng.code_mixing_detected)

        # PII-free serialization
        d = ctx_hng.to_dict()
        self.assertNotIn("Docker", str(d))
        self.assertNotIn("Yaar", str(d))


class TestPhase10ContinuityAndNormalization(unittest.TestCase):
    def test_contextual_continuity_and_explicit_override(self) -> None:
        ds = DialogueState(
            user_id="u1",
            profile_id="p1",
            conversation_id="c1",
            language="hinglish",
            register="casual_friend",
            current_topic="python",
        )
        for short_msg in ("Okay.", "Continue.", "Haan", "Tell me more"):
            dec = classify_intent(short_msg, dialogue_state=ds)
            self.assertEqual(dec.language, "hinglish", f"Lost Hinglish continuity on {short_msg!r}")

        # Explicit override to English
        dec_en = classify_intent("Explain this in English.", dialogue_state=ds)
        self.assertEqual(dec_en.explicit_language, "english")
        self.assertEqual(dec_en.language, "english")

        # Multi-word English technical switch
        dec_tech = classify_intent("Explain how Kubernetes pods communicate with services.", dialogue_state=ds)
        self.assertEqual(dec_tech.language, "english")

    def test_retrieval_normalization_preserves_entities_code_urls_numbers(self) -> None:
        q1 = "PulseLog ka default port 7420 kaise check kare?"
        n1 = normalize_query_for_retrieval(q1)
        self.assertIn("PulseLog", n1)
        self.assertIn("7420", n1)
        self.assertIn("how", n1)

        q2 = "https://example.com/api pe `get_user_id` kaise call kare?"
        n2 = normalize_query_for_retrieval(q2)
        self.assertIn("https://example.com/api", n2)
        self.assertIn("`get_user_id`", n2)

        # English queries remain untouched
        en = "What does Chapter 2 say about failure?"
        self.assertEqual(normalize_query_for_retrieval(en), en)

        # Routing normalization leaves code/URLs untouched
        rn = normalize_for_routing("Check `mhuje_var` at https://example.com/nhi")
        self.assertNotIn("mujhe_var", rn)
        self.assertNotIn("https://", rn)

    def test_language_directive_avoids_parenthetical_translation_and_script_leak(self) -> None:
        ctx = analyze_language_context("Hinglish mein batao, Python decorator kya hota hai?")
        directive = build_language_directive("Hinglish mein batao", ctx.explicit_requested_language, language_ctx=ctx)
        self.assertIn("Roman/Latin letters ONLY", directive)
        self.assertIn("NO Devanagari", directive)
        self.assertIn("Do NOT add English translations in parentheses", directive)


class TestPhase10UnicodeAndPipelineIntegration(unittest.TestCase):
    def test_unicode_and_script_validation(self) -> None:
        ok, tag, _ = validate_unicode_and_scripts("Hello", "Here is the answer 你好", "english", None)
        self.assertFalse(ok)
        self.assertEqual(tag, "unexpected_cjk_han")

        ok2, tag2, _ = validate_unicode_and_scripts("Hinglish mein batao", "Python में decorator", "hinglish", "hinglish")
        self.assertFalse(ok2)
        self.assertEqual(tag2, "script_leak_devanagari_in_hinglish")

        ok3, tag3, _ = validate_unicode_and_scripts("Hello", "Broken \ufffd text", "english", None)
        self.assertFalse(ok3)
        self.assertEqual(tag3, "broken_unicode")

        # Translation mode allows target script
        ok4, _, _ = validate_unicode_and_scripts("Translate hello to Chinese", "你好", "english", None, mode="translation")
        self.assertTrue(ok4)

    def test_cross_script_4gram_repetition_loop_breaker(self) -> None:
        self.assertTrue(detect_repetition_loop("ye kaam ho gaya hai ye kaam ho gaya hai ye kaam ho gaya hai"))
        self.assertTrue(detect_repetition_loop("यह बहुत अच्छा है यह बहुत अच्छा है यह बहुत अच्छा है"))
        self.assertFalse(detect_repetition_loop("Python decorator ek useful pattern hai."))

    def test_pipeline_multilingual_rag_and_script_retry(self) -> None:
        captured_queries: list[str] = []

        def fake_retrieve(book_hash: str, query: str, top_k: int) -> list[dict]:
            captured_queries.append(query)
            return [{"page": 4, "text": "Failure is a stepping stone to growth and resilience.", "doc_id": book_hash, "dense_score": 0.85, "bm25_score": 0.8, "score": 0.85}]

        call_count = {"n": 0}

        def fake_chat(self, messages, mode="", *, num_predict_override=None, temperature_override=None, think=False):
            call_count["n"] += 1
            if call_count["n"] == 1:
                # First attempt leaks Devanagari into Hinglish!
                return "इस किताब में failure के बारे में बताया गया है [Page 4].", False, 10, 12, "stop", 5.0, None
            return "Is book me bataya gaya hai ki failure growth aur resilience ka ek step hota hai [Page 4].", False, 10, 14, "stop", 5.0, None

        with tempfile.TemporaryDirectory() as td:
            store = MemoryStore(os.path.join(td, "p10.db"))
            pipe = ConversationalPipeline(memory_store=store, user_id="u_p10", profile_id="prof_p10", retrieve_fn=fake_retrieve)
            with patch.object(ConversationalPipeline, "_call_ollama", fake_chat):
                req = ConversationRequest(
                    message="Is book me failure ke baare me kya bataya hai?",
                    user_id="u_p10",
                    profile_id="prof_p10",
                    conversation_id="conv_p10_rag",
                    book_hash="book_demo_p10",
                    strict_book=True,
                )
                resp = pipe.handle(req)

            self.assertEqual(resp.routing.language, "hinglish")
            self.assertEqual(len(captured_queries), 1)
            # Retrieval query was normalized to help English book matching, while raw message was preserved
            self.assertIn("about", captured_queries[0])
            self.assertIn("what", captured_queries[0])
            self.assertIn("Is book me", resp.answer)
            self.assertEqual(call_count["n"], 2)  # 1 corrective retry triggered by Devanagari leak


if __name__ == "__main__":
    unittest.main()
