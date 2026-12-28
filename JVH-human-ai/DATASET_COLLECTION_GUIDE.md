# JVH Human AI — Dataset Collection Guide

> **Status:** Pipeline Ready — **Model Training NOT Started** (`reviewed/` has 0 approved records until human review is completed).  
> **Human Annotation Guide (Hinglish):** [HUMAN_ANNOTATION_GUIDE_HINGLISH.md](datasets/documentation/HUMAN_ANNOTATION_GUIDE_HINGLISH.md)  
> **Quality Report:** [DATASET_QUALITY_REPORT.md](DATASET_QUALITY_REPORT.md)

---

## 1. Directory Structure

```text
datasets/
  raw/            # Verbatim extracted evaluation records (never edited)
  anonymized/     # PII-scrubbed records (emails, phone, Aadhaar, API keys masked)
  reviewed/       # Human-approved records ONLY (empty until human review)
  rejected/       # Rejected / low-quality / unsafe / unlicensed records
  sft/            # Unreviewed SFT candidates (pending human approval)
  preference/     # Unreviewed DPO/preference A/B pairs (pending human approval)
  validation/     # Group-isolated validation split (24 records)
  test/           # Locked held-out test manifest (hashes only — zero prompt leakage!)
  documentation/  # Builder, validator, annotation guide, validation_summary.json
```

---

## 2. Standard 18-Field Record Schema

Every record in `datasets/` conforms to the following fields (plus optional `paraphrase_group` and `is_synthetic_correction` metadata):

| Field | Purpose |
|---|---|
| `id` | Unique permanent ID (`JVH-DS-0001`, `JVH-SYN-0001`, ...) |
| `gap_id` | Linked gap ID (`GAP-CHAT-XXX` or `GAP-RAG-XXX`) |
| `category` | One of the 10 core categories below |
| `language` | Canonical lowercase: `en`, `hi`, `hinglish` |
| `conversation_history` | Prior turns (`[{role, content}]`) |
| `user_input` | Exact user prompt |
| `original_response` | **Verbatim** actual model output (never invented!) |
| `preferred_response` | Human-approved (or draft pending review) better answer |
| `rejected_response` | Lower-quality answer for DPO/preference pairs |
| `expected_behavior` | Objective/behavioral criteria for a good reply |
| `failure_reason` | Why `original_response` failed or needs improvement |
| `supporting_evidence` | Retrieved excerpts / page citations (for RAG/book tasks) |
| `source` | Exact file+test_id origin (e.g., `evaluations/results/phase05_ab_results.jsonl#E-17`) |
| `license` | Explicit license tag (no unlicensed text allowed in training!) |
| `consent_status` | Explicit consent status (no private user chats without consent!) |
| `reviewer_status` | `pending_human_review`, `approved`, `needs_edit`, `rejected` |
| `quality_score` | `1–5` assigned by human reviewer (`null` until reviewed) |
| `split` | `train_candidate`, `validation`, or locked `test` (grouped by `paraphrase_group`) |

---

## 3. Consent, Privacy & Licensing Rules (Non-Negotiable)

1. **No private chats without explicit opt-in consent:** Never scrape WhatsApp, college groups, DMs, or personal emails.
2. **No unlicensed copyrighted books in training data:** Classic public-domain works (*War and Peace*, *The Brothers Karamazov*) may be used for internal RAG testing/evaluation, while modern copyrighted books/articles must NEVER enter `datasets/sft/` or `datasets/preference/`.
3. **Always anonymize before review:** Run `build_dataset_pipeline.py` (or scrub manually) to replace emails, Indian phone numbers, Aadhaar-like numbers, and API keys before human review.
4. **Never leak held-out test sets:** `evaluations/datasets/{chat,rag}_heldout_test.jsonl` are tracked only by SHA-256 hash inside `datasets/test/locked_heldout_manifest.json` and checked by `validate_dataset.py`.
5. **No synthetic-as-human laundering:** Any AI-drafted `preferred_response` stays flagged `is_synthetic_correction: true` and `reviewer_status: "pending_human_review"` until a human approves or rewrites it.

---

## 4. Roadmap for the First 1,000 Human-Reviewed Examples

Target split: **800 Train / 120 Validation / 80 Internal Eval** *(plus the existing locked 100-scenario held-out benchmark kept strictly separate)*.

| # | Category | Target Reviewed | Priority | Best Collection Source | Primary Format |
|---:|---|---:|---|---|---|
| 1 | `natural_hinglish` | **160** | P0 | Student-written daily chats + Phase 07 failures rewritten by native speakers | SFT + DPO |
| 2 | `emotional_intelligence` | **140** | P0 | Curated grief/mixed-emotion/disappointment scenarios (consented roleplay) | DPO + SFT |
| 3 | `hallucination_prevention` | **130** | P0 | False premises, unknown facts, sycophancy, double negation | DPO + SFT |
| 4 | `rag_grounding` | **120** | P0 | Synthetic multi-entity PDFs + claim-level verified citations | SFT + DPO |
| 5 | `active_listening` | **90** | P1 | "Just listen", silence, closure, venting without advice | DPO |
| 6 | `human_conversation` | **90** | P1 | Short natural replies, no robotic templates, varied pacing | SFT + DPO |
| 7 | `book_discussions` | **80** | P1 | Public-domain novels (*War and Peace*, *Brothers Karamazov*) w/ verified `[Page X]` | SFT |
| 8 | `memory_corrections` | **70** | P1 | Multi-turn preference updates, forgetting, ambiguous pronouns | SFT |
| 9 | `creative_writing` | **60** | P1 | Guided Writing Coach turns (real vs fiction, 1 question, voice preservation) | SFT + DPO |
| 10 | `human_preference` | **60** | P1 | Blinded A/B comparisons from real app usage (consented) | DPO |
| | **TOTAL** | **1,000** | | | |

### Realistic Student Collection Schedule (~10–15 reviewed examples/day)
- **Weeks 1–2 (150 examples):** Review the existing **82** extracted records first + add 68 new Hinglish & emotional A/B pairs.
- **Weeks 3–5 (300 examples):** Focus on `hallucination_prevention`, `rag_grounding` (cross-entity pairs!), and `active_listening`.
- **Weeks 6–8 (300 examples):** Collect `book_discussions` (verified public-domain passages), `memory_corrections`, and `creative_writing`.
- **Weeks 9–10 (250 examples):** Complete `human_conversation` + blinded `human_preference` A/B judgments, run `validate_dataset.py`, lock v1.0 dataset snapshot!

---

## 5. Repeatable Commands

```bash
# 1. Extract & anonymize real evaluation records into datasets/
.venv/bin/python3 datasets/documentation/build_dataset_pipeline.py

# 2. Validate schema, duplicates, PII, leakage, and review gating
.venv/bin/python3 datasets/documentation/validate_dataset.py
```
