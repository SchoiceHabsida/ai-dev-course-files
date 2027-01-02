import json
import re
import subprocess
import sys
from pathlib import Path

from evals import load_questions

KEY_NAMES = ("LLM_API_KEY", "LLM_EMBED_API_KEY", "LANGSMITH_API_KEY")
SECRET_NAMES = ("LLM_API_KEY", "LLM_EMBED_API_KEY", "SECRET_KEY", "POSTGRES_PASSWORD", "LANGSMITH_API_KEY")
README_PARTS = ("## Start", "## Documents", "## Evaluation", "## Data that leaves the computer", "## Limits")
results = []
counts = [0, 0]
RECORD_KEYS = {"kind", "model", "seconds", "input_tokens", "output_tokens", "status"}
PRIVATE = re.compile(r"(^|/)(\.env(\.(?!example$)[^/]*)?|eval_answers_[^/]*|secrets\.toml)$")


def check(name, passed, note=""):
    results.append(passed)
    print("PASS" if passed else "FAIL", name, note)


def read(name):
    path = Path(name)
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def rows_of(name):
    try:
        return load_questions(name)
    except (SystemExit, OSError, ValueError, AttributeError, TypeError) as error:
        print("    ", name, "did not load:", error)
        return None


def documents():
    public = sorted(Path("my_docs/public").glob("*.txt"))
    staff = sorted(Path("my_docs/staff").glob("*.txt"))
    check("my_docs/public has 8 or more .txt files", len(public) >= 8, f"({len(public)})")
    check("my_docs/staff has 2 or more .txt files", len(staff) >= 2, f"({len(staff)})")
    short = [str(path) for path in public + staff if len(path.read_text(encoding="utf-8").split()) < 40]
    check("each document has 40 words or more", not short, f"{short[:3]}" if short else "")


def question_sets():
    rows = rows_of("my_questions.json")
    final = rows_of("my_questions_final.json")
    check("my_questions.json loads, with 12 or more rows", rows is not None and len(rows) >= 12)
    check("my_questions_final.json loads, with 4 or more rows", final is not None and len(final) >= 4)
    if rows is None or final is None:
        return
    counts[:] = [len(rows), len(final)]
    check("3 or more rows expect no answer", sum(not row["documents"] for row in rows) >= 3)
    check("5 or more rows have a fact", sum("fact" in row for row in rows) >= 5)
    admin = {row["question"] for row in rows if row["role"] == "admin" and row["documents"]}
    closed = [row for row in rows if row["role"] == "member" and not row["documents"] and row.get("forbidden") and row["question"] in admin]
    check("one question or more is there for an admin with an answer and for a member with none and a forbidden document", bool(closed))
    staff = {number for row in rows + final if row["role"] == "admin" for number in row["documents"] if any(number in other.get("forbidden", []) for other in rows + final)}
    members = [row for row in rows + final if row["role"] == "member"]
    check("each row of a member forbids each staff document of the sets", bool(staff) and all(staff <= set(row.get("forbidden", [])) for row in members))
    pairs = [(row, other) for row in rows if row["role"] == "admin" and row["documents"] for other in closed if other["question"] == row["question"]]
    check("the member row of a pair forbids the documents of its admin row", bool(pairs) and all(set(row["documents"]) <= set(other["forbidden"]) for row, other in pairs))
    shared = {" ".join(row["question"].lower().split()) for row in rows} & {" ".join(row["question"].lower().split()) for row in final}
    check("the final set has no question of the first set", not shared, f"{sorted(shared)[:2]}" if shared else "")
    check("one row or more of the final set expects a document", any(row["documents"] for row in final))


