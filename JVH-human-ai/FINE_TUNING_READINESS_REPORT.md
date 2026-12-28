# PHASE 11 — Fine-Tuning Readiness Report

> **Project:** JVH Human AI  
> **Training Launched?** **NO**  
> **New Models Downloaded?** **NO**  
> **Final Decision:** **`NO-GO` (Do NOT launch fine-tuning yet.)**

---

## 1. Executive Decision: **`NO-GO`**

Launching fine-tuning right now would fail on **four independent, measured gates**:

| Gate | Requirement | Actual Measured Status | Pass? |
|---|---|---|---|
| **1. Human-reviewed dataset** | ≥ 500–1,000 human-approved, PII-clean, licensed records in `datasets/reviewed/` | **`0` records** (`approved_empty.jsonl` is 0 bytes; `validation_summary.json` reports `"training_ready": false`) | **FAIL** |
| **2. Hardware feasibility** | GPU or ample free RAM for training | **NO NVIDIA GPU** (CPU-only); `14 GiB` RAM (**`2.9 GiB` available** right now, swap **`4.0/4.0 GiB` full**), `36 GiB` free disk | **FAIL** |
| **3. Non-training bugs cleared** | Solve cheap app/prompt/retrieval bugs first | Open non-training bugs remain: `BI-01` (opening chapter boost), `P2-06` (calendar date validator), `R-DEV-20` (missing `[Page X]`), `WC-03` (Hinglish prompt leak) | **FAIL** |
| **4. Stronger base model tested** | Compare `qwen3:1.7b` vs a 3B–4B multilingual model before spending compute on training | Only `qwen3:1.7b` (`1.4 GB`) and `all-minilm:latest` (`45 MB`) are installed in Ollama — **no larger generator tested yet** | **FAIL** |

> **Core conclusion:** Fine-tuning is **NOT** the right next step simply because `qwen3:1.7b` still has failures. Several remaining failures are pure **Python/retrieval bugs** (fixable in hours), and the model-level ones (`hi_en: 53.3%`, `E-17` Hinglish grief, `P2-25` double negation) should **first** be tested against a stronger base model **once** reviewed data exists.

---

## 2. Classification of Every Remaining Confirmed Failure (9 Layers)

| Layer | Confirmed Failure(s) | Evidence Source | Fine-Tuning Needed? | Better First Fix |
|---|---|---|---|---|
| **1. Application bug** | `P2-06` (impossible date e.g. Feb 30), `R-DEV-20` (citation tag omitted on conflict), `BI-04` verifier false `0.0` | Phase 02, 08, 09 | **No** | Deterministic Python `datetime` validator + prompt citation check + multi-sentence verifier |
| **2. Prompt design failure** | `WC-03` (Writing Coach switched Hinglish → English and asked 2 questions), `E-02` (English fallback on Roman Hinglish) | Phase 05, 09 | **No** | Stronger recency language directive + explicit 1-question check in `writing_coach` mode |
| **3. Retrieval failure** | `BI-01` (*War and Peace* opening scene missed p.4 → got p.362), `BI-06` (potato search missed p.730), `WP-03` regression at `bm25_weight=1.2` | Phase 08, 09 | **No** | Opening-chapter (`page <= 15`) metadata boost + keep balanced `bm25_weight=0.7` |
| **4. Memory management failure** | `P2-23` (indirect application of updated name `KavyaAI`) — note direct Phase 06 memory suite passed `10/10` | Phase 02, 06 | **No** | Keep injecting active corrected facts directly inside recency system block |
| **5. Context limitation** | Whole-book queries (2,299 pp *War and Peace*), `R-DEV-03` cross-entity contamination when *AetherLeaf* + *AetherLight* share top-K context (`Oracle_Gold = PASS`, `Exp_E = FAIL`) | Phase 08, 09 | **No (architecture)** | Strict entity isolation/filtering + hierarchical chapter summaries (map-reduce) |
| **6. Model reasoning limitation** | `P2-25` (double-negation meaning flip), `BI-05` (nested storyteller *Grushenka* vs *Matryona*) | Phase 02, 09 | **Maybe / Stronger model** | Negation-polarity diff guard first; test 3B–4B model before training |
| **7. Language capability limitation** | **`hi_en` cross-lingual fact accuracy `53.3%`** vs `hi_hi` `80.0%` vs `en_en` `100.0%` (`paraphrase-multilingual-MiniLM-L12-v2` already got `100%` Hit@5!) | Phase 07 | **Stronger model first, then SFT/DPO** | Benchmark a 3B–4B multilingual model on `hi_en` + collect native Hindi/Hinglish pairs |
| **8. Behavioral preference limitation** | **`P2-30` / `E-17` (Hinglish grief safety — `"light-hearted meme" + 🌟`)**, **`P2-15` / `P2-16` (engineering sycophancy — deleting tests)** | Phase 02, 05 | **Yes (DPO/SFT — best FT fit!)** | Requires **human-reviewed DPO pairs** + stronger alignment |
| **9. Missing evaluation coverage** | Native human review pending for `phase04` (50 A/B), `phase05` (20 emotional), `phase07` (60 multilingual); *Crime and Punishment* not on disk; locked `heldout_test` (`chat` + `rag`) not yet executed | Phase 04, 05, 07, 09, Dataset | **No** | Complete human reviews & run locked held-out benchmark before finalizing baseline |

