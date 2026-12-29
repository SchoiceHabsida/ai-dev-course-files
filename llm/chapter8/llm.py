import json
import logging
import math
import time
from urllib.parse import urlsplit

import openai
from openai import OpenAI

from llm_settings import embed_settings, settings


logger = logging.getLogger("llm")
logger.propagate = False
TOTALS = {}


class ModelError(Exception):
    pass


def show_calls():
    if not logger.handlers:
        logger.addHandler(logging.StreamHandler())
    logger.setLevel(logging.INFO)


def token_number(usage, name):
    value = getattr(usage, name, None)
    return value if type(value) is int and value >= 0 else None


def record(kind, model, started, usage, status):
    line = {
        "kind": kind,
        "model": model,
        "seconds": round(time.monotonic() - started, 3),
        "input_tokens": token_number(usage, "prompt_tokens"),
        "output_tokens": token_number(usage, "completion_tokens"),
        "status": status,
    }
    logger.info(json.dumps(line))
    total = TOTALS.setdefault(kind, {"calls": 0, "failed": 0, "no_token_numbers": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0.0})
    total["calls"] += 1
    total["failed"] += status != "ok"
    total["no_token_numbers"] += status == "ok" and line["input_tokens"] is None
    total["input_tokens"] += line["input_tokens"] or 0
    total["output_tokens"] += line["output_tokens"] or 0
    total["seconds"] = round(total["seconds"] + line["seconds"], 3)


def connect(real=False, timeout=20):
    base_url, api_key, model = settings(real)
    print("model:", model)
    return OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0), model


def first_choice(client, model, messages, **options):
    started = time.monotonic()
    try:
        response = client.chat.completions.create(model=model, messages=messages, max_tokens=300, **options)
    except openai.APIStatusError as error:
        record("chat", model, started, None, f"status {error.status_code}")
        raise ModelError(f"the status code {error.status_code}") from None
    except openai.APIConnectionError:
        record("chat", model, started, None, "no connection")
        raise ModelError("no connection, or no answer in time") from None
    choice = response.choices[0] if response.choices else None
    problem = None
    if choice is None:
        problem = "the response has no answer"
    elif choice.message is None:
        problem = "the answer has no message"
    elif choice.finish_reason == "length":
        problem = "the answer was cut at the limit"
    elif getattr(choice.message, "refusal", None):
        problem = "the model refused the request"
    record("chat", model, started, getattr(response, "usage", None), "bad answer" if problem else "ok")
    if problem:
        raise ModelError(problem)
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


def connect_embed(real=False, timeout=20):
    base_url, api_key, model, size = embed_settings(real)
    host = urlsplit(base_url).hostname if real else "127.0.0.1"
    spec = {"host": host, "model": model, "size": size}
    print("embedding model:", model, "at", spec["host"])
    return OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0), spec


def usable(vector, size):
    if type(vector) is not list or len(vector) != size:
        return False
    if any(type(number) not in (int, float) or not math.isfinite(number) for number in vector):
        return False
    return any(number != 0 for number in vector)


def read_vectors(response, spec, count):
    vectors = []
    for position, item in enumerate(response.data if type(response.data) is list else []):
        if item is None:
            raise ModelError("the response has an empty entry")
        if item.index not in (None, position):
            return None, "the vectors are not in the order of the texts"
        vectors.append(item.embedding)
    if not vectors or len(vectors) != count:
        return None, "the response has another number of vectors"
    size = spec["size"] or (len(vectors[0]) if type(vectors[0]) is list else 0)
    if not all(usable(vector, size) for vector in vectors):
        return None, f"the response has a vector that is not a list of {size} numbers"
    return vectors, None


def embed(client, spec, texts):
    options = {"dimensions": spec["size"]} if spec["size"] else {}
    started = time.monotonic()
    try:
        response = client.embeddings.create(model=spec["model"], input=texts, encoding_format="float", **options)
    except openai.APIStatusError as error:
        record("embedding", spec["model"], started, None, f"status {error.status_code}")
        raise ModelError(f"the status code {error.status_code}") from None
    except openai.APIConnectionError:
        record("embedding", spec["model"], started, None, "no connection")
        raise ModelError("no connection, or no answer in time") from None
    vectors, problem = read_vectors(response, spec, len(texts))
    record("embedding", spec["model"], started, getattr(response, "usage", None), "bad answer" if problem else "ok")
    if problem:
        raise ModelError(problem)
    return vectors


def ask_stream(client, model, messages):
    started = time.monotonic()
    status = "stopped early"
    try:
        stream = client.chat.completions.create(model=model, messages=messages, max_tokens=300, stream=True)
        finish = None
        for part in stream:
            if not part.choices:
                continue
            if part.choices[0].delta.content:
                yield part.choices[0].delta.content
            finish = part.choices[0].finish_reason or finish
        if finish != "stop":
            status = "bad answer"
            raise ModelError("the stream ended before the answer was complete")
        status = "ok"
    except openai.APIStatusError as error:
        status = f"status {error.status_code}"
        raise ModelError(f"the status code {error.status_code}") from None
    except openai.APIConnectionError:
        status = "no connection"
        raise ModelError("no connection, or no answer in time") from None
    finally:
        record("chat", model, started, None, status)
