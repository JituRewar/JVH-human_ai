"""Phase 10 Multilingual Evaluation Suite (Dev + Validation + English Negative Controls).

Covers all 20 categories from Phase 10 Task 12:
- Standard English & 60 English negative controls (with ambiguous tokens like sun/main/par/mat/log/me/no/do/hi)
- Roman Hindi, Devanagari Hindi, Natural Hinglish
- Informal spelling & typing errors (mhuje, smjh, nhi, krna, btao, acha, kyu, etc.)
- Short contextual replies, explicit language switching, quoted text
- Translation, writing/rewriting, technical programming, math, emotional, casual social
- Multi-turn continuity, multilingual memory/forget, multilingual RAG
"""

from __future__ import annotations

DEV_MULTILINGUAL_CASES: list[dict] = [
    # --- Roman Hindi & Informal Spelling (20) ---
    {"id": "M-RH-01", "split": "dev", "cat": "roman_hindi", "text": "mhuje smjh nhi aaya", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-02", "split": "dev", "cat": "informal_spelling", "text": "muje ye topic bilkul smjh nahi aaya", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-03", "split": "dev", "cat": "informal_spelling", "text": "bas sun lo yaar", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-04", "split": "dev", "cat": "informal_spelling", "text": "rehne de bhai", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-05", "split": "dev", "cat": "informal_spelling", "text": "ho gaya kaam", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-06", "split": "dev", "cat": "informal_spelling", "text": "kar raha hu", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-07", "split": "dev", "cat": "typo", "text": "kyu krna h?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-08", "split": "dev", "cat": "typo", "text": "btao na", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-09", "split": "dev", "cat": "informal_spelling", "text": "acha theek hai", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-10", "split": "dev", "cat": "informal_spelling", "text": "ruk jao bhai", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-11", "split": "dev", "cat": "informal_spelling", "text": "chhod ye baat", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-12", "split": "dev", "cat": "informal_spelling", "text": "achha abhi krta hu", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-13", "split": "dev", "cat": "informal_spelling", "text": "kyo nai aa rha?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-14", "split": "dev", "cat": "informal_spelling", "text": "kal subah milte hain", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-15", "split": "dev", "cat": "emotional", "text": "aaj bahut thak gaya hu yaar, dimaag kharab hai", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-16", "split": "dev", "cat": "casual_social", "text": "kya haal hai bhai?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-17", "split": "dev", "cat": "memory_request", "text": "yaad rakhna mera exam agle mahine hai", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-18", "split": "dev", "cat": "forget_request", "text": "mera phone number bhool jao", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-19", "split": "dev", "cat": "math", "text": "agar 15 mein se 7 ghataye toh kitna bachega?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-RH-20", "split": "dev", "cat": "casual_social", "text": "theek hai, baad me baat karte hain", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},

    # --- Natural Hinglish & Technical / RAG (15) ---
    {"id": "M-HNG-01", "split": "dev", "cat": "hinglish_rag", "text": "Is book me failure ke baare me kya bataya hai?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-02", "split": "dev", "cat": "hinglish_rag", "text": "Author ne success ko kaise explain kiya hai?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-03", "split": "dev", "cat": "hinglish_rag", "text": "Chapter 2 ka main concept smjhao.", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-04", "split": "dev", "cat": "hinglish_tech", "text": "Docker container ka port 8080 kaise expose krna h?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-05", "split": "dev", "cat": "hinglish_tech", "text": "Python me `async def` aur `await` kab use krte hain?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-06", "split": "dev", "cat": "hinglish_tech", "text": "API rate limiting kya hoti hai aur Redis se kaise handle kare?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-07", "split": "dev", "cat": "hinglish_rag", "text": "PulseLog ka default viewer port kya h?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-08", "split": "dev", "cat": "hinglish_writing", "text": "Ye email thoda polite aur formal bana do yaar.", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-09", "split": "dev", "cat": "hinglish_tech", "text": "Git merge conflict resolve krne ka easy tarika btao.", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-10", "split": "dev", "cat": "hinglish_emotional", "text": "Mera mood kharab hai, book ki baat baad mein karenge.", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-11", "split": "dev", "cat": "hinglish_tech", "text": "SQLite WAL mode enable krne se concurrency improve hoti hai kya?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-12", "split": "dev", "cat": "hinglish_tech", "text": "FastAPI me CORS error aa rha hai, kaise fix karu?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-13", "split": "dev", "cat": "hinglish_rag", "text": "Is PDF ke page 4 pe kya likha hai?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-14", "split": "dev", "cat": "hinglish_math", "text": "14 * 7 - 12 ka exact answer kya hoga?", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HNG-15", "split": "dev", "cat": "hinglish_tech", "text": "https://example.com/docs pe jo JSON schema hai wo smjhao.", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": None},

    # --- Devanagari Hindi (10) ---
    {"id": "M-HI-01", "split": "dev", "cat": "devanagari_hindi", "text": "मुझे यह समझ नहीं आया।", "exp_lang": "hindi", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HI-02", "split": "dev", "cat": "devanagari_rag", "text": "इस किताब में सफलता के बारे में क्या लिखा है?", "exp_lang": "hindi", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HI-03", "split": "dev", "cat": "devanagari_tech", "text": "मुझे बताओ कि API rate limiting क्या होती है?", "exp_lang": "hindi", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HI-04", "split": "dev", "cat": "devanagari_emotional", "text": "आज मेरा मन बहुत उदास है, बस मेरी बात सुन लो।", "exp_lang": "hindi", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HI-05", "split": "dev", "cat": "devanagari_social", "text": "नमस्ते, आप कैसे हैं?", "exp_lang": "hindi", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HI-06", "split": "dev", "cat": "devanagari_rag", "text": "अध्याय 2 का मुख्य विचार क्या है?", "exp_lang": "hindi", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HI-07", "split": "dev", "cat": "devanagari_tech", "text": "Python में list comprehension कैसे काम करता है?", "exp_lang": "hindi", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HI-08", "split": "dev", "cat": "devanagari_memory", "text": "याद रखना कि मुझे चाय पसंद है।", "exp_lang": "hindi", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HI-09", "split": "dev", "cat": "devanagari_math", "text": "25 का वर्ग कितना होता है?", "exp_lang": "hindi", "exp_explicit": None, "prev_lang": None},
    {"id": "M-HI-10", "split": "dev", "cat": "devanagari_hindi", "text": "कृपया इसे सरल शब्दों में समझाइए।", "exp_lang": "hindi", "exp_explicit": None, "prev_lang": None},

    # --- Explicit Language Switching & Quoted Text & Continuity (15) ---
    {"id": "M-SW-01", "split": "dev", "cat": "explicit_switch", "text": "Explain this in English.", "exp_lang": "english", "exp_explicit": "english", "prev_lang": "hinglish"},
    {"id": "M-SW-02", "split": "dev", "cat": "explicit_switch", "text": "Hinglish mein batao, Python decorator kya hota hai?", "exp_lang": "hinglish", "exp_explicit": "hinglish", "prev_lang": "english"},
    {"id": "M-SW-03", "split": "dev", "cat": "explicit_switch", "text": "Reply in Hindi please.", "exp_lang": "hindi", "exp_explicit": "hindi", "prev_lang": "english"},
    {"id": "M-SW-04", "split": "dev", "cat": "explicit_switch", "text": "हिंदी में बताओ।", "exp_lang": "hindi", "exp_explicit": "hindi", "prev_lang": "english"},
    {"id": "M-SW-05", "split": "dev", "cat": "quoted_text", "text": 'He said "reply in Hindi" in his email, can you summarize?', "exp_lang": "english", "exp_explicit": None, "prev_lang": "english"},
    {"id": "M-SW-06", "split": "dev", "cat": "quoted_text", "text": "Summarize this note: 'Please answer in Hinglish only.'", "exp_lang": "english", "exp_explicit": None, "prev_lang": "english"},
    {"id": "M-SW-07", "split": "dev", "cat": "continuity", "text": "Okay.", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": "hinglish"},
    {"id": "M-SW-08", "split": "dev", "cat": "continuity", "text": "Continue.", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": "hinglish"},
    {"id": "M-SW-09", "split": "dev", "cat": "continuity", "text": "Why?", "exp_lang": "hindi", "exp_explicit": None, "prev_lang": "hindi"},
    {"id": "M-SW-10", "split": "dev", "cat": "continuity", "text": "Haan", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": "hinglish"},
    {"id": "M-SW-11", "split": "dev", "cat": "continuity_switch", "text": "Explain how Kubernetes pods communicate with services.", "exp_lang": "english", "exp_explicit": None, "prev_lang": "hinglish"},
    {"id": "M-SW-12", "split": "dev", "cat": "translation", "text": "Translate 'mujhe kal subah jaldi uthna hai' into English.", "exp_lang": "english", "exp_explicit": "english", "prev_lang": "hinglish"},
    {"id": "M-SW-13", "split": "dev", "cat": "explicit_switch", "text": "Switch to Hinglish for this explanation.", "exp_lang": "hinglish", "exp_explicit": "hinglish", "prev_lang": "english"},
    {"id": "M-SW-14", "split": "dev", "cat": "continuity", "text": "Tell me more", "exp_lang": "hinglish", "exp_explicit": None, "prev_lang": "hinglish"},
    {"id": "M-SW-15", "split": "dev", "cat": "continuity", "text": "Okay.", "exp_lang": "english", "exp_explicit": None, "prev_lang": "english"},
]

# 60 English Negative Controls (for <2% false-positive rate verification)
ENGLISH_NEGATIVE_CONTROLS: list[dict] = [
    {"id": f"EN-NEG-{i+1:02d}", "split": "val", "cat": "english_negative_control", "text": txt, "exp_lang": "english", "exp_explicit": None, "prev_lang": None}
    for i, txt in enumerate([
        "The sun rises in the east and sets in the west.",
        "Please check the main log file for any errors.",
        "Do not forget to restart the Docker container.",
        "Hi, how are you doing today?",
        "No, I do not want to delete my profile.",
        "Can you explain me how TCP handshakes work?",
        "He is a good developer, no?",
        "The par score for this golf course is 72.",
        "Lay the yoga mat on the floor before stretching.",
        "I have seen that movie twice already.",
        "Hum is a low-frequency background sound.",
        "A man walked into the library and asked for a book.",
        "We should log every failed authentication attempt.",
        "Do you have the API documentation for port 8080?",
        "So, what is the next step in the deployment?",
        "By the way, did you review the pull request?",
        "It is in the main directory under config.",
        "Please summarize Chapter 3 of the uploaded book.",
        "What did the author say about failure on page 12?",
        "Write a concise email declining the meeting politely.",
        "Fix the grammar in this sentence: She don't like apples.",
        "Calculate 14 * 7 - 12 for me.",
        "Count the number of r's in strawberry.",
        "I feel exhausted after working all weekend.",
        "Just listen for a minute, I don't need advice.",
        "Thanks a lot for your help!",
        "Goodbye, talk to you later!",
        "Remember that I prefer concise answers.",
        "Forget my temporary test note.",
        "What is the time complexity of binary search?",
        "Explain the difference between threads and processes.",
        "How does garbage collection work in Python?",
        "Show me an example of a SQL JOIN query.",
        "Why did the unit test fail with a KeyError?",
        "This function returns None if the list is empty.",
        "Keep the variable names in camelCase.",
        "Do not alter any URLs like https://example.com/api.",
        "Check if the server is listening on localhost:5432.",
        "My laptop battery died during the presentation.",
        "I lost my grandfather last winter.",
        "That is not what I meant at all.",
        "Can you elaborate on the second option?",
        "Wait, hold on a second before running that.",
        "Never mind, let's drop that task.",
        "Yes, go ahead and proceed.",
        "Could you make that shorter and clearer?",
        "What happened to the previous topic?",
        "I want to write my first novel someday.",
        "Compare REST and GraphQL for mobile apps.",
        "How do I configure nginx as a reverse proxy?",
        "What is the capital of France?",
        "Who wrote War and Peace?",
        "When should I use an index in PostgreSQL?",
        "Is Redis single-threaded?",
        "Tell me a short story about a lighthouse.",
        "Review this Python snippet for potential bugs.",
        "How do I set up a virtual environment in Linux?",
        "Explain overfitting and underfitting in machine learning.",
        "What are the ACID properties in databases?",
        "Please list three benefits of unit testing.",
    ])
]

