from sqlalchemy import text as sql

import assistant
import limits
from database import engine
from helpers import FakeModel, add_order, add_user

QUESTION = {"question": "Where is my order?"}


def use(monkeypatch, *answers):
    model = FakeModel(*answers)
    monkeypatch.setattr(assistant, "ask_tools", model.ask_tools)
    return model


def answer(text):
    return {"role": "assistant", "content": text}


def test_a_request_above_the_daily_limit_gets_429_and_no_model_call(client, monkeypatch):
    monkeypatch.setattr(limits, "DAILY_LIMIT", 2)
    model = use(monkeypatch, answer("One."), answer("Two."), answer("Three."))
    headers = add_user("ann@example.com")

    codes = [client.post("/assistant", json=QUESTION, headers=headers).status_code for _ in range(3)]

    assert codes == [200, 200, 429]
    assert len(model.calls) == 2


def test_each_user_has_an_own_count(client, monkeypatch):
    monkeypatch.setattr(limits, "DAILY_LIMIT", 1)
    model = use(monkeypatch, answer("One."), answer("Two."))
    ann, ben = add_user("ann@example.com"), add_user("ben@example.com")

    assert client.post("/assistant", json=QUESTION, headers=ann).status_code == 200
    assert client.post("/assistant", json=QUESTION, headers=ben).status_code == 200
    assert client.post("/assistant", json=QUESTION, headers=ann).status_code == 429


def test_the_count_of_yesterday_does_not_count_today(client, monkeypatch):
    monkeypatch.setattr(limits, "DAILY_LIMIT", 1)
    model = use(monkeypatch, answer("One."), answer("Two."))
    headers = add_user("ann@example.com")
    client.post("/assistant", json=QUESTION, headers=headers)
    with engine.begin() as connection:
        connection.execute(sql("UPDATE public.model_usage SET day = day - 1"))

    assert client.post("/assistant", json=QUESTION, headers=headers).status_code == 200


def test_a_request_with_no_token_is_not_counted(client, monkeypatch):
    use(monkeypatch)

    assert client.post("/assistant", json=QUESTION).status_code == 401
    with engine.begin() as connection:
        assert connection.execute(sql("SELECT count(*) FROM public.model_usage")).scalar() == 0


def test_a_limit_of_zero_stops_each_request(client, monkeypatch):
    monkeypatch.setattr(limits, "DAILY_LIMIT", 0)
    model = use(monkeypatch)

    assert client.post("/assistant", json=QUESTION, headers=add_user("ann@example.com")).status_code == 429


def test_the_other_model_endpoints_use_the_same_count(client, monkeypatch):
    monkeypatch.setattr(limits, "DAILY_LIMIT", 1)
    use(monkeypatch, answer("One."))
    drafts = FakeModel()
    monkeypatch.setattr(assistant, "ask", drafts.ask)
    headers = add_user("admin@example.com", role="admin")
    order = add_order("admin@example.com")

    assert client.post("/assistant", json=QUESTION, headers=headers).status_code == 200
    assert client.post("/products/draft", json={"text": "Lamp, 20 dollars"}, headers=headers).status_code == 429
    assert client.get(f"/orders/{order}/summary", headers=headers).status_code == 429
    assert drafts.calls == []


def test_closed_registration_gets_403_and_saves_no_user(client, monkeypatch):
    monkeypatch.setattr(limits, "SIGNUP_OPEN", False)
    user = {"email": "new@example.com", "full_name": "New User", "password": "a-long-password-1"}

    assert client.post("/users", json=user).status_code == 403
    with engine.begin() as connection:
        assert connection.execute(sql("SELECT count(*) FROM users")).scalar() == 0
