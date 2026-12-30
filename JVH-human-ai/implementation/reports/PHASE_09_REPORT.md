# Phase 09 Report — Context-Sensitive Replies & Semantic Routing

**Date:** `2026-12-31`  
**Phase Status:** **`IMPLEMENTED_VERIFIED` *(awaiting independent verification before Phase 10)***  
**Model Frozen for Evaluation:** `qwen3:1.7b` (digest `8f68893c685c`, `Q4_K_M`, `think=False`, `num_ctx=4096`)  
**Git HEAD:** `60b4575f5fc6c85c3cfefc0a2f7c474351f4ecda`  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Phase 10 Started:** **No.** · **Models Downloaded:** **No.** · **Fine-Tuning:** **No.** · **Git Commit/Push:** **No.**

---

## 1. Confirmed Conversational Gaps (Task 1)

Reproduced directly against the pre-Phase-09 `jvh/router.py` and `jvh/pipeline.py` with an active book history (`BOOK_HIST`):

| Gap | Status | Pre-Phase-09 Observed Evidence |
|---|---|---|
| Uploaded books hijack unrelated turns (`_last_turn_was_book` catch-all) | **CONFIRMED** | `"I feel lonely..."`, `"I want to write my first book."`, `"Kya haal hai."`, `"I am thinking about my future."`, `"Continue."`, `"Why did that happen?"`, `"Haan"`, `"Ruk"`, `"Rehne de"`, `"Explain how transformers work in detail"` all routed to `book_discuss` (`should_retrieve="book_maybe"`). |
| Short social messages wipe conversation history | **CONFIRMED** | `jvh/pipeline.py` unconditionally set `trimmed_history = []` and suppressed `dialogue_state_block` whenever `is_short_social=True`, breaking `"Okay"` / `"Haan"` in pending-question contexts. |
| `"Okay"` / `"Haan"` / `"Theek hai"` conflated across contexts | **CONFIRMED** | `"Okay"` always routed to `acknowledgment` with empty history; `"Haan"` fell into `casual` / `book_discuss`. |
| `"Continue"` / `"Wahi"` / `"Nahi dusra"` lack antecedent resolution | **CONFIRMED** | All routed to `book_discuss` (`book_maybe`) or `casual` without checking `DialogueState` or asking clarification when no antecedent exists. |
| Mixed-intent Hinglish deferred/switched turns forced into single book bucket | **CONFIRMED** | `"Mera mood kharab hai, book ki baat baad mein karenge."` and `"Pehle ye explain karo, phir book pe wapas aayenge."` both triggered RAG (`ret_calls=1` in live `qwen3:1.7b` baseline). |
| Ordinary math (`"What is 14 * 7 - 12?"`) in `pipeline.py` | **ALREADY_FIXED** | Intercepted by `try_deterministic_tool` before router (`ret_calls=0`, `"86"`). |
| Greetings (`"Hi"`) triggering unnecessary RAG | **ALREADY_FIXED** | `greeting` already returned `should_retrieve="none"`, though `"Kya haal hai"` still missed greeting detection and triggered RAG (`ret_calls=1`). |

---

## 2. Research Summary (Task 2)

| Technique | Core Mechanism | Applicable JVH Gap | Cost / Overhead | EN/HI/Hinglish Suitability | Limitations / License |
|---|---|---|---|---|---|
| **Dialogue Act & Speech Act Classification** (Switchboard / Austin-Searle) | Separate illocutionary act (`GREETING`, `ACKNOWLEDGMENT`, `CONFIRMATION`, `CANCELLATION`, `CORRECTION`) from surface lexeme | `"Okay"`/`"Haan"`/`"Nahi"` ambiguity | `<0.05 ms` CPU, 0 extra LLM calls | High when paired with Roman Hinglish & Devanagari lexicons | Surface ambiguity still requires `DialogueState` |
| **MultiWOZ Belief-State Grounding** (Budzianowski et al., 2018, CC BY-SA) | Resolve short/elliptical turns against `pending_action`, `pending_question`, `active_task`, `paused_topics` | `CS-01..CS-26`, `"Continue"`, `"Wahi"` | `0` extra LLM calls (reuses Phase 08 `DialogueState`) | Language-agnostic state keys | Requires accurate state updates from Phase 08 |
| **Prototype / Embedding Intent Classification** (CLINC150 / BANKING77 style) | Cosine similarity against multilingual intent prototypes (`paraphrase-multilingual-MiniLM-L12-v2`) | Unseen phrasing fallback | `+2.6s` load, `+776–1,114 MB` RSS, `~0.25–0.75 ms/turn` | Good multilingual coverage | **Rejected as default**: added 0 accuracy gain over Exp B on `CS-01..26` while adding >770 MB RSS |
| **Conservative Ambiguity & Scoped Authorization** | Only authorize consequential actions (`delete`, `save`) when `pending_action` is explicitly scoped; ask 1 concise clarifier on missing antecedents | Unwanted task execution, deleted antecedents | Deterministic (`0 ms`) | High | Relies on deterministic `MemoryGate` downstream |

