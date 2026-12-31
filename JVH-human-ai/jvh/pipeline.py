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
    MAX_GROUNDING_RETRIES,
    MAX_VALIDATOR_RETRIES,
    RAG_BM25_MIN_SCORE,
    RAG_BM25_STRONG_SCORE,
    RAG_MIN_SCORE,
    RAG_STRONG_SCORE,
    RAG_TOP_K,
    ModelCapabilities,
    RuntimeConfig,
    RuntimeConfigError,
    build_chat_options,
    get_runtime_config,
    probe_ollama_runtime,
    validate_ollama_host,
    validate_runtime_config,
)
from .contracts import (
    ConversationRequest,
    ConversationResponse,
    EvidenceProvenance,
    RoutingSummary,
)
from .language import normalize_unicode
from .memory import (
    MemoryConsentError,
    MemoryIdentityError,
    MemoryProvenance,
    MemoryScope,
    MemoryStore,
    extract_correction_overrides,
    extract_user_name,
    format_memory_prompt_block,
    generate_ephemeral_identity,
    trim_history_to_budget,
)
from .prompts import build_system_prompt, build_user_content
from .router import RouteDecision, route_message
from .tools import try_deterministic_tool
from .validators import (
    check_false_capability_claim,
    check_meaning_diff,
    check_reversion,
    classify_claim_support,
    clean_contradictory_abstention,
    detect_evidence_conflicts,
    detect_identity_theft,
    detect_prompt_injection_in_hits,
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
MetadataFn = Callable[[str, str], str]

_DOC_META_RE = re.compile(
    r"\b(?:how\s+many|number\s+of|total|count\s+of|kitne|kitni)\s+(?:pdf\s+|book\s+|indexed\s+)?(?:pages?|chapters?|chepters?|chunks?)\b",
    re.I,
)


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


def _dense_score(hit: dict[str, Any]) -> float | None:
    """Return dense cosine similarity ONLY — never fall back to an RRF score!"""
    if "dense_score" in hit:
        val = hit.get("dense_score")
        return float(val) if val is not None else None
    # Explicit RRF/BM25-only hit without dense_score must NOT treat `score` as cosine similarity
    if "rrf_score" in hit or "bm25_score" in hit or hit.get("has_dense") is False:
        return None
    if "score" in hit and hit.get("score") is not None:
        return float(hit["score"])
    return None


def _bm25_score(hit: dict[str, Any]) -> float:
    """Return raw Okapi BM25 score (0.0 if absent)."""
    val = hit.get("bm25_score")
    return float(val) if val is not None else 0.0


def _candidate_is_relevant(hit: dict[str, Any], *, require_strong: bool = False) -> bool:
    """Per-candidate relevance check keeping dense cosine and sparse BM25 on separate scales.

    - Dense channel: compared ONLY against RAG_STRONG_SCORE / RAG_MIN_SCORE (cosine similarity).
    - Sparse channel: compared ONLY against RAG_BM25_STRONG_SCORE / RAG_BM25_MIN_SCORE (Okapi BM25).
    - RRF score: used for ranking ONLY, never for relevance gating.
    """
    d_sc = _dense_score(hit)
    b_sc = _bm25_score(hit)
    d_thresh = RAG_STRONG_SCORE if require_strong else RAG_MIN_SCORE
    b_thresh = RAG_BM25_STRONG_SCORE if require_strong else RAG_BM25_MIN_SCORE

    if d_sc is not None and d_sc >= d_thresh:
        return True
    if b_sc >= b_thresh:
        return True
    # Also allow a slightly lower sparse hit only if explicitly marked as a BM25 hit AND has lexical support
    if not require_strong and hit.get("has_bm25") and b_sc >= RAG_BM25_MIN_SCORE:
        return True
    return False


def _abstain_message(language: str, explicit_language: str | None) -> str:
    target = explicit_language or language
    if target == "hindi":
        return "मुझे अपलोड की गई किताब में यह जानकारी नहीं मिली।"
    if target == "hinglish":
        return "Mujhe uploaded book mein is sawal ki sufficient jaankari nahi mili."
    return "I could not find this information in the uploaded book."


def _dedupe_hits(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, int, str]] = set()
    out: list[dict[str, Any]] = []
    for h in hits:
        doc_key = str(h.get("doc_id") or "")
        sig = (doc_key, int(h.get("page", 0)), (h.get("text") or "")[:100])
        if sig not in seen:
            seen.add(sig)
            out.append(h)
    return out


