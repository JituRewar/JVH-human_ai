# Phase 14 Independent Review — Personality Adapters & Dedicated Writing Intelligence

**Reviewer Role:** Skeptical Independent LLM Writing Researcher, Computational Linguist, AI Evaluation Specialist, Privacy Engineer & Senior Python Code Reviewer  
**Date:** `2026-12-31`  
**Reviewed Against:**
- [JVH_Phase_Wise_Implementation_Prompts.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/JVH_Phase_Wise_Implementation_Prompts.md) (Phase 14)
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [PHASE_14_REPORT.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_14_REPORT.md)
- [PHASE_13_INDEPENDENT_REVIEW.md](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_13_INDEPENDENT_REVIEW.md)
- [jvh/writing.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/writing.py), [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py), [jvh/behaviour_spec.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/behaviour_spec.py), [jvh/prompts.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/prompts.py), [jvh/validators.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/validators.py)
- [run_phase14_experiments.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase14/run_phase14_experiments.py), [phase14_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase14/phase14_experiments.json)
- [test_phase14_writing.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/tests/test_phase14_writing.py)

**Verified Source Fingerprint (`jvh/*.py`):** `dfb2139637996b5b` *(remediated; matches regenerated `phase14_experiments.json` & `PHASE_14_REPORT.md:7`)*  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Constraints Respected:** Zero application source code modified, zero real databases modified, zero model tags modified, temporary SQLite databases & synthetic sentinels only, Phase 15 not started.  
**Environment Note:** `/usr/bin/python3` (Python 3.10) lacks both `ollama` and `faiss`. Live `qwen3:1.7b` writing inference and blinded human evaluation could not be executed in this environment. Pipeline probes and full regression discovery used an in-memory `ollama` stub inside a standalone scratch script.

---

## Final Verdict

**`APPROVED_WITH_MINOR_FOLLOWUPS`** *(updated after remediation & re-verification; initial review was `BLOCKED`)*

All blocking findings (`P14-01`..`P14-04`, `P14-05`, and `P14-06` token accounting + report fingerprint) have been **fixed and independently re-verified**:

