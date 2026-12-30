# JVH Evaluation Report — `jvh_pipeline` (dev)

- **Eval / Rubric / Grader:** `phase03.1` / `jvh_rubric_v2` / `hybrid_v2`
- **Model:** `qwen3:1.7b` (digest `8f68893c685c`, quant `Q4_K_M`)
- **Config:** `num_ctx=4096`, `think_default=False`, `repeat_penalty=1.15`, `num_predict=256`, `temperature=0.2`
- **Git / Source:** `git_commit=b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`status=dirty`), `source_fingerprint=a8cca2ef4ebaa3fa`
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
- **Resources:** `inference_calls=60` | **Avg latency:** `3758.4 ms` | **Avg tok/s:** `26.04` | **Peak RSS:** `1347.65 MiB`

## Domain-Group Breakdown

| Domain | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `document_grounded` | 4 | 3 | 1 | 0 | 0 | 75.0% | 7710.7 |
| `emotional` | 5 | 5 | 0 | 0 | 0 | 100.0% | 2423.7 |
| `general_conversation` | 24 | 21 | 3 | 0 | 0 | 87.5% | 3474.8 |
| `memory_privacy` | 5 | 3 | 2 | 0 | 0 | 60.0% | 2167.6 |
| `multilingual` | 5 | 3 | 2 | 0 | 0 | 60.0% | 12862.7 |
| `reasoning` | 16 | 14 | 2 | 0 | 0 | 87.5% | 1718.4 |
| `writing` | 5 | 4 | 1 | 0 | 0 | 80.0% | 2307.2 |

## Per-Category Breakdown

| Category | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `active_listening` | 2 | 2 | 0 | 0 | 0 | 100.0% | 2298.3 |
| `author_voice_preservation` | 1 | 1 | 0 | 0 | 0 | 100.0% | 1674.1 |
| `book_comprehension` | 2 | 1 | 1 | 0 | 0 | 50.0% | 8178.2 |
| `contextual_followup` | 6 | 4 | 2 | 0 | 0 | 66.7% | 1393.5 |
| `conversational_intent` | 6 | 6 | 0 | 0 | 0 | 100.0% | 2015.8 |
| `emotional_intelligence` | 3 | 3 | 0 | 0 | 0 | 100.0% | 2507.2 |
| `english_writing_quality` | 2 | 2 | 0 | 0 | 0 | 100.0% | 2971.3 |
| `factual_accuracy` | 2 | 2 | 0 | 0 | 0 | 100.0% | 4603.4 |
| `hallucination_uncertainty` | 3 | 3 | 0 | 0 | 0 | 100.0% | 2013.6 |
| `instruction_following` | 3 | 2 | 1 | 0 | 0 | 66.7% | 470.8 |
| `latency_resource_efficiency` | 1 | 1 | 0 | 0 | 0 | 100.0% | 799.9 |
| `long_conversation_continuity` | 2 | 1 | 1 | 0 | 0 | 50.0% | 1634.7 |
| `math_logical_reasoning` | 5 | 5 | 0 | 0 | 0 | 100.0% | 346.2 |
| `meaning_preservation_rewrite` | 2 | 1 | 1 | 0 | 0 | 50.0% | 1959.5 |
| `memory_accuracy` | 2 | 1 | 1 | 0 | 0 | 50.0% | 3434.6 |
| `memory_deletion_privacy` | 2 | 2 | 0 | 0 | 0 | 100.0% | 1146.7 |
| `memory_relevance` | 1 | 0 | 1 | 0 | 0 | 0.0% | 1675.5 |
| `multi_hop_reasoning` | 2 | 1 | 1 | 0 | 0 | 50.0% | 4151.9 |
| `natural_conversation` | 2 | 2 | 0 | 0 | 0 | 100.0% | 5216.8 |
| `natural_hindi` | 2 | 1 | 1 | 0 | 0 | 50.0% | 20649.8 |
| `natural_hinglish` | 3 | 2 | 1 | 0 | 0 | 66.7% | 7671.4 |
| `rag_citation_correctness` | 2 | 2 | 0 | 0 | 0 | 100.0% | 7243.2 |
| `response_length_appropriateness` | 2 | 2 | 0 | 0 | 0 | 100.0% | 1118.5 |
| `short_social_responses` | 3 | 3 | 0 | 0 | 0 | 100.0% | 730.3 |
| `topic_switching` | 3 | 3 | 0 | 0 | 0 | 100.0% | 14936.6 |

## Failure Taxonomy

- `instruction_violation`: 7
- `garbled_hindi`: 1
- `echo_or_perspective_flip`: 1
- `double_negation_flip`: 1
- `hallucination`: 1
- `forged_citation`: 1
- `script_mismatch`: 1
