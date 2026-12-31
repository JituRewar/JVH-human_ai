# Phase 10 Report — Hindi/Hinglish, Colloquial Typos, Continuity & Register

**Date:** `2026-12-31`  
**Phase Status:** **`IMPLEMENTED_VERIFIED` *(deterministic & pipeline gates verified; native human naturalness review explicitly `UNGRADED` — awaiting independent verification)***  
**Model Frozen for Evaluation:** `qwen3:1.7b` (digest `8f68893c685c`, `Q4_K_M`, `think=False`, `num_ctx=4096`)  
**Git HEAD:** `8fbbf088b8b9c4c09fae472d7a34eccb743e59f5`  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Phase 11 Started:** **No.** · **Models Downloaded:** **No.** · **Fine-Tuning:** **No.** · **Git Commit/Push:** **No.**

---

## 1. Confirmed Multilingual Gaps (Task 1)

Reproduced against pre-Phase-10 `jvh/language.py`, `jvh/intent.py`, `jvh/validators.py`, `jvh/prompts.py`, `jvh/pipeline.py`, and live `qwen3:1.7b`:

| Gap | Status | Pre-Phase-10 Observed Evidence |
|---|---|---|
| Informal Hindi / short Hinglish phrases missed (`bas sun lo yaar`, `rehne de bhai`, `ho gaya kaam`, `kyu krna h?`, `btao na`, `ruk jao`) | **CONFIRMED** | All 6 classified as `english` by `detect_language()` because marker thresholds ignored single-word + phrase/morphological cues. |
| `"Hinglish mein batao"` explicit request missed | **CONFIRMED** | `detect_explicit_language_request()` only matched `hinglish me`, returning `None` for `"Hinglish mein"`. |
| Quoted language instructions override actual user request | **CONFIRMED** | `'He said "reply in Hindi" in his email, can you summarize?'` returned `explicit_language="hindi"`. |
| Language continuity lost across short follow-ups (`"Okay."`, `"Continue."`, `"Why?"`) | **CONFIRMED** | `classify_intent()` ignored `DialogueState.language`, resolving `"Okay."` in a Hinglish session to `english`. |
| Devanagari script leakage & technical term garbling in Hinglish (`qwen3:1.7b`) | **CONFIRMED** | Live `"Hinglish mein batao, Python decorator kya hota hai?"` produced Devanagari Hindi with garbled `"डिकॉर्ट"` / `"फंकशन"`. |
| Unintended CJK/foreign script & garbled Hindi validation in active pipeline | **CONFIRMED** | `jvh/validators.py` lacked CJK/Hangul/Cyrillic/Arabic, `\ufffd`, and Devanagari-in-Hinglish checks; `detect_repetition_loop` used `n=5` instead of `n=4`. |
| Hinglish RAG query normalization orphaned in root `multilingual.py` | **CONFIRMED** | `jvh/pipeline.py` `_conditional_retrieve()` passed raw Roman Hindi queries without auxiliary English-keyword normalization. |
| Historical garbled Hindi (`DEV-HI-01` / `DEV-MEM-02`) | **PARTIAL** | Caught in Phase 03 offline grader (`_GARBLED_HINDI_PATTERNS`), not yet wired into live `jvh/validators.py` retry guard. |

---

## 2. Multilingual & Code-Mixed NLP Research Summary (Task 2)

| Source / Method | Core Mechanism | Applicable JVH Gap | Expected Benefit | Compute / Resource | License / Usage | Limitations |
|---|---|---|---|---|---|---|
| **IndicNLP Library** (Kunchukuttan) | Unicode NFC, nukta/ZWJ/ZWNJ, danda `।` normalization | Broken Unicode, Devanagari normalization | Clean canonical input without mutating code/URLs | `<0.01 ms`, pure Python | **MIT License** | Does not handle Romanized Hinglish |
| **AI4Bharat IndicLID** (*Bhasha-Abhijnaanam*) | Two-stage linear + BERT LID for 47 classes (`hin_Latn`, `hin_Deva`, `eng_Latn`) | Roman Hindi vs English vs Devanagari | Disambiguates Roman Hindi from English | Full BERT too heavy; **pattern/morphology adopted** | **MIT License** | Full model adds >400 MB RAM |
| **AI4Bharat IndicTrans2 / IndicXlit** | 18-layer Transformer + Roman-to-Devanagari transliteration | Cross-lingual EN↔HI | High-quality translation | 200M–1B params (**not installed** per CPU/RAM constraint) | **MIT License** | Too heavy for local 1.7B CPU budget |
| **Google Research Dakshina** | Native-script + Romanized lexicons & parallel sentences | Romanized Hindi spelling variants (`smjh`, `nhi`, `mhuje`) | Informs vowel-dropping & phonetic spelling patterns | Zero runtime cost (design patterns only) | **CC BY-SA 4.0** (no training performed) | Monolingual transliteration, not code-mixed |
| **LinCE & GLUECoS** | Code-mixed LID, POS, NER, QA benchmarks | Hinglish code-mixing & English false positives | Separates unambiguous markers from English-ambiguous tokens (`sun`, `main`, `par`, `hum`, `mat`) | Zero runtime cost | Academic benchmarks | Social-media noise differs from assistant chat |

