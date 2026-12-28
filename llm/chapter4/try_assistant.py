import httpx2

API = "http://127.0.0.1:8000"
USER = {"email": "llm-student@example.com", "password": "a-practice-password-1"}


def main():
    login = httpx2.post(f"{API}/login", json=USER)
    if login.status_code != 200:
        raise SystemExit(f"POST /login: {login.status_code}")
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    listed = httpx2.get(f"{API}/orders", headers=headers)
    if listed.status_code != 200:
        raise SystemExit(f"GET /orders: {listed.status_code}")
    orders = listed.json()
    if orders["total"] == 0:
        raise SystemExit("The practice user has no order. Run try_summary.py of lesson 3.1 first.")
    mine = orders["items"][0]["id"]

    questions = [
        f"What is the status of order {mine}?",
        "What is the status of order 1?",
        'What is the stock of "Nova Headset 2"?',
    ]
    for question in questions:
        response = httpx2.post(f"{API}/assistant", json={"question": question}, headers=headers, timeout=60)
        print(question)
        print(response.status_code, response.text)
        if response.status_code not in (200, 502):
            print("Stopped: the next questions were not sent.")
            break


if __name__ == "__main__":
    main()
