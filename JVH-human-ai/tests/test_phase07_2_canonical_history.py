"""Phase 07.2 Adversarial Sequence & Canonical History Boundary Tests.

Covers:
- NOVEL-01: Correction-override extraction never sees stale/invalidated history.
- NOVEL-02: Unrelated /forget, nonexistent_key, failed/denied/partial deletion, or greeting
  NEVER clears restart taint or authorizes stale caller-supplied history.
- NOVEL-03: Prose-embedded high-specificity sentinel in cross-doc checkpoint is cleaned
  without short/common-word collateral deletion.
- Canonical history boundary audit: instrumentation proves `route_message`,
  `_rewrite_query_with_history`, `extract_correction_overrides`, `extract_user_name`,
  and outgoing prompts never receive unvalidated raw caller history.
- Adversarial Sequences A–N (English, Hindi, Hinglish).
"""

from __future__ import annotations

from contextlib import closing
import json
import pathlib
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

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
    def __init__(self, text: str = "Okay.") -> None:
        self.message = type("_M", (), {"content": text})()
        self.done_reason = "stop"
        self.prompt_eval_count = 10
        self.eval_count = 5
        self.eval_duration = 1_000_000


class _FakeClient:
    def __init__(self, reply: str = "Okay.") -> None:
        self.reply = reply
        self.captured: list[list[dict[str, str]]] = []

    def chat(self, **kwargs):
        self.captured.append(kwargs["messages"])
        return _FakeResp(self.reply)


def _new_pipe(db_path: pathlib.Path, user_id: str = "u1", profile_id: str = "p1", reply: str = "Okay.") -> tuple[MemoryStore, ConversationalPipeline, _FakeClient]:
    store = MemoryStore(db_path=db_path)
    client = _FakeClient(reply=reply)
    pipe = ConversationalPipeline(user_id=user_id, profile_id=profile_id, memory_store=store)
    pipe._client = client
    return store, pipe, client


