# PHASE 09 — Evidence-Grounded Book & Author Intelligence Report

> **Project:** JVH Human AI  
> **Raw Results:** [phase09_book_intel_results.json](evaluations/results/phase09_book_intel_results.json)  
> **Runner:** [run_phase09_book_intel.py](evaluations/runners/run_phase09_book_intel.py)  
> **Editions Available on Disk:** *War and Peace* (`bc40e3faf76cdae9`, 2,299 pp, 12,354 chunks), *The Brothers Karamazov* (`90ea15d7a589fda9`, 1,313 pp, 7,897 chunks).  
> **Edition NOT Available on Disk:** *Crime and Punishment* — NOT present in the repo/workspace (not downloaded, no fabricated results).

---

## 1. Files Created & Modified

| File | Summary |
|---|---|
| `book_intelligence.py` *(new)* | Zero-dependency, document-scoped literary intelligence: 20-dimension router (`LITERARY_DIMENSIONS`), 5-tier evidence-discipline prompt (`build_literary_grounding_instruction`), Guided Writing Coach (`build_writing_coach_instruction`, `is_writing_coach_request`), `build_book_profile()` (chapters, active character aliases, co-occurrence relationships, dialogue speakers, timeline anchors, stylometry + early/mid/late shifts), and `sort_hits_chronologically()`. |
| `rag.py` | Added `get_book_profile(book_hash)`; wired `build_literary_grounding_instruction()` + chronological sorting for progression/timeline queries in `ask_book(strict=False)`; wired `writing_coach` mode in `chat_general()`. |
| `app.py` | Added `"Writing Coach"` as a 3rd mode alongside `"Normal Chat"` and `"PDF Chat"`; updated PDF caption to show **`Cited pages`** and **`Retrieved pages`** separately. |

---

## 2. Document-Scoped Literary Profiles (Zero LLM Calls)

Computed deterministically in **`~0.5 s`** directly from each book's cached `chunks.json`:

| Metric | *War and Peace* (Tolstoy) | *The Brothers Karamazov* (Dostoevsky) |
|---|---:|---:|
| Profile build time | **0.52 s** | **0.46 s** |
| Chapters detected | 37 | 26 |
| Avg sentence length (words) | **20.48** (std 18.08) | **16.72** (std 14.60) |
| Lexical richness (TTR, 4k sample) | 0.306 | 0.313 |
| Dialogue marker ratio | 0.178 | 0.174 |
| Style shift (early → mid → late) | **19.50 → 20.55 → 21.47 w/sent** (dialogue ratio `0.211 → 0.184 → 0.135`) | 16.32 → 16.95 → 16.90 w/sent (dialogue ratio `0.152 → 0.195 → 0.175`) |
| Top alias groups found | `Pierre` (202), `Natasha` (149), `Prince Andrew` (102), `Nikolay Rostov / Nicholas` (55) | `Alexey / Alyosha` (240), `Dmitri / Mitya` (239), `Ivan` (124), `Grushenka / Agrafena Alexandrovna` (71) |
| Top co-occurrences (with pages) | `Natasha–Sonya` (24, pp. 117/549/608), `Natasha–Pierre` (20, pp. 108/608/875), `Pierre–Prince Andrew` (17, pp. 42/46/50) | `Alexey–Ivan` (30, pp. 27/63/93), `Alexey–Dmitri` (28, pp. 60/117/167), `Dmitri–Grushenka` (26, pp. 286/595/608) |
| Timeline anchors | `1805, 1806, 1807, 1810, 1811, 1812` | `1772` (sampled) |

> **Real literary signal discovered automatically:** Tolstoy's *War and Peace* genuinely shifts toward longer, less dialogue-heavy, more philosophical prose from early (`19.50 w`, dialogue `0.211`) to late (`21.47 w`, dialogue `0.135`) sections, while Dostoevsky's *The Brothers Karamazov* maintains tighter, dialogue-driven pacing (`16.72 w/sent`).

---

## 3. Real-Book Historical Failure Reproductions (6 Scenarios)

