import os
import re
import secrets
import sys
from datetime import datetime, timedelta, timezone

import bcrypt
import httpx2
import jwt
from sqlalchemy import text

from database import engine

URL = "http://127.0.0.1:8000"
RUN = secrets.token_hex(4)
MARK = f"check.example product {RUN}"
MARK_2 = f"check.example product {RUN} b"
PASSWORD = "check password 1"
ROLES = {"a": "member", "b": "member", "c": "customer", "admin": "admin"}
EMAILS = {name: f"check-{name}-{RUN}@check.example" for name in ROLES}
NEW_EMAIL = f"check-new-{RUN}@check.example"
ORDER_COLUMNS = "id, user_id, product_id, quantity, status"
STATUSES = ["pending", "paid", "shipped", "delivered", "cancelled"]
WORDS = {
    "nobody": "no header Authorization",
    "a": "the token of member A",
    "b": "the token of member B",
    "c": "the token of the customer C",
    "admin": "the token of the admin",
    "expired": "a token of member A that ended",
    "otherkey": "a token of the admin, signed with another key",
    "nobearer": "the token of the admin with no `Bearer ` before it",
    "ghost": "a signed token of a user that does not exist",
    "noexp": "a signed token of member A with no end time",
    "nosub": "a signed token with no user id",
    "textsub": "a signed token with the user id abc",
}
NOT_LOGGED_IN = (401, {"detail": "Not logged in"})
results = []
seen = []
headers = {"nobody": None}
ids = {}


def rows(sql, **values):
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(text(sql), values).mappings()]


def one(sql, **values):
    with engine.connect() as connection:
        return connection.execute(text(sql), values).scalar()


def change(sql, **values):
    with engine.begin() as connection:
        result = connection.execute(text(sql), values)
        return result.scalar() if result.returns_rows else None


def remove(emails, names):
    with engine.begin() as connection:
        users = [row[0] for row in connection.execute(text("SELECT id FROM users WHERE email LIKE ANY(:emails)"), {"emails": emails})]
        products = [row[0] for row in connection.execute(text("SELECT id FROM products WHERE name LIKE ANY(:names)"), {"names": names})]
        connection.execute(text("DELETE FROM orders WHERE user_id = ANY(:users) OR product_id = ANY(:products)"), {"users": users, "products": products})
        connection.execute(text("DELETE FROM users WHERE id = ANY(:users)"), {"users": users})
        connection.execute(text("DELETE FROM products WHERE id = ANY(:products)"), {"products": products})
    return len(users), len(products)


def clean_up():
    remove(list(EMAILS.values()) + [NEW_EMAIL], [MARK, MARK_2])


def add_order(user_id, quantity, status):
    return change(
        "INSERT INTO orders (user_id, product_id, quantity, status) VALUES (:user_id, :product_id, :quantity, :status) RETURNING id",
        user_id=user_id, product_id=ids["product"], quantity=quantity, status=status,
    )


def order_row(order_id):
    found = rows(f"SELECT {ORDER_COLUMNS} FROM orders WHERE id = :id", id=order_id)
    return found[0] if found else None


def page(where="TRUE", limit=10, offset=0, **values):
    items = rows(f"SELECT {ORDER_COLUMNS} FROM orders WHERE {where} ORDER BY id DESC LIMIT :limit OFFSET :offset", limit=limit, offset=offset, **values)
    return 200, {"items": items, "total": one(f"SELECT count(*) FROM orders WHERE {where}", **values)}


def send(who, method, path, body=None):
    header = headers[who]
    response = httpx2.request(method, URL + path, json=body, headers={"Authorization": header} if header else None)
    seen.append(response.text)
    if response.content == b"":
        return response.status_code, None
    try:
        return response.status_code, response.json()
    except ValueError:
        return response.status_code, response.text


def report(name, passed, sent, expected, received):
    results.append(passed)
    print("OK  " if passed else "FAIL", name)
    if not passed:
        if sent:
            print("       sent:    ", sent)
        print("       expected:", expected)
        print("       received:", received)


def check(name, who, method, path, body, expected):
    received = send(who, method, path, body)
    sent = f"{method} {path}" + (f" with the body {body}" if body is not None else "") + f", with {WORDS[who]}"
    if isinstance(expected, int):
        report(name, received[0] == expected, sent, f"the status code {expected}", f"the status code {received[0]}")
    else:
        report(name, received == expected, sent, expected, received)
    return received


