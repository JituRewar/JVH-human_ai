# Before-and-After Comparison & Regression Check

> Only compatible metrics on matching datasets/settings are compared directly. Historical baselines were verified against `MODEL_EVALUATION_REPORT.md`, `ADVANCED_MODEL_EVALUATION_REPORT.md`, and `JVH_COMPLETE_RAG_AUDIT.md`.

| Metric / Benchmark | Previous Baseline | Current Verified | Difference | Verdict |
|---|---:|---:|---|---|
| **PDF Noise — *The Brothers Karamazov*** (watermarks / newline hyphens / tiny) | `657 / 3,686 / 119` | **`0 / 0 / 0`** | `-100%` | **MAJOR WIN** |
| **PDF Noise — *War and Peace*** (watermarks / soft hyphens / tiny) | `1,150 / 6,783 / 210` | **`1 / 0 / 0`** | `-99.9%` to `-100%` | **MAJOR WIN** |
| **`rag_dev` 50-case Hit@1 / MRR** | `91.67% / 0.9583` | **`97.92% / 0.9896`** | `+6.25 pp / +0.0313` | **WIN** |
| **`rag_dev` Entity/Coref Rank-1 (n=12)** | `75.00%` | **`100.00%`** | `+25.00 pp` | **WIN** |
| **Claim-to-Source Support (20-case slice)** | `38.5%` (5/13) | **`68.4%` (13/19)** | `+29.9 pp` | **WIN** |
| **Unsupported Answer Rate (20-case slice)** | `40.0%` | **`25.0%`** | `-15.0 pp` | **WIN** |
| **Phase 02 Trust Suite (36 cases)** | `19/36 (52.8%)` | **`28/36 (77.8%)`** | `+25.0 pp` | **WIN** |
| **Phase 06 Memory Suite (10 tests)** | Unimplemented | **`10/10 PASS`** | New capability | **WIN** |
| **Continuation Source Drift (`CONT-EN` / `CONT-Hinglish`)** | `3/3` / `13×` repeated | **`0` drift (`False`)** | Fixed | **WIN** |
| **Multilingual Retrieval Hit@5 (4 dirs)** | EN-biased `all-minilm` | **`100.0%` all 4 dirs** | Major win | **WIN** |
| **Multilingual `hi_en` Fact Accuracy** | `0/5` HI replies | **`53.3%`** fact (`100%` script) | Still weak | **PARTIAL** |
| **Phase 08 Fact Pass (20-case slice)** | `95.0%` | `90.0%` | **`-5.0 pp`** | **MINOR REGRESSION (`R-DEV-20`)** |
| **Phase 08 False Refusal (20-case slice)** | `0.0%` | `5.0%` | **`+5.0 pp`** | **MINOR REGRESSION** |
| **Live Verification Truncation Rate (51 calls)** | `26` trunc in adv. eval | **`0` truncations** | Fixed | **WIN** |
| **Real-book `WP-03` Hybrid (`bm25_weight=1.2`)** | Rank #1 | Rank #5 | **`-4` ranks** | **REGRESSION (mitigated w/ `0.7`)** |

## Newly Observed Regressions / Persistent Flaws
1. **`HT-02` Hinglish verbatim echo:** Returned user's sentence word-for-word.
2. **`HT-08` stray emoji:** Returned `'You prefer Go. 🐮'` on a plain factual recall turn.
3. **`HT-01` template cliché:** Returned `"That's a beautiful journey..."` despite Phase 04 style instructions.
4. **Latency increase:** `~0.97 s` (bare Phase 0 baseline) → **`2.3–3.3 s` chat / `10–25 s` real-book RAG** (due to larger system prompts, neighbor expansion, and retry guards on CPU).
