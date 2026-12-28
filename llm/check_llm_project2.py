import ast
import json
import os
import subprocess
import sys

results = []
UNIQUE = "zebra-7391"
ANSWER = "check-answer-5512"
SECRET = "secret-text-123"
QUESTION = "When does my refund come?"
TABLES = "SELECT md5(coalesce(string_agg(t::text, ',' ORDER BY id), '')) FROM {} t"
DOCUMENTS = """
    CREATE TABLE IF NOT EXISTS documents (
        id SERIAL PRIMARY KEY,
        title TEXT NOT NULL,
        content TEXT NOT NULL,
        source TEXT,
        metadata JSONB NOT NULL DEFAULT '{}'
    )
"""
SEED = [
    ("Refund timing", "A refund takes five business days.", {"audience": "public"}),
    ("Warranty", "The warranty is one year.", {}),
    ("Staff guide", f"A refund above 500 dollars needs {UNIQUE}.", {"audience": "staff"}),
]


def weak_tests(name):
    try:
        with open(name, encoding="utf-8") as file:
            tree = ast.parse(file.read())
    except (OSError, SyntaxError):
        return ["the file does not load"]
    weak = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            parts = list(ast.walk(node))
            real = any(isinstance(part, ast.Assert) and not isinstance(part.test, ast.Constant) for part in parts)
            real = real or any(isinstance(part, ast.Attribute) and part.attr == "raises" for part in parts)
            if not real or not any(isinstance(part, ast.Call) for part in parts):
                weak.append(node.name)
    return weak


def check(name, passed, detail=""):
    results.append(bool(passed))
    print("PASS" if passed else "FAIL", "-", name)
    if not passed and detail:
        print("      ", detail)


def stop(text):
    print("STOP:", text)
    sys.exit(1)


def reply(answer, *sources):
    return json.dumps({"answer": answer, "sources": list(sources)})


class CheckFake:
    def __init__(self, *answers, embed_error=None):
        self.answers = list(answers)
        self.embed_error = embed_error
        self.calls = []
        self.embedded = []
        self.asked = []

    def ask(self, client, model, messages, response_format=None):
        self.calls.append([dict(message) for message in messages])
        if not self.answers:
            raise AssertionError("The check gave the fake no more answers")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def embed(self, client, spec, texts):
        self.embedded.append(list(texts))
        if self.embed_error:
            raise self.embed_error
        vectors = []
        for one in texts:
            hits = [1.0 if word in one.lower() else 0.0 for word in ("refund", "warranty")]
            vectors.append(hits + [0.0 if any(hits) else 1.0])
        return vectors