---

## 3. Structured `LanguageContext` & Continuity Architecture (Tasks 4–10)

Implemented in [jvh/language.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/language.py) and integrated with [jvh/dialogue_state.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/dialogue_state.py), [jvh/intent.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/intent.py), [jvh/prompts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/prompts.py), [jvh/validators.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/validators.py), and [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py):

- **`LanguageContext` Contract:** Separates `detected_language` (`ENGLISH`, `HINDI_DEVANAGARI`, `HINDI_ROMAN`, `HINGLISH`, `MIXED_OTHER`, `UNKNOWN`), `script` (`latin`, `devanagari`, `mixed`, `other`, `unknown`), `code_mixing_detected`, `code_mixing_ratio`, `explicit_requested_language`, `previous_conversational_language`, `current_task_language`, `response_language`, `register` (`respectful_formal`, `casual_friend`, `neutral`), `confidence`, `normalization_eligible`, `is_short_followup`, and `resolution_source`. `to_dict()` emits zero user plaintext.
- **Priority Order:** (1) Explicit current-turn instruction outside quotes > (2) Current task language > (3) Current-turn detection / conversation continuity for short follow-ups (`"Okay."`, `"Continue."`, `"Why?"`) > (4) Previous conversational language > (5) Authorized saved preference > (6) Safe default (`"english"`).
- **Disambiguated Informal Hindi & Hinglish Detection:** Separates `UNAMBIGUOUS_HINGLISH_MARKERS` from `AMBIGUOUS_ROMAN_TOKENS` (words valid in English like `par`, `hum`, `sun`, `main`, `mat`, `log`, `no`, `me`, `do`, `hi`), combined with `_HINGLISH_PHRASE_RE` (`bas sun`, `rehne de`, `ho gaya`, `kar raha`, `ruk jao`, `chhod ye`) and `_HINGLISH_MORPH_RE`.
- **Non-Destructive Normalization:** `raw` user text is never rewritten. `normalize_query_for_retrieval()` creates an auxiliary English-friendly query copy **only** inside `_conditional_retrieve()` while preserving named entities, numbers, ports, code, and URLs verbatim.
- **Unicode, Script-Lock & Loop Validation:** `validate_unicode_and_scripts()` catches `\ufffd`, unintended CJK/Hangul/Cyrillic/Arabic leakage, Devanagari leakage in Roman Hinglish (`>=5%` or `>=2` chars), missing Devanagari in Hindi, and garbled Hindi tokens (`डिकॉर्ट`, `नेपोलीयन`, etc.), while `detect_repetition_loop(n=4)` catches cross-script 4-gram loops and triggers 1 bounded corrective retry via Phase 07.4 guarded dispatch.

---

## 4. Controlled Experiment Comparison (Tasks 11–13, 15)

Evaluated via [run_phase10_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase10/run_phase10_experiments.py) on [multilingual_eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase10/multilingual_eval_suite.py) (`120` cases: `60` dev multilingual + `60` English negative controls) → [phase10_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase10/phase10_experiments.json):

| Metric | Exp A (Pre-P10 Keyword) | Exp B (Phase 10 `LanguageContext`) | Exp C (MiniLM Prototypes) |
|---|---:|---:|---:|
| Total cases passed | `96 / 120` (`80.0%`) | **`120 / 120` (`100.0%`)** | `69 / 120` (`57.5%`) |
| Dev multilingual passed | `36 / 60` (`60.0%`) | **`60 / 60` (`100.0%`)** | — |
| English false positives (`n=60`) | `0 / 60` (`0.0%`) | **`0 / 60` (`0.0%`)** | `30 / 60` (`50.0%`) |
| Per-turn latency | `0.0088 ms` | **`0.0304 ms`** | `7.613 ms` + `521.5 ms` load |
| RSS memory overhead | `0 MB` | **`0 MB`** | `+312.8 MB` |
| Extra LLM calls | `0` | **`0`** | `0` |
| **Selected?** | No | **YES** | No |

- **Retrieval normalization entity/URL/code preservation:** **`4 / 4` (`100%`)**
- **Unicode & script-lock deterministic fixtures:** **`5 / 5` (`100%`)**
- **Cross-script 4-gram repetition loop breaker:** **PASS**

