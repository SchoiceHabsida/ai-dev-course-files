import json
import sys
from pathlib import Path

from sqlalchemy import text

from database import engine
from target import confirm

FOLDER = Path("my_docs")
AUDIENCES = ("public", "staff")
MARK = "load_folder.py"
NEAR = text("""
    SELECT id, source, title, content, metadata ->> 'audience' AS audience, metadata ->> 'importer' AS importer
    FROM documents WHERE starts_with(source, 'my_docs/') ORDER BY id
""")
ADD = text("INSERT INTO documents (title, content, source, metadata) VALUES (:title, :content, :source, CAST(:metadata AS jsonb))")
CHANGE = text("""
    UPDATE documents SET title = :title, content = :content,
        metadata = COALESCE(metadata, '{}'::jsonb) || CAST(:metadata AS jsonb)
    WHERE id = :id
""")
DROP_CHUNKS = text("DELETE FROM document_chunks WHERE document_id = ANY(:ids)")
REMOVE = text("DELETE FROM documents WHERE id = ANY(:ids)")


def read_files():
    files = {}
    for audience in AUDIENCES:
        for path in sorted((FOLDER / audience).glob("*.txt")):
            title, _, content = path.read_text(encoding="utf-8").strip().partition("\n")
            if not title.strip() or not content.strip():
                raise SystemExit(f"{path}: the first line is the title, and the text comes after it. Nothing was saved.")
            files[f"{FOLDER}/{audience}/{path.name}"] = {"title": title.strip(), "content": content.strip(), "audience": audience}
    return files


def show(rows):
    for row in rows:
        print(f"  id {row.id}  {row.audience or 'no audience':11} {row.source}")


def main():
    if sys.argv[1:] not in ([], ["--remove"]):
        raise SystemExit("Use: python load_folder.py [--remove]")
    files = read_files()
    if not files:
        raise SystemExit(f"No .txt file in {FOLDER}/public or {FOLDER}/staff. Nothing was saved.")
    confirm()
    counts = {"added": 0, "changed": 0, "the same": 0, "removed": 0}
    with engine.begin() as connection:
        rows = connection.execute(NEAR).all()
        other = [row for row in rows if row.importer != MARK]
        if other:
            print("This script did not add these rows:")
            show(other)
            raise SystemExit("The script changes only its own rows. Ask your mentor. Nothing was saved.")
        sources = [row.source for row in rows]
        if len(set(sources)) < len(sources):
            raise SystemExit("Two rows have the same source. Ask your mentor. Nothing was saved.")
        gone = [row for row in rows if row.source not in files]
        if gone and sys.argv[1:] != ["--remove"]:
            print("These rows have no file now. They stay in the database, and the assistant still uses them:")
            show(gone)
            raise SystemExit("If you moved or deleted these files, run: python load_folder.py --remove. Nothing was saved.")
        if gone:
            print("Removed rows:")
            show(gone)
        connection.execute(REMOVE, {"ids": [row.id for row in gone]})
        counts["removed"] = len(gone)
        old = {row.source: row for row in rows}
        for source, file in files.items():
            values = file | {"source": source, "metadata": json.dumps({"audience": file["audience"], "importer": MARK})}
            row = old.get(source)
            if row is None:
                connection.execute(ADD, values)
                counts["added"] += 1
            elif (row.title, row.content, row.audience) != (file["title"], file["content"], file["audience"]):
                connection.execute(CHANGE, values | {"id": row.id})
                connection.execute(DROP_CHUNKS, {"ids": [row.id]})
                counts["changed"] += 1
            else:
                counts["the same"] += 1
    print(counts)
    print("Now run: python index_docs.py")


if __name__ == "__main__":
    main()
