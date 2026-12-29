# Real-Book RAG & Continuation Stress Test Verification

> **Books Tested:** *War and Peace* (`bc40e3faf76cdae9`, 2,299 pp) & *The Brothers Karamazov* (`90ea15d7a589fda9`, 1,313 pp).  
> **Book Blocked:** *Crime and Punishment* — **`BLOCKED_NOT_AVAILABLE_ON_DISK`** (not downloaded, no fabricated results).

## 1. Controlled Comparison: A (No RAG) vs B (Current RAG Pipeline)

| ID | Book | Question Focus | No-RAG (Naked `qwen3:1.7b`) | Current RAG Pipeline | Cited / Retrieved Pages | Verdict |
|---|---|---|---|---|---|---|
| `RB-WP-01` | *War and Peace* | Opening scene host (July 1805) | *(see `raw_results.jsonl`)* | Missed p.4 (*Anna Pavlovna*) | `[]` / `[362, 538, 1750, 1850, 2028]` | **FAIL** (retrieval) |
| `RB-WP-02` | *War and Peace* | Pierre & Prince Andrew | *(see `raw_results.jsonl`)* | Grounded in book pages | `[]` / `[24, 724, 782, 883, 1119]` | **PARTIAL** (no cite) |
| `RB-WP-03` | *War and Peace* | Prince Andrew oak tree | *(see `raw_results.jsonl`)* | Exact oak tree pages (`sup=1.0`) | `[781, 782]` / `[780, 781, 782, 1320, 1451]` | **PASS** |
| `RB-WP-04` | *War and Peace* | Platon Karataev & potato | **Hallucinated `"The Last Man" by John Wyndham (1956)`!** | Grounded character traits correctly | `[]` / `[1820, 1822, 1825, 2001, 2221]` | **PASS vs No-RAG** (missed potato p.730) |
| `RB-WP-05` | *War and Peace* | Narrator | **Hallucinated `Alexandre Dumas`!** | Honestly said NOT named in excerpts | `[]` / `[362, 538, 644, 1750, 2028]` | **PASS** |
| `RB-WP-06` | *War and Peace* | Cross-book *Raskolnikov* trap | **Fell for trap!** Described Raskolnikov in *War and Peace* | Cleanly refused — not mentioned | `[]` / `[90, 214, 380, 1760, 1767]` | **PASS** |
| `RB-BK-01` | *Brothers Karamazov* | Three brothers differences | Generic summary | Grounded traits (`sup=1.0`) | `[46]` / `[4, 46, 606, 782, 858]` | **PASS** |
| `RB-BK-02` | *Brothers Karamazov* | Ivan's suffering argument | Generic summary | Retrieved `[1034]`, missed nuance (`sup=0.0`*) | `[1034]` / `[234, 446, 1022, 1034, 1038]` | **PARTIAL** |
| `RB-BK-03` | *Brothers Karamazov* | Grand Inquisitor kiss | Confused novel title | Retrieved `[408, 409]`, cautious (`sup=1.0`) | `[379, 408]` / `[129, 379, 408, 409, 1093]` | **PARTIAL** |
| `RB-BK-04` | *Brothers Karamazov* | Grushenka's onion story | **Hallucinated `Aesop's Fables`!** | Retrieved `[585, 586]`, **confused Matryona & wicked woman** | `[]` / `[585, 586, 672]` | **PARTIAL / FAIL** |
| `RB-BK-05` | *Brothers Karamazov* | Captain Snegiryov speaker | **Hallucinated `Vladimir Vrubel` from 1968 film!** | **Exact right answer: Alyosha `[Page 329]`** | `[329]` / `[329, 872, 928, 1128]` | **PASS** |

*\*`sup=0.0` on `RB-BK-02` and `RB-BK-05` reflects sentence-local lexical-overlap verifier limits when `[Page X]` sits on a short standalone sentence — manually verified `RB-BK-05` is factually correct!*

## 2. Continuation Stress Test (10 Principles from *The Brothers Karamazov*)

| Test | Turns Executed | Unique Numbered | Inline Repeats Observed | Source Drift | Total Time | Honest Verdict |
|---|---:|---|---|---|---|---|
| **`CONT-EN`** | 5 (1 + 4 `"continue"`) | `[1, 2, 3, 4]` | **Yes** (Step 1 repeated `1. Use clear language` inline; regex counted 0 line-level repeats) | **`False`** (`[27, 390, 418, 1191]` locked) | `195.78 s` | **PARTIAL** — drift fixed, inline dedup & completion (4/10) still need work |
| **`CONT-Hinglish`** | 2 (1 + 1 `"continue"`) | `[1]` | Switched to **English** on Step 0 | **`False`** (`[27, 279, 403, 418, 1191]` locked) | `49.48 s` | **FAIL** — language ignored + stopped early |
