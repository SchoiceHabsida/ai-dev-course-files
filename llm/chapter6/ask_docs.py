from types import SimpleNamespace

import assistant
from llm import ModelError

QUESTIONS = [
    "How long is the warranty of a battery?",
    "What does the return of an office chair cost?",
    "How much goodwill credit can an agent give?",
    "How do I make coffee?",
]
READER = SimpleNamespace(role="member")


def main():
    for question in QUESTIONS:
        print("question:", question)
        try:
            result = assistant.answer_from_docs(READER, question)
        except assistant.AnswerError as error:
            print("AnswerError:", error)
            continue
        except ModelError as error:
            print("ModelError:", error)
            print("Stopped: the next questions were not sent.")
            return
        print("answer:", result["answer"])
        print("sources:", [source["title"] for source in result["sources"]])


if __name__ == "__main__":
    main()
