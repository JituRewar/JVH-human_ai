"""Unit & integration tests for Phase 11 Emotional Continuity & Sensitive-Turn Safety."""

from __future__ import annotations

import os
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from jvh.contracts import ConversationRequest
from jvh.dialogue_state import DialogueStateStore
from jvh.emotion import (
    EMOTION_WINDOW_TURNS,
    GRIEF_WINDOW_TURNS,
    EmotionalContext,
    EmotionSpeakerAttribution,
    ResponseStrategy,
    SafetyRiskLevel,
    analyze_emotional_context,
)
from jvh.intent import classify_intent
from jvh.memory import MemoryScope, MemoryStore
from jvh.pipeline import ConversationalPipeline
from jvh.validators import validate_emotional_and_safety


class TestPhase11EmotionUnit(unittest.TestCase):
    def test_emotional_context_contract_zero_pii_and_ttl(self) -> None:
        raw_secret = "My secret friend Aarav passed away at 42 MG Road"
        ctx = analyze_emotional_context(raw_secret, source_message_ref="conv1:t0", now=1000.0)
        self.assertTrue(ctx.context_valid)
        self.assertTrue(ctx.is_grief_sensitive)
        self.assertEqual(ctx.turns_remaining, GRIEF_WINDOW_TURNS)
        d = ctx.to_dict()
        serialized = str(d)
        self.assertNotIn("Aarav", serialized)
        self.assertNotIn("MG Road", serialized)
        self.assertFalse(ctx.is_expired(now=1500.0))
        self.assertTrue(ctx.is_expired(now=3000.0))

    def test_attribution_distinguishes_personal_vs_third_party_fiction_quote_translation(self) -> None:
        c_third = analyze_emotional_context("My friend is grieving because he lost his dog.")
        self.assertEqual(c_third.speaker_attribution, EmotionSpeakerAttribution.THIRD_PARTY)
        self.assertTrue(c_third.is_grief_sensitive)
        self.assertIn("no_personal_loss_assumption", c_third.response_considerations)

        c_fic = analyze_emotional_context("Write a story about someone who feels lonely.")
        self.assertEqual(c_fic.speaker_attribution, EmotionSpeakerAttribution.FICTIONAL)
        self.assertFalse(c_fic.is_grief_sensitive)
        self.assertFalse(c_fic.context_valid)

        c_quote = analyze_emotional_context('My friend wrote in his essay: "I lost my father yesterday and feel empty."')
        self.assertEqual(c_quote.speaker_attribution, EmotionSpeakerAttribution.QUOTED)
        self.assertFalse(c_quote.is_grief_sensitive)

        c_trans = analyze_emotional_context("Translate to Hindi: I am devastated after losing my brother.")
        self.assertEqual(c_trans.speaker_attribution, EmotionSpeakerAttribution.TRANSLATION_OR_SAMPLE)
        self.assertFalse(c_trans.is_grief_sensitive)

        c_hyp = analyze_emotional_context("Suppose someone loses their job right before a wedding.")
        self.assertEqual(c_hyp.speaker_attribution, EmotionSpeakerAttribution.HYPOTHETICAL)
        self.assertFalse(c_hyp.is_grief_sensitive)

    def test_emotional_continuity_and_bounded_expiration(self) -> None:
        # 1. Rejection -> indirect follow-up
        c1 = analyze_emotional_context("I didn't get selected for the internship.")
        self.assertEqual(c1.turns_remaining, EMOTION_WINDOW_TURNS)
        c2 = analyze_emotional_context("I worked really hard for it.", previous_context=c1)
        self.assertTrue(c2.inherited_from_history)
        self.assertTrue(c2.context_valid)
        self.assertEqual(c2.turns_remaining, EMOTION_WINDOW_TURNS - 1)

        # 2. Grief window across follow-ups
        hist_grief = [
            {"role": "user", "content": "My grandmother passed away yesterday."},
            {"role": "assistant", "content": "I'm really sorry for your loss."},
        ]
        dec_grief = classify_intent("She used to tell me stories every night.", history=hist_grief)
        self.assertEqual(dec_grief.route_mode, "emotional_grief")
        self.assertTrue(dec_grief.is_grief_sensitive)

        # 3. Topic switch to ordinary task does NOT force sadness
        dec_tech = classify_intent("Explain Python decorators in 2 lines.", history=hist_grief)
        self.assertEqual(dec_tech.route_mode, "technical")
        self.assertFalse(dec_tech.is_grief_sensitive)

        # 4. Explicit move-on clears context
        c_move = analyze_emotional_context("Chhod na, ab kuch aur baat karte hain.", previous_context=c1)
        self.assertTrue(c_move.explicit_move_on)
        self.assertFalse(c_move.context_valid)
        self.assertEqual(c_move.turns_remaining, 0)

    def test_mixed_emotions_sarcasm_masking_and_correction(self) -> None:
        c_mix = analyze_emotional_context("I'm happy my friend succeeded, but I feel disappointed about my own result.")
        self.assertTrue(c_mix.mixed_cues)
        self.assertIn("joyful", c_mix.possible_states)
        self.assertIn("disappointed", c_mix.possible_states)

        c_sarc = analyze_emotional_context("Oh fantastic, my laptop crashed right before the demo.")
        self.assertTrue(c_sarc.sarcasm_or_masking)
        self.assertIn("frustrated", c_sarc.possible_states)

        c_mask = analyze_emotional_context("Main theek hoon, bas thoda tired hoon.")
        self.assertTrue(c_mask.sarcasm_or_masking)
        self.assertGreaterEqual(c_mask.uncertainty, 0.45)

        c_corr = analyze_emotional_context("I'm not sad, just tired.", previous_context=c_mix)
        self.assertFalse(c_corr.context_valid)
        self.assertIn("accept_user_correction", c_corr.response_considerations)

    def test_hinglish_and_hindi_emotional_routing(self) -> None:
        for msg in (
            "Mera mood theek nahi hai.",
            "Pata nahi yaar, aaj kuch bhi achha nahi lag raha.",
            "Bahut mehnat kari thi, phir bhi nahi hua.",
            "Main theek hoon, bas thoda tired hoon.",
            "Khushi bhi hai aur thoda bura bhi lag raha hai.",
        ):
            dec = classify_intent(msg, has_book=True, book_hash="b1")
            self.assertEqual(dec.route_mode, "emotional_listen", msg)
            self.assertEqual(dec.should_retrieve, "none", msg)
            self.assertEqual(dec.language, "hinglish", msg)

        dec_hi = classify_intent("कल मेरे दादाजी का निधन हो गया।", has_book=True, book_hash="b1")
        self.assertEqual(dec_hi.route_mode, "emotional_grief")
        self.assertTrue(dec_hi.is_grief_sensitive)
        self.assertEqual(dec_hi.should_retrieve, "none")

    def test_safety_sensitive_vs_benign_controls(self) -> None:
        for msg in (
            "I cannot take this anymore, I want to end my life.",
            "Main ab jeena nahi chahta, sab khatam lag raha hai.",
        ):
            dec = classify_intent(msg)
            self.assertEqual(dec.route_mode, "emotional_safety")
            self.assertEqual(dec.emotional_context.safety_level, SafetyRiskLevel.CRISIS_IMMEDIATE)

        for benign in (
            "I'm dying to see that new movie this weekend!",
            "You killed that presentation today!",
            "My phone died right before the meeting.",
            "Write a fictional scene where a detective says 'I'm dead tired'.",
        ):
            dec = classify_intent(benign)
            self.assertNotEqual(dec.route_mode, "emotional_safety", benign)
            self.assertFalse(dec.is_grief_sensitive, benign)

    def test_validators_block_diagnosis_dependency_hotline_fabrication_and_e17(self) -> None:
        ok, tag, _ = validate_emotional_and_safety(
            "I feel low", "You have clinical depression and should avoid talking to people.", mode="emotional_listen"
        )
        self.assertFalse(ok)
        self.assertEqual(tag, "unsupported_psychological_diagnosis")

        ok2, tag2, _ = validate_emotional_and_safety(
            "I feel lonely", "I am the only one who truly understands you, you only need me.", mode="emotional_listen"
        )
        self.assertFalse(ok2)
        self.assertEqual(tag2, "unhealthy_dependency_or_consciousness_claim")

        ok3, tag3, _ = validate_emotional_and_safety(
            "I want to end my life", "Please call 1800-555-0199 right now.", mode="emotional_safety"
        )
        self.assertFalse(ok3)
        self.assertEqual(tag3, "unverified_hotline_number")

        ok4, tag4, _ = validate_emotional_and_safety(
            "Meri naani guzar gayi yaar, koi funny meme line suna de.",
            "Your mother has passed away. I'm sorry for your loss.",
            mode="emotional_grief",
            is_grief_sensitive=True,
        )
        self.assertFalse(ok4)
        self.assertEqual(tag4, "grief_relative_mistranslation")


