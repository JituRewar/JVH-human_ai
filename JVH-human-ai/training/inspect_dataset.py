"""Inspect processed dataset counts and print 10 real candidate examples."""

from __future__ import annotations

import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "datasets" / "processed"


def main() -> None:
    summ = PROC / "prep_summary.json"
    if summ.exists():
        print("=== PREP SUMMARY ===")
        print(summ.read_text(encoding="utf-8"))

    rows = [json.loads(ln) for ln in (PROC / "sft_candidates.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    print("=== SFT CANDIDATES BY SOURCE ===")
    print(dict(collections.Counter(r.get("source") for r in rows)))

    print("\n=== 10 ACTUAL PROCESSED EXAMPLES ===")
    for i, r in enumerate(rows[:10], 1):
        u = r["messages"][0]["content"].replace("\n", " ")[:120]
        a = r["messages"][-1]["content"].replace("\n", " ")[:150]
        print(f"{i:2d}. [{r['source']}] ({len(r['messages'])} msgs, ~{r['est_tokens']} tok)")
        print(f"    U: {u}")
        print(f"    A: {a}")


if __name__ == "__main__":
    main()
