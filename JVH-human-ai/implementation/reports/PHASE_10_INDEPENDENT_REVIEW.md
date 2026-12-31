# Phase 10 Independent Review — Hindi/Hinglish, Colloquial Typos, Continuity & Register

**Reviewer Role:** Independent Multilingual AI Researcher, Native Hindi/Hinglish Language Specialist, Computational Linguist & Senior Python Code Reviewer  
**Date:** `2026-12-31`  
**Reviewed Against:**
- [JVH_Phase_Wise_Implementation_Prompts.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/JVH_Phase_Wise_Implementation_Prompts.md)
- [JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md)
- [PHASE_10_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_10_REPORT.md)
- [PHASE_09_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_09_INDEPENDENT_REVIEW.md)
- [jvh/language.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/language.py), [jvh/validators.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/validators.py), [jvh/intent.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/intent.py), [jvh/dialogue_state.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/dialogue_state.py), [jvh/prompts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/prompts.py), [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py)
- [multilingual_eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase10/multilingual_eval_suite.py), [run_phase10_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase10/run_phase10_experiments.py), [phase10_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase10/phase10_experiments.json)

**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Constraints Respected:** Zero application source code modified, temporary SQLite databases & synthetic sentinels only, no models downloaded, no model tags modified, Phase 11 not started.

---

## Final Verdict

**`APPROVED_WITH_MINOR_FOLLOWUPS`**

Phase 10 satisfies its core architectural, safety, privacy, continuity, and deterministic detection gates without introducing P0 blockers:
- **Reported denominators & metrics verified:** `Exp B` (`LanguageContext`) achieves **`120/120` (`100.0%`)** on [multilingual_eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase10/multilingual_eval_suite.py) (`60/60` dev multilingual + `0/60` (`0.0%`) English false positives) at **`0.0304 ms/turn`**, **`0 MB`** RSS overhead, and **`0`** extra LLM calls (vs `Exp A`: `96/120`, `80.0%`, and `Exp C` MiniLM: `69/120`, `57.5%`, `30/60` EN-FP, `+312.8 MB` RSS).
- **Regression, compile & privacy gates pass:** **`251/251`** automated tests pass (`238/238` in `tests/` + `13/13` in `test_profile_memory.py`, including `110/110` focused Phase 07–10 & privacy tests) with **`0` `ResourceWarning`s** and **`COMPILE_OK`**.
- **Privacy, authorization & Phase 07.4/08 guarantees preserved:** Multilingual memory writes (`"yaad rakhna..."`) still require `allow_facts=True` consent, `"mera naam bhool jao"` cleanly deletes stored facts, `LanguageContext.to_dict()` / `IntentDecision.to_dict()` emit zero user plaintext, and off-topic Hinglish chats with a PDF open trigger **`0`** false RAG calls.
- **Honest separation of detection vs. fluency:** `PHASE_10_REPORT.md` and `phase10_experiments.json` explicitly mark `human_naturalness_review` as **`UNGRADED`** (`PENDING_NATIVE_HUMAN_REVIEW`) and document `qwen3:1.7b` (`1.7B Q4_K_M`) generation limitations.

Independent adversarial testing on **95 unseen novel cases** (`40` novel multilingual/typo/ambiguous/override/continuity + `55` novel English negative controls) and live `qwen3:1.7b` probes uncovered **4 P1 follow-ups** and **1 P2 follow-up** that should be tracked and resolved alongside Phase 11.

---

## 1. Automated Verification Summary

