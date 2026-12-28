"""Lightweight zero-dependency validator for JVH Human AI JSONL datasets.

Checks:
1. Invalid JSONL syntax
2. Missing required fields (18-field schema)
3. Exact duplicate records
4. Near-duplicate examples (token Jaccard >= 0.85)
5. Personal information (email, phone, Aadhaar-like, API keys)
6. Training <-> Validation / Held-out Test leakage (exact normalized input + paraphrase_group)
7. Missing source / license / consent_status
8. Unreviewed examples present inside training-ready (sft/preference/reviewed) folders
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
DS_DIR = ROOT / "datasets"
HELDOUT_FILES = [
    ROOT / "evaluations" / "datasets" / "chat_heldout_test.jsonl",
    ROOT / "evaluations" / "datasets" / "rag_heldout_test.jsonl",
]

REQUIRED_FIELDS = [
    "id", "gap_id", "category", "language", "conversation_history", "user_input",
    "original_response", "preferred_response", "rejected_response", "expected_behavior",
    "failure_reason", "supporting_evidence", "source", "license", "consent_status",
    "reviewer_status", "quality_score", "split",
]

_PII_PATTERNS = {
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "phone_in": re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"),
    "aadhaar_like": re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)"),
    "api_key": re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,})\b"),
}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s\u0900-\u097f]", " ", (text or "").lower())).strip()


def _tokens(text: str) -> set[str]:
    return set(_norm(text).split())


def _load_jsonl(path: Path) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    invalid = 0
    for ln in path.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
            if isinstance(obj, dict):
                rows.append(obj)
            else:
                invalid += 1
        except Exception:
            invalid += 1
    return rows, invalid


def validate_all() -> dict[str, Any]:
    # Load locked held-out test inputs solely for leakage check (never exported!)
    heldout_norms: set[str] = set()
    heldout_groups: set[str] = set()
    for hf in HELDOUT_FILES:
        if hf.exists():
            hrows, _ = _load_jsonl(hf)
            for hr in hrows:
                heldout_norms.add(_norm(hr.get("input", "")))
                if hr.get("paraphrase_group"):
                    heldout_groups.add(str(hr["paraphrase_group"]))

    anon_path = DS_DIR / "anonymized" / "all_anonymized.jsonl"
    rows, invalid_json = _load_jsonl(anon_path)

    missing_fields_count = 0
    missing_source_count = 0
    pii_hits: list[dict[str, str]] = []
    seen_exact: set[str] = set()
    exact_dups = 0
    near_dups: list[tuple[str, str, float]] = []
    tok_list: list[tuple[str, set[str]]] = []

    train_norms: set[str] = set()
    train_groups: set[str] = set()
    val_norms: set[str] = set()
    val_groups: set[str] = set()
    heldout_leaks: list[str] = []

    cat_counts: collections.Counter[str] = collections.Counter()
    lang_counts: collections.Counter[str] = collections.Counter()
    split_counts: collections.Counter[str] = collections.Counter()

    for r in rows:
        rid = str(r.get("id", "?"))
        if any(f not in r for f in REQUIRED_FIELDS):
            missing_fields_count += 1
        if not (r.get("source") and r.get("license") and r.get("consent_status")):
            missing_source_count += 1

        ni = _norm(r.get("user_input", ""))
        if ni in seen_exact:
            exact_dups += 1
        else:
            seen_exact.add(ni)

        blob = f"{r.get('user_input','')} {r.get('original_response','')} {r.get('preferred_response','')}"
        for pname, pat in _PII_PATTERNS.items():
            if pat.search(blob):
                pii_hits.append({"id": rid, "type": pname})

        toks = _tokens(r.get("user_input", ""))
        if len(toks) >= 4:
            for prev_id, prev_toks in tok_list:
                inter = len(toks & prev_toks)
                union = len(toks | prev_toks)
                if union and (inter / union) >= 0.85:
                    near_dups.append((prev_id, rid, round(inter / union, 2)))
                    break
            tok_list.append((rid, toks))

        pg = str(r.get("paraphrase_group", ""))
        sp = str(r.get("split", ""))
        if sp == "train_candidate":
            train_norms.add(ni)
            if pg:
                train_groups.add(pg)
        elif sp == "validation":
            val_norms.add(ni)
            if pg:
                val_groups.add(pg)

        if ni in heldout_norms or (pg and pg in heldout_groups):
            heldout_leaks.append(rid)

        cat_counts[str(r.get("category", "unknown"))] += 1
        lang_counts[str(r.get("language", "unknown"))] += 1
        split_counts[sp] += 1

    # Check unreviewed records inside sft/ and preference/
    unreviewed_in_sft = 0
    unreviewed_in_pref = 0
    sft_rows, _ = _load_jsonl(DS_DIR / "sft" / "sft_candidates_unreviewed.jsonl")
    pref_rows, _ = _load_jsonl(DS_DIR / "preference" / "preference_candidates_unreviewed.jsonl")
    unreviewed_in_sft = sum(1 for r in sft_rows if r.get("reviewer_status") != "approved")
    unreviewed_in_pref = sum(1 for r in pref_rows if r.get("reviewer_status") != "approved")

    report = {
        "total_records": len(rows),
        "invalid_jsonl_lines": invalid_json,
        "missing_required_fields": missing_fields_count,
        "missing_source_or_license_or_consent": missing_source_count,
        "exact_duplicates": exact_dups,
        "near_duplicates_count": len(near_dups),
        "near_duplicates": near_dups[:10],
        "pii_hits_count": len(pii_hits),
        "pii_hits": pii_hits[:10],
        "train_val_input_leakage": len(train_norms & val_norms),
        "train_val_group_leakage": len(train_groups & val_groups),
        "heldout_test_leakage_count": len(heldout_leaks),
        "heldout_test_leakage_ids": heldout_leaks[:10],
        "unreviewed_in_sft_candidates": unreviewed_in_sft,
        "unreviewed_in_pref_candidates": unreviewed_in_pref,
        "by_category": dict(cat_counts.most_common()),
        "by_language": dict(lang_counts.most_common()),
        "by_split": dict(split_counts.most_common()),
        "training_ready": (
            invalid_json == 0
            and missing_fields_count == 0
            and len(heldout_leaks) == 0
            and len(pii_hits) == 0
            and unreviewed_in_sft == 0
            and unreviewed_in_pref == 0
        ),
    }
    out_path = DS_DIR / "documentation" / "validation_summary.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    validate_all()
