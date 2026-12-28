import json

import assistant
from helpers import FakeModel, add_order, add_user, text, tool_call, tool_calls
from llm import ModelError

NOT_FOUND = '{"error": "Order not found"}'
WRONG = '{"error": "Wrong arguments"}'


def ask(client, headers, question="What is the status of my order?"):
    return client.post("/assistant", json={"question": question}, headers=headers)


def use(monkeypatch, *answers):
    fake = FakeModel(*answers)
    monkeypatch.setattr(assistant, "ask_tools", fake.ask_tools)
    return fake


def result(fake, request, position=-1):
    return fake.calls[request][position]["content"]


def test_question_about_your_order(client, monkeypatch):
    ana = add_user("ana@example.com")
    order_id = add_order("ana@example.com", product_name="Desk Lamp", quantity=2, status="paid")
    call = tool_call("get_order", order_id=order_id)
    fake = use(monkeypatch, call, text("Your 2 lamps are paid."))

    response = ask(client, ana, "  What is the status of my order?  ")

    assert response.status_code == 200
    assert response.json() == {"answer": "Your 2 lamps are paid."}
    assert len(fake.calls) == 2
    assert fake.calls[0][1:] == [{"role": "user", "content": "What is the status of my order?"}]
    assert fake.calls[1][2:] == [call, {"role": "tool", "tool_call_id": "call_1", "content": result(fake, 1)}]
    assert json.loads(result(fake, 1)) == {"id": order_id, "product": "Desk Lamp", "quantity": 2, "status": "paid"}
    names = [tool["function"]["name"] for tool in fake.tools[0]]
    assert names == ["get_stock", "find_products", "get_order", "list_my_orders"]


def test_order_of_another_user_stays_in_the_database(client, monkeypatch):
    add_user("ana@example.com")
    ben = add_user("ben@example.com")
    order_id = add_order("ana@example.com", product_name="Private Lamp")
    fake = use(monkeypatch, tool_call("get_order", order_id=order_id), text("I cannot answer."))

    response = ask(client, ben)

    assert response.status_code == 200
    assert result(fake, 1) == NOT_FOUND
    assert "Private Lamp" not in str(fake.calls)


def test_a_missing_order_and_a_foreign_order_look_the_same(client, monkeypatch):
    add_user("ana@example.com")
    ben = add_user("ben@example.com")
    foreign = add_order("ana@example.com")
    fake = use(monkeypatch, tool_calls(("get_order", {"order_id": foreign}), ("get_order", {"order_id": 999})), text("No."))

    ask(client, ben)

    assert result(fake, 1, -2) == NOT_FOUND
    assert result(fake, 1, -1) == NOT_FOUND


def test_the_second_order_still_needs_the_owner(client, monkeypatch):
    add_user("ana@example.com")
    ben = add_user("ben@example.com")
    foreign = add_order("ana@example.com", product_name="Private Lamp")
    own = add_order("ben@example.com", product_name="Blue Cup")
    fake = use(monkeypatch, tool_call("get_order", order_id=own), tool_call("get_order", order_id=foreign), text("One order."))

    response = ask(client, ben)

    assert response.status_code == 200
    assert len(fake.calls) == 3
    assert "Blue Cup" in result(fake, 1)
    assert result(fake, 2) == NOT_FOUND
    assert "Private Lamp" not in str(fake.calls)


def test_an_admin_gets_only_the_own_orders_too(client, monkeypatch):
    add_user("ana@example.com")
    admin = add_user("admin@example.com", role="admin")
    foreign = add_order("ana@example.com", product_name="Private Lamp")
    fake = use(monkeypatch, tool_call("get_order", order_id=foreign), text("No."))

    ask(client, admin)

    assert result(fake, 1) == NOT_FOUND


def test_list_has_only_your_orders(client, monkeypatch):
    add_user("ana@example.com")
    ben = add_user("ben@example.com")
    add_order("ana@example.com", product_name="Private Lamp")
    own = add_order("ben@example.com", product_name="Blue Cup", quantity=1, status="shipped")
    fake = use(monkeypatch, tool_call("list_my_orders"), text("You have one order."))

    ask(client, ben)

    assert json.loads(result(fake, 1)) == [{"id": own, "product": "Blue Cup", "quantity": 1, "status": "shipped"}]


