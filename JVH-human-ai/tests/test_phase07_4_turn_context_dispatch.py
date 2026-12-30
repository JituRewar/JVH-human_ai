"""Phase 07.4 Deterministic Concurrency, Turn-Local Context & Guarded Dispatch Tests.

Covers TEST A through TEST O from the Phase 07.4 specification using independent
SQLite connections, explicit synchronization barriers/events, controlled model stubs,
and synthetic sentinels inside temporary directories.
"""

from __future__ import annotations

from contextlib import closing
import json
import pathlib
import sqlite3
import tempfile
import threading
import unittest
import warnings
from unittest.mock import patch

from jvh.contracts import ConversationRequest
from jvh.memory import (
    DeletionRequest,
    DeletionScope,
    MemoryScope,
    MemoryStore,
)
from jvh.pipeline import ConversationalPipeline, TurnContext


class _FakeResp:
    def __init__(self, text: str = "Acknowledged.") -> None:
        self.message = type("_M", (), {"content": text})()
        self.done_reason = "stop"
        self.prompt_eval_count = 10
        self.eval_count = 5
        self.eval_duration = 1_000_000


class _FakeClient:
    def __init__(self, replies: list[str] | str = "Acknowledged.") -> None:
        self._replies = [replies] if isinstance(replies, str) else list(replies)
        self._idx = 0
        self.captured: list[list[dict[str, str]]] = []
        self.on_chat_calls: dict[int, object] = {}

    def chat(self, **kwargs):
        call_num = len(self.captured)
        self.captured.append(json.loads(json.dumps(kwargs["messages"])))
        cb = self.on_chat_calls.get(call_num)
        if callable(cb):
            cb()
        if self._idx < len(self._replies):
            text = self._replies[self._idx]
            self._idx += 1
        else:
            text = self._replies[-1]
        return _FakeResp(text)


def _setup(
    db: pathlib.Path,
    *,
    user_id: str = "u1",
    profile_id: str = "p1",
    replies: list[str] | str = "Acknowledged.",
):
    s_main = MemoryStore(db_path=db)
    s_ext = MemoryStore(db_path=db)
    client = _FakeClient(replies=replies)
    pipe = ConversationalPipeline(user_id=user_id, profile_id=profile_id, memory_store=s_main)
    pipe._client = client
    return s_main, s_ext, pipe, client


def _ext_delete(
    s_ext: MemoryStore,
    key: str,
    *,
    user_id: str = "u1",
    profile_id: str = "p1",
):
    return s_ext.execute_deletion(
        DeletionRequest(
            user_id=user_id,
            profile_id=profile_id,
            scope=DeletionScope.FACT,
            target_keys=(key,),
            confirmed=True,
            authenticated_user_id=user_id,
        )
    )


