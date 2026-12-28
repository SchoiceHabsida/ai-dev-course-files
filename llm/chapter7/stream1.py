from llm import ModelError, ask_stream, connect


def main(real=False):
    client, model = connect(real)
    messages = [{"role": "user", "content": "Tell me about tokens."}]
    try:
        for piece in ask_stream(client, model, messages):
            print(piece, end="", flush=True)
    except ModelError as error:
        print()
        print("ModelError:", error)
        return
    print()


if __name__ == "__main__":
    main()
