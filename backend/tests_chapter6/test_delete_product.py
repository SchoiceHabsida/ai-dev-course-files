from sqlalchemy.orm import Session

from database import engine
from helpers import add_user, count_products
from models import Product


def add_lamp():
    with Session(engine) as session:
        session.add(Product(name="Desk Lamp", category="Office", price=24.5, stock=3))
        session.commit()


def test_delete_product_with_no_token(client):
    add_lamp()

    response = client.delete("/products/1")

    assert response.status_code == 401
    assert count_products() == 1


def test_delete_product_as_member(client):
    add_lamp()
    member = add_user("member@example.com")

    response = client.delete("/products/1", headers=member)

    assert response.status_code == 403
    assert count_products() == 1


def test_delete_product_as_admin(client):
    add_lamp()
    admin = add_user("admin@example.com", role="admin")

    response = client.delete("/products/1", headers=admin)

    assert response.status_code == 204
    assert count_products() == 0
