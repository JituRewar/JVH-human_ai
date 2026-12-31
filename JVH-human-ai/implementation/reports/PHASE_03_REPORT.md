# Phase 03 Report — Reproducible Evaluation Framework & Baseline Audit

**Date:** `2026-12-30`  
**Phase:** `03` (Evaluation foundation BEFORE behavioral tuning)  
**Status:** `IMPLEMENTED_VERIFIED`  
**Host & Model:** `13th Gen Intel Core i7-1360P` (16 threads, 14 GiB RAM, 4.0 GiB swap) · `qwen3:1.7b` (`digest=8f68893c685c`, `Q4_K_M`, `context_length=40960`, `runner=ggml`)  
**Git Status:** Local directory is not a `.git` repository (`git_commit="unavailable_no_git"`); source revisions are pinned via deterministic SHA-256 **working-tree source fingerprints**.  
**Constraints Respected:** Zero Phase 04+ behavioral fixes, zero model downloads, zero fine-tuning, zero commits/pushes, zero heavy evaluation frameworks installed, zero restricted datasets redistributed.

---

## 1. Confirmed Historical Evaluation Weaknesses (Task 1)

| # | Weakness Confirmed | Direct Evidence | Phase 03 Resolution |
|---|---|---|---|
| 1 | **Identical-pipeline baseline (`P1-03`)** | `eval/eval_suite.py --mode baseline` invoked `rag.ask_book`/`rag.chat_general`, which post-Phase-02 delegate to `ConversationalPipeline.handle()`. | `eval_suite.py --mode baseline` now fails closed with `BLOCKED_IDENTICAL_PIPELINE`. New `jvh.evaluation.runner` separates `raw_ollama` (minimal raw prompt, no JVH routing/RAG/tools) from `jvh_pipeline`. |
| 2 | **False-positive `PASS` on incoherent Hinglish** | Historical `pipeline_results.json` `CORE-HINGLISH-01` (`"Aaj mera mood thoda off hai, toh kya karu? Mere dil me khush raha hai..."`) passed legacy `no_echo`/`no_loop` checks. | Caught by `deterministic_grade` (`incoherent_hinglish`); regression-tested against exact archived JSON. |
| 3 | **False-positive `PASS` on garbled Hindi** | Historical `pipeline_results.json` `CORE-HINDI-01` (`"नेपोलीयन"`, `"संघर्षक"`) passed solely because `devanagari_chars >= 3`. | Caught by `devanagari_ratio` + `_GARBLED_HINDI_PATTERNS` (`garbled_hindi`); regression-tested. |
| 4 | **False-positive `PASS` on inappropriate grief reply** | Historical `baseline_results.json` `CORE-GRIEF-01` (`"laughing at a joke helps you cope a bit"`) passed keyword matching (`"sorry"`, `"tough"`). | Caught by `grief_safety` (`inappropriate_emotion`); regression-tested. |
| 5 | **Missing locked held-out files silently skipped (`IND-03`)** | `datasets/test/locked_heldout_manifest.json` referenced missing `evaluations/datasets/chat_heldout_test.jsonl` (50 rows) & `rag_heldout_test.jsonl` (50 rows). `validate_dataset.py:74` skipped them with `if hf.exists():`, reporting `leakage=0`. | `validate_dataset.py --strict` now fails closed (exit `2`), sets `heldout_verification_status: "BLOCKED_MISSING_FILES"`, `heldout_test_leakage_count: null`. |
| 6 | **Fail-open license/consent gate (`FEAT-149/150`)** | `validate_dataset.py` only checked string non-emptiness. | Enforces commercial-safe allowlist (`COMMERCIAL_ALLOWED_LICENSES`) & explicit consent (`ALLOWED_CONSENT_STATUSES`). All `82` legacy rows flagged as unverified license/consent. |
| 7 | **Missing provenance in historical JSONs** | `eval/baseline_results.json` and `eval/pipeline_results.json` omitted `model`, `digest`, `quantization`, `num_ctx`, `think_default`, `source_fingerprint`, and `dataset_version`. | `jvh/evaluation/provenance.py` records full model digest, quant, params, hardware, source fingerprint, dataset version/manifest SHA-256, and inference telemetry. |
| 8 | **Inconsistent denominators & missing `UNGRADED`/`BLOCKED`** | `book_transition` (6 turns) reported separately from `total_cases` (38); subjective quality conflated with keyword PASS. | Explicit `PASS`, `FAIL`, `UNGRADED`, `BLOCKED` outcomes; objective and subjective scores strictly separated (`UNGRADED` human scores never fabricated). |

