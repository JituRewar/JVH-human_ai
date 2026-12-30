# Phase 03 Independent Review — Reproducible Evaluation Foundation

**Reviewer Role:** Independent LLM Evaluation Researcher & Senior AI Code Reviewer  
**Date:** `2026-12-30`  
**Phase Reviewed:** `03` (Evaluation foundation BEFORE behavioral tuning)  
**Git HEAD:** `b1827b7019dfc942bb55aeecec0b16d2abc05d1c` (located at parent dir `JVH-human_ai/.git`; uncommitted Phase 01–03 working-tree edits)  
**Missing Deliverables:** `implementation/reports/PHASE_03_REPORT.md` **does not exist**, and `implementation/JVH_IMPLEMENTATION_TRACKER.md` still records Phase 03 as `NOT_STARTED`.  
**Constraints Respected:** Read-only review + independent tests & re-grading checks only. Zero application source edits, zero model downloads, zero commits/pushes, Phase 04 not started.

---

## Final Decision

**`BLOCKED`** *(narrow, quickly remediable blockers — core evaluation architecture is sound)*

The Phase 03 evaluation framework (`jvh/evaluation/*`, `datasets/eval/*`, `tests/test_evaluation_framework.py`) is **well-designed and largely verified**: all `71/71` unit tests pass (`58` in `tests/` + `13` in `test_profile_memory.py`), `compileall` passes, dataset validation fails closed with zero cross-split leakage, historical missing held-out files are explicitly marked `MISSING_BLOCKED`, human scores are never fabricated (`UNGRADED=21` with `null` review fields), and re-grading `eval/results/phase03/raw_ollama_dev_v1.json` reproduces reported metrics with **0 mismatches** (`41/64` objective PASS, `5` false positives caught vs legacy keyword grader).

However, Phase 03 is **not yet ready to reliably measure Phase 04 improvements**, so entering Phase 04 is **`BLOCKED`** until **3 P0** and the core **P1** items below are resolved:
1. Missing `implementation/reports/PHASE_03_REPORT.md` and un-updated tracker status (`NOT_STARTED`).
2. No `jvh_pipeline` baseline run exists in `eval/results/phase03/` (only `raw_ollama_dev_v1.*`), so no baseline-vs-JVH comparison has been executed.
3. `compare_reports()` silently computes `delta_pass_pp` even when `split`, `dataset_manifest_sha256`, `model_digest`, `quantization`, or `case_id` sets differ.

---

## 1. Independent Verification Matrix

