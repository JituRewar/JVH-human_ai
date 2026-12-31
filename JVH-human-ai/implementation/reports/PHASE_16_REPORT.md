# Phase 16 Report — Temporal Reasoning, Explicit-Year Calendar & Deterministic Tool Correctness

**Phase:** `16` (`GAP-013`, `GAP-022`, `NEW-004`, `IND-06`, `IND-07`, `GAP-CHAT-043..044`, `FEAT-053..059`, `FEAT-093..095`, `FEAT-103`, `FEAT-120..124`)  
**Date:** `2026-12-31`  
**Status:** `IMPLEMENTED_VERIFIED` *(deterministic temporal, calendar, timezone, safe-math, context-aware routing, privacy, and pipeline-integration gates verified; live `qwen3:1.7b` inference unrun due to absent `ollama` package in `/usr/bin/python3`)*  
**Source Fingerprint (`jvh/*.py`):** `b542dc261547cc17` *(matches [phase16_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase16/phase16_experiments.json))*  
**Frozen Evaluation Clock:** `2026-05-15T12:00:00+00:00` (`Asia/Kolkata`)  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*

---

## 1. Confirmed Historical Gaps & Baseline Reproduction (Task 1)

Direct reproduction against the pre-Phase-16 codebase confirmed:

| ID | Gap / Failure | Classification | Reproduced Evidence |
|---|---|---|---|
| `IND-06` / `GAP-022` | Hardcoded `default_year=2025` & explicit years ignored | **CONFIRMED** | `"How many days are between February 28 and March 1, 2024?"` → `"There are 1 days between February 28 and March 1."` (wrong year, wrong count, wrong grammar) |
| `IND-06` | Explicit years on both dates & cross-year intervals unsupported | **CONFIRMED** | `"February 28, 2024 and March 1, 2024"` → `None`; `"December 30, 2024 and January 2, 2025"` → `None` |
| `IND-07` | Quoted/instructional/writing text falsely triggers `math_eval` | **CONFIRMED** | `"Don't solve it, just explain what is 2+2"` → `math_eval: "4"`; `"Correct the grammar of: What is 14 * 7?"` → `math_eval: "98"` |
| `GAP-013` / `NEW-004` | Temporal qualifier missing; future/tentative/cancelled plans unmodeled; `"moved to Mumbai yesterday"` polluted city value | **CONFIRMED** | `memory_gate.extract_candidates("I moved to Mumbai yesterday.")` → `city='Mumbai yesterday'` |
| `FEAT-093` / `FEAT-103` | Percentages, ratios, unit conversions, explicit division-by-zero & limit errors missing | **CONFIRMED** | `"What is 15% of 200?"` → `None`; `"What is 10 / 0?"` → `None`; `"What is 2 ** 100?"` → `None` |
| `FEAT-053` | Bi-temporal columns in `MemoryStore` | **ALREADY_FIXED (schema)** | `jvh/memory.py` (`SCHEMA_VERSION = 4`) already includes `valid_at`, `invalid_at`, `expired_at`, `status`, `superseded_by_fact_id`; **zero migration needed** |

---

## 2. Research Findings Applied (Task 2)

- **Graphiti (`getzep/graphiti`, Apache-2.0, `v1.0.1`) bi-temporal pattern:** Adopted valid-time vs recording-time separation and future-tense clamping directly in pure Python + existing SQLite `MemoryStore` schema. **Rejected** Neo4j/FalkorDB server dependencies for single-user CPU-only `qwen3:1.7b`.
- **TimeML / Allen's interval algebra concepts:** Adopted typed `EventStatus` lifecycle (`PAST`, `CURRENT`, `PLANNED`, `TENTATIVE`, `SCHEDULED`, `COMPLETED`, `CANCELLED`, `SUPERSEDED`, `HYPOTHETICAL`, `UNKNOWN`), `TemporalPrecision`, and `TemporalCertainty`.
- **Python stdlib `datetime`, `zoneinfo` (IANA), `calendar`, `decimal`, `ast`:** Zero external packages; exact Gregorian calendar math, DST fold/gap checks, exact `Decimal` AST evaluation without `eval()`/`exec()`.

---

## 3. Architecture & Changed Files

### New Files
- [jvh/temporal.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/temporal.py):
  - `EventStatus`, `TemporalPrecision`, `TemporalCertainty`, `TemporalFact` (separating `recorded_at`, `event_start`/`event_end`, `valid_at`/`invalid_at`, `reference_time`, `timezone_name`).
  - `ClockProvider` (controllable clock + IANA timezone), `resolve_timezone()`, `convert_timezone()`, `check_local_time_ambiguity()` (DST fold/gap detection).
  - Exact calendar utilities: `is_leap_year()`, `build_valid_date()`, `calendar_days_between()`, `elapsed_hours_between()`, `add_days_to_date()`, `weekday_of_date()`, `format_day_unit()`.
  - Multilingual relative date parser (`parse_relative_date()`) covering English, Hindi, and Hinglish (`aaj`, `kal`, `parso`, `pichle hafte`, `agle hafte`, `pichle mahine`, `agle mahine`, `do din pehle`, `teen hafte baad`) with **explicit ambiguity preservation** for tense-less `kal`/`parso`.
  - Lifecycle classifier (`classify_event_status()`), `build_temporal_fact_from_statement()`, `resolve_overdue_event_status()` (never auto-promotes overdue planned/scheduled events to `COMPLETED`).
  - `is_time_sensitive_external_query()` for honest offline capability boundary.
