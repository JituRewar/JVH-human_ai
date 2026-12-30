# Phase 06 Independent Review — Memory Write-Intent Gate, Attribution & Corrections

**Reviewer Role:** Skeptical Independent AI Memory Researcher, NLP Engineer, Privacy Specialist & Senior Python Code Reviewer  
**Date:** `2026-12-30`  
**Reviewed Reports:** [PHASE_06_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_06_REPORT.md) · [PHASE_05_1_REMEDIATION_REPORT.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_05_1_REMEDIATION_REPORT.md) · [PHASE_05_FINAL_INDEPENDENT_REVIEW.md](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/implementation/reports/PHASE_05_FINAL_INDEPENDENT_REVIEW.md)  
**Reviewed Code:** [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py) · [jvh/memory.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory.py) · [jvh/contracts.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/contracts.py) · [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py)  
**Raw Eval Artifact:** [memory_gate_experiments.json](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase06/memory_gate_experiments.json) · [run_memory_gate_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase06/run_memory_gate_experiments.py)  
**Git HEAD:** `60b4575` (`dirty` with Phase 06 edits)  
**Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` *(unchanged)*  
**Constraints Respected:** Zero application source edits, zero real database migrations, zero model downloads, zero training, zero git commits/pushes, synthetic data and temporary databases only, Phase 07 not started.

---

## Final Verdict

**`APPROVED_WITH_MINOR_FOLLOWUPS`**

Phase 06 satisfies its **core P0 safety, consent, authorization, and persistence-architecture invariants**:
- **Zero P0 findings:** No consent bypass, no unauthorized persistent write, no secret/credential leakage, no prompt-injection bypass, no cross-user/profile leak, no resurrection of `superseded`/`invalidated` facts as current, and no silent model-only auto-writes.
- All **8 memory actions** (`ADD`, `UPDATE`, `SUPERSEDE`, `INVALIDATE`, `IGNORE`, `FORGET`, `ASK`, `TEMP`) are wired through the authoritative Phase 05.1 `MemoryStore` (Schema v3) in [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L828-L849).
- All **6 Phase 05.1 minor follow-ups** (`NEW-01`..`NEW-06`) are resolved and verified.
- All **139/139** unit tests pass (`126` in `tests/` + `13` in `test_profile_memory.py`), `compileall` exits `0`, and deterministic gate overhead on ordinary turns is negligible (`0.055 ms/turn`, `0` extra LLM calls).

Approval is **`APPROVED_WITH_MINOR_FOLLOWUPS`** (not a blanket `APPROVED_FOR_PHASE_07`) because independent **novel adversarial probes** outside the 47-case dev set uncovered **4 P1** and **2 P2** gaps—most notably novel quote/fiction/echo/temporary-stay poisoning writes when consent is `ON`, multi-clause capture bugs, missing Devanagari/Hinglish coverage, and missing truthful `FORGET` scope status notes in the pipeline prompt.

---

## 1. Independent Verification Summary (Requirements 1–18)

| # | Verification Requirement | Result | Evidence |
|---|---|---|---|
| 1 | Verify all 8 memory actions (`ADD`, `UPDATE`, `SUPERSEDE`, `INVALIDATE`, `IGNORE`, `FORGET`, `ASK`, `TEMP`) | **PASS** | All 8 exercised via `evaluate_and_execute()` and `ConversationalPipeline.handle()`. |
| 2 | Confirm actions reach authoritative Phase 05.1 `MemoryStore` | **PASS** | `pipeline.py:836` calls `evaluate_and_execute(self.memory, ...)`; zero calls to legacy `SessionMemory`. |
| 3 | Independent attribution tests (third-party, quotes, translation, fiction, hypotheticals, assistant, docs) | **PARTIAL (`P1-01`)** | Non-user roles (`assistant`, `document`, `tool`, `system`), translation tasks, and future hypotheticals blocked (`0` writes). **7 novel user-role phrasings bypassed guards** when consent is `ON`. |
| 4 | Complex negation, multi-clause, pronouns, ambiguous corrections, temporal qualifiers | **PARTIAL (`P1-02`)** | Inline corrections & multi-step `SUPERSEDE` chains (`v1→v2→v3`) work cleanly. Greedy `_CITY_MOVE_RE` and early `continue` drop second clauses in mixed sentences. |
| 5 | English, Hindi (Devanagari), and Hinglish extraction | **PARTIAL (`P1-03`)** | Existing dev Hinglish cases pass; **all 4 Devanagari probes and 3 common Hinglish forms returned `[]`**. |
| 6 | Superseded & invalidated facts cannot be retrieved as current | **PASS** | `get_memories()`, `get_memories(approved_only=False)`, and `render_prompt_block()` returned only `{"city": "NewMumbai"}` (excluded `OldJaipur` and invalidated `hobby`). |
| 7 | Novel adversarial memory poisoning | **PARTIAL (`P1-01`)** | Prompt injections, SQL injection, secrets (`sk-...`, `ghp_...`, `OPENAI_API_KEY=...`), and mixed safe+secret messages blocked (`0` writes). Quote/fiction/echo/temp-stay phrasings leaked (see `P1-01`). |
| 8 | Phase 05.1 consent, authorization, identity safeguards intact | **PASS** | `NEW-01`..`NEW-06` all verified fixed; `expected_consent_version` fencing verified on `put_fact`, `supersede_fact`, `invalidate_fact`. |
| 9 | All 4 DB/request consent combinations | **PASS** | `(F,F)`, `(F,T)`, `(T,F)` → denied (`0` rows); `(T,T)` → allowed. Verified for both natural-language gate and `/REMEMBER`/`/MEMORIES` commands. |
| 10 | Consent revocation during extraction, stale candidates, concurrent ops | **PASS** | Revoking DB consent inside `llm_extract_fn` produced `writes=0`, `db_rows={}`. Concurrent `supersede_fact` test passes with 1 active approved row. |
| 11 | No unauthorized writes via commands, aliases, wrappers, direct calls | **PASS** | Mixed-case/whitespace `"  /REMEMBER   secret_city = Mumbai  "` and `"  /MEMORIES  "` strictly enforced across all 4 consent combos. |
| 12 | Reported precision, recall, FP rate, action accuracy vs raw artifacts | **PARTIAL (`P2-01`)** | Numbers in `PHASE_06_REPORT.md` match `memory_gate_experiments.json` (`13/13`, `0` FP, `34` TN), **but** the runner checks final slot value instead of exact action type and mis-counts `45` vs `47` in its comment. |
| 13 | Check if high precision came from rejecting useful candidates | **PARTIAL (`P2-02`)** | Useful positives like `"My hometown is Udaipur."`, `"I'm from Jaipur."`, `"I work at Google as a software engineer."`, and `"Remember to keep your replies brief."` returned `[]`. |
| 14 | Optional model-assisted extraction cannot bypass deterministic auth | **PASS** | `extract_candidates_hybrid()` only runs when `consent_allowed=True`, post-validates every item against `VALID_PREDICATES`/secrets/injection, and downgrades all model outputs to `ASK`. |
| 15 | Inference overhead, unnecessary `ASK`, ordinary conversation regressions | **PASS w/ `P2-02`** | `100` ordinary turns took **`5.46 ms` total (`0.055 ms/turn`, `0` extra LLM calls)**. Two ordinary phrases triggered unnecessary `ASK` (`P2-02`). |
| 16 | `FORGET` truthfulness within current supported scope | **PARTIAL (`P1-04`)** | `MemoryStore.forget()` deletes matching `memory_facts` rows without claiming cascading deletion, **but** `pipeline.py` emits no `[Memory Gate Status]` note informing the LLM what was deleted vs kept (`conversation_messages` retained). |
| 17 | Inventory of active storage/history/cache/index/log paths for Phase 07 | **PASS** | Documented in Section 3 below. |
| 18 | Independent focused/full tests & compile checks | **PASS** | `compileall` exit `0`; `tests/` **`126/126 OK`** (`3.154s`); `test_profile_memory.py` **`13/13 OK`** (`0.002s`). |

---

## 2. Classified Findings (P0 / P1 / P2)

*No **P0** findings were discovered.*

### `P1-01` — Novel Attribution, Quote, Fiction & Temporary-Stay Poisoning Bypass
- **Severity:** **P1** (High — Incorrect persistent writes when consent is `ON`)
- **Exact Source Location:**
  - [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py#L302-L315) (`_REPORTED_SPEECH_RE`, `_QUOTED_WRAPPING_RE`, `_FICTION_RE`)
  - [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py#L338-L344) (`_TEMP_INSTRUCTION_RE`)
  - [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py#L518) (`if _QUOTED_WRAPPING_RE.search(s) and not _EXPLICIT_AUTH_RE.search(s):`)
- **Reproduction Steps:** Run `evaluate_and_execute()` with `allow_facts=True, request_permission=True` on:
  1. `'Remember this quote: "My name is Hamlet."'`
  2. `"Everyone says I live in Goa."`
  3. `"In DnD I am a wizard and my name is Merlin."`
  4. `"For a character sheet: my name is Frodo."`
  5. `"I moved to Mumbai for a week."`
  6. `"I live in Jaipur. Just kidding."`
  7. `"You said my name is Bot."`
- **Actual Observed Behavior:** All 7 persisted facts (`writes=1`): `name=Hamlet`, `city=Goa`, `name=Merlin`, `name=Frodo`, `city="Mumbai for"`, `city=Jaipur` (followed by `ASK` in clause 2), and `name=Bot`.
- **Expected Behavior:** All 7 must be `IGNORE` or `TEMP` with **`writes=0`**.
- **Recommended Remediation:**
  1. Never exempt `_QUOTED_WRAPPING_RE` whenever the text contains `"quote"`, `"saying"`, `"said"`, or a multi-word quoted sentence (`_EXPLICIT_AUTH_RE` should only allow short quoted preference values).
  2. Extend `_REPORTED_SPEECH_RE` to cover `"everyone says"`, `"people say"`, `"you said"`, and extend `_FICTION_RE` to cover tabletop/gaming terms (`dnd`, `character sheet`, `in-game`, `rpg`).
  3. Extend `_TEMP_INSTRUCTION_RE` to match `"for a week/day/month"` and stop `_CITY_MOVE_RE` before prepositions (`for`, `and`, `but`, `because`, `until`).
  4. Check message-level retraction cues (`just kidding`, `jk`, `mazak tha`) **before** executing writes from earlier clauses in the same message.

### `P1-02` — Multi-Clause Fact Loss & Greedy City Capture
- **Severity:** **P1** (High — Silent data corruption / dropped corrections)
- **Exact Source Location:** [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py#L406-L410) (`_CITY_MOVE_RE`), [L874-L896](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py#L874-L896), [L924-L945](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py#L924-L945)
- **Reproduction Steps:** Run `evaluate_and_execute()` on:
  1. `"I live in Jaipur and I prefer Python."`
  2. `"I used to live in Jaipur, but now I live in Pune."` (`init={"city": "Jaipur"}`)
  3. `"Main ab Delhi mein nahi rehta, ab Pune mein rehta hoon."` (`init={"city": "Delhi"}`)
  4. `"I live in Jaipur, and my friend lives in Delhi."`
- **Actual Observed Behavior:**
  1. Writes `city="Jaipur and"` (corrupt value).
  2. Emits only `TEMP previous_city=Jaipur`; drops `Pune` (`after={"city": "Jaipur"}`).
  3. Emits only `INVALIDATE city=Delhi`; drops `Pune` (`after={}`).
  4. Emits `[IGNORE]`; drops user's own `city=Jaipur`.
- **Expected Behavior:** Split coordinating conjunctions (`, but`, `, and`, `, ab`) before applying clause guards, and terminate `_CITY_MOVE_RE` before conjunctions/prepositions.
- **Recommended Remediation:** Split clauses on `, (?:and|but|ab)\s+` in `_split_clauses()` and tighten `_CITY_MOVE_RE` value capture with a stopword lookahead.

### `P1-03` — Missing Devanagari Hindi & Common Hinglish Extraction Coverage
- **Severity:** **P1** (Medium-High — Multilingual gap vs Phase 06 requirement)
- **Exact Source Location:** [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py#L394-L470)
- **Reproduction Steps:** Test:
  - Devanagari: `"मेरा नाम आरव है।"`, `"मैं जयपुर में रहता हूँ।"`, `"मुझे छोटे जवाब पसंद हैं।"`, `"मेरा दोस्त दिल्ली में रहता है।"`
  - Hinglish: `"Mera favourite language Rust hai."`, `"Yaad rakhna mera city Jaipur hai."`, `"Mera city bhul jao."`
- **Actual Observed Behavior:** All 7 returned `[]` (no extraction and no explicit `IGNORE` on the third-party Devanagari sentence).
- **Expected Behavior:** Either extract supported Devanagari/Hinglish patterns accurately (blocking third-party Devanagari explicitly) or document English+limited-Roman-Hinglish scope truthfully and route the rest to the hybrid hook.
- **Recommended Remediation:** Add basic Devanagari/Hinglish patterns for name, city, language, preference, third-party (`मेरा दोस्त`/`मेरी बहन`), and `bhul jao` forget requests, and add unit tests for them.

### `P1-04` — Natural-Language `FORGET` Omits Scope-Truthful Status Note
- **Severity:** **P1** (Medium-High — Truthful UX / Phase 07 handoff)
- **Exact Source Location:** [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L870-L883)
- **Reproduction Steps:** Store `city=Jaipur` and save a message `"I live in Jaipur."` with `allow_facts=True, allow_messages=True`. Call `pipe.handle(ConversationRequest(message="Forget my city.", ..., memory_consent=True))`.
- **Actual Observed Behavior:** `memory_facts` row for `city` is deleted (`facts_after={}`), `conversation_messages` still holds `1` message, and `write_status_note` is `""` — the LLM receives no truthful note stating what was removed or that conversation history/checkpoints are NOT yet deleted by `FORGET`.
- **Expected Behavior:** Inject a concise `[Memory Gate Status]` note listing the deleted fact key(s) and accurately stating that only `memory_facts` was cleared (not prior messages/checkpoints).
- **Recommended Remediation:** Extend `write_status_note` in `jvh/pipeline.py` to handle `action == "FORGET"` events (and full cascading deletion in Phase 07).

### `P2-01` — Evaluation Harness Checks Final Value Instead of Exact Action Type
- **Severity:** **P2** (Low-Medium — Reporting accuracy)
- **Exact Source Location:** [run_memory_gate_experiments.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase06/run_memory_gate_experiments.py#L21), [L170-L195](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/eval/results/phase06/run_memory_gate_experiments.py#L170-L195)
- **Actual Observed Behavior:**
  - Comment says `45` cases (`13` pos + `32` neg), JSON has `47` (`13` pos + `34` neg).
  - Positive check only asserts `after.get(exp_k) == exp_v`, not exact `action == expected_action`.
  - `NEG-34` (`ASK`) only asserts `not mutated`, not that `ASK` was emitted.
  - `POS-08` (`"I no longer live in Jaipur. I moved to Mumbai."`) marks `Jaipur` as `invalidated` and inserts `Mumbai` as `version=1` (no `superseded_by_fact_id` link).
- **Recommended Remediation:** Update the eval runner to assert exact `action` accuracy, `superseded_by_fact_id` lineage, and accurate case-count comments; expand with a held-out adversarial set.

### `P2-02` — Unnecessary `ASK` Triggers, Missed Common Positives & First-Turn `op_id_prefix`
- **Severity:** **P2** (Low — Recall & UX polish)
- **Exact Source Location:** [jvh/memory_gate.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/memory_gate.py#L474), [jvh/pipeline.py](file:///home/jitendra-rewar/Desktop/LLM/JVH-human_ai/JVH-human-ai/jvh/pipeline.py#L843)
- **Actual Observed Behavior:**
  - `"I want to update it to the latest version."` and `"Change it to something more formal for this email."` both emit `ASK` (`clarifications=1`).
  - `"My hometown is Udaipur."`, `"I'm from Jaipur."`, `"I work at Google as a software engineer."`, and `"Remember to keep your replies brief."` all return `[]`.
  - `op_id_prefix` in `jvh/pipeline.py:843` is `None` when `history` is empty (no idempotency key on turn 0).
- **Recommended Remediation:** Narrow `_AMBIGUOUS_CORR_RE` to require memory-relevant context or existing slot reference, add simple patterns for `hometown`/`I'm from`, and always pass a turn-0 `op_id_prefix`.

