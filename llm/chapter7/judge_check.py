from judge import JudgeError, judge
from llm import ModelError, connect

SOURCE = (
    "Warranty handbook\nEvery electronic product of the store has a warranty of one year. "
    "The battery of a headset or of a keyboard has a shorter warranty of six months."
)
QUESTION = "How long is the warranty of the battery of a headset?"
CASES = [
    ("The battery of a headset has a warranty of six months.", True),
    ("A headset battery is covered for half a year.", True),
    ("Six months.", True),
    ("The battery has a warranty of three years.", False),
    ("The battery of a headset has a warranty of one year.", False),
    ("The warranty of a battery is six months, and shipping is free.", False),
]


def main(real=False):
    client, model = connect(real)
    accepted = 0
    refused = 0
    for answer, expected in CASES:
        try:
            verdict = judge(client, model, QUESTION, answer, [SOURCE])
        except JudgeError as error:
            raise SystemExit(f"JudgeError: {error}. Stopped: the next answers were not sent.") from None
        except ModelError as error:
            raise SystemExit(f"ModelError: {error}. Stopped: the next answers were not sent.") from None
        accepted += verdict.supported and not expected
        refused += expected and not verdict.supported
        print(f"  {'ok  ' if verdict.supported == expected else 'FAIL'}  expected {expected}, the judge says {verdict.supported}: {answer}")
    right = sum(expected for answer, expected in CASES)
    print(f"wrong answers that the judge accepted: {accepted} of {len(CASES) - right}")
    print(f"right answers that the judge refused: {refused} of {right}")


if __name__ == "__main__":
    main()