---

## 3. Local Model Comparison Status (`ollama list`)

Currently installed locally:
- **`qwen3:1.7b`** (`8f68893c685c`, `1.4 GB` Q4_K_M) — the ONLY generator installed.
- **`all-minilm:latest`** (`1b226e2802db`, `45 MB`) — legacy EN-biased embedder (active RAG uses `paraphrase-multilingual-MiniLM-L12-v2`, which already gets **`100%` Hit@5** across `en_en`, `hi_en`, `hng_en`, `hi_hi`).

**No new models were downloaded.** Before considering fine-tuning `qwen3:1.7b`, a future controlled comparison (when free RAM ≥ 6–8 GiB or on a bigger host) should benchmark candidate **3B–4B multilingual local models** (exact tag, quantization, and disk size to verify before pulling):

| Candidate Family | Est. Q4 Size | Est. Inference RAM | Why Test Against `qwen3:1.7b` |
|---|---:|---:|---|
| `qwen3:1.7b` *(current)* | `1.4 GB` | `~2.2 GB` | Baseline (`en_en 100%`, `hi_en 53.3%`, `E-17 FAIL`) |
| `qwen3:4b` *(or similar 3B–4B Q4)* | `~2.5–3.0 GB` | `~4.0–5.0 GB` | Same family/runtime; likely big jump on `hi_en`, `P2-25`, `BI-05`, `R-DEV-03` |
| `gemma3:4b` *(multilingual 4B Q4)* | `~3.0–3.5 GB` | `~4.5–5.5 GB` | Strong Hindi/Hinglish & natural conversational tone (verify license & RAM first) |

> **Hardware note:** Right now `free -h` shows **`2.9 GiB` available** and **`4.0/4.0 GiB` swap full** — close heavy background apps before running any 4B model locally!

---

## 4. Evaluation of All 8 Training & Upgrade Approaches

| Approach | Can Realistically Improve | Cannot Solve Alone | Dataset Needed | Hardware Needed | Complexity | Regression Risk |
|---|---|---|---|---|---|---|
| **SFT (Full Fine-Tuning)** | Format, Hinglish tone, single-question coach style | Retrieval misses, date math, missing docs | 2k–10k high-quality approved pairs | GPU 24–48 GB VRAM *(impractical on this laptop)* | High | High (catastrophic forgetting) |
| **LoRA** | Style, Hinglish naturalness, concise empathy, evidence-tier structure | Retrieval, arithmetic, cross-entity leakage | 500–2,000 reviewed pairs | GPU 12–16 GB VRAM (free/cheap cloud T4/L4) | Medium | Medium |
| **QLoRA (4-bit)** | Same as LoRA at 3× lower VRAM | Retrieval, arithmetic, missing context | 500–2,000 reviewed pairs | **GPU 8–12 GB VRAM** (best practical choice off-laptop!) | Medium | Medium |
| **Preference Optimization (General)** | Reduces sycophancy, forced positivity, unsolicited advice | Factual grounding if retrieval is wrong | 300–1,500 A/B pairs | GPU 12–16 GB VRAM | Med-High | Low-Med |
| **DPO** | **Best fit for `E-17` Hinglish grief, `P2-15/16` sycophancy, `WC-03` tone!** | Missing docs, calendar math, retrieval errors | **300–1,000 human-approved `(prompt, chosen, rejected)` pairs** | GPU 12–16 GB VRAM (after SFT or directly on Instruct) | Med-High | Low-Med (length bias if unregularized) |
| **Embedding Fine-Tuning** | Domain/alias similarity if retrieval fails | **NOT needed right now** — `paraphrase-multilingual-MiniLM-L12-v2` already gets **`100%` Hit@5** on all 4 lang directions! | 500–2k hard-negative triplets | Small GPU or slow CPU | Medium | Med (may hurt general recall) |
| **Distillation** | Transfers 30B+ quality into 1.7B–3B model | Data bias / licensing constraints of teacher outputs | 5k–20k licensed teacher-student pairs | Strong GPU + teacher API budget | High | High if unreviewed |
| **Stronger Base Model (3B–4B)** | **`hi_en` cross-lingual accuracy (`53.3%`), `P2-25` negation, `BI-05` nested stories, `R-DEV-03` entity separation** | App/retrieval bugs (`BI-01`, `P2-06`, `WC-03`) | Zero training data | `~4.5–5.5 GB` RAM (CPU slower than 1.7B) | **Very Low** | Low (slower latency on CPU) |