---

## 3. Active Storage, History, Cache, Index & Logging Inventory (For Phase 07)

| Path / Artifact | Type | Current Consent / Forget Scope | Phase 07 Action Required |
|---|---|---|---|
| `data/memory.db` (`memory_facts`) | Authoritative SQLite (Schema v3) | `forget()` deletes `(user, profile, project, doc, key)` across all statuses; `forget_all()` deletes `(user, profile)`. | Add transactional tombstone/audit logging (zero plaintext). |
| `data/memory.db` (`conversation_checkpoints`) | SQLite JSON checkpoints | Consent-gated (`allow_checkpoints`); **NOT** deleted by `forget()`/`forget_all()`. | Include in scoped delete / delete-conversation & invalidate stale checkpoints. |
| `data/memory.db` (`conversation_messages`) | SQLite messages | Consent-gated (`allow_messages`); **NOT** deleted by `forget()`/`forget_all()`. | Scrub or cascade-delete per user choice; clearly separate `forget-memory` vs `delete-conversation`. |
| `data/memory.db` (`idempotency_ops`) | SQLite op log | Stores `payload_hash` (SHA-256) + `result_json` (**may contain fact values/keys in JSON!**). | Purge/redact matching `result_json` entries on `forget()`/`forget_all()`. |
| `conversations/*.jsonl` | CLI exit transcripts | Consent-gated (`allow_messages`, `save_conversation_jsonl(..., allow_persistence=True)`). | Include in delete-conversation scope; prevent resurrection on reload. |
| `st.session_state["messages"]` | UI in-memory history | Cleared on PDF switch (`IND-08` fix). | Wire UI Forget/Forget-All to scrub active session echo so deleted facts cannot reappear in prompt history. |
| `data/books/*/chunks.json` + FAISS index | RAG document cache | Separate from `memory_facts`; stale schema (`IND-05`, Phase 19). | Scope document caches to authorized user/project; verify doc-switch isolation. |
| `jvh/pipeline.py` `metrics["memory_events"]` | In-memory response telemetry | Contains executed action/predicate/result `data`. | Ensure PII-free audit logging (no deleted plaintext or secret hashes). |

