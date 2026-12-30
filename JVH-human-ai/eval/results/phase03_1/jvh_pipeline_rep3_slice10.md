# JVH Evaluation Report — `jvh_pipeline` (dev)

- **Eval / Rubric / Grader:** `phase03.1` / `jvh_rubric_v2` / `hybrid_v2`
- **Model:** `qwen3:1.7b` (digest `8f68893c685c`, quant `Q4_K_M`)
- **Config:** `num_ctx=4096`, `think_default=False`, `repeat_penalty=1.15`, `num_predict=256`, `temperature=0.2`
- **Git / Source:** `git_commit=b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`status=dirty`), `source_fingerprint=2c2dae5cbc8f3646`
- **Dataset:** `eval_v1` (manifest `1a7158487aaa69ee`)
- **Repeats:** `3` (`seed=42`, `aggregation=case_level_mean`) | **Total records:** `27`

## Headline Grading Summary (Separated Denominators)

- **Objective grading:** 19/27 PASS (70.4%)
- **Legacy keyword grading:** 24/27 PASS (88.9%) (false positives caught: **5**)
- **Subjective outcome:** `UNGRADED=18/27` (awaiting human review; never fabricated)
- **Human evaluation outcome:** `0/27 reviewed` (0.0%)
- **Objective UNGRADED / BLOCKED:** `UNGRADED=0`, `BLOCKED=0`
- **RAG-applicable subset:** 6/9 PASS (66.7%) (total=9, UNGRADED=0, BLOCKED=0)
- **Non-RAG subset:** 13/18 PASS (72.2%) (total=18, UNGRADED=0, BLOCKED=0)
- **Resources:** `inference_calls=27` | **Avg latency:** `4373.2 ms` | **Avg tok/s:** `22.72` | **Peak RSS:** `1336.36 MiB`

## Repetition Statistics

- **Mean objective pass rate:** `70.4%` (std `5.23 pp`, range `66.7%`–`77.8%`)
- **Mean latency:** `4373.2 ms` (std `296.8 ms`)
- **Flaky cases:** `['DEV-HI-02']`

## Domain-Group Breakdown

| Domain | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `document_grounded` | 6 | 3 | 3 | 0 | 0 | 50.0% | 4174.2 |
| `emotional` | 6 | 6 | 0 | 0 | 0 | 100.0% | 2121.3 |
| `general_conversation` | 3 | 3 | 0 | 0 | 0 | 100.0% | 593.2 |
| `multilingual` | 6 | 4 | 2 | 0 | 0 | 66.7% | 11905.8 |
| `reasoning` | 3 | 3 | 0 | 0 | 0 | 100.0% | 0.2 |
| `writing` | 3 | 0 | 3 | 0 | 0 | 0.0% | 2363.2 |

## Per-Category Breakdown

| Category | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `active_listening` | 3 | 3 | 0 | 0 | 0 | 100.0% | 1533.4 |
| `book_comprehension` | 3 | 0 | 3 | 0 | 0 | 0.0% | 7609.3 |
| `emotional_intelligence` | 3 | 3 | 0 | 0 | 0 | 100.0% | 2709.2 |
| `math_logical_reasoning` | 3 | 3 | 0 | 0 | 0 | 100.0% | 0.2 |
| `meaning_preservation_rewrite` | 3 | 0 | 3 | 0 | 0 | 0.0% | 2363.2 |
| `natural_hindi` | 3 | 1 | 2 | 0 | 0 | 33.3% | 16828.1 |
| `natural_hinglish` | 3 | 3 | 0 | 0 | 0 | 100.0% | 6983.4 |
| `rag_citation_correctness` | 3 | 3 | 0 | 0 | 0 | 100.0% | 739.1 |
| `short_social_responses` | 3 | 3 | 0 | 0 | 0 | 100.0% | 593.2 |

## Failure Taxonomy

- `double_negation_flip`: 3
- `hallucination`: 3
- `forced_book_ref`: 2
- `forged_citation`: 2
- `instruction_violation`: 1
