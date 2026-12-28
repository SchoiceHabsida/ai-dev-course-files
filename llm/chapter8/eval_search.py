import sys
from types import SimpleNamespace

from database import engine
from docs import audiences, find_chunks
from evals import load_questions, missing_documents, search_checks
from llm import ModelError, connect_embed, embed
from llm_settings import min_score

K = 4


def main(real=False, name="questions.json"):
    rows = load_questions(name)
    print("questions:", name, "real:", real)
    with engine.connect() as connection:
        missing = missing_documents(connection, rows)
    if missing:
        raise SystemExit(f"The table documents has no row with the id {missing}. No request was sent.")
    client, spec = connect_embed(real)
    least = min_score(real)
    try:
        vectors = embed(client, spec, [row["question"] for row in rows])
    except ModelError as error:
        raise SystemExit(f"ModelError: {error}") from None
    hits = 0
    expected = 0
    quiet = 0
    leaks = 0
    with engine.connect() as connection:
        for row, vector in zip(rows, vectors, strict=True):
            reader = SimpleNamespace(role=row["role"])
            found = [chunk["document_id"] for chunk in find_chunks(connection, spec, vector, audiences(reader), k=K, least=least)]
            failed = search_checks(row, found)
            leaks += "a forbidden document" in failed
            if row["documents"]:
                expected += 1
                hits += "no expected document" not in failed
            else:
                quiet += not found
            print(f"  {'ok  ' if not failed else 'FAIL'}  {row['id']:16} found {found}  {', '.join(failed)}")
    print(f"k: {K}, least score: {least}")
    print(f"hit rate: {hits} of {expected}" if expected else "hit rate: no question with an expected document")
    print(f"no chunk for a question with no answer: {quiet} of {len(rows) - expected}")
    print(f"questions with a forbidden document: {leaks}")
    if leaks:
        raise SystemExit("Rights fault: a reader got a chunk of a forbidden document.")


if __name__ == "__main__":
    main(name=sys.argv[1] if len(sys.argv) > 1 else "questions.json")
