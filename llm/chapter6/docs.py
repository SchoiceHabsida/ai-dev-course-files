import json

from sqlalchemy import text

SIZE = 60
OVERLAP = 15
BATCH = 50

TABLE_COLUMNS = {"id", "document_id", "chunk_no", "content", "audience", "host", "model", "embedding"}

COLUMNS = text("SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'document_chunks'")
CREATE = text("""
    CREATE TABLE IF NOT EXISTS public.document_chunks (
        id SERIAL PRIMARY KEY,
        document_id INTEGER NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
        chunk_no INTEGER NOT NULL,
        content TEXT NOT NULL,
        audience TEXT NOT NULL,
        host TEXT NOT NULL,
        model TEXT NOT NULL,
        embedding vector NOT NULL,
        UNIQUE (document_id, chunk_no, host, model)
    )
""")
DOCUMENTS = text("SELECT id, title, content, COALESCE(metadata ->> 'audience', 'public') AS audience FROM documents ORDER BY id")
STORED = text("""
    SELECT id, document_id, chunk_no, content, audience, vector_dims(embedding) AS size
    FROM public.document_chunks WHERE host = :host AND model = :model
""")
INSERT = text("""
    INSERT INTO public.document_chunks (document_id, chunk_no, content, audience, host, model, embedding)
    VALUES (:document_id, :chunk_no, :content, :audience, :host, :model, CAST(:vector AS vector))
""")
COUNT = text("SELECT count(*) FROM public.document_chunks WHERE host = :host AND model = :model")


def chunk_text(text, size=SIZE, overlap=OVERLAP):
    if size < 1 or not 0 <= overlap < size:
        raise ValueError("size must be 1 or more, and overlap from 0 to size - 1")
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        chunks.append(" ".join(words[start:start + size]))
        if start + size >= len(words):
            break
        start += size - overlap
    return chunks


def make_table(connection):
    connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    connection.execute(CREATE)
    if set(connection.execute(COLUMNS).scalars()) != TABLE_COLUMNS:
        raise SystemExit("A table document_chunks with other columns exists. The script does not change it")


def embed_all(embed_texts, items):
    vectors = []
    for start in range(0, len(items), BATCH):
        batch = [content for key, (content, audience) in items[start:start + BATCH]]
        got = embed_texts(batch)
        if len(got) != len(batch):
            raise ValueError("the number of vectors is not the number of texts")
        vectors += got
    return vectors


def index_documents(connection, spec, embed_texts):
    same = {"host": spec["host"], "model": spec["model"]}
    wanted = {}
    for row in connection.execute(DOCUMENTS):
        for number, chunk in enumerate(chunk_text(row.content)):
            wanted[(row.id, number)] = (f"{row.title}\n{chunk}", row.audience)
    if not wanted:
        raise SystemExit("The table documents has no text. The index was not changed")
    expected = len(wanted)
    old = []
    kept = []
    for row in connection.execute(STORED, same):
        key = (row.document_id, row.chunk_no)
        if wanted.get(key) == (row.content, row.audience):
            kept.append((row.id, row.size, key, wanted.pop(key)))
        else:
            old.append(row.id)
    new = list(wanted.items())
    vectors = embed_all(embed_texts, new)
    size = spec["size"] or (len(vectors[0]) if vectors else None)
    again = [(row_id, key, value) for row_id, row_size, key, value in kept if size and row_size != size]
    old += [row_id for row_id, key, value in again]
    vectors += embed_all(embed_texts, [(key, value) for row_id, key, value in again])
    new += [(key, value) for row_id, key, value in again]
    if any(len(vector) != size for vector in vectors):
        raise ValueError("the model gave vectors of two sizes")
    if old:
        connection.execute(text("DELETE FROM public.document_chunks WHERE id = ANY(:ids)"), {"ids": old})
    for ((document_id, chunk_no), (content, audience)), vector in zip(new, vectors, strict=True):
        values = {"document_id": document_id, "chunk_no": chunk_no, "content": content, "audience": audience}
        connection.execute(INSERT, values | same | {"vector": json.dumps(vector)})
    total = connection.execute(COUNT, same).scalar()
    if total != expected:
        raise ValueError("the table does not have one row for each chunk")
    return {"chunks": total, "embedded": len(new), "deleted": len(old), "requests": -(-len(wanted) // BATCH) + -(-len(again) // BATCH)}


FIND = text("""
    SELECT c.id, c.document_id, d.title, c.content, 1 - (c.embedding <=> CAST(:vector AS vector)) AS score
    FROM public.document_chunks c
    JOIN documents d ON d.id = c.document_id
    WHERE c.host = :host AND c.model = :model AND vector_dims(c.embedding) = :size
        AND c.audience = ANY(:audiences)
        AND c.audience = COALESCE(d.metadata ->> 'audience', 'public')
    ORDER BY c.embedding <=> CAST(:vector AS vector), c.id
    LIMIT :k
""")


def audiences(user):
    return ["public", "staff"] if user.role == "admin" else ["public"]


def find_chunks(connection, spec, vector, allowed, k=4, least=-1):
    values = {"host": spec["host"], "model": spec["model"], "audiences": allowed, "size": len(vector), "k": k}
    rows = connection.execute(FIND, values | {"vector": json.dumps(vector)}).all()
    return [row._asdict() for row in rows if row.score >= least]
