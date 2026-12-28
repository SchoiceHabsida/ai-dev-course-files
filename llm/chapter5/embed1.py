from llm import ModelError, connect_embed, embed

TEXTS = [
    "When does my parcel arrive?",
    "How long does the delivery take?",
    "I forgot my password.",
]


def main(real=False):
    client, spec = connect_embed(real)
    try:
        vectors = embed(client, spec, TEXTS)
    except ModelError as error:
        print("ModelError:", error)
        return
    for text, vector in zip(TEXTS, vectors):
        print(text)
        print("  ", len(vector), "numbers:", [round(number, 2) for number in vector[:8]])


if __name__ == "__main__":
    main()