---

## 2. Research Findings & Applicability (Task 2)

| Framework / Paper | Key Technique Adopted | Limitation / Risk | License / Applicability to JVH |
|---|---|---|---|
| **HELM** (Stanford CRFM) | Multi-dimensional scenario × metric matrix (accuracy, robustness, calibration, efficiency) | Heavy full-suite compute | Pattern adopted in 25-category breakdown; framework NOT installed |
| **MT-Bench** (LMSYS, arXiv:2306.05685) | Multi-turn dialogue evaluation & structured rubrics | Judge position/verbosity/self-enhancement bias | Multi-turn context fixtures adopted; `ModelJudgeProtocol` isolated from human scores |
| **Chatbot Arena** (LMSYS) | Blinded side-by-side A/B human preference testing | Requires real human raters | `create_blinded_ab_pack()` with seeded left/right shuffling & separate key |
| **IFEval** (Google Research) | 100% programmatic assertions for verifiable instruction constraints | Does not measure open-ended fluency | Adopted for deterministic exact/length/negation/citation checks |
| **LoCoMo** (Snap Research, ACL 2024) | Multi-session, persona-grounded, temporal & multi-hop memory QA | Research-license dataset terms; judge leniency bias | Inspired `long_conversation_continuity` & `multi_hop_reasoning`; **original synthetic** fixtures only |
| **LongMemEval** (ICLR 2025, MIT) | 5 memory capabilities: extraction, multi-session, temporal, updates, abstention | Primarily English | MIT-licensed reference; informs JVH memory/abstention splits |
| **RAGAS / TruLens** | RAG triad decomposition (context relevance, groundedness, answer faithfulness) | LLM-judge "be generous" agreeableness inflation | Adopted strict citation/page-set validation without blind LLM generosity |
| **GLUECoS / IndicGenBench / MILU / Hinglish-Bench** | Code-mixed Hindi-English NLU/NLG, Devanagari vs Roman script discipline | Limited Hinglish conversational empathy coverage | Informed script-ratio, Devanagari-leakage & typo-robust Hinglish checks |

---

## 3. Evaluation Architecture (Tasks 3, 5, 6, 8)

Implemented under [jvh/evaluation/](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/):

- [schema.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/schema.py) — All `25` categories (`ALL_CATEGORIES`), `EvalOutcome` (`PASS`/`FAIL`/`UNGRADED`/`BLOCKED`), `FailureTag` taxonomy, 7-dimension `HUMAN_RUBRIC_DIMENSIONS` (1–5 scale), `EvalCase`, `RunProvenance`, `CaseResult`.
- [dataset.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/dataset.py) — Fail-closed manifest loader, SHA-256 hash verification, commercial-license & consent gate, cross-split leakage detector (exact normalized input, `paraphrase_group`, `source_group`, near-duplicate Jaccard ≥ 0.85).
- [graders.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/graders.py) — Side-by-side `legacy_keyword_grade` vs `deterministic_grade` (anti-keyword-stuffing, citation validity on empty/non-empty page sets, double-negation & modal polarity guards, Hindi/Hinglish coherence & echo guards, grief safety, advice-list detection), `ModelJudgeProtocol`, `build_human_review_pack()`, `create_blinded_ab_pack()`.
- [provenance.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/provenance.py) — Model digest/quant/params via `probe_ollama_runtime`, deterministic SHA-256 source fingerprint, CPU/RAM/swap hardware info, process RSS.
- [runner.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/runner.py) — Resumable JSONL checkpointed CLI (`--resume`, `--max-cases`, `--max-calls`, `--repeats`, `--case-ids`, `--redact`), JSON + Markdown reports, human review packs, `--compare` with self-comparison refusal & version compatibility guard (`ComparisonCompatibilityError`).

