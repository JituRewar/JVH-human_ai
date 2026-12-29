"""CLI entry point for JVH Human AI — powered by the unified jvh.pipeline."""

from __future__ import annotations

from datetime import datetime, timezone

from jvh.config import MODEL_NAME
from jvh.memory import save_conversation_jsonl
from jvh.pipeline import ConversationalPipeline


def main() -> None:
    session_id = datetime.now(timezone.utc).strftime("cli_%Y%m%d_%H%M%S")
    pipeline = ConversationalPipeline(model=MODEL_NAME)
    history: list[dict] = []

    print("JVH Human AI")
    print(f"Model: {MODEL_NAME}")
    print("Commands: /exit, /clear, /remember key=value, /memories, /forget key, /forget-all\n")

    while True:
        try:
            user_input = input("You: ").strip()

            if user_input == "/exit":
                if history:
                    path = save_conversation_jsonl(session_id, history)
                    print(f"Session saved to {path}")
                break

            if user_input == "/clear":
                history.clear()
                print("Conversation cleared.\n")
                continue

            if not user_input:
                continue

            res = pipeline.respond(user_input, history=history)
            answer = res["answer"]

            print(f"\nAI: {answer}")
            if res.get("truncated"):
                print("[Note: Response reached the token limit — type 'continue' for more.]")
            print()

            history.append({"role": "user", "content": user_input})
            history.append(
                {
                    "role": "assistant",
                    "content": answer,
                    "mode": res.get("mode", ""),
                    "retrieval_used": res.get("retrieval_used", False),
                }
            )

        except (KeyboardInterrupt, EOFError):
            if history:
                path = save_conversation_jsonl(session_id, history)
                print(f"\nSession saved to {path}")
import os
import sys

from ollama import chat

from book_intelligence import build_writing_coach_instruction, is_writing_coach_request
from continuation import (
    ContinuationState,
    build_continuation_prompt,
    deduplicate_continuation,
    graceful_stop_message,
    is_continuation_request,
    language_directive,
    resolve_language,
)
from conversation_style import detect_intent, get_style_instruction
from memory import SessionMemory
from multilingual import has_repetition_loop
from policy import apply_light_guards, build_conversation_policy, build_runtime_capabilities, needs_retry_reason

MODEL = "qwen3:1.7b"
SYSTEM_POLICY = build_conversation_policy()


def _jvh_debug(msg: str) -> None:
    if os.environ.get("JVH_DEBUG") == "1":
        print(f"[JVH] {msg}", file=sys.stderr, flush=True)


def read_user_input() -> str:
    """Support single-line input AND multiline blocks wrapped in triple quotes (\"\"\")."""
    first = input("You: ")
    if first.strip().startswith('"""'):
        body = first.strip()[3:]
        if body.endswith('"""') and len(body) >= 3:
            return body[:-3].strip()
        lines = [body] if body else []
        while True:
            nxt = input("... ")
            if nxt.rstrip().endswith('"""'):
                tail = nxt.rstrip()[:-3]
                if tail:
                    lines.append(tail)
                break
            lines.append(nxt)
        return "\n".join(lines).strip()
    return first.strip()


