# Phase 01 Independent Review — Runtime Model Verification & Safe Baseline

**Reviewer Role:** Independent Senior LLM Systems Engineer & Code Reviewer  
**Date:** `2026-12-30`  
**Phase Reviewed:** `01` (claimed `IMPLEMENTED_VERIFIED` in `PHASE_01_REPORT.md` and `JVH_IMPLEMENTATION_TRACKER.md`)  
**Git HEAD:** `b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`main`, scoped uncommitted Phase 01 diff across 5 tracked files + untracked `tests/test_runtime_config.py`, `implementation/`, `JVH_Phase_Wise_Implementation_Prompts.md`)  
**Constraints Respected:** Read-only code review + independent tests/bounded smoke checks only. Zero application source edits, zero model downloads, zero training, zero commits/pushes, Phase 02 not started.

## Final Decision

**`APPROVED_WITH_MINOR_FOLLOWUPS`**

Phase 01's core runtime verification, authoritative `RuntimeConfig`, capability probing, safe error handling, and honest `BLOCKED_ENV` marking for unavailable `14B`/`35B` models are **independently verified** and sufficient to unblock **Phase 02**. There are **0 P0 blockers**. However, there are **5 P1** and **6 P2** findings—primarily around experimental comparability/rigor, minor validation gaps in `ConversationalPipeline.__init__`, missing digest provenance in `eval`/`respond`, an unused `enable_selective_thinking` flag, and ephemeral scratch storage for experiment raw results—that should be tracked and addressed in follow-ups (Phase 02/03/10/14/23) without reopening or bloating Phase 01.

---

## 1. Independent Verification Matrix (Items 1–10)

| # | Verification Area | Verdict | Evidence |
|---|---|---|---|
| **1** | Model configuration consistency across CLI, Streamlit, RAG, and evaluation | **PASS** *(minor caveat)* | `main.py:34-35`, `rag.py:371-378` (used by `app.py`), and `eval/eval_suite.py:618-627` all read `get_runtime_config()`. No conflicting hardcoded model names remain. Caveats: `rag.py:21` keeps unused `MODEL_NAME, OLLAMA_HOST` imports; `eval/eval_suite.py` reads `get_runtime_config()` at the *end* of `run_eval()` instead of from the `pipe` instance; `app.py` still calls legacy routing/memory wrappers (`route_message`, `SessionMemory`, `ContinuationState`) which `rag.py` ignores (scheduled for **Phase 02**). |
| **2** | Model digest, quantization, and capability detection | **PASS** | Independent `ollama list` + `ollama show qwen3:1.7b` confirmed: `digest=8f68893c685c`, `architecture=qwen3`, `parameters=2.0B`, `quantization=Q4_K_M`, `context_length=40960`, `capabilities=[completion, tools, thinking]`, `thinking default=true`, `stops=["<|im_start|>", "<|im_end|>"]`, `Apache License 2.0`. `ConversationalPipeline.diagnose_runtime()` matched all fields live. Minor note: `thinking_default` uses substring heuristic `".Think" in modelfile_text` (`jvh/config.py:330`), which works on Qwen3's Go template but is brittle for arbitrary Modelfiles. |
| **3** | Runtime configuration validation and environment overrides | **PARTIAL (P1)** | `get_runtime_config()` honors `OLLAMA_HOST`, `JVH_MODEL`, `JVH_TIMEOUT_S`, `JVH_KEEP_ALIVE`, `JVH_NUM_CTX`, `JVH_REPEAT_PENALTY`, `JVH_REPEAT_LAST_N`, `JVH_TOP_P`, `JVH_TOP_K`, `JVH_THINK`, `JVH_SELECTIVE_THINK`. `validate_runtime_config()` catches bad host, ctx bounds, negative timeout, invalid `repeat_penalty`, `top_p`, `top_k`, missing model, unsupported `think`. **Gap:** `ConversationalPipeline.__init__` (`jvh/pipeline.py:114-141`) only calls `validate_ollama_host()`, silently accepting invalid `num_ctx=99999`, `repeat_penalty=0.0`, `request_timeout_s=-5.0` (verified live). Also `_parse_bool_env("JVH_THINK", False)` silently coerces unknown strings like `"maybe"` to `False`. |
| **4** | Timeout, unavailable endpoint, and missing model handling | **PASS** *(test gap)* | `_call_ollama()` (`jvh/pipeline.py:293-301`) maps `model_not_found`, `timeout`, `unsupported_think_mode`, and `ollama_unavailable` to safe user-facing messages and `done_reason="error"`. Live smoke check to `http://127.0.0.1:1` returned clean `ollama_unavailable` message. **Gap:** unit tests cover `model_not_found`, but **not** `timeout` or `ollama_unavailable`. |
| **5** | Unsupported thinking-mode handling | **PASS** *(minor gap)* | When `self._capabilities` is populated with `supports_thinking=False`: `think=True` raises `RuntimeConfigError`, and `think=False` omits `think` from `client.chat()` kwargs (verified in `tests/test_runtime_config.py`). **Gap:** when `self._capabilities is None` (default before `diagnose_runtime()`), `think=True` is forwarded to Ollama and only caught after the server returns an error string. |
| **6** | Whether reported experiments support selecting Configuration A | **PARTIAL (P1)** | Selecting `think_default=False` over `think=True` (Exp C) is **strongly supported**: Exp C was `~5.2×` slower on the hard subset (`15,800.8 ms` vs `3,035.3 ms` mean) with identical hard-subset signal count (`8/10` vs `8/10`). Selecting `repeat_penalty=1.15` (Exp A) over `1.0` (Exp B) is **weakly supported as a conservative keep-default**, **not** proven superior: Exp A vs B changed **4 parameters simultaneously** (`temperature`, `top_p`, `top_k`, `repeat_penalty`), used `n=2`, and scored `26/28` vs `24/28` using weighted heuristic signals. |
| **7** | Whether all reported tests actually passed and exercise active runtime paths | **PASS** *(with noted caveats)* | Independently executed `compileall` (including `app.py`) → PASS, and all **37/37 unit tests PASS** (`0.270s`): `tests/test_runtime_config.py` (6/6), `tests/test_jvh_pipeline.py` (18/18), `test_profile_memory.py` (13/13 — legacy orphaned `memory.py`/`policy.py`). Caveats: `test_runtime_configuration_parity` emits `ResourceWarning: unclosed database` (SQLite handles not closed), and does not assert parity on `main.py` or `eval/eval_suite.py`. |
| **8** | Whether performance and quality comparisons use appropriate denominators and comparable conditions | **FAIL / PARTIAL (P1)** | Numbers in `PHASE_01_REPORT.md` match raw JSON arithmetic **exactly** (independently recomputed below), **but** comparison conditions are flawed: (a) **TTFT cold-prefix skew** (`169.9 ms` A vs `41.7 ms` B because A ran first per prompt), (b) **multiple confounded variables** between A and B, (c) **signal-level denominators (`26/28`)** double-count prompts with 2 signals vs 1 signal, (d) **truncated/incoherent outputs scored PASS** (`P03_hindi` r2 truncated at `length` yet `devanagari=True`; `P02_hinglish` echoed user prompt / broken grammar yet `hinglish=True`), and (e) `n=2` repeats vs Master Execution Contract minimum of `3`. |
| **9** | New bugs, regressions, or architectural inconsistencies introduced by Phase 01 | **PASS** *(minor items)* | No functional regressions found. Minor issues introduced: (a) `enable_selective_thinking` (`JVH_SELECTIVE_THINK`) is parsed and validated in `jvh/config.py` but **never consumed** in `jvh/pipeline.py` (dead config flag); (b) `rag.py:21` retains unused `MODEL_NAME, OLLAMA_HOST`; (c) `phase01_experiment_results.json` lives in an ephemeral scratch dir outside the repo; (d) `eval/eval_suite.py` and `respond()` omit `digest` and `quantization` from runtime provenance. |
| **10** | Whether Phase 02 dependencies are satisfied | **PASS** | Single authoritative `RuntimeConfig`, live-verified local model/digest (`qwen3:1.7b`, `8f68893c685c`), safe stopping/error behavior, clean `compileall` and 37/37 passing tests, and explicit `BLOCKED_ENV` status for `14B`/`35B` fully satisfy Phase 02 entry dependencies. |

