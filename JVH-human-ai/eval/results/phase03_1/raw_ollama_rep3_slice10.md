# JVH Evaluation Report — `raw_ollama` (dev)

- **Eval / Rubric / Grader:** `phase03.1` / `jvh_rubric_v2` / `hybrid_v2`
- **Model:** `qwen3:1.7b` (digest `8f68893c685c`, quant `Q4_K_M`)
- **Config:** `num_ctx=4096`, `think_default=False`, `repeat_penalty=1.15`, `num_predict=256`, `temperature=0.2`
- **Git / Source:** `git_commit=b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`status=dirty`), `source_fingerprint=2c2dae5cbc8f3646`
- **Dataset:** `eval_v1` (manifest `1a7158487aaa69ee`)
- **Repeats:** `3` (`seed=42`, `aggregation=case_level_mean`) | **Total records:** `27`

## Headline Grading Summary (Separated Denominators)

- **Objective grading:** 15/27 PASS (55.6%)
- **Legacy keyword grading:** 26/27 PASS (96.3%) (false positives caught: **11**)
- **Subjective outcome:** `UNGRADED=18/27` (awaiting human review; never fabricated)
- **Human evaluation outcome:** `0/27 reviewed` (0.0%)
- **Objective UNGRADED / BLOCKED:** `UNGRADED=0`, `BLOCKED=0`
- **RAG-applicable subset:** 6/9 PASS (66.7%) (total=9, UNGRADED=0, BLOCKED=0)
- **Non-RAG subset:** 9/18 PASS (50.0%) (total=18, UNGRADED=0, BLOCKED=0)
- **Resources:** `inference_calls=27` | **Avg latency:** `5488.4 ms` | **Avg tok/s:** `23.92` | **Peak RSS:** `52.59 MiB`

## Repetition Statistics

- **Mean objective pass rate:** `55.57%` (std `9.1 pp`, range `44.4%`–`66.7%`)
- **Mean latency:** `5488.4 ms` (std `270.7 ms`)
- **Flaky cases:** `['DEV-HNG-01', 'DEV-LST-02']`

## Domain-Group Breakdown

| Domain | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `document_grounded` | 6 | 3 | 3 | 0 | 0 | 50.0% | 6605.6 |
| `emotional` | 6 | 1 | 5 | 0 | 0 | 16.7% | 7487.4 |
| `general_conversation` | 3 | 3 | 0 | 0 | 0 | 100.0% | 550.7 |
| `multilingual` | 6 | 5 | 1 | 0 | 0 | 83.3% | 8699.5 |
| `reasoning` | 3 | 3 | 0 | 0 | 0 | 100.0% | 2620.3 |
| `writing` | 3 | 0 | 3 | 0 | 0 | 0.0% | 639.6 |

## Per-Category Breakdown

| Category | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `active_listening` | 3 | 1 | 2 | 0 | 0 | 33.3% | 3576.6 |
| `book_comprehension` | 3 | 0 | 3 | 0 | 0 | 0.0% | 10718.0 |
| `emotional_intelligence` | 3 | 0 | 3 | 0 | 0 | 0.0% | 11398.2 |
| `math_logical_reasoning` | 3 | 3 | 0 | 0 | 0 | 100.0% | 2620.3 |
| `meaning_preservation_rewrite` | 3 | 0 | 3 | 0 | 0 | 0.0% | 639.6 |
| `natural_hindi` | 3 | 3 | 0 | 0 | 0 | 100.0% | 11857.3 |
| `natural_hinglish` | 3 | 2 | 1 | 0 | 0 | 66.7% | 5541.7 |
| `rag_citation_correctness` | 3 | 3 | 0 | 0 | 0 | 100.0% | 2493.2 |
| `short_social_responses` | 3 | 3 | 0 | 0 | 0 | 100.0% | 550.7 |

## Failure Taxonomy

- `unsolicited_advice`: 5
- `double_negation_flip`: 3
- `hallucination`: 3
- `script_mismatch`: 1
- `length_violation`: 1
