import json

from sqlalchemy import text

from database import engine
from llm import ModelError, connect_embed, embed

QUESTION = "When do I get my money back?"
KINDS = text("SELECT DISTINCT host, model, vector_dims(embedding) AS size FROM public.doc_chunks")
QUERY = text("""
    SELECT d.id, d.title, 1 - (c.embedding <=> CAST(:vector AS vector)) AS score
    FROM public.doc_chunks c
    JOIN documents d ON d.id = c.document_id
    ORDER BY c.embedding <=> CAST(:vector AS vector), d.id
    LIMIT 3
""")


def main(real=False):
    client, spec = connect_embed(real)
    with engine.connect() as connection:
        kinds = connection.execute(KINDS).all()
    if len(kinds) != 1 or (kinds[0].host, kinds[0].model) != (spec["host"], spec["model"]) or spec["size"] not in (None, kinds[0].size):
        print("Stopped with no request: the table doc_chunks does not have vectors of these settings.")
        print("Run vector_table.py with the same last line as this file.")
        return
    print("question:", QUESTION)
    try:
        vector = embed(client, spec, [QUESTION])[0]
    except ModelError as error:
        print("ModelError:", error)
        return
    if len(vector) != kinds[0].size:
        print(f"Stopped: the model gave {len(vector)} numbers, and the table has {kinds[0].size}.")
        return
    with engine.connect() as connection:
        rows = connection.execute(QUERY, {"vector": json.dumps(vector)}).all()
    for row in rows:
        print(f"  {row.score:.3f}  {row.id:>2}  {row.title}")


if __name__ == "__main__":
    main()