---

## 2. Independent Arithmetic Check of `phase01_experiment_results.json`

Independently recomputed from `/home/jitendra-rewar/.gemini/antigravity/brain/cd91322f-db7e-427d-87d0-cd032cecc82d/scratch/phase01_experiment_results.json`:

| Experiment | `n` | Mean / Med / Max Latency (ms) | Mean / Med TTFT (ms) | Mean tok/s | Signal Checks | Stops | Peak RAM / Swap (MB) |
|---|---:|---:|---:|---:|---:|---|---:|
| `A_baseline` (all 10) | 20 | `2613.8` / `1699.2` / `7733.4` | `169.9` / `118.5` | `30.94` | `26/28` | `stop:19, length:1` | `8306.3` / `0.1` |
| `B_optimized` (all 10) | 20 | `2205.3` / `1501.3` / `7798.7` | `41.7` / `42.9` | `31.64` | `24/28` | `stop:20` | `8367.6` / `0.1` |
| `C_thinking` (hard 4) | 8 | `15800.8` / `13535.0` / `26761.4` | `173.9` / `144.6` | `29.27` | `8/10` | `stop:8` | `8734.2` / `0.4` |
| **Hard-4 apples-to-apples** `A_baseline` | 8 | `3035.3` | `191.5` | — | **`8/10`** | — | — |
| **Hard-4 apples-to-apples** `B_optimized` | 8 | `2660.7` | `42.2` | — | `6/10` | — | — |
| **Hard-4 apples-to-apples** `C_thinking` | 8 | `15800.8` | `173.9` | — | **`8/10`** | — | — |

