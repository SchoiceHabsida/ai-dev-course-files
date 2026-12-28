from types import SimpleNamespace

from dotenv import load_dotenv
from langsmith import Client, traceable
from langsmith.wrappers import wrap_openai

import assistant

QUESTIONS = [
    "How long is the warranty of a battery?",
    "How do I make coffee?",
]


def main():
    load_dotenv()
    tracer = Client()
    assistant.client = wrap_openai(assistant.client)
    answer = traceable(name="answer_from_docs", client=tracer)(assistant.answer_from_docs)
    try:
        for question in QUESTIONS:
            result = answer(SimpleNamespace(role="member"), question)
            print(question, "/", result["answer"])
    finally:
        tracer.flush()


if __name__ == "__main__":
    main()
