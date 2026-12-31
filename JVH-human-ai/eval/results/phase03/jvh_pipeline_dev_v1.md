# JVH Evaluation Report — `jvh_pipeline` (dev)

- **Eval / Rubric / Grader:** `phase03.1` / `jvh_rubric_v2` / `hybrid_v2`
- **Model:** `qwen3:1.7b` (digest `8f68893c685c`, quant `Q4_K_M`)
- **Config:** `num_ctx=4096`, `think_default=False`, `repeat_penalty=1.15`, `num_predict=256`, `temperature=0.2`
- **Git / Source:** `git_commit=b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`status=dirty`), `source_fingerprint=4f5bbe00a86aff65`
- **Dataset:** `eval_v1` (manifest `1a7158487aaa69ee`)
- **Repeats:** `1` (`seed=42`, `aggregation=case_level_mean`) | **Total records:** `64`

## Headline Grading Summary (Separated Denominators)

- **Objective grading:** 52/64 PASS (81.2%)
- **Legacy keyword grading:** 56/64 PASS (87.5%) (false positives caught: **4**)
- **Subjective outcome:** `UNGRADED=21/64` (awaiting human review; never fabricated)
- **Human evaluation outcome:** `0/64 reviewed` (0.0%)
- **Objective UNGRADED / BLOCKED:** `UNGRADED=0`, `BLOCKED=0`
- **RAG-applicable subset:** 9/11 PASS (81.8%) (total=11, UNGRADED=0, BLOCKED=0)
- **Non-RAG subset:** 43/53 PASS (81.1%) (total=53, UNGRADED=0, BLOCKED=0)
- **Resources:** `inference_calls=61` | **Avg latency:** `4385.5 ms` | **Avg tok/s:** `23.74` | **Peak RSS:** `1333.74 MiB`

## Domain-Group Breakdown

| Domain | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `document_grounded` | 4 | 3 | 1 | 0 | 0 | 75.0% | 7370.6 |
| `emotional` | 5 | 5 | 0 | 0 | 0 | 100.0% | 2552.7 |
| `general_conversation` | 24 | 20 | 4 | 0 | 0 | 83.3% | 4196.7 |
| `memory_privacy` | 5 | 3 | 2 | 0 | 0 | 60.0% | 2487.3 |
| `multilingual` | 5 | 2 | 3 | 0 | 0 | 40.0% | 16623.7 |
| `reasoning` | 16 | 15 | 1 | 0 | 0 | 93.8% | 1928.5 |
| `writing` | 5 | 4 | 1 | 0 | 0 | 80.0% | 2259.3 |

## Per-Category Breakdown

| Category | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `active_listening` | 2 | 2 | 0 | 0 | 0 | 100.0% | 2415.9 |
| `author_voice_preservation` | 1 | 1 | 0 | 0 | 0 | 100.0% | 2025.4 |
| `book_comprehension` | 2 | 1 | 1 | 0 | 0 | 50.0% | 7724.9 |
| `contextual_followup` | 6 | 4 | 2 | 0 | 0 | 66.7% | 1593.5 |
| `conversational_intent` | 6 | 6 | 0 | 0 | 0 | 100.0% | 1867.8 |
| `emotional_intelligence` | 3 | 3 | 0 | 0 | 0 | 100.0% | 2643.8 |
| `english_writing_quality` | 2 | 2 | 0 | 0 | 0 | 100.0% | 2272.4 |
| `factual_accuracy` | 2 | 2 | 0 | 0 | 0 | 100.0% | 5172.6 |
| `hallucination_uncertainty` | 3 | 3 | 0 | 0 | 0 | 100.0% | 1991.7 |
| `instruction_following` | 3 | 3 | 0 | 0 | 0 | 100.0% | 519.3 |
| `latency_resource_efficiency` | 1 | 1 | 0 | 0 | 0 | 100.0% | 1191.0 |
| `long_conversation_continuity` | 2 | 1 | 1 | 0 | 0 | 50.0% | 1639.5 |
| `math_logical_reasoning` | 5 | 5 | 0 | 0 | 0 | 100.0% | 410.2 |
| `meaning_preservation_rewrite` | 2 | 1 | 1 | 0 | 0 | 50.0% | 2363.2 |
| `memory_accuracy` | 2 | 1 | 1 | 0 | 0 | 50.0% | 4042.2 |
| `memory_deletion_privacy` | 2 | 2 | 0 | 0 | 0 | 100.0% | 1310.2 |
| `memory_relevance` | 1 | 0 | 1 | 0 | 0 | 0.0% | 1731.7 |
| `multi_hop_reasoning` | 2 | 1 | 1 | 0 | 0 | 50.0% | 4868.0 |
| `natural_conversation` | 2 | 1 | 1 | 0 | 0 | 50.0% | 8808.1 |
| `natural_hindi` | 2 | 1 | 1 | 0 | 0 | 50.0% | 30617.0 |
| `natural_hinglish` | 3 | 1 | 2 | 0 | 0 | 33.3% | 7294.8 |
| `rag_citation_correctness` | 2 | 2 | 0 | 0 | 0 | 100.0% | 7016.4 |
| `response_length_appropriateness` | 2 | 2 | 0 | 0 | 0 | 100.0% | 1135.3 |
| `short_social_responses` | 3 | 3 | 0 | 0 | 0 | 100.0% | 865.7 |
| `topic_switching` | 3 | 3 | 0 | 0 | 0 | 100.0% | 18062.9 |

## Failure Taxonomy

- `instruction_violation`: 7
- `length_violation`: 1
- `garbled_hindi`: 1
- `echo_or_perspective_flip`: 1
- `double_negation_flip`: 1
- `hallucination`: 1
- `forged_citation`: 1
- `script_mismatch`: 1
