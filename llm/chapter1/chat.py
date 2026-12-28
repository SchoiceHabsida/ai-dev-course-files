from openai import OpenAI

from llm_settings import settings

base_url, api_key, model = settings()
client = OpenAI(base_url=base_url, api_key=api_key, timeout=20, max_retries=0)


def ask(messages):
    response = client.chat.completions.create(model=model, messages=messages, max_tokens=200)
    return response.choices[0].message.content


print("model:", model)
print(ask([{"role": "user", "content": "My name is Ana."}]))
print(ask([{"role": "user", "content": "What is my name?"}]))