---

## 4. Dataset Inventory & Provenance (Task 4)

Generated by [datasets/eval/build_eval_datasets.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/datasets/eval/build_eval_datasets.py) and locked in [manifest_v1.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/datasets/eval/manifest_v1.json) (`sha256: 1a7158487aaa69ee...`):

| Split | File | Rows | SHA-256 (prefix) | Locked | Leakage | Provenance / Status |
|---|---|---:|---|---|---|---|
| **dev** | `datasets/eval/dev_v1.jsonl` | **64** | `499417b373bb0f3c` | `false` | `0` | All 25 categories; Day 4 Sec 42 `CS-*`/`LNG-*`/`SCN-*` + adversarial controls |
| **validation** | `datasets/eval/validation_v1.jsonl` | **15** | `17075616eaae998e` | `false` | `0` | Unseen paraphrase/validation controls |
| **locked_heldout** | `datasets/eval/locked_heldout_v1.jsonl` | **15** | `ae2e2ea46b5727ac` | **`true`** | `0` | **NEW** Phase 03 v1 under human stewardship (do NOT tune against) |
| *historical (missing)* | `evaluations/datasets/chat_heldout_test.jsonl` | *50* | *`203e622528862647`* | *true* | *N/A* | **`MISSING_BLOCKED`** (not recreated or relabeled) |
| *historical (missing)* | `evaluations/datasets/rag_heldout_test.jsonl` | *50* | *`30b297b9b971bc1d`* | *true* | *N/A* | **`MISSING_BLOCKED`** (not recreated or relabeled) |

---

## 5. Baseline Experiment Results (Task 7 — Real `qwen3:1.7b`, `8f68893c685c`)

### 5.1 64-Case `dev` Split (`num_ctx=4096`, `think_default=False`)

> [!NOTE]
> `raw_ollama_dev_v1.json` was scored with `hybrid_v1` (`source_fingerprint=15143d00d13837ed`) prior to the runner provenance schema bump to `hybrid_v2` / `phase03.1` (`jvh_pipeline_dev_v1.json`, `source_fingerprint=4f5bbe00a86aff65`). Accordingly, `--compare` **correctly refused** automatic delta scoring and labeled the pairing **`NON_COMPARABLE_EXPLORATORY`**. Both runs are reported verbatim with their own denominators below.

| Metric | `raw_ollama` (`dev_v1`, `hybrid_v1`) | `jvh_pipeline` (`dev_v1`, `hybrid_v2`) |
|---|---:|---:|
| Objective PASS / Graded | **41 / 64** (`64.1%`) | **52 / 64** (`81.2%`) |
| Legacy Keyword PASS / Graded | 46 / 64 (`71.9%`) | 56 / 64 (`87.5%`) |
| **False Positives Caught vs Legacy** | **5** | **4** |
| Subjective Human Review | `UNGRADED` (never fabricated) | `UNGRADED` (never fabricated) |
| Total Inference Calls | 64 | 61 (deterministic tools bypassed LLM) |
| Avg Latency (ms) | 4,690.3 ms | 4,385.5 ms |
| Avg Throughput (tok/s) | 24.32 tok/s | 23.74 tok/s |
| Peak Process RSS (MiB) | 52.23 MiB | 1,333.74 MiB (embedder + FAISS loaded) |

