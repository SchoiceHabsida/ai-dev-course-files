from llm import ModelError, connect_embed, embed
from vectors import load, nearest

QUESTIONS = [
    "When do I get my money back?",
    "My parcel did not arrive.",
    "How do I make coffee?",
]


def main(real=False):
    client, spec = connect_embed(real)
    saved = load("doc_vectors_real.json" if real else "doc_vectors.json", spec)
    for question in QUESTIONS:
        print("question:", question)
        try:
            vector = embed(client, spec, [question])[0]
        except ModelError as error:
            print("ModelError:", error)
            print("Stopped: the next questions were not sent.")
            return
        if len(vector) != saved["size"]:
            print(f"Stopped: the model gave {len(vector)} numbers, and the file has {saved['size']}.")
            return
        for score, item in nearest(vector, saved["items"]):
            print(f"  {score:.3f}  {item['id']:>2}  {item['title']}")


if __name__ == "__main__":
    main()
