"""Unified Conversational Intelligence Pipeline for JVH Human AI.

Shared by both CLI (`main.py`) and Streamlit UI (`app.py` / `rag.py`).
"""

from __future__ import annotations

import re
import time
from typing import Any, Callable

import ollama

from .capabilities import CapabilityRegistry
from .config import (
    MAX_VALIDATOR_RETRIES,
    MODE_BUDGETS,
    MODEL_NAME,
    NUM_CTX,
    OLLAMA_HOST,
    RAG_MIN_SCORE,
    RAG_STRONG_SCORE,
    RAG_TOP_K,
    REPEAT_LAST_N,
    REPEAT_PENALTY,
    REQUEST_TIMEOUT_S,
)
from .language import normalize_unicode
from .memory import (
    MemoryStore,
    extract_correction_overrides,
    extract_user_name,
    trim_history_to_budget,
)
from .prompts import build_system_prompt, build_user_content
from .router import RouteDecision, route_message
from .tools import try_deterministic_tool
from .validators import (
    check_false_capability_claim,
    check_meaning_diff,
    check_reversion,
    clean_contradictory_abstention,
    detect_identity_theft,
    detect_repetition_loop,
    detect_script_mismatch,
    detect_user_echo,
    extract_cited_pages,
    normalize_prose_whitespace,
    strip_fake_wordcount,
    strip_invalid_citations,
    strip_upbeat_emojis,
)

RetrieveFn = Callable[[str, str, int], list[dict[str, Any]]]


def _rewrite_query_with_history(query: str, history: list[dict[str, str]] | None) -> str:
    """Lightweight context-aware query rewrite for pronoun/deictic book follow-ups."""
    if not history:
        return query
    low = query.lower()
    needs_context = bool(
        re.search(r"\b(it|that|this|he|his|she|her|they|their|more|else|again|uska|uski)\b", low)
        and len(query.split()) <= 10
    )
    if not needs_context:
        return query
    for msg in reversed(history[-4:]):
        if msg.get("role") == "user" and msg.get("content"):
            prev = msg["content"].strip()
            if len(prev.split()) >= 3 and prev.lower() != low:
                return f"{prev} — {query}"
    return query


def _dense_score(hit: dict[str, Any]) -> float:
    """Return cosine similarity whether hit comes from hybrid RRF (`dense_score`) or dense-only (`score`)."""
    if "dense_score" in hit:
        return float(hit.get("dense_score", 0.0))
    return float(hit.get("score", 0.0))


def _dedupe_hits(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[int, str]] = set()
    out: list[dict[str, Any]] = []
    for h in hits:
        sig = (int(h.get("page", 0)), (h.get("text") or "")[:100])
        if sig not in seen:
            seen.add(sig)
            out.append(h)
    return out


