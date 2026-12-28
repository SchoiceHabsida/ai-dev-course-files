import os

import httpx2

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
ASK_PATH = "/assistant"
NO_API = "The assistant does not answer. Try again in one minute."
MESSAGES = {
    401: "Your login is no longer valid. Log in again.",
    422: "The question is empty or too long.",
    429: "You reached the limit of questions for today.",
}


def login(email, password):
    try:
        response = httpx2.post(f"{API_URL}/login", json={"email": email, "password": password}, timeout=70)
        if response.status_code == 200:
            return response.json()["access_token"], "You are logged in."
    except (httpx2.HTTPError, ValueError, KeyError):
        return "", NO_API
    if response.status_code in (401, 422):
        return "", "The email or the password is wrong."
    return "", NO_API


def show(body):
    return body["answer"]


def ask(token, question):
    try:
        response = httpx2.post(
            f"{API_URL}{ASK_PATH}",
            json={"question": question},
            headers={"Authorization": f"Bearer {token}"},
            timeout=70,
        )
        if response.status_code == 200:
            return show(response.json()), True
    except (httpx2.HTTPError, ValueError, KeyError, TypeError):
        return NO_API, True
    text = MESSAGES.get(response.status_code, "The assistant is not available. Try again later.")
    return text, response.status_code != 401
