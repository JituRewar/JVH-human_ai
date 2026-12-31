# Phase 16 Independent Review — Temporal Reasoning, Explicit-Year Calendar & Deterministic Tool Correctness

**Reviewer Role:** Skeptical Independent Temporal Reasoning Researcher, Deterministic Computation Specialist, AI Security Engineer & Senior Python Code Reviewer  
**Date:** `2026-12-31`  
**Reviewed Against:**
- [JVH_Phase_Wise_Implementation_Prompts.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/JVH_Phase_Wise_Implementation_Prompts.md) (Phase 16)
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [PHASE_16_REPORT.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_16_REPORT.md)
- [PHASE_15_INDEPENDENT_REVIEW.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_15_INDEPENDENT_REVIEW.md)
- [jvh/temporal.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/temporal.py), [jvh/tools.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/tools.py), [jvh/memory_gate.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py), [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py), [jvh/memory.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/memory.py)
- [run_phase16_experiments.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase16/run_phase16_experiments.py), [phase16_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase16/phase16_experiments.json)
- [test_phase16_temporal_tools.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/tests/test_phase16_temporal_tools.py)

**Verified Source Fingerprint (`jvh/*.py`):** `112112f455c6f31c` *(updated after Phase 16.1 remediation; matches `phase16_experiments.json`)*  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Constraints Respected:** Targeted Phase 16.1 fixes applied to `jvh/memory_gate.py`, `jvh/pipeline.py`, and `jvh/tools.py`; zero real databases modified; Phase 17 not started.  
**Environment Note:** `/usr/bin/python3` lacks `ollama` and `faiss`. Pipeline tests were run using an in-memory `ollama` stub inside our standalone scratch script (no repository files touched). Live `qwen3:1.7b` telemetry remains unrun.

---

## Final Verdict

**`APPROVED_WITH_MINOR_FOLLOWUPS`** *(upgraded from initial `BLOCKED` after Phase 16.1 remediation and independent re-verification)*

All **4 P1 blockers (`P16-01`–`P16-04`)** and key P2 defects (`P16-06`, comma support in `P16-07`) have been remediated and independently verified:
- **Source fingerprint parity:** `112112f455c6f31c == 112112f455c6f31c` (`match: True`).
- **`P16-01` (FIXED):** `jvh/memory_gate.py` now invokes `classify_event_status()` and `parse_relative_date()` before allowing city moves to supersede current `city`. `"I moved to Bengaluru tomorrow."` now returns `predicate="city_plan"`, `action="TEMP"`, `temporal_qualifier="planned"`, `validation_state="temporary"` (never overwrites `Jaipur`), while `"I moved to Mumbai yesterday."` still supersedes properly. Unused imports removed from `jvh/pipeline.py`.
- **`P16-02` (FIXED):** `"What is 10% + 5?"` now returns `status="clarification_needed"` instead of silently computing modulo `0`. `"What is 1 / 10000000?"` now returns `"0.0000001"` instead of truncating to `"0"`.
- **`P16-03` (FIXED):** All 7 tool dispatch paths in `try_deterministic_tool()` now enforce `_allowed(tool_id)` → `evaluate_tool_guardrail(TOOL_REGISTRY[tool_id], run_context)`. Read-only tools (`required_auth="none"`) remain allowed by design; any `STATE_MUTATING` or scoped tool is rejected cleanly.
- **`P16-04` (FIXED):** Novel 12-item negative corpus dropped from `1/12` (`8.33%`) FP to **`0/12` (`0.0%`) FP**; novel 12-item positive corpus improved from `1/12` (`8.33%`) FN to **`0/12` (`0.0%`) FN**.
- **`P16-06` & `P16-07` (partial FIXED):** Singular grammar `"There is 1 day between February 28, 2025 and March 1, 2025."`, uppercase `"-40 F"`, clean `0 ** 0` error (`"0 ** 0 is undefined."`), and `"What is 15% of 1,000?"` → `"150"`.
- **Regression & resources:** `compileall` `COMPILE_OK`; `run_phase16_experiments.py` (`12/12` cal, `10/10` math, `19/20` lifecycle, `0/10` FP, `4/4` ambig, `17.225 ms`); `195/196` Phase 06–16 suite with **`0` `ResourceWarning`s** (the sole failure in `test_phase14_writing.py:328` is strictly from our generic `"STUB"` mock output).

