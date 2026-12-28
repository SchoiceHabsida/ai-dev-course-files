from types import SimpleNamespace

import llm
from cache import cached_answer, make_cache_table
from database import engine

QUESTIONS = [
    "How long is the warranty of a battery?",
    "How long is  the warranty   of a battery?",
    "What does the return of an office chair cost?",
]
READER = SimpleNamespace(role="member")


def main():
    with engine.begin() as connection:
        make_cache_table(connection)
    for question in QUESTIONS:
        print("question:", question)
        print("answer:", cached_answer(READER, question)["answer"])
    print("calls of this run:", llm.TOTALS)


if __name__ == "__main__":
    main()
