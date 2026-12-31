"""Simple, memory-efficient local Book RAG pipeline for JVH Human AI."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

import faiss
import numpy as np
import pymupdf  # PyMuPDF

from book_intelligence import build_book_profile
from continuation import ContinuationState
if TYPE_CHECKING:
    from memory import SessionMemory
from retrieval import (
    BM25Index,
    clean_pdf_text,
    detect_chapter_label,
    detect_repeated_lines,
    entity_boost_scores,
    expand_with_neighbors,
    merge_tiny_chunks,
    rrf_fuse,
)

EMBED_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DATA_DIR = Path(__file__).resolve().parent / "data" / "books"
TOP_K = 5
BATCH_SIZE = 32
CHUNK_TARGET_TOKENS = 100  # Safe under MiniLM's 128-token max_seq_length
CHUNK_OVERLAP_TOKENS = 20

_EMBEDDER_CACHE: dict[str, Any] = {}
_BOOK_CACHE: dict[str, tuple[Any, list[dict[str, Any]], BM25Index]] = {}


def _jvh_debug(msg: str) -> None:
    """Lightweight opt-in runtime debug logger (JVH_DEBUG=1). Never logs private content."""
    if os.environ.get("JVH_DEBUG") == "1":
        print(f"[JVH] {msg}", file=sys.stderr, flush=True)


def _load_book_index(book_hash: str) -> tuple[Any, list[dict[str, Any]], BM25Index]:
    """Cache only the 1 active book's FAISS index, chunks & BM25 index in RAM."""
    if book_hash not in _BOOK_CACHE:
        _BOOK_CACHE.clear()
        bdir = DATA_DIR / book_hash
        index = faiss.read_index(str(bdir / "index.faiss"))
        meta = json.loads((bdir / "chunks.json").read_text(encoding="utf-8"))
        chunks = meta["chunks"]
        bm25 = BM25Index([c.get("text", "") for c in chunks])
        _BOOK_CACHE[book_hash] = (index, chunks, bm25)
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

    # Pre-scan repeated running headers/footers on a sample of pages (fast text pass)
    sample_pages = [doc[i].get_text("text") or "" for i in range(0, page_count, max(1, page_count // 120))]
    repeated_lines = detect_repeated_lines(sample_pages, min_pages_ratio=0.10, min_count=4)
    current_chapter: str | None = None

    for page_idx in range(page_count):
        page_num = page_idx + 1
        raw_text = doc[page_idx].get_text("text") or ""
        cleaned = clean_pdf_text(raw_text, repeated_lines=repeated_lines)
        if cleaned:
            ch_label = detect_chapter_label(cleaned)
            if ch_label:
                current_chapter = ch_label
            page_chunks = _chunk_page_text(cleaned, page_num, max_seq, CHUNK_OVERLAP_TOKENS, tok_fn)
            if current_chapter:
                for pc in page_chunks:
                    pc["chapter"] = current_chapter
            page_chunks = merge_tiny_chunks(page_chunks, min_words=12, max_words=160)
            batch_chunks.extend(page_chunks)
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


def retrieve_top_k(
    book_hash: str,
    query: str,
    top_k: int = TOP_K,
    bm25_weight: float = 0.7,
    expand_neighbors: bool = True,
) -> list[dict[str, Any]]:
    """Hybrid dense FAISS + BM25 RRF retrieval with entity boost and optional neighbor expansion."""
    index, chunks, bm25 = _load_book_index(book_hash)

    embedder = get_embedder()
    qvec = embedder.encode(
        [query],
        batch_size=1,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    qvec = np.ascontiguousarray(qvec, dtype=np.float32)

    cand_k = min(max(top_k * 3, 15), index.ntotal)
    if cand_k <= 0:
        return []
    scores, indices = index.search(qvec, cand_k)
    dense_ranked = [(int(idx), float(score)) for score, idx in zip(scores[0], indices[0]) if 0 <= idx < len(chunks)]
    dense_map = dict(dense_ranked)

    bm25_scores_map = bm25.score_all(query)
    bm25_ranked = sorted(bm25_scores_map.items(), key=lambda x: x[1], reverse=True)[:cand_k]
    bm25_rank_map = {doc_idx: rank for rank, (doc_idx, _sc) in enumerate(bm25_ranked, start=1)}
    dense_rank_map = {doc_idx: rank for rank, (doc_idx, _sc) in enumerate(dense_ranked, start=1)}
    fused = rrf_fuse(dense_ranked, bm25_ranked, k=60, dense_weight=1.0, bm25_weight=bm25_weight)

    # Ensure early pages (<=15) enter the candidate pool before entity_boost_scores truncation
    if re.search(r"\b(?:opening\s+(?:scene|gathering|chapter|pages?)|first\s+chapter|beginning\s+of\s+the\s+book|start\s+of\s+the\s+book)\b", query or "", re.I):
        fused_ids = {doc_idx for doc_idx, _ in fused}
        early_indices = [i for i, c in enumerate(chunks) if int(c.get("page", 9999)) <= 15 and i not in fused_ids][:20]
        if early_indices:
            early_vecs = np.array([index.reconstruct(i) for i in early_indices], dtype=np.float32)
            early_sims = (early_vecs @ qvec[0]).tolist()
            for i, sim in zip(early_indices, early_sims):
                dense_map[i] = float(sim)
                fused.append((i, 0.0))

    fused = entity_boost_scores(fused, chunks, query)
    final_ranked = fused[:top_k]

    hit_indices = [idx for idx, _ in final_ranked]
    results: list[dict[str, Any]] = []
    for idx, rrf_sc in final_ranked:
        has_dense = idx in dense_map
        bm25_sc = float(bm25_scores_map.get(idx, 0.0))
        has_bm25 = idx in bm25_rank_map and bm25_sc > 0.0
        channels: list[str] = []
        if has_dense:
            channels.append("dense")
        if has_bm25:
            channels.append("bm25")
        item: dict[str, Any] = {
            "page": chunks[idx]["page"],
            "text": chunks[idx]["text"],
            "doc_id": chunks[idx].get("doc_id") or book_hash,
            "score": round(float(rrf_sc), 4),         # backward-compat alias for rrf_score
            "rrf_score": round(float(rrf_sc), 4),     # rank fusion score ONLY (never compare to cosine!)
            "dense_score": round(float(dense_map[idx]), 4) if has_dense else None,
            "bm25_score": round(bm25_sc, 4),
            "has_dense": has_dense,
            "has_bm25": has_bm25,
            "dense_rank": dense_rank_map.get(idx),
            "bm25_rank": bm25_rank_map.get(idx),
            "retrieval_channels": channels,
        }
        if chunks[idx].get("chapter"):
            item["chapter"] = chunks[idx]["chapter"]
        results.append(item)

    if expand_neighbors:
        results = expand_with_neighbors(results, chunks, hit_indices, max_extra_words=80)
    return results


_PIPELINE_SINGLETON = None


def _get_pipeline():
    global _PIPELINE_SINGLETON
    if _PIPELINE_SINGLETON is None:
        from jvh.config import get_runtime_config
        from jvh.pipeline import ConversationalPipeline

        cfg = get_runtime_config()
        _PIPELINE_SINGLETON = ConversationalPipeline(
            config=cfg,
            retrieve_fn=retrieve_top_k,
            metadata_fn=answer_book_metadata,
        )
    return _PIPELINE_SINGLETON


def handle_request(request: Any) -> dict[str, Any]:
    """Execute a typed `ConversationRequest` through the single authoritative pipeline."""
    return _get_pipeline().handle(request).to_dict()


def get_book_profile(book_hash: str) -> dict[str, Any]:
    """Return lightweight document-scoped literary & stylometry profile for the active book."""
    _index, chunks, _bm25 = _load_book_index(book_hash)
    return build_book_profile(chunks)


def answer_book_metadata(book_hash: str, query: str) -> str:
    """Deterministically answer PDF page count, chunk count, filename & verified chapter headings.

    NEVER guesses page/chapter counts and NEVER hardcodes any book.
    """
    meta_path = DATA_DIR / book_hash / "chunks.json"
    if not meta_path.exists():
        return "I don't have stored metadata for the active PDF."
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    fname = meta.get("filename", "uploaded PDF")
    page_count = int(meta.get("page_count", 0))
    chunks = meta.get("chunks") or []
    chunk_count = len(chunks)
    low = (query or "").lower()

    if "chapter" in low or "chepter" in low:
        seen: list[str] = []
        seen_set: set[str] = set()
        for c in chunks:
            lbl = c.get("chapter") or detect_chapter_label(c.get("text", ""))
            if lbl and lbl not in seen_set and re.match(r"^(?:chapter|book|part)\b", lbl, re.I):
                seen_set.add(lbl)
                seen.append(lbl)
        if seen:
            sample = ", ".join(seen[:5])
            return (
                f"In **{fname}** ({page_count} indexed PDF pages, {chunk_count} chunks), "
                f"I detected **{len(seen)}** chapter/part/book headings in the extracted text "
                f"(starting with: {sample}). Note: this count comes from heading detection, not a verified printed TOC."
            )
        return (
            f"**{fname}** has **{page_count} indexed PDF pages** ({chunk_count} chunks), "
            "but I couldn't reliably detect chapter headings from its extracted text."
        )

    if "chunk" in low:
        return f"**{fname}** is indexed into **{chunk_count} text chunks** across **{page_count} PDF pages**."

    return (
        f"**{fname}** has **{page_count} indexed PDF pages** ({chunk_count} chunks). "
        "Note: PDF page numbers may differ slightly from printed book page numbers."
    )


def chat_general(
    message: str,
    history: list[dict[str, str]] | None = None,
    state: ContinuationState | None = None,
    memory: SessionMemory | None = None,
    writing_coach: bool = False,
    *,
    user_id: str | None = None,
    profile_id: str | None = None,
    conversation_id: str | None = None,
    memory_consent: bool = False,
) -> dict[str, Any]:
    """Compatibility wrapper for general conversation via the unified JVH pipeline."""
    from jvh.contracts import ConversationRequest
    from jvh.memory import generate_ephemeral_identity

    _ = (state, memory)  # Legacy params ignored; unified SQLite MemoryStore is authoritative.
    e_uid, e_pid, e_cid = generate_ephemeral_identity(prefix="rag")
    req = ConversationRequest(
        message=message,
        user_id=user_id if user_id is not None else e_uid,
        profile_id=profile_id if profile_id is not None else e_pid,
        conversation_id=conversation_id if conversation_id is not None else e_cid,
        history=list(history) if history is not None else [],
        book_hash=None,
        memory_consent=memory_consent,
        interaction_mode="writing_coach" if writing_coach else "chat",
        writing_coach=writing_coach,
    )
    return handle_request(req)


def ask_book(
    book_hash: str,
    question: str,
    history: list[dict[str, str]] | None = None,
    top_k: int = TOP_K,
    strict: bool = True,
    book_name: str | None = None,
    state: ContinuationState | None = None,
    memory: SessionMemory | None = None,
    writing_coach: bool = False,
    *,
    user_id: str | None = None,
    profile_id: str | None = None,
    conversation_id: str | None = None,
    memory_consent: bool = False,
) -> dict[str, Any]:
    """Compatibility wrapper for book-aware conversation via the unified JVH pipeline."""
    from jvh.contracts import ConversationRequest
    from jvh.memory import generate_ephemeral_identity

    _ = (state, memory)  # Legacy params ignored; unified SQLite MemoryStore is authoritative.
    e_uid, e_pid, e_cid = generate_ephemeral_identity(prefix="rag")
    req = ConversationRequest(
        message=question,
        user_id=user_id if user_id is not None else e_uid,
        profile_id=profile_id if profile_id is not None else e_pid,
        conversation_id=conversation_id if conversation_id is not None else e_cid,
        history=list(history) if history is not None else [],
        book_hash=book_hash,
        book_name=book_name,
        strict_book=strict,
        top_k=top_k,
        memory_consent=memory_consent,
        interaction_mode="writing_coach" if writing_coach else "pdf",
        writing_coach=writing_coach,
    )
    return handle_request(req)