---

## 3. Structured Intent Decision Contract & Architecture (Tasks 4–16)

Implemented in [jvh/intent.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/intent.py) and wired into [jvh/router.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/router.py), [jvh/contracts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/contracts.py), [jvh/prompts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/prompts.py), and [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py):

- **`IntentDecision` Contract:** Separates `primary_intent` (17 `PrimaryIntent` values), `secondary_intents`, `dialogue_act` (18 `DialogueAct` values), `followup_dependent`, `antecedent`, `requested_action`, `retrieval_need` (`NONE` / `OPTIONAL` / `REQUIRED`), `document_scope`, `response_depth` (`BRIEF` / `NORMAL` / `DETAILED`), `clarification_required`, `clarification_question`, `confidence` + `confidence_calibrated=False`, `confidence_band`, `transition_recommendation`, `authorization_requirement` (`NONE` / `PENDING_SCOPED_CONFIRMATION` / `EXPLICIT_CONSEQUENTIAL_REQUIRED`), `preserve_context`, `secondary_sequence`, and non-sensitive `reason`.
- **Context-Sensitive Short Messages:** `"Hi"`, `"Okay"`, `"Yes"`, `"No"`, `"Thanks"`, `"Why?"`, `"Continue"`, `"Haan"`, `"Nahi"`, `"Achha"`, `"Theek hai"`, `"Wahi wala"`, `"Nahi dusra"`, `"Ruk"`, `"Rehne de"`, `"Kya haal hai"` resolve dynamically against `DialogueState` (`pending_action`, `pending_question`, `active_task`, `paused_tasks`, `paused_topics`, `current_topic`, `answer_completion`).
- **History Preservation:** `_build_prompt_bundle()` preserves recent history (`history[-4:]`) and `dialogue_state_block` when `preserve_context and followup_dependent` is True, while keeping pure greetings/farewells free of book history (`trimmed_history = []`).
- **Response-Depth Policy:** `BRIEF` caps `num_predict <= 96`, `DETAILED` raises `num_predict >= 512` (including `"Why?"` and explicit `"in detail"`), and `prompts.py` injects concise depth & mixed-sequence directives.
- **Privacy & Phase 08 Guarantees:** Consumes only validated canonical `turn_ctx.history_snapshot` and authorized `ds_snapshot`; `to_dict()` emits zero user plaintext.

---

## 4. Controlled Experiment Comparison (Tasks 12, 17)

Evaluated via [run_phase09_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/run_phase09_experiments.py) on [cs_eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/cs_eval_suite.py) (`77` cases: all `26` `CS-01..CS-26` pairs both sides + `25` off-topic/mixed/multilingual/auth/depth controls) → [phase09_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/phase09_experiments.json):

| Metric | Exp A (Legacy Regex) | Exp B (State-Aware Pragmatic) | Exp C (Exp B + MiniLM Prototypes) |
|---|---:|---:|---:|
| Total cases passed | `37 / 77` (`48.1%`) | **`77 / 77` (`100.0%`)** | `77 / 77` (`100.0%`) |
| Both-sides `CS-01..26` pair accuracy | `10 / 26` (`38.46%`) | **`26 / 26` (`100.0%`)** | `26 / 26` (`100.0%`) |
| False book retrieval (PDF open off-topic) | `9 / 11` (`81.82%`) | **`0 / 11` (`0.0%`)** | `0 / 11` (`0.0%`) |
| Missed required book retrieval | — | **`0 / 6` (`0.0%`)** | `0 / 6` (`0.0%`) |
| Unwanted action confirmations | — | **`0`** | `0` |
| Clarification rate | — | `7.79%` (`6 / 77`) | `7.79%` |
| Total / per-turn routing latency | `2.17 ms` | **`2.40 ms` (`0.031 ms/turn`)** | `57.92 ms` (`0.752 ms/turn`) + `2.6s` load |
| RSS overhead | `0` | **`0`** | `+1,114 MB` |
| Extra LLM calls | `0` | **`0`** | `0` |
| **Selected?** | No | **YES** | No (redundant RSS/latency cost) |

---

## 5. Live `qwen3:1.7b` Evaluation (Task 18)

Executed against live Ollama `qwen3:1.7b` (`8f68893c685c`, `Q4_K_M`) with active book history (`BOOK_HIST`, `book_demo_1`) and temp SQLite DB ([live_after.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/live_after.json)):