def check_data(name, received, expected):
    report(name + " (read from the database)", received == expected, None, expected, received)


def has_model(path, method, code):
    wanted = re.sub(r"{[^}]*}", "{}", path)
    try:
        for known, operations in httpx2.get(URL + "/openapi.json").json()["paths"].items():
            if re.sub(r"{[^}]*}", "{}", known) == wanted:
                return operations[method]["responses"][code]["content"]["application/json"]["schema"] != {}
    except (KeyError, ValueError):
        pass
    return False


def error(detail):
    return {"detail": detail}


def stock():
    return one("SELECT stock FROM products WHERE id = :id", id=ids["product"])


def saved():
    return rows(f"SELECT {ORDER_COLUMNS} FROM orders WHERE product_id = :id ORDER BY id", id=ids["product"])


def reset(new_stock):
    change("DELETE FROM orders WHERE product_id = :id", id=ids["product"])
    change("UPDATE products SET stock = :stock WHERE id = :id", stock=new_stock, id=ids["product"])


def stage_1():
    print("Part 1: make an order as the caller (FR-1)")
    reset(5)
    a, b, c, admin, product, missing = ids["a"], ids["b"], ids["c"], ids["admin"], ids["product"], ids["missing"]
    body = {"product_id": product, "quantity": 2}
    for who in ["nobody", "expired", "otherkey", "nobearer", "ghost", "noexp", "nosub", "textsub"]:
        check(f"FR-1  POST /orders with {WORDS[who]} gets 401", who, "POST", "/orders", body, NOT_LOGGED_IN)
    check("FR-1  no token and an unknown product: the 401 comes first", "nobody", "POST", "/orders", {"product_id": missing, "quantity": 1}, NOT_LOGGED_IN)
    check_data("FR-1  the requests with no correct token saved no order", saved(), [])
    check_data("FR-1  the requests with no correct token did not change the stock", stock(), 5)
    status, received = send("a", "POST", "/orders", body)
    made = saved()
    report("FR-1  POST /orders of member A gets 201", status == 201, f"POST /orders with the body {body}, with {WORDS['a']}", "the status code 201", (status, received))
    check_data("FR-1  the order belongs to member A", [dict(row, id=0) for row in made], [{"id": 0, "user_id": a, "product_id": product, "quantity": 2, "status": "pending"}])
    check_data("FR-1  the response is the saved order", received, made[0] if made else "the saved order")
    check_data("FR-1  the stock is smaller by the quantity", stock(), 3)
    body = {"user_id": b, "product_id": product, "quantity": 1}
    status, received = send("a", "POST", "/orders", body)
    made = saved()
    newest = made[-1] if made else {}
    report("FR-1  a user_id in the body is not used: the order belongs to the caller", status == 201 and len(made) == 2 and newest.get("user_id") == a,
           f"POST /orders with the body {body}, with {WORDS['a']}", f"201 and a new order with the user_id {a}", (status, newest))
    send("admin", "POST", "/orders", {"product_id": product, "quantity": 1})
    check_data("FR-1  an order of the admin belongs to the admin", [row["user_id"] for row in saved()], [a, a, admin])
    change("UPDATE products SET stock = 2 WHERE id = :id", id=product)
    send("c", "POST", "/orders", {"product_id": product, "quantity": 1})
    made = saved()
    check_data("FR-1  an order of the customer C belongs to the customer C", [row["user_id"] for row in made], [a, a, admin, c])
    check_data("FR-1  the stock is 1 now", stock(), 1)
    check("FR-1  a quantity above the stock gets 409", "b", "POST", "/orders", {"product_id": product, "quantity": 2}, (409, error("Not enough stock")))
    check("FR-1  an unknown product gets 404", "b", "POST", "/orders", {"product_id": missing, "quantity": 1}, (404, error("Product not found")))
    check("FR-1  the quantity 0 gets 422", "b", "POST", "/orders", {"product_id": product, "quantity": 0}, 422)
    check("FR-1  the quantity 1001 gets 422, not 409", "b", "POST", "/orders", {"product_id": product, "quantity": 1001}, 422)
    check("FR-1  a body with no quantity gets 422", "b", "POST", "/orders", {"product_id": product}, 422)
    check_data("FR-1  the refused requests saved no order", saved(), made)
    check_data("FR-1  the refused requests did not change the stock", stock(), 1)
    check("FR-1  a quantity equal to the stock gets 201", "b", "POST", "/orders", {"product_id": product, "quantity": 1}, 201)
    check_data("FR-1  the last order belongs to member B, and the stock is 0", ([row["user_id"] for row in saved()][-1:], stock()), ([b], 0))
    change("UPDATE products SET stock = 1000 WHERE id = :id", id=product)
    check("FR-1  the quantity 1000 with the stock 1000 gets 201", "b", "POST", "/orders", {"product_id": product, "quantity": 1000}, 201)
    check_data("FR-1  the stock is 0 again", stock(), 0)
    check_data("FR-1  POST /orders has a response model", has_model("/orders", "post", "201"), True)


