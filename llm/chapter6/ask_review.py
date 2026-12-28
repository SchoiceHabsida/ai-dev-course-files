from types import SimpleNamespace

import assistant
from llm import ModelError

QUESTION = "How long does the battery of the Nova Headset 2 last?"


def main():
    try:
        result = assistant.answer_from_docs(SimpleNamespace(role="member"), QUESTION)
    except (assistant.AnswerError, ModelError) as error:
        print(f"{type(error).__name__}:", error)
        return
    print("answer:", result["answer"])
    print("sources:", [source["title"] for source in result["sources"]])


if __name__ == "__main__":
    main()
