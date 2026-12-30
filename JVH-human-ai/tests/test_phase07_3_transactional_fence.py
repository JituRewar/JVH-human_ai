"""Phase 07.3 Deterministic Transactional Deletion-Fence Tests (ADV-07.2-01).

Covers TEST A through TEST L plus adjacent prompt-dispatch linearization checks,
using independent SQLite connections and deterministic barriers/hooks (no sleeps).
"""

from __future__ import annotations

import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from jvh.contracts import ConversationRequest
from jvh.memory import (
    DeletionRequest,
    DeletionResult,
    DeletionScope,
    DeletionStatus,
    MemoryScope,
    MemoryStore,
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
        self.on_chat = None

    def chat(self, **kwargs):
        self.captured.append(kwargs["messages"])
        if self.on_chat is not None:
            self.on_chat()
        return _FakeResp(self.reply)


def _setup(
    db: pathlib.Path,
    user_id: str = "u1",
    profile_id: str = "p1",
    reply: str = "Okay.",
) -> tuple[MemoryStore, MemoryStore, ConversationalPipeline, _FakeClient]:
    s_main = MemoryStore(db_path=db)
    s_ext = MemoryStore(db_path=db)
    client = _FakeClient(reply=reply)
    pipe = ConversationalPipeline(user_id=user_id, profile_id=profile_id, memory_store=s_main)
    pipe._client = client
    return s_main, s_ext, pipe, client


def _ext_delete(s_ext: MemoryStore, key: str, *, user_id: str = "u1", profile_id: str = "p1", op_id: str | None = None) -> DeletionResult:
    kwargs: dict = {
        "user_id": user_id,
        "profile_id": profile_id,
        "scope": DeletionScope.FACT,
        "target_keys": (key,),
        "confirmed": True,
        "authenticated_user_id": user_id,
    }
    if op_id is not None:
        kwargs["op_id"] = op_id
    return s_ext.execute_deletion(DeletionRequest(**kwargs))


class TestPhase073TransactionalFence(unittest.TestCase):
    # TEST A: External deletion occurs BEFORE local deletion transaction begins.
    def test_a_external_delete_before_local_tx(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_a.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "CityA_1111")
            s.put_fact(sc, "project", "ExtSecretA_9999")

            r_ext = _ext_delete(s_ext, "project")
            self.assertEqual(r_ext.pre_fence_version, 0)
            self.assertEqual(r_ext.fence_version, 1)
            self.assertTrue(r_ext.committed)

            p.handle(ConversationRequest(
                message="/forget city", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertEqual(p._clean_session_fences.get(("u1", "p1"), 0), 0)

            resp = p.handle(ConversationRequest(
                message="What project am I on?", user_id="u1", profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "It's actually ExtSecretA_9999, not OldProj."}],
                memory_consent=True, interaction_mode="chat",
            ))
            dump = json.dumps(c.captured[-1])
            self.assertNotIn("ExtSecretA_9999", dump)
            self.assertNotIn("ACTIVE CORRECTIONS", c.captured[-1][0]["content"])
            self.assertIn("stale_history_invalidated_by_deletion_fence", resp.warnings)

    # TEST B: External deletion occurs after pre-tx fence observation, before local BEGIN IMMEDIATE.
    def test_b_external_delete_after_pre_observation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_b.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "CityB_1111")
            s.put_fact(sc, "project", "ExtSecretB_9999")

            orig_exec = s.execute_deletion

            def hook(req, **kwargs):
                # Simulates reading 0 beforehand, then external connection commits fv=1 right before BEGIN IMMEDIATE.
                _ = s.get_max_deletion_fence("u1", "p1")
                _ext_delete(s_ext, "project")
                return orig_exec(req, **kwargs)

            with patch.object(s, "execute_deletion", side_effect=hook):
                p.handle(ConversationRequest(
                    message="/forget city", user_id="u1", profile_id="p1",
                    conversation_id="c1", memory_consent=True, interaction_mode="chat",
                ))
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertNotIn(("u1", "p1"), p._clean_session_fences)

            resp = p.handle(ConversationRequest(
                message="What project am I on?", user_id="u1", profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "My project is ExtSecretB_9999."}],
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertNotIn("ExtSecretB_9999", json.dumps(c.captured[-1]))
            self.assertIn("stale_history_invalidated_by_deletion_fence", resp.warnings)

    # TEST C: Two external deletions occur before local transaction.
    def test_c_two_external_deletions_before_local_tx(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_c.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "CityC_1111")
            s.put_fact(sc, "project", "ExtC1_7777")
            s.put_fact(sc, "hobby", "ExtC2_8888")

            r1 = _ext_delete(s_ext, "project")
            r2 = _ext_delete(s_ext, "hobby")
            self.assertEqual((r1.pre_fence_version, r1.fence_version), (0, 1))
            self.assertEqual((r2.pre_fence_version, r2.fence_version), (1, 2))

            p.handle(ConversationRequest(
                message="/forget city", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)
            p.handle(ConversationRequest(
                message="Tell me my project and hobby.", user_id="u1", profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "Project ExtC1_7777, hobby ExtC2_8888."}],
                memory_consent=True, interaction_mode="chat",
            ))
            dump = json.dumps(c.captured[-1])
            self.assertNotIn("ExtC1_7777", dump)
            self.assertNotIn("ExtC2_8888", dump)

    # TEST D: External deletion occurs AFTER local deletion commit.
    def test_d_external_delete_after_local_commit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_d.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "CityD_1111")
            s.put_fact(sc, "project", "ExtAfterD_9999")

            p.handle(ConversationRequest(
                message="/forget city", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))
            self.assertEqual(p._clean_session_fences.get(("u1", "p1")), 1)
            self.assertNotIn(("u1", "p1"), p._restart_tainted_owners)

            _ext_delete(s_ext, "project")
            resp = p.handle(ConversationRequest(
                message="What project am I on?", user_id="u1", profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "My project is ExtAfterD_9999."}],
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertNotIn("ExtAfterD_9999", json.dumps(c.captured[-1]))
            self.assertIn("stale_history_invalidated_by_deletion_fence", resp.warnings)

    # TEST E: Natural-language FORGET encounters an intervening concurrent deletion.
    def test_e_nl_forget_intervening_concurrent_deletion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_e.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "NlCityE_2222")
            s.put_fact(sc, "project", "NlExtSecretE_8888")

            orig_exec = s.execute_deletion

            def hook(req, **kwargs):
                _ext_delete(s_ext, "project")
                return orig_exec(req, **kwargs)

            with patch.object(s, "execute_deletion", side_effect=hook):
                p.handle(ConversationRequest(
                    message="Forget my city", user_id="u1", profile_id="p1",
                    conversation_id="c1", memory_consent=True, interaction_mode="chat",
                ))
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertNotIn(("u1", "p1"), p._clean_session_fences)

            resp = p.handle(ConversationRequest(
                message="What project am I on?", user_id="u1", profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "My project is NlExtSecretE_8888."}],
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertNotIn("NlExtSecretE_8888", json.dumps(c.captured[-1]))
            self.assertIn("stale_history_invalidated_by_deletion_fence", resp.warnings)

    # TEST F: Explicit /forget encounters an intervening concurrent deletion.
    def test_f_explicit_forget_intervening_concurrent_deletion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_f.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "SlashCityF_3333")
            s.put_fact(sc, "project", "SlashExtSecretF_7777")

            orig_exec = s.execute_deletion

            def hook(req, **kwargs):
                _ext_delete(s_ext, "project")
                return orig_exec(req, **kwargs)

            with patch.object(s, "execute_deletion", side_effect=hook):
                p.handle(ConversationRequest(
                    message="/forget city", user_id="u1", profile_id="p1",
                    conversation_id="c1", memory_consent=True, interaction_mode="chat",
                ))
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertNotIn(("u1", "p1"), p._clean_session_fences)

            resp = p.handle(ConversationRequest(
                message="What project am I on?", user_id="u1", profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "My project is SlashExtSecretF_7777."}],
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertNotIn("SlashExtSecretF_7777", json.dumps(c.captured[-1]))
            self.assertIn("stale_history_invalidated_by_deletion_fence", resp.warnings)

    # TEST G: No-op deletion follows an intervening deletion.
    def test_g_noop_deletion_after_intervening_deletion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_g.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "project", "ExtNoopG_4444")
            _ext_delete(s_ext, "project")

            p.handle(ConversationRequest(
                message="/forget nonexistent_key", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertNotIn(("u1", "p1"), p._clean_session_fences)

            p.handle(ConversationRequest(
                message="What project?", user_id="u1", profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "My project is ExtNoopG_4444."}],
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertNotIn("ExtNoopG_4444", json.dumps(c.captured[-1]))

    # TEST H: Failed / rolled-back deletion follows an intervening deletion.
    def test_h_failed_deletion_after_intervening_deletion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_h.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "project", "ExtFailH_5555")
            _ext_delete(s_ext, "project")

            # Rolled-back / failed deletion exposes pre_fence_version=None, committed=False, fence_version=0
            with patch.object(s, "_bump_fence", side_effect=RuntimeError("simulated_tx_failure")):
                r_fail = s.execute_deletion(DeletionRequest(
                    user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                    target_keys=("city",), confirmed=True, authenticated_user_id="u1",
                ))
            self.assertFalse(r_fail.ok)
            self.assertFalse(r_fail.committed)
            self.assertIsNone(r_fail.pre_fence_version)
            self.assertEqual(r_fail.fence_version, 0)
            self.assertFalse(p._apply_deletion_result("u1", "p1", r_fail))

            # Next turn still catches intervening deletion via validate_history
            p.handle(ConversationRequest(
                message="What project?", user_id="u1", profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "My project is ExtFailH_5555."}],
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertNotIn("ExtFailH_5555", json.dumps(c.captured[-1]))

    # TEST I: Idempotent deletion replay follows an intervening deletion.
    def test_i_idempotent_replay_after_intervening_deletion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_i.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "CityI_1111")
            s.put_fact(sc, "project", "ExtReplayI_6666")
            r1 = s.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                op_id="op_replay_i", target_keys=("city",), confirmed=True, authenticated_user_id="u1",
            ))
            self.assertTrue(p._apply_deletion_result("u1", "p1", r1))
            self.assertEqual(p._clean_session_fences.get(("u1", "p1")), 1)

            _ext_delete(s_ext, "project")
            r_replay = s.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                op_id="op_replay_i", target_keys=("city",), confirmed=True, authenticated_user_id="u1",
            ))
            self.assertEqual(r_replay.status, DeletionStatus.ALREADY_ABSENT)
            self.assertFalse(r_replay.committed)
            self.assertIsNone(r_replay.pre_fence_version)
            self.assertFalse(p._apply_deletion_result("u1", "p1", r_replay))

            p.handle(ConversationRequest(
                message="What project?", user_id="u1", profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "My project is ExtReplayI_6666."}],
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertNotIn("ExtReplayI_6666", json.dumps(c.captured[-1]))

    # TEST J: Legitimate local deletion with no interference preserves valid sanitized history.
    def test_j_clean_local_deletion_preserves_valid_history(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_j.db"
            s, _s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "DeletedCityJ_1234")
            p.handle(ConversationRequest(
                message="/forget city", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))
            self.assertNotIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertEqual(p._clean_session_fences.get(("u1", "p1")), 1)
            p.handle(ConversationRequest(
                message="What hobby did I mention?", user_id="u1", profile_id="p1",
                conversation_id="c1",
                history=[
                    {"role": "user", "content": "I live in DeletedCityJ_1234 and I love woodworking."},
                    {"role": "assistant", "content": "Woodworking is great!"},
                ],
                memory_consent=True, interaction_mode="chat",
            ))
            dump = json.dumps(c.captured[-1])
            self.assertNotIn("DeletedCityJ_1234", dump)
            self.assertIn("woodworking", dump)

    # TEST K: Concurrent deletion under unrelated authorized profile does not taint independent profile.
    def test_k_other_profile_deletion_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_k.db"
            s, s_ext, p, c = _setup(db)
            sc_b = MemoryScope(user_id="u1", profile_id="prof_b", conversation_id="c2")
            s.set_consent(sc_b, allow_facts=True)
            s.put_fact(sc_b, "city", "ProfBCityK_9999")
            _ext_delete(s_ext, "city", user_id="u1", profile_id="prof_b")

            p.handle(ConversationRequest(
                message="Remind me of my story topic.", user_id="u1", profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "I am writing about deep-sea exploration."}],
                memory_consent=True, interaction_mode="chat",
            ))
            self.assertNotIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertIn("deep-sea exploration", json.dumps(c.captured[-1]))

    # TEST L: Stale deletion result cannot overwrite newer verified session state.
    def test_l_stale_deletion_result_cannot_overwrite_newer_state(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_l.db"
            s, _s_ext, p, _c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "City1")
            s.put_fact(sc, "hobby", "Hobby2")

            r1 = s.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                target_keys=("city",), confirmed=True, authenticated_user_id="u1",
            ))
            self.assertTrue(p._apply_deletion_result("u1", "p1", r1))
            self.assertEqual(p._clean_session_fences.get(("u1", "p1")), 1)

            r2 = s.execute_deletion(DeletionRequest(
                user_id="u1", profile_id="p1", scope=DeletionScope.FACT,
                target_keys=("hobby",), confirmed=True, authenticated_user_id="u1",
            ))
            self.assertTrue(p._apply_deletion_result("u1", "p1", r2))
            self.assertEqual(p._clean_session_fences.get(("u1", "p1")), 2)

            # Now apply stale r1 (pre=0, post=1) against clean_fv=2 -> rejected, fence stays 2, owner tainted!
            stale = DeletionResult(
                ok=True, status=DeletionStatus.DELETED, op_id="stale_op",
                scope=DeletionScope.FACT, fence_version=1, pre_fence_version=0, committed=True,
            )
            self.assertFalse(p._apply_deletion_result("u1", "p1", stale))
            self.assertEqual(p._clean_session_fences.get(("u1", "p1")), 2)
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)

    # Adjacent dispatch check: external deletion occurs AFTER history validation and BEFORE _call_ollama.
    def test_dispatch_linearization_catches_late_deletion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_dispatch.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "project", "DispatchSecret_5050")

            orig_resolve = p._resolve_think

            def late_delete(*args, **kwargs):
                _ext_delete(s_ext, "project")
                return orig_resolve(*args, **kwargs)

            with patch.object(p, "_resolve_think", side_effect=late_delete):
                resp = p.handle(ConversationRequest(
                    message="Summarize my project.", user_id="u1", profile_id="p1",
                    conversation_id="c1",
                    history=[{"role": "user", "content": "My project is DispatchSecret_5050."}],
                    memory_consent=True, interaction_mode="chat",
                ))
            self.assertNotIn("DispatchSecret_5050", json.dumps(c.captured[-1]))
            self.assertIn("stale_history_invalidated_at_dispatch", resp.warnings)
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)

    # In-flight deletion during model inference prevents recording stale turn into _canonical_turns.
    def test_inflight_deletion_blocks_canonical_turn_recording(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "test_inflight.db"
            s, s_ext, p, c = _setup(db, reply="You mentioned InFlightSecret_6060.")
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "project", "InFlightSecret_6060")

            c.on_chat = lambda: _ext_delete(s_ext, "project")
            p.handle(ConversationRequest(
                message="Remember InFlightSecret_6060 is my project.", user_id="u1", profile_id="p1",
                conversation_id="c1", memory_consent=True, interaction_mode="chat",
            ))
            c.on_chat = None
            # Canonical buffer must NOT contain the in-flight turn.
            self.assertEqual(p._canonical_turns, {})
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)


if __name__ == "__main__":
    unittest.main()