def main() -> None:
    messages: list[dict[str, str]] = []
    state = ContinuationState(active_doc_id=None)
    memory = SessionMemory(user_id="cli_default")

    print("JVH Human AI")
    print(f"Model: {MODEL}")
    print('Commands: /exit, /clear, /memories, /forget <key>, /forget-all  |  Multiline: """..."""\n')

    while True:
        try:
            user_input = read_user_input()

            if user_input == "/exit":
                break

            if user_input == "/clear":
                messages.clear()
                state.reset(active_doc_id=None)
                memory.clear_session()
                print("Conversation cleared.\n")
                continue

            if user_input == "/memories":
                print(f"\n{memory.render_memory_context()}\n")
                continue

            if user_input.startswith("/forget "):
                fk = user_input.split(" ", 1)[1].strip()
                memory.forget(fk)
                print(f"Forgot '{fk}'.\n")
                continue

            if user_input == "/forget-all":
                memory.forget_all()
                messages.clear()
                state.reset(active_doc_id=None)
                print("All memory, history, and continuation state cleared.\n")
                continue

            if not user_input:
                continue

            memory.ingest_user_message(user_input)
            mem_answer = memory.answer_memory_query(user_input)
            if mem_answer is not None:
                memory.record_message("assistant", mem_answer)
                print(f"\nAI: {mem_answer}\n")
                messages.append({"role": "user", "content": user_input})
                messages.append({"role": "assistant", "content": mem_answer})
                continue
            safe_history = memory.filter_history_for_forgotten(messages)
            mem_ctx = memory.render_memory_context(user_input)

            is_cont = is_continuation_request(user_input)
            if is_cont:
                if not state.can_continue():
                    print(f"\nAI: {graceful_stop_message(state)}\n")
                    continue
                lang = resolve_language(user_input, state.requested_language)
                state.requested_language = lang
                prompt_text = build_continuation_prompt(state, hits=None)
                request_messages = (
                    [
                        {"role": "system", "content": SYSTEM_POLICY},
                        {"role": "system", "content": mem_ctx},
                    ]
                    + safe_history[-6:]
                    + [{"role": "user", "content": prompt_text}]
                )
            else:
                state.reset(active_doc_id=None)
                lang = resolve_language(user_input, None)
                intent = detect_intent(user_input, in_book_mode=False)
                wc = is_writing_coach_request(user_input)
                request_messages = (
                    [
                        {"role": "system", "content": SYSTEM_POLICY},
                        {"role": "system", "content": get_style_instruction(intent)},
                    ]
                    + ([{"role": "system", "content": build_writing_coach_instruction()}] if wc else [])
                    + [{"role": "system", "content": mem_ctx}]
                    + safe_history[-12:]
                    + [{"role": "user", "content": user_input + language_directive(lang)}]
                )
                _jvh_debug(f"entry=main.py model={MODEL} lang={lang} intent={intent} writing_coach={wc} mem_keys={len(memory.preferences)} turns={len(safe_history)}")

            stream = chat(
                model=MODEL,
                messages=request_messages,
                stream=True,
                think=False,
                options={
                    "num_predict": 256,
                    "num_ctx": 4096,
                    "temperature": 0.3,
                    "repeat_penalty": 1.15,
                    "repeat_last_n": 64,
                },
            )

            print("\nAI: ", end="", flush=True)
            response = ""
            done_reason = None

            for chunk in stream:
                content = chunk.message.content or ""
                print(content, end="", flush=True)
                response += content
                if getattr(chunk, "done_reason", None):
                    done_reason = chunk.done_reason

            cli_caps = build_runtime_capabilities(
                local_book_rag=False,
                has_history=bool(safe_history),
                persistent_memory=bool(getattr(memory, "persistent_enabled", False)),
            )
            retry_hint = needs_retry_reason(user_input, response, cli_caps, history=safe_history)
            if (retry_hint or has_repetition_loop(response)) and not is_cont:
                hint = retry_hint or "Avoid repeating phrases. Give a clear, concise, natural reply."
                clean_messages = list(request_messages[:-1]) + [
                    {"role": "user", "content": request_messages[-1]["content"] + f"\n\n({hint})"}
                ]
                _jvh_debug("retry=clean_policy_or_loop_guard")
                retry_resp = chat(
                    model=MODEL,
                    messages=clean_messages,
                    stream=False,
                    think=False,
                    options={"num_predict": 256, "num_ctx": 4096, "temperature": 0.25, "repeat_penalty": 1.2, "repeat_last_n": 64},
                )
                cand = (retry_resp.message.content or "").strip()
                if cand:
                    response = cand
                    done_reason = getattr(retry_resp, "done_reason", done_reason)
            response, _ = apply_light_guards(user_input, response, cli_caps, history=safe_history)
            if is_cont:
                response, _removed = deduplicate_continuation(state, response)
                state.record_continuation(response, done_reason)
            else:
                state.start_task(user_input, None, [], lang, response, done_reason)

            if done_reason == "length":
                print("\n[Note: Response reached token limit — type 'continue' to resume.]", end="")
            print("\n")

            if response:
                memory.record_message("assistant", response)
                messages.append({"role": "user", "content": user_input})
                messages.append({"role": "assistant", "content": response})

        except (KeyboardInterrupt, EOFError):
            print("\nExiting...")
            break

        except Exception as error:
            print(f"\nError: {error}\n")


if __name__ == "__main__":
    main()
