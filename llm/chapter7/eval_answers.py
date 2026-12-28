import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import text

import assistant
import llm
from database import engine
from docs import audiences
from evals import answer_checks, load_questions
from judge import JUDGE_INSTRUCTIONS, JudgeError, judge
from llm import ModelError

SOURCES = text("""
    SELECT title, content FROM documents
    WHERE id = ANY(:ids) AND COALESCE(metadata ->> 'audience', 'public') = ANY(:audiences)
    ORDER BY id
""")
SOURCE_FAULTS = {"a forbidden source", "a source that is not expected"}


def settings():
    rules = assistant.DOCS_INSTRUCTIONS + JUDGE_INSTRUCTIONS + Path("questions.json").read_text(encoding="utf-8")
    return {
        "mode": assistant.MODE,
        "model": assistant.model,
        "embedding": [assistant.embed_spec["host"], assistant.embed_spec["model"]],
        "least score": assistant.MIN_SCORE,
        "rules": hashlib.md5(rules.encode()).hexdigest(),
    }


def save(path, run):
    spare = path.with_name(path.stem + "_tmp.json")
    spare.write_text(json.dumps(run, indent=1), encoding="utf-8")
    spare.replace(path)


def start(path):
    run = {"settings": settings(), "rows": {}}
    if sys.argv[1:] == ["--resume"]:
        if not path.exists():
            raise SystemExit("There is no saved run. Run with no --resume.")
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["settings"] != run["settings"]:
            raise SystemExit("The saved run has other settings or other questions. Run with no --resume.")
        return saved
    if sys.argv[1:]:
        raise SystemExit("Use: python eval_answers.py [--resume]")
    return run


def complete(entry):
    return "error" in entry or "judge" in entry


def judge_step(reader, row, result):
    if not result["sources"]:
        return {"skipped": "no source"}
    if SOURCE_FAULTS & set(answer_checks(row, result)):
        return {"skipped": "a source failed a check by code"}
    ids = [source["document_id"] for source in result["sources"]]
    with engine.connect() as connection:
        found = connection.execute(SOURCES, {"ids": ids, "audiences": audiences(reader)}).all()
    if len(found) != len(ids):
        return {"skipped": "the reader cannot read a source now"}
    try:
        return judge(assistant.client, assistant.model, row["question"], result["answer"], [f"{one.title}\n{one.content}" for one in found]).model_dump()
    except JudgeError as error:
        return {"error": str(error)}


def line(row, entry):
    if "error" in entry:
        return ["the assistant refused the answer of the model"], ""
    verdict = entry["judge"]
    note = f"judge: {verdict['supported']}" if "supported" in verdict else "the judge failed" if "error" in verdict else ""
    return answer_checks(row, entry["result"]), note


def main():
    rows = load_questions()
    path = Path(f"eval_answers_{assistant.MODE}.json")
    run = start(path)
    reused = sum(complete(entry) for entry in run["rows"].values())
    done = passed = judged = unsupported = broken = 0
    for row in rows:
        entry = run["rows"].setdefault(row["id"], {})
        reader = SimpleNamespace(role=row["role"])
        try:
            if "result" not in entry and "error" not in entry:
                try:
                    entry["result"] = assistant.answer_from_docs(reader, row["question"])
                except assistant.AnswerError as error:
                    entry["error"] = str(error)
                save(path, run)
            if not complete(entry):
                entry["judge"] = judge_step(reader, row, entry["result"])
                save(path, run)
        except ModelError as error:
            print("ModelError:", error)
            print("Stopped: the next requests were not sent.")
            break
        failed, note = line(row, entry)
        done += 1
        passed += not failed
        judged += "supported" in entry.get("judge", {})
        unsupported += entry.get("judge", {}).get("supported") is False
        broken += "error" in entry.get("judge", {})
        print(f"  {'ok  ' if not failed else 'FAIL'}  {row['id']:16} {', '.join(failed)}  {note}")
    print(f"completed: {done} of {len(rows)} ({reused} from the saved run)")
    print(f"passed the checks by code: {passed} of {done}")
    print(f"judged: {judged}, not supported: {unsupported}, the judge failed: {broken}")
    print("calls of this run:", llm.TOTALS)
    if done < len(rows):
        raise SystemExit("The run is not complete. To continue it: python eval_answers.py --resume")


if __name__ == "__main__":
    main()