def stage_2():
    print("Part 2: read own orders (FR-2 and FR-3)")
    reset(5)
    a, b, c, admin, missing = ids["a"], ids["b"], ids["c"], ids["admin"], ids["missing"]
    owned = {}
    for round_number in range(2):
        for status in STATUSES:
            for owner in [a, b, c, admin] if round_number == 0 else [a]:
                owned[(owner, status)] = add_order(owner, len(owned) % 3 + 1, status)
    for who in ["nobody", "expired", "otherkey", "noexp"]:
        check(f"FR-2  GET /orders with {WORDS[who]} gets 401", who, "GET", "/orders", None, NOT_LOGGED_IN)
    check("FR-2  member A gets only the orders of member A", "a", "GET", "/orders", None, page("user_id = :user", user=a))
    check("FR-2  member A, limit=100", "a", "GET", "/orders?limit=100", None, page("user_id = :user", limit=100, user=a))
    check("FR-2  member A, limit=3 and offset=2", "a", "GET", "/orders?limit=3&offset=2", None, page("user_id = :user", limit=3, offset=2, user=a))
    for status in STATUSES:
        check(f"FR-2  member A, the filter status={status}", "a", "GET", f"/orders?status={status}", None, page("user_id = :user AND status = :status", user=a, status=status))
        check(f"FR-2  member B, the filter status={status}", "b", "GET", f"/orders?status={status}&limit=100", None, page("user_id = :user AND status = :status", limit=100, user=b, status=status))
    check("FR-2  member A, a status that no order has gives an empty list", "a", "GET", "/orders?status=no-such-status", None, (200, {"items": [], "total": 0}))
    check("FR-2  member B gets only the orders of member B", "b", "GET", "/orders?limit=100", None, page("user_id = :user", limit=100, user=b))
    check("FR-2  the customer C gets only the orders of the customer C", "c", "GET", "/orders?limit=100", None, page("user_id = :user", limit=100, user=c))
    check("FR-2  member A with the own user_id gets the same list", "a", "GET", f"/orders?user_id={a}&limit=4", None, page("user_id = :user", limit=4, user=a))
    check("FR-2  member A with the user_id of member B gets 403", "a", "GET", f"/orders?user_id={b}", None, (403, error("Not your orders")))
    check("FR-2  member A with the user_id of the admin gets 403", "a", "GET", f"/orders?user_id={admin}&status=paid", None, (403, error("Not your orders")))
    check("FR-2  member B with a user_id that no user has gets 403", "b", "GET", f"/orders?user_id={missing}", None, (403, error("Not your orders")))
    check("FR-2  the customer C with the user_id of member A gets 403", "c", "GET", f"/orders?user_id={a}", None, (403, error("Not your orders")))
    check("FR-2  the admin gets all orders", "admin", "GET", "/orders?limit=100", None, page(limit=100))
    check("FR-2  the admin, limit=3 and offset=4", "admin", "GET", "/orders?limit=3&offset=4", None, page(limit=3, offset=4))
    check("FR-2  the admin with the user_id of member A", "admin", "GET", f"/orders?user_id={a}&limit=100", None, page("user_id = :user", limit=100, user=a))
    check("FR-2  the admin with a user_id and a status", "admin", "GET", f"/orders?user_id={b}&status=paid", None, page("user_id = :user AND status = :status", user=b, status="paid"))
    check("FR-2  the admin with the status shipped", "admin", "GET", "/orders?status=shipped&limit=5", None, page("status = :status", limit=5, status="shipped"))
    check("FR-2  the admin with a user_id that no user has gets an empty list", "admin", "GET", f"/orders?user_id={missing}", None, (200, {"items": [], "total": 0}))
    check("FR-2  limit=0 gets 422", "a", "GET", "/orders?limit=0", None, 422)
    check("FR-2  limit=101 gets 422", "admin", "GET", "/orders?limit=101", None, 422)
    check("FR-2  offset=1000001 gets 422", "admin", "GET", "/orders?offset=1000001", None, 422)

    of_a, of_b = owned[(a, "pending")], owned[(b, "paid")]
    check("FR-3  member A reads an own order", "a", "GET", f"/orders/{of_a}", None, (200, order_row(of_a)))
    for status in STATUSES:
        check(f"FR-3  member B reads a {status} order of member A: 403", "b", "GET", f"/orders/{owned[(a, status)]}", None, (403, error("Not your order")))
    check("FR-3  member B reads an order of the admin: 403", "b", "GET", f"/orders/{owned[(admin, 'paid')]}", None, (403, error("Not your order")))
    check("FR-3  the customer C reads an order of member A: 403", "c", "GET", f"/orders/{of_a}", None, (403, error("Not your order")))
    check("FR-3  the customer C reads an own order", "c", "GET", f"/orders/{owned[(c, 'shipped')]}", None, (200, order_row(owned[(c, "shipped")])))
    check("FR-3  the admin reads an order of member B", "admin", "GET", f"/orders/{of_b}", None, (200, order_row(of_b)))
    check("FR-3  an unknown order gets 404", "a", "GET", f"/orders/{missing}", None, (404, error("Order not found")))
    for who in ["nobody", "expired", "ghost", "nosub"]:
        check(f"FR-3  GET /orders/{{id}} with {WORDS[who]} gets 401", who, "GET", f"/orders/{of_a}", None, NOT_LOGGED_IN)
    check("FR-3  no token and an unknown order: the 401 comes first", "nobody", "GET", f"/orders/{missing}", None, NOT_LOGGED_IN)
    check("FR-3  an id that is not a number gets 422", "a", "GET", "/orders/abc", None, 422)
    check_data("FR-2  GET /orders has a response model", has_model("/orders", "get", "200"), True)
    check_data("FR-3  GET /orders/{id} has a response model", has_model("/orders/{id}", "get", "200"), True)