def secrets():
    dockerfile = read("Dockerfile")
    compose = read("compose.yaml")
    check("Dockerfile and compose.yaml exist", bool(dockerfile) and bool(compose))
    bad = [line for line in dockerfile.splitlines() if re.match(r"\s*(ENV|ARG)\b", line) and any(name in line for name in SECRET_NAMES)]
    check("the Dockerfile has no ENV or ARG line with a secret name", not bad)
    check("the Dockerfile does not copy .env", not re.search(r"^\s*(COPY|ADD)\s+(\.\s|.*\.env\b)", dockerfile, re.M))
    literal = []
    for line in compose.splitlines():
        found = re.match(r"""\s*-?\s*["']?([A-Z_]+)["']?\s*[:=]\s*(.*)""", line)
        if found and found.group(1) in SECRET_NAMES and found.group(2).strip().strip("\"'") and "${" not in found.group(2):
            literal.append(found.group(1))
        if found and "://" in found.group(2) and "@" in found.group(2) and "${" not in found.group(2):
            literal.append(found.group(1))
    check("compose.yaml has no secret and no address with a password as a plain value", not literal, f"{literal}" if literal else "")
    ignored = read(".gitignore").splitlines()
    check(".gitignore has .env and eval_answers_*.json", ".env" in ignored and "eval_answers_*.json" in ignored)
    example = read(".env.example")
    filled = [name for name in KEY_NAMES if re.search(rf"^{name}=\S", example, re.M)]
    check(".env.example has LLM_MODE and no value for a key", "LLM_MODE=" in example and not filled, f"{filled}" if filled else "")
    tracked = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True)
    private = [name for name in tracked.stdout.splitlines() if PRIVATE.search(name)]
    note = f"{private[:3]}" if private else "" if tracked.returncode == 0 else "(this folder is not a Git repository)"
    check("Git does not have a .env file, a results file or secrets.toml, and does not add one", tracked.returncode == 0 and not private, note)


def reports():
    readme = read("README.md")
    missing = [part for part in README_PARTS if not re.search(rf"^{re.escape(part)}\s*$", readme, re.M)]
    check("README.md has the five parts", not missing, f"missing: {missing}" if missing else "")
    parts = re.split(r"^## ", read("EVAL.md"), flags=re.M)
    report = {part.partition("\n")[0].strip(): part for part in parts[1:]}
    for title, count in zip(("First set", "Final set"), counts):
        part = report.get(title, "")
        hit = re.search(r"^hit rate: (\d+) of (\d+)\s*$", part, re.M)
        if hit and int(hit.group(1)) > int(hit.group(2)):
            hit = None
        if passed_too_high(part):
            hit = None
        passed = re.search(r"^passed the checks by code: (\d+) of (\d+)\s*$", part, re.M)
        clean = re.search(r"^questions with a forbidden document: 0\s*$", part, re.M)
        check(f"EVAL.md, part '## {title}': a hit rate, and the checks by code for all {count} rows", bool(hit and passed) and int(passed.group(2)) == count)
        check(f"EVAL.md, part '## {title}': 0 questions with a forbidden document", bool(clean))
    check("EVAL.md, part '## One failed row': 60 words or more", len(report.get("One failed row", "").split()) >= 60)
    records, bad = [], 0
    for line in read("CALLS.md").splitlines():
        if "{" not in line:
            continue
        try:
            record = json.loads(line[line.index("{"):])
        except ValueError:
            bad += 1
            continue
        if not isinstance(record, dict) or set(record) != RECORD_KEYS or record["kind"] not in ("chat", "embedding"):
            bad += 1
        else:
            records.append(record)
    check("CALLS.md has 5 or more call records", len(records) >= 5, f"({len(records)})")
    check("each line with a { in CALLS.md is one call record, with the six fields of lesson 7.5", not bad, f"({bad} lines are not a record)" if bad else "")
    kinds = {record["kind"] for record in records if record["status"] == "ok"}
    check("CALLS.md has a chat record and an embedding record with the status ok", kinds == {"chat", "embedding"})


def passed_too_high(part):
    found = re.search(r"^passed the checks by code: (\d+) of (\d+)\s*$", part, re.M)
    return bool(found) and int(found.group(1)) > int(found.group(2))


def tests():
    done = subprocess.run([sys.executable, "-m", "pytest", "-q"], capture_output=True, text=True)
    last = (done.stdout.strip().splitlines() or ["no output"])[-1]
    check("pytest -q passes", done.returncode == 0, f"({last})")


def main():
    documents()
    question_sets()
    secrets()
    reports()
    tests()
    print()
    print(f"{sum(results)} of {len(results)} checks passed")
    if all(results):
        print("PROJECT CHECK PASSED")
    else:
        raise SystemExit("PROJECT CHECK FAILED")


if __name__ == "__main__":
    main()
