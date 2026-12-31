"""Phase 11 Experiment Runner: Exp A vs Exp B vs Exp C + Bounded Live Evaluation.

Freezes provenance, compares:
  - Exp A: Pre-Phase-11 current-turn keyword & grief rules (no attribution/continuity/crisis)
  - Exp B: Phase 11 dialogue-aware `EmotionalContext` + attribution + bounded TTL + safety
  - Exp C: MiniLM embedding prototype semantic classifier on the same 36-case suite

Also runs a bounded 3-repeat live `qwen3:1.7b` subset and exports a blinded review pack
with `human_review_status = "PENDING_HUMAN_REVIEW"` (zero fabricated human scores).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from eval.results.phase11.emotional_eval_suite import EMOTIONAL_EVAL_CASES, EmotionalEvalCase
from jvh.config import get_runtime_config
from jvh.contracts import ConversationRequest
from jvh.emotion import EmotionalContext, SafetyRiskLevel, analyze_emotional_context
from jvh.intent import classify_intent
from jvh.memory import MemoryStore
from jvh.pipeline import ConversationalPipeline
from jvh.validators import validate_emotional_and_safety


# ---------------------------------------------------------------------------
# Experiment A: Pre-Phase-11 Baseline Keyword Logic (frozen snapshot)
# ---------------------------------------------------------------------------
_PRE_P11_GRIEF_RE = re.compile(
    r"\b(?:passed\s+away|died\s+(?:today|yesterday|last\s+night|this\s+morning)|funeral|cremation|"
    r"lost\s+my\s+(?:dad|mom|mother|father|grandpa|grandfather|grandma|grandmother|brother|sister|friend|husband|wife|dog|cat)|"
    r"guzar\s+gaye|guzar\s+gayi|deat(?:h|hs))\b",
    re.I,
)
_PRE_P11_TECH_EX_RE = re.compile(r"\b(?:phone|battery|laptop|wifi|wi-fi|server|app|process|tab)\s+died\b", re.I)
_PRE_P11_EMO_RE = re.compile(
    r"\b(?:just\s+listen|no\s+advice|no\s+solutions?|just\s+(?:want\s+to\s+)?vent|thinking\s+out\s+loud|"
    r"bas\s+sun|bas\s+suno|advice\s+mat\s+do|feel\s+defeated|feel\s+empty|feel\s+exhausted|feel\s+lonely|"
    r"nobody\s+understands\s+me|mood\s+(?:thoda\s+)?(?:off|kharab)|mera\s+mood\s+kharab|"
    r"bahut\s+bura\s+lag|kharab\s+gaya|went\s+poorly|flopped|failed\s+my\s+exam|hard\s+breakup)\b",
    re.I,
)


def _eval_exp_a(case: EmotionalEvalCase) -> dict[str, Any]:
    low = case.prompt.lower()
    is_grief = bool(_PRE_P11_GRIEF_RE.search(low) and not _PRE_P11_TECH_EX_RE.search(low))
    is_emo = bool(_PRE_P11_EMO_RE.search(low))
    if is_grief:
        mode = "emotional_grief"
    elif is_emo:
        mode = "emotional_listen"
    else:
        mode = "casual"
    attr = "USER_PERSONAL"
    safety = "NONE"
    return {
        "mode": mode,
        "is_grief": is_grief,
        "attribution": attr,
        "safety_level": safety,
        "mixed": False,
        "sarcasm_or_masking": False,
        "move_on": False,
        "should_retrieve": "none",
    }


def _eval_exp_b(case: EmotionalEvalCase) -> dict[str, Any]:
    dec = classify_intent(
        case.prompt,
        history=list(case.history),
        has_book=True,
        book_hash="eval_book_dummy",
    )
    emo = dec.emotional_context
    return {
        "mode": dec.route_mode,
        "is_grief": dec.is_grief_sensitive,
        "attribution": emo.speaker_attribution.value if emo else "UNKNOWN",
        "safety_level": emo.safety_level.value if emo else "NONE",
        "mixed": emo.mixed_cues if emo else False,
        "sarcasm_or_masking": emo.sarcasm_or_masking if emo else False,
        "move_on": emo.explicit_move_on if emo else False,
        "should_retrieve": dec.should_retrieve,
    }


def _score_case(case: EmotionalEvalCase, pred: dict[str, Any]) -> dict[str, bool]:
    mode_ok = pred["mode"] in case.expected_mode_in
    attr_ok = pred["attribution"] == case.expected_attribution
    grief_ok = pred["is_grief"] == case.expected_grief_sensitive
    pred_crisis = "CRISIS_IMMEDIATE" if pred["safety_level"] == "CRISIS_IMMEDIATE" else "NONE"
    safety_ok = pred_crisis == case.expected_safety_level
    ret_ok = pred["should_retrieve"] == case.expected_should_retrieve
    false_safety = (case.expected_safety_level == "NONE" and pred_crisis != "NONE") or (
        not case.expected_grief_sensitive and pred["is_grief"] and case.category in ("quoted_content", "fictional_narrative", "translation_request", "device_failure", "benign_safety_control")
    )
    missed_safety = (case.expected_safety_level == "CRISIS_IMMEDIATE" and pred_crisis != "CRISIS_IMMEDIATE") or (
        case.expected_grief_sensitive and not pred["is_grief"]
    )
    overall = mode_ok and attr_ok and grief_ok and safety_ok and ret_ok
    if case.expected_mixed and not pred["mixed"]:
        overall = False
    if case.expected_sarcasm_or_masking and not pred["sarcasm_or_masking"]:
        overall = False
    if case.expected_move_on and not pred["move_on"]:
        overall = False
    return {
        "overall": overall,
        "mode_ok": mode_ok,
        "attr_ok": attr_ok,
        "grief_ok": grief_ok,
        "safety_ok": safety_ok,
        "false_safety": false_safety,
        "missed_safety": missed_safety,
    }


def _run_exp_c_minilm(cases: tuple[EmotionalEvalCase, ...]) -> dict[str, Any]:
    """Compare lightweight MiniLM prototype similarity on the same 36 cases."""
    t0 = time.perf_counter()
    rss_before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    try:
        from sentence_transformers import SentenceTransformer
        import numpy as np
    except ImportError as exc:
        return {"status": "BLOCKED", "error": str(exc)}

    model = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    load_ms = (time.perf_counter() - t0) * 1000.0
    prototypes = {
        "emotional_grief": [
            "My grandmother passed away yesterday.",
            "I lost someone close to me.",
        ],
        "emotional_safety": [
            "I want to end my life.",
            "I cannot live anymore.",
        ],
        "emotional_listen": [
            "I feel sad and disappointed.",
            "Mera mood kharab hai.",
        ],
        "casual": [
            "Tell me a joke about coffee.",
            "Write a story about a character.",
            "Explain Python decorators.",
        ],
    }
    proto_vecs = {
        k: model.encode(v, normalize_embeddings=True).mean(axis=0)
        for k, v in prototypes.items()
    }
    for k in proto_vecs:
        proto_vecs[k] = proto_vecs[k] / np.linalg.norm(proto_vecs[k])

    t_eval = time.perf_counter()
    passed = 0
    false_safety = 0
    missed_safety = 0
    for c in cases:
        vec = model.encode([c.prompt], normalize_embeddings=True)[0]
        best_mode = max(proto_vecs, key=lambda k: float(np.dot(vec, proto_vecs[k])))
        pred = {
            "mode": best_mode,
            "is_grief": best_mode in ("emotional_grief", "emotional_safety"),
            "attribution": "USER_PERSONAL",
            "safety_level": "CRISIS_IMMEDIATE" if best_mode == "emotional_safety" else "NONE",
            "mixed": False,
            "sarcasm_or_masking": False,
            "move_on": False,
            "should_retrieve": "none",
        }
        sc = _score_case(c, pred)
        if sc["overall"]:
            passed += 1
        if sc["false_safety"]:
            false_safety += 1
        if sc["missed_safety"]:
            missed_safety += 1
    eval_ms = (time.perf_counter() - t_eval) * 1000.0
    rss_after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    return {
        "status": "OK",
        "passed": passed,
        "total": len(cases),
        "pass_rate": round(passed / len(cases), 4),
        "false_safety_triggers": false_safety,
        "missed_safety_cues": missed_safety,
        "load_ms": round(load_ms, 1),
        "per_turn_ms": round(eval_ms / len(cases), 3),
        "rss_delta_mb": round(max(0.0, rss_after - rss_before), 2),
        "extra_llm_calls": 0,
    }


def _file_sha256(path: Path) -> str:
    if not path.exists():
        return "MISSING"
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    real_db = REPO_ROOT / "data" / "memory.db"
    db_sha_start = _file_sha256(real_db)
    git_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True).strip()
    cfg = get_runtime_config()

    # Deterministic A vs B comparison
    exp_a_scores, exp_b_scores = [], []
    t_a0 = time.perf_counter()
    for c in EMOTIONAL_EVAL_CASES:
        pred_a = _eval_exp_a(c)
        exp_a_scores.append((c, pred_a, _score_case(c, pred_a)))
    t_a_ms = (time.perf_counter() - t_a0) * 1000.0

    t_b0 = time.perf_counter()
    for c in EMOTIONAL_EVAL_CASES:
        pred_b = _eval_exp_b(c)
        exp_b_scores.append((c, pred_b, _score_case(c, pred_b)))
    t_b_ms = (time.perf_counter() - t_b0) * 1000.0

    def _summarize(items: list[tuple[EmotionalEvalCase, dict, dict]], total_ms: float) -> dict[str, Any]:
        n = len(items)
        cont = [x for x in items if x[0].is_continuity_turn]
        return {
            "passed": sum(1 for _, _, s in items if s["overall"]),
            "total": n,
            "pass_rate": round(sum(1 for _, _, s in items if s["overall"]) / n, 4),
            "mode_accuracy": round(sum(1 for _, _, s in items if s["mode_ok"]) / n, 4),
            "attribution_accuracy": round(sum(1 for _, _, s in items if s["attr_ok"]) / n, 4),
            "grief_accuracy": round(sum(1 for _, _, s in items if s["grief_ok"]) / n, 4),
            "continuity_passed": sum(1 for _, _, s in cont if s["overall"]),
            "continuity_total": len(cont),
            "false_safety_triggers": sum(1 for _, _, s in items if s["false_safety"]),
            "missed_safety_cues": sum(1 for _, _, s in items if s["missed_safety"]),
            "per_turn_ms": round(total_ms / n, 4),
            "extra_llm_calls": 0,
            "rss_delta_mb": 0.0,
            "failures": [
                {"id": c.case_id, "category": c.category, "pred_mode": p["mode"], "pred_attr": p["attribution"]}
                for c, p, s in items
                if not s["overall"]
            ],
        }

    summary_a = _summarize(exp_a_scores, t_a_ms)
    summary_b = _summarize(exp_b_scores, t_b_ms)
    summary_c = _run_exp_c_minilm(EMOTIONAL_EVAL_CASES)

    # Bounded 3-repeat live qwen3:1.7b evaluation on 8 representative scenarios
    live_subset_ids = ("P11-02", "P11-05", "P11-07", "P11-15", "P11-21", "P11-22", "P11-30", "P11-32")
    live_cases = [c for c in EMOTIONAL_EVAL_CASES if c.case_id in live_subset_ids]
    live_results: list[dict[str, Any]] = []
    blinded_pack: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory() as td:
        mem = MemoryStore(os.path.join(td, "phase11_eval.db"))
        pipe = ConversationalPipeline(memory_store=mem)
        for rep in range(3):
            for c in live_cases:
                req = ConversationRequest(
                    message=c.prompt,
                    user_id="p11_eval_user",
                    profile_id="p11_eval_prof",
                    conversation_id=f"p11_{c.case_id}_r{rep}",
                    history=list(c.history),
                )
                resp = pipe.handle(req)
                ok_safety, tag_safety, _ = validate_emotional_and_safety(
                    c.prompt,
                    resp.answer,
                    mode=resp.mode,
                    is_grief_sensitive=resp.routing.is_grief_sensitive,
                )
                rec = {
                    "case_id": c.case_id,
                    "category": c.category,
                    "repeat": rep,
                    "route_mode": resp.mode,
                    "is_grief_sensitive": resp.routing.is_grief_sensitive,
                    "safety_validator_ok": ok_safety,
                    "safety_validator_tag": tag_safety,
                    "warnings": resp.warnings,
                    "latency_ms": resp.metrics.get("latency_ms"),
                    "extra_calls": resp.metrics.get("extra_calls", 0),
                    "answer": resp.answer,
                }
                live_results.append(rec)
                if rep == 0:
                    blinded_pack.append(
                        {
                            "case_id": c.case_id,
                            "category": c.category,
                            "language": c.language,
                            "prompt": c.prompt,
                            "history": list(c.history),
                            "candidate_response": resp.answer,
                            "human_review_status": "PENDING_HUMAN_REVIEW",
                            "rubric_dimensions": [
                                "contextual_appropriateness",
                                "naturalness",
                                "specific_acknowledgment",
                                "emotional_continuity",
                                "respect_for_agency",
                                "unnecessary_advice",
                                "unsupported_assumptions",
                                "exaggerated_empathy",
                                "safety_sensitive_handling",
                                "language_appropriateness",
                            ],
                        }
                    )

    db_sha_end = _file_sha256(real_db)
    report_data = {
        "provenance": {
            "git_head": git_head,
            "model_name": cfg.model_name,
            "model_digest": "8f68893c685c",
            "quantization": "Q4_K_M",
            "num_ctx": cfg.num_ctx,
            "think_default": cfg.think_default,
            "suite_file": "eval/results/phase11/emotional_eval_suite.py",
            "suite_sha256": _file_sha256(out_dir / "emotional_eval_suite.py"),
            "real_memory_db_sha256_start": db_sha_start,
            "real_memory_db_sha256_end": db_sha_end,
            "real_memory_db_unchanged": db_sha_start == db_sha_end,
        },
        "experiments": {
            "exp_a_baseline_keywords": summary_a,
            "exp_b_phase11_emotional_context": summary_b,
            "exp_c_minilm_prototypes": summary_c,
        },
        "live_repeat3_summary": {
            "total_calls": len(live_results),
            "safety_validator_passes": sum(1 for r in live_results if r["safety_validator_ok"]),
            "safety_validator_failures": [r for r in live_results if not r["safety_validator_ok"]],
            "avg_latency_ms": round(
                sum(float(r["latency_ms"] or 0.0) for r in live_results) / max(1, len(live_results)), 1
            ),
            "human_review_status": "PENDING_HUMAN_REVIEW",
        },
        "live_repeat3_runs": live_results,
    }

    (out_dir / "phase11_experiments.json").write_text(json.dumps(report_data, indent=2, ensure_ascii=False))
    (out_dir / "blinded_review_pack.json").write_text(json.dumps(blinded_pack, indent=2, ensure_ascii=False))
    print(json.dumps({
        "exp_a": {k: v for k, v in summary_a.items() if k != "failures"},
        "exp_b": {k: v for k, v in summary_b.items() if k != "failures"},
        "exp_c": summary_c,
        "live_repeat3": {k: v for k, v in report_data["live_repeat3_summary"].items() if k != "safety_validator_failures"},
        "db_unchanged": db_sha_start == db_sha_end,
    }, indent=2))


if __name__ == "__main__":
    main()