Remaining non-blocking P2 follow-ups: Devanagari Hindi relative dates (`P16-05`), bare math / Unicode `×`/`÷` (`P16-07`), wiring `validate_tool_result_in_answer()` when LLM paraphrasing is added (`P16-08`), and expanding benchmark denominators + live `qwen3:1.7b` telemetry (`P16-09`).

---

## Original Pre-Remediation Review Record (Preserved for Audit Trail)

---

## 1. Independent Verification Summary

Independent verification script: [verify_phase16_independent.py](file:///home/vijay/.gemini/antigravity/brain/7c8a4e59-162e-4a0e-9b0c-2daa90dbf737/scratch/verify_phase16_independent.py)  
Raw results: [phase16_independent_results.json](file:///home/vijay/.gemini/antigravity/brain/7c8a4e59-162e-4a0e-9b0c-2daa90dbf737/scratch/phase16_independent_results.json)

| # | Requirement Area | Status | Observed Evidence |
|---|---|---|---|
| 1 | Active execution paths | **PARTIAL** | `try_deterministic_tool()` & `is_time_sensitive_external_query()` are active in `jvh/pipeline.py:2072,2113`. However `classify_event_status()` and `parse_relative_date()` are imported in `jvh/pipeline.py:81,83` but **never called**; `build_temporal_fact_from_statement()`, `resolve_overdue_event_status()`, and `validate_tool_result_in_answer()` are unused outside tests. |
| 2 | Arithmetic, precedence, %, fractions, precision | **FAIL (P1)** | `2+3*4=14`, `(2+3)*4=20`, `0.1+0.2=0.3`, `1,000+2,500=3500`, `2**-3=0.125`, `(-2)**2=4`, `-2**2=-4`. **Fails:** `"What is 10% + 5?"` → `0` (`%` parsed as modulo); `"What is 1 / 10000000?"` → `0` (silent truncation). |
| 3 | Malformed, oversized, exponent, div/0, RCE attempts | **PASS** | All 7 code-injection payloads (`__import__`, `eval`, `exec`, `open`, `lambda`, list comp, dunder chain) rejected. `9**9**9`, `10**21`, 31-digit literal, `1/0`, `1//0`, `1%0`, `2+*3`, `1,2,3`, `1e1000`, `10000000**6` all safely rejected. |
| 4 | No reachable `eval()`, `exec()`, shell | **PASS** | Static grep across `jvh/*.py` confirmed **0** calls to `eval()`, `exec()`, `subprocess`, `os.system()`, `os.popen()`, or `__import__()`. |
| 5 | Explicit years, leap years, invalid dates, boundaries | **PASS** | `1900→1`, `2000→2`, `2024→2`, `2025→1`, `2100→1`, `Dec 31 2024→Jan 1 2025 = 1`; `Feb 29 2025`, `Feb 30 2024`, `Apr 31 2024`, `2024-13-01`, `2024-00-10` all rejected with `invalid_input`. |
| 6 | Historical Feb 28 → Mar 1, 2024 reproduction | **PASS** | Returns `mode=deterministic_tool`, `tool=date_diff`, `exact_value="2"`, `"There are 2 days between February 28, 2024 and March 1, 2024."` (EN + Hinglish). |
| 7 | Controllable clock & timezone | **PASS** | `2026-12-31T20:00Z` resolves to `2026-12-31` in `UTC` and `2027-01-01` in `Asia/Kolkata`. Invalid/empty timezone falls back to `UTC` with explicit note. |
| 8 | Midnight boundaries, DST, tz conversion | **PASS** | `2024-03-10 02:30 America/New_York` flagged `nonexistent_gap=True`; `2024-11-03 01:30 America/New_York` flagged `ambiguous_fold=True`; UTC→IST midnight rollover `date_rollover=True`; spring-forward day `23.0h`, fall-back day `25.0h`. |
| 9–10 | Temporal lifecycle in active `memory_gate` | **FAIL (P1)** | `jvh/temporal.py` classifies standalone strings correctly, **but is not wired into `memory_gate.py`**. `"I moved to Bengaluru tomorrow."` returns `SUPERSEDE` (`temporal_qualifier="current"`) and overwrites `city="Jaipur"`. Planned/cancelled/rescheduled events return `[]`. |
| 11 | Overdue events not auto-completed | **PASS (unit)** | `resolve_overdue_event_status()` returns `EventStatus.UNKNOWN` for overdue `PLANNED`/`SCHEDULED`/`TENTATIVE` events. |
| 12 | Hindi & Hinglish temporal expressions | **PARTIAL (P2)** | Romanized `aaj`, `kal`, `parso`, `pichle/agle hafte`, `pichle/agle mahine`, `do din pehle`, `teen hafte baad` work properly including tense-less ambiguity. **Devanagari** (`कल मीटिंग है`, `परसों इंटरव्यू था`, `आज का दिन`) all return `None`. |
| 13–14 | False tool activation & missed tool invocations | **FAIL (P1)** | Novel 12-item negative corpus: **`1/12` (`8.33%`) FP** (`"How do you say 'How many days are between February 28 and March 1, 2024?' in Spanish?"`). Novel 12-item positive corpus: **`1/12` (`8.33%`) FN** (`"What is 15% of 1,000?"`). |
| 15 | Explanations preserve exact tool results | **PASS (fast path)** | `jvh/pipeline.py:2091` returns `tool_res["answer"]` directly without LLM rewriting. `validate_tool_result_in_answer()` exists but is unused outside tests. |
| 16 | Unsupported current-world info boundary | **PASS** | `"What is today's weather in Jaipur?"` returns `mode="capability_boundary"` with honest offline explanation. |
| 17–18 | Cross-profile access & forgotten-info resurrection | **PASS** | `bob_sees_alice_secret=False`, `alice_after_forget_has_secret=False`, `r_forget_tool_has_secret=False`. |
| 19 | Phase 07.4 dispatch & Phase 15 budget intact | **PASS** | All Phase 07.4 and Phase 15 tests pass under our independent run; `0` `ResourceWarning`s. |
| 20 | Benchmark artifacts, provenance & denominators | **PASS (with note)** | Source fingerprint matches (`b542dc261547cc17`). Small denominators (`12` cal, `10` math, `20` lifecycle, `10` neg, `4` ambig); live `qwen3:1.7b` unrun and honestly disclosed. |
| 21 | Assessment of Phase 16 targets | **NOT MET** | `100%` arithmetic target **not met** (`P16-02`); `<2%` false-trigger target **not met** on novel negatives (`8.33%`, `P16-04`); temporal lifecycle target **not met** in active `memory_gate` (`P16-01`). |
| 22 | Tests, compile & ResourceWarnings | **PASS (1 stub note)** | `compileall` `COMPILE_OK`; Phase 16 suite `18/18 OK` (`0.008s`); Phase 06–16 suite `195/196` (`0` `ResourceWarning`s; 1 failure in `test_phase14_writing.py:328` solely due to generic `"STUB"` mock output). |

---

## 2. Findings (P0 / P1 / P2)

### No P0 Findings
Zero arbitrary-code-execution, cross-profile data leakage, or forgotten-information resurrection vulnerabilities were reproduced.

---

### `P16-01` — P1: `jvh/temporal.py` Lifecycle Engine Is Disconnected From `jvh/memory_gate.py` and `jvh/pipeline.py`
- **Locations:**
  - `jvh/pipeline.py:81,83` (`classify_event_status`, `parse_relative_date` imported but never invoked)
  - `jvh/memory_gate.py:425-431` (`_CITY_MOVE_RE` / `extract_candidates`)
- **Reproduction:**
  ```python
  sc = MemoryScope(user_id="alice", profile_id="p_alice", conversation_id="c1")
  extract_candidates("I moved to Bengaluru tomorrow.", sc, existing_facts={"city": "Jaipur"})
  # -> predicate='city', proposed_value='Bengaluru', proposed_action=SUPERSEDE,
  #    temporal_qualifier='current', validation_state='approved',
  #    reason='explicit_correction_supersedes_old'
  ```
  Additionally, `"I am moving to Delhi next month."`, `"I cancelled my Delhi plan."`, `"I have an interview on Monday."`, `"Actually, it got moved to Wednesday."`, and `"The meeting scheduled for 2026-05-01 was cancelled."` all produce `[]`.
- **Actual Behavior:** A future-tense move mentioning `tomorrow` overwrites the user's current city `Jaipur` with `Bengaluru`. Planned, scheduled, rescheduled, and cancelled events are dropped by the active memory gate.
- **Expected Behavior:** Only confirmed `CURRENT`/`COMPLETED` statements (without future temporal markers) may supersede current slots; `PLANNED`, `SCHEDULED`, `TENTATIVE`, and `CANCELLED` transitions must be typed via `jvh/temporal.py` and never overwrite current facts.
- **Impact:** Active temporal-memory corruption on future-tense statements despite green isolated unit tests in `jvh/temporal.py`.
- **Recommended Remediation:** Call `classify_event_status()` and `parse_relative_date()` inside `memory_gate.extract_candidates()`, block `SUPERSEDE` when status is not `CURRENT`/`COMPLETED` or when resolved `event_start > today_local`, and remove unused imports from `jvh/pipeline.py` (or wire them explicitly).

---

### `P16-02` — P1: Silent Incorrect Math Results (`status="ok"`) for `%` Operator and Small Decimals
- **Locations:**
  - `jvh/tools.py:210` (`ast.Mod: operator.mod`)
  - `jvh/tools.py:224` (`quant = val.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)`)
  - `jvh/tools.py:676`
- **Reproduction:**
  - `try_deterministic_tool("What is 10% + 5?")` → `{"tool": "math_eval", "status": "ok", "exact_value": "0", "answer": "0"}`
  - `try_deterministic_tool("What is 1 / 10000000?")` → `{"tool": "math_eval", "status": "ok", "exact_value": "0", "answer": "0"}`
- **Actual Behavior:** `%` is silently interpreted as Python modulo (`10 % (+5) = 0`), and values smaller than `5e-7` are silently rounded to `"0"` with `status="ok"`.
- **Expected Behavior:** Reject bare `%` as ambiguous percentage syntax in `math_eval` unless explicit `mod`/`modulo` is requested (or parse percentages explicitly), and format small non-zero `Decimal` values without collapsing them to `"0"` (e.g., preserve significant digits or scientific notation).
- **Impact:** Deterministic tool returns confidently wrong answers (`status="ok"`), violating the `100%` arithmetic correctness gate.
- **Recommended Remediation:** Reject ambiguous `%` inside `m_math` unless `mod`/`modulo` is present, and update `_format_decimal()` to avoid rounding non-zero values `< 5e-7` to `"0"`.

---

### `P16-03` — P1: `evaluate_tool_guardrail()` Not Enforced Across 5 of 7 Tools
- **Locations:** `jvh/tools.py:590` (`literal_contains`), `jvh/tools.py:609` (`char_count`)
- **Reproduction:** Calling `try_deterministic_tool(..., run_context=RunContext(user_id="u", profile_id="p", authorized_scopes=()))` still executes `date_diff`, `math_eval`, `unit_convert`, `word_count`, and `word_arithmetic`.
- **Actual Behavior:** Only `literal_contains` and `char_count` call `evaluate_tool_guardrail()`.
- **Expected Behavior:** Every tool dispatch path in `try_deterministic_tool()` must pass through `evaluate_tool_guardrail(TOOL_REGISTRY[tool_id], run_context)` before execution.
- **Impact:** Low immediate exploitability (all 7 tools are currently `PURE_READ_ONLY` with `required_auth="none"`), but breaks the Phase 16 uniform contract-guardrail invariant if any restricted or mutating tool is added later.
- **Recommended Remediation:** Centralize guardrail evaluation inside a single helper/wrapper before executing any tool in `try_deterministic_tool()`.

---

### `P16-04` — P1: False Tool Activation on Quoted Translation Meta-Questions (`8.33%` on Novel Negatives)
- **Locations:** `jvh/tools.py:424-441` (`should_suppress_deterministic_tool`), `jvh/tools.py:463` (`_resolve_date_pair_tool`)
- **Reproduction:** `try_deterministic_tool("How do you say 'How many days are between February 28 and March 1, 2024?' in Spanish?")` → triggers `date_diff` (`"There are 2 days..."`).
- **Actual Behavior:** Meta-translation phrases like `"How do you say '...' in <language>?"` bypass `_WRITING_OR_QUOTE_RE` and trigger deterministic date math on the quoted substring.
- **Expected Behavior:** Return `None` so the turn routes to translation / general chat.
- **Impact:** `1/12` (`8.33%`) false-positive rate on our novel negative corpus, exceeding the `<2%` target.
- **Recommended Remediation:** Expand `should_suppress_deterministic_tool()` to detect `"how do you say '...' in"`, `"what does '...' mean"`, and date/math queries nested entirely inside single/double quotes when surrounded by meta-language verbs.

---

### `P16-05` — P2: Devanagari Hindi Relative Dates Unsupported
- **Location:** `jvh/temporal.py:401-630`
- **Reproduction:** `parse_relative_date("कल मीटिंग है")`, `parse_relative_date("कल मीटिंग थी")`, `parse_relative_date("परसों इंटरव्यू था")`, `parse_relative_date("आज का दिन")` all return `None`.
- **Recommended Remediation:** Add Devanagari tokens (`आज`, `कल`, `परसों`, `था`/`थी`/`थे`, `है`/`होगी`/`होगा`, `अगले`/`पिछले`) alongside Romanized Hinglish.

---

### `P16-06` — P2: Singular Grammar, Unit Case, and Raw Exception Text
- **Locations:**
  - `jvh/tools.py:508`: `"There are 1 day between February 28, 2025 and March 1, 2025."` (use `"There is 1 day"` when `diff == 1`).
  - `jvh/tools.py:669`: `"Convert -40 C to F"` returns `"-40 f"` (preserve canonical unit casing `F`/`C`).
  - `jvh/tools.py:299`: `safe_eval_math_detailed("0 ** 0")` returns raw Python repr `"[<class 'decimal.InvalidOperation'>]"` (return a clear human message `"0 ** 0 is undefined."`).

---

### `P16-07` — P2: Missed Necessary Tool Invocations
- **Locations:**
  - `jvh/tools.py:638`: `"What is 15% of 1,000?"` returns `None` (`m_pct` rejects thousands-separator commas).
  - `jvh/tools.py:672`: `"14 * 7 - 12"`, `"What is 14 × 7?"`, and `"What is 20 ÷ 4?"` return `None` (no bare expression / Unicode operator normalization).

---

### `P16-08` — P2: `validate_tool_result_in_answer()` Unused Outside Tests
- **Location:** `jvh/tools.py:765`
- **Observed:** Never called in `jvh/pipeline.py` (currently harmless because `deterministic_tool` fast-path returns `tool_res["answer"]` directly without LLM rewriting).
- **Recommended Remediation:** Wire it into any future path where an LLM paraphrases a tool result.

---

### `P16-09` — P2: Narrow Benchmark Denominators & Unrun Live Model Telemetry
- **Location:** `eval/results/phase16/phase16_experiments.json`
- **Observed:** `12` calendar, `10` arithmetic, `20` lifecycle, `10` negative, and `4` ambiguity fixtures do not include Devanagari Hindi, `%`-as-modulo traps, small decimal division, quoted meta-translation, or future-tense `"moved to X tomorrow"`. Live `qwen3:1.7b` remains unrun because `/usr/bin/python3` lacks `ollama`.
- **Recommended Remediation:** Expand `run_phase16_experiments.py` with the independent adversarial cases above during Phase 16.1.

---

### `P16-10` — P2: Stubbed Test Suite Note (`195/196`, `0` `ResourceWarning`s)
- **Location:** `tests/test_phase14_writing.py:328`
- **Observed:** Failed only under our generic `"STUB"` `ollama` mock (all other `195/196` tests passed with **`0` `ResourceWarning`s**). Does not represent a Phase 16 regression.

---

## 3. Required Gate Before Phase 17

Remediate **`P16-01`, `P16-02`, `P16-03`, and `P16-04`** (targeted Phase 16.1 patch) and re-run independent probes before approving Phase 17.
