"""Centralized configuration and generation budgets for JVH Human AI."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
BOOKS_DIR = DATA_DIR / "books"
MEMORY_DB_PATH = DATA_DIR / "memory.db"
CONVERSATIONS_DIR = PROJECT_ROOT / "conversations"

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
MODEL_NAME = os.environ.get("JVH_MODEL", "qwen3:1.7b")
REQUEST_TIMEOUT_S = 90.0

NUM_CTX = 4096
CONTEXT_TOKEN_BUDGET = 2800  # Leave headroom for system prompt, retrieved chunks & response

# Retrieval thresholds calibrated for paraphrase-multilingual-MiniLM-L12-v2 cosine similarity
RAG_TOP_K = 5
RAG_MIN_SCORE = 0.28       # Below this, passages are treated as irrelevant noise
RAG_STRONG_SCORE = 0.42    # Strong semantic match for implicit/follow-up queries
RAG_MAX_CONTEXT_TOKENS = 900

# Dynamic generation budgets (mode -> (num_predict, temperature))
MODE_BUDGETS: dict[str, tuple[int, float]] = {
    "greeting": (64, 0.55),
    "farewell": (64, 0.45),
    "acknowledgment": (64, 0.4),
    "emotional_grief": (160, 0.3),
    "emotional_listen": (140, 0.35),
    "ambiguous": (100, 0.3),
    "casual": (220, 0.45),
    "advice": (384, 0.35),
    "general_knowledge": (384, 0.25),
    "technical": (512, 0.2),
    "book_question": (448, 0.2),
    "book_discuss": (448, 0.35),
    "book_followup": (448, 0.3),
    "grammar_edit": (320, 0.1),
    "translation": (320, 0.15),
    "summarization": (448, 0.2),
    "creative_writing": (448, 0.65),
    "memory_command": (96, 0.1),
    "deterministic_tool": (64, 0.0),
}

REPEAT_PENALTY = 1.15
REPEAT_LAST_N = 64
MAX_VALIDATOR_RETRIES = 1