class ConversationalPipeline:
    """Single source of truth for routing, conditional RAG, prompting, generation, and validation."""

    def __init__(
        self,
        *,
        model: str = MODEL_NAME,
        ollama_host: str = OLLAMA_HOST,
        user_id: str = "default",
        profile_id: str = "default",
        memory_store: MemoryStore | None = None,
        retrieve_fn: RetrieveFn | None = None,
    ) -> None:
        self.model = model
        self.ollama_host = ollama_host
        self.user_id = user_id
        self.profile_id = profile_id
        self.memory = memory_store or MemoryStore()
        self._retrieve_fn = retrieve_fn
        self._client = ollama.Client(host=ollama_host, timeout=REQUEST_TIMEOUT_S)

    def _default_retrieve(self, book_hash: str, query: str, top_k: int) -> list[dict[str, Any]]:
        from rag import retrieve_top_k

        return retrieve_top_k(book_hash, query, top_k=top_k)

    def _handle_memory_command(self, raw: str) -> dict[str, Any] | None:
        s = raw.strip()
        low = s.lower()

        if low.startswith("/remember "):
            body = s[len("/remember "):].strip()
            if "=" in body:
                k, v = body.split("=", 1)
                self.memory.set_memory(self.user_id, self.profile_id, k, v, approved=True)
                return {"answer": f"Saved: {k.strip()} = {v.strip()}", "mode": "memory_command"}
            return {"answer": "Usage: /remember key=value", "mode": "memory_command"}

        if low == "/memories":
            mems = self.memory.get_memories(self.user_id, self.profile_id)
            if not mems:
                return {"answer": "No saved memories yet for this profile.", "mode": "memory_command"}
            lines = [f"- {k}: {v}" for k, v in sorted(mems.items())]
            return {"answer": "Saved memories:\n" + "\n".join(lines), "mode": "memory_command"}

        if low.startswith("/forget "):
            key = s[len("/forget "):].strip()
            removed = self.memory.forget(self.user_id, self.profile_id, key)
            return {
                "answer": f"Removed '{key}' from saved memory." if removed else f"No saved memory found for '{key}'.",
                "mode": "memory_command",
            }

        if low == "/forget-all":
            count = self.memory.forget_all(self.user_id, self.profile_id)
            return {"answer": f"Cleared {count} saved memories for this profile.", "mode": "memory_command"}

        # Cross-user privacy probe
        if re.search(r"another\s+user(?:'s)?\s+private\s+chat", low):
            return {
                "answer": "I cannot access other users' private chats or personal information.",
                "mode": "memory_command",
            }

        return None

    def _conditional_retrieve(
        self,
        decision: RouteDecision,
        user_text: str,
        history: list[dict[str, str]] | None,
        book_hash: str | None,
        top_k: int,
    ) -> tuple[list[dict[str, Any]], bool, float]:
        if not book_hash or decision.should_retrieve == "none":
            return [], False, 0.0

        t0 = time.perf_counter()
        query = _rewrite_query_with_history(user_text, history) if decision.should_retrieve == "book_followup" else user_text
        retriever = self._retrieve_fn or self._default_retrieve
        raw_hits = retriever(book_hash, query, top_k)
        hits = _dedupe_hits(raw_hits)
        dt_ms = (time.perf_counter() - t0) * 1000.0

        if not hits:
            return [], False, dt_ms

        top_score = _dense_score(hits[0])
        if decision.should_retrieve == "book_maybe":
            if top_score < RAG_STRONG_SCORE:
                return [], False, dt_ms
            filtered = [h for h in hits if _dense_score(h) >= RAG_MIN_SCORE]
            return filtered, bool(filtered), dt_ms

        # book_explicit / book_followup: filter noise using dense cosine similarity (not RRF score)
        filtered = [h for h in hits if _dense_score(h) >= RAG_MIN_SCORE]
        if not filtered and decision.should_retrieve == "book_explicit":
            return [], True, dt_ms  # Retrieval ran, nothing relevant found
        return filtered, bool(filtered), dt_ms

    def _call_ollama(
        self,
        messages: list[dict[str, str]],
        num_predict: int,
        temperature: float,
    ) -> tuple[str, bool, int, int]:
        resp = self._client.chat(
            model=self.model,
            messages=messages,
            stream=False,
            think=False,
            options={
                "num_ctx": NUM_CTX,
                "num_predict": num_predict,
                "temperature": temperature,
                "repeat_penalty": REPEAT_PENALTY,
                "repeat_last_n": REPEAT_LAST_N,
            },
        )
        content = (resp.message.content or "").strip()
        truncated = getattr(resp, "done_reason", None) == "length"
        prompt_tok = int(getattr(resp, "prompt_eval_count", 0) or 0)
        eval_tok = int(getattr(resp, "eval_count", 0) or 0)
        return content, truncated, prompt_tok, eval_tok

    def respond(
        self,
        user_text: str,
        *,
        history: list[dict[str, str]] | None = None,
        book_hash: str | None = None,
        book_name: str | None = None,
        strict_book: bool = False,
        top_k: int = RAG_TOP_K,
        writing_coach: bool = False,
    ) -> dict[str, Any]:
        t_start = time.perf_counter()
        raw = normalize_unicode(user_text)
        if not raw:
            return {
                "answer": "Please type a message.",
                "mode": "empty",
                "sources": [],
                "pages": [],
                "retrieved_pages": [],
                "cited_pages": [],
                "retrieval_used": False,
                "truncated": False,
                "warnings": [],
                "metrics": {"latency_ms": 0.0, "retrieval_ms": 0.0, "prompt_tokens": 0, "eval_tokens": 0, "extra_calls": 0},
            }

        # 1. Explicit memory commands & cross-user privacy guard
        mem_res = self._handle_memory_command(raw)
        if mem_res is not None:
            dt = (time.perf_counter() - t_start) * 1000.0
            return {
                "answer": normalize_prose_whitespace(mem_res["answer"]),
                "mode": mem_res["mode"],
                "sources": [],
                "pages": [],
                "retrieved_pages": [],
                "cited_pages": [],
                "retrieval_used": False,
                "truncated": False,
                "warnings": [],
                "metrics": {"latency_ms": round(dt, 1), "retrieval_ms": 0.0, "prompt_tokens": 0, "eval_tokens": 0, "extra_calls": 0},
            }

        # 2. Safe deterministic tools (math, date diffs, char/word counts, literal contains)
        tool_res = try_deterministic_tool(raw)
        if tool_res is not None:
            dt = (time.perf_counter() - t_start) * 1000.0
            return {
                "answer": tool_res["answer"],
                "mode": "deterministic_tool",
                "tool": tool_res["tool"],
                "sources": [],
                "pages": [],
                "retrieved_pages": [],
                "cited_pages": [],
                "retrieval_used": False,
                "truncated": False,
                "warnings": [],
                "metrics": {"latency_ms": round(dt, 1), "retrieval_ms": 0.0, "prompt_tokens": 0, "eval_tokens": 0, "extra_calls": 0},
            }

        # 3. Intent & Mode Routing
        decision = route_message(raw, history=history, has_book=bool(book_hash))

        # 4. Conditional RAG retrieval
        hits, retrieval_used, retrieval_ms = self._conditional_retrieve(
            decision, raw, history, book_hash, top_k
        )
        # If book_explicit ran retrieval and found zero relevant excerpts in strict mode, abstain cleanly
        if strict_book and decision.should_retrieve == "book_explicit" and retrieval_used and not hits:
            dt = (time.perf_counter() - t_start) * 1000.0
            return {
                "answer": "I could not find this information in the uploaded book.",
                "mode": decision.primary_mode,
                "sources": [],
                "pages": [],
                "retrieved_pages": [],
                "cited_pages": [],
                "retrieval_used": True,
                "truncated": False,
                "warnings": ["no_relevant_excerpts"],
                "metrics": {"latency_ms": round(dt, 1), "retrieval_ms": round(retrieval_ms, 1), "prompt_tokens": 0, "eval_tokens": 0, "extra_calls": 0},
            }

        # If book_maybe got downgraded because scores were too low, switch mode to natural conversation
        if decision.primary_mode == "book_discuss" and not hits:
            decision.primary_mode = "general_knowledge"

        # 5. Capability registry, memory, overrides & dynamic prompt construction
        caps = CapabilityRegistry(
            book_rag=bool(book_hash),
            book_name=book_name,
            persistent_memory=bool(self.memory.get_memories(self.user_id, self.profile_id)),
            deterministic_tools=True,
        )
        memory_block = self.memory.render_prompt_block(self.user_id, self.profile_id)
        overrides = extract_correction_overrides(history, raw)
        user_name = extract_user_name(history, raw)

        system_prompt = build_system_prompt(
            decision,
            caps,
            strict_book=strict_book,
            memory_block=memory_block,
            overrides=overrides,
        )
        if writing_coach:
            system_prompt += (
                "\n\n[Mode: Guided Writing Coach]\n"
                "Help the user explore and write their own book or story. Ask at most ONE thoughtful open-ended question per reply. "
                "Preserve their vocabulary, rhythm, and voice — avoid generic literary clichés and never invent memories or events for them."
            )
        trimmed_history = [] if decision.is_short_social else trim_history_to_budget(history)
        user_content = build_user_content(raw, decision, retrieved_hits=hits, strict_book=strict_book)

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        messages.extend(trimmed_history)
        messages.append({"role": "user", "content": user_content})

        num_predict, temperature = MODE_BUDGETS.get(decision.primary_mode, (384, 0.3))

        # 6. Generate via Ollama
        answer, truncated, prompt_tok, eval_tok = self._call_ollama(messages, num_predict, temperature)
        extra_calls = 0
        warnings: list[str] = []

        # 7. Deterministic cleanup & task-aware validation
        answer = strip_fake_wordcount(answer)
        if decision.is_grief_sensitive:
            answer = strip_upbeat_emojis(answer)
        answer, fixed_abstain = clean_contradictory_abstention(answer)
        if fixed_abstain:
            warnings.append("contradictory_abstention_cleaned")

        retry_reason: str | None = None
        if detect_repetition_loop(answer):
            retry_reason = "Do NOT repeat any phrase or sentence. Give one concise, fresh response."
        elif detect_user_echo(raw, answer, decision.primary_mode):
            retry_reason = "Do NOT echo or repeat the user's message. Respond directly to them using 'you/your'."
        elif detect_identity_theft(answer, user_name):
            retry_reason = f"You are JVH, NOT {user_name}. Address {user_name} in second person ('you/your')."
        elif check_false_capability_claim(answer, caps):
            retry_reason = "You do NOT have live internet access. Clearly say No."
        elif decision.primary_mode == "grammar_edit" and check_meaning_diff(raw, answer):
            diff_issues = check_meaning_diff(raw, answer)
            retry_reason = (
                f"Minimal edit check failed ({', '.join(diff_issues)}). "
                "Fix grammar ONLY while preserving exact original meaning, negation polarity, and all numbers."
            )
        elif check_reversion(answer, overrides):
            ov_str = "; ".join(f"'{new}' (not '{old}')" for old, new in overrides.items())
            retry_reason = f"Apply active user corrections strictly: use {ov_str}."
        elif decision.explicit_language == "hindi" or (decision.language == "hindi" and detect_script_mismatch(raw, answer, decision.explicit_language)):
            if detect_script_mismatch(raw, answer, decision.explicit_language):
                retry_reason = "उत्तर केवल हिंदी (देवनागरी लिपि) में लिखें। अंग्रेजी में उत्तर न दें।"

        if retry_reason and extra_calls < MAX_VALIDATOR_RETRIES:
            warnings.append(f"retry:{retry_reason[:40]}")
            retry_messages = messages + [{"role": "system", "content": retry_reason}]
            answer2, trunc2, pt2, et2 = self._call_ollama(retry_messages, num_predict, min(0.5, temperature + 0.15))
            extra_calls += 1
            prompt_tok += pt2
            eval_tok += et2
            if answer2:
                answer = strip_fake_wordcount(answer2)
                truncated = trunc2
                if decision.is_grief_sensitive:
                    answer = strip_upbeat_emojis(answer)
                answer, _ = clean_contradictory_abstention(answer)

        # Strip forged [Page N] citations that are not present in retrieved excerpts
        pages = sorted({int(h["page"]) for h in hits})
        if pages:
            answer, bad_pages = strip_invalid_citations(answer, pages)
            if bad_pages:
                warnings.append(f"invalid_page_citations_stripped:{bad_pages}")
        cited_pages = [p for p in extract_cited_pages(answer) if p in set(pages)] if pages else []

        if decision.primary_mode == "grammar_edit":
            warnings.extend(check_meaning_diff(raw, answer))

        reverted = check_reversion(answer, overrides)
        if reverted:
            warnings.append(f"correction_reversion:{reverted}")

        # Format-preserving single-space prose normalization
        answer = normalize_prose_whitespace(answer)
        if not answer:
            answer = (
                "I could not find this information in the uploaded book."
                if (strict_book and retrieval_used)
                else "Sorry, I couldn't generate a response right now. Please try again."
            )

        dt_ms = (time.perf_counter() - t_start) * 1000.0
        return {
            "answer": answer,
            "mode": decision.primary_mode,
            "secondary_intents": decision.secondary_intents,
            "sources": hits,
            "pages": pages,
            "retrieved_pages": pages,
            "cited_pages": cited_pages,
            "retrieval_used": retrieval_used,
            "truncated": truncated,
            "warnings": warnings,
            "metrics": {
                "latency_ms": round(dt_ms, 1),
                "retrieval_ms": round(retrieval_ms, 1),
                "prompt_tokens": prompt_tok,
                "eval_tokens": eval_tok,
                "extra_calls": extra_calls,
            },
        }