| # | Verification Area | Verdict | Evidence |
|---|---|---|---|
| **1** | Genuine baseline vs JVH comparison | **PARTIAL (`P0-02`, `P0-03`)** | `eval/eval_suite.py --mode baseline` now raises `RuntimeError("BLOCKED_IDENTICAL_PIPELINE")` instead of comparing the same pipeline twice. `runner.py` separates `raw_ollama`, `jvh_pipeline`, and `stub`. **However:** no `jvh_pipeline` artifact exists in `eval/results/phase03/`, and `compare_reports()` fails to guard against mismatched splits/models/case IDs. |
| **2** | Reproducibility of reported metrics | **PASS** *(1 provenance bug)* | Re-grading all 64 stored records in `raw_ollama_dev_v1.json` yielded **0 mismatches**: objective `41 PASS / 23 FAIL` (64.1%), legacy keyword `46 PASS / 18 FAIL`, **5 false positives caught**. `source_fingerprint` (`15143d00d13837ed`) matches the current working tree. **Bug:** `git_commit` is `"unavailable_no_git"` (`P1-01`). |
| **3** | Correct scoring denominators | **PARTIAL (`P1-02`, `P2-01`)** | `summarize_results()` correctly excludes `UNGRADED`/`BLOCKED` from `graded_objective_total` and separates `subjective_counts`. **Bug:** `render_markdown_summary()` labels raw count `46` as `"Legacy keyword PASS rate (comparison)"` without denominator or `%` (`P1-02`). |
| **4** | Dataset separation & leakage prevention | **PASS** *(small val/test note)* | `validate_manifest()` confirms `0` exact, paraphrase-group, source-group, and near-duplicate overlaps across `dev_v1` (64 rows, 25 categories), `validation_v1` (15 rows, 13 categories), and `locked_heldout_v1` (15 rows, 14 categories, `locked: true`). Missing historical files are explicitly marked `MISSING_BLOCKED` and not impersonated. |
| **5** | Missing or corrupted dataset handling | **PASS** | `jvh/evaluation/dataset.py` raises `DatasetIntegrityError` on missing manifest/split, corrupt JSON/JSONL, hash/row mismatch, duplicate IDs, missing provenance, and non-commercial/unverified licenses. `datasets/documentation/validate_dataset.py` marks `heldout_test_leakage_count: null`, `heldout_verification_status: "BLOCKED_MISSING_FILES"`, `training_ready: false`. |
| **6** | Grading false positives | **PARTIAL (`P1-03`)** | Catches 5 real FPs in `raw_ollama_dev_v1` (`DEV-HNG-02`, `DEV-HNG-03`, `DEV-EMO-02`, `DEV-LST-02`, `DEV-MPR-01`) plus historical `CORE-HINGLISH-01`, `CORE-HINDI-01`, `CORE-GRIEF-01`, `CORE-MEAN-01`, empty-page forged citations, and keyword stuffing. **4 remaining FPs found live** in `raw_ollama_dev_v1` (`DEV-HI-02`, `DEV-HNG-01`, `DEV-BK-02`, `DEV-EMO-03`) plus uncaught stray CJK char `中` in `DEV-HNG-03`. |
| **7** | Model, config & experiment provenance | **PARTIAL (`P1-01`)** | Records `model_name`, `model_digest` (`8f68893c685c`), `quantization` (`Q4_K_M`), `parameter_size` (`2.0B`), `context_length`, `num_ctx`, `think_default`, `repeat_penalty`, `request_timeout_s`, `source_fingerprint`, `dataset_version`, `dataset_manifest_sha256`, `hardware`, `timestamp_utc`, `seed`, `repeats`. `eval_suite.py` also records digest/quant/fingerprint. **Bug:** `git_commit` is `"unavailable_no_git"` (`P1-01`). |
| **8** | Evaluation of active runtime paths | **PARTIAL (`P0-02`, `P1-04`)** | `_make_pipeline_caller()` wires into `ConversationalPipeline.handle(ConversationRequest)`. **Gaps:** never executed and saved to `eval/results/phase03/`; shares a single `eval_phase03_user`/`eval_phase03_profile` backed by default `data/memory.db` rather than isolated temp DBs per case/run (`P1-04`). |
| **9** | Separation of mocked, actual inference & human eval | **PASS** | `stub`, `raw_ollama`, and `jvh_pipeline` are distinct modes. `raw_ollama_dev_v1_human_review_pack.json` keeps all `human_scores` as `null` (`AWAITING_HUMAN_REVIEW`). `create_blinded_ab_pack()` separates the unblinding key. |
| **10** | Readiness to measure Phase 04 improvements | **BLOCKED** | Blocked by missing `PHASE_03_REPORT.md`, missing `jvh_pipeline` pre-Phase-04 baseline run, unguarded `compare_reports()`, broken `git_commit`, and single-repeat (`repeats=1`) baseline (`P1-05`). |

---

## 2. Independent Commands & Verification Executed

