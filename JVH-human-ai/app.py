"""Clean Streamlit UI for JVH Human AI — Normal Chat + PDF Book Conversation."""

from __future__ import annotations

import os
import sys
import uuid

import streamlit as st

from continuation import ContinuationState
from conversation_style import route_message
from memory import SessionMemory
from multilingual import detect_language
from rag import answer_book_metadata, ask_book, chat_general, compute_hash, process_and_index_pdf

st.set_page_config(
    page_title="JVH Human AI",
    layout="centered",
    initial_sidebar_state="expanded",
)

# Subtle spacing & clean sidebar padding so labels never feel cramped
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 2rem;
        padding-bottom: 5rem;
        max-width: 780px;
    }
    section[data-testid="stSidebar"] .block-container {
        padding-top: 1.5rem;
        padding-left: 1rem;
        padding-right: 1rem;
    }
    .mode-pill {
        display: inline-block;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        font-size: 0.8rem;
        font-weight: 500;
        background: rgba(120, 130, 150, 0.16);
        border: 1px solid rgba(120, 130, 150, 0.28);
        margin-bottom: 0.75rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Session state defaults
if "messages" not in st.session_state:
    st.session_state["messages"] = []
if "active_book_hash" not in st.session_state:
    st.session_state["active_book_hash"] = None
if "active_book_info" not in st.session_state:
    st.session_state["active_book_info"] = None
if "chat_mode" not in st.session_state:
    st.session_state["chat_mode"] = "Normal Chat"
if "book_style" not in st.session_state:
    st.session_state["book_style"] = "Discuss (Natural)"
if "uploader_key" not in st.session_state:
    st.session_state["uploader_key"] = 0
if "cont_state" not in st.session_state:
    st.session_state["cont_state"] = ContinuationState()
if "session_user_id" not in st.session_state:
    st.session_state["session_user_id"] = f"ui_{uuid.uuid4().hex[:12]}"
if "memory" not in st.session_state:
    st.session_state["memory"] = SessionMemory(user_id=st.session_state["session_user_id"])

with st.sidebar:
    st.subheader("Chat Controls")

    mode_options = ["Normal Chat", "PDF Chat", "Writing Coach"]
    if st.session_state["chat_mode"] not in mode_options:
        st.session_state["chat_mode"] = "Normal Chat"
    selected_mode = st.radio(
        "Mode",
        mode_options,
        index=mode_options.index(st.session_state["chat_mode"]),
        horizontal=True,
        help="Chat freely, discuss an uploaded PDF book, or explore your own book with Guided Writing Coach.",
    )
    st.session_state["chat_mode"] = selected_mode

    st.divider()
    st.subheader("PDF Book")
    uploaded = st.file_uploader(
        "Upload PDF (optional)",
        type=["pdf"],
        key=f"pdf_uploader_{st.session_state['uploader_key']}",
    )

    if uploaded is not None:
        pdf_bytes = uploaded.getvalue()
        book_hash = compute_hash(pdf_bytes)
        if st.session_state["active_book_hash"] != book_hash:
            bar = st.progress(0.0, text="Processing PDF...")
            status = st.empty()

            def on_progress(frac: float, msg: str) -> None:
                bar.progress(min(max(frac, 0.0), 1.0), text=msg)
                status.caption(msg)

            try:
                info = process_and_index_pdf(pdf_bytes, uploaded.name, progress_cb=on_progress)
                st.session_state["active_book_hash"] = info["book_hash"]
                st.session_state["active_book_info"] = info
                st.session_state["chat_mode"] = "PDF Chat"
                st.session_state["messages"] = []
                st.session_state["cont_state"].reset(active_doc_id=info["book_hash"])
                st.session_state["memory"].set_active_book(info["book_hash"])
                bar.empty()
                status.empty()
                st.success(
                    f"Loaded **{info['filename']}** ({info['page_count']} pages, "
                    f"{info['chunk_count']} chunks"
                    f"{', cached' if info['cached'] else ''})."
                )
                st.rerun()
            except Exception as exc:
                bar.empty()
                status.empty()
                st.error(f"PDF error: {exc}")

    info = st.session_state["active_book_info"]
    if info and st.session_state["active_book_hash"]:
        st.caption(
            f"**Active:** {info['filename']}  \n"
            f"{info['page_count']} pages • {info['chunk_count']} chunks"
        )
        book_style = st.radio(
            "PDF Answer Style",
            ["Discuss (Natural)", "Strict Q&A"],
            index=0 if st.session_state["book_style"] == "Discuss (Natural)" else 1,
            help="Discuss explains & talks about what's happening in the PDF. Strict Q&A only answers exact facts found in excerpts.",
        )
        st.session_state["book_style"] = book_style

        if st.button("Remove PDF", use_container_width=True):
            st.session_state["active_book_hash"] = None
            st.session_state["active_book_info"] = None
            st.session_state["chat_mode"] = "Normal Chat"
            st.session_state["cont_state"].reset(active_doc_id=None)
            st.session_state["memory"].set_active_book(None)
            st.session_state["uploader_key"] += 1
            st.rerun()

    st.divider()
    with st.expander("Memory (Opt-in)", expanded=False):
        mem: SessionMemory = st.session_state["memory"]
        persist = st.checkbox(
            "Save preferences on this device",
            value=mem.persistent_enabled,
            help="Off by default (session-only). When on, confirmed preferences stay local in data/memory/.",
        )
        mem.persistent_enabled = persist
        if mem.preferences:
            for k, v in sorted(mem.preferences.items()):
                col_a, col_b = st.columns([3, 1])
                col_a.caption(f"**{k}:** {v}")
                if col_b.button("✕", key=f"forget_{k}"):
                    mem.forget(k)
                    st.rerun()
        else:
            st.caption("No confirmed facts saved yet.")
        if st.button("Forget all memory", use_container_width=True):
            mem.forget_all()
            st.session_state["messages"] = []
            st.session_state["cont_state"].reset(active_doc_id=st.session_state.get("active_book_hash"))
            st.rerun()

    st.divider()
    if st.button("Clear chat", use_container_width=True):
        st.session_state["messages"] = []
        st.session_state["cont_state"].reset(active_doc_id=st.session_state["active_book_hash"])
        st.session_state["memory"].clear_session()
        st.rerun()

# Header & active mode pill
st.title("JVH Human AI")
use_pdf = (
    st.session_state["chat_mode"] == "PDF Chat"
    and st.session_state["active_book_hash"] is not None
)
is_writing_coach = st.session_state["chat_mode"] == "Writing Coach"
if use_pdf and st.session_state["active_book_info"]:
    fname = st.session_state["active_book_info"]["filename"]
    style_lbl = st.session_state["book_style"]
    st.markdown(
        f'<span class="mode-pill">PDF Chat &bull; {fname} &bull; {style_lbl}</span>',
        unsafe_allow_html=True,
    )
elif is_writing_coach:
    st.markdown(
        '<span class="mode-pill">Writing Coach &bull; Guided Book &amp; Story Exploration</span>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        '<span class="mode-pill">Normal Chat &bull; English / Hindi / Hinglish</span>',
        unsafe_allow_html=True,
    )

st.caption("Chat directly anytime, or attach a PDF right inside the chat bar (📎) to discuss it immediately.")

# Render chat history
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("truncated"):
            st.caption("⚠️ Reply reached the token limit — ask 'continue' to see more.")
        if msg["role"] == "assistant" and msg.get("sources"):
            ret_str = ", ".join(str(p) for p in msg.get("retrieved_pages", msg.get("pages", [])))
            cit_list = msg.get("cited_pages", [])
            cit_str = ", ".join(str(p) for p in cit_list) if cit_list else "none"
            st.caption(f"Cited pages: {cit_str} • Retrieved pages: {ret_str}")
            with st.expander("View retrieved passages"):
                for s in msg["sources"]:
                    st.markdown(f"**Page {s['page']}** (score: `{s['score']}`)")
                    st.caption(s["text"])

# Empty state guidance (clean, never blocks input!)
if not st.session_state["messages"]:
    if st.session_state["chat_mode"] == "PDF Chat" and not st.session_state["active_book_hash"]:
        st.info("No PDF uploaded yet — click 📎 inside the chat bar (or use the sidebar) to upload a PDF, or just start chatting!")
    elif use_pdf:
        st.info("PDF ready! Ask anything about it — e.g. summary, kya scene hai is chapter mein, or specific facts.")

# Always-available chat input WITH direct PDF upload button (📎) inside chat bar!
placeholder = (
    "Ask about the PDF or attach another PDF (📎)..."
    if use_pdf
    else "Ask anything or attach a PDF (📎) to chat with it..."
)
user_prompt = st.chat_input(placeholder)

if user_prompt:
    st.session_state["messages"].append({"role": "user", "content": user_prompt})
    with st.chat_message("user"):
        st.markdown(user_prompt)

    with st.chat_message("assistant"):
        history_slice = st.session_state["messages"][:-1]
        try:
            if use_pdf:
                strict_flag = st.session_state["book_style"] == "Strict Q&A"
                book_name = (st.session_state.get("active_book_info") or {}).get("filename")
                with st.spinner("Thinking..."):
                    res = ask_book(
                        st.session_state["active_book_hash"],
                        user_prompt,
                        history=history_slice,
                        strict=strict_flag,
                        book_name=book_name,
                    )
            else:
                with st.spinner("Thinking..."):
                    res = chat_general(user_prompt, history=history_slice)

            st.markdown(res["answer"])
            if res.get("truncated"):
                st.caption("⚠️ Reply reached the token limit — ask 'continue' to see more.")
            if res.get("sources"):
                pages_str = ", ".join(str(p) for p in res.get("pages", []))
                st.caption(f"Source pages: {pages_str}")
                with st.expander("View retrieved passages"):
                    for s in res["sources"]:
                        st.markdown(f"**Page {s['page']}** (score: `{s['score']}`)")
                        st.caption(s["text"])

            st.session_state["messages"].append(
                {
                    "role": "assistant",
                    "content": res["answer"],
                    "sources": res.get("sources", []),
                    "pages": res.get("pages", []),
                    "truncated": res.get("truncated", False),
                    "retrieval_used": res.get("retrieval_used", False),
                    "mode": res.get("mode", ""),
                }
submission = st.chat_input(placeholder, accept_file=True, file_type=["pdf"])

if submission:
    raw_text = (getattr(submission, "text", "") or "").strip()
    attached_files = list(getattr(submission, "files", None) or [])

    # 1. Handle direct PDF upload attached inside the chat bar
    if attached_files:
        pdf_file = attached_files[0]
        pdf_bytes = pdf_file.getvalue()
        new_hash = compute_hash(pdf_bytes)
        if st.session_state["active_book_hash"] != new_hash:
            with st.status(f"Indexing **{pdf_file.name}**...", expanded=True) as status_box:
                bar = st.progress(0.0)

                def _chat_progress(frac: float, msg: str) -> None:
                    bar.progress(min(max(frac, 0.0), 1.0), text=msg)

                try:
                    info = process_and_index_pdf(pdf_bytes, pdf_file.name, progress_cb=_chat_progress)
                    st.session_state["active_book_hash"] = info["book_hash"]
                    st.session_state["active_book_info"] = info
                    st.session_state["chat_mode"] = "PDF Chat"
                    st.session_state["cont_state"].reset(active_doc_id=info["book_hash"])
                    st.session_state["memory"].set_active_book(info["book_hash"])
                    use_pdf = True
                    bar.empty()
                    status_box.update(
                        label=f"PDF ready: {info['filename']} ({info['page_count']} pages, {info['chunk_count']} chunks)",
                        state="complete",
                        expanded=False,
                    )
                except Exception as exc:
                    bar.empty()
                    status_box.update(label=f"PDF error: {exc}", state="error", expanded=True)
                    st.error(f"PDF error: {exc}")
                    st.stop()
        else:
            st.session_state["chat_mode"] = "PDF Chat"
            use_pdf = True

        # If the user uploaded ONLY a PDF with no question text yet, confirm cleanly in chat
        if not raw_text:
            info = st.session_state["active_book_info"]
            confirm_msg = (
                f"📄 **{info['filename']}** upload & index ho gaya "
                f"({info['page_count']} pages, {info['chunk_count']} chunks). "
                "Ab is PDF ke baare me kuch bhi pucho — summary, facts, ya Hindi/Hinglish me discussion!"
            )
            st.session_state["messages"].append({"role": "user", "content": f"📎 Uploaded `{pdf_file.name}`"})
            st.session_state["messages"].append({"role": "assistant", "content": confirm_msg, "sources": [], "pages": []})
            st.rerun()

    user_prompt = raw_text
    if user_prompt:
        display_prompt = f"📎 `{attached_files[0].name}`\n\n{user_prompt}" if attached_files else user_prompt
        st.session_state["messages"].append({"role": "user", "content": display_prompt})
        with st.chat_message("user"):
            st.markdown(display_prompt)

        with st.chat_message("assistant"):
            history_slice = st.session_state["messages"][:-1]
            has_active_pdf = bool(use_pdf and st.session_state["active_book_hash"])
            strict_flag = st.session_state["book_style"] == "Strict Q&A"
            cont_is_doc = st.session_state["cont_state"].active_doc_id == st.session_state["active_book_hash"] and has_active_pdf
            decision = route_message(
                user_prompt,
                has_pdf=has_active_pdf,
                strict=strict_flag,
                history=history_slice,
                continuation_active=cont_is_doc,
            )
            route_name = decision["route"]
            intent_name = decision["intent"]
            use_retrieval = bool(decision["use_retrieval"])
            coach_flag = bool(is_writing_coach or decision["writing_coach"])
            lang_name = detect_language(user_prompt)

            if os.environ.get("JVH_DEBUG") == "1":
                print(
                    f"[JVH] Intent: {intent_name} | NormApplied: {decision.get('norm_applied', False)}\n"
                    f"[JVH] Active PDF: {'yes' if has_active_pdf else 'no'}\n"
                    f"[JVH] Knowledge retrieval: {'executed' if use_retrieval else 'skipped'}\n"
                    f"[JVH] Route: {route_name}\n"
                    f"[JVH] Language: {lang_name}",
                    file=sys.stderr,
                    flush=True,
                )

            try:
                if route_name == "document_metadata" and has_active_pdf:
                    meta_ans = answer_book_metadata(st.session_state["active_book_hash"], str(decision.get("normalized") or user_prompt))
                    res = {"answer": meta_ans, "sources": [], "pages": [], "retrieved_pages": [], "cited_pages": [], "truncated": False}
                elif intent_name == "ambiguous_clarification":
                    res = {"answer": "Could you clarify what you mean?", "sources": [], "pages": [], "retrieved_pages": [], "cited_pages": [], "truncated": False}
                elif route_name == "ask_book" and has_active_pdf:
                    with st.spinner("Searching PDF and thinking..."):
                        res = ask_book(
                            st.session_state["active_book_hash"],
                            str(decision.get("normalized") or user_prompt),
                            history=history_slice,
                            strict=strict_flag,
                            state=st.session_state["cont_state"],
                            memory=st.session_state["memory"],
                        )
                else:
                    # Isolate ordinary chat from prior PDF answer turns so citations never leak!
                    clean_chat_history = [
                        m for m in history_slice
                        if not (m.get("role") == "assistant" and m.get("sources"))
                    ]
                    with st.spinner("Thinking..."):
                        res = chat_general(
                            str(decision.get("normalized") or user_prompt),
                            history=clean_chat_history,
                            state=st.session_state["cont_state"],
                            memory=st.session_state["memory"],
                            writing_coach=coach_flag,
                        )

                st.markdown(res["answer"])
                if res.get("truncated"):
                    st.caption("⚠️ Reply reached the token limit — ask 'continue' to see more.")
                if res.get("sources"):
                    ret_str = ", ".join(str(p) for p in res.get("retrieved_pages", res.get("pages", [])))
                    cit_list = res.get("cited_pages", [])
                    cit_str = ", ".join(str(p) for p in cit_list) if cit_list else "none"
                    st.caption(f"Cited pages: {cit_str} • Retrieved pages: {ret_str}")
                    with st.expander("View retrieved passages"):
                        for s in res["sources"]:
                            st.markdown(f"**Page {s['page']}** (score: `{s['score']}`)")
                            st.caption(s["text"])

                st.session_state["messages"].append(
                    {
                        "role": "assistant",
                        "content": res["answer"],
                        "sources": res.get("sources", []),
                        "pages": res.get("pages", []),
                        "retrieved_pages": res.get("retrieved_pages", res.get("pages", [])),
                        "cited_pages": res.get("cited_pages", []),
                        "truncated": res.get("truncated", False),
                    }
                )
            except Exception as exc:
                err_msg = f"Error connecting to local AI (Ollama): {exc}"
                st.error(err_msg)
                st.session_state["messages"].append(
                    {"role": "assistant", "content": err_msg, "sources": [], "pages": []}
                )
