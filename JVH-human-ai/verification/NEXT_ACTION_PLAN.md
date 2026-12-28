# Next 30-Day Improvement Plan

## Single #1 Problem To Solve First
**Hinglish generation & echo safety (`HT-02` verbatim echo + `HT-14` incoherent Hinglish + `E-17` Hinglish grief + `CONT-Hinglish` EN switch).**  
It directly breaks JVH Human AI's core promise for Indian users — and it can be partially fixed in **1 hour** (echo similarity guard + CLI wiring) before evaluating a **3B–4B multilingual model**.

## 30-Day Roadmap

| Week | Track A — Engineering (No Training) | Track B — Data & Eval |
|---|---|---|
| **Week 1** | 1. Add **user-echo similarity detector** (Jaccard/sequence ≥ 0.75) to `multilingual.py` (`HT-02`).<br>2. Wire `multilingual.py` + `book_intelligence.py` into `main.py` (CLI parity).<br>3. Fix **inline numbered-item parser** in `continuation.py` (`CONT-EN`).<br>4. Add **opening-chapter (`page <= 15`) boost** in `retrieval.py` (`RB-WP-01`). | Start human review of the **82 extracted records** using `HUMAN_ANNOTATION_GUIDE_HINGLISH.md` (target: 10–15/day). |
| **Week 2** | 1. Add deterministic `datetime` calendar validator (`P2-06`) & negation-polarity warning (`P2-25`).<br>2. Add strict **entity-exclusion filter** for `R-DEV-03` (*AetherLight vs AetherLeaf*).<br>3. Fix stray emoji / Writing Coach cliché prompt wording (`HT-01`, `HT-08`). | Complete **blinded A/B human review** of `evaluations/reports/phase04_blind_ab_review.md` (50 pairs). |
| **Week 3** | Benchmark **1 stronger local 3B–4B multilingual model** vs `qwen3:1.7b` (when RAM ≥ 6 GiB free) specifically on `hi_en (53.3%)`, `HT-14`, `E-17`, `P2-15/16`, `RB-BK-04`. | Collect **150+ native Hinglish & emotional/grief DPO pairs** (consented, anonymized). |
| **Week 4** | Run the **locked `heldout_test`** (`chat` + `rag`) once all non-training fixes & winning base model are frozen. | Reach **350–500 approved records** in `datasets/reviewed/`; re-evaluate Phase 11 **GO/NO-GO** for off-laptop QLoRA + DPO (`EXP-FT-001`). |
