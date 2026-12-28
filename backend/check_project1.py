import re
import secrets
import sys

import httpx2
from sqlalchemy import text

from database import engine

URL = "http://127.0.0.1:8000"
MARK = f"check.example product {secrets.token_hex(4)}"
ORDER_COLUMNS = "id, user_id, product_id, quantity, status"
STATUSES = ["pending", "paid", "shipped", "delivered", "cancelled"]
results = []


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


def clean_up():
    change("DELETE FROM orders WHERE product_id IN (SELECT id FROM products WHERE name = :mark)", mark=MARK)
    change("DELETE FROM products WHERE name = :mark", mark=MARK)


def add_order(user_id, product_id, quantity, status):
    return change(
        "INSERT INTO orders (user_id, product_id, quantity, status) VALUES (:user_id, :product_id, :quantity, :status) RETURNING id",
        user_id=user_id, product_id=product_id, quantity=quantity, status=status,
    )


def order_row(order_id):
    found = rows(f"SELECT {ORDER_COLUMNS} FROM orders WHERE id = :id", id=order_id)
    return found[0] if found else None


def page(where="TRUE", limit=10, offset=0, **values):
    items = rows(f"SELECT {ORDER_COLUMNS} FROM orders WHERE {where} ORDER BY id DESC LIMIT :limit OFFSET :offset", limit=limit, offset=offset, **values)
    return 200, {"items": items, "total": one(f"SELECT count(*) FROM orders WHERE {where}", **values)}


def send(method, path, body=None):
    response = httpx2.request(method, URL + path, json=body)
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


def check(name, method, path, body, expected):
    received = send(method, path, body)
    sent = f"{method} {path}" + (f" with the body {body}" if body is not None else "")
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


def stage_1(first, second, product_id, missing):
    print("Part 1: read orders (FR-1 and FR-2)")
    ids = [add_order([first, second][n % 2], product_id, n % 3 + 1, STATUSES[n % 5]) for n in range(12)]
    check("FR-1  GET /orders/{id} returns the order", "GET", f"/orders/{ids[3]}", None, (200, order_row(ids[3])))
    check("FR-1  an unknown order gets 404", "GET", f"/orders/{missing}", None, (404, error("Order not found")))
    check("FR-1  an id that is not a number gets 422", "GET", "/orders/abc", None, 422)
    check("FR-2  the default page: 10 orders, the largest id first", "GET", "/orders", None, page())
    check("FR-2  limit=11", "GET", "/orders?limit=11", None, page(limit=11))
    check("FR-2  limit=100", "GET", "/orders?limit=100", None, page(limit=100))
    check("FR-2  limit=3 and offset=2", "GET", "/orders?limit=3&offset=2", None, page(limit=3, offset=2))
    after_end = one("SELECT count(*) FROM orders") + 5
    check("FR-2  an offset after the last order", "GET", f"/orders?offset={after_end}", None, page(offset=after_end))
    check("FR-2  the filter user_id", "GET", f"/orders?user_id={second}&limit=4", None, page("user_id = :user", limit=4, user=second))
    check("FR-2  the filter status", "GET", "/orders?status=shipped&limit=5", None, page("status = :status", limit=5, status="shipped"))
    check("FR-2  two filters", "GET", f"/orders?user_id={second}&status=paid", None, page("user_id = :user AND status = :status", user=second, status="paid"))
    check("FR-2  two filters, the other user", "GET", f"/orders?user_id={first}&status=pending&limit=2&offset=1", None, page("user_id = :user AND status = :status", limit=2, offset=1, user=first, status="pending"))
    check("FR-2  a user with no orders gives an empty list", "GET", f"/orders?user_id={missing}", None, (200, {"items": [], "total": 0}))
    check("FR-2  a status that no order has gives an empty list", "GET", "/orders?status=no-such-status", None, (200, {"items": [], "total": 0}))
    check("FR-2  limit=0 gets 422", "GET", "/orders?limit=0", None, 422)
    check("FR-2  limit=101 gets 422", "GET", "/orders?limit=101", None, 422)
    check("FR-2  offset=-1 gets 422", "GET", "/orders?offset=-1", None, 422)
    check("FR-2  offset=1000001 gets 422", "GET", "/orders?offset=1000001", None, 422)
    check_data("R-2   GET /orders/{id} has a response model", has_model("/orders/{id}", "get", "200"), True)
    check_data("R-2   GET /orders has a response model", has_model("/orders", "get", "200"), True)


