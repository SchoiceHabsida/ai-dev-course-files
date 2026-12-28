from types import SimpleNamespace

from database import engine
from docs import audiences, find_chunks
from llm import ModelError, connect_embed, embed

WITH_ANSWER = [
    "How long is the warranty of a battery?",
    "What does the return of an office chair cost?",
    "When do I get my money back?",
    "Can I pay with PayPal?",
]
NO_ANSWER = [
    "How do I make coffee?",
    "Who won the football game?",
    "What is the capital of France?",
    "Do you ship to Mars?",
]
READER = SimpleNamespace(role="member")


def main(real=False):
    client, spec = connect_embed(real)
    try:
        vectors = embed(client, spec, WITH_ANSWER + NO_ANSWER)
    except ModelError as error:
        print("ModelError:", error)
        return
    with engine.connect() as connection:
        for question, vector in zip(WITH_ANSWER + NO_ANSWER, vectors):
            if question == NO_ANSWER[0]:
                print("--- no answer in the documents ---")
            found = find_chunks(connection, spec, vector, audiences(READER), k=1)
            if not found:
                print("No rows of this model. Run index_docs.py with the same last line as this file.")
                return
            best = found[0]
            print(f"  {best['score']:.3f}  {best['title'][:24]:24}  {question}")


if __name__ == "__main__":
    main()
