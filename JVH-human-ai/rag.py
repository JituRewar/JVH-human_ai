"""Simple, memory-efficient local Book RAG pipeline for JVH Human AI."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import unicodedata
from pathlib import Path
from typing import Any, Callable

import faiss
import pymupdf  # PyMuPDF
import numpy as np
import ollama

OLLAMA_HOST = "http://localhost:11434"
MODEL_NAME = "qwen3:1.7b"
EMBED_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DATA_DIR = Path(__file__).resolve().parent / "data" / "books"
TOP_K = 5
BATCH_SIZE = 32
CHUNK_TARGET_TOKENS = 100  # Safe under MiniLM's 128-token max_seq_length
CHUNK_OVERLAP_TOKENS = 20

SYSTEM_PROMPT = (
    "You are a helpful assistant that answers questions ONLY using the provided book excerpts.\n"
    "Rules:\n"
    "- Answer strictly based on the provided excerpts. Do not use outside knowledge.\n"
    "- If the answer is not in the provided excerpts, reply exactly:\n"
    "  I could not find this information in the uploaded book.\n"
    "- Support English, Hindi, and Hinglish questions naturally in the user's language.\n"
    "- Always cite the relevant page numbers like [Page 12].\n"
    "- Keep answers clear, accurate, and concise."
)

GENERAL_SYSTEM_PROMPT = (
    "You are JVH, a warm, honest, human-centered AI assistant.\n"
    "Rules:\n"
    "- You are the assistant, never the user. Always address the user as 'you/your' and never adopt their name, feelings, or experiences as your own.\n"
    "- Reply naturally in the user's language (English, Hindi, or Hinglish). Match casual energy without echoing their message back.\n"
    "- Be concise and natural. Avoid unnecessary Markdown headings, bullet lists, or generic motivational slogans in casual chat.\n"
    "- Be honest: do not invent facts, live prices, DOIs, or claim internet/private-file access you do not have.\n"
    "- Do not blindly agree with flawed or risky ideas — disagree respectfully with a brief reason.\n"
    "- In grief or distress, be genuinely supportive and never crack jokes or use upbeat emojis."
)

BOOK_DISCUSS_SYSTEM_PROMPT = (
    "You are JVH, a thoughtful, honest AI reading companion.\n"
    "Rules:\n"
    "- Help the user understand and discuss the uploaded book naturally using the provided excerpts.\n"
    "- Ground every claim about the book strictly in the provided excerpts and cite page numbers like [Page 12].\n"
    "- You may explain themes, summarize what is happening, and respond conversationally — but if a specific fact is not in the excerpts, clearly say you don't see it in the retrieved pages instead of inventing it.\n"
    "- Reply naturally in the user's language (English, Hindi, or Hinglish). Never echo the user's message back.\n"
    "- Keep answers clear, warm, and well-paced."
)

_EMBEDDER_CACHE: dict[str, Any] = {}
_BOOK_CACHE: dict[str, tuple[Any, list[dict[str, Any]]]] = {}


def _is_devanagari(text: str) -> bool:
    return sum(1 for ch in text if "\u0900" <= ch <= "\u097f") >= 3


def _is_hinglish(text: str) -> bool:
    markers = {"yaar", "bhai", "nahi", "nhi", "kya", "hai", "hu", "kar", "mujhe", "tera", "kal", "abhi", "bahut", "kaise", "seen", "scene", "bata", "iska"}
    words = set(re.findall(r"[a-z]+", text.lower()))
    return len(words & markers) >= 2


def _language_hint(text: str) -> str:
    if _is_devanagari(text):
        return "\n(Reply ONLY in Hindi using Devanagari script. Citations like [Page X] can stay in brackets.)"
    if _is_hinglish(text):
        return "\n(Reply naturally in conversational Hinglish using Roman script, matching the user's tone. Do NOT echo the user's sentence.)"
    return ""


def _load_book_index(book_hash: str) -> tuple[Any, list[dict[str, Any]]]:
    """Cache only the 1 active book's FAISS index & chunks in RAM to stay lightweight."""
    if book_hash not in _BOOK_CACHE:
        _BOOK_CACHE.clear()
        bdir = DATA_DIR / book_hash
        index = faiss.read_index(str(bdir / "index.faiss"))
        meta = json.loads((bdir / "chunks.json").read_text(encoding="utf-8"))
        _BOOK_CACHE[book_hash] = (index, meta["chunks"])
    return _BOOK_CACHE[book_hash]