def stage_2(first, second, product_id, missing):
    print("Part 2: make an order (FR-3)")
    change("DELETE FROM orders WHERE product_id = :id", id=product_id)
    change("UPDATE products SET stock = 5 WHERE id = :id", id=product_id)

    def stock():
        return one("SELECT stock FROM products WHERE id = :id", id=product_id)

    def saved():
        return rows(f"SELECT {ORDER_COLUMNS} FROM orders WHERE product_id = :id ORDER BY id", id=product_id)

    def order(user_id, quantity, product=product_id):
        return {"user_id": user_id, "product_id": product, "quantity": quantity}

    status, body = send("POST", "/orders", order(first, 2))
    made = saved()
    report("FR-3  POST /orders gets 201", status == 201, f"POST /orders with the body {order(first, 2)}", "the status code 201", (status, body))
    check_data("FR-3  the order is saved with the status pending", [dict(row, id=0) for row in made], [{"id": 0, "user_id": first, "product_id": product_id, "quantity": 2, "status": "pending"}])
    check_data("FR-3  the response is the saved order", body, made[0] if made else "the saved order")
    check_data("FR-3  the stock is smaller by the quantity", stock(), 3)
    status, body = send("POST", "/orders", order(second, 1))
    made = saved()
    check_data("FR-3  an order of a second user has this user", (status, made[-1] if made else None), (201, {"id": made[-1]["id"] if made else 0, "user_id": second, "product_id": product_id, "quantity": 1, "status": "pending"}))
    check_data("FR-3  the stock is 2 now", stock(), 2)
    check("FR-3  a quantity above the stock gets 409", "POST", "/orders", order(first, 3), (409, error("Not enough stock")))
    check("FR-3  an unknown user gets 404", "POST", "/orders", order(missing, 1), (404, error("User not found")))
    check("FR-3  an unknown product gets 404", "POST", "/orders", order(first, 1, missing), (404, error("Product not found")))
    check("FR-3  an unknown user and an unknown product: the user comes first", "POST", "/orders", order(missing, 1, missing), (404, error("User not found")))
    check("FR-3  the quantity 0 gets 422", "POST", "/orders", order(first, 0), 422)
    check("FR-3  the quantity 1001 gets 422", "POST", "/orders", order(first, 1001), 422)
    check("FR-3  an unknown user and the quantity 0 get 422", "POST", "/orders", order(missing, 0), 422)
    check("FR-3  a body with no quantity gets 422", "POST", "/orders", {"user_id": first, "product_id": product_id}, 422)
    check_data("FR-3  the refused requests saved no order", saved(), made)
    check_data("FR-3  the refused requests did not change the stock", stock(), 2)
    check("FR-3  a quantity equal to the stock gets 201", "POST", "/orders", order(first, 2), 201)
    check_data("FR-3  the stock is 0 now", stock(), 0)
    check("FR-3  with the stock 0, the quantity 1 gets 409", "POST", "/orders", order(first, 1), (409, error("Not enough stock")))
    check_data("FR-3  the table has three orders of the check", len(saved()), 3)
    check_data("R-2   POST /orders has a response model", has_model("/orders", "post", "201"), True)


