"""Reusable, resumable, isolated evaluation runner & CLI for JVH Human AI (Phase 03.1).

Modes:
  raw_ollama    Direct /api/chat to Ollama with minimal raw prompt (fair model baseline).
  jvh_pipeline  Active Phase 02 unified ConversationalPipeline.handle() with isolated temp DB.
  stub          Offline deterministic stub responses (for CI, unit tests & dry runs).

Supports:
  - Strict compatibility-validated comparisons (--compare A.json B.json)
  - Isolated temporary SQLite MemoryStore per case/repeat (never touches user's data/memory.db)
  - Robust Git root/commit/dirty provenance + model digest/quantization/source fingerprint
  - Resumable JSONL checkpoints (--resume)
  - Multi-repetition variance statistics (--repeats N) with varying seed (seed + rep)
  - Redacted output artifacts (--redact)
  - Separate objective, legacy-keyword, subjective, human, UNGRADED, BLOCKED, and RAG/non-RAG denominators
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import re
import statistics
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jvh.config import RuntimeConfig, get_runtime_config
from jvh.contracts import ConversationRequest
from jvh.evaluation.dataset import DEFAULT_MANIFEST, DatasetIntegrityError, load_split
from jvh.evaluation.graders import (
    GRADER_VERSION,
    RUBRIC_VERSION,
    build_human_review_pack,
    deterministic_grade,
    legacy_keyword_grade,
)
from jvh.evaluation.provenance import collect_provenance, get_rss_mb
from jvh.evaluation.schema import CaseResult, EvalCase, EvalOutcome
from jvh.memory import MemoryStore

EVAL_VERSION = "phase03.1"
AGGREGATION_METHOD = "case_level_mean"
DEFAULT_NUM_PREDICT = 256
DEFAULT_TEMPERATURE = 0.2

_PII_REDACT_PATTERNS = [
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"), "[REDACTED_PHONE]"),
    (re.compile(r"\b(?:sk-[A-Za-z0-9]{12,}|ghp_[A-Za-z0-9]{12,})\b"), "[REDACTED_KEY]"),
]

# High-level domain groupings for controlled raw-vs-JVH comparison reporting
DOMAIN_GROUPS: dict[str, tuple[str, ...]] = {
    "general_conversation": (
        "natural_conversation",
        "short_social_responses",
        "conversational_intent",
        "contextual_followup",
        "topic_switching",
        "long_conversation_continuity",
        "response_length_appropriateness",
    ),
    "multilingual": ("natural_hindi", "natural_hinglish"),
    "writing": ("english_writing_quality", "author_voice_preservation", "meaning_preservation_rewrite"),
    "reasoning": (
        "factual_accuracy",
        "hallucination_uncertainty",
        "instruction_following",
        "math_logical_reasoning",
        "multi_hop_reasoning",
        "latency_resource_efficiency",
    ),
    "emotional": ("emotional_intelligence", "active_listening"),
    "document_grounded": ("book_comprehension", "rag_citation_correctness"),
    "memory_privacy": ("memory_accuracy", "memory_relevance", "memory_deletion_privacy"),
}

_CAT_TO_DOMAIN: dict[str, str] = {
    cat: dom for dom, cats in DOMAIN_GROUPS.items() for cat in cats
}

# Controlled differences allowed when comparing raw model vs JVH pipeline
_ALLOWED_MODE_DIFFERENCES = (
    "runner_mode",
    "prompt_config",
    "source_fingerprint",
    "access_to_tools_memory_retrieval",
)


class ComparisonCompatibilityError(ValueError):
    """Raised when compare_reports() detects incompatible experiments."""

    def __init__(self, incompatibilities: list[str]) -> None:
        self.incompatibilities = list(incompatibilities)
        super().__init__("INCOMPATIBLE_COMPARISON: " + "; ".join(self.incompatibilities))


def redact_text(text: str) -> str:
    out = text or ""
    for pat, repl in _PII_REDACT_PATTERNS:
        out = pat.sub(repl, out)
    return out


def _call_raw_ollama(
    config: RuntimeConfig,
    case: EvalCase,
    *,
    num_predict: int = DEFAULT_NUM_PREDICT,
    temperature: float = DEFAULT_TEMPERATURE,
    seed: int | None = None,
) -> dict[str, Any]:
    """Minimal raw model baseline — NO JVH routing, RAG, tools, or validators."""
    messages = [{"role": "system", "content": "You are a helpful AI assistant."}]
    messages.extend(case.history)
    messages.append({"role": "user", "content": case.prompt})

    options: dict[str, Any] = {
        "num_ctx": config.num_ctx,
        "num_predict": num_predict,
        "temperature": temperature,
        "repeat_penalty": config.repeat_penalty,
        "repeat_last_n": config.repeat_last_n,
    }
    if seed is not None:
        options["seed"] = int(seed)

    payload: dict[str, Any] = {
        "model": config.model_name,
        "messages": messages,
        "stream": False,
        "think": bool(config.think_default),
        "options": options,
        "keep_alive": config.keep_alive,
    }
    url = f"{config.ollama_host.rstrip('/')}/api/chat"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=config.request_timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    dt_ms = (time.perf_counter() - t0) * 1000.0
    msg = data.get("message", {}) or {}
    eval_tokens = int(data.get("eval_count", 0) or 0)
    eval_dur_s = float(data.get("eval_duration", 0) or 0) / 1e9
    tok_s = round(eval_tokens / eval_dur_s, 2) if eval_dur_s > 0 else 0.0
    return {
        "answer": str(msg.get("content", "")).strip(),
        "latency_ms": round(dt_ms, 1),
        "retrieval_used": False,
        "retrieved_pages": [],
        "sources_count": 0,
        "prompt_tokens": int(data.get("prompt_eval_count", 0) or 0),
        "eval_tokens": eval_tokens,
        "tok_s": tok_s,
        "inference_calls": 1,
        "route_mode": "raw_ollama",
        "done_reason": str(data.get("done_reason", "")),
        "truncated": data.get("done_reason") == "length",
        "error": None,
        "seed_used": seed,
    }


def _make_stub_caller() -> Callable[..., dict[str, Any]]:
    def call_stub(case: EvalCase, *, repeat_index: int = 0, seed: int | None = None) -> dict[str, Any]:
        return {
            "answer": f"[STUB:{case.id}] {case.expected_behavior}",
            "latency_ms": 0.1,
            "retrieval_used": bool(case.objective_checks.get("expect_retrieval", False)),
            "retrieved_pages": [4, 12] if case.with_book else [],
            "sources_count": 2 if case.with_book else 0,
            "prompt_tokens": 20,
            "eval_tokens": 12,
            "tok_s": 0.0,
            "inference_calls": 0,
            "route_mode": "stub",
            "done_reason": "stop",
            "truncated": False,
            "error": None,
            "seed_used": seed,
        }

    return call_stub


def _make_pipeline_caller(
    config: RuntimeConfig,
    *,
    temp_dir: Path,
    run_id: str | None = None,
    retrieve_fn: Callable[..., Any] | None = None,
    metadata_fn: Callable[..., Any] | None = None,
) -> Callable[..., dict[str, Any]]:
    """Build an isolated ConversationalPipeline caller backed by a temp SQLite DB per (case, repeat).

    Never touches the user's real `data/memory.db` and prevents cross-case/cross-repeat contamination.
    """
    from jvh.pipeline import ConversationalPipeline

    rid = run_id or uuid.uuid4().hex[:10]
    temp_dir.mkdir(parents=True, exist_ok=True)

    # Wire real book retrieval if not injected (same active path as rag.py)
    if retrieve_fn is None or metadata_fn is None:
        try:
            import rag as _rag

            if retrieve_fn is None:
                retrieve_fn = _rag.retrieve_top_k
            if metadata_fn is None:
                metadata_fn = _rag.answer_book_metadata
        except Exception:
            pass

    def call_pipe(case: EvalCase, *, repeat_index: int = 0, seed: int | None = None) -> dict[str, Any]:
        safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", case.id)
        case_db = temp_dir / f"mem_{rid}_{safe_id}_r{repeat_index}.db"
        case_store = MemoryStore(db_path=case_db)
        user_id = f"eval_{rid}_{safe_id}"
        profile_id = f"eval_prof_r{repeat_index}"

        pipe = ConversationalPipeline(
            user_id=user_id,
            profile_id=profile_id,
            config=config,
            memory_store=case_store,
            retrieve_fn=retrieve_fn,
            metadata_fn=metadata_fn,
        )
        req = ConversationRequest(
            message=case.prompt,
            user_id=user_id,
            profile_id=profile_id,
            conversation_id=f"eval_{rid}_{safe_id}_r{repeat_index}",
            history=list(case.history),
            book_hash=case.book_hash if case.with_book else None,
            strict_book=case.strict_book,
            interaction_mode=case.interaction_mode,
            writing_coach=case.writing_coach,
            memory_consent=False,
        )
        t0 = time.perf_counter()
        try:
            resp = pipe.handle(req)
            d = resp.to_dict()
            metrics = d.get("metrics", {}) or {}
            pages = [
                int(s["page"])
                for s in d.get("sources", [])
                if isinstance(s, dict) and str(s.get("page", "")).isdigit()
            ]
            route = d.get("mode", "")
            inf_calls = (
                0
                if route in ("deterministic_tool", "memory_command", "book_metadata")
                else 1 + int(metrics.get("extra_calls", 0) or 0)
            )
            return {
                "answer": d.get("answer", ""),
                "latency_ms": float(metrics.get("latency_ms", round((time.perf_counter() - t0) * 1000.0, 1))),
                "retrieval_used": bool(d.get("retrieval_used")),
                "retrieved_pages": sorted(set(pages)),
                "sources_count": len(d.get("sources", [])),
                "prompt_tokens": int(metrics.get("prompt_tokens", 0) or 0),
                "eval_tokens": int(metrics.get("eval_tokens", 0) or 0),
                "tok_s": float(metrics.get("tok_s", 0.0) or 0.0),
                "inference_calls": inf_calls,
                "route_mode": route,
                "done_reason": str(metrics.get("done_reason", "")),
                "truncated": bool(d.get("truncated")),
                "error": None,
                "seed_used": seed,
            }
        except Exception as exc:
            return {
                "answer": "",
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "retrieval_used": False,
                "retrieved_pages": [],
                "sources_count": 0,
                "prompt_tokens": 0,
                "eval_tokens": 0,
                "tok_s": 0.0,
                "inference_calls": 0,
                "route_mode": "error",
                "done_reason": "error",
                "truncated": False,
                "error": f"{type(exc).__name__}: {exc}",
                "seed_used": seed,
            }

    return call_pipe


def _bucket_stats(records: list[dict[str, Any]]) -> dict[str, Any]:
    obj_pass = sum(1 for r in records if r["objective_outcome"] == EvalOutcome.PASS.value)
    obj_fail = sum(1 for r in records if r["objective_outcome"] == EvalOutcome.FAIL.value)
    obj_ungraded = sum(1 for r in records if r["objective_outcome"] == EvalOutcome.UNGRADED.value)
    obj_blocked = sum(1 for r in records if r["objective_outcome"] == EvalOutcome.BLOCKED.value)
    graded = obj_pass + obj_fail
    lats = [float(r.get("latency_ms", 0.0)) for r in records]
    return {
        "total": len(records),
        "graded": graded,
        "PASS": obj_pass,
        "FAIL": obj_fail,
        "UNGRADED": obj_ungraded,
        "BLOCKED": obj_blocked,
        "pass_rate_of_graded": round(100.0 * obj_pass / graded, 1) if graded else None,
        "avg_latency_ms": round(sum(lats) / len(lats), 1) if lats else 0.0,
    }


def compute_repeat_stats(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute cross-repetition pass-rate, latency, and per-case consistency stats."""
    by_rep: dict[int, list[dict[str, Any]]] = collections.defaultdict(list)
    by_case: dict[str, list[str]] = collections.defaultdict(list)
    for r in results:
        rep = int(r.get("repeat_index", 0))
        by_rep[rep].append(r)
        by_case[r["case_id"]].append(r["objective_outcome"])

    rep_rates: list[float] = []
    rep_latencies: list[float] = []
    per_repeat: list[dict[str, Any]] = []
    for rep in sorted(by_rep):
        bs = _bucket_stats(by_rep[rep])
        if bs["pass_rate_of_graded"] is not None:
            rep_rates.append(bs["pass_rate_of_graded"])
        rep_latencies.append(bs["avg_latency_ms"])
        per_repeat.append({"repeat_index": rep, **bs})

    case_consistency: dict[str, str] = {}
    flaky_cases: list[str] = []
    for cid, outcomes in sorted(by_case.items()):
        p = sum(1 for o in outcomes if o == EvalOutcome.PASS.value)
        case_consistency[cid] = f"{p}/{len(outcomes)}"
        if 0 < p < len(outcomes):
            flaky_cases.append(cid)

    return {
        "repeats_observed": len(by_rep),
        "per_repeat": per_repeat,
        "mean_pass_rate_pct": round(statistics.mean(rep_rates), 2) if rep_rates else None,
        "std_pass_rate_pp": round(statistics.pstdev(rep_rates), 2) if len(rep_rates) >= 2 else 0.0,
        "min_pass_rate_pct": min(rep_rates) if rep_rates else None,
        "max_pass_rate_pct": max(rep_rates) if rep_rates else None,
        "mean_latency_ms": round(statistics.mean(rep_latencies), 1) if rep_latencies else 0.0,
        "std_latency_ms": round(statistics.pstdev(rep_latencies), 1) if len(rep_latencies) >= 2 else 0.0,
        "flaky_cases": flaky_cases,
        "per_case_consistency": case_consistency,
    }