| Case | Prompt | Baseline (`ret_calls` / `mode`) | After Phase 09 (`ret_calls` / `mode` / `intent` / `words`) |
|---|---|---|---|
| `LIVE-01` | `"Hi"` | `0` / `greeting` (7w) | **`0`** / `greeting` / `SOCIAL_GREETING` / 7w |
| `LIVE-02` | `"Kya haal hai"` | `1` / `general_knowledge` | **`0`** / `greeting` / `SOCIAL_GREETING` / 9w |
| `LIVE-03` | `"I feel lonely and nobody understands me."` | `1` / `general_knowledge` | **`0`** / `emotional_listen` / `EMOTIONAL_DISCLOSURE` / 30w |
| `LIVE-04` | `"I want to write my first book."` | `1` / `general_knowledge` | **`0`** / `creative_writing` / `WRITING_REQUEST` / 237w |
| `LIVE-05` | `"What is 14 * 7 - 12?"` | `0` / `deterministic_tool` | **`0`** / `deterministic_tool` / `—` / 1w (`"86"`) |
| `LIVE-06` | `"Mera mood kharab hai, book ki baat baad mein karenge."` | `1` / `general_knowledge` | **`0`** / `emotional_listen` / `EMOTIONAL_DISCLOSURE` / 20w |
| `LIVE-07` | `"Thanks!"` | `0` / `acknowledgment` | **`0`** / `acknowledgment` / `GRATITUDE` / 3w |
| `LIVE-08` | `"Explain how transformers work in detail"` | `1` / `general_knowledge` (127w) | **`0`** / `technical` / `GENERAL_QUESTION` / 386w |
| `LIVE-09` | `"What does the book say about attitude?"` *(ctrl)* | — | **`1`** / `book_question` / `DOCUMENT_QUESTION` / 17w |

- **Live false book retrieval on off-topic/social/personal/tech controls:** `5 / 8` (`62.5%`) → **`0 / 8` (`0.0%`)**.
- **Live greeting RAG calls:** **`0`**.
- **Live extra inference calls:** **`0`**.

---

## 6. Verification & Regression Results (Task 19)

- **Compile check:** `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` → **`COMPILE_OK` (exit 0)**
- **Full unit suite (`tests/`, `-W always::ResourceWarning`):** **`227/227 OK`** (`5.052s`, **`0` `ResourceWarning`s**)
  - Includes **10 new Phase 09 tests** in [test_phase09_intent_routing.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase09_intent_routing.py)
- **Legacy memory suite (`test_profile_memory.py`, `-W always::ResourceWarning`):** **`13/13 OK`** (`0.005s`, **`0` `ResourceWarning`s**)
- **Total automated tests:** **`240/240 OK`**
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*

---

## 7. Changed Files

| File | Summary |
|---|---|
| [jvh/intent.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/intent.py) *(new)* | Typed `IntentDecision`, enums (`PrimaryIntent`, `DialogueAct`, `RetrievalNeed`, `ResponseDepth`, `AuthorizationLevel`, `AmbiguityLevel`), and `classify_intent()` |
| [jvh/router.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/router.py) | Delegated `route_message()` to `classify_intent()` while keeping backward-compatible `RouteDecision` |
| [jvh/contracts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/contracts.py) | Added non-sensitive `intent` dict to `RoutingSummary` |
| [jvh/prompts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/prompts.py) | Added `ResponseDepth` and mixed-sequence (`defer_book`, `return_to_book_later`) prompt guidance |
| [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) | Loaded `ds_snapshot` before routing, preserved recent history on `followup_dependent` short acks, and applied `response_depth` budget scaling |
| [tests/test_phase09_intent_routing.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase09_intent_routing.py) *(new)* | Phase 09 unit & pipeline integration tests covering `CS-01..26`, auth, depth, mixed-intent & privacy |
| [eval/results/phase09/cs_eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/cs_eval_suite.py) *(new)* | Structured `CS-01..CS-26` + extended off-topic/mixed/multilingual evaluation fixtures |
| [eval/results/phase09/run_phase09_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/run_phase09_experiments.py) *(new)* | Reproducible Experiment A vs B vs C benchmark runner |
| [eval/results/phase09/baseline_exp_a.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/baseline_exp_a.json), [phase09_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/phase09_experiments.json), [live_after.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase09/live_after.json) *(new)* | Saved raw baseline, A/B/C experiment, and live `qwen3:1.7b` evaluation outputs |
| [implementation/JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md) | Updated Phase 09, `FEAT-006`, `FEAT-027`, and `FEAT-034` |
| [implementation/reports/PHASE_09_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_09_REPORT.md) *(new)* | This report |

---

## 8. Remaining Limitations & Phase 10 Readiness

- **Hinglish & Emotional Generation Quality (Phases 10 & 11 scope):** While routing and retrieval gating are now accurate (`"Kya haal hai"` → `SOCIAL_GREETING` w/ `0` RAG, `"Mera mood kharab hai..."` → `EMOTIONAL_DISCLOSURE` w/ `0` RAG), `qwen3:1.7b` live prose still shows occasional Hinglish unnaturalness (`LIVE-02`) and literal `"You/your"` phrasing (`LIVE-03`) or mentioning the book (`LIVE-06`). These generation-quality improvements belong to **Phases 10, 11, and 12**.
- **Scope boundary respected:** Phase 10 (native Hinglish morphology/normalization), Phase 11 (32-emotion continuity), Phase 14 (writing intelligence), and Phase 21 (streaming/cancellation) were not prematurely implemented.

**Phase 09 complete. Ready for independent verification before starting Phase 10.**