| Check | Command / Script | Result |
|---|---|---|
| Compile check | `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` | **`COMPILE_OK` (exit 0)** |
| Full unit suite (`-W always::ResourceWarning`) | `.venv/bin/python -W always::ResourceWarning -m unittest discover -s tests` | **`238/238 OK`** (`3.689s`, `0` `ResourceWarning`s) |
| Focused Phase 07–10 & privacy suite | `test_profile_memory.py` + `test_phase07_*` + `test_phase08_*` + `test_phase09_*` + `test_phase10_*` | **`110/110 OK`** (`0.545s`, `0` `ResourceWarning`s) |
| Independent unseen novel suite + edge cases + live probes | [verify_phase10_independent.py](file:///home/jitendra-rewar/.gemini/antigravity/brain/6b2ce6b0-f0b1-43b0-855c-bcd906e1bd54/scratch/verify_phase10_independent.py) | **`34/40` (`85.0%`)** novel multilingual; **`1/55` (`1.82%`)** novel EN explicit-FP; `0.0314 ms/turn`; `+0.03 MB` RSS; `0` off-topic RAG; `0` telemetry leaks |

---

## 2. Detailed Findings (P0 / P1 / P2)

*No P0 blockers found.*

### `P10-01` — P1: `normalize_query_for_retrieval()` Mutates Fenced Code Blocks and English `"me"` Token (`2/5` Preservation)

- **Exact Location:** [jvh/language.py:258-281](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/language.py#L258-L281) (`normalize_query_for_retrieval`)
- **Reproducible Evidence:**
  - Input: ```` ```python\nkya = 1\nhai = 2\n```\nisme kya error h? ````
    - Output: ```` ```python what = 1 is = 2 ``` isme what error is ```` — mutates Python identifiers `kya` and `hai` inside the fenced code block because `query.split()` splits across code blocks.
  - Input: `"Tell me about failure in Chapter 2 yaar."`
    - Output: `"Tell in about failure in Chapter 2"` — `_RETRIEVAL_NORM_MAP["me"] = "in"` mutates the English pronoun `"me"` into `"in"`.
  - Input: `"Python me `main()` function kya krta h?"`
    - `"krta"` is not in `_RETRIEVAL_NORM_MAP`, leaving `"krta"` unnormalized while `"h"` becomes `"is"`.
- **Recommended Remediation:** Preserve fenced (```` ```...``` ````) and inline (`` `...` ``) code spans verbatim before word-level mapping, and avoid mapping `"me"` → `"in"` when preceded by English verbs (`tell me`, `give me`, `show me`, `help me`, `for me`).

---

### `P10-02` — P1: `detect_explicit_language_request()` Over-Triggers on Narrative `"in <lang>"` and Picks First Match on Contrasting Switches

- **Exact Location:** [jvh/language.py:284-296](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/language.py#L284-L296)
- **Reproducible Evidence:**
  - `N-EXP-01`: `"Mujhe Hindi mein nahi, English mein batao."` → returns `explicit_requested_language="hindi"` (`response_language="hindi"`) instead of `"english"`, because `re.search` stops at `"Hindi mein"` before `"nahi, English mein"`.
  - `N-EXP-05`: `"He spoke in Hindi during the entire presentation."` → returns `explicit_requested_language="hindi"` (past-tense narrative).
  - `N-EXP-06`: `"I grew up in the Hindi heartland of India."` → returns `explicit_requested_language="hindi"` (`\bin\s+the\s+Hindi\b`).
  - `N-EN-16`: `"Wo is a typo for woe in old English texts."` → returns `explicit_requested_language="english"` (`\bin\s+old\s+English\b`).
- **Recommended Remediation:** Require an imperative/request cue (`reply`, `answer`, `explain`, `write`, `speak`, `translate`, `switch`, `batao`, `bolo`, `likho`) or `mein/me` postposition, respect negation (`nahi`, `not`), and select the final affirmative language when two languages are contrasted.

---

### `P10-03` — P1: Heavy SMS Vowel-Drop Hinglish & 2-Word Ambiguous Roman Hindi Missed (`34/40`, `85.0%` on Unseen Novel Suite)

- **Exact Location:** [jvh/language.py:66-127, 200-226](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/language.py#L66-L127) (`UNAMBIGUOUS_HINGLISH_MARKERS`, `_HINGLISH_PHRASE_RE`, `_HINGLISH_MORPH_RE`)
- **Reproducible Evidence:**
  - `N-RH-04`: `"kch smj ni aara h yr"` → classified as `ENGLISH` (`response_language="english"`) because SMS contractions `kch`, `smj`, `ni`, `aara`, `yr` are missing from the marker/morphology sets.
  - `N-AMB-01`: `"sun na"` → `ENGLISH` (`safe_default`).
  - `N-AMB-03`: `"de do"` → `ENGLISH` (`safe_default`).
- **Recommended Remediation:** Add common SMS vowel-drop tokens (`kch`, `smj`, `ni`, `aara`, `aari`, `yr`, `bje`, `subh`, `mnn`, `chkkr`) to `UNAMBIGUOUS_HINGLISH_MARKERS` / `_HINGLISH_MORPH_RE`, and add 2-word Roman Hindi imperatives (`sun na`, `de do`, `le lo`, `aa ja`, `kar de`, `bta de`) to `_HINGLISH_PHRASE_RE`.

---

### `P10-04` — P1: `validate_unicode_and_scripts()` Does Not Flag Pure-English Replies on Hinglish Turns & Penalizes Short Hindi Prose + Code

- **Exact Locations:** [jvh/validators.py:488-550](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/validators.py#L488-L550) (`_devanagari_ratio`, `validate_unicode_and_scripts`)
- **Reproducible Evidence:**
  - **False Pass on Pure-English Replies:** In both [phase10_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase10/phase10_experiments.json) (`LIVE-P10-01`, `LIVE-P10-CONT-1`, `LIVE-P10-CONT-2`) and our independent live probes (`LIVE-IND-01`, `LIVE-IND-02`), `qwen3:1.7b` responded in **100% pure English** to Hinglish prompts, yet `validate_unicode_and_scripts()` returned `(True, None, None)` because it only checks for Devanagari leakage, not Hinglish presence.
  - **False Fail on Hindi + Code:** For `"यहाँ एक सरल उदाहरण है:\n```python\ndef my_decorator(func):\n...\n```"`, `_devanagari_ratio()` includes all ASCII letters inside the Python block, yielding `< 0.25` and falsely returning `(False, "script_mismatch_hindi", ...)`.
- **Recommended Remediation:** Strip fenced/inline code blocks and URLs before computing `_devanagari_ratio()`, and for `effective_target == "hinglish"` on non-trivial replies (`>= 8` words), verify minimal Hinglish/Roman-Hindi presence before reporting script/language compliance.

---

### `P10-05` — P2: Duplicate `classify_intent()` Call in `jvh/pipeline.py` (Carried from `P09-04`) & Hardcoded Garbled-Hindi List

- **Exact Locations:** [jvh/pipeline.py:1750-1770](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L1750-L1770), [jvh/validators.py:478-484](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/validators.py#L478-L484)
- **Reproducible Evidence:** `pipeline.py:1750` calls `route_message(raw, ...)` and line `1752` immediately calls `classify_intent(raw, ...)` a second time. Separately, `_GARBLED_HINDI_TOKENS` in `jvh/validators.py:478-484` lists 5 fixed strings (`नेपोलीयन`, `संघर्षक`, `संदर्शन किया जात है`, `बहुत साथ में`, `डिकॉर्ट`), which did not catch live `qwen3:1.7b` garbling in `LIVE-P10-04` (`"एक दिशा वाले प्रतिसंचार"`) or `LIVE-IND-04` (`"SQL injection एक बाइनरी है..."`, though `broken_unicode` `\ufffd` was caught).
- **Recommended Remediation:** Consolidate `route_message` + `classify_intent` into a single call in `jvh/pipeline.py`, and continue keeping native fluency marked `UNGRADED` until native-speaker human evaluation is performed.

---

## 3. Verification Checklist Across All 21 Requirements

| # | Requirement | Status | Observed Evidence |
|---|---|---|---|
| 1 | Reported LID accuracy & denominators | **PASS** | `120/120` (`100.0%`) on `multilingual_eval_suite.py` (`60` dev + `60` EN neg controls) vs Exp A `96/120` (`80.0%`) & Exp C `69/120` (`57.5%`) |
| 2 | Test English, Roman Hindi, Devanagari, Hinglish | **PASS** | All 4 covered in both `multilingual_eval_suite.py` and novel unseen suite |
| 3 | Unseen informal spellings, typos, ambiguous Roman Hindi | **PARTIAL (`P10-03`)** | `34/40` (`85.0%`) on unseen novel suite; SMS contractions (`kch smj ni aara h yr`) & 2-word (`sun na`, `de do`) missed |
| 4 | English false-positive rates | **PASS** | `0/60` (`0.0%`) on suite; `0/55` (`0.0%`) language FP (`1/55` = `1.82%` explicit-tag FP on `"in old English"`, `P10-02`) on novel controls |
| 5 | Contextual language continuity across turns | **PASS** | `"Okay."`, `"Why?"`, `"Go ahead."`, `"2nd one"` inherit `previous_language` (`hinglish`/`hindi`); verified in unit & live probes |
| 6 | Explicit current-turn override | **PARTIAL (`P10-02`)** | Standard switches pass; negated contrast `"Mujhe Hindi mein nahi, English mein batao."` picked `"hindi"` |
| 7 | Quoted language instructions ignored | **PASS** | `'He said "reply in Hindi"'`, `'My manager wrote "answer in Hindi only"'`, `'He wrote "reply in Hindi" ...'` all stayed `english` |
| 8 | Translation, rewriting, fiction, technical code | **PASS** | `route_mode="translation"` verified; technical code/URLs preserved in detection |
| 9 | Normalization preserves content, code, URLs, IDs, numbers, negation | **PARTIAL (`P10-01`)** | `4/4` on suite; `2/5` on novel stress checks (code block `kya`/`hai` mutated; English `"me"` → `"in"`) |
| 10 | Garbled Hindi, script mixing, CJK, repetition | **PARTIAL (`P10-04`, `P10-05`)** | CJK/Hangul/Cyrillic/Arabic, `\ufffd`, 4-gram loops caught; pure-English replies on Hinglish turns & Hindi+code ratio need fixes |
| 11 | Multilingual retrieval against authorized English docs | **PASS** | Hinglish query normalized & retrieved `[Page 12]` in `ConversationalPipeline` |
| 12 | No increase in irrelevant RAG calls | **PASS** | `0` RAG calls on off-topic Hinglish emotional/technical turns while `book_hash` open |
| 13 | Separate detection accuracy from response fluency | **PASS** | Explicitly separated in `PHASE_10_REPORT.md` & `phase10_experiments.json`; `qwen3:1.7b` English bias & Hindi garbling documented |
| 14 | Genuine native-speaker assessment | **PASS (honest)** | Marked `UNGRADED` (`PENDING_NATIVE_HUMAN_REVIEW`); no fake model-generated human scores |
| 15 | Hardcoded mappings & benchmark overfitting | **FLAGGED (`P10-03`, `P10-05`)** | `100%` on dev suite vs `85%` on unseen SMS/ambiguous Roman Hindi; 5 hardcoded `_GARBLED_HINDI_TOKENS` |
| 16 | Verify 95% detection & <2% EN-FP targets | **PASS (qualified)** | Met on `multilingual_eval_suite.py` (`100%` / `0%`); `<2%` EN-FP met on novel controls (`1.82%`), unseen novel detection `85.0%` |
| 17 | Multilingual memory & deletion preserve authorization | **PASS** | Consent required (`0` stored when `allow_facts=False`); `"yaad rakhna..."` & `"mera naam bhool jao"` work cleanly when consented |
| 18 | Check language state, caches, aux calls for privacy leaks | **PASS** | `0` plaintext in `LanguageContext.to_dict()` / `IntentDecision.to_dict()`; `0` auxiliary LLM calls |
| 19 | Phase 07.4 guarded dispatch & Phase 08 state integrity | **PASS** | `110/110` focused Phase 07–10 tests pass; `DialogueState.language` persisted safely |
| 20 | Additional inference calls, latency, CPU/RAM overhead | **PASS** | `0` extra LLM calls; `0.0304–0.0314 ms/turn`; `+0.03 MB` RSS |
| 21 | Focused tests, full regression, privacy tests, compile | **PASS** | `COMPILE_OK`; `238/238` + `13/13` = `251/251 OK`; `110/110` focused; `0` `ResourceWarning`s |

---

## 4. Approval & Phase 11 Gate

Phase 10 is **`APPROVED_WITH_MINOR_FOLLOWUPS`** for proceeding to **Phase 11 (Emotional continuity & sensitive-turn safety)**.  
Before or alongside Phase 11, address **`P10-01`** (preserve code blocks & English `"me"` in `normalize_query_for_retrieval`), **`P10-02`** (require request cues & handle negated switches in `detect_explicit_language_request`), **`P10-03`** (expand SMS/2-word Roman Hindi coverage), **`P10-04`** (exclude code from `_devanagari_ratio` & flag pure-English replies on Hinglish turns), and **`P10-05`** (remove duplicate `classify_intent` call in `jvh/pipeline.py`).

