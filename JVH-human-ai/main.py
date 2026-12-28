from ollama import chat

MODEL = "qwen3:1.7b"

messages = []

print("JVH Human AI")
print(f"Model: {MODEL}")
print("Commands: /exit, /clear\n")

while True:
    try:
        user_input = input("You: ").strip()

        if user_input == "/exit":
            break

        if user_input == "/clear":
            messages.clear()
            print("Conversation cleared.\n")
            continue

        if not user_input:
            continue

        user_message = {
            "role": "user",
            "content": user_input
        }

        stream = chat(
            model=MODEL,
            messages=messages + [user_message],
            stream=True,
            think=False,
            options={
                "num_predict": 100,
                "num_ctx": 4096,
                "temperature": 0.3
            }
        )

        print("\nAI: ", end="", flush=True)

        response = ""

        for chunk in stream:
            content = chunk.message.content or ""
            print(content, end="", flush=True)
            response += content

        print("\n")

        if response:
            messages.append(user_message)
            messages.append({
                "role": "assistant",
                "content": response
            })

    except (KeyboardInterrupt, EOFError):
        print("\nExiting...")
        break

    except Exception as error:
        print(f"\nError: {error}\n")
