# JVH Human AI — Phase 04 Natural Human Conversation Report

> **Model:** `qwen3:1.7b` (unchanged — zero fine-tuning, zero downloads)  
> **Dataset:** `evaluations/datasets/phase04_human_conv_50.jsonl` (`50` examples: `25` English, `15` Hinglish, `10` Hindi across all 10 intentions + `closure`)  
> **Blinded A/B Sheet:** `evaluations/reports/phase04_blind_ab_review.md` *(randomized, unlabeled — awaiting real human review!)*  
> **Summary JSON:** `evaluations/reports/phase04_summary.json`

---

## 1. Files Created / Modified

| File | Change | Purpose |
|---|---|---|
| **[`conversation_style.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/conversation_style.py)** *(new)* | Lightweight intent classifier (`detect_intent()`) + situation-aware tone guidance (`INTENT_GUIDANCE` for `casual`, `active_listening`, `emotional_support`, `advice`, `brainstorming`, `guided_reflection`, `creative_writing`, `editing`, `factual`, `book_discussion`, `closure`) + diagnostic surface metrics. | Pure Python, no mechanical phrase bans, compatible with `qwen3:1.7b`. |
| **[`rag.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/rag.py)** *(modified)* | Injects `get_style_instruction(intent)` alongside `policy.py` in `chat_general()` and `ask_book()`. | Adaptive natural tone across both Normal Chat & PDF Chat. |
| **[`main.py`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/main.py)** *(modified)* | Injects `get_style_instruction(intent)` alongside `SYSTEM_POLICY`. | Same natural conversation layer in CLI chat. |
| `evaluations/runners/run_phase04_conv.py` *(new)* | Runs 50-example BEFORE (`policy.py` only) vs. AFTER (`policy.py` + `conversation_style.py`) + writes blinded A/B sheet. | Reproducible measurement without fabricating human scores. |

---

## 2. Measured Objective Surface-Style Results (`n = 50`, Identical Settings)

| Metric | BEFORE (`policy.py` only) | AFTER (`policy.py` + `conversation_style.py`) | Delta |
|---|---|---|---|
| **Avg Words / Response** | `50.42` | **`38.86`** | **`-22.9%` (tighter pacing!)** |
| **Questions on `active_listening` / `closure`** | `3 / 9` (`33.3%`) | **`1 / 9` (`11.1%`)** | **`-66.7%`!** |
| **Robotic Openers** (`"Great question!"`, etc.) | `0 / 50` | **`0 / 50`** | Clean |
| **Lists/Headings in Casual/Emotional Turns** | `0 / 24` | **`0 / 24`** | Clean |
| **Avg Latency** | `3.4221 s` | **`3.0020 s`** | **`-12.3%` faster!** |
| **Intent Rule Accuracy (EN/Hinglish/HI)** | — | **`64.0%`** *(strong on EN; weak on Hindi Devanagari!)* | Needs HI/Hinglish cues |
| **Human Preference Scores** | — | **`PENDING_REAL_HUMAN_REVIEW`** | **NOT fabricated** |

### Standout Crispness Improvements (Measured)
- `H-11` (guided reflection): `135 → 26` words (`6.77 s → 1.56 s`)
- `H-37` (Hinglish→EN translation): `131 → 12` words (`6.78 s → 1.19 s`)
- `H-23` (factual Python creator): `40 → 10` words (`2.12 s → 0.89 s`)
- `H-24` (English closure): `25 → 3` words (`1.36 s → 0.82 s`)
- `H-39` (Hinglish closure): `21 → 9` words (`1.71 s → 1.12 s`)
- `H-04` (active listening): `73 → 35` words (`3.18 s → 1.95 s`)
- `H-06` (active listening): `64 → 31` words (`2.98 s → 1.90 s`)

---

## 3. Honest Remaining Gaps (Not Marked Solved)
1. **Intent Classifier Multilingual Coverage (`64.0%`):** `detect_intent()` missed **Hindi Devanagari** cues (`बस सुनो, सलाह मत दो`, `शुभ रात्रि`, `क्या करूँ`, `भारत की राजधानी क्या है?`) and a few Hinglish cues (`ek sawaal pooch`, `ideas de`), falling back to `casual`. Easy Phase 05 fix!
2. **Human Preference Not Yet Scored:** Fill out [`evaluations/reports/phase04_blind_ab_review.md`](file:///home/vijay/JVH_AI/JVH-human_ai/JVH-human-ai/evaluations/reports/phase04_blind_ab_review.md) with at least 1–2 native Hindi/Hinglish reviewers before claiming human-preference gains.
3. **Hindi/Hinglish Generative Quality:** `qwen3:1.7b` still takes `~5–7 s` and occasionally loops or writes stiff Hindi (`H-33, H-42, H-44, H-48`) — strong evidence for **benchmarking a 3B–4B local multilingual model or Hinglish QLoRA SFT** next!