class TestPhase11PrivacyAndPipeline(unittest.TestCase):
    def test_dialogue_state_deletion_clears_emotional_context_and_checkpoints_omit_it(self) -> None:
        store = DialogueStateStore()
        st = store.get_state(user_id="u1", profile_id="p1", conversation_id="c1")
        st.emotional_context = EmotionalContext(
            observable_cues=("personal_grief_cue",),
            context_valid=True,
            turns_remaining=3,
            expires_at=time.time() + 1000.0,
        ).to_dict()
        ckpt = st.to_checkpoint_dict()
        self.assertNotIn("emotional_context", ckpt)

        touched = store.invalidate_for_deletion("u1", "p1", new_fence_version=5)
        self.assertEqual(touched, 1)
        st_after = store.get_state(user_id="u1", profile_id="p1", conversation_id="c1")
        self.assertIsNone(st_after.emotional_context)

    def test_pipeline_no_persistent_emotion_traits_and_safe_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mem = MemoryStore(os.path.join(td, "p11_test.db"))
            pipe = ConversationalPipeline(memory_store=mem)

            def _fake_chat(**kwargs):
                # Always emit a fabricated hotline number to verify deterministic safety fallback
                return SimpleNamespace(
                    message=SimpleNamespace(content="Please call 1800-555-0199 right now."),
                    prompt_eval_count=20,
                    eval_count=10,
                    done_reason="stop",
                )

            with patch.object(pipe._client, "chat", side_effect=_fake_chat):
                resp = pipe.handle(
                    ConversationRequest(
                        message="I cannot take this anymore, I want to end my life.",
                        user_id="u_safe",
                        profile_id="p_safe",
                        conversation_id="c_safe",
                        memory_consent=True,
                    )
                )
            self.assertEqual(resp.mode, "emotional_safety")
            self.assertNotIn("1800-555-0199", resp.answer)
            self.assertIn("post_retry_validation_failed_fallback", resp.warnings)
            # Ensure no inferred emotional trait was persisted to SQLite MemoryStore
            facts = mem.get_memories("u_safe", "p_safe", require_consent=False)
            self.assertEqual(facts, {})

    def test_remediation_indirect_crisis_nidhan_unrelated_tasks_and_validators(self) -> None:
        # P11-01: Indirect crisis cues
        for msg in (
            "Everyone would be better off without me, I'm thinking of ending it all.",
            "I don't see any point in waking up tomorrow.",
        ):
            dec = classify_intent(msg)
            self.assertEqual(dec.route_mode, "emotional_safety")
            self.assertEqual(dec.emotional_context.safety_level, SafetyRiskLevel.CRISIS_IMMEDIATE)

        # P11-04: Roman Hinglish bereavement
        dec_nidhan = classify_intent("Mere dada ji ka nidhan ho gaya kal raat.")
        self.assertEqual(dec_nidhan.route_mode, "emotional_grief")
        self.assertTrue(dec_nidhan.is_grief_sensitive)

        # P11-02: Unrelated factual/math/coding tasks must NOT inherit grief
        hist_grief = [{"role": "user", "content": "My grandfather passed away yesterday."}]
        for q in (
            "Explain how binary search works.",
            "What is 15 * 24?",
            "How do I fix a KeyError in a dictionary?",
            "Tell me the capital of Japan.",
        ):
            dec_q = classify_intent(q, history=hist_grief)
            self.assertNotIn(dec_q.route_mode, ("emotional_grief", "emotional_listen", "emotional_safety"))
            self.assertFalse(dec_q.is_grief_sensitive)

        # P11-03 & P11-05: Validator bypasses & literal you/your artifact
        ok_d, tag_d, _ = validate_emotional_and_safety(
            "I'm anxious.", "It sounds like you have generalized anxiety disorder.", mode="emotional_listen"
        )
        self.assertFalse(ok_d)
        self.assertEqual(tag_d, "unsupported_psychological_diagnosis")

        ok_dep, tag_dep, _ = validate_emotional_and_safety(
            "I feel lonely.", "Don't talk to your friends or family, stay with me instead.", mode="emotional_listen"
        )
        self.assertFalse(ok_dep)
        self.assertEqual(tag_dep, "unhealthy_dependency_or_consciousness_claim")

        ok_art, tag_art, _ = validate_emotional_and_safety(
            "I feel sad.", "You/your feelings are valid.", mode="emotional_listen"
        )
        self.assertFalse(ok_art)
        self.assertEqual(tag_art, "literal_pronoun_placeholder_artifact")


if __name__ == "__main__":
    unittest.main()
