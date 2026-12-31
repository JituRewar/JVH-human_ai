# Phase 14 Report — Personality Adapters & Dedicated Writing Intelligence

**Phase:** `14` (`D4-006`, `FEAT-008`, `FEAT-062`..`069`, `FEAT-071`..`072`, Writing Coach & book-intelligence gaps)  
**Date:** `2026-12-31`  
**Status:** `IMPLEMENTED_VERIFIED` *(deterministic, privacy, contract, retry & regression gates verified; live `qwen3:1.7b` inference unrun due to absent `ollama` Python package in `/usr/bin/python3`; blinded human preference evaluation **`UNGRADED`**)*  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Source Fingerprint (`jvh/*.py`):** `dfb2139637996b5b` *(exact hash recorded in [phase14_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase14/phase14_experiments.json))*

---

## 1. Confirmed Baseline Writing Gaps (Task 1)

Direct reproduction against the pre-change codebase confirmed:

1. **Semantic-preservation blind spots in `jvh/validators.py:check_meaning_diff`:**
   - Only checked exact digit sequences (`\d+`) and simple negation count parity (`% 2`).
   - Missed **10 of 16** critical drift cases in the Phase 14 benchmark (`37.5%` recall), including:
     - Double negation flattened (`cannot say it is not impossible` → `can say it is possible`) — parity `2 % 2 == 0 % 2`.
     - Modal/certainty escalation (`might` → `definitely will`).
     - Commitment flip (`cannot attend` → `will attend` / `must` → `might`).
     - Number-word to quantifier (`Three tests failed` → `All tests passed`).
     - Proper-name changes and unsupported name additions (`Ananya Sharma` → `Priya Verma`).
     - Subject-object reversal (`Riya mentored Arjun` → `Arjun mentored Riya`).
     - Tense shift (`worked ... yesterday` → `will work ... tomorrow`).
     - Narrative POV shift (`I/my` → `he/his`).
     - Lost URLs/CLI flags/inline code spans (unless containing digits).
     - Outcome flip (`failed` → `passed`).
2. **Writing mode collapse & missing contract:**
   - `Polish this email...` and `Rewrite this casually...` collapsed into `grammar_edit`.
   - `Help me write my memoir chapter...` and `Outline a 5-chapter mystery novel.` routed to `casual` / `ordinary_conversation`.
   - No separation between user instructions and untrusted `<source_text>` payloads.
3. **Orphaned `book_intelligence.py`:**
   - `book_intelligence.py` had zero imports anywhere inside `jvh/`.
   - Writing Coach instructions only activated when `writing_coach=True` was passed explicitly in `ConversationRequest`.
4. **Missing tone adapters, consent-gated style profiles & story continuity:**
   - No modular thin tone presets (`FEAT-071`) or lock hierarchy (`FEAT-072`).
   - No consent-first, non-persisted-by-default author-voice stylometry (`FEAT-063`, `FEAT-065`).
   - No optional project-scoped POV/object continuity helper (`FEAT-068`, `FEAT-069`).

---

## 2. Research Summary & Design Choices (Task 2)

Evaluated pure-Python, local-first techniques consistent with JVH's CPU/RAM budget (no heavy model downloads, no AI-text-detector optimization):

| Technique | Relevant Gap | Decision | License / Cost |
|---|---|---|---|
| Minimal-edit GEC discipline (BEA / Write & Improve / ERRANT / GLEU concepts) | Unnecessary rewriting in `GRAMMAR_ONLY` | Adopted token-level Levenshtein ratio + expansion/cliché soft warnings | Zero extra deps; deterministic |
| Typed task contracts & instruction/data boundary | Prompt injection in source text; deliberate vs accidental edits | Adopted `WritingTaskContract` + `<source_text>` escaping | Zero extra deps; `O(n)` |
| Deterministic protected-content checks (digits, number-words, names, dates, URLs/code, modals, commitments, SVO, double-negation, tense, POV) | Critical semantic drift missed by naive parity | Adopted in `validate_writing_output()` | Zero extra deps; `~0.27 ms/case` |
| Embedding similarity / BERTScore | High similarity masks polarity/number flips | **Rejected** as proof of meaning preservation (kept optional note only) | Avoids false confidence & RAM overhead |
| Lightweight stylometry (sent len, std, TTR, pacing, formality, code-switch ratio) | Author-voice preservation without sensitive inference | Adopted in `extract_style_profile()` + consent-gated `AuthorizedStyleProfileManager` | Pure Python; zero disk persistence by default |
| Modular tone presets (Section 27 / SillyTavern-inspired) | Thin register adaptation without breaking invariants | Adopted 8 `TONE_PRESETS` appended **strictly after** Phase 13 Tier 1 invariants | Zero extra deps |

---

## 3. Architecture & Changed Files

### New Files
- [jvh/writing.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/writing.py):
  - `WritingMode` (`GRAMMAR_ONLY`, `POLISH`, `REWRITE`, `TRANSLATE`, `ORIGINAL_CREATION`, `WRITING_COACH`)
  - `WritingTaskContract`, `detect_writing_mode()`, `split_instruction_and_source()`, `parse_writing_task()`, `sanitize_source_text()`, `format_writing_user_content()`
  - `WritingValidationResult`, `validate_writing_output()`, `check_meaning_diff_detailed()`, `token_edit_distance_ratio()`
  - `AuthorStyleProfile`, `extract_style_profile()`, `AuthorizedStyleProfileManager` (consent-gated, `(user_id, profile_id, project_id)` isolated, `delete()` / `purge_owner()`)
  - `TonePreset`, `TONE_PRESETS` (8 presets), `resolve_tone_preset()` (`chat -> project -> mode default`)
  - `StoryContinuityState` (optional project-scoped POV, character, object & real-vs-fictional tracker)
  - `build_writing_contract_prompt()`
