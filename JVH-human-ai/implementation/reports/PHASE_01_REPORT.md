# Phase 01 Report — Runtime Model Verification & Safe Baseline

**Date:** `2026-12-30`  
**Phase:** `01` (Runtime model verification, authoritative configuration, controlled baseline experiments)  
**Status:** `IMPLEMENTED_VERIFIED` *(on locally installed `qwen3:1.7b`; 14B/35B comparisons explicitly `BLOCKED_ENV`)*  
**Git HEAD:** `b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (`main`, zero commits/pushes, zero model downloads, zero fine-tuning)  
**Artifacts Referenced:**
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [PHASE_00_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_00_REPORT.md)
- [PHASE_00_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_00_INDEPENDENT_REVIEW.md)
- [JVH_PHASE_01_14B_MIGRATION_AUDIT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/JVH_PHASE_01_14B_MIGRATION_AUDIT.md)
- Experiment raw data: [phase01_experiment_results.json](file:///home/jitendra-rewar/.gemini/antigravity/brain/cd91322f-db7e-427d-87d0-cd032cecc82d/scratch/phase01_experiment_results.json)

---

## 1. Baseline Configuration & Runtime Investigation

Live verification executed directly on this host (`2026-12-30`):

| Dimension | Verified Live Value |
|---|---|
| **CPU** | `13th Gen Intel(R) Core(TM) i7-1360P` (12 cores / 16 threads) |
| **RAM / Swap** | `14Gi` total (`8.6Gi` available pre-load), `4.0Gi` swap (`0B` used) |
| **Ollama Version** | `0.40.26` (`http://localhost:11434`) |
| **Installed Model(s)** | **ONLY `qwen3:1.7b`** (`digest=8f68893c685c`, `1.36 GB` / `1,359,293,444` bytes) |
| **Architecture / Params** | `qwen3`, `2.0B` (1.7B non-embedding), `embedding_length=2048` |
| **Quantization** | `Q4_K_M` |
| **Native Context Length** | `40960` |
| **Capabilities** | `completion`, `tools`, **`thinking` (`levels: false, true`, `default: true`)** |
| **Template / Stops** | Official Go ChatML template (`<|im_start|>`, `<|im_end|>`); injects `/no_think` + empty `<think>\n\n</think>` when `think=False` |
| **Modelfile Default Params** | `temperature=0.6`, `top_k=20`, `top_p=0.95`, `repeat_penalty=1` |
| **License** | `Apache License 2.0` |
| **Active Entrypoints** | CLI (`main.py`), Streamlit (`app.py` → `rag.py`), Eval (`eval/eval_suite.py`) — all now share `jvh.config` → `ConversationalPipeline` |
| **Historical Migration Fixes Already Present at `b1827b7`** | `app.py` SyntaxError resolved; `main.py` single `def main()`; `rag.py` dead code removed; `MODEL_NAME`/`OLLAMA_HOST` imported from `jvh.config` |
| **14B / 35B Comparisons** | **`BLOCKED_ENV`** — `qwen3:14b`, `qwen3.6:35b`, `jvh-35b-2bit:latest`, `llama3:latest` are **not installed** on this host |

---

## 2. Research Findings & Sources

1. **Qwen3 Official Sampling Guidelines** (Alibaba / Hugging Face model cards, retrieved via web search `2026-12-30`):
   - **Non-thinking (Instruct) mode:** `temperature=0.7`, `top_p=0.80`, `top_k=20`, `min_p=0.0`, `repeat_penalty=1.0` (presence penalty optional for repetition, but risks language mixing).
   - **Thinking mode (General / Coding):** `temperature=0.6–1.0`, `top_p=0.95`, `top_k=20`, `repeat_penalty=1.0`. Explicitly advises **against** greedy decoding (`temp=0`) in thinking mode due to reasoning loops.
2. **Ollama Python Client API** (Ollama docs, `ollama==0.6.5` / server `0.40.26`):
   - `think` and `keep_alive` are **top-level** arguments to `client.chat(...)`.
   - `num_ctx`, `num_predict`, `temperature`, `top_p`, `top_k`, `repeat_penalty`, `repeat_last_n` belong in `options={...}`.
   - Passing `think` to a model that does not advertise the `thinking` capability can fail; capability probing via `client.show(model)` prevents conflicting requests.

---

## 3. Controlled Experiments (Live `qwen3:1.7b`, `8f68893c685c`)

