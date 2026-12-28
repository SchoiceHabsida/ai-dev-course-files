import openai
from openai import OpenAI

from llm_settings import settings


class ModelError(Exception):
    pass


def connect(real=False, timeout=20):
    base_url, api_key, model = settings(real)
    print("model:", model)
    return OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0), model


def first_choice(client, model, messages, **options):
    try:
        response = client.chat.completions.create(model=model, messages=messages, max_tokens=300, **options)
    except openai.APIStatusError as error:
        raise ModelError(f"the status code {error.status_code}") from None
    except openai.APIConnectionError:
        raise ModelError("no connection, or no answer in time") from None
    if not response.choices:
        raise ModelError("the response has no answer")
    choice = response.choices[0]
    if choice.finish_reason == "length":
        raise ModelError("the answer was cut at the limit")
    if getattr(choice.message, "refusal", None):
        raise ModelError("the model refused the request")
    return choice


def text_of(choice):
    if choice.finish_reason != "stop":
        raise ModelError("the model did not finish a text answer")
    text = choice.message.content
    if not isinstance(text, str) or not text.strip():
        raise ModelError("the answer has no text")
    return text


def ask(client, model, messages, response_format=None):
    options = {"response_format": response_format} if response_format else {}
    return text_of(first_choice(client, model, messages, **options))


def ask_tools(client, model, messages, tools):
    choice = first_choice(client, model, messages, tools=tools)
    if not choice.message.tool_calls:
        return {"role": "assistant", "content": text_of(choice)}
    if choice.finish_reason not in ("tool_calls", "stop"):
        raise ModelError("the model did not finish its tool calls")
    message = choice.message.model_dump(exclude_none=True)
    ids = []
    for call in message["tool_calls"]:
        function = call.get("function")
        complete = (
            call.get("type") == "function"
            and isinstance(call.get("id"), str)
            and call["id"] != ""
            and isinstance(function, dict)
            and isinstance(function.get("name"), str)
            and isinstance(function.get("arguments"), str)
        )
        if not complete or call["id"] in ids:
            raise ModelError("a tool call of the model is not complete")
        ids.append(call["id"])
    return message