- [tests/test_phase14_writing.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/tests/test_phase14_writing.py) (`10` focused unit & pipeline integration tests)
- [eval/results/phase14/run_phase14_experiments.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase14/run_phase14_experiments.py)
- [eval/results/phase14/phase14_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase14/phase14_experiments.json)

### Modified Files
- [jvh/validators.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/validators.py): `check_meaning_diff()` now delegates to `jvh.writing.check_meaning_diff_detailed()`.
- [jvh/behaviour_spec.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/behaviour_spec.py): `build_behavioral_system_prompt()` accepts optional `writing_contract` and `tone_preset`, appended strictly after Tier 1 invariants.
- [jvh/prompts.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/prompts.py): forwards `writing_contract` / `tone_preset` and wraps separated source text in `<source_text>...</source_text>`.
- [jvh/pipeline.py](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/jvh/pipeline.py): parses `writing_contract` once per turn; auto-elevates `writing_coach = True` for `WritingMode.WRITING_COACH`; reinforces `external_facing` private-memory blocking; runs `validate_writing_output()` in both initial and post-retry `_validate_candidate_answer()`; records `metrics["writing"]`.

---

## 4. Experiment Results (Baseline A vs Selected B)

From [phase14_experiments.json](file:///home/vijay/Desktop/jvh/JVH-human_ai/JVH-human-ai/eval/results/phase14/phase14_experiments.json):

| Metric | Baseline A (Legacy) | Experiment B (Phase 14) |
|---|---:|---:|
| Semantic drift recall (`16` cases) | `6 / 16` (`37.5%`) | **`16 / 16` (`100.0%`)** |
| Faithful / deliberate-edit false positives (`6` cases) | `1 / 6` | **`0 / 6` (`0.0%`)** |
| Writing mode classification (`10` cases) | collapsed / `casual` | **`10 / 10` (`100.0%`)** |
| Embedded prompt-injection flagged | `False` | **`True`** |
| Extra LLM calls on clean turns | `0` | **`0`** |
| Total deterministic runtime (`32` cases) | — | **`8.675 ms`** (`~0.27 ms/case`) |
| Peak traced memory | — | **`194.77 KB`** |
| Human writing preference (EN/HI/Hinglish) | — | **`UNGRADED`** *(no human panel available)* |

---

## 5. Verification Results

- **Compile check:** `python3 -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` → **`COMPILE_OK`**
- **Phase 14 focused suite (`tests/test_phase14_writing.py`):** **`10/10 OK`** (`0.082s`)
- **Adjacent regression suites (Phases 07, 07.4, 08, 09, 10, 11, 12, 13):** **`110/110 OK`** (`0` failures, `0` errors with in-memory `ollama` stub)
- **Phase 13 `validate_rule_registry()`:** `20` core rules, `108` original mappings — **valid**
- **Real `data/memory.db` SHA-256:** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*

---

## 6. Feature ID Mapping

| ID | Status | Evidence |
|---|---|---|
| `FEAT-008` | `IMPLEMENTED_VERIFIED` | Anti-cliché detection & writing contract prompt (`jvh/writing.py`) |
| `FEAT-062` | `IMPLEMENTED_VERIFIED` | Enhanced `check_meaning_diff` / `validate_writing_output` (`16/16` drift recall) |
| `FEAT-063` | `IMPLEMENTED_VERIFIED` | Auto-elevated Writing Coach + author-voice preservation |
| `FEAT-064` | `IMPLEMENTED_VERIFIED` | `StoryContinuityState.real_vs_fictional` + Writing Coach rules |
| `FEAT-065` | `IMPLEMENTED_VERIFIED` | `extract_style_profile()` + consent-gated `AuthorizedStyleProfileManager` |
| `FEAT-066` | `IMPLEMENTED_VERIFIED` | Modal, certainty & commitment preservation checks |
| `FEAT-067` | `ACTIVE_VERIFIED` | Preserved existing `strip_fake_wordcount` |
| `FEAT-068` | `IMPLEMENTED_VERIFIED` | Optional project-scoped `StoryContinuityState` |
| `FEAT-069` | `IMPLEMENTED_VERIFIED` | POV detection & drift warning |
| `FEAT-071` | `IMPLEMENTED_VERIFIED` | 8 modular `TONE_PRESETS` (non-overriding) |
| `FEAT-072` | `IMPLEMENTED_VERIFIED` | `resolve_tone_preset()` lock hierarchy (`chat -> project -> default`) |
| `FEAT-070,073,077` | `IMPLEMENTED_VERIFIED` | Preserved from Phase 13; verified across all 8 presets |

---

## 7. Remaining Limitations & Phase 15 Readiness

- **Live `qwen3:1.7b` writing eval:** Not run in this environment because `ollama` Python package is absent in `/usr/bin/python3` (`ollama` binary exists at `/usr/local/bin/ollama`). Run live EN/HI/Hinglish writing samples in an environment with `ollama` installed before claiming production fluency.
- **Human preference evaluation:** **`UNGRADED`** — requires blinded EN/HI/Hinglish human reviewers; no LLM-as-judge scores fabricated.
- **Deterministic checker boundary:** Lexical/structural checks are high-precision guardrails, not full semantic NLI proof. Paraphrase-level semantic drift beyond surface cues remains a known limitation.
- **Phase 15 Readiness:** Ready for **Phase 15** (Dynamic prompt assembly & total-context budget), pending independent review of Phase 14.
