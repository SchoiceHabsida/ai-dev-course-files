import json
from pathlib import Path

from sqlalchemy import text

ROLES = ("member", "admin")


def is_ids(value):
    return type(value) is list and all(type(one) is int and one > 0 for one in value)


def row_problem(row, seen):
    if type(row.get("id")) is not str or row["id"] in seen:
        return "the id is missing, or it is there two times"
    if type(row.get("question")) is not str or not row["question"].strip():
        return "the question is missing"
    if row.get("role") not in ROLES:
        return "the role must be member or admin"
    if not is_ids(row.get("documents")) or not is_ids(row.get("forbidden", [])):
        return "documents and forbidden must be lists of document ids"
    if set(row["documents"]) & set(row.get("forbidden", [])):
        return "one document is expected and forbidden"
    if "fact" in row and (type(row["fact"]) is not str or not row["fact"].strip()):
        return "the fact is empty"
    return None


def load_questions(name="questions.json"):
    rows = json.loads(Path(name).read_text(encoding="utf-8"))
    seen = set()
    for row in rows:
        problem = row_problem(row, seen)
        if problem:
            raise SystemExit(f"{name}, row {row.get('id')!r}: {problem}")
        seen.add(row["id"])
    return rows


def missing_documents(connection, rows):
    ids = sorted({one for row in rows for one in row["documents"] + row.get("forbidden", [])})
    found = connection.execute(text("SELECT id FROM documents WHERE id = ANY(:ids)"), {"ids": ids}).scalars().all()
    return sorted(set(ids) - set(found))


def search_checks(row, found):
    failed = []
    if row["documents"] and not set(row["documents"]) & set(found):
        failed.append("no expected document")
    if set(row.get("forbidden", [])) & set(found):
        failed.append("a forbidden document")
    return failed


def answer_checks(row, result):
    failed = []
    sources = [source["document_id"] for source in result["sources"]]
    if set(row.get("forbidden", [])) & set(sources):
        failed.append("a forbidden source")
    if not row["documents"]:
        if sources or result["answer"] != "I do not know.":
            failed.append("an answer where none is expected")
        return failed
    if not sources:
        failed.append("no answer")
        return failed
    if not set(sources) <= set(row["documents"]):
        failed.append("a source that is not expected")
    if "fact" in row and row["fact"].lower() not in result["answer"].lower():
        failed.append("the fact is missing")
    return failed
