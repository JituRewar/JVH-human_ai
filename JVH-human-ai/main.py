"""CLI entry point for JVH Human AI — powered by the unified jvh.pipeline."""

from __future__ import annotations

from datetime import datetime, timezone

from jvh.config import MODEL_NAME
from jvh.memory import save_conversation_jsonl
from jvh.pipeline import ConversationalPipeline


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
    session_id = datetime.now(timezone.utc).strftime("cli_%Y%m%d_%H%M%S")
    pipeline = ConversationalPipeline(model=MODEL_NAME)
    history: list[dict] = []

    print("JVH Human AI")
    print(f"Model: {MODEL_NAME}")
    print('Commands: /exit, /clear, /remember key=value, /memories, /forget key, /forget-all  |  Multiline: """..."""\n')

    while True:
        try:
            user_input = read_user_input()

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
            print("\nExiting...")
            break

        except Exception as error:
            print(f"\nError: {error}\n")


if __name__ == "__main__":
    main()