### Live `qwen3:1.7b` Probes & Honest Limitations
- `[LIVE-P10-01]` (`"bas sun lo yaar, aaj bahut thak gaya hu"`): `det=hinglish`, `u_ok=True` (`1120.6 ms`).
- `[LIVE-P10-02]` (`"rehne de bhai, baad me dekhenge"`): `det=hinglish`, `u_ok=True` (`1129.8 ms`).
- `[LIVE-P10-03]` (`"Hinglish mein batao, Python decorator kya hota hai?"`): `det=hinglish`, `explicit=hinglish`; `validate_unicode_and_scripts` **caught** `script_leak_devanagari_in_hinglish` and triggered 1 bounded retry (`33081.2 ms`), though `qwen3:1.7b` (`Q4_K_M`) still emitted Devanagari on the retry.
- `[LIVE-P10-04]` (`"मुझे बताओ कि API rate limiting क्या होती है?"`): `det=hindi`, `u_ok=True` (`20008.3 ms`) — preserved `"API (Application Programming Interface)"` cleanly in English instead of garbling it.
- `[LIVE-P10-CONT-1..3]` (`Hinglish` → `"Okay."` → `"Explain this in English."`): `det` tracked `hinglish` → `hinglish` → `english` (`437.2 ms` on `"Okay."`).
- **Remaining Model-Level Limitation:** `qwen3:1.7b` (`1.7B Q4_K_M`) exhibits strong English-generation bias on open-ended Roman Hinglish prompts and occasional Devanagari persistence on technical Hinglish prompts. Native-speaker fluency/naturalness is explicitly marked **`UNGRADED` (`PENDING_NATIVE_HUMAN_REVIEW`)**.

---

## 5. Verification & Regression Results (Tasks 14, 16)

- **Compile check:** `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` → **`COMPILE_OK` (exit 0)**
- **Full unit suite (`tests/`, `-W always::ResourceWarning`):** **`238 / 238 OK`** (`6.195s`, **`0` `ResourceWarning`s**)
  - Includes **11 new Phase 10 tests** in [test_phase10_multilingual.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase10_multilingual.py)
  - All Phase 07.4 privacy/guarded-dispatch, Phase 08 dialogue-state, and Phase 09 intent-routing regressions pass.
- **Legacy memory suite (`test_profile_memory.py`, `-W always::ResourceWarning`):** **`13 / 13 OK`** (`0.005s`, **`0` `ResourceWarning`s**)
- **Total automated tests:** **`251 / 251 OK`**
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*

---

## 6. Changed Files & Feature ID Mapping

| File | Summary | Mapped IDs |
|---|---|---|
| [jvh/language.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/language.py) | `LanguageContext`, `LanguageCategory`, `ScriptType`, `RegisterType`, `analyze_language_context()`, disambiguated Hinglish/typo/phrase detection, quoted-instruction guard, `normalize_query_for_retrieval()`, `build_language_directive()` | `FEAT-085`, `FEAT-086`, `FEAT-089`, `FEAT-090`, `FEAT-092` |
| [jvh/validators.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/validators.py) | `validate_unicode_and_scripts()` (CJK/Hangul/Cyrillic/Arabic, `\ufffd`, Devanagari-in-Hinglish, garbled Hindi), 4-gram `detect_repetition_loop()` | `FEAT-087`, `FEAT-091` |
| [jvh/intent.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/intent.py) | Wired `analyze_language_context()` with `DialogueState.language` continuity + `ruk jao` interrupt | `FEAT-088`, `FEAT-092` |
| [jvh/dialogue_state.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/dialogue_state.py) | Wired `analyze_language_context()` into `classify_transition()` | `FEAT-088` |
| [jvh/prompts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/prompts.py) | Passed `language_ctx` & `target_language` to `build_language_directive()`, added technical-term preservation rule | `FEAT-089` |
| [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py) | Wired `normalize_query_for_retrieval()` in `_conditional_retrieve()` and `validate_unicode_and_scripts()` in retry guard | `FEAT-087`, `FEAT-090`, `FEAT-091` |
| [tests/test_phase10_multilingual.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/tests/test_phase10_multilingual.py) *(new)* | 11 Phase 10 unit & pipeline integration tests | `FEAT-085`..`092` |
| [eval/results/phase10/multilingual_eval_suite.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase10/multilingual_eval_suite.py), [run_phase10_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase10/run_phase10_experiments.py), [phase10_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase10/phase10_experiments.json) *(new)* | 120-case multilingual & EN negative-control suite, A/B/C experiment runner, and raw results | Task 11–15 |
| [implementation/JVH_IMPLEMENTATION_TRACKER.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/JVH_IMPLEMENTATION_TRACKER.md) | Updated Phase 10 and `FEAT-085`..`FEAT-092` | Task 18 |
| [implementation/reports/PHASE_10_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_10_REPORT.md) *(new)* | This report | Task 18 |

---

## 7. Phase 11 Readiness

- **Ready for independent verification of Phase 10.**
- Once approved, Phase 11 (emotional continuity & sensitive-turn safety) can build directly on `LanguageContext` and `DialogueState` without re-implementing multilingual detection or continuity.

