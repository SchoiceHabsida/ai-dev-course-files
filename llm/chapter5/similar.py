from llm import ModelError, connect_embed, embed
from vectors import similarity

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
    for first in range(len(TEXTS)):
        for second in range(first + 1, len(TEXTS)):
            print(f"{similarity(vectors[first], vectors[second]):.3f}  {TEXTS[first]}  |  {TEXTS[second]}")


if __name__ == "__main__":
    main()
