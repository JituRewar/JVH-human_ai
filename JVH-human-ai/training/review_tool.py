"""Simple resumable terminal-based human review tool for JVH Human AI SFT candidates.

Keys:
  A — Approve for training (writes to datasets/sft/train.jsonl)
  R — Reject (writes decision to datasets/reviewed/decisions.jsonl)
  E — Edit final assistant response, then approve
  S — Skip for now
  Q — Quit and save progress
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAND_FILE = ROOT / "datasets" / "processed" / "sft_candidates.jsonl"
DEC_FILE = ROOT / "datasets" / "reviewed" / "decisions.jsonl"
OUT_TRAIN = ROOT / "datasets" / "sft" / "train.jsonl"


def main() -> None:
    if not CAND_FILE.exists():
        print(f"Missing {CAND_FILE}. Run training/prepare_dataset.py first.")
        return

    DEC_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_TRAIN.parent.mkdir(parents=True, exist_ok=True)

    reviewed_ids: set[str] = set()
    if DEC_FILE.exists():
        for ln in DEC_FILE.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                reviewed_ids.add(json.loads(ln)["id"])

    rows = [json.loads(ln) for ln in CAND_FILE.read_text(encoding="utf-8").splitlines() if ln.strip()]
    print(f"Loaded {len(rows)} candidates ({len(reviewed_ids)} already reviewed).")
    print("Keys: [A] Approve  [R] Reject  [E] Edit+Approve  [S] Skip  [Q] Quit\n")

    with DEC_FILE.open("a", encoding="utf-8") as df, OUT_TRAIN.open("a", encoding="utf-8") as tf:
        for r in rows:
            rid = r["id"]
            if rid in reviewed_ids:
                continue
            print("=" * 72)
            print(f"ID: {rid} | Source: {r.get('source')} | Synthetic: {r.get('is_synthetic')} | License: {r.get('license')}")
            for m in r["messages"]:
                print(f"  {m['role'].upper()}: {m['content'][:400]}")
            choice = input("\nDecision [A/R/E/S/Q]: ").strip().lower()
            if choice == "q":
                print("Saved progress. Exiting.")
                break
            if choice == "s" or not choice:
                continue
            if choice == "r":
                reason = input("Optional reject reason: ").strip()
                df.write(json.dumps({"id": rid, "decision": "rejected", "reason": reason}) + "\n")
                df.flush()
            elif choice == "a":
                rec = dict(r)
                rec["human_approved"] = True
                rec["reviewer_status"] = "approved"
                tf.write(json.dumps(rec, ensure_ascii=False) + "\n")
                tf.flush()
                df.write(json.dumps({"id": rid, "decision": "approved"}) + "\n")
                df.flush()
            elif choice == "e":
                edited = input("Enter improved assistant reply: ").strip()
                if not edited:
                    print("Empty edit — skipped.")
                    continue
                rec = dict(r)
                rec["messages"] = list(r["messages"][:-1]) + [{"role": "assistant", "content": edited}]
                rec["human_approved"] = True
                rec["reviewer_status"] = "approved_edited"
                tf.write(json.dumps(rec, ensure_ascii=False) + "\n")
                tf.flush()
                df.write(json.dumps({"id": rid, "decision": "approved_edited"}) + "\n")
                df.flush()


if __name__ == "__main__":
    main()
