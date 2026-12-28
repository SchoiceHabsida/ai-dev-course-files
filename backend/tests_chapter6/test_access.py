from helpers import add_user, count_products

MUG = {"name": "Mug", "category": "Lifestyle", "price": 7.5}


def test_create_product_with_no_token(client):
    response = client.post("/products", json=MUG)
    assert response.status_code == 401
    assert response.json() == {"detail": "Not logged in"}
    assert count_products() == 0


def test_create_product_as_member(client):
    member = add_user("member@example.com")

    response = client.post("/products", json=MUG, headers=member)

    assert response.status_code == 403
    assert response.json() == {"detail": "Admins only"}
    assert count_products() == 0


def test_create_product_as_customer(client):
    customer = add_user("customer@example.com", role="customer")

    response = client.post("/products", json=MUG, headers=customer)

    assert response.status_code == 403
    assert count_products() == 0


def test_create_product_as_admin(client):
    admin = add_user("admin@example.com", role="admin")

    response = client.post("/products", json=MUG, headers=admin)

    assert response.status_code == 201
    assert response.json() == {"id": 1, "name": "Mug", "category": "Lifestyle", "price": 7.5, "stock": 0}
    assert count_products() == 1


def test_member_reads_own_account(client):
    member = add_user("member@example.com")

    response = client.get("/users/1", headers=member)

    assert response.status_code == 200
    assert response.json() == {"id": 1, "email": "member@example.com", "full_name": "Test User", "role": "member"}


def test_member_reads_other_account(client):
    member = add_user("member@example.com")
    add_user("other@example.com")

    response = client.get("/users/2", headers=member)

    assert response.status_code == 403
    assert response.json() == {"detail": "Not your account"}


def test_admin_reads_other_account(client):
    admin = add_user("admin@example.com", role="admin")
    add_user("other@example.com")

    response = client.get("/users/2", headers=admin)

    assert response.status_code == 200
    assert response.json() == {"id": 2, "email": "other@example.com", "full_name": "Test User", "role": "member"}


def test_read_account_with_no_token(client):
    add_user("member@example.com")

    response = client.get("/users/1")

    assert response.status_code == 401
    assert response.json() == {"detail": "Not logged in"}
