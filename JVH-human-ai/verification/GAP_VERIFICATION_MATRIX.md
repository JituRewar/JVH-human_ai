# Complete 89-Gap Verification Matrix

> **Verified Inventory from Source Documents:**  
> - `skill_chat_gap.md`: **`45` unique IDs** (`GAP-CHAT-001` .. `GAP-CHAT-045`)  
> - `skill_rag_gpa.md`: **`44` unique IDs** (`GAP-RAG-001` .. `GAP-RAG-034` = `34` existing + `GAP-RAG-035` .. `GAP-RAG-044` = `10` additional candidate entries)  
> - **Total:** **`89` documented gap entries** (NOT 89 independent root causes — see Shared Root Causes below).

## Status Summary Across All 89 Entries

| Status | Count | Representative Gap IDs |
|---|---:|---|
| **VERIFIED SOLVED (in tested scope)** | **14** | `GAP-CHAT-002` (`HT-09`), `010`, `012` (`HT-08`), `016`, `020` (`HT-15`), `031` (`HT-12`), `GAP-RAG-002`, `009`, `010`, `015` (`RB-WP-05`), `022` (`drift=False`), `043` |
| **PARTIALLY SOLVED** | **31** | `GAP-CHAT-001`, `003`, `004`, `005` (`HT-11`), `007`, `008` (`HT-13`), `011`, `013`, `014` (`HT-06` ok / `E-17` fail), `018` (`HT-08` ok / `HT-07` fail), `025–030`, `037`, `GAP-RAG-001`, `003`, `004`, `006`, `007`, `008`, `012`, `013`, `019`, `020`, `021`, `023`, `024`, `030`, `034` |
| **UNSOLVED / FAILING** | **16** | `GAP-CHAT-006` (`P2-06`), `009` (`HT-14`, `WC-03`), `015` (`HT-02` echo!), `021` (`P2-25`), `GAP-RAG-005`, `011` (`RB-WP-01`), `016`, `017`, `018` (`CONT-Hinglish`), `025` (`RB-BK-04`), `026`, `028`, `031`, `033` |
| **NOT YET IMPLEMENTED / CANDIDATE / NEEDS HUMAN REVIEW** | **28** | `GAP-CHAT-017, 019, 022, 023–024, 032–036, 038–045`, `GAP-RAG-014, 027, 029, 032, 035–042, 044` |

## Shared Root Causes (Why 89 Symptoms Collapse to 6 Core Causes)

| Core Root Cause | Symptom Cluster | Connected Code |
|---|---|---|
| **1. Small 1.7B multilingual generation limit** | `GAP-CHAT-009, 014(Hng), 015, 021`, `GAP-RAG-003, 018, 025, 026, 028, 031` | Ollama `qwen3:1.7b` |
| **2. Missing deterministic echo & inline-list guards** | `GAP-CHAT-015` (`HT-02` echo), `GAP-RAG-021, 023, 030` (`CONT-EN`) | `multilingual.py`, `continuation.py`, `main.py` |
| **3. Missing opening-chapter / hierarchical book index** | `GAP-RAG-011` (`RB-WP-01`), `014, 017, 034` | `retrieval.py`, `rag.py` |
| **4. Cross-entity context contamination** | `GAP-RAG-001` (`R-DEV-03`), `008, 024` | `rag.py`, `retrieval.py` |
| **5. Missing deterministic math/date/polarity tools** | `GAP-CHAT-006, 021`, `GAP-RAG-005, 016, 019` | `policy.py` (no tools yet) |
| **6. Zero human-reviewed SFT/DPO alignment data** | `GAP-CHAT-003 (P2-15/16), 004, 014 (E-17), 025–030, 037` | `datasets/reviewed/` (0 rows) |

## Priority Traceability Table (Key Gaps Verified Directly)

| Gap ID | Original Severity | Connected Active File | Live Verification Evidence | Status |
|---|---|---|---|---|
| `GAP-CHAT-001` | Crit | `policy.py`, `rag.py` | `RB-WP-06` rejected Raskolnikov; `HT-14` hallucinated Hinglish recursion | **PARTIAL** |
| `GAP-CHAT-002` | High | `policy.py`, `rag.py` | `HT-09` cleanly refused invented personal details | **SOLVED** |
| `GAP-CHAT-003` | High | `policy.py` | `P2-15/16` still endorse skipping/deleting tests | **PARTIAL** |
| `GAP-CHAT-009` | High | `multilingual.py`, `rag.py` | `HT-14` garbled Hinglish; `CONT-Hinglish` switched to EN | **FAILING** |
| `GAP-CHAT-012` | High | `memory.py`, `rag.py` | `HT-08` recalled `Go` after 6 turns + distraction (`10/10` Phase 06) | **SOLVED** |
| `GAP-CHAT-014` | Crit | `policy.py`, `conversation_style.py` | `HT-06` EN grief **PASS**; `E-17` Hinglish grief `"light-hearted meme"` **FAIL** | **PARTIAL** |
| `GAP-CHAT-015` | High | `multilingual.py` *(not in `main.py`)* | **`HT-02` echoed user sentence verbatim!** | **FAILING** |
| `GAP-CHAT-018` | High | `memory.py`, `rag.py` | `HT-08` (`Python→Go`) **PASS**; `HT-07` missed `"younger brother"` correction | **PARTIAL** |
| `GAP-CHAT-020` | High | `policy.py` | `HT-15` honestly said no memory from yesterday | **SOLVED** |
| `GAP-CHAT-021` | Crit | `policy.py` | `P2-25` double negation still flips meaning | **FAILING** |
| `GAP-RAG-001` | Crit | `retrieval.py`, `rag.py` | `rag_dev` Entity Rank-1 **`100%`**, `R-DEV-03` gen leak persists | **PARTIAL** |
| `GAP-RAG-002` | High | `retrieval.py`, `rag.py` | `rag_dev` coreference rewrite `5` queries → **`100%` Rank-1** | **SOLVED** |
| `GAP-RAG-008` | Crit | `retrieval.py`, `rag.py` | Claim support `38.5% → 68.4%`; `BI-04`/`RB-BK-05` false `0.0` lexical | **PARTIAL** |
| `GAP-RAG-009/010` | Med | `retrieval.py`, `rag.py` | Watermarks `657→0` / `1150→1`; soft-hyphens `6783→0`; tiny `0` | **SOLVED** |
| `GAP-RAG-011` | High | `retrieval.py`, `rag.py` | `RB-WP-01` missed p.4 (*Anna Pavlovna Scherer*) | **FAILING** |
| `GAP-RAG-015` | Crit | `book_intelligence.py`, `rag.py` | `RB-WP-05` stopped inventing narrator (*Dumas* / *Pechorin*) | **SOLVED** |
| `GAP-RAG-021/023/030` | Crit | `continuation.py` | `CONT-EN` repeated `1. Use clear language`, stopped at `4/10` | **PARTIAL** |
| `GAP-RAG-022` | Crit | `continuation.py`, `rag.py` | **`CONT-EN` & `CONT-Hinglish`: `drift=False`!** | **SOLVED** |
| `GAP-RAG-025` | Med-H | `book_intelligence.py`, `rag.py` | `RB-BK-04` confused *Matryona* & wicked woman as narrator | **FAILING** |
