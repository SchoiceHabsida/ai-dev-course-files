import os

from dotenv import load_dotenv

load_dotenv()
if not os.getenv("TEST_DATABASE_URL"):
    raise RuntimeError("TEST_DATABASE_URL is missing. Add it to the file .env")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["SECRET_KEY"] = "a-key-for-the-tests-only-0123456789abcdef"
os.environ["LLM_MODE"] = "practice"
os.environ["SIGNUP_OPEN"] = "true"
os.environ["DAILY_MODEL_REQUESTS"] = "50"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

import assistant
import cache
import docs
import limits
from database import engine
from main import app


def check_database(session):
    name = session.scalar(text("SELECT current_database()"))
    if name != "store_test":
        raise RuntimeError("The tests must use the database store_test")


with Session(engine) as session:
    check_database(session)


def no_model(*values, **options):
    raise AssertionError("A test must not call a model. Use a fake.")


@pytest.fixture(autouse=True)
def block_model(monkeypatch):
    monkeypatch.setattr(assistant, "ask", no_model)
    monkeypatch.setattr(assistant, "ask_tools", no_model)
    monkeypatch.setattr(assistant, "embed", no_model)


DOCUMENTS = """
    CREATE TABLE IF NOT EXISTS documents (
        id SERIAL PRIMARY KEY,
        title TEXT NOT NULL,
        content TEXT NOT NULL,
        source TEXT,
        metadata JSONB NOT NULL DEFAULT '{}'
    )
"""


@pytest.fixture
def client():
    with engine.begin() as connection:
        check_database(connection)
        connection.execute(text(DOCUMENTS))
        docs.make_table(connection)
        cache.make_cache_table(connection)
        limits.make_usage_table(connection)
        connection.execute(text("TRUNCATE model_usage, answer_cache, document_chunks, documents, orders, products, users RESTART IDENTITY"))
    return TestClient(app)
