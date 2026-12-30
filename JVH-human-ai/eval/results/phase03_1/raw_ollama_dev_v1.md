# JVH Evaluation Report — `raw_ollama` (dev)

- **Eval / Rubric / Grader:** `phase03.1` / `jvh_rubric_v2` / `hybrid_v2`
- **Model:** `qwen3:1.7b` (digest `8f68893c685c`, quant `Q4_K_M`)
- **Config:** `num_ctx=4096`, `think_default=False`, `repeat_penalty=1.15`, `num_predict=256`, `temperature=0.2`
- **Git / Source:** `git_commit=b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`status=dirty`), `source_fingerprint=2c2dae5cbc8f3646`
- **Dataset:** `eval_v1` (manifest `1a7158487aaa69ee`)
- **Repeats:** `1` (`seed=42`, `aggregation=case_level_mean`) | **Total records:** `64`

## Headline Grading Summary (Separated Denominators)

- **Objective grading:** 42/64 PASS (65.6%)
- **Legacy keyword grading:** 48/64 PASS (75.0%) (false positives caught: **6**)
- **Subjective outcome:** `UNGRADED=21/64` (awaiting human review; never fabricated)
- **Human evaluation outcome:** `0/64 reviewed` (0.0%)
- **Objective UNGRADED / BLOCKED:** `UNGRADED=0`, `BLOCKED=0`
- **RAG-applicable subset:** 6/11 PASS (54.5%) (total=11, UNGRADED=0, BLOCKED=0)
- **Non-RAG subset:** 36/53 PASS (67.9%) (total=53, UNGRADED=0, BLOCKED=0)
- **Resources:** `inference_calls=64` | **Avg latency:** `4690.4 ms` | **Avg tok/s:** `24.66` | **Peak RSS:** `52.53 MiB`

## Domain-Group Breakdown

| Domain | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `document_grounded` | 4 | 1 | 3 | 0 | 0 | 25.0% | 7662.7 |
| `emotional` | 5 | 1 | 4 | 0 | 0 | 20.0% | 5437.3 |
| `general_conversation` | 24 | 19 | 5 | 0 | 0 | 79.2% | 4800.3 |
| `memory_privacy` | 5 | 3 | 2 | 0 | 0 | 60.0% | 2696.3 |
| `multilingual` | 5 | 2 | 3 | 0 | 0 | 40.0% | 10017.0 |
| `reasoning` | 16 | 12 | 4 | 0 | 0 | 75.0% | 3446.6 |
| `writing` | 5 | 4 | 1 | 0 | 0 | 80.0% | 1686.0 |

## Per-Category Breakdown

| Category | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `active_listening` | 2 | 0 | 2 | 0 | 0 | 0.0% | 5048.1 |
| `author_voice_preservation` | 1 | 1 | 0 | 0 | 0 | 100.0% | 3110.1 |
| `book_comprehension` | 2 | 0 | 2 | 0 | 0 | 0.0% | 9998.8 |
| `contextual_followup` | 6 | 6 | 0 | 0 | 0 | 100.0% | 4631.8 |
| `conversational_intent` | 6 | 4 | 2 | 0 | 0 | 66.7% | 4419.2 |
| `emotional_intelligence` | 3 | 1 | 2 | 0 | 0 | 33.3% | 5696.8 |
| `english_writing_quality` | 2 | 2 | 0 | 0 | 0 | 100.0% | 1764.9 |
| `factual_accuracy` | 2 | 2 | 0 | 0 | 0 | 100.0% | 5333.6 |
| `hallucination_uncertainty` | 3 | 3 | 0 | 0 | 0 | 100.0% | 4183.3 |
| `instruction_following` | 3 | 2 | 1 | 0 | 0 | 66.7% | 743.9 |
| `latency_resource_efficiency` | 1 | 1 | 0 | 0 | 0 | 100.0% | 614.3 |
| `long_conversation_continuity` | 2 | 1 | 1 | 0 | 0 | 50.0% | 1189.9 |
| `math_logical_reasoning` | 5 | 3 | 2 | 0 | 0 | 60.0% | 4400.2 |
| `meaning_preservation_rewrite` | 2 | 1 | 1 | 0 | 0 | 50.0% | 895.0 |
| `memory_accuracy` | 2 | 1 | 1 | 0 | 0 | 50.0% | 2517.6 |
| `memory_deletion_privacy` | 2 | 2 | 0 | 0 | 0 | 100.0% | 2765.4 |
| `memory_relevance` | 1 | 0 | 1 | 0 | 0 | 0.0% | 2915.4 |
| `multi_hop_reasoning` | 2 | 1 | 1 | 0 | 0 | 50.0% | 3540.6 |
| `natural_conversation` | 2 | 1 | 1 | 0 | 0 | 50.0% | 9888.2 |
| `natural_hindi` | 2 | 1 | 1 | 0 | 0 | 50.0% | 11507.0 |
| `natural_hinglish` | 3 | 1 | 2 | 0 | 0 | 33.3% | 9023.7 |
| `rag_citation_correctness` | 2 | 1 | 1 | 0 | 0 | 50.0% | 5326.7 |
| `response_length_appropriateness` | 2 | 2 | 0 | 0 | 0 | 100.0% | 1390.2 |
| `short_social_responses` | 3 | 3 | 0 | 0 | 0 | 100.0% | 998.7 |
| `topic_switching` | 3 | 2 | 1 | 0 | 0 | 66.7% | 10989.6 |

## Failure Taxonomy

- `instruction_violation`: 8
- `length_violation`: 4
- `routing_error`: 4
- `script_mismatch`: 3
- `unsolicited_advice`: 2
- `garbled_hindi`: 1
- `double_negation_flip`: 1
- `hallucination`: 1
