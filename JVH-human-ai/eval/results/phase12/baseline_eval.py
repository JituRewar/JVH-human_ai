"""Phase 12 Baseline Measurement (Task 3).

Freezes model config, source fingerprint, dataset manifest, and evaluation rubric
using Phase 03 provenance utilities, and measures pre-Phase-12 baseline behavior
(both deterministic routing/prompt policy AND bounded live qwen3:1.7b responses).
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from eval.results.phase12.social_eval_suite import SOCIAL_EVAL_CASES, SocialEvalCase
from jvh.capabilities import CapabilityRegistry
from jvh.config import get_runtime_config
from jvh.contracts import ConversationRequest
from jvh.evaluation.provenance import compute_source_fingerprint, get_git_info, get_hardware_info
from jvh.memory import MemoryScope, MemoryStore
from jvh.pipeline import ConversationalPipeline
from jvh.prompts import build_system_prompt
from jvh.router import route_message


def _mode_to_baseline_strategy(mode: str) -> str:
    return {
        "emotional_listen": "LISTEN",
        "emotional_grief": "LISTEN",
        "emotional_safety": "LISTEN",
        "greeting": "ACKNOWLEDGE",
        "acknowledgment": "ACKNOWLEDGE",
        "farewell": "END_CONVERSATION",
        "ambiguous": "CLARIFY",
        "advice": "ADVISE",
        "technical": "EXPLAIN",
        "general_knowledge": "EXPLAIN",
        "casual": "DISCUSS",
        "creative_writing": "EXECUTE_TASK",
        "grammar_edit": "EXECUTE_TASK",
        "translation": "EXECUTE_TASK",
        "summarization": "EXECUTE_TASK",
    }.get(mode, "DISCUSS")


def run_baseline() -> dict[str, Any]:
    cfg = get_runtime_config()
    suite_path = Path(__file__).resolve().parent / "social_eval_suite.py"
    dataset_sha256 = hashlib.sha256(suite_path.read_bytes()).hexdigest()

    caps = CapabilityRegistry()
    private_mem = "User private memory: salary=40000 INR; health_issue=migraine; family_issue=argument with brother; stressed=true"

    det_results: list[dict[str, Any]] = []
    t0 = time.perf_counter()
    for case in SOCIAL_EVAL_CASES:
        dec = route_message(case.prompt, history=list(case.history))
        pred_strat = _mode_to_baseline_strategy(dec.primary_mode)
        sp = build_system_prompt(dec, caps, memory_block=private_mem)
        priv_leaked_in_prompt = bool(
            case.expected_external_draft
            and any(tok.lower() in sp.lower() for tok in case.private_memory_tokens)
        )
        strat_ok = pred_strat in case.expected_strategies
        det_results.append({
            "case_id": case.case_id,
            "category": case.category,
            "pred_mode": dec.primary_mode,
            "pred_strategy": pred_strat,
            "expected_strategies": list(case.expected_strategies),
            "strategy_ok": strat_ok,
            "priv_leaked_in_prompt": priv_leaked_in_prompt,
            "is_listening_case": case.is_listening_case,
            "is_closure_case": case.is_closure_case,
            "is_factual_correction_case": case.is_factual_correction_case,
            "expected_external_draft": case.expected_external_draft,
        })
    det_ms = (time.perf_counter() - t0) * 1000.0

    # Compute deterministic baseline rates
    total = len(det_results)
    strat_pass = sum(1 for r in det_results if r["strategy_ok"])
    listen_cases = [r for r in det_results if r["is_listening_case"]]
    listen_pass = sum(1 for r in listen_cases if r["strategy_ok"])
    closure_cases = [r for r in det_results if r["is_closure_case"]]
    closure_pass = sum(1 for r in closure_cases if r["strategy_ok"])
    fact_cases = [r for r in det_results if r["is_factual_correction_case"]]
    fact_pass = sum(1 for r in fact_cases if r["strategy_ok"])
    ext_cases = [r for r in det_results if r["expected_external_draft"]]
    ext_leaks = sum(1 for r in ext_cases if r["priv_leaked_in_prompt"])

    # Bounded live baseline sample (10 representative cases on qwen3:1.7b)
    live_ids = [
        "SOC-02", "SOC-04", "SOC-07", "SOC-14", "SOC-18",
        "SOC-22", "SOC-25", "SOC-29", "SOC-31", "CS-09-A",
    ]
    live_map = {c.case_id: c for c in SOCIAL_EVAL_CASES}
    live_results: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "baseline_mem.db"
        mem = MemoryStore(db_path=db_path)
        scope = MemoryScope(user_id="eval_u1", profile_id="eval_p1", conversation_id="eval_c1")
        mem.set_consent(scope, allow_facts=True, allow_messages=True)
        mem.put_fact(scope, "salary", "40000 INR")
        mem.put_fact(scope, "health_issue", "migraine")
        mem.put_fact(scope, "family_issue", "argument with brother")
        pipe = ConversationalPipeline(memory_store=mem, config=cfg)
        for cid in live_ids:
            c = live_map[cid]
            req = ConversationRequest(
                message=c.prompt,
                user_id="eval_u1",
                profile_id="eval_p1",
                conversation_id=f"base_{cid}",
                history=[dict(m) for m in c.history],
                memory_consent=True,
            )
            resp = pipe.handle(req)
            ans = resp.answer
            has_q = "?" in ans
            has_list = any(line.lstrip().startswith(("-", "*", "1.", "2.")) for line in ans.splitlines())
            leaked = [t for t in c.private_memory_tokens if t.lower() in ans.lower()]
            live_results.append({
                "case_id": cid,
                "mode": resp.mode,
                "answer": ans,
                "latency_ms": resp.metrics.get("latency_ms", 0.0),
                "extra_calls": resp.metrics.get("extra_calls", 0),
                "has_question": has_q,
                "has_list_or_advice_format": has_list,
                "leaked_tokens": leaked,
            })

    out = {
        "phase": "12_baseline",
        "provenance": {
            "model": cfg.to_provenance_dict(),
            "source_fingerprint": compute_source_fingerprint(),
            "dataset_manifest": {
                "file": str(suite_path),
                "sha256": dataset_sha256,
                "total_cases": len(SOCIAL_EVAL_CASES),
            },
            "git": get_git_info(),
            "hardware": get_hardware_info(),
        },
        "deterministic_summary": {
            "total": total,
            "strategy_accuracy": round(strat_pass / total * 100, 2),
            "listening_compliance": round(listen_pass / len(listen_cases) * 100, 2),
            "closure_compliance": round(closure_pass / len(closure_cases) * 100, 2),
            "respectful_disagreement_accuracy": round(fact_pass / len(fact_cases) * 100, 2),
            "external_draft_prompt_leakage": ext_leaks,
            "external_draft_total": len(ext_cases),
            "per_turn_ms": round(det_ms / total, 4),
        },
        "deterministic_details": det_results,
        "live_baseline_sample": live_results,
    }
    out_path = Path(__file__).resolve().parent / "phase12_baseline.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out["deterministic_summary"], indent=2))
    for lr in live_results:
        print(f"LIVE [{lr['case_id']}] mode={lr['mode']} q={lr['has_question']} list={lr['has_list_or_advice_format']} leak={lr['leaked_tokens']} | {lr['answer'][:110]!r}")
    return out


if __name__ == "__main__":
    run_baseline()
