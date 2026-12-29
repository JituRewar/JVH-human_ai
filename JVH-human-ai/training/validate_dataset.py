"""Validate processed SFT, validation, test, and preference JSONL files."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "datasets" / "processed"
SFT_APPROVED = ROOT / "datasets" / "sft" / "train.jsonl"

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def _load(p: Path) -> tuple[list[dict[str, Any]], int]:
    if not p.exists():
        return [], 0
    rows, bad = [], 0
    for ln in p.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        try:
            rows.append(json.loads(ln))
        except Exception:
            bad += 1
    return rows, bad


def main() -> None:
    tr, b_tr = _load(PROC / "sft_candidates.jsonl")
    va, b_va = _load(PROC / "validation_candidates.jsonl")
    te, b_te = _load(PROC / "test_candidates.jsonl")
    pr, b_pr = _load(PROC / "preference_candidates.jsonl")
    ap, b_ap = _load(SFT_APPROVED)

    tr_g = {r.get("group_id") for r in tr}
    va_g = {r.get("group_id") for r in va}
    te_g = {r.get("group_id") for r in te}
    leak_tv = len(tr_g & va_g)
    leak_tt = len(tr_g & te_g)
    leak_vt = len(va_g & te_g)

    bad_roles = 0
    pii = 0
    for r in tr + va + te:
        msgs = r.get("messages") or []
        if not msgs or msgs[0].get("role") != "user" or msgs[-1].get("role") != "assistant":
            bad_roles += 1
        for m in msgs:
            if _EMAIL_RE.search(m.get("content", "")):
                pii += 1

    rep = {
        "train_candidates": len(tr),
        "validation_candidates": len(va),
        "test_candidates": len(te),
        "preference_candidates": len(pr),
        "human_approved_train": len(ap),
        "invalid_jsonl_lines": b_tr + b_va + b_te + b_pr + b_ap,
        "bad_role_order": bad_roles,
        "email_pii_hits": pii,
        "leakage_train_val": leak_tv,
        "leakage_train_test": leak_tt,
        "leakage_val_test": leak_vt,
        "ready_for_lora": (len(ap) >= 500 and (b_tr + b_va + b_te + b_pr) == 0 and bad_roles == 0 and leak_tt == 0 and leak_tv == 0),
    }
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