def test_two_users_get_their_own_orders(client, monkeypatch):
    ana = add_user("ana@example.com")
    ben = add_user("ben@example.com")
    add_order("ana@example.com", product_name="Private Lamp")
    add_order("ben@example.com", product_name="Blue Cup")
    first = use(monkeypatch, tool_call("list_my_orders"), text("One."))
    ask(client, ana)
    second = use(monkeypatch, tool_call("list_my_orders"), text("One."))
    ask(client, ben)

    assert "Private Lamp" in result(first, 1) and "Blue Cup" not in result(first, 1)
    assert "Blue Cup" in result(second, 1) and "Private Lamp" not in result(second, 1)


def test_the_model_cannot_choose_the_user(client, monkeypatch):
    add_user("ana@example.com")
    ben = add_user("ben@example.com")
    add_order("ana@example.com", product_name="Private Lamp")
    fake = use(monkeypatch, tool_call("list_my_orders", user_id=1), text("I cannot answer."))

    ask(client, ben)

    assert result(fake, 1) == WRONG
    assert "Private Lamp" not in str(fake.calls)


def test_a_tool_that_does_not_exist(client, monkeypatch):
    ana = add_user("ana@example.com")
    order_id = add_order("ana@example.com")
    fake = use(monkeypatch, tool_call("delete_order", order_id=order_id), text("I cannot do this."))

    response = ask(client, ana)

    assert response.json() == {"answer": "I cannot do this."}
    assert result(fake, 1) == '{"error": "Unknown tool"}'
    assert client.get(f"/orders/{order_id}", headers=ana).status_code == 200


def test_arguments_of_a_wrong_type(client, monkeypatch):
    ana = add_user("ana@example.com")
    wrong = tool_calls(("get_stock", {"product_id": "two"}), ("get_stock", {"product_id": "2"}), ("find_products", {"name": "a\x00b"}))
    fake = use(monkeypatch, wrong, text("I cannot answer."))

    response = ask(client, ana)

    assert response.status_code == 200
    assert [message["content"] for message in fake.calls[1][-3:]] == [WRONG, WRONG, WRONG]


def test_two_tools_in_one_message_run_in_their_order(client, monkeypatch):
    ana = add_user("ana@example.com")
    first = add_order("ana@example.com", product_name="Desk Lamp")
    second = add_order("ana@example.com", product_name="Blue Cup")
    fake = use(monkeypatch, tool_calls(("get_order", {"order_id": first}), ("get_order", {"order_id": second})), text("Two orders."))

    ask(client, ana)

    assert [message["tool_call_id"] for message in fake.calls[1][-2:]] == ["call_1", "call_2"]
    assert "Desk Lamp" in result(fake, 1, -2) and "Blue Cup" in result(fake, 1, -1)


def test_four_tools_in_one_message_run_no_tool(client, monkeypatch):
    ana = add_user("ana@example.com")
    fake = use(monkeypatch, tool_calls(*[("get_stock", {"product_id": 1})] * 4), text("Too late."))

    response = ask(client, ana)

    assert response.status_code == 502
    assert len(fake.calls) == 1


def test_a_model_that_never_finishes(client, monkeypatch):
    ana = add_user("ana@example.com")
    fake = use(monkeypatch, *[tool_call("get_stock", product_id=1) for number in range(5)])

    response = ask(client, ana)

    assert response.status_code == 502
    assert response.json() == {"detail": "The assistant gave no usable answer. Try again later."}
    assert len(fake.calls) == 4


def test_a_failed_call_ends_the_loop(client, monkeypatch):
    ana = add_user("ana@example.com")
    fake = use(monkeypatch, tool_call("get_stock", product_id=1), ModelError("secret-text-123"), text("Too late."))

    response = ask(client, ana)

    assert response.status_code == 503
    assert response.json() == {"detail": "The assistant is not available. Try again later."}
    assert len(fake.calls) == 2


def test_no_token_and_a_blank_question_call_no_model(client, monkeypatch):
    ana = add_user("ana@example.com")
    fake = use(monkeypatch, text("Hello."))

    assert client.post("/assistant", json={"question": "Hello"}).status_code == 401
    assert ask(client, ana, "   ").status_code == 422
    assert fake.calls == []
