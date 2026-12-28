from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import check_password
from database import engine
from models import Product, User


def test_empty_list(client):
    response = client.get("/products")
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}


def test_list_with_one_product(client):
    with Session(engine) as session:
        session.add(Product(name="Desk Lamp", category="Office", price=24.5, stock=3))
        session.commit()

    response = client.get("/products")

    assert response.status_code == 200
    assert response.json() == {"items": [{"id": 1, "name": "Desk Lamp", "category": "Office", "price": 24.5, "stock": 3}], "total": 1}


def test_unknown_product(client):
    response = client.get("/products/1")
    assert response.status_code == 404
    assert response.json() == {"detail": "Product not found"}


def test_register(client):
    ada = {"email": "Ada@example.com", "full_name": "Ada Lovelace", "password": "correct horse 42"}

    response = client.post("/users", json=ada)

    assert response.status_code == 201
    assert response.json() == {"id": 1, "email": "ada@example.com", "full_name": "Ada Lovelace", "role": "member"}
    with Session(engine) as session:
        users = session.scalars(select(User)).all()
    assert len(users) == 1
    assert users[0].email == "ada@example.com"
    assert users[0].role == "member"
    assert users[0].hashed_password != "correct horse 42"
    assert check_password("correct horse 42", users[0].hashed_password)


def test_register_same_email(client):
    ada = {"email": "ada@example.com", "full_name": "Ada Lovelace", "password": "correct horse 42"}
    other = {"email": "ada@example.com", "full_name": "Other Ada", "password": "another password"}
    first = client.post("/users", json=ada)
    assert first.status_code == 201

    response = client.post("/users", json=other)

    assert response.status_code == 409
    assert response.json() == {"detail": "The email is in use"}
    with Session(engine) as session:
        users = session.scalars(select(User)).all()
    assert len(users) == 1
    assert users[0].full_name == "Ada Lovelace"
    assert check_password("correct horse 42", users[0].hashed_password)
