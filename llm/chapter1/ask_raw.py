import httpx2

response = httpx2.post(
    "http://127.0.0.1:8001/v1/chat/completions",
    headers={"Authorization": "Bearer practice-key"},
    json={
        "model": "practice-1",
        "messages": [
            {"role": "user", "content": "What is the capital of France?"},
        ],
    },
)
print(response.status_code)
print(response.json())
