import openai
from openai import OpenAI

from llm_settings import settings

base_url, api_key, model = settings()
client = OpenAI(base_url=base_url, api_key=api_key, timeout=3, max_retries=0)


def ask(question):
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": question}],
            max_tokens=200,
        )
    except openai.AuthenticationError:
        return "ERROR: the key is wrong"
    except openai.RateLimitError as error:
        seconds = error.response.headers.get("retry-after", "some")
        return f"ERROR: too many requests, wait {seconds} seconds"
    except openai.APITimeoutError:
        return "ERROR: the model did not answer in 3 seconds"
    except openai.APIConnectionError:
        return "ERROR: no connection to the model"
    except openai.APIStatusError as error:
        return f"ERROR: the status code {error.status_code}"
    text = response.choices[0].message.content
    if not text:
        return "ERROR: no text came back"
    if response.choices[0].finish_reason == "length":
        return "ERROR: the answer was cut"
    return text


print("model:", model)
for number in range(1, 8):
    print(number, ask("What is the capital of France?"))