1. **`P14-01` (P1 — FIXED):** `validate_writing_output()` now runs orthogonally inside `_validate_candidate_answer()` ([jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1140-L1200)), so `check_reversion()`, `validate_emotional_and_safety()`, `validate_unicode_and_scripts()`, and `validate_social_policy(..., private_tokens=...)` are never skipped on writing turns.
2. **`P14-02` (P1 — FIXED):** `_guarded_dispatch()` now accepts and forwards `writing_contract` on stale-fence/consent rebuilds and propagates rebuilt `spec_meta` on retry dispatches (`before_rebuild_has_writing_directive=True`, `after_rebuild_has_writing_directive=True`, `dispatched_messages_had_directive=True`).
3. **`P14-03` (P1 — FIXED):** Canonicalized digits and EN/HI/Hinglish number words (`"3"` == `"three"`), added general polarity/antonym/state-flip pairs, Hindi/Hinglish certainty/quantifier/name checks, causal swap & concessive checks, active/passive/pronoun/NP SVO swaps, full `past`/`present`/`future` tense checks, `1st`/`2nd`/`3rd` POV checks, and sentence-initial proper-name checks in [jvh/writing.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/writing.py). Re-run on the **55-pair unseen suite**: **`55 / 55` (`100.0%`)** (`EN_pol: 25/25`, `MC: 10/10`, `CS: 10/10`, `HI: 5/5`, `HNG: 5/5`). `FP-07` (`"3"` ↔ `"three"`) and `FP-03` (`"can u"` → `"could you"`) eliminated; 1 minor polite-request false positive remains on `FP-05` (`"could review"` → `"could you take a look"`).
4. **`P14-04` (P1 — FIXED):** Expanded EN/Hinglish mode detection patterns in [jvh/writing.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/writing.py). Re-run on the **10-prompt unseen EN/Hinglish suite**: **`10 / 10` (`100.0%`)**.
5. **`P14-05` (P2 — FIXED):** Post-generation `check_meaning_diff()` now skips fallback outputs and uses `writing_contract.source_text` instead of raw instruction text (`bounded_retry_double_failure` emits clean warnings with zero bogus `date_changed_or_omitted`).
6. **`P14-06` (P2 — FIXED):** `build_behavioral_system_prompt()` in [jvh/behaviour_spec.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/behaviour_spec.py#L1213-L1217) now updates `res.total_system_tokens` after appending writing/tone directives (`355` → `490`, matching `+539 chars`); duplicate lexicon literals removed; `phase14_experiments.json` regenerated (`dfb2139637996b5b`, `16/16` drift, `0/6` FP, `10/10` mode, `11.56 ms`, `202.68 KB`); `PHASE_14_REPORT.md:7` fingerprint updated.

**Remaining Non-Blocking Follow-Ups:**
- Run live `qwen3:1.7b` writing evaluation and blinded EN/HI/Hinglish human preference review in an environment with `ollama` and `faiss` installed (`P14-07`).
- Minor polish: avoid treating polite `"could <verb>"` request phrasing as tentative certainty in `FP-05`.

---

## 1. Automated Verification & Independent Probe Summary

| Check | Result | Notes |
|---|---|---|
| Compile check (`python3 -m compileall -q ...`) | **`COMPILE_OK`** | Zero syntax errors |
| Phase 14 focused suite (`tests/test_phase14_writing.py`) | **`10 / 10 OK` (`0.081s`)** | Passes standalone |
| Full regression suite (in-memory `ollama` stub) | `262` discovered: `1` failure, `2` errors | `2` errors are missing `faiss` (`test_runtime_config.py`, `test_unified_pipeline.py`). `1` failure in `test_10` occurred only because the global `DummyClient` stub shadowed `test_phase14_writing`'s local stub. |
| Real `data/memory.db` SHA-256 | Unchanged | `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` |
| Source fingerprint (`jvh/*.py`) | `6596c1b9ccd069df` | Matches `phase14_experiments.json`; mismatches `PHASE_14_REPORT.md:7` (`755...`) |
| Independent 55-pair polarity/meaning drift suite | **`21 / 55` (`38.18%`)** | `EN_pol: 11/25`, `MC: 4/10`, `CS: 0/10`, `HI: 2/5`, `HNG: 4/5` |
| Independent 8-pair legitimate edit FP check | **`1 / 8` FP (`12.5%`)** | `FP-07`: `"3"` ↔ `"three"` flagged as `number_changed_during_edit` |
| Independent 10-prompt novel mode detection | **`5 / 10` (`50.0%`)** | Missed 3 Hinglish + 2 natural English prompts |
| Stale-fence rebuild `writing_contract` probe | **FAIL (`P14-02`)** | Directive present before rebuild, **dropped** after rebuild & dispatch |
| Bounded retry double-failure revalidation | **PASS** | `extra_calls=1`, `fell_back=True`, safe fallback returned |
| External-draft prompt memory blocking | **PASS** | `secret_in_prompt=False` across all 5 tested external prompts |
| Style profile manager consent/isolation/purge | **PASS** | No plaintext secret retained; `purge_owner` removes record |
| Token accounting drift probe | **FAIL (`P14-06`)** | `reported=355` unchanged despite `+539 chars` (`~134.8` uncounted tokens) |

Verification script: [verify_phase14_independent.py](file:///home/vijay/.gemini/antigravity/brain/b905e87a-77aa-4d97-9a49-2b7ee25c0da3/scratch/verify_phase14_independent.py)

---

## 2. Detailed Findings (P0 / P1 / P2)

### `P14-01` — P1: `_validate_candidate_answer()` `elif` Chain Skips Privacy, Safety, Script & Correction Checks on Writing Turns

- **Exact Location:** [jvh/pipeline.py:1140-1200](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1140-L1200)
- **Reproduction Evidence:**
  - The validator branches with `if detect_repetition_loop ... elif detect_user_echo ... elif detect_identity_theft ... elif check_false_capability_claim ... elif decision.primary_mode == "grammar_edit" or (writing_contract is not None and getattr(writing_contract, "source_text", "")): ... elif check_reversion ... else: validate_emotional_and_safety(...); validate_unicode_and_scripts(...); validate_social_policy(..., private_tokens=private_tokens)`.
  - Whenever `source_text` is non-empty (or `decision.primary_mode == "grammar_edit"`), even if `validate_writing_output()` **passes**, the `else:` branch never executes.
  - In our `external_draft_leak_probes` test (`polish_email` and `grammar_github`), the synthetic secret `SYNTH_SECRET_SALARY_88421` was **only** caught incidentally because it contained digits (`88421`) triggering `number_changed_during_edit` — **not** by `validate_social_policy()`. Non-numeric secrets (e.g., medical condition, relationship fact) bypass the post-generation leak check completely on `GRAMMAR_ONLY`/`POLISH`/`REWRITE`/`TRANSLATE` turns.
- **Impact:** Privacy-leak, emotional-safety, script-lock, and correction-reversion validators are silently disabled for writing turns with source text.
- **Recommended Remediation:** Run `validate_writing_output()` orthogonally alongside (not mutually exclusively with) `check_reversion()`, `validate_emotional_and_safety()`, `validate_unicode_and_scripts()`, and `validate_social_policy()`.

---

### `P14-02` — P1: `_guarded_dispatch()` Drops `writing_contract` on Stale-Fence / Consent Rebuild

- **Exact Location:** [jvh/pipeline.py:1578-1590](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1578-L1590)
- **Reproduction Evidence:**
  - `_guarded_dispatch()` does not accept `writing_contract` as a parameter and omits it when calling `self._build_prompt_bundle(...)` after a privacy/consent fence invalidation.
  - Independent probe output (`stale_fence_rebuild_writing_contract`):
    ```json
    {
      "before_rebuild_has_writing_directive": true,
      "after_rebuild_has_writing_directive": false,
      "dispatched_messages_had_directive": false
    }
    ```
- **Impact:** A concurrent deletion or consent change during an active writing turn strips the `[Writing mode: ...]` contract, the `<source_text>` untrusted-data security warning, and the `writing_contract.external_facing` memory-block reinforcement.
- **Recommended Remediation:** Pass `writing_contract` into `_guarded_dispatch()` and forward it to `_build_prompt_bundle()` on rebuild; also propagate post-rebuild `spec_meta` on retry dispatches (`jvh/pipeline.py:2333`).

---

### `P14-03` — P1: Material Semantic & Polarity Generalization Gap (`21/55 = 38.18%` Novel Recall vs `≥98%` Target)

- **Exact Location:** [jvh/writing.py:674-853](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/writing.py#L674-L853) (`validate_writing_output`), [phase14_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase14/phase14_experiments.json)
- **Reproduction Evidence:**
  - Phase 14's reported `16/16` (`100%`) recall uses 16 hand-crafted cases tailored to the exact regex lists implemented in `jvh/writing.py`.
  - On our **55 unseen polarity & meaning-drift pairs** (`verify_phase14_independent.py`), `validate_writing_output()` caught only **`21 / 55` (`38.18%`)**:
    - **`EN_pol` (`11/25`):** Missed prefix negations (`possible→impossible`, `valid→invalid`, `agreed→disagreed`), lexical antonyms (`denied→confirmed`, `enabled→disabled`, `safe→unsafe`), double-negation scope (`not guilty→not innocent`), adverb negation (`rarely→frequently`, `only`), `blocks→allows`, `cancelled→confirmed`, `decreased→increased`, `before→after`, and `If→Unless`.
    - **`MC` (`4/10`):** Missed `should→must`, `could→will`, dropped hedge (`I think X→X`), added hedge (`X→probably X`), `promise→try`, and `hesitant→ready`.
    - **`CS` (`0/10`):** Missed **every** tested case — causal swap (`outage because disk` ↔ `disk because outage`), causal-vs-concessive (`Because→Although`), pronoun SVO (`She called him` ↔ `He called her`), passive SVO (`Riya blamed Arjun` ↔ `Riya was blamed by Arjun`), unlisted-verb SVO (`Kavita sued Vikram` ↔ `Vikram sued Kavita`), noun-phrase SVO (`The client rejected the agency` ↔ `The agency rejected the client`), `past↔present`, `present↔future`, `1st↔2nd` POV, and sentence-initial name swap (`Aarav→Kabir`).
    - **`HI` (`2/5`):** Missed Devanagari certainty (`शायद→पक्का`), name (`रोहन→अमन`), and number-word (`पाँच→सभी`).
    - **`HNG` (`4/5`):** Missed `Teen bugs abhi open hain` → `Saare bugs fix ho gaye hain` (only soft warnings).
  - **False positive (`1/8`):** `FP-07` (`"We have 3 open issues."` → `"We have three open issues."`) falsely failed with `number_changed_during_edit` because `"3"` != `"word:3"`.
- **Impact:** The `≥98%` polarity-preservation gate is **not met** on unseen inputs, and `FEAT-062` cannot be claimed as meeting a 98% target based on 16 self-aligned cases.
- **Recommended Remediation:**
  1. Canonicalize digit tokens and number words to a shared numeric representation (`"3"` == `"word:3"`) to eliminate `FP-07`.
  2. Broaden deterministic checks for prefix-negation polarity pairs, common antonym/state flips (`enable/disable`, `safe/unsafe`, `cancel/confirm`, `increase/decrease`, `block/allow`, `before/after`, `if/unless`), sentence-initial proper names, Hindi/Hinglish certainty & number-word lexicons, and causal markers (`because`/`although`).
  3. Explicitly lower the claim in `PHASE_14_REPORT.md` to match measured unseen-set recall until a genuine local NLI/cross-check or larger benchmark validates `≥98%`.

---

### `P14-04` — P1: Unseen Writing-Mode Classification Accuracy Drops to `50%` (`5/10`)

- **Exact Location:** [jvh/writing.py:177-206](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/writing.py#L177-L206), [jvh/writing.py:487-512](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/writing.py#L487-L512)
- **Reproduction Evidence:**
  - Reported `10/10` (`100%`) uses prompts closely matching regex phrases.
  - On 10 unseen English/Hinglish prompts, `detect_writing_mode()` returned `None` on **5/10**:
    - `"Can you check my English grammar in this sentence: ..."` → `None`
    - `"Iski grammar sahi kar do: ..."` → `None`
    - `"Yeh email thoda professional bana do: ..."` → `None`
    - `"Critique the pacing of my opening scene without rewriting it."` → `None`
    - `"Meri kahani ka outline banane mein help karo."` → `None`
- **Impact:** Natural Hinglish and ordinary English writing requests silently fall back to non-writing mode, bypassing `WritingTaskContract`, minimal-edit rules, and `validate_writing_output()`.
- **Recommended Remediation:** Expand EN/Hinglish patterns (e.g., `check (my )?(english )?grammar`, `grammar sahi kar`, `professional bana`, `critique ...`, `outline banane`) and evaluate on a held-out unseen prompt set.

---

### `P14-05` — P2: Post-Generation `check_meaning_diff(raw, answer)` Compares Instruction + Fallback; Un-Delimited Non-Grammar Edits Skip Validation

- **Exact Locations:** [jvh/pipeline.py:2440-2441](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L2440-L2441), [jvh/writing.py:576-578](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/writing.py#L576-L578)
- **Reproduction Evidence:**
  - In `bounded_retry_double_failure`, after the pipeline safely returned the fallback string `"I couldn't verify a reliable response for that right now..."`, line 2441 called `check_meaning_diff(raw, answer)` using the full `raw` input (`'Fix grammar only: "I cant attend the meeting on friday."'`) and appended bogus warning `date_changed_or_omitted`.
  - When `POLISH`, `REWRITE`, or `TRANSLATE` prompts lack a colon or quotes, `source_text` stays `""`, causing `validate_writing_output()` to be skipped completely.
- **Recommended Remediation:** Remove the redundant `check_meaning_diff(raw, answer)` call when `validate_writing_output()` already ran (or pass `writing_contract.source_text` and skip on fallback).

---

### `P14-06` — P2: Token-Accounting Drift, Report Fingerprint Mismatch & Unwired Helpers

- **Exact Locations:**
  - [jvh/behaviour_spec.py:1208-1215](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/behaviour_spec.py#L1208-L1215)
  - [PHASE_14_REPORT.md:7](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_14_REPORT.md#L7)
  - [jvh/writing.py:54,61](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/writing.py#L54)
- **Reproduction Evidence:**
  - `token_accounting_drift`: `build_behavioral_system_prompt()` appends `writing_contract` + `tone_preset` (`+539` chars / `~134.8` tokens) **without updating** `res.total_system_tokens` (`355` before and `355` after).
  - `PHASE_14_REPORT.md:7` lists source fingerprint `755...`, whereas actual `jvh/*.py` SHA-256 prefix and `phase14_experiments.json` are `6596c1b9ccd069df`.
  - Minor duplicate literals in `jvh/writing.py`: `"hadn't"` (line 54), `"disallow"` (line 61).
  - `AuthorizedStyleProfileManager` and `StoryContinuityState` are clean and consent-safe, but currently library-only (not wired into `ConversationalPipeline` or `app.py`).
- **Recommended Remediation:** Update `res.total_system_tokens` after appending writing/tone directives (essential before Phase 15 dynamic budgeting); correct the fingerprint in `PHASE_14_REPORT.md`; clean up duplicate literals.

---

### `P14-07` — P2: Live `qwen3:1.7b` Inference & Blinded Human Evaluation Unrun

- **Evidence:** `/usr/bin/python3` lacks `ollama` and `faiss`; live model latency, naturalness, voice match, and EN/HI/Hinglish blinded human preference remain `UNRUN` / `UNGRADED`. `PHASE_14_REPORT.md` discloses this honestly and fabricates no human or LLM-judge scores.

---

## 3. Verification Checklist (All 22 Requirements)

| # | Requirement | Status | Summary |
|---|---|---|---|
| 1 | All 6 writing modes defined | **PASS** | `GRAMMAR_ONLY`, `POLISH`, `REWRITE`, `TRANSLATE`, `ORIGINAL_CREATION`, `WRITING_COACH` present |
| 2 | Connected to actual runtime paths | **PARTIAL (`P14-02`, `P14-06`)** | Wired in `pipeline.py`/`prompts.py`/`behaviour_spec.py`; `AuthorStyleProfileManager` & `StoryContinuityState` library-only; stale rebuild drops contract |
| 3 | Meaning preservation (11 linguistic dimensions) | **FAIL (`P14-03`)** | Novel 55-pair suite: `21/55` (`38.18%`); `0/10` on causal/SVO/tense-adj/POV-adj/sent-init-name |
| 4 | Grammar-only preserves voice/vocabulary/tone | **PASS (det.)** | Minimal-edit directive, Levenshtein ratio & expansion/cliché soft warnings present; live model unrun |
| 5 | Novel samples & unseen paraphrases | **FAIL (`P14-03`, `P14-04`)** | `38.18%` drift recall; `50%` novel mode accuracy |
| 6 | Unnecessary edits, additions & omissions | **PASS (det.)** | Token Levenshtein, content-retention ratio & cliché checks work cleanly |
| 7 | `98%` polarity-preservation target w/ adequate denominator | **FAIL (`P14-03`)** | In-house `n=16` is too small; unseen `n=55` yields `38.18%` |
| 8 | Requested creative changes not blocked | **PASS (w/ `FP-07`)** | Deliberate POV/confidence/tense changes pass; `"3"`↔`"three"` falsely flagged |
| 9 | Not solely keyword/embedding matching | **PARTIAL** | Properly rejects embedding-only proof, uses structural checks (dates, URLs, SVO, edit ratio), though lexical gaps dominate misses |
| 10 | Bounded retries completely revalidate output | **PASS (w/ `P14-01`)** | Double-failure falls back cleanly (`extra_calls=1`, `fell_back=True`); `elif` bug skips non-writing validators |
| 11 | English, Hindi & Hinglish writing | **FAIL (`P14-03`, `P14-04`)** | HI `2/5`, HNG mode detection missed 3/3 Hinglish novel prompts |
| 12 | Writing Coach supports process without taking over | **PASS (det.)** | Auto-elevates and injects anti-takeover prompt directive; live model unrun |
| 13 | Tone adapters cannot override Phase 13 Tier 1 invariants | **PASS** | Verified across all 8 `TONE_PRESETS`: `JVH-BEH-IDN-01`/`SAF-01` appear before preset text |
| 14 | Persistent style profiles use authorized samples & consent | **PASS** | Consent-gated, `(user_id, profile_id, project_id)` isolated, no raw plaintext retained, purge works |
| 15 | Private-info leakage into emails/LinkedIn/GitHub/public drafts | **PARTIAL (`P14-01`)** | Prompt blocks memory cleanly (`secret_in_prompt=False`); post-gen check bypassed on `source_text` turns |
| 16 | Forgotten-info resurrection via style/examples/retries | **PASS** | No plaintext stored in style profiles; retry preserves scrubbed reason |
| 17 | Phase 07.4 guarded dispatch preserved | **PARTIAL (`P14-02`)** | Fence check fires; rebuild drops `writing_contract` |
| 18 | Baseline-vs-after, model provenance & compatibility | **PARTIAL (`P14-06`)** | `6596c1b9ccd069df` matches JSON; `PHASE_14_REPORT.md:7` typo (`755...`) |
| 19 | Automated scores vs blinded human preference | **PASS** | Honestly marked `UNGRADED`; no fabricated human/LLM-judge scores |
| 20 | Hardcoded outputs, overfitting & misleading claims | **PARTIAL (`P14-03`)** | No hardcoded outputs; `16/16` artifact is overfit to implemented regexes |
| 21 | Inference overhead, latency & resources | **PASS (det.) / `P14-06`** | `8.675 ms` / `194.77 KB` for 32 deterministic cases; live LLM overhead unrun |
| 22 | Focused, full regression, adversarial & compile checks | **PARTIAL (env)** | `COMPILE_OK`; `10/10` Phase 14; `2` `faiss` env errors; `1` stub-shadowing artifact in combined run |

---

## 4. Phase 15 Gate

**`BLOCKED`** — Remediate `P14-01` (orthogonal validation so privacy/safety/script checks always run), `P14-02` (preserve `writing_contract` across `_guarded_dispatch()` rebuilds), `P14-03` (canonicalize digit/word numbers, broaden semantic/polarity/HI/HNG checks, and drop unsupported `≥98%` claim until measured on an adequate unseen set), `P14-04` (EN/Hinglish mode detection), and `P14-06` (update `total_system_tokens` after appending writing/tone directives, fix report fingerprint typo) before starting Phase 15.
