# Independent Dataset & Training Readiness Audit

> Verified directly against `datasets/documentation/validation_summary.json` and `datasets/`.

| Audit Metric | Verified Value | Status |
|---|---:|---|
| Total records (`raw` / `anonymized`) | **82** (`78` verbatim real evals + `4` synthetic schema demos) | VERIFIED |
| Human-reviewed / approved (`datasets/reviewed/`) | **0** (`approved_empty.jsonl` is 0 bytes) | **NOT READY FOR TRAINING** |
| Unreviewed SFT candidates (`datasets/sft/`) | **20** (properly gated) | VERIFIED |
| Unreviewed preference pairs (`datasets/preference/`) | **20** (properly gated) | VERIFIED |
| Validation split (`datasets/validation/`) | **24** (group-isolated) | VERIFIED |
| Locked held-out test (`datasets/test/`) | `2` SHA-256 hash-only manifests | VERIFIED |
| Invalid JSONL / Missing 18-field schema | **0 / 0** | PASS |
| Missing `source` / `license` / `consent_status` | **0** | PASS |
| Exact / Near duplicates (Jaccard ≥ 0.85) | **0 / 0** | PASS |
| PII hits (email, IN phone, Aadhaar-like, API key) | **0** | PASS |
| Train ↔ Val / Locked Held-Out Test leakage | **0 / 0** | PASS |
| Commercial licensing cleared? | **NO** (`internal_eval_only_non_commercial_pending_review`) | PENDING |
| Language balance | `en: 67 (81.7%)`, `hinglish: 11 (13.4%)`, `hi: 4 (4.9%)` | **IMBALANCED** |

**Training Verdict:** **`NO-GO`**. Complete human review of at least **500–1,000** approved records (prioritizing native Hinglish, Hinglish grief safety, anti-sycophancy, and multi-entity RAG) and verify commercial licenses before launching QLoRA/DPO on an off-laptop GPU.