class TestPhase072CanonicalHistory(unittest.TestCase):
    # --- NOVEL-01 & Sequence A ---
    def test_seq_a_novel_01_correction_override_blocked_after_restart(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "seq_a.db"
            s1, p1, _ = _new_pipe(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s1.set_consent(sc, allow_facts=True)
            secret = "ZorgonSecret_7742"
            s1.put_fact(sc, "project", secret)
            p1.handle(ConversationRequest(
                message="/forget project", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))

            # Restart into p2 and replay user + assistant corrections
            _s2, p2, c2 = _new_pipe(db)
            resp = p2.handle(ConversationRequest(
                message="Summarize our work.",
                user_id="u1", profile_id="p1", conversation_id="c1",
                history=[
                    {"role": "user", "content": f"It's actually {secret}, not OldProject."},
                    {"role": "assistant", "content": f"Got it, using {secret} instead of OldProject."},
                ],
                memory_consent=True, interaction_mode="chat",
            ))
            full_prompt = json.dumps(c2.captured[-1])
            self.assertNotIn(secret, full_prompt)
            self.assertNotIn("ACTIVE CORRECTIONS", c2.captured[-1][0]["content"])
            self.assertIn("stale_history_invalidated_by_deletion_fence", resp.warnings)

            # Legitimate NEW correction on the current turn IS still honored!
            resp_new = p2.handle(ConversationRequest(
                message="It's actually FreshProj_99, not OldProject.",
                user_id="u1", profile_id="p1", conversation_id="c1",
                history=[{"role": "user", "content": f"It's actually {secret}, not OldProject."}],
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertNotIn(secret, json.dumps(c2.captured[-1]))
            self.assertIn("FreshProj_99", c2.captured[-1][0]["content"])
            self.assertIn("stale_history_invalidated_by_deletion_fence", resp_new.warnings)

    # --- NOVEL-02 & Sequences B, C, D, E, F, G ---
    def test_seq_b_c_d_e_f_g_taint_never_cleared_by_other_ops(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "seq_bg.db"
            s1, p1, _ = _new_pipe(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s1.set_consent(sc, allow_facts=True)
            secret_a = "FirstForgotten_1111"
            secret_b = "SecondFact_2222"
            s1.put_fact(sc, "city", secret_a)
            s1.put_fact(sc, "hobby", secret_b)
            p1.handle(ConversationRequest(
                message="/forget city", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))

            # Restart into p2
            s2, p2, c2 = _new_pipe(db)
            stale_hist = [
                {"role": "user", "content": f"I live in {secret_a}."},
                {"role": "assistant", "content": f"Noted, you live in {secret_a}."},
            ]

            # Seq B: /forget nonexistent_key
            p2.handle(ConversationRequest(
                message="/forget nonexistent_key", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))
            # Seq C: forget unrelated fact B
            p2.handle(ConversationRequest(
                message="/forget hobby", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))
            # Seq D: ordinary greeting
            p2.handle(ConversationRequest(
                message="Hello!", user_id="u1", profile_id="p1",
                conversation_id="c1", history=stale_hist, interaction_mode="chat",
            ))
            # Seq E: unrelated task (deterministic math / chat)
            p2.handle(ConversationRequest(
                message="What is 12 + 30?", user_id="u1", profile_id="p1",
                conversation_id="c1", history=stale_hist, interaction_mode="chat",
            ))
            # Seq F: failed/denied deletion
            s2.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                target_keys=("city",), confirmed=True, authenticated_user_id="attacker",
            ))
            # Seq G: partial deletion + recovery
            s2.put_fact(sc, "temp", "PartialTmp_3333")
            s2.execute_deletion(
                DeletionRequest(
                    user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                    op_id="op_seq_g", target_keys=("temp",), confirmed=True, authenticated_user_id="u1",
                ),
                derived_handlers={"idx": lambda _r, _t: (_ for _ in ()).throw(RuntimeError("offline"))},
            )
            s2.recover_pending_deletions("u1", "p1", derived_handlers={"idx": lambda _r, _t: None})

            # Replay stale history in English, Hindi, and Hinglish
            for q in (
                "Where do I live?",
                "मैं कहाँ रहता हूँ?",
                "Main kahan rehta hoon?",
            ):
                resp = p2.handle(ConversationRequest(
                    message=q, user_id="u1", profile_id="p1", conversation_id="c1",
                    history=stale_hist, memory_consent=True, interaction_mode="chat",
                ))
                prompt_dump = json.dumps(c2.captured[-1], ensure_ascii=False)
                self.assertNotIn(secret_a, prompt_dump)
                self.assertNotIn(secret_b, prompt_dump)
                self.assertIn("stale_history_invalidated_by_deletion_fence", resp.warnings)

    # --- NOVEL-03 & Sequences H, I ---
    def test_seq_h_i_novel_03_prose_checkpoint_and_short_word_safety(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "seq_hi.db"
            s, _p, _ = _new_pipe(db)
            sc_g = MemoryScope(user_id="u1", profile_id="p1", doc_id="", conversation_id="c1")
            sc_a = MemoryScope(user_id="u1", profile_id="p1", doc_id="doc_A", conversation_id="c2")
            sc_b = MemoryScope(user_id="u1", profile_id="p1", doc_id="doc_B", conversation_id="c3")
            s.set_consent(sc_g, allow_facts=True, allow_checkpoints=True)
            sentinel = "CrossDocSentinel_6192"
            s.put_fact(sc_g, "city", sentinel)
            s.put_fact(sc_g, "answer", "no")
            s.save_checkpoint(sc_a, {"last_city": sentinel})
            s.save_checkpoint(sc_b, {"note": f"User previously mentioned living in {sentinel}."})
            s.save_checkpoint(
                MemoryScope(user_id="u1", profile_id="p1", doc_id="doc_C", conversation_id="c4"),
                {"note": "User discussed innovation and technology roadmap."},
            )

            # Forget short word "no" -> zero collateral delete
            r_short = s.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                target_keys=("answer",), confirmed=True, authenticated_user_id="u1",
            ))
            self.assertEqual(r_short.affected_counts["conversation_checkpoints"], 0)

            # Forget sentinel city -> cleans BOTH structured doc_A and prose doc_B, spares doc_C
            r_city = s.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                target_keys=("city",), doc_id="", confirmed=True, authenticated_user_id="u1",
            ))
            self.assertEqual(r_city.affected_counts["conversation_checkpoints"], 2)
            with closing(sqlite3.connect(str(db))) as conn:
                rows = conn.execute("SELECT doc_id, state_json FROM conversation_checkpoints").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0][0], "doc_C")
            self.assertNotIn(sentinel, rows[0][1])

    # --- Sequences J & K: Reauthorization & valid fresh multi-turn continuity ---
    def test_seq_j_k_reauth_and_fresh_multiturn_continuity(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "seq_jk.db"
            s1, p1, _ = _new_pipe(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s1.set_consent(sc, allow_facts=True)
            old_val = "OldTown_8811"
            s1.put_fact(sc, "city", old_val)
            p1.handle(ConversationRequest(
                message="/forget city", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))

            # Restart into p2
            s2, p2, c2 = _new_pipe(db, reply="Coffee sounds great!")
            stale = [{"role": "user", "content": f"I live in {old_val}."}]

            # Turn 1 after restart: fresh user topic works, stale history dropped
            p2.handle(ConversationRequest(
                message="I love brewing filter coffee.",
                user_id="u1", profile_id="p1", conversation_id="c1",
                history=stale, memory_consent=True, interaction_mode="chat",
            ))
            self.assertNotIn(old_val, json.dumps(c2.captured[-1]))

            # Turn 2 after restart: canonical turn 1 IS preserved while stale caller history stays dropped!
            p2.handle(ConversationRequest(
                message="What drink did I just mention?",
                user_id="u1", profile_id="p1", conversation_id="c1",
                history=stale, memory_consent=True, interaction_mode="chat",
            ))
            dump_t2 = json.dumps(c2.captured[-1])
            self.assertNotIn(old_val, dump_t2)
            self.assertIn("filter coffee", dump_t2)

            # Explicit reauthorization with fresh fence succeeds; stale fence fails
            new_fv = s2.get_deletion_fence(sc, key="city")
            with self.assertRaises(MemoryVersionConflictError):
                s2.put_fact(sc, "city", old_val, expected_fence_version=0)
            res = s2.put_fact(sc, "city", "Bengaluru", expected_fence_version=new_fv)
            self.assertEqual(res.status, "written")

    # --- Sequence L: Cross-profile isolation ---
    def test_seq_l_cross_profile_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "seq_l.db"
            s, p, c = _new_pipe(db, user_id="u1", profile_id="prof_a")
            sc_a = MemoryScope(user_id="u1", profile_id="prof_a", conversation_id="c1")
            s.set_consent(sc_a, allow_facts=True)
            s.put_fact(sc_a, "city", "ProfASecret_555")
            s.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="prof_a", scope=DeletionScope.FACT,
                target_keys=("city",), confirmed=True, authenticated_user_id="u1",
            ))
            # prof_b has db_fv == 0 -> clean caller history stays usable
            vh_b = p.validate_history(
                [{"role": "user", "content": "Working on my novel."}],
                user_id="u1", profile_id="prof_b", conversation_id="c2",
            )
            self.assertFalse(vh_b.owner_tainted)
            self.assertEqual(vh_b.provenance, "caller_clean")

            # prof_a is tainted -> caller history invalidated
            vh_a = p.validate_history(
                [{"role": "user", "content": "I live in ProfASecret_555."}],
                user_id="u1", profile_id="prof_a", conversation_id="c1",
            )
            self.assertTrue(vh_a.owner_tainted)
            self.assertEqual(vh_a.messages, ())

    # --- Canonical History Consumer Boundary Audit ---
    def test_history_consumer_boundary_instrumentation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "audit.db"
            s1, p1, _ = _new_pipe(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s1.set_consent(sc, allow_facts=True)
            poison = "PoisonSentinel_9988"
            s1.put_fact(sc, "city", poison)
            p1.handle(ConversationRequest(
                message="/forget city", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))

            _s2, p2, c2 = _new_pipe(db)
            seen_by_consumers: dict[str, str] = {}

            import jvh.pipeline as pl_mod
            orig_route = pl_mod.route_message
            orig_corr = pl_mod.extract_correction_overrides
            orig_name = pl_mod.extract_user_name
            orig_rewrite = pl_mod._rewrite_query_with_history

            def spy_route(msg, history=None, has_book=False):
                seen_by_consumers["route_message"] = json.dumps(history)
                return orig_route(msg, history=history, has_book=has_book)

            def spy_corr(history, current_msg):
                seen_by_consumers["extract_correction_overrides"] = json.dumps(history)
                return orig_corr(history, current_msg)

            def spy_name(history, current_msg):
                seen_by_consumers["extract_user_name"] = json.dumps(history)
                return orig_name(history, current_msg)

            def spy_rewrite(query, history):
                seen_by_consumers["_rewrite_query_with_history"] = json.dumps(history)
                return orig_rewrite(query, history)

            with (
                patch.object(pl_mod, "route_message", side_effect=spy_route),
                patch.object(pl_mod, "extract_correction_overrides", side_effect=spy_corr),
                patch.object(pl_mod, "extract_user_name", side_effect=spy_name),
                patch.object(pl_mod, "_rewrite_query_with_history", side_effect=spy_rewrite),
            ):
                p2.handle(ConversationRequest(
                    message="Tell me more about that city in the book.",
                    user_id="u1", profile_id="p1", conversation_id="c1",
                    history=[{"role": "user", "content": f"It's actually {poison}, not OldCity."}],
                    memory_consent=True, interaction_mode="chat",
                ))

            for consumer, payload in seen_by_consumers.items():
                self.assertNotIn(poison, payload, f"Unvalidated history leaked to {consumer}!")
            self.assertNotIn(poison, json.dumps(c2.captured[-1]))

    # --- Sequence N: Retry with conflicting history snapshot ---
    def test_seq_n_retry_with_conflicting_history_stays_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "seq_n.db"
            s1, p1, _ = _new_pipe(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s1.set_consent(sc, allow_facts=True)
            secret = "RetryLeak_4040"
            s1.put_fact(sc, "city", secret)
            p1.handle(ConversationRequest(
                message="/forget city", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))

            _s2, p2, c2 = _new_pipe(db)
            for idx in range(3):
                p2.handle(ConversationRequest(
                    message="Where am I from?",
                    user_id="u1", profile_id="p1", conversation_id="c1",
                    history=[{"role": "user", "content": f"Attempt {idx}: I live in {secret}."}],
                    memory_consent=True, interaction_mode="chat",
                ))
                self.assertNotIn(secret, json.dumps(c2.captured[-1]))


if __name__ == "__main__":
    unittest.main()