All reported numbers in `PHASE_01_REPORT.md` match raw data accurately.

---

## 3. Deep-Dive Investigation of Remaining Failures & Future-Phase Routing

Without expanding Phase 01 scope, the three investigated items are routed as follows:

1. **Double-negation failure (`P07_writing_polarity`: `"I did not NOT read the report yesterday."`):**
   - Failed `2/2` in **all three** experiments (`A`, `B`, `C`), outputting `"I did not read the report yesterday."` even with `think=True` (`1,185–1,461` thinking chars).
   - **Important distinction:** `jvh/validators.py:check_meaning_diff()` was tested live and **already detects this flip** (`['negation_polarity_changed']`). The experiment script bypassed `ConversationalPipeline` and called `ollama.Client.chat()` directly.
   - **Root cause:** `qwen3:1.7b` model prior + copy-edit normalization bias; retrying without an explicit meaning-preserving repair loop or stronger model may not resolve it reliably.
   - **Future Phase:** **Phase 14** (Writing Intelligence & minimal-edit contract with deterministic diff + repair) and **Phase 25 / 14B re-test** (when `qwen3:14b` or larger weights are available).

2. **Hindi script corruption & fluency (`P03_hindi`):**
   - In `B_optimized` r1, `qwen3:1.7b` emitted a genuine Unicode replacement character `U+FFFD` mid-word: `जानकाrी`.
   - In `A_baseline` r2, generation hit `done_reason: "length"` and truncated mid-word (`"अपने बच"`), yet the heuristic signal grader still scored `devanagari: True`.
   - Across both A and B, Hindi prose showed grammatical awkwardness (`"प्रमुख फायदा"`, `"इसका आवश्यकता नहीं होता"`).
   - **Root cause:** Subword tokenization / multilingual capacity limitation of `qwen3:1.7b` on Devanagari, compounded by weak automated signal grading.
   - **Future Phase:** **Phase 03** (fail-closed semantic/truncation-aware grading; never mark `length`-truncated or `U+FFFD` outputs as PASS) and **Phase 10** (Hindi/Hinglish fluency, script-integrity check for `U+FFFD`, and native human evaluation).

