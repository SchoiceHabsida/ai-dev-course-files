import httpx2

API = "http://127.0.0.1:8000"
USER = {"email": "llm-student@example.com", "full_name": "LLM Student", "password": "a-practice-password-1"}


def must(response, *codes):
    if response.status_code not in codes:
        raise SystemExit(f"{response.request.method} {response.request.url.path}: {response.status_code}")
    return response.json()


def main():
    must(httpx2.post(f"{API}/users", json=USER), 201, 409)
    login = must(httpx2.post(f"{API}/login", json={"email": USER["email"], "password": USER["password"]}), 200)
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    orders = must(httpx2.get(f"{API}/orders", headers=headers), 200)
    if orders["total"] == 0:
        order_id = must(httpx2.post(f"{API}/orders", json={"product_id": 2, "quantity": 3}, headers=headers), 201)["id"]
    else:
        order_id = orders["items"][0]["id"]

    for path in [f"/orders/{order_id}/summary", "/orders/1/summary", "/orders/999999/summary"]:
        response = httpx2.get(f"{API}{path}", headers=headers, timeout=30)
        print(path, response.status_code, response.text)


if __name__ == "__main__":
    main()
