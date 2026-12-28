import openai
from openai import OpenAI

from llm_settings import settings

base_url, api_key, model = settings()
client = OpenAI(base_url=base_url, api_key=api_key, timeout=20, max_retries=0)

print("model:", model)
try:
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "Answer in one word."},
            {"role": "user", "content": "What is the capital of France?"},
        ],
        max_tokens=200,
    )
except openai.APIStatusError as error:
    raise SystemExit(f"ERROR: the status code {error.status_code}")
except openai.APIConnectionError:
    raise SystemExit(f"ERROR: no answer from {base_url}")
print(response.choices[0].message.content)
print(response.usage.prompt_tokens, response.usage.completion_tokens)