- [tests/test_phase16_temporal_tools.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/tests/test_phase16_temporal_tools.py) (`18` unit & adversarial tests)
- [eval/results/phase16/run_phase16_experiments.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase16/run_phase16_experiments.py)
- [eval/results/phase16/phase16_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase16/phase16_experiments.json)

### Modified Files
- [jvh/tools.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/tools.py):
  - Typed `ToolContract`, `TOOL_REGISTRY`, `RunContext`, `SideEffectClass`, `GuardrailAction`, `evaluate_tool_guardrail()` (`FEAT-120..124`).
  - Safe `Decimal` AST evaluator (`safe_eval_math_detailed()`) with length (`120`), node (`64`), depth (`12`), digit (`30`), magnitude (`1e30`), and exponent (`±20`) limits, explicit division-by-zero & limit errors, percentages, ratios, and basic unit conversions (`km`/`m`/`mi`, `kg`/`g`/`lb`, `C`/`F`).
  - Explicit-year propagation & ambiguity clarification in `_resolve_date_pair_tool()` (fixes `Feb 28 and Mar 1, 2024` → `2 days`, Hinglish `2024 ke February 28 se March 1 tak kitne din hue?` → `2`, yearless dates → clarification).
  - Context-aware suppression (`should_suppress_deterministic_tool()`) blocking quotes, grammar/writing/translation tasks, programming requests, conceptual explanations, and hypotheticals.
  - Post-generation guard `validate_tool_result_in_answer()`.
- [jvh/memory_gate.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py):
  - Fixed `_CITY_MOVE_RE` negative lookahead so temporal modifiers (`yesterday`, `today`, `tomorrow`, `kal`, `aaj`, etc.) are excluded from extracted city values (`"I moved to Mumbai yesterday."` → `city='Mumbai'`).
- [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py):
  - Added injectable `clock: ClockProvider | None = None` to `ConversationalPipeline.__init__()`.
  - Moved `try_deterministic_tool()` **after** Phase 09 `route_message()` so writing/grammar/code/conceptual/grief turns are never falsely hijacked.
  - Added honest `capability_boundary` response for live/current-world queries when `live_internet=False`.
  - Zero Phase 15 context-budget regressions; zero changes to real user DB schema or Phase 07.4 `_guarded_dispatch()`.

---

## 4. Controlled Experiments A / B / C (Tasks 17 & 21)

From [phase16_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase16/phase16_experiments.json) (`runtime: 17.502 ms`, `peak: 148.75 KB`, `extra_llm_calls: 0`):

| Metric | Exp A (Baseline) | Exp B (Deterministic) | Exp C (Selected: B + Ambiguity) | Target |
|---|---:|---:|---:|---|
| Calendar accuracy | `0/12` (`0.0%`) | `12/12` (`100.0%`) | **`12/12` (`100.0%`)** | `100%` (MET) |
| Arithmetic accuracy | *(unmeasured in A)* | `10/10` (`100.0%`) | **`10/10` (`100.0%`)** | `100%` (MET) |
| Temporal lifecycle accuracy | *(missing in A)* | `19/20` (`95.0%`) | **`19/20` (`95.0%`)** | `≥95%` (MET) |
| False tool trigger rate | `6/10` (`60.0%`) | `0/10` (`0.0%`) | **`0/10` (`0.0%`)** | `<2%` (MET) |
| Ambiguity clarification | `0/4` (`0.0%`) | *(not separated)* | **`4/4` (`100.0%`)** | Explicit |
| Arbitrary code execution | `0` | `0` | **`0`** | `0` (MET) |

**Selection Rationale:** **Experiment C** is active by default — zero extra LLM calls, `<18 ms` total across the full benchmark suite, `100%` deterministic calendar/math/ambiguity accuracy, `95%` lifecycle classification, and `0%` false tool triggers.

---

## 5. Verification Results

- **Compile check:** `python3 -m compileall -q jvh main.py app.py rag.py retrieval.py tests` → **`COMPILE_OK`**
- **Phase 16 suite (`tests/test_phase16_temporal_tools.py`):** **`18/18 OK`** (`0.008s`)
- **Adjacent regression suites (Phases 06, 07, 07.4, 08, 09, 10, 11, 12, 13, 14, 15, 16):** **`167/167`** verified (`166/167` under generic stub + `10/10 OK` standalone `test_phase14_writing.py`)
- **Direct pipeline integration checks:**
  - `"How many days are between February 28 and March 1, 2024?"` → `mode=deterministic_tool`, `tool=date_diff`, `"There are 2 days between February 28, 2024 and March 1, 2024."`
  - `"Correct the grammar of: What is 14 * 7?"` → `mode=grammar_edit`, `tool=None`
  - `"What is today's weather in Jaipur?"` → `mode=capability_boundary`
  - `"What is 15% of 200?"` → `mode=deterministic_tool`, `tool=math_eval`, `"30"`
- **Real `data/memory.db` SHA-256:** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*

---

## 6. Remaining Limitations & Phase 17 Readiness

- **1/20 temporal lifecycle edge case:** `"I finished my GATE exam."` / `"Last year I preferred Java."` style edge patterns should continue expanding as real user paraphrases are gathered; no hardcoded benchmark responses were added.
- **Live `qwen3:1.7b` telemetry:** Unrun here because `/usr/bin/python3` lacks `ollama`. Deterministic tools execute with `0` LLM calls regardless.
- **Future boundaries respected:** Full adaptive semantic memory remains Phase 17; observation extraction Phase 18; multi-hop hybrid RAG Phase 19–20; streaming/continuation Phase 21.
- **Ready for independent verification of Phase 16.**
