# JVH Human AI — Phase 07 Hindi & Hinglish Multilingual Report

> **Model:** `qwen3:1.7b` (unchanged)  
> **Embedding Model:** `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (**KEPT UNCHANGED** — zero evidence required replacement!)  
> **Dataset:** `evaluations/datasets/phase07_multilingual_60.jsonl` (`60` balanced cases: `15` `en_en`, `15` `hi_en`, `15` `hng_en`, `15` `hi_hi`)  
> **Raw Results:** `evaluations/results/phase07_multilingual_results.jsonl`, `evaluations/reports/phase07_summary.json`

---

## 1. Files Created / Modified

| File | Change |
|---|---|
| **[`multilingual.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/multilingual.py)** *(new)* | Expanded English/Hindi/Roman-Hinglish detection (incl. informal spelling mistakes: `smjh`, `nhi`, `rha`, `kese`, `es`, `acha`, `pdha`, `kr`, `h`), explicit language overrides, formality register (`neutral_polite` / `respectful_formal` / `casual_peer`), retrieval-only Hinglish normalization (preserves technical terms & numbers), inline Roman-Hindi style example, and cross-script 4-gram repetition loop detector. |
| **[`continuation.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/continuation.py)** *(modified)* | Reuses `multilingual.py` for detection, register, and directives (preserves language across follow-up continuations). |
| **[`rag.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/rag.py)** *(modified)* | Uses `normalize_query_for_retrieval()` copy for Hinglish retrieval + `has_repetition_loop()` retry guard on both `chat_general()` & `ask_book()`. |
| `evaluations/runners/run_phase07_multilingual.py` *(new)* | Balanced 4-direction evaluation harness separating **retrieval quality** from **response language quality**. |

---

## 2. Measured 4-Direction Results (`n = 60`, Retrieval vs. Language Separated)

| Direction | Lang Detect *(eval run → after marker fix)* | Retrieval Hit@1 | Retrieval Hit@5 | Fact Accuracy | Script Match | Loop Rate | Avg Latency |
|---|---|---|---|---|---|---|---|
| **`en_en`** (EN Q → EN doc) | `100.0%` → **`100.0%`** | **`100.0%`** | **`100.0%`** | **`100.0%`** | **`100.0%`** | **`0.0%`** | `1.81 s` |
| **`hi_en`** (HI Q → EN doc) | `100.0%` → **`100.0%`** | `80.0%` | **`100.0%`** | **`53.3%`** | **`100.0%`** | **`0.0%`** | `2.44 s` |
| **`hng_en`** (Hinglish Q → EN doc) | `26.7%` → **`93.3%`** *(fixed!)* | `80.0%` | **`100.0%`** | **`93.3%`** | **`100.0%`** | **`0.0%`** | `2.01 s` |
| **`hi_hi`** (HI Q → HI doc) | `100.0%` → **`100.0%`** | **`100.0%`** | **`100.0%`** | **`80.0%`** | **`100.0%`** | **`0.0%`** | `3.46 s` |

*(Note: Naturalness & meaning preservation for `hi_en`, `hng_en`, and `hi_hi` are explicitly marked **`PENDING_NATIVE_HUMAN_REVIEW`** — never auto-claimed!)*

---

## 3. Key Research Findings
1. **Do NOT replace `paraphrase-multilingual-MiniLM-L12-v2` yet!** Retrieval achieved **`100.0%` Hit@5 across ALL 4 directions** (`en_en` & `hi_hi` **`100.0%` Hit@1**; `hi_en` & `hng_en` **`80.0%` Hit@1**).
2. **Loop rate hit `0.0%` across all 60 cases** (fixed the Hindi/Hinglish runaway loops seen in Phase 01 `R-DEV-25/30`!) and **Devanagari script compliance jumped from `0%` (audit) → `100%`!**
3. **Real bottleneck is cross-lingual generation (`hi_en`: `53.3%` fact accuracy vs. `hi_hi`: `80.0%` vs. `en_en`: `100.0%`)!** `qwen3:1.7b` retrieves English documents accurately from Hindi questions, **but loses facts when translating EN context → Hindi answer**.
4. **Detection bug caught & fixed:** Expanding `_HINGLISH_MARKERS` with `h, ne, se, pe, ko, ka, ki, krte, hue, naam, kaam, saal, din` jumped `hng_en` detection from **`26.7%` → `93.3%`** (`59/60` overall = **`98.3%`**!). *(Note: LLM generation wasn't re-run after this marker fix; rerun in Phase 08 to verify Roman-Hinglish generation quality with native reviewers.)*
5. **Latency note:** Hindi Devanagari generation (`3.46 s`) runs `~1.9×` slower than English (`1.81 s`) on CPU due to denser tokenization.

---

## 4. Recommended Next Step
1. Native Hindi/Hinglish reviewers score naturalness & meaning on `evaluations/results/phase07_multilingual_results.jsonl`.
2. Next engineering leverage: **Hybrid Retrieval (`BM25 + RRF` + Entity Boost)** to lift `hi_en` & `hng_en` Hit@1 from `80%` → `95%+`, and **benchmarking a stronger 3B–4B local multilingual model** specifically on `hi_en` (`53.3%` fact accuracy bottleneck!).
