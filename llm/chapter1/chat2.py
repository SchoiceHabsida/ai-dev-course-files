from openai import OpenAI

from llm_settings import settings

base_url, api_key, model = settings()
client = OpenAI(base_url=base_url, api_key=api_key, timeout=20, max_retries=0)


def ask(messages):
    response = client.chat.completions.create(model=model, messages=messages, max_tokens=200)
    print("input tokens:", response.usage.prompt_tokens)
    return response.choices[0].message.content


print("model:", model)
history = []
for question in ["My name is Ana.", "What is my name?"]:
    history.append({"role": "user", "content": question})
    answer = ask(history)
    history.append({"role": "assistant", "content": answer})
    print(answer)
print(len(history), "messages")