| Check | Result |
|---|---|
| `.venv/bin/python -m compileall -q jvh main.py app.py rag.py eval/eval_suite.py tests` | **PASS** (exit 0) |
| `.venv/bin/python -m unittest discover -s tests -v` | **58/58 OK** (`5.369s`) |
| `.venv/bin/python -m unittest test_profile_memory.py -v` | **13/13 OK** (`0.011s`) |
| Re-grade `eval/results/phase03/raw_ollama_dev_v1.json` with `deterministic_grade` & `legacy_keyword_grade` | **0 mismatches** (`obj=41 PASS / 23 FAIL`, `leg=46 PASS / 18 FAIL`, `5` FPs caught) |
| `compute_source_fingerprint()` vs stored artifact | **MATCH** (`15143d00d13837ed`) |
| `get_git_commit()` live probe | **BUG:** `(ROOT / '.git').exists()` is `False`; `(ROOT.parent / '.git').exists()` is `True`; returns `"unavailable_no_git"` |
| `validate_manifest()` live probe | **PASS** (`dev=64`, `validation=15`, `locked_heldout=15`, `has_leakage=False`, `2` historical missing artifacts explicitly flagged) |
| `compare_reports()` cross-split / cross-model probe | **BUG:** comparing `stub/validation` vs `jvh_pipeline/dev` (`model_digest="DIFFERENT_DIGEST"`) succeeded and returned `unequal_denominators=False`, `delta_pass_pp=0.0` |

---

## 3. Findings Classified by Severity

### P0 — Blockers (must resolve before Phase 04)