def stage_3():
    print("Part 3: change and delete an order (FR-4 and FR-5), and the endpoints of the lessons (R-3)")
    reset(7)
    a, b, c, admin, product, missing = ids["a"], ids["b"], ids["c"], ids["admin"], ids["product"], ids["missing"]
    order_id = add_order(a, 3, "pending")
    path = f"/orders/{order_id}"
    before = order_row(order_id)
    for who in ["nobody", "expired", "otherkey", "textsub"]:
        check(f"FR-4  PATCH with {WORDS[who]} gets 401", who, "PATCH", path, {"status": "paid"}, NOT_LOGGED_IN)
    check("FR-4  the owner of the order is a member: 403", "a", "PATCH", path, {"status": "cancelled"}, (403, error("Admins only")))
    check("FR-4  another member gets 403", "b", "PATCH", path, {"status": "paid"}, (403, error("Admins only")))
    check("FR-4  the customer C gets 403", "c", "PATCH", path, {"status": "paid"}, (403, error("Admins only")))
    check("FR-4  a member and an unknown status: the 403 comes first", "a", "PATCH", path, {"status": "lost"}, (403, error("Admins only")))
    check("FR-4  a member and an unknown order: the 403 comes first", "b", "PATCH", f"/orders/{missing}", {"status": "paid"}, (403, error("Admins only")))
    check_data("FR-4  the refused requests did not change the order", order_row(order_id), before)
    check("FR-4  the admin and an unknown status get 422", "admin", "PATCH", path, {"status": "lost"}, (422, error("Unknown status")))
    check("FR-4  the admin and an unknown order get 404", "admin", "PATCH", f"/orders/{missing}", {"status": "paid"}, (404, error("Order not found")))
    for status in ["shipped", "delivered", "cancelled", "pending", "paid"]:
        expected = dict(before, status=status)
        check(f"FR-4  the admin sets the status {status}", "admin", "PATCH", path, {"status": status}, (200, expected))
        check_data(f"FR-4  the status {status} is saved, and no other field changes", order_row(order_id), expected)
    check_data("FR-4  PATCH /orders/{id} has a response model", has_model("/orders/{id}", "patch", "200"), True)

    refused = (409, error("Only a pending or cancelled order can be deleted"))
    for who in ["nobody", "expired", "ghost"]:
        check(f"FR-5  DELETE with {WORDS[who]} gets 401", who, "DELETE", path, None, NOT_LOGGED_IN)
    for status in ["paid", "shipped", "delivered"]:
        change("UPDATE orders SET status = :status WHERE id = :id", status=status, id=order_id)
        check(f"FR-5  another member and a {status} order: the 403 comes first", "b", "DELETE", path, None, (403, error("Not your order")))
        check(f"FR-5  the owner cannot delete a {status} order", "a", "DELETE", path, None, refused)
        check(f"FR-5  the admin cannot delete a {status} order", "admin", "DELETE", path, None, refused)
        check_data(f"FR-5  the {status} order is still there", order_row(order_id), dict(before, status=status))
    for status in ["pending", "cancelled"]:
        change("UPDATE orders SET status = :status WHERE id = :id", status=status, id=order_id)
        check(f"FR-5  another member cannot delete a {status} order", "b", "DELETE", path, None, (403, error("Not your order")))
        check(f"FR-5  the customer C cannot delete a {status} order of member A", "c", "DELETE", path, None, (403, error("Not your order")))
        check(f"FR-5  no token and a {status} order: 401", "nobody", "DELETE", path, None, NOT_LOGGED_IN)
        check_data(f"FR-5  the {status} order is still there", order_row(order_id), dict(before, status=status))
    check("FR-5  an unknown order gets 404", "a", "DELETE", f"/orders/{missing}", None, (404, error("Order not found")))
    kept = add_order(a, 1, "pending")
    check("FR-5  the owner deletes a cancelled order", "a", "DELETE", path, None, (204, None))
    check_data("FR-5  only this order is gone", (order_row(order_id), order_row(kept) is not None), (None, True))
    check("FR-5  a second delete gets 404", "a", "DELETE", path, None, (404, error("Order not found")))
    check("FR-5  the owner deletes a pending order", "a", "DELETE", f"/orders/{kept}", None, (204, None))
    of_c = add_order(c, 1, "pending")
    check("FR-5  the customer C deletes an own pending order", "c", "DELETE", f"/orders/{of_c}", None, (204, None))
    for status in ["pending", "cancelled"]:
        of_b = add_order(b, 2, status)
        check(f"FR-5  the admin deletes a {status} order of member B", "admin", "DELETE", f"/orders/{of_b}", None, (204, None))
        check_data(f"FR-5  the {status} order of member B is gone", order_row(of_b), None)
    check_data("FR-4, FR-5  the stock did not change", stock(), 7)

    def person(name):
        return {"id": ids[name], "email": EMAILS[name], "full_name": f"Check {name.upper()}", "role": ROLES[name]}

    listed = rows("SELECT id, name, category, stock FROM products WHERE id = :id", id=product)[0]
    check("R-3   GET /products needs no login", "nobody", "GET", "/products?limit=1", None, 200)
    status, received = send("nobody", "GET", f"/products/{product}")
    shown = {key: received.get(key) for key in listed} if isinstance(received, dict) else received
    report("R-3   GET /products/{id} needs no login", (status, shown) == (200, listed), f"GET /products/{product}, with {WORDS['nobody']}", (200, listed), (status, received))
    new_product = {"name": MARK_2, "category": "Check", "price": 1}

    def count():
        return one("SELECT count(*) FROM products WHERE name = :name", name=MARK_2)

    check("R-3   POST /products with no token gets 401", "nobody", "POST", "/products", new_product, NOT_LOGGED_IN)
    check("R-3   POST /products of a member gets 403", "a", "POST", "/products", new_product, (403, error("Admins only")))
    check("R-3   POST /products of the customer C gets 403", "c", "POST", "/products", new_product, (403, error("Admins only")))
    check("R-3   PATCH /products/{id} of a member gets 403", "b", "PATCH", f"/products/{product}", {"price": 9}, (403, error("Admins only")))
    check("R-3   DELETE /products/{id} of a member gets 403", "b", "DELETE", f"/products/{product}", None, (403, error("Admins only")))
    check_data("R-3   the refused requests made no product", count(), 0)
    check("R-3   POST /products of the admin gets 201", "admin", "POST", "/products", new_product, 201)
    check_data("R-3   the product of the admin is saved", count(), 1)
    second = one("SELECT id FROM products WHERE name = :name", name=MARK_2) or missing
    check("R-3   PATCH /products/{id} of the admin gets 200", "admin", "PATCH", f"/products/{second}", {"price": 2.5}, 200)
    check_data("R-3   the new price is saved", [float(row["price"]) for row in rows("SELECT price FROM products WHERE id = :id", id=second)], [2.5])
    check("R-3   DELETE /products/{id} of the admin gets 204", "admin", "DELETE", f"/products/{second}", None, (204, None))
    check_data("R-3   the product of the admin is gone", count(), 0)
    check("R-3   GET /me returns the caller", "a", "GET", "/me", None, (200, person("a")))
    check("R-3   GET /me with a user id in the query returns the caller", "a", "GET", f"/me?user_id={ids['b']}&id={ids['b']}", None, (200, person("a")))
    check("R-3   GET /me with no token and a user id in the query gets 401", "nobody", "GET", f"/me?user_id={ids['b']}&id={ids['b']}", None, NOT_LOGGED_IN)
    for who in ["nobody", "noexp", "nosub", "textsub", "nobearer"]:
        check(f"R-3   GET /me with {WORDS[who]} gets 401", who, "GET", "/me", None, NOT_LOGGED_IN)
    check("R-3   GET /users/{id}: member A reads the own account", "a", "GET", f"/users/{a}", None, (200, person("a")))
    check("R-3   GET /users/{id}: member A reads member B: 403", "a", "GET", f"/users/{b}", None, (403, error("Not your account")))
    check("R-3   GET /users/{id}: the customer C reads member B: 403", "c", "GET", f"/users/{b}", None, (403, error("Not your account")))
    check("R-3   GET /users/{id}: the admin reads member B", "admin", "GET", f"/users/{b}", None, (200, person("b")))
    new_user = {"email": NEW_EMAIL.replace("check-new", "Check-New"), "full_name": "Check New", "password": "new password 22", "role": "admin"}
    status, received = send("nobody", "POST", "/users", new_user)
    found = rows("SELECT id, email, full_name, role, hashed_password FROM users WHERE email = :email", email=NEW_EMAIL)
    row = found[0] if found else {"hashed_password": ""}
    hashed = row.pop("hashed_password")
    report("R-3   POST /users registers a member", (status, received) == (201, row) and row.get("role") == "member", "POST /users with an email, a name, a password and the role admin",
           (201, {"id": "the new id", "email": NEW_EMAIL, "full_name": "Check New", "role": "member"}), (status, received))
    try:
        fits = bcrypt.checkpw(b"new password 22", hashed.encode())
    except ValueError:
        fits = False
    check_data("R-3   the saved hash belongs to the password", fits, True)
    check("R-3   POST /login with a wrong password gets 401", "nobody", "POST", "/login", {"email": NEW_EMAIL, "password": "new password 23"}, (401, error("Wrong email or password")))
    check("R-3   POST /login with an unknown email gets the same 401", "nobody", "POST", "/login", {"email": "x" + NEW_EMAIL, "password": "new password 22"}, (401, error("Wrong email or password")))
    status, received = send("nobody", "POST", "/login", {"email": NEW_EMAIL, "password": "new password 22"})
    report("R-3   POST /login of the new user gets a token", status == 200 and isinstance(received, dict) and set(received) == {"access_token", "token_type"}, "POST /login with the email and the password of the new user",
           (200, "a body with access_token and token_type"), (status, sorted(received) if isinstance(received, dict) else "no JSON object"))


