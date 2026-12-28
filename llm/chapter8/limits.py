import os

from dotenv import load_dotenv
from fastapi import HTTPException
from sqlalchemy import text

from database import engine

load_dotenv()

SIGNUP_OPEN = os.getenv("SIGNUP_OPEN", "true").lower() == "true"
DAILY_LIMIT = int(os.getenv("DAILY_MODEL_REQUESTS", "50"))
CREATE = text("""
    CREATE TABLE IF NOT EXISTS public.model_usage (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        day DATE NOT NULL DEFAULT CURRENT_DATE,
        requests INTEGER NOT NULL,
        PRIMARY KEY (user_id, day)
    )
""")
COUNT = text("""
    INSERT INTO public.model_usage (user_id, requests) VALUES (:user_id, 1)
    ON CONFLICT (user_id, day) DO UPDATE SET requests = model_usage.requests + 1
    WHERE model_usage.requests < :limit
    RETURNING requests
""")


def make_usage_table(connection):
    connection.execute(CREATE)


def check_signup():
    if not SIGNUP_OPEN:
        raise HTTPException(status_code=403, detail="Registration is closed")


def count_request(user_id):
    counted = None
    if DAILY_LIMIT > 0:
        with engine.begin() as connection:
            counted = connection.execute(COUNT, {"user_id": user_id, "limit": DAILY_LIMIT}).scalar()
    if counted is None:
        raise HTTPException(status_code=429, detail="You reached the limit of questions for today")
