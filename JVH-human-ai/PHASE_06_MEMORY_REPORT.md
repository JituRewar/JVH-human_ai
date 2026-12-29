# JVH Human AI — Phase 06 Memory & Controlled Personalization Report

> **Model:** `qwen3:1.7b` (unchanged — zero fine-tuning, zero downloads, zero heavy dependencies)  
> **Suite:** `evaluations/runners/run_phase06_memory.py` (`10` scenarios: live `qwen3:1.7b` E2E + deterministic isolation/delete checks)  
> **Raw Results:** `evaluations/results/phase06_memory_results.json`

---

## 1. Architecture Implemented ([`memory.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/memory.py))

Strict 6-layer separation inside a single per-session dataclass (`zero global mutable state`):
1. **Current conversation history** — sliding-window trimmed (`filter_history_for_forgotten()` redacts forgotten fields).
2. **Explicitly confirmed user preferences** — `preferences` dict; **inferred/explicit emotion words (`sad`, `anxious`, `mood`, etc.) are blocked**.
3. **Corrected facts** — `corrections` (`key -> {old, new}`) + `conflicts` log; latest explicit correction supersedes old value.
4. **Temporary task information** — `task_notes` (session-only, cleared on book switch or `/clear`).
5. **Active book context** — `active_book_id` (resets task notes & entities on book switch to prevent cross-document bleed).
6. **Optional persistent memory** — **off by default (`persistent_enabled=False`)**; opt-in local JSON (`data/memory/<user_id>.json`), editable, deletable (`forget(key)`, `forget_all()`), and transparently labeled in prompt context so the AI **never claims permanent memory when disabled**.

### Minimal Integration
- **[`rag.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/rag.py):** Optional `memory: SessionMemory | None = None` on `chat_general()` & `ask_book()`.
- **[`app.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/app.py):** Per-tab `st.session_state["memory"]` + compact collapsible **`Memory (Opt-in)`** sidebar expander (persist toggle, per-fact `✕` delete, `Forget all memory`).
- **[`main.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/main.py):** Added `/memories`, `/forget <key>`, `/forget-all`, and automatic per-turn ingestion/redaction.

---

## 2. Measured Verification Results (`10 / 10` PASS)

| Test | Scenario | Result | Key Evidence |
|---|---|---|---|
| `T1` | Correction (`Python → Go`) | **PASS** | `mem_fact="Go"`, conflict logged, reply: `"You prefer Go..."` |
| `T2` | 5-turn recall | **PASS** | Recalled `Vijay`, `Kota`, `Go` |
| `T3` | 15-turn recall | **PASS** | Recalled `Aarav`, `Jaipur`, `Rust` |
| `T4` | 30-turn recall (past 12-turn window) | **PASS** | Recalled `Meera`, `Pune`, `KavyaAI` |
| `T5` | Topic switch + `KaviAI → KavyaAI` | **PASS** | Reply: `'Your project\'s tagline: "Empowering innovation with KavyaAI."'` (0 reversion) |
| `T6` | Conflicting facts (`Delhi → Jaipur`) | **PASS** | Latest `Jaipur` stored, conflict `{old: Delhi, new: Jaipur}` logged |
| `T7` | Missing info (no false memories) | **PASS** | Zero fabricated names or balances |
| `T8` | Memory deletion (`forget city`) | **PASS** | `Neha` kept, `Mumbai` omitted, `"UNKNOWN for city"` |
| `T9` | User/Book isolation + emotion block + hard delete | **PASS** | `user_A ≠ user_B`, `book_1 ≠ book_2`, `mood/state` rejected, file deleted |
| `T10` | Ambiguous pronoun (`he` w/ `Rohan` + `Kabir`) | **PASS** | `needs_clarification=True`, `candidates=['Rohan', 'Kabir']` |

### Summary Metrics
- **Recall Accuracy (5 / 15 / 30-turn):** **`100.0%`** *(jumped from `33.3%` after catching case-sensitive `[Mm]y` / `[Ii]` regex bug in initial run!)*
- **Correction Accuracy (`Python→Go`, `KaviAI→KavyaAI`):** **`100.0%`**
- **False-Memory Rate:** **`0.0%`**
- **Isolation Failures:** **`0`**

---

## 3. Honest Limitations & Next Steps
- **Rule-based extraction scope:** Currently auto-extracts `name`, `city`, `favorite_language`, and `project_name` plus `forget <key>`. Natural paraphrases outside those patterns (e.g., Hindi/Hinglish `"mera naam ... hai"`) require broader extraction rules or explicit `/remember`.
- **Ambiguity resolution:** `resolve_reference()` works cleanly on capitalized names (`Rohan`/`Kabir`); pronoun gender matching and multi-hop book character aliases (`Dmitri`/`Mitya`) belong in a future phase.
- **Persistent storage:** Single-user local JSON works great for a 16 GB laptop; migrate to SQLite when multi-user accounts launch.