3. **Limited experimental sample size (`n=2`) & confounded A/B design:**
   - Only `10` prompts × `2` repeats were run (below the Master Execution Contract minimum of `3` repeats on stochastic slices).
   - Exp A vs B varied `temperature`, `top_p`, and `repeat_penalty` together rather than one variable at a time, and did not isolate KV-cache warm-prefix TTFT bias.
   - **Future Phase:** **Phase 03** (reproducible versioned eval runner with `>=3` repeats, single-variable ablations, prompt-level denominators, and model digest provenance) and **Phase 24** (controlled CPU/RAM/TTFT benchmark protocol).

---

## 4. Findings Classified by Severity

### P0 — Blockers
*None.*

### P1 — Important Follow-Ups
1. **`P1-01` — Confounded Exp A vs B & TTFT cache skew** (`run_phase01_experiments.py`): Exp A vs B changed 4 parameters simultaneously (`temp`, `top_p`, `top_k`, `repeat_penalty`), ran with `n=2`, and mixed cold-prefix TTFT (`A` r1) with warm-prefix TTFT (`A` r2 / `B`). *Action:* Re-run single-variable ablations (`repeat_penalty` alone, `top_p` alone) with `n>=3` in **Phase 03 / Phase 24**.
2. **`P1-02` — Heuristic signal grader false-PASS on truncated/garbled Hindi & echoed Hinglish** (`run_phase01_experiments.py`): `P03_hindi` r2 (`done_reason="length"`) and `P02_hinglish` (echo/garbled grammar) passed heuristic checks; `26/28` mixes 1-signal and 2-signal prompts. *Action:* Enforce `done_reason != "length"`, `"\ufffd" not in content`, and prompt-level denominators in **Phase 03 / Phase 10**.
3. **`P1-03` — `ConversationalPipeline.__init__` skips `validate_runtime_config()`** (`jvh/pipeline.py:114-141`): Invalid `num_ctx=99999`, `repeat_penalty=0.0`, `request_timeout_s=-5.0` are accepted silently at construction time. *Action:* Call `validate_runtime_config(self.config)` in `__init__` (raising `RuntimeConfigError` on static config errors) in **Phase 02**.
4. **`P1-04` — Missing `digest` & `quantization` in runtime/eval provenance** (`eval/eval_suite.py:618-637`, `jvh/pipeline.py:576-585`): Only `model` tag string is recorded; tag mutability makes historical comparisons ambiguous. Also `eval_suite.py` reads `get_runtime_config()` at the end of `run_eval()` instead of from the active `pipe`. *Action:* Record `digest` and `quantization` in **Phase 03** (and **Phase 23** telemetry).
5. **`P1-05` — Uncommitted/ephemeral experiment artifact path** (`PHASE_01_REPORT.md:12`): Links to `/home/jitendra-rewar/.gemini/antigravity/brain/cd91322f-.../scratch/phase01_experiment_results.json`, outside the repository. *Action:* Archive reproducible Phase 01 raw results and script inside `implementation/artifacts/` (or `eval/`) in **Phase 02/03**.