def main():
    from dotenv import load_dotenv

    load_dotenv()
    if not os.getenv("TEST_DATABASE_URL"):
        stop("TEST_DATABASE_URL is missing in .env. The check uses the test database of your tests.")
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
    os.environ["LLM_MODE"] = "practice"

    from sqlalchemy import create_engine, text

    try:
        with create_engine(os.environ["TEST_DATABASE_URL"]).connect() as connection:
            name = connection.execute(text("SELECT current_database()")).scalar()
    except Exception as error:
        stop(f"No connection to the test database ({type(error).__name__}). Does the container pg run?")
    if name != "store_test":
        stop("TEST_DATABASE_URL must point to the database store_test. The check did not write.")

    from fastapi.testclient import TestClient

    import assistant
    import docs
    from auth import make_token
    from database import engine
    from llm import ModelError
    from main import app

    def database(sql, **values):
        with engine.begin() as connection:
            result = connection.execute(text(sql), values)
            return result.scalar() if result.returns_rows else None

    def state():
        return [database(TABLES.format(table)) for table in ("users", "documents", "document_chunks")]

    if database("SELECT current_database()") != "store_test":
        stop("The app does not use the database store_test. The check did not write.")

    seeder = CheckFake()
    with engine.begin() as connection:
        connection.execute(text(DOCUMENTS))
        docs.make_table(connection)
        usage = ", model_usage" if connection.execute(text("SELECT to_regclass('public.model_usage') IS NOT NULL")).scalar() else ""
        connection.execute(text(f"TRUNCATE document_chunks, documents, orders, products, users{usage} RESTART IDENTITY"))
        for title, content, metadata in SEED:
            values = {"title": title, "content": content, "metadata": json.dumps(metadata)}
            connection.execute(text("INSERT INTO documents (title, content, metadata) VALUES (:title, :content, CAST(:metadata AS jsonb))"), values)
        for email, role in (("member@example.com", "member"), ("admin@example.com", "admin")):
            connection.execute(text("INSERT INTO users (email, full_name, hashed_password, role) VALUES (:email, 'Check User', 'no password', :role)"), {"email": email, "role": role})
        docs.index_documents(connection, assistant.embed_spec, lambda texts: seeder.embed(None, None, texts))
    member = {"Authorization": f"Bearer {make_token(1)}"}
    admin = {"Authorization": f"Bearer {make_token(2)}"}
    client = TestClient(app, raise_server_exceptions=False)
    before = state()

    def call(method, path, headers, body, *answers, embed_error=None):
        fake = CheckFake(*answers, embed_error=embed_error)
        saved = assistant.ask, assistant.embed, assistant.answer_from_docs
        original = assistant.answer_from_docs

        def recorder(user, question):
            fake.asked.append((getattr(user, "id", None), question))
            return original(user, question)

        assistant.ask, assistant.embed, assistant.answer_from_docs = fake.ask, fake.embed, recorder
        try:
            response = client.request(method, path, json=body, headers=headers)
        finally:
            assistant.ask, assistant.embed, assistant.answer_from_docs = saved
        try:
            data = response.json()
        except ValueError:
            data = None
        return response.status_code, data, fake

    def got(status, data, fake):
        return f"status {status}, body {str(data)[:120]}, embedding calls {len(fake.embedded)}, chat calls {len(fake.calls)}"

    def quiet(fake):
        return fake.embedded == [] and fake.calls == [] and fake.asked == []

    gets = []

    def get(path, headers):
        status, data, fake = call("GET", path, headers, None)
        gets.append(quiet(fake))
        return status, data, fake

    print("FR-1 The answer")
    good = {"answer": ANSWER, "sources": [{"document_id": 1, "title": "Refund timing"}]}
    status, data, fake = call("POST", "/ask", member, {"question": QUESTION}, reply(ANSWER, 1))
    check("a member gets 200 with the answer and the source", (status, data) == (200, good), got(status, data, fake))
    check("the question is embedded one time", fake.embedded == [[QUESTION]], str(fake.embedded)[:120])
    check("the chat model gets one request", len(fake.calls) == 1, got(status, data, fake))
    check("the endpoint calls assistant.answer_from_docs one time, with the user and the question", fake.asked == [(1, QUESTION)], str(fake.asked)[:120])
    check("the request has the text of the public document", "A refund takes five business days." in str(fake.calls))
    member_sources = data.get("sources", []) if type(data) is dict else []
    status, data, fake = call("POST", "/ask", member, {"question": "How do I make coffee?"}, reply(ANSWER, 1))
    check("a question with no near document gives I do not know, with no chat request", (status, data, len(fake.calls)) == (200, {"answer": "I do not know.", "sources": []}, 0), got(status, data, fake))
    status, data, fake = call("POST", "/ask", member, {"question": QUESTION}, reply(ANSWER))
    check("an answer with no source gives I do not know", (status, data) == (200, {"answer": "I do not know.", "sources": []}), got(status, data, fake))

    print("FR-2 The login")
    status, data, fake = call("POST", "/ask", {}, {"question": QUESTION}, reply(ANSWER, 1))
    check("no token gets 401 and no call", status == 401 and quiet(fake), got(status, data, fake))
    status, data, fake = call("POST", "/ask", {"Authorization": "Bearer wrong"}, {"question": QUESTION}, reply(ANSWER, 1))
    check("a wrong token gets 401 and no call", status == 401 and quiet(fake), got(status, data, fake))

    print("FR-3 The input")
    for what, body in (("a missing field", {}), ("an empty question", {"question": ""}), ("a question of white space", {"question": "   "}), ("a question of 501 characters", {"question": "x" * 501}), ("a question that is a number", {"question": 5})):
        status, data, fake = call("POST", "/ask", member, body, reply(ANSWER, 1))
        check(f"{what} gets 422 and no call", status == 422 and quiet(fake), got(status, data, fake))
    status, data, fake = call("POST", "/ask", member, {"question": "x" * 493 + " refund"}, reply(ANSWER, 1))
    check("a question of 500 characters gets 200", status == 200, got(status, data, fake))
    status, data, fake = call("POST", "/ask", member, {"question": "x"}, reply(ANSWER, 1))
    check("a question of 1 character gets 200", status == 200, got(status, data, fake))
    status, data, fake = call("POST", "/ask", member, {"question": f"  {QUESTION}  "}, reply(ANSWER, 1))
    check("the question goes out with no spaces around it", fake.asked == [(1, QUESTION)] and fake.embedded == [[QUESTION]] and f"<question>{QUESTION}</question>" in str(fake.calls), str(fake.embedded)[:120])

    print("FR-4 The reader")
    status, data, fake = call("POST", "/ask", member, {"question": QUESTION}, reply(ANSWER, 1))
    check("the request of a member has no text of a staff document", status == 200 and UNIQUE not in str(fake.calls), got(status, data, fake))
    status, data, fake = call("POST", "/ask", admin, {"question": QUESTION}, reply(ANSWER, 1, 2))
    titles = sorted(source.get("title", "") for source in data.get("sources", [])) if type(data) is dict and status == 200 else []
    check("the request of an admin has the staff document", UNIQUE in str(fake.calls), got(status, data, fake))
    check("an admin gets both sources", titles == ["Refund timing", "Staff guide"], got(status, data, fake))
    admin_sources = data.get("sources", []) if type(data) is dict and status == 200 else []
    status, data, fake = call("POST", "/ask", member, {"question": QUESTION}, reply(ANSWER, 1))
    check("a member after an admin still gets no staff text", status == 200 and UNIQUE not in str(fake.calls), got(status, data, fake))

    print("FR-5 The errors")
    details = []
    for what, answer in (("a source that the model did not get", reply(ANSWER, 2)), ("an answer that is not JSON", ANSWER), ("an answer with one more field", json.dumps({"answer": ANSWER, "sources": [1], "note": "x"}))):
        status, data, fake = call("POST", "/ask", member, {"question": QUESTION}, answer)
        details.append(data.get("detail") if type(data) is dict else None)
        check(f"{what} gets 502", status == 502 and ANSWER not in str(data), got(status, data, fake))
    check("502 has one fixed detail text", len(set(details)) == 1 and type(details[0]) is str, str(details)[:160])
    details = []
    status, data, fake = call("POST", "/ask", member, {"question": QUESTION}, reply(ANSWER, 1), embed_error=ModelError(SECRET))
    details.append(data.get("detail") if type(data) is dict else None)
    check("a failed embedding gets 503 and no chat request", status == 503 and fake.calls == [] and SECRET not in str(data), got(status, data, fake))
    status, data, fake = call("POST", "/ask", member, {"question": QUESTION}, ModelError("another-" + SECRET))
    details.append(data.get("detail") if type(data) is dict else None)
    check("a failed chat request gets 503 after one call", status == 503 and len(fake.calls) == 1 and SECRET not in str(data), got(status, data, fake))
    check("503 has one fixed detail text", len(set(details)) == 1 and type(details[0]) is str, str(details)[:160])

    print("FR-6 The documents")
    status, data, fake = get("/documents/1", member)
    check("a member reads a public document", (status, data) == (200, {"id": 1, "title": "Refund timing", "content": "A refund takes five business days."}), got(status, data, fake))
    status, data, fake = get("/documents/2", member)
    check("a member reads a document with no audience", (status, data) == (200, {"id": 2, "title": "Warranty", "content": "The warranty is one year."}), got(status, data, fake))
    status, data, fake = get("/documents/3", member)
    missing_status, missing, fake2 = get("/documents/999", member)
    check("a staff document gets 404 for a member", status == 404 and UNIQUE not in str(data), got(status, data, fake))
    check("a staff document and a missing document look the same", (status, data) == (missing_status, missing), f"{status} {data} against {missing_status} {missing}")
    status, data, fake = get("/documents/3", admin)
    check("an admin reads a staff document", (status, data) == (200, {"id": 3, "title": "Staff guide", "content": SEED[2][1]}), got(status, data, fake))
    status, data, fake = get("/documents/1", {})
    check("no token gets 401", status == 401, got(status, data, fake))

    def opens(sources, headers):
        if not sources:
            return False
        for source in sources:
            status, data, fake = get(f"/documents/{source.get('document_id')}", headers)
            if status != 200 or type(data) is not dict or data.get("title") != source.get("title"):
                return False
        return True

    check("FR-7 a member can open each source of the answer", opens(member_sources, member))
    check("FR-7 an admin can open each source of the answer", opens(admin_sources, admin))
    check("no GET /documents request called a model", all(gets), f"{gets.count(False)} of {len(gets)} requests called one")

    print("FR-8 No data is saved")
    check("users, documents and document_chunks did not change", state() == before)

    print("Your tests")
    run = subprocess.run([sys.executable, "-m", "pytest", "-q"], capture_output=True, text=True)
    last = run.stdout.strip().splitlines()[-1] if run.stdout.strip() else "no output"
    check("FR-9 pytest -q passes, the old tests included", run.returncode == 0, last)
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "test_ask.py"], capture_output=True, text=True)
    last = run.stdout.strip().splitlines()[-1] if run.stdout.strip() else "no output"
    passed = int(last.split(" passed")[0].split()[-1]) if run.returncode == 0 and " passed" in last else 0
    check("FR-9 test_ask.py has 6 tests or more, and they pass", passed >= 6, last)
    weak = weak_tests("test_ask.py")
    check("FR-9 each test in test_ask.py calls the code and has an assert that can fail", not weak, f"{weak[:3]}" if weak else "")

    print()
    print(f"{sum(results)} of {len(results)} checks passed")
    if not all(results):
        sys.exit(1)
    print("PROJECT CHECK PASSED")


if __name__ == "__main__":
    main()
