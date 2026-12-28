from types import SimpleNamespace

import assistant
import llm


def main():
    llm.show_calls()
    try:
        result = assistant.answer_from_docs(SimpleNamespace(role="member"), "How long is the warranty of a battery?")
        print("answer:", result["answer"])
    except llm.ModelError as error:
        print("ModelError:", error)
    print("totals:", llm.TOTALS)


if __name__ == "__main__":
    main()