def stage_3(first, second, product_id, missing):
    print("Part 3: change and delete an order (FR-4 and FR-5)")
    change("DELETE FROM orders WHERE product_id = :id", id=product_id)
    change("UPDATE products SET stock = 7 WHERE id = :id", id=product_id)
    order_id = add_order(second, product_id, 3, "pending")
    path = f"/orders/{order_id}"
    for status in ["paid", "shipped", "delivered", "cancelled", "pending"]:
        expected = {"id": order_id, "user_id": second, "product_id": product_id, "quantity": 3, "status": status}
        check(f"FR-4  PATCH sets the status {status}", "PATCH", path, {"status": status}, (200, expected))
        check_data(f"FR-4  the status {status} is saved, and no other field changes", order_row(order_id), expected)
    check("FR-4  an unknown status gets 422", "PATCH", path, {"status": "lost"}, (422, error("Unknown status")))
    check("FR-4  an unknown order gets 404", "PATCH", f"/orders/{missing}", {"status": "paid"}, (404, error("Order not found")))
    check("FR-4  an unknown order and an unknown status: the status comes first", "PATCH", f"/orders/{missing}", {"status": "lost"}, (422, error("Unknown status")))
    check("FR-4  a body with no status gets 422", "PATCH", path, {}, 422)
    check_data("FR-4  the refused requests did not change the order", order_row(order_id)["status"], "pending")
    check_data("R-2   PATCH /orders/{id} has a response model", has_model("/orders/{id}", "patch", "200"), True)

    for status in ["paid", "shipped", "delivered"]:
        change("UPDATE orders SET status = :status WHERE id = :id", status=status, id=order_id)
        check(f"FR-5  an order with the status {status} cannot be deleted", "DELETE", path, None, (409, error("Only a pending or cancelled order can be deleted")))
        check_data(f"FR-5  after the 409, the order with the status {status} is still there", order_row(order_id) is not None, True)
    change("UPDATE orders SET status = 'cancelled' WHERE id = :id", id=order_id)
    check("FR-5  a cancelled order is deleted", "DELETE", path, None, (204, None))
    check_data("FR-5  the cancelled order is gone", order_row(order_id), None)
    check("FR-5  a second delete gets 404", "DELETE", path, None, (404, error("Order not found")))
    other = add_order(first, product_id, 1, "pending")
    kept = add_order(first, product_id, 1, "pending")
    check("FR-5  a pending order is deleted", "DELETE", f"/orders/{other}", None, (204, None))
    check_data("FR-5  only this order is gone", (order_row(other), order_row(kept) is not None), (None, True))
    check_data("FR-4, FR-5  the stock did not change", one("SELECT stock FROM products WHERE id = :id", id=product_id), 7)

    print("Part 3: the endpoints for products still work (R-3)")
    check("R-3   GET /products", "GET", "/products?limit=1", None, 200)
    check("R-3   PATCH /products/{id}", "PATCH", f"/products/{product_id}", {"price": 2.5}, 200)
    check_data("R-3   the new price is saved", float(one("SELECT price FROM products WHERE id = :id", id=product_id)), 2.5)
    check("R-3   a product with orders cannot be deleted", "DELETE", f"/products/{product_id}", None, (409, error("The product has orders")))
    change("DELETE FROM orders WHERE product_id = :id", id=product_id)
    check("R-3   a product with no orders is deleted", "DELETE", f"/products/{product_id}", None, 204)


def run(parts):
    users = rows("SELECT id FROM users ORDER BY id LIMIT 2")
    if len(users) < 2:
        print("The check needs two rows in the table users. Load the course data again, as in the Env & DB course.")
        return False
    first, second = users[0]["id"], users[1]["id"]
    missing = max(one("SELECT max(id) FROM users"), one("SELECT max(id) FROM products"), one("SELECT max(id) FROM orders") or 0) + 1000000
    httpx2.get(URL + "/products?limit=1")
    product_id = change("INSERT INTO products (name, category, price, stock) VALUES (:mark, 'Check', 1.5, 5) RETURNING id", mark=MARK)
    try:
        httpx2.get(URL + "/products?limit=1")
        for number, stage in enumerate([stage_1, stage_2, stage_3], start=1):
            if number in parts:
                stage(first, second, product_id, missing)
    finally:
        clean_up()
    return True


parts = [int(word) for word in sys.argv[1:] if word in ["1", "2", "3"]] or [1, 2, 3]
try:
    finished = run(parts)
except httpx2.ConnectError:
    print("The check cannot connect to", URL)
    print("Start the server in the other terminal: fastapi dev main.py")
    sys.exit(1)
if not finished:
    sys.exit(1)
print("The check removed its product and its orders from the database.")
if not all(results):
    print(f"{results.count(False)} of {len(results)} checks failed.")
    sys.exit(1)
if parts != [1, 2, 3]:
    print(f"All {len(results)} checks of part {', '.join(str(part) for part in parts)} passed. Run the check with no number for all parts.")
else:
    print("The check does not read your code. Your reviewer checks the rules R-1 to R-5.")
    print(f"All {len(results)} checks passed.")