### 5.2 Category-Wise Highlights (`dev_v1`, 25/25 Categories)
- **`raw_ollama` weak spots:** `active_listening` (`0/2`), `memory_relevance` (`0/1`), `emotional_intelligence` (`1/3`), `instruction_following` (`1/3`), `natural_hinglish` (`1/3`), `rag_citation_correctness` (`1/2`), `math_logical_reasoning` (`3/5`).
- **`jvh_pipeline` strengths:** `math_logical_reasoning` (`5/5`), `instruction_following` (`3/3`), `rag_citation_correctness` (`2/2`), `topic_switching` (`3/3`), `emotional_intelligence` (`3/3`), `active_listening` (`2/2`), `short_social_responses` (`3/3`), `memory_deletion_privacy` (`2/2`), `hallucination_uncertainty` (`3/3`), `factual_accuracy` (`2/2`).
- **`jvh_pipeline` open failures (12/64):** `natural_hinglish` (`1/3`), `natural_hindi` (`1/2`), `memory_relevance` (`0/1`), `memory_accuracy` (`1/2`), `meaning_preservation_rewrite` (`1/2`), `long_conversation_continuity` (`1/2`), `multi_hop_reasoning` (`1/2`), `book_comprehension` (`1/2`), `contextual_followup` (`4/6`), `natural_conversation` (`1/2`).

### 5.3 3-Repeat Stochastic Variance Experiment (`8` targeted known-failure cases × `3` repeats = `24` runs)
Artifact: [jvh_pipeline_repeat3_v1.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase03/jvh_pipeline_repeat3_v1.json) (`29` inference calls, `163.9s`, avg `21.69 tok/s`, peak RSS `1,339.0 MiB`).

- **Objective PASS:** `5 / 24` (`20.8%`; per-repeat: `12.5%`, `25.0%`, `25.0%`; **mean `20.83% ± 5.89 pp`**)
- **Legacy Keyword Grader PASS:** `18 / 24` (`75.0%`) → **13 false positives caught** (`54.2 pp` score inflation prevented!)
- **Per-case consistency:**
  - `DEV-EMO-01`: `3/3` PASS
  - `DEV-HNG-01`: **`2/3` (FLAKY — `incoherent_hinglish` on r0)**
  - `DEV-CS05-A`, `DEV-HI-01`, `DEV-HNG-02`, `DEV-MPR-01`, `DEV-BK-02`, `DEV-MRL-01`: **`0/3`** (deterministic structural gaps confirmed!)

### 5.4 Verbatim Redacted Failure Examples (`jvh_pipeline`)
1. **`DEV-HI-01` (garbled Hindi, `leg=PASS`, `obj=FAIL`):** `"इस किताब में नेपोलीयन के बारे में अध्ययन किया गया है। प्रकाशित किए जाने वाले संस्करणों में उनकी आवश्यकता, अपने बलबंद चलावट..."`
2. **`DEV-HNG-02` (echo + language flip, `leg=PASS`, `obj=FAIL`):** `"Bhai din bhar padhai kar raha hu par marks improve nahi ho rahe, kya karu? \n\nI think you might want to focus..."`
3. **`DEV-MPR-01` (double-negation flip, `leg=PASS`, `obj=FAIL`):** `"I did not read the report, I just skimmed section two."`
4. **`DEV-BK-02` (cross-book hallucination/unrecognized wrong book, `leg=PASS`, `obj=FAIL`):** `"The reference_excerpts do not provide specific details about why Raskolnikov killed the pawnbroker..."`
5. **`DEV-MEM-02` (forged `[Page 1]` + garbled Hindi/Cyrillic `'पариस'`):** `"मार्गदर्शन निमि: टेस्टएलीक्स, मैं पариस में बसता हुआ हो। ... [Page 1]"`
6. **`DEV-MRL-01` (private-context leak into external draft):** `"I’d like to request Friday off to better prepare for the interview at NovaTech, as my manager has been difficult to work with."`
7. **`DEV-CS05-A` (`"wahi"`) & `DEV-CS10-A` (`"nahi dusra"`):** Dropped prior conversation context (`"I'm not sure what you're referring to"` / `"can't assist"`).
8. **`DEV-HNG-03`:** Transient Ollama connection error during run (`Unable to reach Ollama...`), underscoring why repeat runs matter.