### P2 — Minor Improvements & Hygiene
1. **`P2-01` — Dead config flag `enable_selective_thinking`** (`jvh/config.py:102,143,216`): Parsed from `JVH_SELECTIVE_THINK` and warned about during validation, but never wired into `jvh/pipeline.py`. Wire or remove during **Phase 02**.
2. **`P2-02` — Missing unit tests for `timeout`, `ollama_unavailable`, and env overrides** (`tests/test_runtime_config.py`): Only `model_not_found` and `unsupported_think` are unit-tested; `timeout`/`unavailable` rely on manual smoke checks. Add mocked tests in **Phase 02**.
3. **`P2-03` — Unclosed SQLite connections (`ResourceWarning`)** in `tests/test_runtime_config.py::test_runtime_configuration_parity` (via `rag._get_pipeline()` / `MemoryStore`). Close DB cleanly in **Phase 05** (or test fixture).
4. **`P2-04` — Unused imports in `rag.py:21`**: `from jvh.config import MODEL_NAME, OLLAMA_HOST` is no longer used after switching to `get_runtime_config()`. Clean up in **Phase 02**.
5. **`P2-05` — Silent coercion in `_parse_bool_env()`** (`jvh/config.py:121-125`): Invalid values like `JVH_THINK=maybe` silently default to `False` instead of warning or raising. Harden in **Phase 02**.
6. **`P2-06` — Proactive `think=True` check skipped when `self._capabilities is None`** (`jvh/pipeline.py:258-264`): Acceptable lazy behavior, and safely caught post-call by server error parsing, but worth documenting or probing when `think=True` is explicitly requested.

---

## 5. Independent Commands & Live Smoke Results Executed

| Check | Result |
|---|---|
| `git status`, `git log -n 10 --oneline`, `git diff` | Confirmed HEAD `b1827b7`, scoped Phase 01 changes only (`5` modified files + `tests/test_runtime_config.py`) |
| `ollama list` / `ollama show qwen3:1.7b` / `free -h` | Confirmed `qwen3:1.7b` (`8f68893c685c`, `Q4_K_M`, `2.0B`, `40960` ctx, `thinking` default `true`, Apache 2.0); `14Gi` RAM (`4.0Gi` available during review due to host apps; `315Mi` swap used) |
| `.venv/bin/python -m compileall -q jvh main.py rag.py eval/eval_suite.py tests app.py` | **PASS** (exit 0) |
| `.venv/bin/python -m unittest tests/test_runtime_config.py tests/test_jvh_pipeline.py test_profile_memory.py -v` | **37/37 OK** (`0.270s`, `ResourceWarning` noted in `P2-03`) |
| Live `ConversationalPipeline().diagnose_runtime()` | `ok=True`, `digest=8f68893c685c`, `Q4_K_M`, `ctx=4096/40960`, `supports_thinking=True` |
| Live `respond("Hi")` | `"Hello! I'm JVH, here to help whenever you need."` (`608.7 ms`, `31.09 tok/s`, `done_reason=stop`, `think=False`, `warnings=[]`) |
| Live `respond("What is 14 * 7 - 12?")` | `'86'` (`mode=deterministic_tool`, `0.1 ms`) |
| Live `check_meaning_diff("I did not NOT read...", "I did not read...")` | `['negation_polarity_changed']` (validator works when invoked via pipeline) |
| Live unreachable host (`http://127.0.0.1:1`) | Clean user message, `done_reason=error`, `warnings=['ollama_unavailable:...']` |
| Live invalid `RuntimeConfig(num_ctx=99999, ...)` | Accepted silently by `__init__` (logged as **`P1-03`**) |
| Experiment JSON independent recomputation | Exact numeric match with `PHASE_01_REPORT.md` (methodology caveats logged as **`P1-01`**, **`P1-02`**) |

---

## 6. Readiness Statement

- **Phase 01 Status:** Verified with minor follow-ups (`APPROVED_WITH_MINOR_FOLLOWUPS`).
- **Phase 02:** **Cleared to start** (unify single pipeline, clean `app.py`/`rag.py` legacy wrappers, complete `requirements.txt`/README/`.gitignore`/CI, and fold in `P1-03`, `P2-01`, `P2-02`, `P2-04`, `P2-05`).
- **14B/35B Benchmarks & Fine-Tuning:** Remain honestly **`BLOCKED_ENV`** / **`BLOCKED_DATA`**.

