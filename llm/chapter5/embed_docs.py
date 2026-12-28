import json

from sqlalchemy import text

from database import engine
from llm import ModelError, connect_embed, embed


def main(real=False):
    path = "doc_vectors_real.json" if real else "doc_vectors.json"
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT id, title, content FROM documents ORDER BY id")).all()
    print("documents:", len(rows))
    blank = [row.id for row in rows if not row.title.strip() or not row.content.strip()]
    if not rows or blank:
        print("Stopped with no request: the table is empty, or these ids have no text:", blank)
        return
    texts = [f"{row.title}\n{row.content}" for row in rows]
    client, spec = connect_embed(real)
    try:
        vectors = embed(client, spec, texts)
    except ModelError as error:
        print("ModelError:", error)
        return
    items = [{"id": row.id, "title": row.title, "text": one, "vector": vector} for row, one, vector in zip(rows, texts, vectors)]
    with open(path, "w") as file:
        json.dump({"host": spec["host"], "model": spec["model"], "size": len(vectors[0]), "items": items}, file)
    print("saved:", path, "with", len(items), "vectors of", len(vectors[0]), "numbers")


if __name__ == "__main__":
    main()