Script: [run_phase01_experiments.py](file:///home/jitendra-rewar/.gemini/antigravity/brain/cd91322f-db7e-427d-87d0-cd032cecc82d/scratch/run_phase01_experiments.py)  
Controlled across **10 development prompts** covering: natural greeting, Roman Hinglish emotional, Hindi instruction, bereavement/active listening, multi-turn technical follow-up, grounded book reasoning (`[Page 14]`), writing polarity/double-negation, math reasoning, negative-constraint instruction following, and live-data hallucination/uncertainty.  
**Repeats:** `2` runs per prompt for **A** and **B** (`n=20` each); `2` runs per hard prompt (`P06, P07, P08, P10`) for **C** (`n=8`). Model warmed up prior to timing.

| Metric | Exp A: Baseline (`think=False`, `rep=1.15`, `last_n=64`) | Exp B: Qwen3 Non-Think (`think=False`, `top_p=0.80`, `top_k=20`, `rep=1.0`) | Exp C: Selective Think (`think=True`, `temp=0.6`, `top_p=0.95`, `rep=1.0`, hard 4) |
|---|---|---|---|
| **Calls (`n`)** | `20` | `20` | `8` |
| **Mean Total Latency** | `2,613.8 ms` | `2,205.3 ms` (`-15.6%`) | **`15,800.8 ms`** (`~6–7× slower`) |
| **Median Total Latency** | `1,699.2 ms` | `1,501.3 ms` | `13,535.0 ms` |
| **Max Total Latency** | `7,733.4 ms` | `7,798.7 ms` | `26,761.4 ms` |
| **Mean / Median TTFT** | `169.9 / 118.5 ms` *(r1 cold prefix)* | `41.7 / 42.9 ms` *(warm prefix)* | `173.9 / 144.6 ms` |
| **Mean Throughput** | `30.94 tok/s` (`29.25–34.31`) | `31.64 tok/s` (`29.82–35.65`) | `29.27 tok/s` (`28.32–30.23`) |
| **Mean / Max Words** | `40.4 / 107` | `37.0 / 114` | `49.0 / 74` |
| **Peak RAM / Swap Used** | `8,306.3 MB` / `0.1 MB` | `8,367.6 MB` / `0.1 MB` | `8,734.2 MB` / `0.4 MB` |
| **Stopping Behavior** | `19 stop`, `1 length` (`P03_hindi r2`) | `20 stop`, `0 length` | `8 stop`, `0 length` |
| **Repetition Loops** | `0/20` | `0/20` | `0/8` |
| **Automated Quality Signals** | **`26/28`** | `24/28` | `8/10` (same exact subset score as A) |

### Key Qualitative Findings
1. **Citation Adherence (`P06_book_reasoning`):** Exp A cited `[Page 14]` **2/2** times; Exp B **dropped the citation 0/2** times.
2. **Hindi Script Cleanliness (`P03_hindi`):** Exp B emitted a corrupted replacement token (`जानकाrी`).
3. **Thinking Mode ROI (`P06, P07, P08, P10`):** Exp C (`think=True`) took **`15.8 s` mean (up to `26.8 s`)** vs **`~2.6 s`** for A — **6–7× slower** — with **zero accuracy gain** (`8/10` on both A and C for the 4 hard prompts; `P07` double-negation still failed `2/2` in all three experiments).

---

## 4. Selected Configuration & Justification

| Parameter | Selected Default | Evidence / Justification |
|---|---|---|
| `model_name` (`JVH_MODEL`) | `"qwen3:1.7b"` | Only installed local model (`8f68893c685c`); env-overridable without code edits |
| `ollama_host` (`OLLAMA_HOST`) | `"http://localhost:11434"` | Validated `http(s)://host[:port]` URL |
| `num_ctx` (`JVH_NUM_CTX`) | `4096` | Peak RSS `8.37 GB` / `0.1 MB` swap (leaves `>5.6 GiB` RAM headroom) |
| `think_default` (`JVH_THINK`) | `False` | Exp C was `6–7×` slower with zero accuracy gain on `1.7B` |
| `enable_selective_thinking` | `False` (opt-in) | Capability-gated via `probe_ollama_runtime()`; rejects incompatible models |
| `repeat_penalty` / `repeat_last_n` | `1.15` / `64` | Retained over `1.0`: Exp A scored `26/28` vs Exp B `24/28` and preserved `[Page 14]` citations |
| `top_p` / `top_k` | `None` / `None` (Modelfile defaults) | Configurable via `JVH_TOP_P` / `JVH_TOP_K`; avoids B's citation/Hindi regressions |
| `keep_alive` | `"5m"` | Eliminates cold-start reload overhead between turns without pinning RAM forever |
| `request_timeout_s` | `90.0` | Explicit bounded timeout with friendly failure handling |

---

## 5. Changed Files

- [jvh/config.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/config.py) — Added `RuntimeConfig`, `ModelCapabilities`, `RuntimeConfigError`, `get_runtime_config()`, `validate_ollama_host()`, `validate_runtime_config()`, `build_chat_options()`, `probe_ollama_runtime()`. Retained all existing module-level constants.
- [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) — Wired `RuntimeConfig`, capability-aware `think` resolution, `diagnose_runtime()`, safe `_call_ollama()` error handling (missing model / timeout / unavailable / unsupported think), and runtime provenance in `metrics` (`model`, `num_ctx`, `think`, `done_reason`, `tok_s`).
- [main.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/main.py) — Added lightweight startup diagnostics printing verified digest/quant/ctx/think/host or clear actionable error.
- [rag.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/rag.py) — Wired `_get_pipeline()` to `get_runtime_config()` for CLI/UI/RAG config parity.
- [eval/eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/eval_suite.py) — Added `runtime` provenance dict and `model`/`ollama_host`/`num_ctx`/`think_default` fields to eval output JSON.
- [tests/test_runtime_config.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_runtime_config.py) — Added 6 focused regression tests covering missing model, invalid endpoint, unsupported thinking mode, conflicting config & safe RAM/ctx limits, generation stopping (`length`/`stop`), and runtime config parity.
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md) — Updated Phase 01 and `FEAT-098`/`132`/`133` statuses.

