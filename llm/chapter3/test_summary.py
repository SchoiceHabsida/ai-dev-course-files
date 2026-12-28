import assistant
from helpers import FakeModel, add_order, add_user
from llm import ModelError


def test_summary_of_your_order(client, monkeypatch):
    ana = add_user("ana@example.com")
    order_id = add_order("ana@example.com", product_name="Desk Lamp", quantity=2, status="paid")
    fake = FakeModel("Your 2 lamps are paid.")
    monkeypatch.setattr(assistant, "ask", fake.ask)

    response = client.get(f"/orders/{order_id}/summary", headers=ana)

    assert response.status_code == 200
    assert response.json() == {"order_id": order_id, "summary": "Your 2 lamps are paid."}
    assert len(fake.calls) == 1
    assert fake.calls[0][1] == {"role": "user", "content": "Product: Desk Lamp\nQuantity: 2\nStatus: paid"}


def test_summary_as_admin_of_another_order(client, monkeypatch):
    add_user("ana@example.com")
    admin = add_user("admin@example.com", role="admin")
    add_order("ana@example.com")
    order_id = add_order("ana@example.com", product_name="Blue Cup", quantity=1, status="shipped")
    fake = FakeModel("One cup is on the way.")
    monkeypatch.setattr(assistant, "ask", fake.ask)

    response = client.get(f"/orders/{order_id}/summary", headers=admin)

    assert response.json() == {"order_id": order_id, "summary": "One cup is on the way."}
    assert fake.calls[0][1]["content"] == "Product: Blue Cup\nQuantity: 1\nStatus: shipped"


def test_summary_sends_no_personal_data(client, monkeypatch):
    ana = add_user("ana@example.com")
    order_id = add_order("ana@example.com")
    fake = FakeModel("A summary.")
    monkeypatch.setattr(assistant, "ask", fake.ask)

    client.get(f"/orders/{order_id}/summary", headers=ana)

    sent = str(fake.calls[0])
    assert "ana@example.com" not in sent
    assert "Test User" not in sent


def test_summary_of_another_user_calls_no_model(client, monkeypatch):
    add_user("ana@example.com")
    ben = add_user("ben@example.com")
    order_id = add_order("ana@example.com")
    fake = FakeModel("A summary.")
    monkeypatch.setattr(assistant, "ask", fake.ask)

    response = client.get(f"/orders/{order_id}/summary", headers=ben)

    assert response.status_code == 403
    assert response.json() == {"detail": "Not your order"}
    assert fake.calls == []


def test_summary_when_the_model_fails(client, monkeypatch):
    ana = add_user("ana@example.com")
    order_id = add_order("ana@example.com")
    fake = FakeModel(ModelError("secret-text-123"))
    monkeypatch.setattr(assistant, "ask", fake.ask)

    response = client.get(f"/orders/{order_id}/summary", headers=ana)

    assert response.status_code == 503
    assert response.json() == {"detail": "The assistant is not available. Try again later."}
    assert len(fake.calls) == 1
