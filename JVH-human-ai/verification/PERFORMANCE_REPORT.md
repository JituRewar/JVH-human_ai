# Independent Performance & Reliability Report

> Measured sequentially during `verification/run_verification.py` (`28` scenarios, **`51` API calls**, CPU-only Intel Core Ultra 7 155H, `qwen3:1.7b` Q4_K_M).

| Metric | Measured Value | Notes |
|---|---:|---|
| Total API calls executed | **51** | `24` human turns + `22` book A/B + `7` continuation turns (see `metrics_summary.json`) |
| Failed requests | **0 (`0.0%`)** | Rock-solid local Ollama stability |
| Truncated responses (`done_reason == "length"`) | **0 (`0.0%`)** | Down from `26` in Phase 0 adv. eval |
| Avg latency (all recorded calls) | **6.54 s** | Chat turns: **`~1.2–3.3 s`**; Real-book RAG: **`~9.4–25.4 s`** |
| `CONT-EN` total time (5 turns) | **195.78 s** | Heavy prompt + context on CPU |
| `CONT-Hinglish` total time (2 turns) | **49.48 s** | |
| Process RSS (start → end) | **`419.2 MB → 971.5 MB`** | Includes MiniLM + both real-book BM25 indexes |
| Host `MemAvailable` (start → end) | **`8.20 GiB → 4.33 GiB`** | Safe headroom during sequential run |
| Host `SwapFree` (start → end) | **`1.82 GiB → 1.83 GiB`** | Stable (no swap thrashing) |
| Time to first token (TTFT) / Tokens-per-sec | *Unavailable* | `stream=False` used by active `rag.py` |
| PDF cold re-index time (2,299 pp) | *Not re-run* | Preserved existing cache (read-only rule) |
| Real-book profile build (Phase 09) | **`0.46–0.52 s`** | Zero LLM calls |