class TestPhase074TurnContextDispatch(unittest.TestCase):
    # TEST A: Natural-language FORGET + intervening external deletion in the same turn.
    def test_a_nl_forget_intervening_external_delete_same_turn(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "a.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "LocalCity_A111")
            s.put_fact(sc, "project", "ConcurrentSecret_A999")

            orig_exec = s.execute_deletion

            def hook(req, **kwargs):
                _ext_delete(s_ext, "project")
                return orig_exec(req, **kwargs)

            with patch.object(s, "execute_deletion", side_effect=hook):
                resp = p.handle(ConversationRequest(
                    message="Forget my city",
                    user_id="u1",
                    profile_id="p1",
                    conversation_id="c1",
                    history=[{"role": "user", "content": "My project is ConcurrentSecret_A999."}],
                    memory_consent=True,
                    interaction_mode="chat",
                ))
            payload = json.dumps(c.captured[-1])
            self.assertNotIn("ConcurrentSecret_A999", payload)
            self.assertNotIn("LocalCity_A111", payload)
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertIn("stale_history_invalidated_by_deletion_fence", resp.warnings)

    # TEST B: Explicit /forget + intervening external deletion.
    def test_b_explicit_forget_intervening_external_delete(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "b.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "LocalCity_B111")
            s.put_fact(sc, "project", "ConcurrentSecret_B999")

            orig_exec = s.execute_deletion

            def hook(req, **kwargs):
                _ext_delete(s_ext, "project")
                return orig_exec(req, **kwargs)

            with patch.object(s, "execute_deletion", side_effect=hook):
                p.handle(ConversationRequest(
                    message="/forget city",
                    user_id="u1",
                    profile_id="p1",
                    conversation_id="c1",
                    memory_consent=True,
                    interaction_mode="chat",
                ))
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertEqual(p._clean_session_fences, {})

            p.handle(ConversationRequest(
                message="What is my project?",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "My project is ConcurrentSecret_B999."}],
                memory_consent=True,
                interaction_mode="chat",
            ))
            self.assertNotIn("ConcurrentSecret_B999", json.dumps(c.captured[-1]))

    # TEST C: Already-tainted owner retrieves a memory that is deleted before dispatch.
    def test_c_tainted_owner_memory_deleted_before_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "c.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "old", "OldFact_C000")
            s.put_fact(sc, "project", "TaintedSecret_C999")
            _ext_delete(s_ext, "old")

            orig_resolve = p._resolve_think

            def late_del(*args, **kwargs):
                _ext_delete(s_ext, "project")
                return orig_resolve(*args, **kwargs)

            with patch.object(p, "_resolve_think", side_effect=late_del):
                resp = p.handle(ConversationRequest(
                    message="Summarize my project.",
                    user_id="u1",
                    profile_id="p1",
                    conversation_id="c1",
                    history=[],
                    memory_consent=True,
                    interaction_mode="chat",
                ))
            self.assertNotIn("TaintedSecret_C999", json.dumps(c.captured[-1]))
            self.assertIn("stale_history_invalidated_at_dispatch", resp.warnings)

    # TEST D: External deletion commits after prompt construction but before model submission.
    def test_d_delete_after_prompt_build_before_submit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "d.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "project", "LateDelete_D888")

            orig_resolve = p._resolve_think

            def late_del(*args, **kwargs):
                _ext_delete(s_ext, "project")
                return orig_resolve(*args, **kwargs)

            with patch.object(p, "_resolve_think", side_effect=late_del):
                resp = p.handle(ConversationRequest(
                    message="Tell me my project.",
                    user_id="u1",
                    profile_id="p1",
                    conversation_id="c1",
                    history=[{"role": "user", "content": "My project is LateDelete_D888."}],
                    memory_consent=True,
                    interaction_mode="chat",
                ))
            self.assertNotIn("LateDelete_D888", json.dumps(c.captured[-1]))
            self.assertIn("stale_history_invalidated_at_dispatch", resp.warnings)

    # TEST E: External deletion commits during first model call.
    def test_e_delete_during_initial_model_call(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "e.db"
            s, s_ext, p, c = _setup(db, replies="Your project is InFlight_E777.")
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "project", "InFlight_E777")
            c.on_chat_calls[0] = lambda: _ext_delete(s_ext, "project")

            p.handle(ConversationRequest(
                message="What is my project?",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "My project is InFlight_E777."}],
                memory_consent=True,
                interaction_mode="chat",
            ))
            self.assertEqual(len(p._canonical_turns), 0)
            self.assertIn(("u1", "p1"), p._restart_tainted_owners)

    # TEST F: Corrective retry attempts to reuse pre-deletion messages.
    def test_f_corrective_retry_rebuilds_after_delete(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "f.db"
            s, s_ext, p, c = _setup(
                db,
                replies=[
                    "I searched Google and found RetrySecret_F888.",
                    "I do not have web browsing access.",
                ],
            )
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "project", "RetrySecret_F888")
            c.on_chat_calls[0] = lambda: _ext_delete(s_ext, "project")

            resp = p.handle(ConversationRequest(
                message="What is my project?",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "My project is RetrySecret_F888."}],
                memory_consent=True,
                interaction_mode="chat",
            ))
            self.assertEqual(len(c.captured), 2)
            self.assertNotIn("RetrySecret_F888", json.dumps(c.captured[1]))
            self.assertIn("stale_context_rebuilt_before_retry", resp.warnings)
            self.assertEqual(len(p._canonical_turns), 0)

    # TEST G: Two threads sharing one ConversationalPipeline instance.
    def test_g_two_threads_same_pipeline_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "g.db"
            s, _s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "project", "ThreadSecret_G777")

            a_ready = threading.Event()
            b_done = threading.Event()
            orig_resolve = p._resolve_think

            def pause_a(*args, **kwargs):
                if threading.current_thread().name == "ThreadA":
                    a_ready.set()
                    b_done.wait(timeout=5.0)
                return orig_resolve(*args, **kwargs)

            box: dict[str, list[str]] = {}

            def run_a():
                with patch.object(p, "_resolve_think", side_effect=pause_a):
                    r = p.handle(ConversationRequest(
                        message="Summarize my project.",
                        user_id="u1",
                        profile_id="p1",
                        conversation_id="c1",
                        history=[{"role": "user", "content": "My project is ThreadSecret_G777."}],
                        memory_consent=True,
                        interaction_mode="chat",
                    ))
                    box["warnings"] = list(r.warnings)

            def run_b():
                a_ready.wait(timeout=5.0)
                p.handle(ConversationRequest(
                    message="/forget project",
                    user_id="u1",
                    profile_id="p1",
                    conversation_id="c1",
                    memory_consent=True,
                    interaction_mode="chat",
                ))
                b_done.set()

            ta = threading.Thread(target=run_a, name="ThreadA")
            tb = threading.Thread(target=run_b, name="ThreadB")
            ta.start()
            tb.start()
            ta.join(timeout=5.0)
            tb.join(timeout=5.0)

            self.assertNotIn("ThreadSecret_G777", json.dumps(c.captured[-1]))
            self.assertIn("stale_history_invalidated_at_dispatch", box.get("warnings", []))

    # TEST H: Multiple concurrent external deletions.
    def test_h_multiple_concurrent_external_deletions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "h.db"
            s, s_ext1, p, c = _setup(db)
            s_ext2 = MemoryStore(db_path=db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "f1", "MultiDel_H111")
            s.put_fact(sc, "f2", "MultiDel_H222")
            s.put_fact(sc, "f3", "MultiDel_H333")

            barrier = threading.Barrier(3, timeout=5.0)

            def del_worker(store: MemoryStore, key: str):
                barrier.wait()
                _ext_delete(store, key)

            t1 = threading.Thread(target=del_worker, args=(s_ext1, "f1"))
            t2 = threading.Thread(target=del_worker, args=(s_ext2, "f2"))
            t1.start()
            t2.start()
            barrier.wait()
            p.handle(ConversationRequest(
                message="/forget f3",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                memory_consent=True,
                interaction_mode="chat",
            ))
            t1.join(timeout=5.0)
            t2.join(timeout=5.0)

            self.assertEqual(s.get_max_deletion_fence("u1", "p1"), 3)
            p.handle(ConversationRequest(
                message="Recall all facts.",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "MultiDel_H111 MultiDel_H222 MultiDel_H333"}],
                memory_consent=True,
                interaction_mode="chat",
            ))
            payload = json.dumps(c.captured[-1])
            self.assertNotIn("MultiDel_H111", payload)
            self.assertNotIn("MultiDel_H222", payload)
            self.assertNotIn("MultiDel_H333", payload)

    # TEST I: Failed deletion followed by model dispatch.
    def test_i_failed_deletion_does_not_authorize_stale_history(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "i.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "FailDelSecret_I111")
            _ext_delete(s_ext, "city")

            with patch.object(s, "_bump_fence", side_effect=RuntimeError("boom")):
                p.handle(ConversationRequest(
                    message="/forget other",
                    user_id="u1",
                    profile_id="p1",
                    conversation_id="c1",
                    memory_consent=True,
                    interaction_mode="chat",
                ))
            p.handle(ConversationRequest(
                message="What city?",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "FailDelSecret_I111"}],
                memory_consent=True,
                interaction_mode="chat",
            ))
            self.assertNotIn("FailDelSecret_I111", json.dumps(c.captured[-1]))

    # TEST J: No-op deletion followed by stale history replay.
    def test_j_noop_deletion_does_not_authorize_stale_history(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "j.db"
            s, s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "city", "NoOpSecret_J111")
            _ext_delete(s_ext, "city")

            p.handle(ConversationRequest(
                message="/forget nonexistent",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                memory_consent=True,
                interaction_mode="chat",
            ))
            p.handle(ConversationRequest(
                message="What city?",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "NoOpSecret_J111"}],
                memory_consent=True,
                interaction_mode="chat",
            ))
            self.assertNotIn("NoOpSecret_J111", json.dumps(c.captured[-1]))

    # TEST K: Concurrent deletion in another unrelated profile.
    def test_k_unrelated_profile_deletion_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "k.db"
            s, s_ext, p, c = _setup(db, user_id="u1", profile_id="p1")
            sc1 = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            sc2 = MemoryScope(user_id="u1", profile_id="p2", conversation_id="c2")
            s.set_consent(sc1, allow_facts=True)
            s.set_consent(sc2, allow_facts=True)
            s.put_fact(sc2, "secret", "OtherProfile_K999")

            orig_resolve = p._resolve_think

            def del_other(*args, **kwargs):
                _ext_delete(s_ext, "secret", user_id="u1", profile_id="p2")
                return orig_resolve(*args, **kwargs)

            with patch.object(p, "_resolve_think", side_effect=del_other):
                resp = p.handle(ConversationRequest(
                    message="What planet?",
                    user_id="u1",
                    profile_id="p1",
                    conversation_id="c1",
                    history=[{"role": "user", "content": "We are studying Jupiter moons."}],
                    memory_consent=True,
                    interaction_mode="chat",
                ))
            self.assertIn("Jupiter moons", json.dumps(c.captured[-1]))
            self.assertNotIn(("u1", "p1"), p._restart_tainted_owners)
            self.assertEqual(resp.warnings, [])

    # TEST L: Valid fresh history after deletion.
    def test_l_valid_fresh_history_retained_after_deletion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "l.db"
            s, s_ext, p, c = _setup(db, replies=["Noted Saturn.", "You mentioned Saturn."])
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "old", "OldSecret_L111")
            _ext_delete(s_ext, "old")

            p.handle(ConversationRequest(
                message="Remember in chat we like Saturn.",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "OldSecret_L111"}],
                memory_consent=True,
                interaction_mode="chat",
            ))
            p.handle(ConversationRequest(
                message="What planet did we mention?",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                history=[{"role": "user", "content": "OldSecret_L111"}],
                memory_consent=True,
                interaction_mode="chat",
            ))
            payload = json.dumps(c.captured[-1])
            self.assertNotIn("OldSecret_L111", payload)
            self.assertIn("Saturn", payload)

    # TEST M: Repeated context invalidation hits bounded rebuild budget and aborts safely.
    def test_m_repeated_invalidation_hits_rebuild_budget(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "m.db"
            s, _s_ext, p, c = _setup(db)
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)

            counter = {"n": 0}

            def always_advancing_fence(uid: str, pid: str) -> int:
                counter["n"] += 1
                return counter["n"]

            with patch.object(s, "get_max_deletion_fence", side_effect=always_advancing_fence):
                resp = p.handle(ConversationRequest(
                    message="Hello?",
                    user_id="u1",
                    profile_id="p1",
                    conversation_id="c1",
                    history=[{"role": "user", "content": "Secret_M111"}],
                    memory_consent=True,
                    interaction_mode="chat",
                ))
            self.assertEqual(len(c.captured), 0)
            self.assertIn("context_rebuild_budget_exhausted", resp.warnings)
            self.assertIn("concurrent privacy updates", resp.answer)

    # TEST N: In-flight response cannot reintroduce forgotten info into canonical turns or DB.
    def test_n_inflight_response_cannot_reintroduce_forgotten_info(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "n.db"
            s, s_ext, p, c = _setup(db, replies="Sure, your secret is Reintro_N999.")
            sc = MemoryScope(user_id="u1", profile_id="p1", conversation_id="c1")
            s.set_consent(sc, allow_facts=True)
            s.put_fact(sc, "token", "Reintro_N999")
            c.on_chat_calls[0] = lambda: _ext_delete(s_ext, "token")

            p.handle(ConversationRequest(
                message="What is my token?",
                user_id="u1",
                profile_id="p1",
                conversation_id="c1",
                history=[],
                memory_consent=True,
                interaction_mode="chat",
            ))
            # Neither DB nor canonical turn buffer holds the deleted sentinel.
            self.assertEqual(s.get_memories("u1", "p1"), {})
            self.assertNotIn("Reintro_N999", json.dumps(p._canonical_turns))

    # TEST O: Database connection cleanup produces zero ResourceWarnings even on exceptions.
    def test_o_sqlite_connection_cleanup_on_exception(self) -> None:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)
            with tempfile.TemporaryDirectory() as td:
                db = pathlib.Path(td) / "o.db"
                store = MemoryStore(db_path=db)
                with closing(sqlite3.connect(str(db))) as conn:
                    self.assertIsNotNone(conn.execute("SELECT 1").fetchone())
                with self.assertRaises(sqlite3.OperationalError):
                    with closing(store._connect()) as conn:
                        conn.execute("SELECT * FROM definitely_missing_table")
        rw = [w for w in caught if issubclass(w.category, ResourceWarning)]
        self.assertEqual(len(rw), 0, f"Unexpected ResourceWarnings: {[str(w.message) for w in rw]}")


if __name__ == "__main__":
    unittest.main()

