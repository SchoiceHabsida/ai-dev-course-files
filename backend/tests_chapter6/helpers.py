from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import make_token
from database import engine
from models import Product, User


def add_user(email, role="member"):
    with Session(engine) as session:
        user = User(email=email, full_name="Test User", hashed_password="no password", role=role)
        session.add(user)
        session.commit()
        return {"Authorization": f"Bearer {make_token(user.id)}"}


def count_products():
    with Session(engine) as session:
        return len(session.scalars(select(Product)).all())
