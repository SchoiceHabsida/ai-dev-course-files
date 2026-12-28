import json

from sqlalchemy import text

from database import engine
from vectors import read

MARK = "made by vector_table.py"
OWNER = text("SELECT to_regclass('public.doc_chunks') IS NOT NULL, obj_description(to_regclass('public.doc_chunks'), 'pg_class')")
INSERT = text("""
    INSERT INTO public.doc_chunks (document_id, chunk_no, content, host, model, embedding)
    VALUES (:id, 0, :content, :host, :model, CAST(:vector AS vector))
""")


def main(real=False):
    saved = read("doc_vectors_real.json" if real else "doc_vectors.json")
    size = len(saved["items"][0]["vector"])
    with engine.begin() as connection:
        database = connection.execute(text("SELECT current_database()")).scalar()
        print(f"database: {database}, table: public.doc_chunks, rows to write: {len(saved['items'])}")
        rows = connection.execute(text("SELECT id, title, content FROM documents")).all()
        if {row.id: f"{row.title}\n{row.content}" for row in rows} != {item["id"]: item["text"] for item in saved["items"]}:
            raise SystemExit("The documents changed after embed_docs.py. Run embed_docs.py again. The table was not changed")
        exists, mark = connection.execute(OWNER).one()
        if exists and mark != MARK:
            raise SystemExit("A table doc_chunks exists, and this script did not make it. The script does not change it")
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        if exists:
            connection.execute(text("DROP TABLE public.doc_chunks"))
        connection.execute(text(f"""
            CREATE TABLE public.doc_chunks (
                id SERIAL PRIMARY KEY,
                document_id INTEGER NOT NULL REFERENCES documents (id),
                chunk_no INTEGER NOT NULL,
                content TEXT NOT NULL,
                host TEXT NOT NULL,
                model TEXT NOT NULL,
                embedding vector({size}) NOT NULL,
                UNIQUE (document_id, chunk_no)
            )
        """))
        connection.execute(text(f"COMMENT ON TABLE public.doc_chunks IS '{MARK}'"))
        for item in saved["items"]:
            values = {"id": item["id"], "content": item["text"], "host": saved["host"], "model": saved["model"]}
            connection.execute(INSERT, values | {"vector": json.dumps(item["vector"])})
        total = connection.execute(text("SELECT count(*) FROM public.doc_chunks")).scalar()
        if total != len(saved["items"]):
            raise SystemExit("The number of rows is wrong. The table was not changed")
    print("doc_chunks:", total, "rows, vectors of", size, "numbers, model", saved["model"])


if __name__ == "__main__":
    main()
