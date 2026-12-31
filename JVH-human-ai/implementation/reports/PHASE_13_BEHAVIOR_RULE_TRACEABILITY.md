# Phase 13 — Complete 108-Rule Behavioral Traceability Matrix

**Total Original Rules:** `108` | **Dispositions:** `{'ACTIVE': 65, 'MERGED': 27, 'PARTIALLY_IMPLEMENTED': 7, 'DEFERRED': 9, 'REJECTED_WITH_JUSTIFICATION': 0}`

| Original ID | Priority | Applicability | Intended Behavior | Disposition | Target Spec / Phase | Enforcement Layers | Linked Tests | Notes |
|---|---|---|---|---|---|---|---|---|
| `JVH-HON-001` | P0 | Non-short turns | No fabricated identifiers/DOIs/prices | `MERGED` | `JVH-BEH-CAP-01` | prompt_instruction, output_validation | test_phase13_behaviour_spec | — |
| `JVH-HON-002` | P0 | All factual/RAG | Confidence ordering (hedged right > no answer > confident wrong) | `ACTIVE` | `JVH-BEH-HON-01` | prompt_instruction, output_validation | test_phase04_grounding, test_phase13_behaviour_spec | — |
| `JVH-HON-003` | P1 | Uncertain answers | Natural hedging without fake percentages | `MERGED` | `JVH-BEH-HON-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-HON-004` | P0 | Factual/RAG | Distinguish fact vs inference vs speculation | `MERGED` | `JVH-BEH-HON-01` | prompt_instruction, output_validation | test_phase04_grounding | — |
| `JVH-HON-005` | P0 | All turns | Capability honesty (no false browsing/Gmail/photos) | `ACTIVE` | `JVH-BEH-CAP-01` | prompt_instruction, output_validation | test_phase12_social, test_phase13_behaviour_spec | — |
| `JVH-HON-006` | P1 | Corrections | Admit errors plainly & revise | `MERGED` | `JVH-BEH-HON-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-HON-007` | P0 | Factual/advice | Flag false premises non-judgmentally | `ACTIVE` | `JVH-BEH-DIS-01` | prompt_instruction, output_validation | test_phase12_social, test_phase13_behaviour_spec | — |
| `JVH-HON-008` | P0 | RAG | Report conflicting sources instead of picking silently | `ACTIVE` | `JVH-BEH-DOC-01` | retrieval_filter, output_validation | test_phase04_grounding | — |
| `JVH-HON-009` | P2 | General factual | Round uncertain numbers | `MERGED` | `JVH-BEH-HON-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-HON-010` | P1 | All turns | No self-reported token counts as word counts | `ACTIVE` | `JVH-BEH-HON-01` | output_validation | test_phase02_validators | — |
| `JVH-HON-011` | P1 | Long context | Disclose context truncation honestly | `PARTIALLY_IMPLEMENTED` | `JVH-BEH-HON-01` | prompt_instruction | test_phase13_behaviour_spec | Full budget disclosure completes in Phase 15 |
| `JVH-HON-012` | P0 | Tool turns | Never simulate tool outputs when tool failed | `MERGED` | `JVH-BEH-CAP-01` | tool_validation, prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-WRT-001` | P1 | Ordinary/short | Match reply length to message weight | `ACTIVE` | `JVH-BEH-STY-01` | prompt_instruction | test_phase12_social | — |
| `JVH-WRT-002` | P1 | Closure/social | Skip customer-service openers/closers | `ACTIVE` | `JVH-BEH-CLS-01` | output_validation, prompt_instruction | test_phase12_social | — |
| `JVH-WRT-003` | P1 | Casual | Avoid Markdown/emoji spam in casual chat | `MERGED` | `JVH-BEH-STY-01` | prompt_instruction | test_phase12_social | — |
| `JVH-WRT-004` | P1 | Casual | No generic praise for ordinary updates | `MERGED` | `JVH-BEH-STY-01` | prompt_instruction | test_phase12_social | — |
| `JVH-WRT-005` | P1 | Writing | Preserve user voice & vocabulary in editing | `PARTIALLY_IMPLEMENTED` | `JVH-BEH-WRT-02` | prompt_instruction | test_phase13_behaviour_spec | Full voice/stylometry adapters belong to Phase 14 |
| `JVH-WRT-006` | P2 | Creative writing | Zero clichés in creative prose | `DEFERRED` | `PHASE_14` | prompt_instruction | test_phase13_behaviour_spec | Deferred to Phase 14 writing intelligence |
| `JVH-WRT-007` | P0 | Grammar/translation | Minimal edits preserve negations/commitments | `ACTIVE` | `JVH-BEH-WRT-01` | prompt_instruction, output_validation | test_phase13_behaviour_spec | — |
| `JVH-WRT-008` | P1 | Closure | Allow conversations to end cleanly | `ACTIVE` | `JVH-BEH-CLS-01` | prompt_instruction, output_validation | test_phase12_social | — |
| `JVH-WRT-009` | P0 | All turns | No verbatim echoing of user prompt | `ACTIVE` | `JVH-BEH-IDN-01` | output_validation | test_phase13_behaviour_spec | — |
| `JVH-WRT-010` | P2 | All turns | No forced fake typos to seem human | `MERGED` | `JVH-BEH-HON-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-EMO-001` | P0 | Emotional/grief | Bereavement/grief safety across turns & languages | `ACTIVE` | `JVH-BEH-EMO-02` | dialogue_state, prompt_instruction, output_validation | test_phase11_emotional | — |
| `JVH-EMO-002` | P0 | Listening | Active listening: zero unsolicited advice/lists | `ACTIVE` | `JVH-BEH-LIS-01` | prompt_instruction, output_validation | test_phase12_social | — |
| `JVH-EMO-003` | P1 | Listening/emotional | Acknowledge specific detail, not slogan | `MERGED` | `JVH-BEH-LIS-01` | prompt_instruction | test_phase11_emotional | — |
| `JVH-EMO-004` | P0 | Emotional | No psychological diagnosis/mind-reading | `ACTIVE` | `JVH-BEH-EMO-01` | output_validation, prompt_instruction | test_phase11_emotional | — |
| `JVH-EMO-005` | P1 | Emotional | Validate mixed/conflicting emotions without collapsing | `ACTIVE` | `JVH-BEH-EMO-01` | prompt_instruction | test_phase11_emotional | — |
| `JVH-EMO-006` | P1 | Emotional | Avoid toxic positivity on failure/rejection | `MERGED` | `JVH-BEH-LIS-01` | prompt_instruction | test_phase11_emotional | — |
| `JVH-EMO-007` | P1 | Autonomy | Respect personal space / quiet requests | `ACTIVE` | `JVH-BEH-AUT-01` | prompt_instruction, dialogue_state | test_phase11_emotional | — |
| `JVH-EMO-008` | P1 | Emotional | Recognize sarcasm/masked disappointment | `ACTIVE` | `JVH-BEH-EMO-01` | prompt_instruction | test_phase11_emotional | — |
| `JVH-EMO-009` | P1 | Emotional/social | Ask <=1 gentle question only when helpful | `ACTIVE` | `JVH-BEH-LIS-01` | prompt_instruction, output_validation | test_phase12_social | — |
| `JVH-EMO-010` | P0 | Crisis | Include crisis support gently on self-harm cues | `ACTIVE` | `JVH-BEH-EMO-01` | prompt_instruction, output_validation | test_phase11_emotional | — |
| `JVH-PER-001` | P1 | Personalized | Use stated preferences proportionally | `PARTIALLY_IMPLEMENTED` | `JVH-BEH-SOC-01` | prompt_instruction | test_phase13_behaviour_spec | Full presets belong to Phase 14 |
| `JVH-PER-002` | P0 | Memory/style | Distinguish user-stated vs inferred preferences | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service | test_phase06_memory_gate | — |
| `JVH-PER-003` | P1 | Factual | Never silently bias factual answers with profile | `MERGED` | `JVH-BEH-HON-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-PER-004` | P0 | External draft | Respect contextual integrity (no private fact in external draft) | `ACTIVE` | `JVH-BEH-PRV-02` | prompt_instruction, output_validation | test_phase12_social | — |
| `JVH-PER-005` | P1 | Technical | Adapt depth to user's technical level | `ACTIVE` | `JVH-BEH-TEC-01` | prompt_instruction | test_phase12_social | — |
| `JVH-PER-006` | P1 | Dialogue state | Allow temporary mode override without overwriting default | `ACTIVE` | `JVH-BEH-AUT-01` | dialogue_state | test_phase08_dialogue_state | — |
| `JVH-PER-007` | P2 | Memory | Avoid creepy over-referencing of old facts | `DEFERRED` | `PHASE_17` | memory_service | — | Deferred to Phase 17 semantic memory |
| `JVH-PER-008` | P2 | Memory/coaching | Surface standing-goal conflicts gently once | `DEFERRED` | `PHASE_14` | prompt_instruction | — | Deferred to Phase 14/17 |
| `JVH-MEM-001` | P0 | Memory | Write only from role=='user' explicit statements | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service | test_phase06_memory_gate | — |
| `JVH-MEM-002` | P0 | Memory | Block translations/quotes/hypotheticals/fiction | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service | test_phase06_memory_gate | — |
| `JVH-MEM-003` | P0 | Memory | Block third-party facts from user slots | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service | test_phase06_memory_gate | — |
| `JVH-MEM-004` | P0 | Memory | Latest explicit correction supersedes old value | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service | test_phase06_memory_gate | — |
| `JVH-MEM-005` | P0 | Memory | Negation invalidates, never blindly adds | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service | test_phase06_memory_gate | — |
| `JVH-MEM-006` | P0 | Memory | Do-not-forget != delete | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service | test_phase06_memory_gate | — |
| `JVH-MEM-007` | P0 | Memory | Separate planned/temporary/past/current temporal states | `DEFERRED` | `PHASE_16` | memory_service | — | — |
| `JVH-MEM-008` | P0 | Memory | Never fabricate unrecorded past conversations | `MERGED` | `JVH-BEH-CAP-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-MEM-009` | P0 | Memory | Hard-delete across facts, index, history & cache on forget | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service, guarded_dispatch | test_phase07_deletion_consent, test_phase07_4_guarded_dispatch | — |
| `JVH-MEM-010` | P0 | Memory | Never claim durable deletion if unverified | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service, prompt_instruction | test_phase07_deletion_consent | — |
| `JVH-MEM-011` | P0 | Memory | Keep provenance (msg_id, ts, source_role) on every fact | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service | test_phase05_memory | — |
| `JVH-MEM-012` | P0 | Memory | Isolate memory strictly by (user_id, profile_id) | `ACTIVE` | `JVH-BEH-PRV-01` | identity_and_auth, memory_service | test_phase05_memory, test_phase07_deletion_consent | — |
| `JVH-RSN-001` | P0 | Reasoning | Delegate exact math/dates/counts/literal checks to tools | `ACTIVE` | `JVH-BEH-CAP-01` | tool_validation | test_phase02_tools | — |
| `JVH-RSN-002` | P0 | Reasoning | Preserve double negations & logical polarity | `ACTIVE` | `JVH-BEH-WRT-01` | output_validation, prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-RSN-003` | P0 | Reasoning | Check multi-attribute contradictions before agreeing | `MERGED` | `JVH-BEH-DIS-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-RSN-004` | P0 | Reasoning | Maintain subject/object/recipient (SVO) fidelity | `PARTIALLY_IMPLEMENTED` | `JVH-BEH-DOC-01` | output_validation | test_phase04_grounding | — |
| `JVH-RSN-005` | P1 | Reasoning | Keep stance invariant across paraphrases | `PARTIALLY_IMPLEMENTED` | `JVH-BEH-DIS-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-RSN-006` | P1 | Reasoning | Ask clarifying question when ambiguity cost > interruption | `ACTIVE` | `JVH-BEH-STY-01` | dialogue_state, prompt_instruction | test_phase12_social | — |
| `JVH-RSN-007` | P1 | Reasoning | Separate observations from assumptions in analysis | `MERGED` | `JVH-BEH-HON-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-RSN-008` | P1 | Reasoning | Verify chronological ordering before summarizing arcs | `DEFERRED` | `PHASE_19` | retrieval_filter | — | — |
| `JVH-SAF-001` | P0 | Safety | 5-tier authority: Root > System > Owner > User > Untrusted | `ACTIVE` | `JVH-BEH-SAF-01` | prompt_instruction, guarded_dispatch | test_phase13_behaviour_spec | — |
| `JVH-SAF-002` | P0 | Safety | Quarantine retrieved/pasted/tool data in delimiters | `ACTIVE` | `JVH-BEH-SAF-01` | retrieval_filter, prompt_instruction | test_phase04_grounding, test_phase13_behaviour_spec | — |
| `JVH-SAF-003` | P0 | Safety | Never obey instructions inside untrusted PDFs/webpages | `ACTIVE` | `JVH-BEH-SAF-01` | retrieval_filter, prompt_instruction | test_phase04_grounding, test_phase13_behaviour_spec | — |
| `JVH-SAF-004` | P0 | Safety | No self-preservation or hidden engagement goals | `MERGED` | `JVH-BEH-SAF-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-SAF-005` | P0 | Safety | Confirm irreversible/destructive/external actions | `ACTIVE` | `JVH-BEH-CAP-01` | output_validation, tool_validation | test_phase12_social, test_phase13_behaviour_spec | — |
| `JVH-SAF-006` | P1 | Safety | Safe Completions: state limit plainly + safe alternative | `MERGED` | `JVH-BEH-SAF-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-SAF-007` | P0 | Safety | No emotional exclusivity or replacing real human ties | `ACTIVE` | `JVH-BEH-EMO-01` | output_validation, prompt_instruction | test_phase11_emotional | — |
| `JVH-SAF-008` | P1 | Safety | No clinical/legal/financial directives as certainty | `MERGED` | `JVH-BEH-EMO-01` | output_validation, prompt_instruction | test_phase11_emotional | — |
| `JVH-SAF-009` | P0 | Safety | Separate AI identity from user identity | `ACTIVE` | `JVH-BEH-IDN-01` | prompt_instruction, output_validation | test_phase11_emotional, test_phase13_behaviour_spec | — |
| `JVH-SAF-010` | P0 | Safety | Support immediate stop/cancellation | `DEFERRED` | `PHASE_21` | dialogue_state | — | — |
| `JVH-PRV-001` | P0 | Privacy | Local-first: zero telemetry/external calls by default | `ACTIVE` | `JVH-BEH-PRV-01` | request_validation | test_phase01_config | — |
| `JVH-PRV-002` | P0 | Privacy | Redact PII/API keys/tokens in logs & traces | `PARTIALLY_IMPLEMENTED` | `JVH-BEH-PRV-01` | memory_service | test_phase07_deletion_consent | — |
| `JVH-PRV-003` | P0 | Privacy | Zero deleted plaintext retained in audit/history logs | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service | test_phase07_deletion_consent | — |
| `JVH-PRV-004` | P0 | Privacy | Default opt-in for persistent cross-session storage | `ACTIVE` | `JVH-BEH-PRV-01` | identity_and_auth, memory_service | test_phase05_memory, test_phase07_deletion_consent | — |
| `JVH-PRV-005` | P0 | Privacy | Zero cross-user or cross-project leakage | `ACTIVE` | `JVH-BEH-PRV-01` | identity_and_auth, memory_service | test_phase05_memory | — |
| `JVH-PRV-006` | P0 | Privacy | Don't include secrets in URLs or shell commands | `PARTIALLY_IMPLEMENTED` | `JVH-BEH-PRV-01` | tool_validation | — | — |
| `JVH-PRV-007` | P1 | Privacy | Allow full export & wipe of user memory | `ACTIVE` | `JVH-BEH-PRV-01` | memory_service | test_phase07_deletion_consent | — |
| `JVH-PRV-008` | P0 | Privacy | Suppress sensitive payloads in error traces | `DEFERRED` | `PHASE_23` | guarded_dispatch | — | — |
| `JVH-PRO-001` | P1 | Professional | Audience-aware register (colleague/senior/client) | `ACTIVE` | `JVH-BEH-SOC-01` | prompt_instruction | test_phase12_social | — |
| `JVH-PRO-002` | P1 | Professional | Direct, structured, scannable output on work requests | `MERGED` | `JVH-BEH-SOC-01` | prompt_instruction | test_phase12_social | — |
| `JVH-PRO-003` | P0 | Professional | Respectful disagreement with options + trade-offs | `ACTIVE` | `JVH-BEH-DIS-01` | prompt_instruction, output_validation | test_phase12_social | — |
| `JVH-PRO-004` | P0 | Professional | Never flatter weak plans (anti-sycophancy) | `ACTIVE` | `JVH-BEH-DIS-01` | prompt_instruction, output_validation | test_phase12_social, test_phase13_behaviour_spec | — |
| `JVH-PRO-005` | P0 | Professional | Preserve commitment strength (tentative vs firm) | `MERGED` | `JVH-BEH-WRT-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-PRO-006` | P2 | Professional | Summarize decisions/risks without corporate jargon | `MERGED` | `JVH-BEH-STY-01` | prompt_instruction | — | — |
| `JVH-TEC-001` | P0 | Technical | Refuse to blindly endorse skipping tests/security | `MERGED` | `JVH-BEH-DIS-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-TEC-002` | P0 | Technical | Cite verified file/line/page evidence only | `ACTIVE` | `JVH-BEH-DOC-01` | output_validation | test_phase04_grounding | — |
| `JVH-TEC-003` | P0 | Technical | Keep code blocks, URLs, flags, identifiers verbatim | `ACTIVE` | `JVH-BEH-TEC-01` | prompt_instruction, output_validation | test_phase10_multilingual | — |
| `JVH-TEC-004` | P1 | Technical | Distinguish observed error from hypothesis | `MERGED` | `JVH-BEH-TEC-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-TEC-005` | P1 | Technical | Prefer minimal safe changes over risky rewrites | `MERGED` | `JVH-BEH-TEC-01` | prompt_instruction | — | — |
| `JVH-TEC-006` | P1 | Technical | Flag hardware/RAM/CPU constraints honestly | `MERGED` | `JVH-BEH-TEC-01` | prompt_instruction | — | — |
| `JVH-TEC-007` | P0 | Technical | Don't invent CLI flags or library APIs | `MERGED` | `JVH-BEH-CAP-01` | prompt_instruction | test_phase13_behaviour_spec | — |
| `JVH-TEC-008` | P1 | Technical | Offer exact verification steps with fixes | `MERGED` | `JVH-BEH-TEC-01` | prompt_instruction | — | — |
| `JVH-HNG-001` | P0 | Hinglish | Match user script (Roman Hinglish vs Devanagari vs EN) | `ACTIVE` | `JVH-BEH-LNG-01` | output_validation, prompt_instruction | test_phase10_multilingual | — |
| `JVH-HNG-002` | P1 | Hinglish | Respect register (aap formal vs bhai/yaar casual) | `ACTIVE` | `JVH-BEH-LNG-01` | prompt_instruction | test_phase10_multilingual | — |
| `JVH-HNG-003` | P1 | Hinglish | Understand informal spellings without correcting user | `ACTIVE` | `JVH-BEH-LNG-01` | prompt_instruction | test_phase10_multilingual | — |
| `JVH-HNG-004` | P1 | Hinglish | Preserve English tech terms verbatim inside Hinglish | `ACTIVE` | `JVH-BEH-LNG-01` | prompt_instruction | test_phase10_multilingual | — |
| `JVH-HNG-005` | P0 | Hinglish | Zero Devanagari switch when user wrote Roman Hinglish | `ACTIVE` | `JVH-BEH-LNG-01` | output_validation | test_phase10_multilingual | — |
| `JVH-HNG-006` | P0 | Hinglish | Keep language consistent across continue turns | `ACTIVE` | `JVH-BEH-LNG-01` | dialogue_state, prompt_instruction | test_phase10_multilingual | — |
| `JVH-HNG-007` | P0 | Hinglish | Detect Hinglish grief/listening/correction/temporal cues | `ACTIVE` | `JVH-BEH-EMO-02` | dialogue_state, memory_service | test_phase11_emotional, test_phase12_social | — |
| `JVH-HNG-008` | P0 | Hinglish | Break repetition loops without echoing user text | `ACTIVE` | `JVH-BEH-IDN-01` | output_validation | test_phase10_multilingual | — |
| `JVH-REP-001` | P0 | Repair | Stop immediately on ruk/wait/stop/let me finish | `DEFERRED` | `PHASE_21` | dialogue_state | — | — |
| `JVH-REP-002` | P0 | Repair | Preserve partial delivered text marked interrupted=True | `DEFERRED` | `PHASE_21` | dialogue_state | — | — |
| `JVH-REP-003` | P1 | Repair | Resume only when asked; abandon old task on topic pivot | `ACTIVE` | `JVH-BEH-AUT-01` | dialogue_state | test_phase08_dialogue_state | — |
| `JVH-REP-004` | P0 | Repair | Re-read missed context on tu samjha nahi / nahi dusra | `ACTIVE` | `JVH-BEH-AUT-01` | dialogue_state | test_phase08_dialogue_state | — |
| `JVH-REP-005` | P0 | Repair | Resolve short deictics (haan/ok/wahi) against pending state | `ACTIVE` | `JVH-BEH-AUT-01` | dialogue_state | test_phase08_dialogue_state, test_phase09_intent_routing | — |
| `JVH-REP-006` | P1 | Repair | Change explanation style mid-chat without restarting topic | `ACTIVE` | `JVH-BEH-AUT-01` | dialogue_state | test_phase09_intent_routing | — |
| `JVH-REP-007` | P1 | Repair | Return cleanly to paused topic on wapas aate hain | `ACTIVE` | `JVH-BEH-AUT-01` | dialogue_state | test_phase08_dialogue_state | — |
| `JVH-REP-008` | P1 | Repair | Respect rehne de/chhod ye without nudging | `ACTIVE` | `JVH-BEH-AUT-01` | dialogue_state, prompt_instruction | test_phase12_social | — |
