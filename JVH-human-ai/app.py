"""Clean Streamlit UI for JVH Human AI — Normal Chat + PDF Book Conversation."""

from __future__ import annotations

import streamlit as st

from rag import ask_book, chat_general, compute_hash, process_and_index_pdf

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

with st.sidebar:
    st.subheader("Chat Controls")

    mode_options = ["Normal Chat", "PDF Chat"]
    if st.session_state["chat_mode"] not in mode_options:
        st.session_state["chat_mode"] = "Normal Chat"
    selected_mode = st.radio(
        "Mode",
        mode_options,
        index=mode_options.index(st.session_state["chat_mode"]),
        horizontal=True,
        help="Chat freely without a PDF, or discuss an uploaded PDF book.",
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
            st.session_state["uploader_key"] += 1
            st.rerun()

    st.divider()
    if st.button("Clear chat", use_container_width=True):
        st.session_state["messages"] = []
        st.rerun()

# Header & active mode pill
st.title("JVH Human AI")
use_pdf = (
    st.session_state["chat_mode"] == "PDF Chat"
    and st.session_state["active_book_hash"] is not None
)
if use_pdf and st.session_state["active_book_info"]:
    fname = st.session_state["active_book_info"]["filename"]
    style_lbl = st.session_state["book_style"]
    st.markdown(
        f'<span class="mode-pill">PDF Chat &bull; {fname} &bull; {style_lbl}</span>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        '<span class="mode-pill">Normal Chat &bull; English / Hindi / Hinglish</span>',
        unsafe_allow_html=True,
    )

st.caption("Chat directly anytime, or upload a PDF in the sidebar to discuss what's inside it.")

# Render chat history
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("truncated"):
            st.caption("⚠️ Reply reached the token limit — ask 'continue' to see more.")
        if msg["role"] == "assistant" and msg.get("sources"):
            pages_str = ", ".join(str(p) for p in msg.get("pages", []))
            st.caption(f"Source pages: {pages_str}")
            with st.expander("View retrieved passages"):
                for s in msg["sources"]:
                    st.markdown(f"**Page {s['page']}** (score: `{s['score']}`)")
                    st.caption(s["text"])

# Empty state guidance (clean, never blocks input!)
if not st.session_state["messages"]:
    if st.session_state["chat_mode"] == "PDF Chat" and not st.session_state["active_book_hash"]:
        st.info("No PDF uploaded yet — upload one in the sidebar, or just start typing below for Normal Chat.")
    elif use_pdf:
        st.info("PDF ready! Ask anything about it — e.g. summary, kya scene hai is chapter mein, or specific facts.")

# Always-available chat input
placeholder = (
    "Ask or discuss about the uploaded PDF..."
    if use_pdf
    else "Say hi or ask anything in English, Hindi, or Hinglish..."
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
            )
        except Exception as exc:
            err_msg = f"Error connecting to local AI (Ollama): {exc}"
            st.error(err_msg)
            st.session_state["messages"].append(
                {"role": "assistant", "content": err_msg, "sources": [], "pages": []}
            )