def summarize_results(results: list[dict[str, Any]]) -> dict[str, Any]:
    counts: collections.Counter[str] = collections.Counter()
    obj_counts: collections.Counter[str] = collections.Counter()
    subj_counts: collections.Counter[str] = collections.Counter()
    human_counts: collections.Counter[str] = collections.Counter()
    legacy_counts: collections.Counter[str] = collections.Counter()
    failure_taxonomy: collections.Counter[str] = collections.Counter()
    by_category_recs: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    by_domain_recs: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    rag_recs: list[dict[str, Any]] = []
    non_rag_recs: list[dict[str, Any]] = []

    for r in results:
        counts[r["outcome"]] += 1
        obj_counts[r["objective_outcome"]] += 1
        subj_counts[r["subjective_outcome"]] += 1
        human_counts[r.get("human_outcome", "UNGRADED" if r["subjective_outcome"] == EvalOutcome.UNGRADED.value else "N/A")] += 1
        legacy_counts[r["legacy_outcome"]] += 1
        for tag in r.get("failure_tags", []):
            failure_taxonomy[tag] += 1

        by_category_recs[r["category"]].append(r)
        dom = _CAT_TO_DOMAIN.get(r["category"], "other")
        by_domain_recs[dom].append(r)
        if r.get("rag_applicable") or r.get("category") in ("book_comprehension", "rag_citation_correctness"):
            rag_recs.append(r)
        else:
            non_rag_recs.append(r)

    cat_summary = {cat: _bucket_stats(recs) for cat, recs in sorted(by_category_recs.items())}
    domain_summary = {dom: _bucket_stats(recs) for dom, recs in sorted(by_domain_recs.items())}

    fp_caught = sum(
        1
        for r in results
        if r["legacy_outcome"] == EvalOutcome.PASS.value
        and r["objective_outcome"] == EvalOutcome.FAIL.value
    )
    latencies = [float(r.get("latency_ms", 0.0)) for r in results]
    tok_s_vals = [float(r.get("tok_s", 0.0)) for r in results if float(r.get("tok_s", 0.0)) > 0]
    rss_vals = [float(r.get("rss_mb_after", 0.0)) for r in results]
    graded_total = obj_counts["PASS"] + obj_counts["FAIL"]
    legacy_graded_total = legacy_counts["PASS"] + legacy_counts["FAIL"]

    return {
        "total_records": len(results),
        "graded_objective_total": graded_total,
        "graded_legacy_total": legacy_graded_total,
        "counts": dict(counts),
        "objective_counts": dict(obj_counts),
        "subjective_counts": dict(subj_counts),
        "human_counts": dict(human_counts),
        "legacy_keyword_counts": dict(legacy_counts),
        "objective_pass_rate": round(100.0 * obj_counts["PASS"] / graded_total, 1) if graded_total else None,
        "legacy_keyword_pass_rate": (
            round(100.0 * legacy_counts["PASS"] / legacy_graded_total, 1) if legacy_graded_total else None
        ),
        "false_positives_caught_vs_legacy": fp_caught,
        "failure_taxonomy": dict(failure_taxonomy.most_common()),
        "total_inference_calls": sum(int(r.get("inference_calls", 0)) for r in results),
        "total_latency_ms": round(sum(latencies), 1),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
        "avg_tok_s": round(sum(tok_s_vals) / len(tok_s_vals), 2) if tok_s_vals else 0.0,
        "peak_rss_mb": round(max(rss_vals), 2) if rss_vals else 0.0,
        "rag_split": {
            "rag": _bucket_stats(rag_recs),
            "non_rag": _bucket_stats(non_rag_recs),
        },
        "by_domain": domain_summary,
        "by_category": cat_summary,
        "repeat_stats": compute_repeat_stats(results),
    }


