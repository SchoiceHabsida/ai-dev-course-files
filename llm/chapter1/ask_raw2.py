import httpx2

response = httpx2.post(
    "http://127.0.0.1:8001/v1/chat/completions",
    headers={"Authorization": "Bearer practice-key"},
    json={
        "model": "practice-1",
        "messages": [
            {"role": "system", "content": "Answer in one word."},
            {"role": "user", "content": "What is the capital of France?"},
        ],
    },
)
print(response.status_code)
body = response.json()
if response.status_code == 200:
    print(body["choices"][0]["message"]["content"])
    print(body["usage"])
else:
    print(body)