class ConversationalPipeline:
    """Single source of truth for routing, conditional RAG, prompting, generation, and validation."""

    def __init__(
        self,
        *,
        model: str | None = None,
        ollama_host: str | None = None,
        config: RuntimeConfig | None = None,
        capabilities: ModelCapabilities | None = None,
        user_id: str | None = None,
        profile_id: str | None = None,
        memory_store: MemoryStore | None = None,
        retrieve_fn: RetrieveFn | None = None,
        metadata_fn: MetadataFn | None = None,
    ) -> None:
        base_cfg = config or get_runtime_config()
        resolved_model = model if model is not None else base_cfg.model_name
        resolved_host = ollama_host if ollama_host is not None else base_cfg.ollama_host
        host_err = validate_ollama_host(resolved_host)
        if host_err:
            raise RuntimeConfigError(host_err)
        self.config = RuntimeConfig(
            ollama_host=resolved_host,
            model_name=resolved_model,
            request_timeout_s=base_cfg.request_timeout_s,
            keep_alive=base_cfg.keep_alive,
            num_ctx=base_cfg.num_ctx,
            max_safe_num_ctx=base_cfg.max_safe_num_ctx,
            repeat_penalty=base_cfg.repeat_penalty,
            repeat_last_n=base_cfg.repeat_last_n,
            top_p=base_cfg.top_p,
            top_k=base_cfg.top_k,
            think_default=base_cfg.think_default,
            enable_selective_thinking=base_cfg.enable_selective_thinking,
            min_free_ram_mb=base_cfg.min_free_ram_mb,
            mode_budgets=dict(base_cfg.mode_budgets),
        )
        cfg_ok, cfg_errors, _ = validate_runtime_config(self.config)
        if not cfg_ok:
            raise RuntimeConfigError("; ".join(cfg_errors))
        self.model = resolved_model
        self.ollama_host = resolved_host
        eph_uid, eph_pid, _eph_cid = generate_ephemeral_identity(prefix="pipe")
        self.user_id = (user_id or "").strip() or eph_uid
        self.profile_id = (profile_id or "").strip() or eph_pid
        self.memory = memory_store or MemoryStore()
        self._retrieve_fn = retrieve_fn
        self._metadata_fn = metadata_fn
        self._capabilities: ModelCapabilities | None = capabilities
        self._client = ollama.Client(host=resolved_host, timeout=self.config.request_timeout_s)

    def diagnose_runtime(self, *, refresh: bool = False) -> dict[str, Any]:
        """Probe Ollama model metadata and validate the active RuntimeConfig."""
        if self._capabilities is None or refresh:
            self._capabilities = probe_ollama_runtime(self._client, self.model)
        caps = self._capabilities
        ok, errors, warnings = validate_runtime_config(self.config, caps)
        return {
            "ok": ok,
            "errors": errors,
            "warnings": warnings,
            "config": self.config.to_provenance_dict(),
            "capabilities": {
                "installed": caps.installed,
                "digest": caps.digest,
                "size_bytes": caps.size_bytes,
                "architecture": caps.architecture,
                "parameter_size": caps.parameter_size,
                "quantization": caps.quantization,
                "context_length": caps.context_length,
                "supports_thinking": caps.supports_thinking,
                "thinking_default": caps.thinking_default,
                "stop_tokens": list(caps.stop_tokens),
                "raw_capabilities": list(caps.raw_capabilities),
                "error": caps.error,
            },
        }

    def _default_retrieve(self, book_hash: str, query: str, top_k: int) -> list[dict[str, Any]]:
        from rag import retrieve_top_k

        return retrieve_top_k(book_hash, query, top_k=top_k)

    def _default_metadata(self, book_hash: str, query: str) -> str:
        from rag import answer_book_metadata

        return answer_book_metadata(book_hash, query)

    def _handle_memory_command(
        self,
        raw: str,
        *,
        user_id: str | None = None,
        profile_id: str | None = None,
        project_id: str = "",
        doc_id: str = "",
        conversation_id: str = "",
        request_memory_consent: bool = False,
    ) -> dict[str, Any] | None:
        uid = user_id or self.user_id
        pid = profile_id or self.profile_id
        s = raw.strip()
        low = s.lower()

        if low.startswith("/remember "):
            body = s[len("/remember "):].strip()
            if "=" in body:
                k, v = body.split("=", 1)
                scope = MemoryScope(
                    user_id=uid,
                    profile_id=pid,
                    project_id=project_id,
                    doc_id=doc_id,
                    conversation_id=conversation_id,
                )
                allowed, _cver = self.memory.authorize_channel(
                    scope, "allow_facts", request_permission=request_memory_consent
                )
                if not allowed:
                    return {
                        "answer": (
                            "Persistent memory is disabled for this session/profile "
                            "(no data was saved). Enable consent first with /consent on."
                        ),
                        "mode": "memory_command",
                    }
                try:
                    self.memory.set_memory(
                        uid,
                        pid,
                        k,
                        v,
                        approved=True,
                        source="user_command_remember",
                        project_id=project_id,
                        doc_id=doc_id,
                        conversation_id=conversation_id,
                        require_consent=True,
                        request_permission=request_memory_consent,
                    )
                except (MemoryConsentError, MemoryIdentityError):
                    return {
                        "answer": (
                            "Persistent memory is disabled for this session/profile "
                            "(no data was saved). Enable consent first with /consent on."
                        ),
                        "mode": "memory_command",
                    }
                return {"answer": f"Saved: {k.strip()} = {v.strip()}", "mode": "memory_command"}
            return {"answer": "Usage: /remember key=value", "mode": "memory_command"}

        if low == "/memories":
            scope = MemoryScope(
                user_id=uid,
                profile_id=pid,
                project_id=project_id,
                doc_id=doc_id,
                conversation_id=conversation_id,
            )
            allowed, _cver = self.memory.authorize_channel(
                scope, "allow_facts", request_permission=request_memory_consent
            )
            if not allowed:
                return {
                    "answer": (
                        "Persistent memory is disabled for this session/profile. "
                        "Enable consent first with /consent on."
                    ),
                    "mode": "memory_command",
                }
            try:
                mems = self.memory.get_memories(
                    uid,
                    pid,
                    project_id=project_id,
                    doc_id=doc_id,
                    require_consent=True,
                    request_permission=request_memory_consent,
                )
            except (MemoryConsentError, MemoryIdentityError):
                return {
                    "answer": (
                        "Persistent memory is disabled for this session/profile. "
                        "Enable consent first with /consent on."
                    ),
                    "mode": "memory_command",
                }
            if not mems:
                return {"answer": "No saved memories yet for this profile.", "mode": "memory_command"}
            lines = [f"- {k}: {v}" for k, v in sorted(mems.items())]
            return {"answer": "Saved memories:\n" + "\n".join(lines), "mode": "memory_command"}

        if low.startswith("/forget "):
            key = s[len("/forget "):].strip()
            removed = self.memory.forget(uid, pid, key, project_id=project_id, doc_id=doc_id)
            return {
                "answer": f"Removed '{key}' from saved memory." if removed else f"No saved memory found for '{key}'.",
                "mode": "memory_command",
            }

        if low == "/forget-all":
            count = self.memory.forget_all(uid, pid)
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
    ) -> tuple[list[dict[str, Any]], bool, float, bool, list[str]]:
        """Retrieve & filter candidates per-hit with strict doc_id scope and separate channel thresholds.

        Returns `(filtered_hits, retrieval_used, retrieval_ms, retrieval_attempted, warnings)`.
        """
        if not book_hash or decision.should_retrieve == "none":
            return [], False, 0.0, False, []

        t0 = time.perf_counter()
        warnings: list[str] = []
        query = (
            _rewrite_query_with_history(user_text, history)
            if decision.should_retrieve == "book_followup"
            else user_text
        )
        retriever = self._retrieve_fn or self._default_retrieve
        raw_hits = retriever(book_hash, query, top_k)
        dt_ms = (time.perf_counter() - t0) * 1000.0

        # Enforce document identity scope: drop any hit tagged with a different doc_id
        scoped_hits: list[dict[str, Any]] = []
        blocked_docs = 0
        for h in raw_hits or []:
            hid = h.get("doc_id")
            if hid is not None and hid != book_hash:
                blocked_docs += 1
                continue
            scoped_hits.append(h)
        if blocked_docs:
            warnings.append(f"cross_document_hit_blocked:{blocked_docs}")

        hits = _dedupe_hits(scoped_hits)
        if not hits:
            return [], False, dt_ms, True, warnings

        # Per-candidate relevance filtering (NEVER reject whole batch because hits[0] is weak!)
        if decision.should_retrieve == "book_maybe":
            has_strong = any(_candidate_is_relevant(h, require_strong=True) for h in hits)
            if not has_strong:
                return [], False, dt_ms, True, warnings
            filtered = [h for h in hits if _candidate_is_relevant(h, require_strong=False)]
            return filtered, bool(filtered), dt_ms, True, warnings

        # book_explicit / book_followup: accept dense-relevant OR calibrated sparse-only hits
        filtered = [h for h in hits if _candidate_is_relevant(h, require_strong=False)]
        return filtered, bool(filtered), dt_ms, True, warnings

    def _validate_candidate_answer(
        self,
        answer: str,
        *,
        raw: str,
        decision: RouteDecision,
        caps: CapabilityRegistry,
        user_name: str | None,
        overrides: dict[str, str],
        hits: list[dict[str, Any]],
        pages: list[int],
        book_hash: str | None,
        strict_book: bool,
        retrieval_attempted: bool,
    ) -> tuple[str, list[str], dict[str, Any], str | None, bool]:
        """Run the FULL validation suite on an initial or regenerated candidate answer.

        Returns `(cleaned_answer, warnings, claim_report, retry_reason, is_hard_failure)`.
        """
        local_warnings: list[str] = []
        cleaned = strip_fake_wordcount(answer)
        if decision.is_grief_sensitive:
            cleaned = strip_upbeat_emojis(cleaned)
        cleaned, fixed_abstain = clean_contradictory_abstention(cleaned)
        if fixed_abstain:
            local_warnings.append("contradictory_abstention_cleaned")

        # ALWAYS strip forged [Page N] citations — even when `pages` is empty!
        check_citations = bool(pages) or strict_book or retrieval_attempted or bool(book_hash)
        bad_pages: list[int] = []
        if check_citations:
            cleaned, bad_pages = strip_invalid_citations(cleaned, pages)
            if bad_pages:
                local_warnings.append(f"invalid_page_citations_stripped:{bad_pages}")

        # Claim-to-source and direct-quote verification when book context is active
        claim_report: dict[str, Any] = {
            "abstained": False,
            "retrieved_pages": list(pages),
            "cited_pages": [p for p in extract_cited_pages(cleaned) if p in set(pages)] if pages else [],
            "invalid_cited_pages": list(bad_pages),
            "doc_mismatch_pages": [],
            "claims": [],
            "unsupported_quotes": [],
            "has_unsupported_claim": False,
            "has_contradiction": False,
            "summary": {
                "SUPPORTED": 0,
                "PARTIALLY_SUPPORTED": 0,
                "UNSUPPORTED": 0,
                "CONTRADICTED": 0,
                "UNVERIFIABLE": 0,
            },
        }
        if hits or (strict_book and retrieval_attempted):
            claim_report = classify_claim_support(
                cleaned,
                hits,
                book_hash=book_hash,
                strict_book=strict_book,
            )
            if bad_pages:
                claim_report["invalid_cited_pages"] = sorted(
                    set(claim_report.get("invalid_cited_pages", [])) | set(bad_pages)
                )
            if claim_report["unsupported_quotes"]:
                local_warnings.append(f"unsupported_direct_quote:{len(claim_report['unsupported_quotes'])}")
            if claim_report["has_unsupported_claim"]:
                local_warnings.append(f"unsupported_claims:{claim_report['summary']['UNSUPPORTED']}")
            if claim_report["has_contradiction"]:
                local_warnings.append(f"contradicted_claims:{claim_report['summary']['CONTRADICTED']}")

        retry_reason: str | None = None
        is_hard_failure = False

        if detect_repetition_loop(cleaned):
            retry_reason = "Do NOT repeat any phrase or sentence. Give one concise, fresh response."
            is_hard_failure = True
        elif detect_user_echo(raw, cleaned, decision.primary_mode):
            retry_reason = "Do NOT echo or repeat the user's message. Respond directly to them using 'you/your'."
            is_hard_failure = True
        elif detect_identity_theft(cleaned, user_name):
            retry_reason = f"You are JVH, NOT {user_name}. Address {user_name} in second person ('you/your')."
            is_hard_failure = True
        elif check_false_capability_claim(cleaned, caps):
            retry_reason = "You do NOT have live internet access. Clearly say No."
            is_hard_failure = True
        elif decision.primary_mode == "grammar_edit" and check_meaning_diff(raw, cleaned):
            diff_issues = check_meaning_diff(raw, cleaned)
            retry_reason = (
                f"Minimal edit check failed ({', '.join(diff_issues)}). "
                "Fix grammar ONLY while preserving exact original meaning, negation polarity, and all numbers."
            )
        elif check_reversion(cleaned, overrides):
            ov_str = "; ".join(f"'{new}' (not '{old}')" for old, new in overrides.items())
            retry_reason = f"Apply active user corrections strictly: use {ov_str}."
        elif decision.explicit_language == "hindi" or (
            decision.language == "hindi" and detect_script_mismatch(raw, cleaned, decision.explicit_language)
        ):
            if detect_script_mismatch(raw, cleaned, decision.explicit_language):
                retry_reason = "उत्तर केवल हिंदी (देवनागरी लिपि) में लिखें। अंग्रेजी में उत्तर न दें।"
        elif strict_book and bad_pages:
            valid_str = ", ".join(f"[Page {p}]" for p in pages) if pages else "NONE"
            retry_reason = (
                f"Invalid citation(s) removed ({bad_pages}). "
                f"Cite ONLY valid pages ({valid_str}). If the answer is not in the excerpts, abstain honestly."
            )
            is_hard_failure = True
        elif strict_book and claim_report["unsupported_quotes"]:
            retry_reason = (
                "A direct quotation did not match the retrieved excerpts. "
                "Remove fabricated quotes and only quote exact text present in the excerpts, or paraphrase accurately."
            )
            is_hard_failure = True
        elif strict_book and (claim_report["has_unsupported_claim"] or claim_report["has_contradiction"]):
            retry_reason = (
                "One or more factual claims are unsupported or contradicted by the cited excerpts. "
                "Answer ONLY using facts directly supported by the retrieved excerpts, or say you could not find it in the uploaded book."
            )
            is_hard_failure = True

        return cleaned, local_warnings, claim_report, retry_reason, is_hard_failure

    def _resolve_think(
        self,
        requested_think: bool | None,
        *,
        mode: str = "",
    ) -> tuple[bool, list[str]]:
        """Validate requested thinking mode against known model capabilities."""
        warnings: list[str] = []
        if requested_think is not None:
            think = requested_think
        elif (
            self.config.enable_selective_thinking
            and mode in ("technical", "book_question")
            and self._capabilities is not None
            and self._capabilities.supports_thinking
        ):
            think = True
        else:
            think = self.config.think_default

        if think and self._capabilities is not None and not self._capabilities.supports_thinking:
            raise RuntimeConfigError(
                f"Conflicting config: think=True requested, but model '{self.model}' does not support thinking."
            )
        return think, warnings

    def _call_ollama(
        self,
        messages: list[dict[str, str]],
        mode: str,
        *,
        num_predict_override: int | None = None,
        temperature_override: float | None = None,
        think: bool = False,
    ) -> tuple[str, bool, int, int, str, float, str | None]:
        options = build_chat_options(
            mode,
            self.config,
            num_predict_override=num_predict_override,
            temperature_override=temperature_override,
        )
        chat_kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": self.config.keep_alive,
            "options": options,
        }
        # Only pass `think` if explicitly enabled OR model is known to support thinking (or caps unknown)
        if think or self._capabilities is None or self._capabilities.supports_thinking:
            chat_kwargs["think"] = think

        try:
            resp = self._client.chat(**chat_kwargs)
        except Exception as exc:
            err_text = str(exc)
            low_err = err_text.lower()
            if "not found" in low_err or "404" in low_err:
                return "", False, 0, 0, "error", 0.0, f"model_not_found:{self.model}"
            if "timeout" in low_err or "timed out" in low_err:
                return "", False, 0, 0, "error", 0.0, f"ollama_timeout:{self.config.request_timeout_s}s"
            if "think" in low_err and "support" in low_err:
                return "", False, 0, 0, "error", 0.0, f"unsupported_think_mode:{self.model}"
            return "", False, 0, 0, "error", 0.0, f"ollama_unavailable:{err_text[:120]}"

        content = (resp.message.content or "").strip()
        done_reason = str(getattr(resp, "done_reason", "") or "")
        truncated = done_reason == "length"
        prompt_tok = int(getattr(resp, "prompt_eval_count", 0) or 0)
        eval_tok = int(getattr(resp, "eval_count", 0) or 0)
        eval_dur_ns = int(getattr(resp, "eval_duration", 0) or 0)
        tok_s = round(eval_tok / (eval_dur_ns / 1e9), 2) if eval_dur_ns > 0 else 0.0
        return content, truncated, prompt_tok, eval_tok, done_reason, tok_s, None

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
        think: bool | None = None,
        user_id: str | None = None,
        profile_id: str | None = None,
        conversation_id: str | None = None,
        memory_consent: bool = False,
        interaction_mode: str = "auto",
    ) -> dict[str, Any]:
        """Backward-compatible wrapper around the authoritative `handle()` method."""
        _eph_uid, _eph_pid, eph_cid = generate_ephemeral_identity(prefix="resp")
        req = ConversationRequest(
            message=user_text,
            user_id=user_id or self.user_id,
            profile_id=profile_id or self.profile_id,
            conversation_id=conversation_id if conversation_id is not None else eph_cid,
            history=list(history) if history is not None else [],
            book_hash=book_hash,
            book_name=book_name,
            strict_book=strict_book,
            top_k=top_k,
            memory_consent=memory_consent,
            interaction_mode=interaction_mode,
            writing_coach=writing_coach,
            think=think,
        )
        return self.handle(req).to_dict()

    def _make_response(
        self,
        request: ConversationRequest,
        *,
        answer: str,
        mode: str,
        routing: RoutingSummary | None = None,
        evidence: EvidenceProvenance | None = None,
        truncated: bool = False,
        warnings: list[str] | None = None,
        metrics: dict[str, Any] | None = None,
        tool: str | None = None,
    ) -> ConversationResponse:
        ev = evidence or EvidenceProvenance(
            book_hash=request.book_hash,
            book_name=request.book_name,
        )
        return ConversationResponse(
            answer=answer,
            mode=mode,
            user_id=request.user_id,
            profile_id=request.profile_id,
            conversation_id=request.conversation_id,
            memory_consent=request.memory_consent,
            interaction_mode=request.interaction_mode,
            book_hash=request.book_hash,
            routing=routing,
            evidence=ev,
            truncated=truncated,
            warnings=list(warnings) if warnings else [],
            metrics=dict(metrics) if metrics else {},
            tool=tool,
        )

    def handle(self, request: ConversationRequest) -> ConversationResponse:
        """Authoritative single orchestration path for CLI, UI, RAG facade, and evaluation."""
        request.validate()
        t_start = time.perf_counter()
        raw = normalize_unicode(request.message)
        history = request.history
        book_hash = request.book_hash
        book_name = request.book_name
        strict_book = request.strict_book
        top_k = request.top_k
        writing_coach = bool(request.writing_coach or request.interaction_mode == "writing_coach")
        user_id = request.user_id
        profile_id = request.profile_id

        if not raw:
            return self._make_response(
                request,
                answer="Please type a message.",
                mode="empty",
                metrics={"latency_ms": 0.0, "retrieval_ms": 0.0, "prompt_tokens": 0, "eval_tokens": 0, "extra_calls": 0, "model": self.model, "num_ctx": self.config.num_ctx},
            )

        # 1. Explicit memory commands & cross-user privacy guard
        mem_res = self._handle_memory_command(
            raw,
            user_id=user_id,
            profile_id=profile_id,
            project_id=request.project_id,
            doc_id=book_hash or "",
            conversation_id=request.conversation_id,
            request_memory_consent=bool(request.memory_consent),
        )
        if mem_res is not None:
            dt = (time.perf_counter() - t_start) * 1000.0
            return self._make_response(
                request,
                answer=normalize_prose_whitespace(mem_res["answer"]),
                mode=mem_res["mode"],
                metrics={"latency_ms": round(dt, 1), "retrieval_ms": 0.0, "prompt_tokens": 0, "eval_tokens": 0, "extra_calls": 0, "model": self.model, "num_ctx": self.config.num_ctx},
            )

        # 2. Safe deterministic tools (math, date diffs, char/word counts, literal contains)
        tool_res = try_deterministic_tool(raw)
        if tool_res is not None:
            dt = (time.perf_counter() - t_start) * 1000.0
            return self._make_response(
                request,
                answer=tool_res["answer"],
                mode="deterministic_tool",
                tool=tool_res["tool"],
                metrics={"latency_ms": round(dt, 1), "retrieval_ms": 0.0, "prompt_tokens": 0, "eval_tokens": 0, "extra_calls": 0, "model": self.model, "num_ctx": self.config.num_ctx},
            )

        # 2b. Deterministic PDF metadata query (routed inside the unified pipeline)
        if book_hash and _DOC_META_RE.search(raw):
            meta_fn = self._metadata_fn or self._default_metadata
            meta_answer = meta_fn(book_hash, raw)
            dt = (time.perf_counter() - t_start) * 1000.0
            return self._make_response(
                request,
                answer=meta_answer,
                mode="document_metadata",
                routing=RoutingSummary(
                    primary_mode="document_metadata",
                    should_retrieve="none",
                    reason="deterministic_pdf_metadata",
                ),
                metrics={"latency_ms": round(dt, 1), "retrieval_ms": 0.0, "prompt_tokens": 0, "eval_tokens": 0, "extra_calls": 0, "model": self.model, "num_ctx": self.config.num_ctx},
            )

        # 3. Single-pass Intent & Mode Routing
        decision = route_message(raw, history=history, has_book=bool(book_hash))
        routing_summary = RoutingSummary(
            primary_mode=decision.primary_mode,
            secondary_intents=list(decision.secondary_intents),
            should_retrieve=decision.should_retrieve,
            language=decision.language,
            explicit_language=decision.explicit_language,
            is_grief_sensitive=decision.is_grief_sensitive,
            is_short_social=decision.is_short_social,
            reason=decision.reason,
        )

        # 4. Conditional RAG retrieval (with doc_id scope enforcement & per-channel gating)
        hits, retrieval_used, retrieval_ms, retrieval_attempted, ret_warnings = self._conditional_retrieve(
            decision, raw, history, book_hash, top_k
        )
        # Determine explicit evidence status
        conflict_info = detect_evidence_conflicts(hits)
        injection_pages = detect_prompt_injection_in_hits(hits)
        if injection_pages:
            ret_warnings.append(f"prompt_injection_detected_in_doc:{injection_pages}")

        if not retrieval_attempted:
            evidence_status = "not_needed"
        elif not hits:
            evidence_status = "insufficient"
        elif conflict_info["has_conflict"]:
            evidence_status = "contradictory"
            ret_warnings.append(f"evidence_conflict:{conflict_info['signals']}")
        else:
            evidence_status = "sufficient"

        # If book_explicit ran retrieval and found zero relevant excerpts (including empty raw_hits!),
        # abstain cleanly in strict mode WITHOUT calling the LLM (0 fabricated citations, 0 wasted calls).
        if strict_book and decision.should_retrieve in ("book_explicit", "book_followup") and retrieval_attempted and not hits:
            dt = (time.perf_counter() - t_start) * 1000.0
            return self._make_response(
                request,
                answer=_abstain_message(decision.language, decision.explicit_language),
                mode=decision.primary_mode,
                routing=routing_summary,
                evidence=EvidenceProvenance(
                    book_hash=book_hash,
                    book_name=book_name,
                    retrieval_attempted=True,
                    retrieval_used=False,
                    evidence_status="insufficient",
                ),
                warnings=ret_warnings + ["no_relevant_excerpts"],
                metrics={"latency_ms": round(dt, 1), "retrieval_ms": round(retrieval_ms, 1), "prompt_tokens": 0, "eval_tokens": 0, "extra_calls": 0, "model": self.model, "num_ctx": self.config.num_ctx},
            )

        # If book_maybe got downgraded because no candidate passed relevance gating, switch to natural conversation
        if decision.primary_mode == "book_discuss" and not hits:
            decision.primary_mode = "general_knowledge"
            routing_summary.primary_mode = "general_knowledge"
            evidence_status = "not_needed"

        # 5. Capability registry, fail-closed consent-gated memory (AND semantics, single query)
        mem_scope = MemoryScope(
            user_id=user_id,
            profile_id=profile_id,
            conversation_id=request.conversation_id,
            project_id=request.project_id,
            doc_id=book_hash or "",
        )
        facts_allowed, _consent_ver = self.memory.authorize_channel(
            mem_scope, "allow_facts", request_permission=bool(request.memory_consent)
        )
        memory_block = ""
        has_persistent_mems = False
        if facts_allowed:
            try:
                mems = self.memory.get_memories(
                    user_id,
                    profile_id,
                    project_id=request.project_id,
                    doc_id=book_hash or "",
                    require_consent=True,
                    request_permission=bool(request.memory_consent),
                )
                has_persistent_mems = bool(mems)
                memory_block = format_memory_prompt_block(mems)
            except MemoryConsentError:
                memory_block = ""
                has_persistent_mems = False
        caps = CapabilityRegistry(
            book_rag=bool(book_hash),
            book_name=book_name,
            persistent_memory=has_persistent_mems,
            deterministic_tools=True,
        )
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
        user_content = build_user_content(
            raw,
            decision,
            retrieved_hits=hits,
            strict_book=strict_book,
            evidence_status=evidence_status,
        )

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        messages.extend(trimmed_history)
        messages.append({"role": "user", "content": user_content})

        num_predict, temperature = self.config.mode_budgets.get(decision.primary_mode, (384, 0.3))
        effective_think, think_warnings = self._resolve_think(request.think, mode=decision.primary_mode)

        # 6. Generate via Ollama
        answer, truncated, prompt_tok, eval_tok, done_reason, tok_s, call_err = self._call_ollama(
            messages,
            decision.primary_mode,
            num_predict_override=num_predict,
            temperature_override=temperature,
            think=effective_think,
        )
        extra_calls = 0
        warnings: list[str] = list(ret_warnings) + list(think_warnings)
        if call_err is not None:
            warnings.append(call_err)
            if call_err.startswith("model_not_found:"):
                fail_msg = (
                    f"Model '{self.model}' is not available on {self.ollama_host}. "
                    "Check `ollama list` or set `JVH_MODEL` to an installed tag."
                )
            elif call_err.startswith("ollama_timeout:"):
                fail_msg = "The local model timed out before finishing. Please try a shorter request or check host load."
            elif call_err.startswith("unsupported_think_mode:"):
                fail_msg = f"Model '{self.model}' does not support thinking mode. Disable `think` and retry."
            else:
                fail_msg = (
                    f"Unable to reach Ollama at {self.ollama_host}. "
                    "Please make sure the Ollama service is running and try again."
                )
            dt_ms = (time.perf_counter() - t_start) * 1000.0
            pages = sorted({int(h["page"]) for h in hits})
            return self._make_response(
                request,
                answer=fail_msg,
                mode=decision.primary_mode,
                routing=routing_summary,
                evidence=EvidenceProvenance(
                    book_hash=book_hash,
                    book_name=book_name,
                    retrieval_attempted=retrieval_attempted,
                    retrieval_used=retrieval_used,
                    evidence_status=evidence_status,
                    retrieved_pages=pages,
                    cited_pages=[],
                    sources=hits,
                ),
                truncated=False,
                warnings=warnings,
                metrics={
                    "latency_ms": round(dt_ms, 1),
                    "retrieval_ms": round(retrieval_ms, 1),
                    "prompt_tokens": 0,
                    "eval_tokens": 0,
                    "tok_s": 0.0,
                    "done_reason": done_reason,
                    "model": self.model,
                    "num_ctx": self.config.num_ctx,
                    "think": effective_think,
                    "extra_calls": 0,
                },
            )

        # 7. Complete validation pass (citations, claims, quotes, capabilities, safety, language)
        pages = sorted({int(h["page"]) for h in hits})
        answer, v_warn, claim_report, retry_reason, is_hard_fail = self._validate_candidate_answer(
            answer,
            raw=raw,
            decision=decision,
            caps=caps,
            user_name=user_name,
            overrides=overrides,
            hits=hits,
            pages=pages,
            book_hash=book_hash,
            strict_book=strict_book,
            retrieval_attempted=retrieval_attempted,
        )
        warnings.extend(v_warn)

        # Bounded corrective regeneration (at most MAX_GROUNDING_RETRIES / MAX_VALIDATOR_RETRIES = 1)
        max_retries = min(MAX_VALIDATOR_RETRIES, MAX_GROUNDING_RETRIES) if strict_book else MAX_VALIDATOR_RETRIES
        if retry_reason and extra_calls < max_retries:
            warnings.append(f"retry:{retry_reason[:40]}")
            retry_messages = messages + [{"role": "system", "content": retry_reason}]
            answer2, trunc2, pt2, et2, dr2, ts2, err2 = self._call_ollama(
                retry_messages,
                decision.primary_mode,
                num_predict_override=num_predict,
                temperature_override=min(0.45, temperature + 0.1),
                think=effective_think,
            )
            extra_calls += 1
            prompt_tok += pt2
            eval_tok += et2
            if err2 is None and answer2:
                # Revalidate the COMPLETE regenerated response (no silent bypass!)
                answer2, v_warn2, claim_report2, retry_reason2, is_hard_fail2 = self._validate_candidate_answer(
                    answer2,
                    raw=raw,
                    decision=decision,
                    caps=caps,
                    user_name=user_name,
                    overrides=overrides,
                    hits=hits,
                    pages=pages,
                    book_hash=book_hash,
                    strict_book=strict_book,
                    retrieval_attempted=retrieval_attempted,
                )
                warnings.extend(v_warn2)
                answer = answer2
                claim_report = claim_report2
                retry_reason = retry_reason2
                is_hard_fail = is_hard_fail2
                truncated = trunc2
                done_reason = dr2
                if ts2 > 0:
                    tok_s = ts2
                if retry_reason2 and is_hard_fail2:
                    warnings.append("post_retry_validation_failed_fallback")
                    answer = (
                        _abstain_message(decision.language, decision.explicit_language)
                        if (strict_book and (retrieval_attempted or bool(book_hash)))
                        else "I couldn't verify a reliable response for that right now. Please try rephrasing your question."
                    )
                    # Recompute clean claim report on safe fallback
                    claim_report = classify_claim_support(
                        answer, hits, book_hash=book_hash, strict_book=strict_book
                    )
            elif err2 is not None:
                warnings.append(f"retry_failed:{err2}")
                if is_hard_fail:
                    answer = (
                        _abstain_message(decision.language, decision.explicit_language)
                        if (strict_book and (retrieval_attempted or bool(book_hash)))
                        else "I couldn't verify a reliable response for that right now. Please try rephrasing your question."
                    )
        elif retry_reason and is_hard_fail:
            # No retry budget left and initial answer still had a hard failure
            warnings.append("validation_failed_fallback")
            answer = (
                _abstain_message(decision.language, decision.explicit_language)
                if (strict_book and (retrieval_attempted or bool(book_hash)))
                else "I couldn't verify a reliable response for that right now. Please try rephrasing your question."
            )
            claim_report = classify_claim_support(
                answer, hits, book_hash=book_hash, strict_book=strict_book
            )

        # In non-strict book mode with empty retrieval, ensure no stray fabricated citations remain
        if not hits and (retrieval_attempted or bool(book_hash)):
            answer, extra_bad = strip_invalid_citations(answer, [])
            if extra_bad:
                warnings.append(f"invalid_page_citations_stripped:{extra_bad}")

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
                _abstain_message(decision.language, decision.explicit_language)
                if (strict_book and (retrieval_attempted or retrieval_used))
                else "Sorry, I couldn't generate a response right now. Please try again."
            )

        dt_ms = (time.perf_counter() - t_start) * 1000.0
        return self._make_response(
            request,
            answer=answer,
            mode=decision.primary_mode,
            routing=routing_summary,
            evidence=EvidenceProvenance(
                book_hash=book_hash,
                book_name=book_name,
                retrieval_attempted=retrieval_attempted,
                retrieval_used=retrieval_used,
                evidence_status=evidence_status,
                retrieved_pages=pages,
                cited_pages=cited_pages,
                sources=hits,
                claim_validations=claim_report.get("claims", []),
                verification_summary=claim_report.get("summary", {}),
            ),
            truncated=truncated,
            warnings=warnings,
            metrics={
                "latency_ms": round(dt_ms, 1),
                "retrieval_ms": round(retrieval_ms, 1),
                "prompt_tokens": prompt_tok,
                "eval_tokens": eval_tok,
                "tok_s": tok_s,
                "done_reason": done_reason,
                "model": self.model,
                "num_ctx": self.config.num_ctx,
                "think": effective_think,
                "extra_calls": extra_calls,
            },
        )

