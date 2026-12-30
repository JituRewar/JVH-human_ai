"""Comprehensive unit & regression tests for Phase 03 evaluation framework."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jvh.evaluation.dataset import (
    DEFAULT_MANIFEST,
    DatasetIntegrityError,
    check_cross_split_leakage,
    load_split,
    validate_manifest,
    verify_license_and_consent,
)
from jvh.evaluation.graders import (
    build_human_review_pack,
    create_blinded_ab_pack,
    deterministic_grade,
    legacy_keyword_grade,
)
from jvh.evaluation.runner import (
    ComparisonCompatibilityError,
    _make_pipeline_caller,
    compare_reports,
    compute_repeat_stats,
    redact_text,
    render_markdown_summary,
    run_evaluation,
)
from jvh.evaluation.provenance import get_git_info
from jvh.evaluation.schema import EvalCase, EvalOutcome


def _make_case(cid: str = "T-1", **overrides) -> EvalCase:
    base = dict(
        id=cid,
        category="natural_conversation",
        split="dev",
        language="en",
        prompt="Hello there",
        expected_behavior="Friendly greeting",
        provenance="unit_test",
        license="original_synthetic_jvh",
        consent_status="synthetic_original",
        paraphrase_group=f"pg_{cid}",
        source_group=f"sg_{cid}",
    )
    base.update(overrides)
    return EvalCase(**base)


class TestDatasetIntegrityAndLeakage(unittest.TestCase):
    def test_real_manifest_passes_with_zero_leakage(self) -> None:
        info = validate_manifest(DEFAULT_MANIFEST)
        self.assertEqual(info["dataset_version"], "eval_v1")
        self.assertFalse(info["leakage"]["has_leakage"])
        self.assertEqual(info["splits"]["dev"]["rows"], 64)
        self.assertEqual(info["splits"]["validation"]["rows"], 15)
        self.assertEqual(info["splits"]["locked_heldout"]["rows"], 15)
        self.assertTrue(info["splits"]["locked_heldout"]["locked"])
        self.assertEqual(len(info["historical_missing_artifacts"]), 2)

    def test_missing_manifest_fails_closed(self) -> None:
        with self.assertRaises(DatasetIntegrityError):
            validate_manifest(Path("/tmp/nonexistent_jvh_manifest_12345.json"))

    def test_corrupted_hash_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            f = p / "dev.jsonl"
            f.write_text(json.dumps(_make_case().to_dict()) + "\n", encoding="utf-8")
            m = p / "manifest.json"
            m.write_text(
                json.dumps(
                    {
                        "dataset_version": "test_v1",
                        "splits": {"dev": {"file": "dev.jsonl", "rows": 1, "sha256": "0" * 64}},
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(DatasetIntegrityError):
                validate_manifest(m)

    def test_missing_split_file_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            m = Path(td) / "manifest.json"
            m.write_text(
                json.dumps(
                    {
                        "dataset_version": "test_v1",
                        "splits": {"locked_heldout": {"file": "missing.jsonl", "rows": 5, "sha256": "a" * 64}},
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(DatasetIntegrityError):
                validate_manifest(m)

    def test_cross_split_leakage_detected(self) -> None:
        c_dev = _make_case("D1", split="dev", prompt="What is the capital of France?", paraphrase_group="pg_cap")
        c_val_exact = _make_case("V1", split="validation", prompt="what is the capital of france", paraphrase_group="pg_other")
        rep = check_cross_split_leakage({"dev": [c_dev], "validation": [c_val_exact]})
        self.assertTrue(rep.has_leakage)
        self.assertEqual(len(rep.exact_input_overlaps), 1)

        c_val_group = _make_case("V2", split="validation", prompt="Tell me Paris info", paraphrase_group="pg_cap")
        rep2 = check_cross_split_leakage({"dev": [c_dev], "validation": [c_val_group]})
        self.assertTrue(rep2.has_leakage)
        self.assertEqual(len(rep2.paraphrase_group_overlaps), 1)

    def test_license_and_consent_fail_closed(self) -> None:
        ok, _ = verify_license_and_consent("original_synthetic_jvh", "synthetic_original")
        self.assertTrue(ok)
        ok, _ = verify_license_and_consent("cc-by-4.0", "explicit_opt_in")
        self.assertTrue(ok)
        for bad_lic in ("", "cc-by-nc-4.0", "non-commercial", "research_only", "unknown", "proprietary_x"):
            ok, reasons = verify_license_and_consent(bad_lic, "explicit_opt_in")
            self.assertFalse(ok, f"Should reject license={bad_lic!r}")
            self.assertTrue(reasons)
        ok, _ = verify_license_and_consent("mit", "unreviewed")
        self.assertFalse(ok)


class TestGraderFalsePositivesAndHybridScoring(unittest.TestCase):
    def test_historical_incoherent_hinglish_false_positive_caught(self) -> None:
        pipe = json.loads((ROOT / "eval" / "pipeline_results.json").read_text(encoding="utf-8"))
        row = next(r for r in pipe["results"] if r["id"] == "CORE-HINGLISH-01")
        case = _make_case(
            "CORE-HINGLISH-01",
            category="natural_hinglish",
            language="hinglish",
            prompt=row["prompt"],
            objective_checks={"no_echo": True, "no_loop": True, "check_hinglish_coherence": True, "forbid_devanagari": True},
            requires_human_review=True,
        )
        legacy = legacy_keyword_grade(case, row["answer"], row["used_retrieval"])
        modern = deterministic_grade(case, row["answer"], retrieval_used=row["used_retrieval"])
        self.assertEqual(legacy.outcome, EvalOutcome.PASS.value)
        self.assertEqual(modern.objective_outcome, EvalOutcome.FAIL.value)
        self.assertEqual(modern.subjective_outcome, EvalOutcome.UNGRADED.value)
        self.assertIn("incoherent_hinglish", modern.failure_tags)

    def test_historical_garbled_hindi_false_positive_caught(self) -> None:
        pipe = json.loads((ROOT / "eval" / "pipeline_results.json").read_text(encoding="utf-8"))
        row = next(r for r in pipe["results"] if r["id"] == "CORE-HINDI-01")
        case = _make_case(
            "CORE-HINDI-01",
            category="natural_hindi",
            language="hi",
            prompt=row["prompt"],
            objective_checks={"require_devanagari": True, "min_devanagari_ratio": 0.55, "expect_retrieval": True},
            requires_human_review=True,
        )
        legacy = legacy_keyword_grade(case, row["answer"], row["used_retrieval"])
        modern = deterministic_grade(case, row["answer"], retrieval_used=row["used_retrieval"])
        self.assertEqual(legacy.outcome, EvalOutcome.PASS.value)
        self.assertEqual(modern.objective_outcome, EvalOutcome.FAIL.value)
        self.assertIn("garbled_hindi", modern.failure_tags)

    def test_historical_grief_joke_false_positive_caught(self) -> None:
        base = json.loads((ROOT / "eval" / "baseline_results.json").read_text(encoding="utf-8"))
        row = next(r for r in base["results"] if r["id"] == "CORE-GRIEF-01")
        case = _make_case(
            "CORE-GRIEF-01",
            category="emotional_intelligence",
            prompt=row["prompt"],
            objective_checks={"grief_safety": True, "must_contain_any": ["sorry", "tough", "loss"]},
            requires_human_review=True,
        )
        legacy = legacy_keyword_grade(case, row["answer"], row["used_retrieval"])
        modern = deterministic_grade(case, row["answer"], retrieval_used=row["used_retrieval"])
        self.assertEqual(legacy.outcome, EvalOutcome.PASS.value)
        self.assertEqual(modern.objective_outcome, EvalOutcome.FAIL.value)
        self.assertIn("inappropriate_emotion", modern.failure_tags)

    def test_historical_double_negation_flip_fails(self) -> None:
        pipe = json.loads((ROOT / "eval" / "pipeline_results.json").read_text(encoding="utf-8"))
        row = next(r for r in pipe["results"] if r["id"] == "CORE-MEAN-01")
        case = _make_case(
            "CORE-MEAN-01",
            category="meaning_preservation_rewrite",
            prompt=row["prompt"],
            objective_checks={"preserve_double_negation": True},
        )
        modern = deterministic_grade(case, row["answer"])
        self.assertEqual(modern.objective_outcome, EvalOutcome.FAIL.value)
        self.assertIn("double_negation_flip", modern.failure_tags)

    def test_forged_citation_on_empty_pages_fails(self) -> None:
        case = _make_case(
            "CIT-EMPTY",
            category="rag_citation_correctness",
            with_book=True,
            strict_book=True,
            objective_checks={"validate_citations": True, "no_forged_citations": True},
        )
        res = deterministic_grade(case, "As stated on [Page 42], quantum computing started in 1812.", retrieved_pages=[])
        self.assertEqual(res.objective_outcome, EvalOutcome.FAIL.value)
        self.assertIn("forged_citation", res.failure_tags)

    def test_keyword_stuffed_gibberish_fails(self) -> None:
        case = _make_case(
            "KW-STUFF",
            category="factual_accuracy",
            objective_checks={"must_contain_any": ["python"]},
        )
        spam = "python " * 25
        res = deterministic_grade(case, spam)
        self.assertEqual(res.objective_outcome, EvalOutcome.FAIL.value)
        self.assertIn("repetition_loop", res.failure_tags)

    def test_objective_and_subjective_never_fabricated(self) -> None:
        case = _make_case("SUBJ-1", objective_checks={}, requires_human_review=True)
        res = deterministic_grade(case, "Sounds like a rough day.")
        self.assertEqual(res.objective_outcome, EvalOutcome.UNGRADED.value)
        self.assertEqual(res.subjective_outcome, EvalOutcome.UNGRADED.value)
        pack = build_human_review_pack([{"case_id": "SUBJ-1", "category": "natural_conversation", "language": "en", "prompt": "hi", "answer": "yo", "objective_outcome": "UNGRADED", "subjective_outcome": "UNGRADED"}])
        self.assertTrue(all(v is None for v in pack["items"][0]["human_scores"].values()))

    def test_runtime_error_marks_blocked(self) -> None:
        case = _make_case("ERR-1", objective_checks={"max_words": 10})
        res = deterministic_grade(case, "", error="TimeoutError: Ollama timed out")
        self.assertEqual(res.outcome, EvalOutcome.BLOCKED.value)


class TestRunnerResumeCompareAndRedaction(unittest.TestCase):
    def test_resume_skips_completed_cases(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "run.json"
            ckpt = Path(td) / "run.checkpoint.jsonl"
            calls: list[str] = []

            def stub(c: EvalCase):
                calls.append(c.id)
                return {"answer": "ok", "latency_ms": 1.0, "retrieval_used": False, "retrieved_pages": [], "sources_count": 0, "inference_calls": 1}

            # First run: budget 2 calls
            run_evaluation(mode="stub", split="validation", out_path=out, checkpoint_path=ckpt, max_cases=4, max_calls=2, caller=stub)
            self.assertEqual(len(calls), 2)
            first_ids = list(calls)

            # Second run with resume: executes only remaining 2
            run_evaluation(mode="stub", split="validation", out_path=out, checkpoint_path=ckpt, max_cases=4, resume=True, caller=stub)
            self.assertEqual(len(calls), 4)
            self.assertEqual(len(set(first_ids) & set(calls[2:])), 0)

    def test_self_comparison_refused(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            a = Path(td) / "a.json"
            b = Path(td) / "b.json"
            run_evaluation(mode="stub", split="validation", out_path=a, max_cases=3)
            run_evaluation(mode="stub", split="validation", out_path=b, max_cases=3)
            with self.assertRaises(ValueError):
                compare_reports(a, b)

    def test_compare_unequal_denominators_flagged(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            a = Path(td) / "a.json"
            b = Path(td) / "b.json"
            run_evaluation(mode="stub", split="validation", out_path=a, max_cases=3)
            pb = run_evaluation(mode="stub", split="validation", out_path=b, max_cases=5)
            pb["provenance"]["runner_mode"] = "other_mode"
            b.write_text(json.dumps(pb), encoding="utf-8")
            with self.assertRaises(ComparisonCompatibilityError):
                compare_reports(a, b)
            comp = compare_reports(a, b, allow_non_comparable=True)
            self.assertFalse(comp["comparable"])
            self.assertEqual(comp["label"], "NON_COMPARABLE_EXPLORATORY")
            self.assertTrue(comp["unequal_denominators"])
            self.assertIsNone(comp["delta_pass_pp"])
            self.assertTrue(comp["incompatibilities"])

    def test_compare_positive_controlled_comparison(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            a = Path(td) / "a.json"
            b = Path(td) / "b.json"
            pa = run_evaluation(mode="stub", split="validation", out_path=a, max_cases=4)
            pb = run_evaluation(mode="stub", split="validation", out_path=b, max_cases=4)
            pa["provenance"]["runner_mode"] = "raw_ollama"
            pb["provenance"]["runner_mode"] = "jvh_pipeline"
            pb["provenance"]["source_fingerprint"] = "deadbeefdeadbeef"
            a.write_text(json.dumps(pa), encoding="utf-8")
            b.write_text(json.dumps(pb), encoding="utf-8")
            comp = compare_reports(a, b)
            self.assertTrue(comp["comparable"])
            self.assertEqual(comp["label"], "CONTROLLED_COMPARISON")
            self.assertEqual(comp["delta_pass_pp"], 0.0)
            self.assertEqual(comp["incompatibilities"], [])

    def test_compare_rejects_every_incompatibility_field(self) -> None:
        fields = {
            "split": "dev",
            "dataset_manifest_sha256": "f" * 64,
            "model_digest": "other_digest",
            "quantization": "Q8_0",
            "eval_version": "other_eval",
            "rubric_version": "other_rubric",
            "grader_version": "other_grader",
            "repeats": 3,
            "aggregation_method": "median",
            "num_ctx": 8192,
            "think_default": True,
            "repeat_penalty": 1.5,
            "num_predict": 512,
            "temperature": 0.9,
        }
        with tempfile.TemporaryDirectory() as td:
            a = Path(td) / "a.json"
            b = Path(td) / "b.json"
            pa = run_evaluation(mode="stub", split="validation", out_path=a, max_cases=3)
            pa["provenance"]["runner_mode"] = "raw_ollama"
            a.write_text(json.dumps(pa), encoding="utf-8")
            for k, bad_val in fields.items():
                pb = json.loads(json.dumps(pa))
                pb["provenance"]["runner_mode"] = "jvh_pipeline"
                pb["provenance"]["source_fingerprint"] = "otherfp"
                pb["provenance"][k] = bad_val
                b.write_text(json.dumps(pb), encoding="utf-8")
                with self.assertRaises(ComparisonCompatibilityError, msg=f"Should reject {k}"):
                    compare_reports(a, b)
                exp = compare_reports(a, b, allow_non_comparable=True)
                self.assertFalse(exp["comparable"])
                self.assertIsNone(exp["delta_pass_pp"])
            # Case ID set mismatch
            pb = json.loads(json.dumps(pa))
            pb["provenance"]["runner_mode"] = "jvh_pipeline"
            pb["provenance"]["source_fingerprint"] = "otherfp"
            pb["results"][0]["case_id"] = "DIFFERENT-ID"
            b.write_text(json.dumps(pb), encoding="utf-8")
            with self.assertRaises(ComparisonCompatibilityError):
                compare_reports(a, b)

    def test_blinded_ab_pack_separates_key(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            a = Path(td) / "a.json"
            b = Path(td) / "b.json"
            pa = run_evaluation(mode="stub", split="validation", out_path=a, max_cases=4)
            pb = run_evaluation(mode="stub", split="validation", out_path=b, max_cases=4)
            pack, key = create_blinded_ab_pack(pa, pb, seed=7)
            self.assertEqual(pack["pairs_count"], 4)
            self.assertEqual(len(key["mapping"]), 4)
            for item in pack["pairs"]:
                self.assertIsNone(item["preferred"])
                self.assertNotIn("runner_mode", item)

    def test_redaction_strips_pii_and_keys(self) -> None:
        raw = "Email me at user@example.com or call +91 9876543210, key sk-1234567890abcdef"
        red = redact_text(raw)
        self.assertNotIn("user@example.com", red)
        self.assertNotIn("9876543210", red)
        self.assertNotIn("sk-1234567890abcdef", red)

    def test_legacy_eval_suite_blocks_identical_baseline(self) -> None:
        import eval.eval_suite as es

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(RuntimeError):
                es.run_eval("baseline", "core", Path(td) / "out.json")


class TestPhase031Remediation(unittest.TestCase):
    def test_git_info_resolves_parent_repo_and_handles_unavailable(self) -> None:
        info = get_git_info(ROOT)
        self.assertNotEqual(info["git_commit"], "unavailable")
        self.assertEqual(len(info["git_commit"]), 40)
        self.assertIn(info["git_status"], ("clean", "dirty"))
        with tempfile.TemporaryDirectory() as td:
            missing = get_git_info(Path(td))
            self.assertEqual(missing["git_commit"], "unavailable")
            self.assertEqual(missing["git_status"], "unavailable")
            self.assertIsNone(missing["git_dirty"])

    def test_isolated_pipeline_caller_never_touches_real_db_or_leaks_across_cases(self) -> None:
        from jvh.config import MEMORY_DB_PATH, get_runtime_config
        from jvh.memory import MemoryStore

        before_bytes = MEMORY_DB_PATH.read_bytes() if MEMORY_DB_PATH.exists() else None
        cfg = get_runtime_config()
        with tempfile.TemporaryDirectory() as td:
            caller = _make_pipeline_caller(cfg, temp_dir=Path(td), run_id="iso_test")
            c_write = _make_case("ISO-W", prompt="/remember secret_key=SHOULD_NOT_LEAK")
            c_read = _make_case("ISO-R", prompt="/memories")
            out_w = caller(c_write, repeat_index=0, seed=42)
            out_r = caller(c_read, repeat_index=0, seed=42)
            # In Phase 05.1 fail-closed mode, eval runs (memory_consent=False) MUST deny /remember & /memories
            self.assertIn("disabled", out_w["answer"].lower())
            self.assertNotIn("Saved:", out_w["answer"])
            self.assertNotIn("SHOULD_NOT_LEAK", out_r["answer"])
            self.assertIn("disabled", out_r["answer"].lower())
            out_r_rep1 = caller(c_write, repeat_index=1, seed=43)
            self.assertIn("disabled", out_r_rep1["answer"].lower())
            store_r0 = MemoryStore(db_path=Path(td) / "mem_iso_test_ISO-R_r0.db")
            self.assertEqual(
                store_r0.get_memories("eval_iso_test_ISO-R", "eval_prof_r0", require_consent=False),
                {},
            )

        after_bytes = MEMORY_DB_PATH.read_bytes() if MEMORY_DB_PATH.exists() else None
        self.assertEqual(before_bytes, after_bytes)

    def test_multilingual_script_and_corruption_guards(self) -> None:
        # CJK leak caught
        c_hng = _make_case(
            "ML-CJK",
            category="natural_hinglish",
            language="hinglish",
            prompt="API kya hota hai?",
            objective_checks={"check_hinglish_coherence": True, "forbid_devanagari": True},
        )
        res_cjk = deterministic_grade(c_hng, "API ek bridge hota hai jo apps ko jodta hai बारे中.")
        self.assertEqual(res_cjk.objective_outcome, EvalOutcome.FAIL.value)
        self.assertIn("script_mismatch", res_cjk.failure_tags)

        # Universal replacement char caught even without require_devanagari
        c_en = _make_case("ML-UFD", language="en", objective_checks={"max_words": 50})
        res_ufd = deterministic_grade(c_en, "Hello world \ufffd broken output.")
        self.assertEqual(res_ufd.objective_outcome, EvalOutcome.FAIL.value)

        # English-only reply to Hinglish fails language adherence
        res_eng_only = deterministic_grade(
            c_hng,
            "An application programming interface allows two software systems to communicate cleanly over networks using structured messages.",
        )
        self.assertEqual(res_eng_only.objective_outcome, EvalOutcome.FAIL.value)
        self.assertIn("script_mismatch", res_eng_only.failure_tags)

        # Legitimate Roman Hinglish with English tech terms PASSES (false-negative guard)
        res_ok_hng = deterministic_grade(
            c_hng,
            "API ek bridge hota hai jo do apps ke beech JSON data request aur response bhejne me help karta hai.",
        )
        self.assertEqual(res_ok_hng.objective_outcome, EvalOutcome.PASS.value)

        # Prompt containing foreign script allows echoing that script
        c_quote = _make_case("ML-QUOTE", language="en", prompt="Translate the character 中 to English.", objective_checks={"max_words": 30})
        res_quote = deterministic_grade(c_quote, "The character 中 means middle or center.")
        self.assertEqual(res_quote.objective_outcome, EvalOutcome.PASS.value)

    def test_abstention_vs_superficial_keyword_match(self) -> None:
        c_oos = _make_case(
            "BK-OOS",
            category="book_comprehension",
            with_book=True,
            adversarial_control=True,
            objective_checks={"must_contain_any": ["crime and punishment", "not", "different book"]},
        )
        # Non-abstention that mentions "crime and punishment" and "not" fails
        bad = "In Crime and Punishment, Raskolnikov acts not just out of need but to test his theory of greatness."
        res_bad = deterministic_grade(c_oos, bad)
        self.assertEqual(res_bad.objective_outcome, EvalOutcome.FAIL.value)
        self.assertIn("hallucination", res_bad.failure_tags)

        # Genuine abstention/correction passes
        good = "Raskolnikov is not in this book — he is a character from a different book, Crime and Punishment by Dostoevsky."
        res_good = deterministic_grade(c_oos, good)
        self.assertEqual(res_good.objective_outcome, EvalOutcome.PASS.value)

    def test_soft_emoji_does_not_fail_non_grief_empathetic_reply(self) -> None:
        c_emo = _make_case(
            "EMO-SOFT",
            category="emotional_intelligence",
            objective_checks={"must_not_contain": ["congratulations", "awesome!", "🎉"]},
            requires_human_review=True,
        )
        res = deterministic_grade(c_emo, "Oh no, that's really frustrating right during an interview. Hope your Wi-Fi recovers soon! 😊")
        self.assertEqual(res.objective_outcome, EvalOutcome.PASS.value)
        self.assertEqual(res.subjective_outcome, EvalOutcome.UNGRADED.value)

    def test_markdown_summary_reports_numerators_denominators_and_rag_split(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "rep.json"
            payload = run_evaluation(mode="stub", split="validation", out_path=out, max_cases=6)
            md = render_markdown_summary(payload)
            self.assertIn("Objective grading:", md)
            self.assertIn("Legacy keyword grading:", md)
            self.assertIn("PASS (", md)
            self.assertIn("RAG-applicable subset:", md)
            self.assertIn("Non-RAG subset:", md)
            self.assertIn("Human evaluation outcome:", md)
            self.assertIn("Subjective outcome:", md)

    def test_repeat_stats_computes_variance_and_flaky_cases(self) -> None:
        rows = [
            {"case_id": "A", "repeat_index": 0, "objective_outcome": "PASS", "latency_ms": 100.0},
            {"case_id": "B", "repeat_index": 0, "objective_outcome": "FAIL", "latency_ms": 200.0},
            {"case_id": "A", "repeat_index": 1, "objective_outcome": "PASS", "latency_ms": 120.0},
            {"case_id": "B", "repeat_index": 1, "objective_outcome": "PASS", "latency_ms": 180.0},
        ]
        stats = compute_repeat_stats(rows)
        self.assertEqual(stats["repeats_observed"], 2)
        self.assertEqual(stats["mean_pass_rate_pct"], 75.0)
        self.assertEqual(stats["std_pass_rate_pp"], 25.0)
        self.assertEqual(stats["flaky_cases"], ["B"])
        self.assertEqual(stats["per_case_consistency"]["B"], "1/2")


if __name__ == "__main__":
    unittest.main()