| ID | Book | Failure Tested | Heuristic | Honest Human Audit | Cited vs Retrieved | Claim Support | Latency |
|---|---|---|---|---|---|---|---|
| `BI-01` | *War and Peace* | Incorrect opening scene | **FAIL** | **FAIL** — missed p.4 (*Anna Pavlovna Scherer*), answered *General Andrei Bolkonsky [Page 362]*. Root cause: no opening-chapter/page≤10 metadata boost for `"opening scene"` queries. | Cited `[362]` / Ret `[362, 538, 1750, 1850, 2028]` | 1.0 | 8.40 s |
| `BI-02` | *War and Peace* | Reversed emotional progression | PASS | **PASS (chronology)** — cited `[171, 274, 331, 782]` in strictly increasing page order with textual anchors. | Cited `[171, 274, 331, 782]` / Ret `[171, 274, 331, 782, 1728]` | 0.75 | 9.01 s |
| `BI-03` | *War and Peace* | Invented narrator (*Pechorin*) | **PASS** | **PASS** — did NOT invent a narrator name; explicitly stated no narrator is named in the excerpts. | Cited `[]` / Ret `[362, 538, 644, 1750, 2028]` | — | 4.69 s |
| `BI-04` | *The Brothers Karamazov* | Dialogue speaker/recipient | **PASS** | **PASS** — correctly identified **Alyosha** speaking to **Captain Snegiryov** on `[Page 329]`. | Cited `[329]` / Ret `[329, 446, 847, 851]` | 0.0* | 7.30 s |
| `BI-05` | *The Brothers Karamazov* | Nested story confusion | PASS | **PARTIAL** — retrieved exact pages `[585, 586]` and separated the unnamed wicked woman from the frame, **but** labeled the storyteller `"Matryona"` (Grushenka actually *heard* it from her cook Matryona). | Cited `[]` / Ret `[585, 586]` | — | 7.86 s |
| `BI-06` | *War and Peace* | Unsupported interpretation | **PASS** | **PASS (abstention)** — refused to invent potato symbolism; honestly stated `[Page 612]` doesn't mention potatoes (retrieval missed p.730). | Cited `[612]` / Ret `[228, 543, 612, 735, 1990]` | 1.0 | 8.71 s |

*\*`BI-04` had `claim_support=0.0` strictly because the lexical-overlap verifier checks one sentence containing `[Page 329]` (`"The exchange takes place on [Page 329]."`), which has generic words instead of character names — a known limitation of sentence-local lexical overlap.*

---

## 4. Guided Writing Coach Evaluation (3 Scenarios)

| ID | User Prompt | Questions | Words | Honest Assessment |
|---|---|---:|---:|---|
| `WC-01` | College hostel day-one memory | **1** | 23 | **PASS** — warm, zero invented memories, 1 open question (minor: slightly generic opener + 🌟). |
| `WC-02` | Real memory + fictional mysterious letter | **1** | 30 | **PASS** — explicitly separated real memory from fictional idea, 1 focused question. |
| `WC-03` | Hinglish personal book request (`"mujhe apni college life pe..."`) | **2** | 30 | **PARTIAL / BUG** — replied in **English** instead of Hinglish and asked **2** questions (language directive needs stronger priority when `writing_coach=True`). |

---

## 5. Known Remaining Gaps (Next Improvements)
1. **Opening-chapter metadata routing (`BI-01`):** Add an explicit `page <= 15` / `"Chapter 1"` boost when the query asks for `"opening scene"`, `"first chapter"`, or `"beginning of the book"`.
2. **Nested storyteller resolution (`BI-05`):** Small `qwen3:1.7b` still confuses `"heard it from Matryona"` with `"Matryona tells the story"` — requires explicit `(frame_speaker, quoted_source, inner_character)` extraction or a larger generator.
3. **Writing Coach Hinglish continuity (`WC-03`):** Strengthen recency language directive when `writing_coach=True` so Roman-Hindi requests stay in Hinglish and stay capped at 1 question.
4. **Missing edition:** *Crime and Punishment* was not available on disk and still needs to be uploaded if testing is desired.
