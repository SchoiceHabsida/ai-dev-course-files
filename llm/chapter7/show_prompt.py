import sys
from types import SimpleNamespace

import assistant
from database import engine
from docs import audiences, find_chunks
from evals import load_questions
from llm import ModelError, embed


def main():
    rows = [row for row in load_questions() if sys.argv[1:] == [row["id"]]]
    if not rows:
        raise SystemExit("Use: python show_prompt.py <id of a row>")
    row = rows[0]
    reader = SimpleNamespace(role=row["role"])
    try:
        vector = embed(assistant.embed_client, assistant.embed_spec, [row["question"]])[0]
    except ModelError as error:
        raise SystemExit(f"ModelError: {error}") from None
    with engine.connect() as connection:
        found = find_chunks(connection, assistant.embed_spec, vector, audiences(reader), least=assistant.MIN_SCORE)
    kept = assistant.fit(found)
    print("question:", row["question"])
    print(f"found: {len(found)} chunks, in the prompt: {len(kept)}")
    for number, chunk in enumerate(kept, start=1):
        print(f"--- source {number}, document {chunk['document_id']}")
        print(chunk["content"])


if __name__ == "__main__":
    main()
