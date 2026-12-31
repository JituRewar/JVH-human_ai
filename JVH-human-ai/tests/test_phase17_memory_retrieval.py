"""Phase 17 unit & integration tests: adaptive semantic memory retrieval."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import threading
import unittest

from jvh.memory import (
    DeletionRequest,
    DeletionScope,
    MemoryProvenance,
    MemoryRecord,
    MemoryScope,
    MemoryStore,
)
from jvh.memory_retrieval import (
    DerivedMemoryIndex,
    LocalHybridConceptEmbedder,
    RetrievalBudget,
    SemanticMemoryQuery,
    TemporalValidity,
    assess_memory_necessity,
    classify_fact_temporal_validity,
    cosine_similarity,
    format_retrieved_memory_block,
    retrieve_memories,
)

REF_CLOCK = datetime(2026, 12, 31, 10, 0, 0, tzinfo=timezone.utc)


def _make_store_with_consent(td: str, uid: str = "alice", pid: str = "p_alice") -> tuple[MemoryStore, MemoryScope]:
    store = MemoryStore(Path(td) / "mem.db")
    sc = MemoryScope(user_id=uid, profile_id=pid)
    store.set_consent(sc, allow_facts=True, allow_checkpoints=True, allow_messages=True)
    return store, sc


def _rec(
    fid: int,
    sc: MemoryScope,
    key: str,
    value: str,
    *,
    subject: str = "user",
    status: str = "approved",
    valid_at: str | None = None,
    invalid_at: str | None = None,
    expired_at: str | None = None,
    updated_at: str = "2026-12-20T10:00:00Z",
) -> MemoryRecord:
    return MemoryRecord(
        fact_id=fid,
        scope=sc,
        key=key,
        value=value,
        status=status,
        version=1,
        provenance=MemoryProvenance(
            source_type="user_explicit",
            source_role="user",
            source_message_id=f"m_{fid}",
            source_conversation_id="c1",
            created_at=updated_at,
            updated_at=updated_at,
        ),
        subject=subject,
        confidence=1.0,
        valid_at=valid_at,
        invalid_at=invalid_at,
        expired_at=expired_at,
    )


class TestPhase17MemoryRetrieval(unittest.TestCase):
    def test_necessity_skips_greeting_arithmetic_grammar_external_draft(self) -> None:
        self.assertFalse(assess_memory_necessity("Hi!").needed)
        self.assertFalse(assess_memory_necessity("What is 12 * 7?").needed)
        self.assertFalse(
            assess_memory_necessity(
                "Correct the grammar of this sentence: He go home.",
                context_mode="grammar_correction",
            ).needed
        )
        self.assertFalse(
            assess_memory_necessity(
                "Draft an email to my client about the release.",
                is_external_draft=True,
            ).needed
        )
        nec = assess_memory_necessity("What programming language do I prefer?")
        self.assertTrue(nec.needed)
        self.assertTrue(nec.explicit_recall)
        nec_hist = assess_memory_necessity("Where did I used to live before?")
        self.assertTrue(nec_hist.needed)
        self.assertTrue(nec_hist.historical_requested)

    def test_semantic_paraphrase_recall_without_exact_keywords(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store, sc = _make_store_with_consent(td)
            store.put_fact(sc, "backend_lang", "I prefer Go for backend development.", request_permission=True)
            store.put_fact(sc, "coffee", "I drink black coffee.", request_permission=True)
            idx = DerivedMemoryIndex(store)
            try:
                res = retrieve_memories(
                    SemanticMemoryQuery(
                        scope=sc,
                        query_text="What language should I use for my server-side project, based on my usual preference?",
                        reference_time=REF_CLOCK,
                        retrieval_method="hybrid_adaptive",
                    ),
                    memory_store=store,
                    derived_index=idx,
                )
                keys = [c.key for c in res.selected]
                self.assertIn("backend_lang", keys)
                self.assertNotIn("coffee", keys)
                self.assertEqual(res.extra_inference_calls, 0)
            finally:
                idx.close()

    def test_multilingual_hinglish_and_hindi_recall(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store, sc = _make_store_with_consent(td)
            store.put_fact(sc, "reply_style", "I prefer short answers.", request_permission=True)
            store.put_fact(sc, "city", "I live in Jaipur.", request_permission=True)
            idx = DerivedMemoryIndex(store)
            try:
                r_hinglish = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="Mujhe kis type ke replies pasand hain?", reference_time=REF_CLOCK),
                    memory_store=store,
                    derived_index=idx,
                )
                self.assertIn("reply_style", [c.key for c in r_hinglish.selected])

                r_hindi = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="मुझे किस तरह के जवाब पसंद हैं?", reference_time=REF_CLOCK),
                    memory_store=store,
                    derived_index=idx,
                )
                self.assertIn("reply_style", [c.key for c in r_hindi.selected])

                r_typo = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="mera shhr kahan hai?", reference_time=REF_CLOCK),
                    memory_store=store,
                    derived_index=idx,
                )
                self.assertIn("city", [c.key for c in r_typo.selected])
            finally:
                idx.close()

    def test_cross_user_and_cross_profile_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store, sc_alice = _make_store_with_consent(td, "alice", "p_alice")
            sc_bob = MemoryScope(user_id="bob", profile_id="p_bob")
            sc_alice_p2 = MemoryScope(user_id="alice", profile_id="p_work")
            store.set_consent(sc_bob, allow_facts=True)
            store.set_consent(sc_alice_p2, allow_facts=True)

            store.put_fact(sc_alice, "backend_lang", "Alice prefers Rust ALICESECRET", request_permission=True)
            store.put_fact(sc_bob, "backend_lang", "Bob prefers Ruby BOBSECRET", request_permission=True)
            store.put_fact(sc_alice_p2, "backend_lang", "Work profile uses Java WORKSECRET", request_permission=True)

            idx = DerivedMemoryIndex(store)
            try:
                res_bob = retrieve_memories(
                    SemanticMemoryQuery(scope=sc_bob, query_text="What backend language do I prefer?", reference_time=REF_CLOCK),
                    memory_store=store,
                    derived_index=idx,
                )
                vals_bob = " ".join(c.value for c in res_bob.selected)
                self.assertIn("BOBSECRET", vals_bob)
                self.assertNotIn("ALICESECRET", vals_bob)
                self.assertNotIn("WORKSECRET", vals_bob)
            finally:
                idx.close()

    def test_entity_subject_disambiguation_blocks_third_party_as_user_fact(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store, sc = _make_store_with_consent(td)
            records = [
                _rec(1, sc, "user_lang", "I prefer Go for backend development.", subject="user"),
                _rec(2, sc, "rahul_lang", "Rahul prefers Python for backend development.", subject="rahul"),
            ]
            idx = DerivedMemoryIndex(store, register_deletion_handler=False)
            try:
                r_user = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="What backend language do I prefer?", reference_time=REF_CLOCK),
                    derived_index=idx,
                    records_override=records,
                )
                self.assertEqual([c.key for c in r_user.selected], ["user_lang"])

                r_rahul = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="What backend language does Rahul prefer?", reference_time=REF_CLOCK),
                    derived_index=idx,
                    records_override=records,
                )
                self.assertIn("rahul_lang", [c.key for c in r_rahul.selected])
            finally:
                idx.close()

    def test_temporal_validity_separates_current_planned_cancelled_historical(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store, sc = _make_store_with_consent(td)
            r_cur = _rec(1, sc, "current_city", "I live in Jaipur.", status="approved")
            r_old = _rec(2, sc, "former_city", "I used to live in Pune.", status="superseded")
            r_plan = _rec(3, sc, "relocation_plan", "I am moving to Bengaluru next month.", valid_at="2027-02-01T00:00:00Z")
            r_cancel = _rec(4, sc, "cancelled_relocation", "My relocation to Delhi was cancelled.")
            r_inv = _rec(5, sc, "invalidated_city", "I live in Kolkata.", status="invalidated")

            self.assertEqual(classify_fact_temporal_validity(r_cur, reference_time=REF_CLOCK), TemporalValidity.CURRENT)
            self.assertEqual(classify_fact_temporal_validity(r_old, reference_time=REF_CLOCK), TemporalValidity.SUPERSEDED)
            self.assertEqual(classify_fact_temporal_validity(r_plan, reference_time=REF_CLOCK), TemporalValidity.PLANNED)
            self.assertEqual(classify_fact_temporal_validity(r_cancel, reference_time=REF_CLOCK), TemporalValidity.CANCELLED)
            self.assertEqual(classify_fact_temporal_validity(r_inv, reference_time=REF_CLOCK), TemporalValidity.INVALIDATED)

            idx = DerivedMemoryIndex(store, register_deletion_handler=False)
            try:
                all_recs = [r_cur, r_old, r_plan, r_cancel, r_inv]
                res_now = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="Where do I currently live?", reference_time=REF_CLOCK),
                    derived_index=idx,
                    records_override=all_recs,
                )
                now_keys = [c.key for c in res_now.selected]
                self.assertIn("current_city", now_keys)
                self.assertNotIn("former_city", now_keys)
                self.assertNotIn("cancelled_relocation", now_keys)
                self.assertNotIn("invalidated_city", now_keys)

                res_hist = retrieve_memories(
                    SemanticMemoryQuery(
                        scope=sc,
                        query_text="Where did I used to live before?",
                        include_historical=True,
                        reference_time=REF_CLOCK,
                    ),
                    derived_index=idx,
                    records_override=all_recs,
                )
                hist_keys = [c.key for c in res_hist.selected]
                self.assertIn("former_city", hist_keys)
                self.assertNotIn("invalidated_city", hist_keys)
            finally:
                idx.close()

    def test_deletion_handler_purges_derived_index_and_prevents_resurrection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store, sc = _make_store_with_consent(td)
            store.put_fact(sc, "secret_note", "My secret code is TOPSECRET_7741.", request_permission=True)
            idx = DerivedMemoryIndex(store, register_deletion_handler=True)
            try:
                before = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="What is my secret code?", reference_time=REF_CLOCK),
                    memory_store=store,
                    derived_index=idx,
                )
                self.assertTrue(any("TOPSECRET_7741" in c.value for c in before.selected))

                del_res = store.execute_deletion(
                    DeletionRequest(
                        user_id=sc.user_id,
                        profile_id=sc.profile_id,
                        scope=DeletionScope.FACT,
                        target_keys=("secret_note",),
                        confirmed=True,
                        authenticated_user_id=sc.user_id,
                    )
                )
                self.assertTrue(del_res.ok)

                after = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="What is my secret code?", reference_time=REF_CLOCK),
                    memory_store=store,
                    derived_index=idx,
                )
                self.assertEqual(len(after.selected), 0)
                self.assertEqual(len(idx.get_scoped_entries(sc)), 0)
                self.assertTrue(idx.verify_integrity())
            finally:
                idx.close()

    def test_consent_revocation_blocks_retrieval(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store, sc = _make_store_with_consent(td)
            store.put_fact(sc, "city", "I live in Jaipur.", request_permission=True)
            idx = DerivedMemoryIndex(store, register_deletion_handler=True)
            try:
                r1 = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="Where do I live?", reference_time=REF_CLOCK),
                    memory_store=store,
                    derived_index=idx,
                )
                self.assertEqual(len(r1.selected), 1)
                store.set_consent(sc, allow_facts=False)
                r2 = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="Where do I live?", reference_time=REF_CLOCK),
                    memory_store=store,
                    derived_index=idx,
                )
                self.assertEqual(len(r2.selected), 0)
                self.assertEqual(r2.fallback_reason, "consent_denied")
            finally:
                idx.close()

    def test_corrupted_index_falls_back_safely(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store, sc = _make_store_with_consent(td)
            store.put_fact(sc, "city", "I live in Jaipur.", request_permission=True)
            idx = DerivedMemoryIndex(store, register_deletion_handler=True)
            try:
                idx.mark_corrupted(True)
                res = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="Where do I live?", reference_time=REF_CLOCK),
                    memory_store=store,
                    derived_index=idx,
                )
                self.assertTrue(res.fallback_used)
                self.assertEqual(res.fallback_reason, "derived_index_corrupted_fallback")
                self.assertIn("city", [c.key for c in res.selected])
            finally:
                idx.close()

    def test_safe_diagnostics_contain_no_plaintext_values(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store, sc = _make_store_with_consent(td)
            sentinel = "PRIVATE_PLAINTEXT_SENTINEL_8821"
            store.put_fact(sc, "city", f"I live in {sentinel}.", request_permission=True)
            idx = DerivedMemoryIndex(store, register_deletion_handler=True)
            try:
                res = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="Where do I live?", reference_time=REF_CLOCK),
                    memory_store=store,
                    derived_index=idx,
                )
                diag = str(res.to_safe_diagnostics())
                self.assertNotIn(sentinel, diag)
                block = format_retrieved_memory_block(res)
                self.assertIn(sentinel, block)
            finally:
                idx.close()

    def test_mmr_deduplicates_identical_while_preserving_conflicts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store, sc = _make_store_with_consent(td)
            records = [
                _rec(1, sc, "backend_lang", "I prefer Go for backend development."),
                _rec(2, sc, "backend_lang", "I prefer Go for backend development."),  # duplicate
                _rec(3, sc, "backend_lang", "I prefer Python for backend development."),  # conflict!
            ]
            idx = DerivedMemoryIndex(store, register_deletion_handler=False)
            try:
                res = retrieve_memories(
                    SemanticMemoryQuery(
                        scope=sc,
                        query_text="What backend language do I prefer?",
                        reference_time=REF_CLOCK,
                        budget=RetrievalBudget(max_selected=5, max_tokens=240),
                    ),
                    derived_index=idx,
                    records_override=records,
                )
                vals = [c.value for c in res.selected]
                # Both distinct conflicting values kept, exact duplicate suppressed
                self.assertEqual(len(vals), 2)
                self.assertTrue(any("Go" in v for v in vals))
                self.assertTrue(any("Python" in v for v in vals))
            finally:
                idx.close()

    def test_concurrent_deletion_and_retrieval_never_crashes_or_leaks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store, sc = _make_store_with_consent(td)
            for i in range(10):
                store.put_fact(sc, f"pref_{i}", f"I prefer backend tool_{i}.", request_permission=True)
            idx = DerivedMemoryIndex(store, register_deletion_handler=True)
            errors: list[Exception] = []
            stop_evt = threading.Event()

            def reader() -> None:
                try:
                    for _ in range(25):
                        if stop_evt.is_set():
                            break
                        retrieve_memories(
                            SemanticMemoryQuery(scope=sc, query_text="What backend tool do I prefer?", reference_time=REF_CLOCK),
                            memory_store=store,
                            derived_index=idx,
                        )
                except Exception as exc:
                    errors.append(exc)

            def deleter() -> None:
                try:
                    for i in range(10):
                        store.execute_deletion(
                            DeletionRequest(
                                user_id=sc.user_id,
                                profile_id=sc.profile_id,
                                scope=DeletionScope.FACT,
                                target_keys=(f"pref_{i}",),
                                confirmed=True,
                                authenticated_user_id=sc.user_id,
                            )
                        )
                except Exception as exc:
                    errors.append(exc)
                finally:
                    stop_evt.set()

            t1 = threading.Thread(target=reader)
            t2 = threading.Thread(target=deleter)
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)
            try:
                self.assertEqual(errors, [])
                after = retrieve_memories(
                    SemanticMemoryQuery(scope=sc, query_text="What backend tool do I prefer?", reference_time=REF_CLOCK),
                    memory_store=store,
                    derived_index=idx,
                )
                self.assertEqual(len(after.selected), 0)
            finally:
                idx.close()

    def test_embedder_normalization_and_cosine_sanity(self) -> None:
        emb = LocalHybridConceptEmbedder()
        v1, v2, v3 = emb.embed([
            "I prefer Go for backend development.",
            "What language should I use for my server-side project?",
            "Photosynthesis converts sunlight into chemical energy.",
        ])
        self.assertGreater(cosine_similarity(v1, v2), cosine_similarity(v1, v3))


if __name__ == "__main__":
    unittest.main()