---

## 4. Verification Artifacts & Reproducibility

- **Compile check:** `.venv/bin/python -m compileall -q jvh main.py app.py rag.py retrieval.py eval/eval_suite.py tests` → **`COMPILE_OK` (exit 0)**
- **Unit suites:**
  - `.venv/bin/python -m unittest discover -s tests -q` → **`126/126 OK`** (`3.154s`)
  - `.venv/bin/python -m unittest test_profile_memory.py -q` → **`13/13 OK`** (`0.002s`)
- **Independent adversarial probe script:** `adv_review_phase06.py` (scratch directory, synthetic temp DBs only)
  - Overhead: `100` ordinary turns in `5.46 ms` (`0.055 ms/turn`, `0` extra LLM calls)
  - Consent revocation during LLM extraction: `writes=0`, `db_rows={}`
  - Superseded/invalidated retrieval: `get_memories` & `render_prompt_block` return only `NewMumbai`
- **Real `data/memory.db` SHA-256 (start & end):** `765016cb4a9246d38db1303911a7d2d1ef7230a3827f525f10fc069bf54db3d8` (unchanged)

---

## 5. Approval Decision

**Final Verdict:** **`APPROVED_WITH_MINOR_FOLLOWUPS`**

Phase 06 may proceed to Phase 07 planning/implementation. Close **`P1-01`** (quote/fiction/echo/temporary-stay poisoning guards), **`P1-04`** (truthful `FORGET` scope notification), and **`idempotency_ops.result_json` cleanup** (Section 3) alongside Phase 07's cascading deletion work. Schedule **`P1-02`**, **`P1-03`**, **`P2-01`**, and **`P2-02`** as targeted follow-ups before Phase 08/10 hardening.