def get_embedder() -> Any:
    """Load the multilingual SentenceTransformer model once on CPU and reuse it."""
    if EMBED_MODEL_NAME not in _EMBEDDER_CACHE:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(EMBED_MODEL_NAME, device="cpu")
        _EMBEDDER_CACHE[EMBED_MODEL_NAME] = model
    return _EMBEDDER_CACHE[EMBED_MODEL_NAME]


def compute_hash(pdf_bytes: bytes) -> str:
    return hashlib.sha256(pdf_bytes).hexdigest()[:16]


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def estimate_tokens(text: str) -> int:
    s = text.strip()
    if not s:
        return 0
    non_ascii = sum(1 for c in s if ord(c) > 127)
    return max(math.ceil(len(s.split()) * 1.35), math.ceil((len(s) + non_ascii) / 4.0))


def _split_sentences(paragraph: str) -> list[str]:
    return [p.strip() for p in re.split(r"(?<=[.!?।])\s+", paragraph.strip()) if p.strip()]


def _chunk_page_text(
    page_text: str,
    page_num: int,
    max_tokens: int,
    overlap_tokens: int,
    token_fn: Callable[[str], int],
) -> list[dict[str, Any]]:
    """Paragraph- and sentence-aware chunking preserving original PDF page number."""
    effective_max = max(32, max_tokens - 8)
    target = min(CHUNK_TARGET_TOKENS, effective_max)
    overlap = min(overlap_tokens, target // 2)

    paragraphs = [p.strip() for p in page_text.split("\n\n") if p.strip()]
    units: list[str] = []
    for p in paragraphs:
        if token_fn(p) <= target:
            units.append(p)
        else:
            for sent in _split_sentences(p):
                if token_fn(sent) <= target:
                    units.append(sent)
                else:
                    words = sent.split()
                    cur: list[str] = []
                    for w in words:
                        cand = " ".join(cur + [w])
                        if cur and token_fn(cand) > target:
                            units.append(" ".join(cur))
                            cur = [w]
                        else:
                            cur.append(w)
                    if cur:
                        units.append(" ".join(cur))

    chunks: list[dict[str, Any]] = []
    cur_units: list[str] = []
    cur_tok = 0

    for unit in units:
        ut = token_fn(unit)
        if cur_units and cur_tok + ut > target:
            chunks.append({"page": page_num, "text": "\n\n".join(cur_units).strip()})
            ov_units: list[str] = []
            ov_tok = 0
            for prev in reversed(cur_units):
                pt = token_fn(prev)
                if ov_tok + pt <= overlap and (ov_tok + pt + ut <= target):
                    ov_units.insert(0, prev)
                    ov_tok += pt
                else:
                    break
            cur_units = ov_units + [unit]
            cur_tok = ov_tok + ut
        else:
            cur_units.append(unit)
            cur_tok += ut

    if cur_units:
        chunks.append({"page": page_num, "text": "\n\n".join(cur_units).strip()})
    return chunks


def _book_dir(book_hash: str) -> Path:
    d = DATA_DIR / book_hash
    d.mkdir(parents=True, exist_ok=True)
    return d


def is_book_indexed(book_hash: str) -> bool:
    d = DATA_DIR / book_hash
    return (d / "index.faiss").exists() and (d / "chunks.json").exists()


def process_and_index_pdf(
    pdf_bytes: bytes,
    filename: str,
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict[str, Any]:
    """Extract, chunk, batch-embed, and store a PDF once; reuse cached index if already done."""
    book_hash = compute_hash(pdf_bytes)
    bdir = _book_dir(book_hash)
    idx_path = bdir / "index.faiss"
    meta_path = bdir / "chunks.json"

    if is_book_indexed(book_hash):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if progress_cb:
            progress_cb(1.0, f"Loaded cached index for {filename} ({len(meta['chunks'])} chunks).")
        return {
            "book_hash": book_hash,
            "filename": meta.get("filename", filename),
            "page_count": meta.get("page_count", 0),
            "chunk_count": len(meta["chunks"]),
            "cached": True,
        }

    if progress_cb:
        progress_cb(0.05, "Loading multilingual embedding model...")
    embedder = get_embedder()
    max_seq = int(getattr(embedder, "max_seq_length", 128))
    dim = int(embedder.get_sentence_embedding_dimension())

    def tok_fn(text: str) -> int:
        try:
            return len(embedder.tokenizer.encode(text, add_special_tokens=True, truncation=False))
        except Exception:
            return estimate_tokens(text)

    if progress_cb:
        progress_cb(0.10, f"Extracting text from {filename}...")

    # Stream page-by-page so even 500-2500 page PDFs stay low-memory
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    page_count = len(doc)
    if page_count == 0:
        doc.close()
        raise ValueError("PDF has 0 pages.")

    index = faiss.IndexFlatIP(dim)
    all_chunks: list[dict[str, Any]] = []
    batch_chunks: list[dict[str, Any]] = []

    def flush_batch() -> None:
        if not batch_chunks:
            return
        texts = [c["text"] for c in batch_chunks]
        vecs = embedder.encode(
            texts,
            batch_size=BATCH_SIZE,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        vecs = np.ascontiguousarray(vecs, dtype=np.float32)
        index.add(vecs)
        all_chunks.extend(batch_chunks)
        batch_chunks.clear()

    for page_idx in range(page_count):
        page_num = page_idx + 1
        raw_text = doc[page_idx].get_text("text") or ""
        cleaned = clean_text(raw_text)
        if cleaned:
            batch_chunks.extend(
                _chunk_page_text(cleaned, page_num, max_seq, CHUNK_OVERLAP_TOKENS, tok_fn)
            )
            if len(batch_chunks) >= BATCH_SIZE * 2:
                flush_batch()

        if progress_cb and (page_num == 1 or page_num % 5 == 0 or page_num == page_count):
            frac = 0.10 + 0.85 * (page_num / page_count)
            progress_cb(
                min(frac, 0.95),
                f"Processing page {page_num}/{page_count} ({len(all_chunks) + len(batch_chunks)} chunks)...",
            )

    doc.close()
    flush_batch()

    if not all_chunks:
        raise ValueError("No extractable text found in this PDF (it may be a scanned image PDF).")

    if progress_cb:
        progress_cb(0.97, "Saving vector index...")

    tmp_idx = bdir / "index.faiss.tmp"
    faiss.write_index(index, str(tmp_idx))
    os.replace(tmp_idx, idx_path)

    meta = {
        "book_hash": book_hash,
        "filename": filename,
        "page_count": page_count,
        "embedding_model": EMBED_MODEL_NAME,
        "dimension": dim,
        "chunks": all_chunks,
    }
    tmp_meta = bdir / "chunks.json.tmp"
    tmp_meta.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_meta, meta_path)

    if progress_cb:
        progress_cb(1.0, f"Ready! {page_count} pages → {len(all_chunks)} chunks indexed.")

    return {
        "book_hash": book_hash,
        "filename": filename,
        "page_count": page_count,
        "chunk_count": len(all_chunks),
        "cached": False,
    }


def retrieve_top_k(book_hash: str, query: str, top_k: int = TOP_K) -> list[dict[str, Any]]:
    """Retrieve top-K chunks strictly from the specified book's isolated FAISS index."""
    index, chunks = _load_book_index(book_hash)

    embedder = get_embedder()
    qvec = embedder.encode(
        [query],
        batch_size=1,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    qvec = np.ascontiguousarray(qvec, dtype=np.float32)

    k = min(top_k, index.ntotal)
    if k <= 0:
        return []
    scores, indices = index.search(qvec, k)
    results: list[dict[str, Any]] = []
    for score, idx in zip(scores[0], indices[0]):
        if 0 <= idx < len(chunks):
            results.append(
                {
                    "page": chunks[idx]["page"],
                    "text": chunks[idx]["text"],
                    "score": round(float(score), 4),
                }
            )
    return results


def chat_general(
    message: str,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Natural general conversation with JVH Human AI (no PDF required)."""
    messages: list[dict[str, str]] = [{"role": "system", "content": GENERAL_SYSTEM_PROMPT}]
    for m in (history or [])[-12:]:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            messages.append({"role": m["role"], "content": m["content"]})

    messages.append({"role": "user", "content": message + _language_hint(message)})

    client = ollama.Client(host=OLLAMA_HOST, timeout=90.0)
    resp = client.chat(
        model=MODEL_NAME,
        messages=messages,
        stream=False,
        think=False,
        options={
            "num_ctx": 4096,
            "num_predict": 384,
            "temperature": 0.4,
            "repeat_penalty": 1.15,
            "repeat_last_n": 64,
        },
    )
    answer = (resp.message.content or "").strip()
    truncated = getattr(resp, "done_reason", None) == "length"
    return {
        "answer": answer or "Sorry, I couldn't generate a response right now. Please try again.",
        "sources": [],
        "pages": [],
        "truncated": truncated,
    }


def ask_book(
    book_hash: str,
    question: str,
    history: list[dict[str, str]] | None = None,
    top_k: int = TOP_K,
    strict: bool = True,
) -> dict[str, Any]:
    """Retrieve top-K chunks from the current book and generate a grounded Qwen3 answer.

    strict=True: strict extractive Q&A (replies with fixed fallback if missing).
    strict=False: natural conversational discussion grounded in the retrieved excerpts.
    """
    hits = retrieve_top_k(book_hash, question, top_k=top_k)
    if not hits:
        return {
            "answer": "I could not find this information in the uploaded book.",
            "sources": [],
            "pages": [],
            "truncated": False,
        }

    context_blocks = [f"[Page {h['page']}]\n{h['text']}" for h in hits]
    context_text = "\n\n---\n\n".join(context_blocks)

    sys_prompt = SYSTEM_PROMPT if strict else BOOK_DISCUSS_SYSTEM_PROMPT
    messages: list[dict[str, str]] = [{"role": "system", "content": sys_prompt}]
    for m in (history or [])[-8:]:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            messages.append({"role": m["role"], "content": m["content"]})

    if strict:
        user_content = (
            f"Book excerpts:\n{context_text}\n\n"
            f"Question: {question}\n\n"
            "Answer ONLY from the excerpts above. Cite page numbers like [Page X]. "
            "If the answer is not in the excerpts, reply exactly: "
            "I could not find this information in the uploaded book."
            f"{_language_hint(question)}"
        )
    else:
        user_content = (
            f"Relevant book excerpts:\n{context_text}\n\n"
            f"User message: {question}\n\n"
            "Discuss and explain naturally using the excerpts above. "
            "Cite page numbers like [Page X] when referencing the book. "
            "If a detail isn't in these excerpts, say so honestly instead of inventing it."
            f"{_language_hint(question)}"
        )

    messages.append({"role": "user", "content": user_content})

    client = ollama.Client(host=OLLAMA_HOST, timeout=90.0)
    resp = client.chat(
        model=MODEL_NAME,
        messages=messages,
        stream=False,
        think=False,
        options={
            "num_ctx": 4096,
            "num_predict": 384,
            "temperature": 0.2 if strict else 0.35,
            "repeat_penalty": 1.15,
            "repeat_last_n": 64,
        },
    )
    answer = (resp.message.content or "").strip()
    truncated = getattr(resp, "done_reason", None) == "length"
    pages = sorted({h["page"] for h in hits})
    return {
        "answer": answer or "I could not find this information in the uploaded book.",
        "sources": hits,
        "pages": pages,
        "truncated": truncated,
    }
