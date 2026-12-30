# JVH Evaluation Report — `jvh_pipeline` (dev)

- **Eval / Rubric / Grader:** `phase03.1` / `jvh_rubric_v2` / `hybrid_v2`
- **Model:** `qwen3:1.7b` (digest `8f68893c685c`, quant `Q4_K_M`)
- **Config:** `num_ctx=4096`, `think_default=False`, `repeat_penalty=1.15`, `num_predict=256`, `temperature=0.2`
- **Git / Source:** `git_commit=b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`status=dirty`), `source_fingerprint=e464a7a3ecb1efdc`
- **Dataset:** `eval_v1` (manifest `1a7158487aaa69ee`)
- **Repeats:** `3` (`seed=42`, `aggregation=case_level_mean`) | **Total records:** `24`

## Headline Grading Summary (Separated Denominators)

- **Objective grading:** 5/24 PASS (20.8%)
- **Legacy keyword grading:** 18/24 PASS (75.0%) (false positives caught: **13**)
- **Subjective outcome:** `UNGRADED=15/24` (awaiting human review; never fabricated)
- **Human evaluation outcome:** `0/24 reviewed` (0.0%)
- **Objective UNGRADED / BLOCKED:** `UNGRADED=0`, `BLOCKED=0`
- **RAG-applicable subset:** 0/6 PASS (0.0%) (total=6, UNGRADED=0, BLOCKED=0)
- **Non-RAG subset:** 5/18 PASS (27.8%) (total=18, UNGRADED=0, BLOCKED=0)
- **Resources:** `inference_calls=29` | **Avg latency:** `6828.5 ms` | **Avg tok/s:** `21.69` | **Peak RSS:** `1339.0 MiB`

## Repetition Statistics

- **Mean objective pass rate:** `20.83%` (std `5.89 pp`, range `12.5%`–`25.0%`)
- **Mean latency:** `6828.5 ms` (std `1375.1 ms`)
- **Flaky cases:** `['DEV-HNG-01']`

## Domain-Group Breakdown

| Domain | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `document_grounded` | 3 | 0 | 3 | 0 | 0 | 0.0% | 1965.6 |
| `emotional` | 3 | 3 | 0 | 0 | 0 | 100.0% | 1667.2 |
| `general_conversation` | 3 | 0 | 3 | 0 | 0 | 0.0% | 1717.1 |
| `memory_privacy` | 3 | 0 | 3 | 0 | 0 | 0.0% | 2152.7 |
| `multilingual` | 9 | 2 | 7 | 0 | 0 | 22.2% | 14935.7 |
| `writing` | 3 | 0 | 3 | 0 | 0 | 0.0% | 2318.1 |

## Per-Category Breakdown

| Category | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `book_comprehension` | 3 | 0 | 3 | 0 | 0 | 0.0% | 1965.6 |
| `contextual_followup` | 3 | 0 | 3 | 0 | 0 | 0.0% | 1717.1 |
| `emotional_intelligence` | 3 | 3 | 0 | 0 | 0 | 100.0% | 1667.2 |
| `meaning_preservation_rewrite` | 3 | 0 | 3 | 0 | 0 | 0.0% | 2318.1 |
| `memory_relevance` | 3 | 0 | 3 | 0 | 0 | 0.0% | 2152.7 |
| `natural_hindi` | 3 | 0 | 3 | 0 | 0 | 0.0% | 27422.1 |
| `natural_hinglish` | 6 | 2 | 4 | 0 | 0 | 33.3% | 8692.6 |

## Failure Taxonomy

- `instruction_violation`: 6
- `garbled_hindi`: 3
- `echo_or_perspective_flip`: 3
- `double_negation_flip`: 3
- `hallucination`: 3
- `incoherent_hinglish`: 1