def log_in(name, key):
    status, received = send("nobody", "POST", "/login", {"email": EMAILS[name], "password": PASSWORD})
    if status != 200 or not isinstance(received, dict) or not isinstance(received.get("access_token"), str):
        print(f"The check cannot log in: POST /login with the email {EMAILS[name]} gave the status code {status} and no access_token.")
        print("Finish the lessons 5.5 and 5.7 first.")
        return None
    token = received["access_token"]
    try:
        payload = jwt.decode(token, key, algorithms=["HS256"])
        left = payload.get("exp", 0) - datetime.now(timezone.utc).timestamp()
        good = set(received) == {"access_token", "token_type"} and received["token_type"] == "bearer" and set(payload) == {"sub", "exp"} and payload["sub"] == str(ids[name]) and 3300 < left < 3900
    except jwt.InvalidTokenError:
        good = False
    report(f"R-3   POST /login of {EMAILS[name]}: two fields, and a token with the user id and one hour", good, None,
           "access_token and token_type; a payload with only sub and exp", f"the fields {sorted(received)}; the token is not printed")
    return token


def prepare():
    key = os.getenv("SECRET_KEY")
    if not key:
        print("The check cannot find SECRET_KEY. Put it in the file .env, as in lesson 5.5.")
        return False
    hashed = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt()).decode()
    for name, email in EMAILS.items():
        ids[name] = change(
            "INSERT INTO users (email, hashed_password, full_name, role) VALUES (:email, :hashed, :full_name, :role) RETURNING id",
            email=email, hashed=hashed, full_name=f"Check {name.upper()}", role=ROLES[name],
        )
    ids["product"] = change("INSERT INTO products (name, category, price, stock) VALUES (:mark, 'Check', 1.5, 5) RETURNING id", mark=MARK)
    ids["missing"] = max(one("SELECT max(id) FROM users"), one("SELECT max(id) FROM products"), one("SELECT max(id) FROM orders") or 0) + 1000000
    tokens = {}
    for name in EMAILS:
        tokens[name] = log_in(name, key)
        if tokens[name] is None:
            return False
        headers[name] = "Bearer " + tokens[name]
    soon = datetime.now(timezone.utc) + timedelta(minutes=30)

    def signed(payload, secret=key):
        return "Bearer " + jwt.encode(payload, secret, algorithm="HS256")

    headers["expired"] = signed({"sub": str(ids["a"]), "exp": soon - timedelta(hours=2)})
    headers["otherkey"] = signed({"sub": str(ids["admin"]), "exp": soon}, "a-key-of-the-check-that-your-server-does-not-know")
    headers["nobearer"] = tokens["admin"]
    headers["ghost"] = signed({"sub": str(ids["missing"]), "exp": soon})
    headers["noexp"] = signed({"sub": str(ids["a"])})
    headers["nosub"] = signed({"exp": soon})
    headers["textsub"] = signed({"sub": "abc", "exp": soon})
    return True


