from types import SimpleNamespace

from database import engine
from docs import audiences, find_chunks
from llm import ModelError, connect_embed, embed

QUESTIONS = [
    "How long is the warranty of a battery?",
    "Who must approve a refund above 500 dollars?",
    "How do I make coffee?",
]
READER = SimpleNamespace(role="member")


def main(real=False):
    client, spec = connect_embed(real)
    for question in QUESTIONS:
        print("question:", question)
        try:
            vector = embed(client, spec, [question])[0]
        except ModelError as error:
            print("ModelError:", error)
            print("Stopped: the next questions were not sent.")
            return
        with engine.connect() as connection:
            chunks = find_chunks(connection, spec, vector, audiences(READER))
        for chunk in chunks:
            print(f"  {chunk['score']:.3f}  {chunk['document_id']:>3}  {chunk['title']}")


if __name__ == "__main__":
    main()