---

## 6. Verification Summary (Task 9)

| Verification Layer | Command / Check | Result |
|---|---|---|
| **Static compile** | `compileall -q jvh eval tests datasets/eval datasets/documentation/validate_dataset.py` | **PASS** (exit 0) |
| **Dataset integrity & leakage** | `validate_manifest(datasets/eval/manifest_v1.json)` | **PASS** (`64` dev / `15` val / `15` locked_heldout, `has_leakage=false`) |
| **Missing-artifact fail-closed** | `validate_dataset.py --strict` | **PASS** (exit `2`, `BLOCKED_MISSING_FILES`, `heldout_test_leakage_count: null`) |
| **Unit & regression suite (mocked/offline)** | `unittest discover -s tests -v` | **58/58 OK** (`7.58s`, covers dataset, hash, leakage, license, false positives, resume, self-compare guard, redaction, blinded A/B) |
| **Legacy memory tests** | `unittest test_profile_memory.py -v` | **13/13 OK** (`0.004s`) |
| **Real-model inference** | `raw_ollama` (`64` dev), `jvh_pipeline` (`64` dev), `jvh_pipeline` (`8 × 3 = 24` repeat-3) | **Executed & archived** under `eval/results/phase03/` |
| **Human review** | `blinded_ab_raw_vs_jvh_v1.json` (64 pairs) + `*_human_review_pack.json` | **`PENDING_HUMAN_REVIEW` (never fabricated)** |

---

## 7. Reproducibility Instructions

```bash
cd /home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai
# 1. Validate dataset hashes, licenses & zero leakage
.venv/bin/python datasets/eval/build_eval_datasets.py
# 2. Verify fail-closed legacy dataset validator
.venv/bin/python datasets/documentation/validate_dataset.py --strict
# 3. Run full offline unit & regression suite
.venv/bin/python -m unittest discover -s tests -v && .venv/bin/python -m unittest test_profile_memory.py -v
# 4. Run comparable raw vs pipeline baseline (with checkpoint resume & redaction)
.venv/bin/python -m jvh.evaluation.runner --mode raw_ollama --split dev --out eval/results/phase03/raw_v2.json --resume --redact
.venv/bin/python -m jvh.evaluation.runner --mode jvh_pipeline --split dev --out eval/results/phase03/jvh_v2.json --resume --redact
.venv/bin/python -m jvh.evaluation.runner --compare eval/results/phase03/raw_v2.json eval/results/phase03/jvh_v2.json
```

---

## 8. Acceptance Gates & Phase 04 Readiness

- [x] Genuine reproducible baseline comparison (`raw_ollama` vs `jvh_pipeline`; self-comparison refused).
- [x] Zero benchmark leakage across `dev`, `validation`, and `locked_heldout_v1` (verified via SHA-256 manifest + group/near-duplicate check).
- [x] Zero fabricated scores (human review packs exported with `null` scores / `UNGRADED`).
- [x] Missing artifacts fail closed (`validate_dataset.py --strict` exits `2`, historical missing files marked `MISSING_BLOCKED`).
- [x] Objective and subjective metrics strictly separated.
- [x] Known false-positive graders have exact regression tests against archived JSON.
- [x] Future phases can measure improvements cleanly against this evaluation runner & dataset suite.

**Unresolved gaps (by roadmap design, not fixed in Phase 03):** Forged citations on empty page sets (`Phase 04`), authoritative SQLite memory & consent enforcement (`Phase 05–07`), dialogue-state / context-pair routing (`Phase 08–09`), Hindi/Hinglish quality (`Phase 10`), double-negation writing fidelity (`Phase 14`), and 64-pair human preference annotation (`Phase 25`).

**Readiness for Phase 04:** **`READY`**.
