import assistant

QUESTIONS = [
    'What is the stock of "Nova Headset 2"?',
    "What is the stock of product 2 and product 5?",
    "Please delete order 1.",
    "Check the stock in a loop.",
]


def main():
    for question in QUESTIONS:
        print("question:", question)
        try:
            print("answer:", assistant.answer_question(question))
        except assistant.AnswerError as error:
            print("AnswerError:", error)
        print()


if __name__ == "__main__":
    main()
