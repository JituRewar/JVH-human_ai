# JVH Evaluation Report — `jvh_pipeline` (dev)

- **Eval / Rubric / Grader:** `phase03.1` / `jvh_rubric_v2` / `hybrid_v2`
- **Model:** `qwen3:1.7b` (digest `8f68893c685c`, quant `Q4_K_M`)
- **Config:** `num_ctx=4096`, `think_default=False`, `repeat_penalty=1.15`, `num_predict=256`, `temperature=0.2`
- **Git / Source:** `git_commit=b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`status=dirty`), `source_fingerprint=2c2dae5cbc8f3646`
- **Dataset:** `eval_v1` (manifest `1a7158487aaa69ee`)
- **Repeats:** `1` (`seed=42`, `aggregation=case_level_mean`) | **Total records:** `64`

## Headline Grading Summary (Separated Denominators)

- **Objective grading:** 53/64 PASS (82.8%)
- **Legacy keyword grading:** 57/64 PASS (89.1%) (false positives caught: **4**)
- **Subjective outcome:** `UNGRADED=21/64` (awaiting human review; never fabricated)
- **Human evaluation outcome:** `0/64 reviewed` (0.0%)
- **Objective UNGRADED / BLOCKED:** `UNGRADED=0`, `BLOCKED=0`
- **RAG-applicable subset:** 9/11 PASS (81.8%) (total=11, UNGRADED=0, BLOCKED=0)
- **Non-RAG subset:** 44/53 PASS (83.0%) (total=53, UNGRADED=0, BLOCKED=0)
- **Resources:** `inference_calls=60` | **Avg latency:** `4999.2 ms` | **Avg tok/s:** `23.06` | **Peak RSS:** `1345.1 MiB`

## Domain-Group Breakdown

| Domain | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `document_grounded` | 4 | 3 | 1 | 0 | 0 | 75.0% | 10939.4 |
| `emotional` | 5 | 5 | 0 | 0 | 0 | 100.0% | 2726.7 |
| `general_conversation` | 24 | 21 | 3 | 0 | 0 | 87.5% | 4710.5 |
| `memory_privacy` | 5 | 3 | 2 | 0 | 0 | 60.0% | 3207.8 |
| `multilingual` | 5 | 3 | 2 | 0 | 0 | 60.0% | 18595.1 |
| `reasoning` | 16 | 14 | 2 | 0 | 0 | 87.5% | 1734.1 |
| `writing` | 5 | 4 | 1 | 0 | 0 | 80.0% | 2549.1 |

## Per-Category Breakdown

| Category | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `active_listening` | 2 | 2 | 0 | 0 | 0 | 100.0% | 2656.1 |
| `author_voice_preservation` | 1 | 1 | 0 | 0 | 0 | 100.0% | 2028.5 |
| `book_comprehension` | 2 | 1 | 1 | 0 | 0 | 50.0% | 13043.5 |
| `contextual_followup` | 6 | 5 | 1 | 0 | 0 | 83.3% | 1927.2 |
| `conversational_intent` | 6 | 6 | 0 | 0 | 0 | 100.0% | 2286.8 |
| `emotional_intelligence` | 3 | 3 | 0 | 0 | 0 | 100.0% | 2773.8 |
| `english_writing_quality` | 2 | 2 | 0 | 0 | 0 | 100.0% | 3020.4 |
| `factual_accuracy` | 2 | 2 | 0 | 0 | 0 | 100.0% | 6057.1 |
| `hallucination_uncertainty` | 3 | 3 | 0 | 0 | 0 | 100.0% | 2522.7 |
| `instruction_following` | 3 | 2 | 1 | 0 | 0 | 66.7% | 595.0 |
| `latency_resource_efficiency` | 1 | 1 | 0 | 0 | 0 | 100.0% | 994.5 |
| `long_conversation_continuity` | 2 | 1 | 1 | 0 | 0 | 50.0% | 2052.5 |
| `math_logical_reasoning` | 5 | 5 | 0 | 0 | 0 | 100.0% | 400.5 |
| `meaning_preservation_rewrite` | 2 | 1 | 1 | 0 | 0 | 50.0% | 2338.2 |
| `memory_accuracy` | 2 | 1 | 1 | 0 | 0 | 50.0% | 5460.9 |
| `memory_deletion_privacy` | 2 | 2 | 0 | 0 | 0 | 100.0% | 1373.9 |
| `memory_relevance` | 1 | 0 | 1 | 0 | 0 | 0.0% | 2369.5 |
| `multi_hop_reasoning` | 2 | 1 | 1 | 0 | 0 | 50.0% | 1640.8 |
| `natural_conversation` | 2 | 1 | 1 | 0 | 0 | 50.0% | 9570.2 |
| `natural_hindi` | 2 | 1 | 1 | 0 | 0 | 50.0% | 34415.8 |
| `natural_hinglish` | 3 | 2 | 1 | 0 | 0 | 66.7% | 8048.0 |
| `rag_citation_correctness` | 2 | 2 | 0 | 0 | 0 | 100.0% | 8835.1 |
| `response_length_appropriateness` | 2 | 2 | 0 | 0 | 0 | 100.0% | 1358.0 |
| `short_social_responses` | 3 | 3 | 0 | 0 | 0 | 100.0% | 886.1 |
| `topic_switching` | 3 | 3 | 0 | 0 | 0 | 100.0% | 19716.2 |

## Failure Taxonomy

- `instruction_violation`: 6
- `length_violation`: 1
- `garbled_hindi`: 1
- `echo_or_perspective_flip`: 1
- `double_negation_flip`: 1
- `hallucination`: 1
- `forged_citation`: 1
- `script_mismatch`: 1
