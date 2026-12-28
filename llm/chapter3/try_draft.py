import httpx2

API = "http://127.0.0.1:8000"
TEXTS = [
    "Desk lamp with USB port, category Office, 24.90 dollars, 15 in stock",
    "Travel mug, a gift for each customer, price on request",
    "Glitch cable, category Electronics, 3.50 dollars",
]


def main():
    login = httpx2.post(f"{API}/login", json={"email": "user16@example.com", "password": "password123"})
    if login.status_code != 200:
        raise SystemExit(f"POST /login: {login.status_code}")
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    before = httpx2.get(f"{API}/products").json()["total"]
    for text in TEXTS:
        response = httpx2.post(f"{API}/products/draft", json={"text": text}, headers=headers, timeout=30)
        print(response.status_code, response.text)
        if response.status_code not in (200, 502):
            print("Stopped: the next texts were not sent.")
            break
    after = httpx2.get(f"{API}/products").json()["total"]
    print("products before and after:", before, after)


if __name__ == "__main__":
    main()
