"""Minimal Streamlit Book RAG UI for JVH Human AI."""

from __future__ import annotations

import streamlit as st

from rag import ask_book, compute_hash, process_and_index_pdf

st.set_page_config(page_title="JVH Human AI — Book RAG", layout="centered")

st.title("JVH Human AI")
st.caption("Upload a PDF book and ask questions in English, Hindi, or Hinglish.")

if "messages" not in st.session_state:
    st.session_state["messages"] = []
if "active_book_hash" not in st.session_state:
    st.session_state["active_book_hash"] = None
if "active_book_info" not in st.session_state:
    st.session_state["active_book_info"] = None

with st.sidebar:
    st.subheader("Upload Book")
    uploaded = st.file_uploader("Upload a PDF book", type=["pdf"])
    if st.button("Clear chat", use_container_width=True):
        st.session_state["messages"] = []
        st.rerun()

if uploaded is not None:
    pdf_bytes = uploaded.getvalue()
    book_hash = compute_hash(pdf_bytes)
    if st.session_state["active_book_hash"] != book_hash:
        # New book uploaded: isolate completely and reset previous chat history
        st.session_state["messages"] = []
        bar = st.progress(0.0, text="Starting PDF processing...")
        status = st.empty()

        def on_progress(frac: float, msg: str) -> None:
            bar.progress(min(max(frac, 0.0), 1.0), text=msg)
            status.caption(msg)

        try:
            info = process_and_index_pdf(pdf_bytes, uploaded.name, progress_cb=on_progress)
            st.session_state["active_book_hash"] = info["book_hash"]
            st.session_state["active_book_info"] = info
            bar.empty()
            status.empty()
            st.success(
                f"Loaded **{info['filename']}** ({info['page_count']} pages, "
                f"{info['chunk_count']} chunks"
                f"{', reused cache' if info['cached'] else ''})."
            )
        except Exception as exc:
            bar.empty()
            status.empty()
            st.error(f"Failed to process PDF: {exc}")
    else:
        info = st.session_state["active_book_info"]
        if info:
            st.caption(
                f"Active book: **{info['filename']}** "
                f"({info['page_count']} pages, {info['chunk_count']} chunks)"
            )
else:
    st.info("Upload a PDF book in the sidebar to begin.")

# Render chat history
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant" and msg.get("sources"):
            pages_str = ", ".join(str(p) for p in msg.get("pages", []))
            st.caption(f"Source pages: {pages_str}")
            with st.expander("View retrieved passages"):
                for s in msg["sources"]:
                    st.markdown(f"**Page {s['page']}** (score: `{s['score']}`)")
                    st.caption(s["text"])

# Chat input
if st.session_state["active_book_hash"] is not None:
    question = st.chat_input("Ask a question about the uploaded book...")
    if question:
        st.session_state["messages"].append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            with st.spinner("Searching book and generating answer..."):
                res = ask_book(
                    st.session_state["active_book_hash"],
                    question,
                    history=st.session_state["messages"][:-1],
                )
            st.markdown(res["answer"])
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
            }
        )