---

## 6. Verification Results (Mocked vs Live Separated)

| Check | Type | Result |
|---|---|---|
| `.venv/bin/python -m compileall -q jvh main.py rag.py eval/eval_suite.py tests` | Static | **PASS** (exit 0) |
| `tests/test_runtime_config.py` | Unit / Mocked | **6/6 OK** (`0.141s`) |
| `tests/test_jvh_pipeline.py` | Unit / Mocked | **18/18 OK** (`0.020s`) |
| `test_profile_memory.py` | Unit (legacy orphaned `memory.py`/`policy.py`) | **13/13 OK** (`0.002s`) |
| `ConversationalPipeline.diagnose_runtime()` | **Live Ollama (`qwen3:1.7b`)** | **`ok=True`**, `digest=8f68893c685c`, `Q4_K_M`, `ctx=4096/40960`, `supports_thinking=True` |
| `respond("Hi")` | **Live Ollama (`qwen3:1.7b`)** | `"Hello! How can I assist you today?"` (`747.0 ms`, `32.42 tok/s`, `done_reason=stop`, `think=False`, `0` warnings) |
| `respond("What is 14 * 7 - 12?")` | Deterministic tool | `"86"` (`mode=deterministic_tool`, `0.1 ms`) |

---

## 7. Remaining Limitations & Phase 02 Readiness

- **14B / 35B Comparisons:** `BLOCKED_ENV` on this host (weights not installed; not downloaded per policy).
- **Double-negation (`P07_writing_polarity`):** Failed `2/2` across all three experiments on `qwen3:1.7b` (addressed in Phase 14 writing contract / future larger-model evaluation).
- **Eval Baseline Wrapper:** `eval/eval_suite.py --mode baseline` still delegates to `ConversationalPipeline` (scheduled for Phase 03).
- **Repo Hygiene & Duplicate Paths:** Empty `README.md`, incomplete `requirements.txt`, missing CI, and `app.py` legacy imports are scoped for **Phase 02**.

### Phase 01 Gate Checklist
- [x] Verified active digest (`8f68893c685c`), architecture (`qwen3`), quantization (`Q4_K_M`), template, context length (`40960`), and thinking support (`true`).
- [x] No stale conflicting hardcoded model settings across CLI, Streamlit, RAG, and eval.
- [x] Single authoritative `RuntimeConfig` with capability-aware validation, startup diagnostics, and safe error handling.
- [x] No runaway generation in smoke tests (`stop` clean, bounded `num_predict`).
- [x] Blocked model comparisons (`14B`, `35B`) explicitly marked `BLOCKED_ENV`.
- [x] Zero model downloads, fine-tuning, tag rewrites, commits, or pushes.

**Readiness for Phase 02:** **`READY`**.

