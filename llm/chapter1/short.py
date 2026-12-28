from openai import OpenAI

from llm_settings import settings

base_url, api_key, model = settings()
client = OpenAI(base_url=base_url, api_key=api_key, timeout=20, max_retries=0)

response = client.chat.completions.create(
    model=model,
    messages=[{"role": "user", "content": "What is the capital of France?"}],
    max_tokens=3,
)
print("model:", model)
print(response.choices[0].message.content)
print(response.choices[0].finish_reason)
