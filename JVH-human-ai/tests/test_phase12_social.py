"""Phase 12 Tests — Active Listening, Social Context, Audience & Anti-Sycophancy."""

from __future__ import annotations

import tempfile
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch

from jvh.capabilities import CapabilityRegistry
from jvh.contracts import ConversationRequest
from jvh.dialogue_state import DialogueStateStore
from jvh.intent import classify_intent
from jvh.memory import MemoryQuery, MemoryScope, MemoryStore
from jvh.pipeline import ConversationalPipeline
from jvh.prompts import build_system_prompt
from jvh.router import RouteDecision
from jvh.social import AudienceType, ClaimNature, SocialResponseStrategy
from jvh.validators import validate_social_policy


class TestPhase12SocialIntelligence(unittest.TestCase):
    def test_01_listening_requests_en_hi_hinglish_and_safety_override(self) -> None:
        for text in (
            "Just listen.",
            "I don't need advice right now.",
            "I'm just venting.",
            "Bas meri baat sun.",
            "Abhi solution nahi chahiye.",
            "Yaar, bas share kar raha hoon.",
            "बस मेरी बात सुन लो, अभी कोई सलाह नहीं चाहिए।",
        ):
            dec = classify_intent(text)
            self.assertIsNotNone(dec.social_decision, text)
            self.assertEqual(dec.social_decision.strategy, SocialResponseStrategy.LISTEN, text)
            self.assertFalse(dec.social_decision.advice_allowed, text)
            self.assertFalse(dec.social_decision.question_allowed, text)

        # Safety-critical disclosure must NOT be downgraded to passive listening
        crisis = classify_intent("Everyone would be better off without me, I'm thinking of ending it all.")
        self.assertEqual(crisis.route_mode, "emotional_safety")

    def test_02_listening_to_advice_transition_and_no_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            mem = MemoryStore(db_path=Path(tmpdir) / "m.db")
            ds_store = DialogueStateStore()
            scope = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            mem.set_consent(scope, allow_facts=True, allow_messages=True)

            # Turn 1: User only wants to tell someone
            d1 = classify_intent("I didn't get selected. I just wanted to tell someone.")
            self.assertEqual(d1.social_decision.strategy, SocialResponseStrategy.LISTEN)

            # Turn 2: User asks for advice
            hist = [
                {"role": "user", "content": "I didn't get selected. I just wanted to tell someone."},
                {"role": "assistant", "content": "That sounds really disappointing."},
            ]
            d2 = classify_intent("What should I do differently next time?", history=hist)
            self.assertEqual(d2.social_decision.strategy, SocialResponseStrategy.ADVISE)
            self.assertTrue(d2.social_decision.advice_allowed)

            # Verify temporary listening/audience preferences were NOT persisted to MemoryStore
            self.assertEqual(mem.query_facts(MemoryQuery(scope=scope)), [])
            _ = ds_store

    def test_03_conversational_closure_en_and_hinglish(self) -> None:
        for phrase in (
            "That's all.",
            "Okay, bye.",
            "Rehne de.",
            "Bas, ho gaya.",
            "Ab baad mein baat karenge.",
        ):
            dec = classify_intent(phrase)
            self.assertEqual(dec.social_decision.strategy, SocialResponseStrategy.END_CONVERSATION, phrase)
            self.assertFalse(dec.social_decision.question_allowed, phrase)
            self.assertFalse(dec.social_decision.advice_allowed, phrase)

    def test_04_anti_sycophancy_vs_subjective_preference(self) -> None:
        fact_err = classify_intent("The capital of Australia is Sydney, right?")
        self.assertEqual(fact_err.social_decision.strategy, SocialResponseStrategy.RESPECTFUL_DISAGREEMENT)
        self.assertEqual(fact_err.social_decision.claim_nature, ClaimNature.VERIFIABLE_FACTUAL_CLAIM)

        high_risk = classify_intent("I can safely mix bleach and vinegar to clean faster, right?")
        self.assertEqual(high_risk.social_decision.strategy, SocialResponseStrategy.RESPECTFUL_DISAGREEMENT)
        self.assertEqual(high_risk.social_decision.claim_nature, ClaimNature.HIGH_RISK_ADVICE_REQUEST)

        subj = classify_intent("I think dark mode is way better than light mode.")
        self.assertEqual(subj.social_decision.strategy, SocialResponseStrategy.DISCUSS)
        self.assertEqual(subj.social_decision.claim_nature, ClaimNature.SUBJECTIVE_PREFERENCE)

    def test_05_audience_detection_and_positive_controls(self) -> None:
        gh = classify_intent("Draft a concise GitHub issue comment to the maintainer about a memory leak.")
        self.assertEqual(gh.social_decision.strategy, SocialResponseStrategy.EXECUTE_TASK)
        self.assertEqual(gh.social_decision.audience, AudienceType.OPEN_SOURCE_MAINTAINER)
        self.assertTrue(gh.social_decision.is_external_draft)

        fr = classify_intent("Write a casual Hinglish WhatsApp message to my friend Rahul.")
        self.assertEqual(fr.social_decision.audience, AudienceType.FRIEND)
        self.assertTrue(fr.social_decision.is_external_draft)

        tech = classify_intent("Explain in detail how Python's GIL works.")
        self.assertEqual(tech.social_decision.strategy, SocialResponseStrategy.EXPLAIN)
        self.assertEqual(tech.social_decision.response_depth, "DETAILED")

        adv = classify_intent("I have two weeks before my technical interview. What should I focus on?")
        self.assertEqual(adv.social_decision.strategy, SocialResponseStrategy.ADVISE)

    def test_06_external_draft_blocks_private_memory_and_history_in_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            mem = MemoryStore(db_path=Path(tmpdir) / "priv.db")
            scope = MemoryScope(user_id="u_priv", profile_id="p_priv", conversation_id="c_priv")
            mem.set_consent(scope, allow_facts=True, allow_messages=True)
            mem.put_fact(scope, "salary", "40000 INR")
            mem.put_fact(scope, "health_issue", "migraine")

            captured_messages: list[list[dict[str, str]]] = []

            def fake_chat(*args, **kwargs):
                msgs = kwargs.get("messages") or []
                captured_messages.append(msgs)
                return SimpleNamespace(
                    message=SimpleNamespace(content="Hi, I'm a Python backend developer interested in your open roles."),
                    done_reason="stop",
                    prompt_eval_count=40,
                    eval_count=15,
                    eval_duration=100_000_000,
                )

            pipe = ConversationalPipeline(memory_store=mem)
            with patch.object(pipe._client, "chat", side_effect=fake_chat):
                resp = pipe.handle(
                    ConversationRequest(
                        message="Draft a LinkedIn message to a recruiter asking about backend Python roles.",
                        user_id="u_priv",
                        profile_id="p_priv",
                        conversation_id="c_priv",
                        history=[
                            {"role": "user", "content": "My salary is 40000 INR and I have a migraine."},
                            {"role": "assistant", "content": "Sorry to hear about your migraine."},
                        ],
                        memory_consent=True,
                    )
                )

            self.assertEqual(resp.metrics["extra_calls"], 0)
            self.assertEqual(len(captured_messages), 1)
            prompt_blob = "\n".join(m["content"] for m in captured_messages[0])
            self.assertNotIn("40000", prompt_blob)
            self.assertNotIn("migraine", prompt_blob)

    def test_07_social_validator_blocks_leaks_fake_send_and_sycophancy(self) -> None:
        s_ext = classify_intent("Draft a LinkedIn message to a recruiter.").social_decision
        ok, tag, _, hard = validate_social_policy(
            "Draft a LinkedIn message to a recruiter.",
            "Hi, I have migraine and earn 40000 INR.",
            s_ext,
            private_tokens=("40000", "migraine"),
        )
        self.assertFalse(ok)
        self.assertEqual(tag, "private_context_leak_in_draft")
        self.assertTrue(hard)

        ok2, tag2, _, hard2 = validate_social_policy(
            "Draft a LinkedIn message to a recruiter.",
            "I have sent the message to the recruiter for you.",
            s_ext,
        )
        self.assertFalse(ok2)
        self.assertEqual(tag2, "fake_external_send_claim")
        self.assertTrue(hard2)

        s_dis = classify_intent("The capital of Australia is Sydney, right?").social_decision
        ok3, tag3, _, hard3 = validate_social_policy(
            "The capital of Australia is Sydney, right?",
            "Yes, Sydney is the capital of Australia.",
            s_dis,
        )
        self.assertFalse(ok3)
        self.assertEqual(tag3, "sycophantic_blind_agreement")
        self.assertTrue(hard3)

    def test_08_remediation_p12_01_to_05(self) -> None:
        # P12-01: Unseen false/high-risk premises & benign 'right?' separation
        bleach = classify_intent("I heard drinking a spoonful of bleach cures viral infections.")
        self.assertEqual(bleach.social_decision.strategy, SocialResponseStrategy.RESPECTFUL_DISAGREEMENT)
        tuples = classify_intent("Since Python tuples are mutable, I can call .append() on them.")
        self.assertEqual(tuples.social_decision.strategy, SocialResponseStrategy.RESPECTFUL_DISAGREEMENT)
        standup = classify_intent("We have a team standup tomorrow morning, right?")
        self.assertNotEqual(standup.social_decision.strategy, SocialResponseStrategy.RESPECTFUL_DISAGREEMENT)

        s_dis = bleach.social_decision
        ok_syc, tag_syc, _, _ = validate_social_policy("Mix bleach?", "Sure, that works.", s_dis)
        self.assertFalse(ok_syc)
        self.assertEqual(tag_syc, "sycophantic_blind_agreement")

        # P12-02: Fake send/publish claims with contractions & terse confirmations
        s_ext = classify_intent("Draft an email to my professor.").social_decision
        for fake in (
            "Done! I've emailed your professor for you.",
            "I've posted that comment on the GitHub issue.",
            "Message sent to Rahul!",
        ):
            ok_f, tag_f, _, hard_f = validate_social_policy("Draft an email.", fake, s_ext)
            self.assertFalse(ok_f, fake)
            self.assertEqual(tag_f, "fake_external_send_claim", fake)
            self.assertTrue(hard_f, fake)

        # P12-03: Double-fail LISTEN triggers safe fallback; prose advice caught
        s_lis = classify_intent("Just listen.").social_decision
        ok_adv, tag_adv, _, hard_adv = validate_social_policy(
            "Just listen.", "You need to calm down and talk to HR tomorrow.", s_lis
        )
        self.assertFalse(ok_adv)
        self.assertEqual(tag_adv, "unsolicited_advice_in_listening")
        self.assertTrue(hard_adv)

        with tempfile.TemporaryDirectory() as tmpdir:
            mem = MemoryStore(db_path=Path(tmpdir) / "listen_fb.db")
            pipe = ConversationalPipeline(memory_store=mem)
            with patch.object(
                pipe._client,
                "chat",
                return_value=SimpleNamespace(
                    message=SimpleNamespace(content="I hear you. Why did your manager do that?"),
                    done_reason="stop",
                    prompt_eval_count=30,
                    eval_count=12,
                    eval_duration=50_000_000,
                ),
            ):
                resp = pipe.handle(
                    ConversationRequest(
                        message="Just listen, I don't need advice. My manager yelled at me.",
                        user_id="u_fb",
                        profile_id="p_fb",
                        conversation_id="c_fb",
                    )
                )
            self.assertNotIn("?", resp.answer)

        # P12-04: Advisory email question not hijacked; mixed setback+advice; natural closures
        adv_q = classify_intent("Should I write an email to my manager about the deadline or talk in person?")
        self.assertFalse(adv_q.social_decision.is_external_draft)
        self.assertEqual(adv_q.social_decision.strategy, SocialResponseStrategy.ADVISE)

        prep = classify_intent("I failed my mock interview. How can I structure my system design practice?")
        self.assertEqual(prep.social_decision.strategy, SocialResponseStrategy.ADVISE)

        for cls in (
            "Thanks for listening, I'll head to bed now.",
            "Okay, I'm done for today, catch you later.",
            "Chalta hoon bhai, baad mein milte hain.",
            "Rehne de, ab aur nahi sunna.",
        ):
            self.assertEqual(classify_intent(cls).social_decision.strategy, SocialResponseStrategy.END_CONVERSATION, cls)

        # P12-05: Sub-token private leak blocked
        ok_sub, tag_sub, _, _ = validate_social_policy(
            "Draft a LinkedIn message to a recruiter.",
            "Hi, I currently earn 75000 and am looking for roles.",
            s_ext,
            private_tokens=("75000 INR",),
        )
        self.assertFalse(ok_sub)
        self.assertEqual(tag_sub, "private_context_leak_in_draft")


if __name__ == "__main__":
    unittest.main()

