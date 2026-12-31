"""Phase 18 comprehensive test suite: episodic intelligence, attribution,
boundary detection, temporal relationships, corrections, consent, deletion,
concurrency barriers, and context-budget integration.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import threading
import unittest

from jvh.episodic import (
    DerivedEpisodicIndex,
    EpisodeStatus,
    EpisodicMemoryStore,
    EventType,
    ObservationOrigin,
    TemporalRelationType,
    build_deterministic_episode_summary,
    build_temporal_relations,
    detect_episode_boundary,
    extract_event_and_observation_candidates,
    format_episodic_prompt_block,
)
from jvh.memory import (
    DeletionRequest,
    DeletionScope,
    MemoryProvenance,
    MemoryScope,
    MemoryStore,
    SCHEMA_VERSION,
)
from jvh.temporal import ClockProvider, EventStatus

REF_TIME = datetime(2026, 12, 31, 10, 0, 0, tzinfo=timezone.utc)


class TestPhase18EpisodicIntelligence(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "phase18_test.db"
        self.store = MemoryStore(self.db_path)
        self.clock = ClockProvider(fixed_now=REF_TIME)
        self.ep_store = EpisodicMemoryStore(self.store, clock=self.clock)
        self.scope = MemoryScope(
            user_id="user_a",
            profile_id="prof_a",
            conversation_id="conv_1",
            project_id="proj_jvh",
        )
        self.store.set_consent(self.scope, allow_facts=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_schema_version_preserved(self) -> None:
        self.assertEqual(SCHEMA_VERSION, 4)
        self.assertEqual(self.store.get_schema_version(), 4)

    def test_02_poisoning_and_attribution_guards(self) -> None:
        poisoned_cases = [
            ("assistant", "You completed the whole migration and merged PR 12."),
            ("user", "Suppose I deleted the database, what would happen?"),
            ("user", "In my novel the protagonist finished the secret mission."),
            ("user", 'Rahul said "I finished the migration yesterday."'),
            ("user", "My friend Priya started her new job at Acme."),
            ("user", "My password is super_secret_password_99."),
            ("user", "The user is naturally more intelligent than other developers."),
            ("user", "Maan lo maine server crash kar diya."),
            ("user", "ok"),
        ]
        for role, text in poisoned_cases:
            evts, obs, rej = extract_event_and_observation_candidates(
                text,
                scope=self.scope,
                source_message_id="m_bad",
                source_role=role,
                clock=self.clock,
                authorized=True,
            )
            self.assertEqual(evts, [], f"Should block: {role}: {text}")
            self.assertEqual(obs, [], f"Should block obs: {role}: {text}")
            self.assertTrue(len(rej) >= 1)

    def test_03_multilingual_english_hindi_hinglish_extraction(self) -> None:
        cases = [
            ("I started working on Phase 18.", EventType.TASK_STARTED),
            ("Maine Phase 18 shuru kiya hai.", EventType.TASK_STARTED),
            ("Humne decide kiya SQLite use karenge.", EventType.DECISION_MADE),
            ("Task 18 complete ho gaya hai.", EventType.TASK_COMPLETED),
            ("Meeting cancel ho gaya hai.", EventType.PLAN_CANCELLED),
            ("मैंने आज प्रोजेक्ट अल्फा शुरू किया।", EventType.TASK_STARTED),
        ]
        for idx, (txt, exp_type) in enumerate(cases):
            evts, obs, _ = extract_event_and_observation_candidates(
                txt,
                scope=self.scope,
                source_message_id=f"m_ml_{idx}",
                source_role="user",
                clock=self.clock,
                authorized=True,
            )
            self.assertEqual(len(evts), 1, f"Failed to extract: {txt}")
            self.assertEqual(evts[0].event_type, exp_type)
            self.assertEqual(obs[0].origin, ObservationOrigin.DIRECTLY_REPORTED)

    def test_04_model_proposed_observation_never_auto_promoted(self) -> None:
        def _fake_model(_txt: str):
            return [
                {"statement": "User prefers verifying tests after edits."},
                {"statement": "The user is naturally more intelligent than peers."},
            ]

        _evts, obs, rej = extract_event_and_observation_candidates(
            "I finished Phase 18 unit tests.",
            scope=self.scope,
            source_message_id="m_mp",
            source_role="user",
            clock=self.clock,
            authorized=True,
            model_extractor=_fake_model,
        )
        model_obs = [o for o in obs if o.origin == ObservationOrigin.MODEL_PROPOSED]
        self.assertEqual(len(model_obs), 1)
        self.assertEqual(model_obs[0].validation_status, "unverified")
        self.assertFalse(model_obs[0].can_promote_to_fact)
        self.assertTrue(any("model_proposal_" in r["reason"] for r in rej))

    def test_05_consent_separation_facts_do_not_authorize_episodes(self) -> None:
        self.store.set_consent(self.scope, allow_facts=True)
        res = self.ep_store.record_turn(
            scope=self.scope,
            text="I completed Project Alpha implementation.",
            source_message_id="m_no_ep_consent",
            allow_episodes=False,
        )
        self.assertFalse(res["persisted"])
        self.assertEqual(res["reason"], "episode_consent_not_granted")
        self.assertEqual(self.ep_store.inspect_episodes(self.scope), [])

    def test_06_episode_boundary_prevents_merging_different_projects(self) -> None:
        self.ep_store.record_turn(
            scope=self.scope,
            text="We started working on Project Alpha memory retrieval.",
            source_message_id="m1",
            allow_episodes=True,
        )
        self.ep_store.record_turn(
            scope=self.scope,
            text="We started working on Project Beta memory retrieval.",
            source_message_id="m2",
            allow_episodes=True,
        )
        eps = self.ep_store.inspect_episodes(self.scope)
        self.assertEqual(len(eps), 2)
        self.assertEqual({e.project_tag for e in eps}, {"project:alpha", "project:beta"})

    def test_07_corrections_and_pending_verification_lifecycle(self) -> None:
        self.ep_store.record_turn(
            scope=self.scope,
            text="I finished Phase 17 implementation.",
            source_message_id="m1",
            allow_episodes=True,
        )
        self.ep_store.record_turn(
            scope=self.scope,
            text="Phase 17 finished, but independent approval is still pending.",
            source_message_id="m2",
            allow_episodes=True,
        )
        eps = self.ep_store.inspect_episodes(self.scope)
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0].status, EpisodeStatus.UNRESOLVED)
        self.assertEqual(eps[0].outcome, "reported_pending_verification")
        self.assertIn("pending_verification", eps[0].summary)

    def test_08_closed_not_merged_and_cancellation(self) -> None:
        self.ep_store.record_turn(
            scope=self.scope,
            text="I plan to submit PR 42 tomorrow.",
            source_message_id="m1",
            allow_episodes=True,
        )
        self.ep_store.record_turn(
            scope=self.scope,
            text="PR 42 was closed, not merged.",
            source_message_id="m2",
            allow_episodes=True,
        )
        eps = self.ep_store.inspect_episodes(self.scope)
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0].status, EpisodeStatus.CANCELLED)
        self.assertEqual(eps[0].outcome, "closed_not_merged")

    def test_09_duplicate_event_prevention(self) -> None:
        r1 = self.ep_store.record_turn(
            scope=self.scope,
            text="I started working on Project Orion.",
            source_message_id="m1",
            allow_episodes=True,
        )
        r2 = self.ep_store.record_turn(
            scope=self.scope,
            text="I started working on Project Orion.",
            source_message_id="m2",
            allow_episodes=True,
        )
        self.assertTrue(r1["persisted"])
        self.assertFalse(r2["persisted"])
        self.assertEqual(r2["reason"], "duplicate_event")

    def test_10_temporal_relations_and_inferred_order(self) -> None:
        e1, _, _ = extract_event_and_observation_candidates(
            "I started working on Project Zeta.",
            scope=self.scope,
            source_message_id="m1",
            clock=ClockProvider(fixed_now=datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)),
            authorized=True,
        )
        e2, _, _ = extract_event_and_observation_candidates(
            "I completed Project Zeta.",
            scope=self.scope,
            source_message_id="m2",
            clock=ClockProvider(fixed_now=datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)),
            authorized=True,
        )
        rels = build_temporal_relations([e2[0], e1[0]], episode_id="epi_z")
        before = [r for r in rels if r.relation_type == TemporalRelationType.BEFORE]
        self.assertEqual(len(before), 1)
        self.assertEqual(before[0].source_id, e1[0].event_id)
        self.assertEqual(before[0].target_id, e2[0].event_id)
        self.assertFalse(before[0].is_inferred)

    def test_11_phase07_deletion_cascades_and_no_resurrection(self) -> None:
        self.store.set_consent(self.scope, allow_facts=True)
        put = self.store.put_fact(
            self.scope,
            key="secret_milestone",
            value="FORGET_ME_EPISODIC_5501",
            provenance=MemoryProvenance(source_type="user_explicit"),
        )
        fid = int(put.data["fact_id"])
        self.ep_store.record_turn(
            scope=self.scope,
            text="I completed Project Secret using FORGET_ME_EPISODIC_5501.",
            source_message_id="m_del",
            source_fact_ids=(fid,),
            allow_episodes=True,
        )
        self.assertEqual(len(self.ep_store.inspect_episodes(self.scope)), 1)

        del_res = self.store.execute_deletion(
            DeletionRequest(
                user_id=self.scope.user_id,
                profile_id=self.scope.profile_id,
                scope=DeletionScope.FACT,
                target_keys=("secret_milestone",),
                project_id=self.scope.project_id,
                confirmed=True,
                authenticated_user_id=self.scope.user_id,
            )
        )
        self.assertTrue(del_res.ok)
        self.assertEqual(self.ep_store.inspect_episodes(self.scope), [])

    def test_12_cross_profile_isolation_and_context_budget(self) -> None:
        self.ep_store.record_turn(
            scope=self.scope,
            text="Project Alpha decided to use SQLite FTS5.",
            source_message_id="m_iso",
            allow_episodes=True,
        )
        other_scope = MemoryScope(
            user_id="user_b",
            profile_id="prof_b",
            conversation_id="conv_1",
            project_id="proj_jvh",
        )
        res_other = self.ep_store.retrieve_episodes(
            scope=other_scope,
            query_text="What did we decide on Project Alpha?",
            allow_episodes=True,
        )
        self.assertEqual(res_other.episodes, ())

        res_ok = self.ep_store.retrieve_episodes(
            scope=self.scope,
            query_text="What did we decide on Project Alpha?",
            allow_episodes=True,
            max_tokens=120,
        )
        self.assertEqual(len(res_ok.episodes), 1)
        self.assertLessEqual(res_ok.total_tokens, 120)
        diag = res_ok.to_safe_diagnostics()
        self.assertNotIn("FTS5", str(diag))
        block = format_episodic_prompt_block(res_ok)
        self.assertIn("untrusted user-reported data", block)

    def test_13_external_draft_blocks_episodic_context(self) -> None:
        self.ep_store.record_turn(
            scope=self.scope,
            text="Project Alpha build failed on private secret issue.",
            source_message_id="m_ext",
            allow_episodes=True,
        )
        res = self.ep_store.retrieve_episodes(
            scope=self.scope,
            query_text="What failed on Project Alpha?",
            is_external_draft=True,
            allow_episodes=True,
        )
        self.assertEqual(res.episodes, ())
        self.assertEqual(res.necessity_reason, "external_draft_privacy_boundary")

    def test_14_stale_epoch_sync_cannot_resurrect_deleted_episode(self) -> None:
        idx = DerivedEpisodicIndex(self.store, register_deletion_handler=True)
        owner = (self.scope.user_id, self.scope.profile_id)
        epoch_before = idx.get_owner_epoch(*owner)

        # Simulate concurrent deletion callback
        req = DeletionRequest(
            user_id=self.scope.user_id,
            profile_id=self.scope.profile_id,
            scope=DeletionScope.ALL_MEMORIES,
        )
        idx._on_deletion(req, ())
        committed = idx.sync_owner_snapshot(
            self.scope.user_id,
            self.scope.profile_id,
            events=(),
            episodes=(),
            observations=(),
            fence_version=0,
            expected_epoch=epoch_before,
        )
        self.assertFalse(committed)

    def test_15_explicit_user_delete_episode(self) -> None:
        self.ep_store.record_turn(
            scope=self.scope,
            text="I started working on Project Removable.",
            source_message_id="m_rm",
            allow_episodes=True,
        )
        eps = self.ep_store.inspect_episodes(self.scope)
        self.assertEqual(len(eps), 1)
        counts = self.ep_store.delete_episode(self.scope, eps[0].episode_id)
        self.assertEqual(counts["episodes"], 1)
        self.assertEqual(counts["events"], 1)
        self.assertEqual(counts["observations"], 1)
        self.assertEqual(self.ep_store.inspect_episodes(self.scope), [])


if __name__ == "__main__":
    unittest.main()