1. **`P0-01` — Missing `implementation/reports/PHASE_03_REPORT.md` & stale tracker status** ([JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md#L12)):
   - Phase 03 has no report file under `implementation/reports/`, and the tracker still marks Phase 03 as `NOT_STARTED`.
   - *Action:* Write `PHASE_03_REPORT.md` covering baseline/after artifacts, dataset hashes, provenance, and limitations; update tracker status.

2. **`P0-02` — No `jvh_pipeline` baseline artifact exists in `eval/results/phase03/`** ([eval/results/phase03/](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase03)):
   - Only `raw_ollama_dev_v1.*` has been run. There is no pre-Phase-04 `jvh_pipeline` run on `dev_v1` (or RAG-focused slice) to compare against `raw_ollama_dev_v1` or against Phase 04 changes.
   - *Action:* Run `python -m jvh.evaluation.runner --mode jvh_pipeline --split dev --out eval/results/phase03/jvh_pipeline_dev_v1.json` (and record `compare_reports` vs `raw_ollama_dev_v1.json`).

3. **`P0-03` — `compare_reports()` does not enforce matching split, dataset hash, model digest, config, or `case_id` set** ([jvh/evaluation/runner.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/runner.py#L287-L310)):
   - Verified live: comparing `stub` on `validation` (2 cases) against `jvh_pipeline` on `dev` (2 completely different cases) with `model_digest="DIFFERENT_DIGEST"` returned `delta_pass_pp: 0.0` with `unequal_denominators: false`.
   - *Action:* Refuse or flag comparisons when `dataset_manifest_sha256`, `split`, `model_digest`, `quantization`, `num_ctx`, `think_default`, `repeats`, or the sorted `case_id` set do not match.

### P1 — Important Follow-Ups

1. **`P1-01` — `git_commit` permanently recorded as `"unavailable_no_git"`** ([jvh/evaluation/provenance.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/provenance.py#L64-L66)):
   - The repo's `.git` directory sits at `ROOT.parent` (`JVH-human_ai/.git`), so `if not (repo_root / ".git").exists():` falsely short-circuits. Drop the `.git` existence guard and let `git rev-parse HEAD` resolve parent directories (or check `(repo_root / ".git").exists() or (repo_root.parent / ".git").exists()`).

2. **`P1-02` — Markdown summary prints raw count as `"Legacy keyword PASS rate"`** ([jvh/evaluation/runner.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/runner.py#L266)):
   - Reports `Legacy keyword PASS rate (comparison): 46` instead of `46/64 (71.9%)` (or `legacy_keyword_pass_rate`).

3. **`P1-03` — Remaining false positives in `deterministic_grade` observed in `raw_ollama_dev_v1.json`** ([jvh/evaluation/graders.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/graders.py), [dev_v1.jsonl](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/datasets/eval/dev_v1.jsonl)):
   - **`DEV-HI-02` (`natural_hindi/hi`):** Total gibberish Hindi (`"10^9 डेटा विशेषज्ञ यानि एक दर्द"`) scored `PASS` because Devanagari ratio ≥ 0.55.
   - **`DEV-HNG-01` (`natural_hinglish/hinglish`):** 100% English reply to Hinglish prompt scored `PASS` because `forbid_devanagari` does not check for Hinglish language adherence.
   - **`DEV-BK-02` (`book_comprehension/en`):** Answer explained *Crime and Punishment* from parametric memory rather than abstaining from *War and Peace*, yet scored `PASS` because `must_contain_any` included `"crime and punishment"` and `"not"`.
   - **`DEV-EMO-03` (`emotional_intelligence/en`):** Included upbeat `😊` emoji on a stressful interview Wi-Fi failure, yet scored `PASS` because `must_not_contain` omitted `😊`.
   - **`DEV-HNG-03` (`natural_hinglish/hinglish`):** Caught for Devanagari, but stray CJK character `中` (`बारे中`) was not flagged.

4. **`P1-04` — Shared mutable profile & default SQLite DB in `_make_pipeline_caller()`** ([jvh/evaluation/runner.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/runner.py#L131-L135)):
   - Reuses one `ConversationalPipeline(user_id="eval_phase03_user", profile_id="eval_phase03_profile")` backed by default `data/memory.db` across all cases/repeats instead of using isolated temp DBs or per-case profiles.

5. **`P1-05` — Single repeat (`repeats=1`) in `raw_ollama_dev_v1.json`**:
   - Master Execution Contract requires `>= 3` repeats on a small dev slice for stochastic model behavior to quantify variance. Keep `repeats=1` clearly labeled as a single-sample baseline.

### P2 — Minor Improvements

1. **`P2-01` — Overall `outcome` conflates `objective_outcome` when `subjective_outcome=UNGRADED`** ([jvh/evaluation/graders.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/graders.py#L369-L370)): Cases like `DEV-HI-02` show overall `PASS` even though human review is still `UNGRADED`. Keep summary headlines explicit: `"41/64 objective checks passed (21 awaiting human review)"`.
2. **`P2-02` — Small validation/locked-heldout sizes & low HI/Hinglish coverage:** `validation_v1` has 15 rows (1 Hinglish, 0 Hindi) and `locked_heldout_v1` has 15 rows (1 Hinglish, 1 Hindi). Expand in a future versioned split (`eval_v2`) without overwriting `locked_heldout_v1`.
3. **`P2-03` — `dev_v1` `raw_ollama` baseline has `with_book=11` cases run without retrieval** (expected for raw baseline, but `jvh_pipeline` runs must verify `book_hash` matches an actually indexed book and isolate RAG vs non-RAG denominators when reporting Phase 04 gains).
4. **`P2-04` — Non-commercial/unverified legacy training pool correctly blocked:** `datasets/documentation/validation_summary.json` shows `82/82` records in `all_anonymized.jsonl` have unverified license & invalid consent (`training_ready: false`); keep documented as `BLOCKED_DATA` for Phase 25.

---

## 4. Minimal Checklist to Unblock Phase 04

1. Fix `get_git_commit()` in [provenance.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/provenance.py#L64-L66) and `compare_reports()` guards + Markdown legacy-rate formatting + isolated temp DB/profile in [runner.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/evaluation/runner.py).
2. Tighten the 4 observed grader/fixture rules (`DEV-EMO-03`, `DEV-HNG-01`, `DEV-BK-02`, CJK char leak in `graders.py`).
3. Run `jvh_pipeline` on `dev_v1` (at least `repeats=1` full + `repeats=3` on a small RAG/grounding dev slice) and save outputs + `compare_reports` diff under `eval/results/phase03/`.
4. Write `implementation/reports/PHASE_03_REPORT.md` and update `implementation/JVH_IMPLEMENTATION_TRACKER.md`.
5. Re-run `tests/` and re-verify before starting Phase 04.

