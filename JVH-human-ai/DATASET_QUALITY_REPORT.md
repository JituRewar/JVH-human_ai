# JVH Human AI — Dataset Quality Report

> **Generated from:** [validation_summary.json](datasets/documentation/validation_summary.json)  
> **Validator:** [validate_dataset.py](datasets/documentation/validate_dataset.py)  
> **Builder:** [build_dataset_pipeline.py](datasets/documentation/build_dataset_pipeline.py)  
> **Training Ready:** **`false`** *(intentionally blocked until human reviewers approve records — 0 records in `datasets/reviewed/` yet!)*

---

## 1. Automated Validation Summary

| Check | Measured Result | Status |
|---|---:|---|
| Total extracted records | **82** (`78` verbatim real evals + `4` synthetic schema demos) | INFO |
| Invalid JSONL lines | **0** | PASS |
| Missing required fields (18-field schema) | **0** | PASS |
| Missing `source` / `license` / `consent_status` | **0** | PASS |
| Exact duplicate `user_input` | **0** | PASS |
| Near-duplicate `user_input` (Jaccard ≥ 0.85) | **0** | PASS |
| PII hits (email, IN phone, Aadhaar-like, API key) | **0** | PASS |
| Train ↔ Validation input leakage | **0** | PASS |
| Train ↔ Validation `paraphrase_group` leakage | **0** | PASS |
| Locked Held-Out Test leakage (`chat` + `rag`) | **0** | PASS |
| Unreviewed records in `sft_candidates_unreviewed.jsonl` | **20** *(correctly flagged — NOT promoted!)* | GATED |
| Unreviewed records in `preference_candidates_unreviewed.jsonl` | **20** *(correctly flagged — NOT promoted!)* | GATED |
| Human-approved records in `datasets/reviewed/` | **0** | PENDING |

---

## 2. Distribution by Category (All 10 Required Categories Covered)

| Category | Count | Share |
|---|---:|---:|
| `emotional_intelligence` | 22 | 26.8% |
| `hallucination_prevention` | 14 | 17.1% |
| `rag_grounding` | 12 | 14.6% |
| `natural_hinglish` | 7 | 8.5% |
| `human_conversation` | 6 | 7.3% |
| `creative_writing` | 6 | 7.3% |
| `memory_corrections` | 5 | 6.1% |
| `active_listening` | 4 | 4.9% |
| `human_preference` | 3 | 3.7% |
| `book_discussions` | 3 | 3.7% |
| **Total** | **82** | **100.0%** |

---

## 3. Distribution by Language & Split

| Language | Count | Share |
|---|---:|---:|
| `en` | 67 | 81.7% |
| `hinglish` | 11 | 13.4% |
| `hi` | 4 | 4.9% |

| Split | Count | Share |
|---|---:|---:|
| `train_candidate` | 58 | 70.7% |
| `validation` | 24 | 29.3% |
| `test` (locked manifest only) | 2 files (`chat_heldout_test.jsonl`, `rag_heldout_test.jsonl`) | Hash-locked |

---

## 4. Honest Gaps & Next Actions Before Any Training

1. **Zero human reviews completed:** Every record is currently `reviewer_status: "pending_human_review"`. Do NOT start SFT/DPO training until real humans review and promote approved examples into `datasets/reviewed/`.
2. **Language imbalance (`81.7%` EN vs `13.4%` Hinglish vs `4.9%` HI):** Prioritize native Hindi & Roman Hinglish examples first (target 160 `natural_hinglish` in the first 1,000 reviewed records).
3. **Under-represented categories:** `book_discussions` (3), `human_preference` (3), `active_listening` (4), and `memory_corrections` (5) need targeted collection.
4. **License upgrades needed for commercial use:** Current extracted records are tagged `internal_eval_only_non_commercial_pending_review`. Replace or confirm explicit commercial rights before training any commercial model.
5. **Regex PII screening is baseline only:** Manual human review is still required to catch contextual private info (e.g., unique names, hostel room numbers, personal stories).
