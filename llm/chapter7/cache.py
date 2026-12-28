import hashlib
import json
from urllib.parse import urlsplit

from sqlalchemy import text

import assistant
import docs
from database import engine

VERSION = 1
CREATE = text("""
    CREATE TABLE IF NOT EXISTS public.answer_cache (
        key TEXT PRIMARY KEY,
        stamp TEXT NOT NULL,
        result JSONB NOT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT now()
    )
""")
STAMP_SQL = """md5(
        (SELECT COALESCE(string_agg(
            id || ':' || COALESCE(metadata ->> 'audience', 'public') || ':' || md5(title || content), ',' ORDER BY id), '')
         FROM documents)
        || '/' ||
        (SELECT COALESCE(string_agg(id || ':' || document_id || ':' || audience || ':' || md5(content), ',' ORDER BY id), '')
         FROM public.document_chunks WHERE host = :host AND model = :model)
    )"""
STAMP = text("SELECT " + STAMP_SQL)
HIT = text(f"""
    SELECT c.result FROM public.answer_cache AS c
    WHERE c.key = :key
      AND c.stamp = {STAMP_SQL}
      AND NOT EXISTS (
          SELECT 1 FROM jsonb_array_elements(c.result -> 'sources') AS cited(item)
          LEFT JOIN documents AS d ON d.id = CAST(cited.item ->> 'document_id' AS integer)
          WHERE d.id IS NULL OR COALESCE(d.metadata ->> 'audience', 'public') <> ALL(:audiences)
      )
""")
SAVE = text("""
    INSERT INTO public.answer_cache (key, stamp, result) VALUES (:key, :stamp, CAST(:result AS jsonb))
    ON CONFLICT (key) DO UPDATE SET stamp = EXCLUDED.stamp, result = EXCLUDED.result, created_at = now()
""")


def make_cache_table(connection):
    connection.execute(CREATE)


def cache_key(allowed, question):
    spec = assistant.embed_spec
    parts = [
        VERSION,
        question,
        sorted(allowed),
        urlsplit(str(assistant.client.base_url)).hostname,
        assistant.model,
        spec["host"],
        spec["model"],
        spec["size"],
        assistant.MIN_SCORE,
        assistant.MAX_SOURCE_CHARS,
        assistant.DOCS_INSTRUCTIONS,
    ]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def cached_answer(user, question):
    question = " ".join(question.split())
    allowed = docs.audiences(user)
    key = cache_key(allowed, question)
    place = {"host": assistant.embed_spec["host"], "model": assistant.embed_spec["model"]}
    with engine.connect() as connection:
        saved = connection.execute(HIT, place | {"key": key, "audiences": allowed}).scalar()
        if saved is not None:
            print("cache: hit")
            return saved
        stamp = connection.execute(STAMP, place).scalar()
    print("cache: miss")
    result = assistant.answer_from_docs(user, question)
    with engine.begin() as connection:
        connection.execute(SAVE, {"key": key, "stamp": stamp, "result": json.dumps(result)})
    return result