def run(parts):
    seen.append(httpx2.get(URL + "/products?limit=1").text)
    try:
        if not prepare():
            return False
        for number, stage in enumerate([stage_1, stage_2, stage_3], start=1):
            if number in parts:
                stage()
        leaked = any("hashed_password" in body or "$2b$" in body for body in seen)
        report("R-2   no response of this run has a hashed_password", not leaked, None, "no hash in a response", "a response with a hash")
    finally:
        clean_up()
    return True


if sys.argv[1:] == ["clean"]:
    users, products = remove(["check-%@check.example"], ["check.example product %"])
    print(f"Removed {users} users and {products} products of earlier checks, with their orders.")
    sys.exit(0)
parts = [int(word) for word in sys.argv[1:] if word in ["1", "2", "3"]] or [1, 2, 3]
try:
    finished = run(parts)
except httpx2.ConnectError:
    print("The check cannot connect to", URL)
    print("Start the server in the other terminal: fastapi dev main.py")
    print("The check changed nothing in the database.")
    sys.exit(1)
if not finished:
    sys.exit(1)
print("The check removed its users, its products and its orders from the database.")
if not all(results):
    print(f"{results.count(False)} of {len(results)} checks failed.")
    sys.exit(1)
if parts != [1, 2, 3]:
    print(f"All {len(results)} checks of part {', '.join(str(part) for part in parts)} passed. Run the check with no number for all parts.")
else:
    print("The check does not read your code. Your reviewer checks the rules R-1, R-4 and R-5.")
    print(f"All {len(results)} checks passed.")