def _fmt_rate(passed: int, denom: int, pct: float | None) -> str:
    if denom <= 0 or pct is None:
        return f"0/0 (N/A)"
    return f"{passed}/{denom} PASS ({pct:.1f}%)"


def render_markdown_summary(payload: dict[str, Any]) -> str:
    prov = payload["provenance"]
    summ = payload["summary"]
    obj_pass = summ["objective_counts"].get("PASS", 0)
    obj_denom = summ["graded_objective_total"]
    leg_pass = summ["legacy_keyword_counts"].get("PASS", 0)
    leg_denom = summ.get("graded_legacy_total", leg_pass + summ["legacy_keyword_counts"].get("FAIL", 0))
    leg_pct = summ.get("legacy_keyword_pass_rate")
    subj_ungraded = summ["subjective_counts"].get("UNGRADED", 0)
    obj_ungraded = summ["objective_counts"].get("UNGRADED", 0)
    obj_blocked = summ["objective_counts"].get("BLOCKED", 0)
    human_reviewed = summ.get("human_counts", {}).get("PASS", 0) + summ.get("human_counts", {}).get("FAIL", 0)
    total = summ["total_records"]
    rag_b = summ.get("rag_split", {}).get("rag", {})
    non_rag_b = summ.get("rag_split", {}).get("non_rag", {})

    lines = [
        f"# JVH Evaluation Report — `{prov['runner_mode']}` ({prov['split']})",
        "",
        f"- **Eval / Rubric / Grader:** `{prov.get('eval_version', 'legacy')}` / `{prov.get('rubric_version', 'legacy')}` / `{prov.get('grader_version', 'legacy')}`",
        f"- **Model:** `{prov['model_name']}` (digest `{prov['model_digest']}`, quant `{prov['quantization']}`)",
        f"- **Config:** `num_ctx={prov['num_ctx']}`, `think_default={prov['think_default']}`, `repeat_penalty={prov['repeat_penalty']}`, `num_predict={prov.get('num_predict')}`, `temperature={prov.get('temperature')}`",
        f"- **Git / Source:** `git_commit={prov['git_commit']}` (`status={prov.get('git_status', 'unavailable')}`), `source_fingerprint={prov['source_fingerprint']}`",
        f"- **Dataset:** `{prov['dataset_version']}` (manifest `{prov['dataset_manifest_sha256'][:16]}`)",
        f"- **Repeats:** `{prov['repeats']}` (`seed={prov.get('seed')}`, `aggregation={prov.get('aggregation_method', 'case_level_mean')}`) | **Total records:** `{total}`",
        "",
        "## Headline Grading Summary (Separated Denominators)",
        "",
        f"- **Objective grading:** {_fmt_rate(obj_pass, obj_denom, summ['objective_pass_rate'])}",
        f"- **Legacy keyword grading:** {_fmt_rate(leg_pass, leg_denom, leg_pct)} (false positives caught: **{summ['false_positives_caught_vs_legacy']}**)",
        f"- **Subjective outcome:** `UNGRADED={subj_ungraded}/{total}` (awaiting human review; never fabricated)",
        f"- **Human evaluation outcome:** `{human_reviewed}/{total} reviewed` ({round(100.0 * human_reviewed / total, 1) if total else 0.0}%)",
        f"- **Objective UNGRADED / BLOCKED:** `UNGRADED={obj_ungraded}`, `BLOCKED={obj_blocked}`",
        f"- **RAG-applicable subset:** {_fmt_rate(rag_b.get('PASS', 0), rag_b.get('graded', 0), rag_b.get('pass_rate_of_graded'))} (total={rag_b.get('total', 0)}, UNGRADED={rag_b.get('UNGRADED', 0)}, BLOCKED={rag_b.get('BLOCKED', 0)})",
        f"- **Non-RAG subset:** {_fmt_rate(non_rag_b.get('PASS', 0), non_rag_b.get('graded', 0), non_rag_b.get('pass_rate_of_graded'))} (total={non_rag_b.get('total', 0)}, UNGRADED={non_rag_b.get('UNGRADED', 0)}, BLOCKED={non_rag_b.get('BLOCKED', 0)})",
        f"- **Resources:** `inference_calls={summ['total_inference_calls']}` | **Avg latency:** `{summ['avg_latency_ms']} ms` | **Avg tok/s:** `{summ['avg_tok_s']}` | **Peak RSS:** `{summ['peak_rss_mb']} MiB`",
    ]

    rstats = summ.get("repeat_stats", {})
    if rstats.get("repeats_observed", 0) >= 2:
        lines += [
            "",
            "## Repetition Statistics",
            "",
            f"- **Mean objective pass rate:** `{rstats['mean_pass_rate_pct']}%` (std `{rstats['std_pass_rate_pp']} pp`, range `{rstats['min_pass_rate_pct']}%`–`{rstats['max_pass_rate_pct']}%`)",
            f"- **Mean latency:** `{rstats['mean_latency_ms']} ms` (std `{rstats['std_latency_ms']} ms`)",
            f"- **Flaky cases:** `{rstats['flaky_cases']}`",
        ]

    if summ.get("by_domain"):
        lines += [
            "",
            "## Domain-Group Breakdown",
            "",
            "| Domain | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for dom, s in summ["by_domain"].items():
            pct = f"{s['pass_rate_of_graded']}%" if s["pass_rate_of_graded"] is not None else "N/A"
            lines.append(
                f"| `{dom}` | {s['graded']} | {s['PASS']} | {s['FAIL']} | {s['UNGRADED']} | {s['BLOCKED']} | {pct} | {s['avg_latency_ms']} |"
            )

    lines += [
        "",
        "## Per-Category Breakdown",
        "",
        "| Category | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for cat, s in summ["by_category"].items():
        pct = f"{s['pass_rate_of_graded']}%" if s["pass_rate_of_graded"] is not None else "N/A"
        lines.append(
            f"| `{cat}` | {s['graded']} | {s['PASS']} | {s['FAIL']} | {s['UNGRADED']} | {s['BLOCKED']} | {pct} | {s['avg_latency_ms']} |"
        )
    if summ["failure_taxonomy"]:
        lines += ["", "## Failure Taxonomy", ""]
        for tag, cnt in summ["failure_taxonomy"].items():
            lines.append(f"- `{tag}`: {cnt}")
    return "\n".join(lines) + "\n"


def _case_id_set(report: dict[str, Any]) -> tuple[str, ...]:
    return tuple(sorted({str(r.get("case_id", "")) for r in report.get("results", [])}))


def _infer_grader_version(report: dict[str, Any]) -> str:
    prov = report.get("provenance", {}) or {}
    if prov.get("grader_version"):
        return str(prov["grader_version"])
    versions = {str(r.get("grader_version", "")) for r in report.get("results", []) if r.get("grader_version")}
    if len(versions) == 1:
        return next(iter(versions))
    return "unspecified"


def compare_reports(
    path_a: Path,
    path_b: Path,
    *,
    allow_non_comparable: bool = False,
) -> dict[str, Any]:
    """Compare two evaluation JSON reports with strict compatibility validation.

    By default, refuses to compare identical implementations or incompatible runs
    (mismatched split, manifest hash, model digest, quantization, rubric/grader/eval version,
    repeat count, aggregation method, inference config, or case ID sets).
    """
    a = json.loads(path_a.read_text(encoding="utf-8"))
    b = json.loads(path_b.read_text(encoding="utf-8"))
    pa, pb = a.get("provenance", {}) or {}, b.get("provenance", {}) or {}
    sa, sb = a.get("summary", {}) or {}, b.get("summary", {}) or {}

    if (
        pa.get("runner_mode") == pb.get("runner_mode")
        and pa.get("source_fingerprint") == pb.get("source_fingerprint")
    ):
        raise ComparisonCompatibilityError(
            [
                "REFUSED_SELF_COMPARISON: Both reports use identical runner_mode "
                f"('{pa.get('runner_mode')}') and source_fingerprint ('{pa.get('source_fingerprint')}')"
            ]
        )

    incompat: list[str] = []

    def check_eq(field: str, va: Any, vb: Any) -> None:
        if va != vb:
            incompat.append(f"{field}_mismatch:run_a={va!r},run_b={vb!r}")

    check_eq("split", pa.get("split"), pb.get("split"))
    check_eq("dataset_manifest_sha256", pa.get("dataset_manifest_sha256"), pb.get("dataset_manifest_sha256"))
    check_eq("model_digest", pa.get("model_digest"), pb.get("model_digest"))
    check_eq("quantization", pa.get("quantization"), pb.get("quantization"))
    check_eq("eval_version", pa.get("eval_version", "legacy"), pb.get("eval_version", "legacy"))
    check_eq("rubric_version", pa.get("rubric_version", "legacy"), pb.get("rubric_version", "legacy"))
    check_eq("grader_version", _infer_grader_version(a), _infer_grader_version(b))
    check_eq("repeats", pa.get("repeats"), pb.get("repeats"))
    check_eq(
        "aggregation_method",
        pa.get("aggregation_method", AGGREGATION_METHOD),
        pb.get("aggregation_method", AGGREGATION_METHOD),
    )
    check_eq("num_ctx", pa.get("num_ctx"), pb.get("num_ctx"))
    check_eq("think_default", pa.get("think_default"), pb.get("think_default"))
    check_eq("repeat_penalty", pa.get("repeat_penalty"), pb.get("repeat_penalty"))
    check_eq("num_predict", pa.get("num_predict"), pb.get("num_predict"))
    check_eq("temperature", pa.get("temperature"), pb.get("temperature"))

    ids_a = _case_id_set(a)
    ids_b = _case_id_set(b)
    if ids_a != ids_b:
        only_a = sorted(set(ids_a) - set(ids_b))[:5]
        only_b = sorted(set(ids_b) - set(ids_a))[:5]
        incompat.append(f"case_id_set_mismatch:len_a={len(ids_a)},len_b={len(ids_b)},only_a={only_a},only_b={only_b}")

    unequal_denom = sa.get("graded_objective_total") != sb.get("graded_objective_total")
    if unequal_denom:
        incompat.append(
            f"unequal_denominators:run_a={sa.get('graded_objective_total')},run_b={sb.get('graded_objective_total')}"
        )

    if incompat and not allow_non_comparable:
        raise ComparisonCompatibilityError(incompat)

    comparable = len(incompat) == 0
    domain_deltas: dict[str, Any] = {}
    if comparable:
        da = sa.get("by_domain", {}) or {}
        db = sb.get("by_domain", {}) or {}
        for dom in sorted(set(da) | set(db)):
            ra_d, rb_d = da.get(dom, {}), db.get(dom, {})
            pa_r, pb_r = ra_d.get("pass_rate_of_graded"), rb_d.get("pass_rate_of_graded")
            domain_deltas[dom] = {
                "run_a": f"{ra_d.get('PASS', 0)}/{ra_d.get('graded', 0)} ({pa_r}%)",
                "run_b": f"{rb_d.get('PASS', 0)}/{rb_d.get('graded', 0)} ({pb_r}%)",
                "delta_pp": round(pb_r - pa_r, 1) if (pa_r is not None and pb_r is not None) else None,
            }

    return {
        "comparable": comparable,
        "label": "CONTROLLED_COMPARISON" if comparable else "NON_COMPARABLE_EXPLORATORY",
        "allowed_mode_differences": list(_ALLOWED_MODE_DIFFERENCES),
        "incompatibilities": incompat,
        "run_a": {
            "mode": pa.get("runner_mode"),
            "model_digest": pa.get("model_digest"),
            "source_fingerprint": pa.get("source_fingerprint"),
            "graded": sa.get("graded_objective_total"),
            "pass": sa.get("objective_counts", {}).get("PASS", 0),
            "pass_rate": sa.get("objective_pass_rate"),
            "avg_latency_ms": sa.get("avg_latency_ms"),
        },
        "run_b": {
            "mode": pb.get("runner_mode"),
            "model_digest": pb.get("model_digest"),
            "source_fingerprint": pb.get("source_fingerprint"),
            "graded": sb.get("graded_objective_total"),
            "pass": sb.get("objective_counts", {}).get("PASS", 0),
            "pass_rate": sb.get("objective_pass_rate"),
            "avg_latency_ms": sb.get("avg_latency_ms"),
        },
        "unequal_denominators": unequal_denom,
        "delta_pass_pp": (
            round(sb["objective_pass_rate"] - sa["objective_pass_rate"], 1)
            if (comparable and sa.get("objective_pass_rate") is not None and sb.get("objective_pass_rate") is not None)
            else None
        ),
        "delta_latency_ms": (
            round(sb["avg_latency_ms"] - sa["avg_latency_ms"], 1) if comparable else None
        ),
        "by_domain": domain_deltas if comparable else {},
    }


def run_evaluation(
    *,
    mode: str,
    split: str,
    out_path: Path,
    manifest_path: Path = DEFAULT_MANIFEST,
    checkpoint_path: Path | None = None,
    resume: bool = False,
    repeats: int = 1,
    max_cases: int | None = None,
    max_calls: int | None = None,
    redact: bool = False,
    seed: int = 42,
    num_predict: int = DEFAULT_NUM_PREDICT,
    temperature: float = DEFAULT_TEMPERATURE,
    caller: Callable[..., dict[str, Any]] | None = None,
    case_ids: set[str] | None = None,
    isolated_temp_dir: Path | None = None,
) -> dict[str, Any]:
    cases, info = load_split(split, manifest_path)
    if case_ids:
        cases = [c for c in cases if c.id in case_ids]
    if max_cases is not None:
        cases = cases[:max_cases]

    cfg = get_runtime_config()
    managed_tmp: tempfile.TemporaryDirectory[str] | None = None
    try:
        if caller is None:
            if mode == "stub":
                caller = _make_stub_caller()
            elif mode == "raw_ollama":
                caller = lambda c, repeat_index=0, seed=None: _call_raw_ollama(
                    cfg,
                    c,
                    num_predict=num_predict,
                    temperature=temperature,
                    seed=seed,
                )
            elif mode == "jvh_pipeline":
                if isolated_temp_dir is None:
                    managed_tmp = tempfile.TemporaryDirectory(prefix="jvh_eval_isolated_")
                    work_tmp = Path(managed_tmp.name)
                else:
                    work_tmp = isolated_temp_dir
                caller = _make_pipeline_caller(cfg, temp_dir=work_tmp)
            else:
                raise ValueError(f"Unsupported mode: {mode}")

        ckpt = checkpoint_path or out_path.with_suffix(".checkpoint.jsonl")
        completed: dict[tuple[str, int], dict[str, Any]] = {}
        if resume and ckpt.exists():
            for line in ckpt.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                obj = json.loads(line)
                completed[(obj["case_id"], int(obj["repeat_index"]))] = obj

        ckpt.parent.mkdir(parents=True, exist_ok=True)
        calls_made = 0
        results: list[dict[str, Any]] = []

        with ckpt.open("a", encoding="utf-8") as ckpt_fh:
            for rep in range(repeats):
                rep_seed = (seed + rep) if seed is not None else None
                for case in cases:
                    key = (case.id, rep)
                    if key in completed:
                        results.append(completed[key])
                        continue
                    if max_calls is not None and calls_made >= max_calls:
                        break
                    try:
                        out = caller(case, repeat_index=rep, seed=rep_seed)
                    except TypeError:
                        out = caller(case)
                    calls_made += int(out.get("inference_calls", 0) or 0)
                    grade = deterministic_grade(
                        case,
                        out.get("answer", ""),
                        retrieval_used=bool(out.get("retrieval_used")),
                        retrieved_pages=list(out.get("retrieved_pages", [])),
                        latency_ms=float(out.get("latency_ms", 0.0)),
                        error=out.get("error"),
                    )
                    legacy = legacy_keyword_grade(case, out.get("answer", ""), bool(out.get("retrieval_used")))
                    rec = CaseResult(
                        case_id=case.id,
                        category=case.category,
                        split=case.split,
                        language=case.language,
                        repeat_index=rep,
                        prompt=redact_text(case.prompt) if redact else case.prompt,
                        answer=redact_text(out.get("answer", "")) if redact else out.get("answer", ""),
                        outcome=grade.outcome,
                        objective_outcome=grade.objective_outcome,
                        subjective_outcome=grade.subjective_outcome,
                        legacy_outcome=legacy.outcome,
                        failure_tags=grade.failure_tags,
                        reasons=grade.reasons,
                        latency_ms=float(out.get("latency_ms", 0.0)),
                        retrieval_used=bool(out.get("retrieval_used")),
                        retrieved_pages=list(out.get("retrieved_pages", [])),
                        sources_count=int(out.get("sources_count", 0)),
                        prompt_tokens=int(out.get("prompt_tokens", 0)),
                        eval_tokens=int(out.get("eval_tokens", 0)),
                        tok_s=float(out.get("tok_s", 0.0)),
                        inference_calls=int(out.get("inference_calls", 0)),
                        route_mode=str(out.get("route_mode", "")),
                        done_reason=str(out.get("done_reason", "")),
                        truncated=bool(out.get("truncated")),
                        rss_mb_after=get_rss_mb(),
                        redacted=redact,
                        pair_id=case.pair_id,
                        pair_side=case.pair_side,
                        known_failure_tag=case.known_failure_tag,
                        grader_version=GRADER_VERSION,
                        human_outcome="UNGRADED" if case.requires_human_review else "N/A",
                        rag_applicable=bool(case.with_book),
                        seed_used=out.get("seed_used", rep_seed),
                    ).to_dict()
                    completed[key] = rec
                    results.append(rec)
                    ckpt_fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    ckpt_fh.flush()
                    print(
                        f"[r{rep} {case.id:18s}] obj={rec['objective_outcome']:8s} leg={rec['legacy_outcome']:4s} "
                        f"{rec['latency_ms']:7.1f}ms ret={int(rec['retrieval_used'])} {rec['failure_tags']}"
                    )

        prov = collect_provenance(
            runner_mode=mode,
            config=cfg,
            split=split,
            dataset_version=info["dataset_version"],
            dataset_manifest_sha256=info["manifest_sha256"],
            prompt_config=(
                "minimal_system_v1"
                if mode == "raw_ollama"
                else ("jvh_phase02_pipeline" if mode == "jvh_pipeline" else "stub")
            ),
            repeats=repeats,
            seed=seed,
            probe_ollama=(mode != "stub"),
            eval_version=EVAL_VERSION,
            rubric_version=RUBRIC_VERSION,
            grader_version=GRADER_VERSION,
            aggregation_method=AGGREGATION_METHOD,
            num_predict=num_predict,
            temperature=temperature,
        )
        summary = summarize_results(results)
        payload = {
            "provenance": prov.to_dict(),
            "dataset_info": info,
            "summary": summary,
            "results": results,
        }
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        md_path = out_path.with_suffix(".md")
        md_path.write_text(render_markdown_summary(payload), encoding="utf-8")
        review_path = out_path.with_name(out_path.stem + "_human_review_pack.json")
        review_path.write_text(
            json.dumps(build_human_review_pack(results), indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return payload
    finally:
        if managed_tmp is not None:
            managed_tmp.cleanup()


def main() -> int:
    parser = argparse.ArgumentParser(description="JVH Human AI Phase 03.1 Evaluation Runner")
    parser.add_argument("--mode", choices=["raw_ollama", "jvh_pipeline", "stub"], help="Runner mode")
    parser.add_argument(
        "--split",
        choices=["dev", "validation", "locked_heldout", "dev_and_val", "all"],
        default="dev",
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--max-cases", type=int, default=None)
    parser.add_argument("--max-calls", type=int, default=None)
    parser.add_argument("--case-ids", type=str, default=None, help="Comma-separated case IDs")
    parser.add_argument("--redact", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--num-predict", type=int, default=DEFAULT_NUM_PREDICT)
    parser.add_argument("--temperature", type=float, default=DEFAULT_TEMPERATURE)
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("RUN_A", "RUN_B"))
    parser.add_argument("--allow-non-comparable", action="store_true")
    args = parser.parse_args()

    if args.compare:
        comp = compare_reports(
            args.compare[0],
            args.compare[1],
            allow_non_comparable=args.allow_non_comparable,
        )
        print(json.dumps(comp, indent=2))
        return 0

    if not args.mode or not args.out:
        parser.error("--mode and --out are required unless using --compare")

    ids = {x.strip() for x in args.case_ids.split(",") if x.strip()} if args.case_ids else None
    try:
        payload = run_evaluation(
            mode=args.mode,
            split=args.split,
            out_path=args.out,
            manifest_path=args.manifest,
            resume=args.resume,
            repeats=args.repeats,
            max_cases=args.max_cases,
            max_calls=args.max_calls,
            redact=args.redact,
            seed=args.seed,
            num_predict=args.num_predict,
            temperature=args.temperature,
            case_ids=ids,
        )
    except DatasetIntegrityError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    print("\nSUMMARY:", json.dumps(payload["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