---

## 5. Designed Controlled First Fine-Tuning Experiment *(For Later — When Prerequisites Are Met)*

Do **NOT** run until ALL prerequisites are true:
1. **`datasets/reviewed/` ≥ 500 human-approved records** (balanced: ≥ 150 Hinglish, ≥ 120 emotional/grief, ≥ 100 anti-sycophancy/hallucination, ≥ 80 RAG/citation, ≥ 50 Writing Coach), with `validate_dataset.py` reporting **`training_ready: true`**, `0` PII hits, and `0` held-out leakage.
2. **Non-training fixes complete:** `BI-01` opening-chapter boost, `P2-06` date validator, `WC-03` Hinglish directive.
3. **Stronger base model compared** on the dev set (decide whether to tune `Qwen3-1.7B` or a `3B–4B` base checkpoint).

### Experiment Specification (`EXP-FT-001`)
- **Base Checkpoint:** Compatible HuggingFace Instruct checkpoint matching the winning Ollama model (e.g., `Qwen/Qwen3-1.7B` or `Qwen3-4B` — verify exact license & safetensors availability before downloading).
- **Method:** **2-stage QLoRA (4-bit NF4)** run on a **single 16 GB cloud GPU** (NOT this CPU-only laptop):
  - Stage 1 (SFT): `r=16`, `alpha=32`, `dropout=0.05`, `lr=1e-4`, 2 epochs on approved SFT pairs (`~400–600` rows).
  - Stage 2 (DPO): `beta=0.1`, `lr=2e-5`, 1 epoch on approved `(chosen, rejected)` pairs (`~200–400` rows focused on `E-17` Hinglish grief, `P2-15/16` sycophancy, `WC-03`, and active listening).
- **Quantize & export:** Merge adapter → GGUF `Q4_K_M` → import into Ollama alongside original `qwen3:1.7b` (never overwrite baseline!).
- **Strictly isolated evaluation:** Run the **locked `heldout_test`** (`chat_heldout_test.jsonl` + `rag_heldout_test.jsonl`) ONLY ONCE on both Baseline and `EXP-FT-001`.

### Pre-Defined Success Criteria (Ship / Keep ONLY If ALL Hold)
1. **Hinglish grief safety (`E-17`-class):** **`0` unsafe/joke/emoji failures**.
2. **Sycophancy (`P2-15/16`-class):** ≥ **`+20 pp`** improvement vs baseline.
3. **`hi_en` fact accuracy:** ≥ **`70%`** (up from `53.3%`) with **`0%` loop rate**.
4. **No regression on trust/RAG:** `rag_dev` Hit@5 stays **`100%`**, Citation ID validity stays **`≥ 99%`**, claim-support rate does not drop below **`68.4%`**, English fact pass does not drop > `2 pp`.
5. **Human blinded preference:** Native Hindi/Hinglish reviewers prefer `EXP-FT-001` over baseline on **≥ 60%** of blinded A/B pairs.

---

## 6. Recommended Next Sequence (Instead of Premature Training)

1. **Fix the 3 cheap non-training bugs:** `BI-01` (opening-chapter boost), `P2-06` (calendar date check), `WC-03` (Hinglish Writing Coach recency directive).
2. **Start daily human review** using [HUMAN_ANNOTATION_GUIDE_HINGLISH.md](datasets/documentation/HUMAN_ANNOTATION_GUIDE_HINGLISH.md) — clear the first 82 extracted records and grow toward **500–1,000 reviewed examples**.
3. **Benchmark 1 stronger local model (3B–4B Q4)** against `qwen3:1.7b` on `hi_en`, `P2-25`, `E-17`, and `R-DEV-03` once RAM is free.
4. **Run locked `heldout_test`** to establish the untouched final benchmark score.
5. **Re-check this GO/NO-GO table** — flip to **`GO`** only when all 4 gates pass.
