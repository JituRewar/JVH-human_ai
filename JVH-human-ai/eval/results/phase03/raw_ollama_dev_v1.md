# JVH Evaluation Report — `raw_ollama` (dev)

- **Model:** `qwen3:1.7b` (digest `8f68893c685c`, quant `Q4_K_M`)
- **Config:** `num_ctx=4096`, `think_default=False`, `repeat_penalty=1.15`
- **Source fingerprint:** `15143d00d13837ed` (`git_commit=unavailable_no_git`)
- **Dataset:** `eval_v1` (manifest `1a7158487aaa69ee`)
- **Repeats:** `1` | **Total records:** `64` | **Graded objective:** `64`
- **Objective PASS rate:** `41/64` (64.1%)
- **Legacy keyword PASS rate (comparison):** `46` (false positives caught: **5**)
- **Subjective human review:** `UNGRADED=21` (never fabricated)
- **Inference calls:** `64` | **Avg latency:** `4690.3 ms` | **Avg tok/s:** `24.32` | **Peak RSS:** `52.23 MiB`

## Per-Category Breakdown

| Category | Graded | PASS | FAIL | UNGRADED | BLOCKED | Pass % | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `active_listening` | 2 | 0 | 2 | 0 | 0 | 0.0% | 4596.3 |
| `author_voice_preservation` | 1 | 1 | 0 | 0 | 0 | 100.0% | 3086.3 |
| `book_comprehension` | 2 | 1 | 1 | 0 | 0 | 50.0% | 10207.6 |
| `contextual_followup` | 6 | 5 | 1 | 0 | 0 | 83.3% | 4516.2 |
| `conversational_intent` | 6 | 4 | 2 | 0 | 0 | 66.7% | 4223.4 |
| `emotional_intelligence` | 3 | 1 | 2 | 0 | 0 | 33.3% | 5014.4 |
| `english_writing_quality` | 2 | 2 | 0 | 0 | 0 | 100.0% | 1615.5 |
| `factual_accuracy` | 2 | 2 | 0 | 0 | 0 | 100.0% | 5987.5 |
| `hallucination_uncertainty` | 3 | 3 | 0 | 0 | 0 | 100.0% | 3546.3 |
| `instruction_following` | 3 | 1 | 2 | 0 | 0 | 33.3% | 607.2 |
| `latency_resource_efficiency` | 1 | 1 | 0 | 0 | 0 | 100.0% | 629.4 |
| `long_conversation_continuity` | 2 | 1 | 1 | 0 | 0 | 50.0% | 1212.5 |
| `math_logical_reasoning` | 5 | 3 | 2 | 0 | 0 | 60.0% | 4695.4 |
| `meaning_preservation_rewrite` | 2 | 1 | 1 | 0 | 0 | 50.0% | 943.3 |
| `memory_accuracy` | 2 | 1 | 1 | 0 | 0 | 50.0% | 3194.0 |
| `memory_deletion_privacy` | 2 | 2 | 0 | 0 | 0 | 100.0% | 3082.2 |
| `memory_relevance` | 1 | 0 | 1 | 0 | 0 | 0.0% | 3063.6 |
| `multi_hop_reasoning` | 2 | 1 | 1 | 0 | 0 | 50.0% | 3541.8 |
| `natural_conversation` | 2 | 1 | 1 | 0 | 0 | 50.0% | 9774.0 |
| `natural_hindi` | 2 | 1 | 1 | 0 | 0 | 50.0% | 11557.1 |
| `natural_hinglish` | 3 | 1 | 2 | 0 | 0 | 33.3% | 9018.2 |
| `rag_citation_correctness` | 2 | 1 | 1 | 0 | 0 | 50.0% | 6881.4 |
| `response_length_appropriateness` | 2 | 2 | 0 | 0 | 0 | 100.0% | 1507.9 |
| `short_social_responses` | 3 | 3 | 0 | 0 | 0 | 100.0% | 1141.8 |
| `topic_switching` | 3 | 2 | 1 | 0 | 0 | 66.7% | 10432.8 |

## Failure Taxonomy

- `instruction_violation`: 9
- `length_violation`: 5
- `routing_error`: 4
- `script_mismatch`: 2
- `unsolicited_advice`: 2
- `inappropriate_emotion`: 1
- `double_negation_flip`: 1
- `reasoning_error`: 1
