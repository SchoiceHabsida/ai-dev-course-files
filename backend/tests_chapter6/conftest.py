import os

from dotenv import load_dotenv

load_dotenv()
if not os.getenv("TEST_DATABASE_URL"):
    raise RuntimeError("TEST_DATABASE_URL is missing. Add it to the file .env")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["SECRET_KEY"] = "a-key-for-the-tests-only-0123456789abcdef"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import engine
from main import app


def check_database(session):
    name = session.scalar(text("SELECT current_database()"))
    if name != "store_test":
        raise RuntimeError("The tests must use the database store_test")


with Session(engine) as session:
    check_database(session)


@pytest.fixture
def client():
    with Session(engine) as session:
        check_database(session)
        session.execute(text("TRUNCATE orders, products, users RESTART IDENTITY"))
        session.commit()
    return TestClient(app)
