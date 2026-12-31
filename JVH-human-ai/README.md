# JVH Human AI

Local-first English / Hindi / Hinglish conversational AI with conditional PDF book RAG, deterministic tools, and a unified typed execution pipeline.

## Architecture

All entry points share one authoritative orchestration path:

- **Contracts:** `jvh/contracts.py` (`ConversationRequest`, `ConversationResponse`, `RoutingSummary`, `EvidenceProvenance`)
- **Orchestrator:** `jvh/pipeline.py` (`ConversationalPipeline.handle(request)`)
- **Configuration:** `jvh/config.py` (`RuntimeConfig`, `get_runtime_config()`, capability probing & validation)
- **Diagnostics:** `jvh/doctor.py` (`python -m jvh.doctor`)
- **Entry points:**
  - CLI: `main.py`
  - Streamlit UI: `app.py` (via `rag.handle_request`)
  - Evaluation: `eval/eval_suite.py`
  - Compatibility facade: `rag.py` (`chat_general`, `ask_book`, `answer_book_metadata`)

## Quick Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # optional: customize OLLAMA_HOST, JVH_MODEL, JVH_NUM_CTX
```

Ensure Ollama is running locally and has your configured model tag installed (default: `qwen3:1.7b`):

```bash
ollama list
```

## Diagnostics (`doctor`)

```bash
# Offline check (dependencies + config)
python -m jvh.doctor --offline

# Full check including live Ollama model metadata & capability verification
python -m jvh.doctor
```

## Running

```bash
# CLI chat
python main.py

# Streamlit UI (Normal Chat, PDF Chat, Guided Writing Coach)
streamlit run app.py
```

## Running Tests & Compile Checks

```bash
python -m compileall -q jvh main.py app.py rag.py eval/eval_suite.py tests
python -m unittest discover -s tests -v
python -m unittest test_profile_memory.py -v
```

## Privacy

Local-only by default. Do not commit private books, PDFs, conversation histories, SQLite databases, cached embeddings, or `.env` files (covered by `.gitignore`).

