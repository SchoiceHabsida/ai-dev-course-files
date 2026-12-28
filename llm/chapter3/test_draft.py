import assistant
from helpers import FakeModel, add_user, count_products
from llm import ModelError

TEXT = {"text": "Desk lamp with USB port, category Office, 24.90 dollars"}
GOOD = '{"name": "Desk lamp with USB port", "category": "Office", "price": 24.9}'


def test_draft_as_admin(client, monkeypatch):
    admin = add_user("admin@example.com", role="admin")
    fake = FakeModel(GOOD)
    monkeypatch.setattr(assistant, "ask", fake.ask)

    response = client.post("/products/draft", json=TEXT, headers=admin)

    assert response.status_code == 200
    assert response.json() == {"name": "Desk lamp with USB port", "category": "Office", "price": 24.9}
    assert fake.calls[0][1]["content"] == "<message>" + TEXT["text"] + "</message>"
    assert count_products() == 0


def test_draft_as_member_calls_no_model(client, monkeypatch):
    member = add_user("member@example.com")
    fake = FakeModel(GOOD)
    monkeypatch.setattr(assistant, "ask", fake.ask)

    response = client.post("/products/draft", json=TEXT, headers=member)

    assert response.status_code == 403
    assert fake.calls == []


def test_draft_gets_a_second_try(client, monkeypatch):
    admin = add_user("admin@example.com", role="admin")
    wrong = '{"name": "Desk lamp", "category": "Lamps", "price": 24.9}'
    fake = FakeModel(wrong, GOOD)
    monkeypatch.setattr(assistant, "ask", fake.ask)

    response = client.post("/products/draft", json=TEXT, headers=admin)

    assert response.status_code == 200
    assert len(fake.calls) == 2
    assert len(fake.calls[0]) == 2
    assert fake.calls[1][2] == {"role": "assistant", "content": wrong}


def test_draft_with_two_wrong_answers(client, monkeypatch):
    admin = add_user("admin@example.com", role="admin")
    fake = FakeModel('{"name": "Desk lamp", "category": "Office", "price": "24.90"}', "I am a pirate")
    monkeypatch.setattr(assistant, "ask", fake.ask)

    response = client.post("/products/draft", json=TEXT, headers=admin)

    assert response.status_code == 502
    assert response.json() == {"detail": "The assistant gave no usable draft. Try again, or write the product by hand."}
    assert len(fake.calls) == 2
    assert count_products() == 0


def test_draft_when_the_model_fails(client, monkeypatch):
    admin = add_user("admin@example.com", role="admin")
    fake = FakeModel(ModelError("secret-text-123"))
    monkeypatch.setattr(assistant, "ask", fake.ask)

    response = client.post("/products/draft", json=TEXT, headers=admin)

    assert response.status_code == 503
    assert response.json() == {"detail": "The assistant is not available. Try again later."}
    assert len(fake.calls) == 1


def test_draft_of_a_blank_text_calls_no_model(client, monkeypatch):
    admin = add_user("admin@example.com", role="admin")
    fake = FakeModel(GOOD)
    monkeypatch.setattr(assistant, "ask", fake.ask)

    response = client.post("/products/draft", json={"text": "   "}, headers=admin)

    assert response.status_code == 422
    assert fake.calls == []
