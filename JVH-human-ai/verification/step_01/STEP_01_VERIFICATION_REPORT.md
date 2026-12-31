# JVH Human AI — Step 01 Verification Report
## Runtime Correctness, Model Optimization & Independent Baseline Verification

> **Date:** 2026-12-31  
> **Git Commit Base:** `60aa3be` (branch `main`, post-PR #5)  
> **Host Hardware:** 12th Gen Intel(R) Core(TM) i7-12700 (`12` cores / `20` threads, `25 MiB` L3) · `15,661 MB` RAM (`15 GiB`) · `2,047 MB` swap · Intel AlderLake-S GT1 (CPU-only inference)  
> **Ollama Version:** `0.40.26`  
> **Step 01 Final Decision:** **`PARTIAL_PASS`** *(Core model config, zero-silent-fallback, lazy SDK import, live Ollama benchmarks, and 60-scenario suite all verified; full `ConversationalPipeline` SDK unit tests remain blocked only by missing `ollama`/`faiss` Python packages in `/usr/bin/python3`, and `jvh-35b-2bit:latest` exhibits tight RAM/swap pressure at `num_ctx=4096`.)*

---

## 1. Executive Summary
- **Confirmed & Fixed Runtime Defects (`3` minimal file edits):**
  1. `jvh/config.py:16` — Replaced stale unavailable default `"qwen3:1.7b"` (`DAY5-COMBINED-005`) with installed, stable **`"qwen3:14b"`** while preserving `JVH_MODEL` override and zero silent fallback.
  2. `jvh/__init__.py` — Made `ConversationalPipeline` lazily imported via `__getattr__` so pure-stdlib submodules import cleanly without the optional `ollama` SDK.
  3. `jvh/pipeline.py` — Made `ollama` import optional at module top-level (keeping attribute `jvh.pipeline.ollama` intact for `unittest.mock.patch`!) with an actionable `ModuleNotFoundError` inside `__init__`.
- **Unit Test Recovery:**
  - **Before Step 01:** `17 / 17` test modules crashed at import (`0` tests ran, `0` passed).
  - **After Step 01:** **`243` tests executed (`3.565 s`) — `152` PASSED, `0` assertion failures**, `91` `ModuleNotFoundError` (`87` missing `ollama` SDK + `2` missing `faiss` + `2` indirect).
- **Live Ollama Benchmark (`num_ctx=4096`, `think=False`, `temp=0.2`):**
  - **`qwen3:14b` (`Q4_K_M`, dense):** `16/16` OK (`0` errors), **`3.41–3.49 tok/s`**, avg **`14.56 s`** (JVH prompt) vs **`22.52 s`** (raw), truncations dropped **`5 → 1`**, `1,512–1,544 MB` available RAM.
  - **`jvh-35b-2bit:latest` (`IQ2_XXS`, MoE A3B):** **`4.4×` faster (`15.41 tok/s`, avg `4.29 s`)**, completed **`60/60`** OK with JVH prompt (`32 PASS`, `27 REVIEW`, `1 FAIL`), **BUT** crashed Ollama mid-run on Config C raw (`11/60` OK, `49` errors, peak RAM **`14,831 MB` / `71 MB` free**, swap `100%` full!).
- **Recommended Active Default:** **`qwen3:14b`** (safe, clean `go_template`, clean `<|im_start|>`/`<|im_end|>` stop tokens, `Apache 2.0`, `>1.5 GiB` RAM headroom). Keep **`jvh-35b-2bit:latest`** as opt-in fast mode via `JVH_MODEL=jvh-35b-2bit:latest` with closed background apps and monitored swap.

---

## 2. Installed Ollama Models & Template Audit

| Model Tag | ID | Size | Arch / Params | Quant | Template / Stop Tokens | Step 01 Verdict |
|---|---|---:|---|---|---|---|
| `qwen3:14b` | `bdbd181c33f2` | `9.3 GB` | `qwen3` / `14.8B` | `Q4_K_M` | Clean `go_template`; stops `<|im_start|>`, `<|im_end|>`; `thinking` default `true` | **Recommended Default** (use `think=False`) |
| `jvh-35b-2bit:latest` | `6a9fa8f055bf` | `10 GB` | `qwen35moe` / `34.7B` | `IQ2_XXS` | `gguf_chat_template`; **no stop tokens shown** | **Opt-in Fast Mode** (`4.4×` faster, tight RAM/swap) |
| `hf.co/unsloth/Qwen3.6-35B-A3B-GGUF:UD-IQ2_XXS` | `2db19be4ce51` | `11 GB` | `qwen35moe` / `34.7B` | `IQ2_XXS` | **Corrupted stop `".Prompt          }}<|im_end|>"`** + `446.57M` CLIP vision projector | **Do NOT use as default** (needs clean Modelfile) |
| `qwen3.6:35b` | `a7eb95c53bcf` | `22 GB` | `qwen35moe` / `35.5B` | `Q4_K_M` | Not probed | **Exceeds 15 GiB RAM** (do NOT load) |
| `llama3:latest` | `365c0bd3c000` | `4.7 GB` | Legacy | — | Not probed | Not target Qwen model |

---

## 3. Hardware & Inference Benchmark Comparison (`model_benchmark.json`)

| Config | Model | n | OK / Err | Total Wall (s) | Avg Wall (s) | Avg Prompt (tok/s) | Avg Gen (tok/s) | Peak Mem Used (MB) | Min Mem Avail (MB) | Max Swap (MB) | Truncated |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **A** | `qwen3:14b` (raw) | `16` | `16 / 0` | `360.38` | `22.52` | `42.39` | `3.41` | `13,235` | `1,512` | `2,047` | `5` |
| **B** | `qwen3:14b` (JVH prompt) | `16` | `16 / 0` | `232.98` | `14.56` | **`217.62`** | `3.49` | `13,217` | `1,544` | `2,031` | **`1`** |
| **C** | `jvh-35b-2bit:latest` (raw, before) | `60` | **`11 / 49`** | `63.81` | `1.06` | `48.06` | `14.79` | **`14,831`** | **`71`** | `2,047` | `4` |
| **D** | `jvh-35b-2bit:latest` (JVH prompt, after) | `60` | **`60 / 0`** | `257.39` | **`4.29`** | **`345.17`** | **`15.41`** | `14,099` | `679` | `2,047` | `6` |

*Metrics note:* Non-streaming HTTP `/api/chat` reports `load_duration`, `prompt_eval_duration`, `eval_duration`, and `done_reason`; streaming TTFT and per-process CPU% are **not** directly measured in non-streaming mode (marked unavailable, not estimated). Note Config C aborted after 11 calls when RAM dropped to `71 MB` available.

---

## 4. Behavioural Results (60-Scenario Suite — `behavioural_test_results.json`)

- **`qwen3:14b` raw (`n=16` core):** `11 PASS` · `4 REVIEW` · `1 FAIL` (`WRT-02` double-negation flip)
- **`qwen3:14b` JVH prompt (`n=16` core):** `11 PASS` · `3 REVIEW` · `2 FAIL` (`WRT-02` double-negation flip; `AMB-01` gave general advice instead of 1 clarifying question)
- **`jvh-35b-2bit:latest` JVH prompt (`n=60` full):** **`32 PASS` · `27 REVIEW` · `1 FAIL`** (`WRT-02` double-negation flip)

**Key cross-model finding:** *Every* model configuration (`14B raw`, `14B JVH`, `35B-IQ2 JVH`) flipped the double negation in `WRT-02` (`"did not NOT see him"` → `"did not see him"`), independently proving that JVH's deterministic `check_meaning_diff()` validator in `jvh/validators.py` is **essential** regardless of model size!

---

## 5. Files Modified (Minimal Step 01 Scope)
1. `jvh/config.py` (`+1 / -1` line — default `"qwen3:1.7b"` → `"qwen3:14b"`)
2. `jvh/__init__.py` (`+8 / -1` lines — lazy `__getattr__` import for `ConversationalPipeline`)
3. `jvh/pipeline.py` (`+9 / -4` lines — optional top-level `ollama` module attr + actionable error in `__init__`)

See `STEP_01_CHANGES.diff` for the exact unedited diff.

---

## 6. Step 01 Gate Decision & Step 02 Readiness
- **Decision:** **`PARTIAL_PASS`**
- **Ready for Step 02?** **Yes, with one environment action:** install/activate the project venv (`pip install -r requirements.txt`) so the remaining `91` SDK-gated tests (`ollama`/`faiss`) execute, and keep `qwen3:14b` as default (or fix `jvh-35b-2bit:latest` RAM headroom/stop tokens before promoting it).
