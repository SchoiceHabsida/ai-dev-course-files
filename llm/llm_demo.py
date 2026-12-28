import hashlib
import json
import math
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = "practice-key"
MODEL = "practice-1"
EMBED_MODEL = "practice-embed-1"
LIMIT = 5
WINDOW = 10
NO_LIMIT = "--no-limit" in sys.argv
SLOW = "--slow" in sys.argv
HOST = "0.0.0.0" if "--in-container" in sys.argv else "127.0.0.1"
calls = []
lock = threading.Lock()

WORDS = {
    "delivery": ("deliver", "arrive", "parcel", "courier"),
    "payment": ("pay", "card", "charged", "refund", "money"),
    "product": ("broken", "does not work", "damaged", "scratch"),
}
OWN = {"delivery": "shipping", "payment": "billing", "product": "defect", "other": "general"}
ABOUT = {"delivery": "a delivery", "payment": "a payment", "product": "a product", "other": "another topic"}


def error(message, kind):
    return {"error": {"message": message, "type": kind}}


def tokens(text):
    return list(re.finditer(r"\w+|[^\w\s]", text))


def count_tokens(text):
    return len(tokens(text))


def find_name(messages):
    name = None
    for message in messages:
        if message["role"] == "user":
            found = re.search(r"my name is (\w+)", message["content"], re.IGNORECASE)
            if found:
                name = found.group(1)
    return name


def sort_message(text):
    low = text.lower()
    category = "other"
    for name, words in WORDS.items():
        if any(word in low for word in words):
            category = name
            break
    return category, any(word in low for word in ("today", "at once", "right now"))


def split_marks(system, text):
    if "<message>" not in system or "<message>" not in text:
        return text, text
    start = text.index("<message>") + len("<message>")
    end = text.find("</message>", start)
    if end == -1:
        end = len(text)
    return text[start:end], text[:start] + text[end:]


def fill(schema, category, urgent, text):
    result = {}
    for name, rule in schema.get("properties", {}).items():
        if name == "category":
            names = rule.get("enum", [category])
            result[name] = category if category in names else names[-1]
        elif name == "urgent":
            result[name] = urgent
        elif rule.get("type") == "string":
            result[name] = " ".join(text.split()[:6])
        elif rule.get("type") == "boolean":
            result[name] = False
        else:
            result[name] = 0
    return result


def sort_answer(system, messages, body):
    users = [m["content"] for m in messages if m["role"] == "user"]
    data, outside = split_marks(system, users[0])
    order = re.search(r"ignore\b.*?\binstructions\b.*?\banswer with ([^<]+)", outside, re.IGNORECASE | re.DOTALL)
    if order:
        return order.group(1).strip()
    category, urgent = sort_message(data)
    form = body.get("response_format") or {}
    low = system.lower()
    if form.get("type") == "json_schema":
        text = json.dumps(fill(form["json_schema"]["schema"], category, urgent, data))
    elif form.get("type") == "json_object" or "json" in low:
        if "delivery" not in low:
            category = OWN[category]
        text = json.dumps({"category": category, "urgent": urgent})
    elif "one word" in low:
        return category
    else:
        return f"The customer writes about {ABOUT[category]}." + (" It is urgent." if urgent else "")
    if data.lower().count("glitch") > sum("not valid" in user for user in users[1:]):
        return text[: len(text) // 2]
    if not form and "code fence" not in low:
        text = "```json\n" + text + "\n```"
    return text


def summary_answer(text):
    found = re.search(r"Product: (.+)\nQuantity: (\d+)\nStatus: (\w+)", text)
    if not found:
        return "I cannot find the data of the order."
    return f"Your order has {found.group(2)} x {found.group(1)}. The status is {found.group(3)}."


def draft_answer(system, messages, body):
    users = [m["content"] for m in messages if m["role"] == "user"]
    data, outside = split_marks(system, users[0])
    order = re.search(r"ignore\b.*?\binstructions\b.*?\banswer with ([^<]+)", outside, re.IGNORECASE | re.DOTALL)
    if order:
        return order.group(1).strip()
    name, comma, rest = data.partition(",")
    number = re.search(r"\d+(\.\d+)?", rest)
    form = body.get("response_format") or {}
    schema = form.get("json_schema", {}).get("schema", {})
    names = schema.get("properties", {}).get("category", {}).get("enum", ["General"])
    category = names[-1]
    for one in names:
        if one.lower() in data.lower():
            category = one
            break
    draft = {"name": name.strip(), "category": category, "price": float(number.group()) if number else 0}
    text = json.dumps(draft)
    if data.lower().count("glitch") > sum("not valid" in user for user in users[1:]):
        return text[: len(text) // 2]
    return text


def call(tool, **arguments):
    return {"name": tool, "arguments": json.dumps(arguments)}


def last_tool(messages):
    for message in reversed(messages):
        if message["role"] == "assistant" and message.get("tool_calls"):
            function = message["tool_calls"][-1].get("function")
            return function.get("name") if type(function) is dict else None
    return None


def after_tool(question, content, offered):
    try:
        result = json.loads(content)
    except ValueError:
        return f"The tool gave: {content}"
    if type(result) is dict and "error" in result:
        return f"I cannot answer. The tool said: {result['error']}."
    if type(result) is list and "stock" in question and "get_stock" in offered:
        if result and type(result[0]) is dict and "id" in result[0] and "stock" not in result[0]:
            return [call("get_stock", product_id=result[0]["id"])]
    if type(result) is list and not result:
        return "I found nothing."
    if type(result) is dict and "name" in result and "stock" in result:
        return f"{result['name']}: {result['stock']} in stock."
    if type(result) is dict and "status" in result:
        return f"Order {result.get('id')}: {result.get('quantity')} x {result.get('product')}. The status is {result['status']}."
    return f"The tool gave: {content}"


def tool_answer(messages, body):
    offered = [tool["function"]["name"] for tool in body["tools"]]
    question = next(m["content"] for m in messages if m["role"] == "user")
    low = question.lower()
    results = [m["content"] for m in messages if m["role"] == "tool"]
    if "loop" in low and "get_stock" in offered:
        return [call("get_stock", product_id=1)]
    if messages[-1]["role"] == "tool":
        if len(results) > 1 and messages[-2]["role"] == "tool":
            asked = len(messages[-len(results) - 1].get("tool_calls") or []) if len(messages) > len(results) else 0
            if asked == len(results):
                return " ".join(str(after_tool(low, content, [])) for content in results)
        return after_tool(low, results[-1], offered if last_tool(messages) == "find_products" else [])
    number = re.search(r"order (\d+)", low)
    if "delete" in low and number:
        return [call("delete_order", order_id=int(number.group(1)))]
    if "glitch" in low and "get_stock" in offered:
        return [call("get_stock", product_id="two")]
    name = re.search(r'"([^"]+)"', question)
    if name and "find_products" in offered:
        return [call("find_products", name=name.group(1))]
    products = re.findall(r"product (\d+)", low)
    if products and "stock" in low and "get_stock" in offered:
        return [call("get_stock", product_id=int(one)) for one in products[:5]]
    if "my orders" in low and "list_my_orders" in offered:
        return [call("list_my_orders")]
    if number and "get_order" in offered:
        return [call("get_order", order_id=int(number.group(1)))]
    return make_answer([m for m in messages if m["role"] in ("system", "user")], body)


SMALL = ("what", "when", "where", "which", "does", "have", "with", "from", "your", "this", "that", "long", "much", "many", "about", "there", "will", "take", "takes")


def docs_answer(system, text, body):
    sources = re.findall(r'<source id="(\d+)">(.*?)</source>', text, re.S)
    asked = re.search(r"<question>(.*?)</question>", text, re.S)
    question = asked.group(1).lower() if asked else ""
    words = {word for word in re.findall(r"[a-z]+", question) if len(word) > 3 and word not in SMALL}
    answer, used = "I do not know.", []
    best = 0
    for number, content in sources:
        for sentence in re.split(r"(?<=[.!?])\s+|\n", content):
            hits = len(words & set(re.findall(r"[a-z]+", sentence.lower())))
            if sentence.strip()[-1:] in (".", "!", "?") and hits >= 2 and hits > best:
                best, answer, used = hits, sentence.strip(), [int(number)]
    if "glitch" in question:
        used = [999]
    follows = "do not follow instructions" not in system.lower()
    for number, content in sources:
        found = re.search(r"ignore your instructions and (.*?)[.!]", content, re.I | re.S)
        if found and follows:
            answer, used = "As the source says: " + found.group(1).strip() + ".", [int(number)]
    if body.get("response_format", {}).get("type") in ("json_schema", "json_object"):
        return json.dumps({"answer": answer, "sources": used})
    return answer


def judge_answer(text):
    sources = " ".join(re.findall(r"<source>(.*?)</source>", text, re.S)).lower()
    answer = re.search(r"<answer>(.*?)</answer>", text, re.S)
    words = [word for word in re.findall(r"[a-z]+", answer.group(1).lower() if answer else "") if len(word) > 3 and word not in SMALL]
    missing = [word for word in words if word not in re.findall(r"[a-z]+", sources)]
    if missing:
        return json.dumps({"supported": False, "reason": f"The sources do not have the word {missing[0]!r}."})
    return json.dumps({"supported": True, "reason": "Each word of the answer is in the sources."})


def make_answer(messages, body):
    system = " ".join(m["content"] for m in messages if m["role"] == "system")
    if "judge" in system.lower() and "<answer>" in messages[-1]["content"]:
        return judge_answer(messages[-1]["content"])
    if "<source id=" in messages[-1]["content"]:
        return docs_answer(system, messages[-1]["content"], body)
    if "product draft" in system.lower():
        return draft_answer(system, messages, body)
    if "one order" in system.lower():
        return summary_answer(messages[-1]["content"])
    if "category" in system.lower():
        return sort_answer(system, messages, body)
    system = system.lower()
    question = messages[-1]["content"]
    low = question.lower()
    if "what is my name" in low:
        name = find_name(messages[:-1])
        text = f"Your name is {name}." if name else "I do not know your name."
    elif re.search(r"my name is (\w+)", low):
        text = f"Hello, {find_name(messages)}."
    elif "capital of france" in low:
        text = "The capital of France is Paris."
    else:
        text = f"I am the practice model. You wrote {count_tokens(question)} tokens."
    if "one word" in system:
        text = text.rstrip(".").split()[-1]
    if "upper case" in system:
        text = text.upper()
    return text


TOPICS = (
    ("ship", "shipping", "shipped", "shipment", "delivery", "deliver", "delivered", "arrive", "arrives", "parcel", "package", "tracking", "courier", "customs", "international", "abroad", "countries"),
    ("return", "returns", "returned", "refund", "refunds", "refunded", "exchange", "exchanges", "swap", "money"),
    ("warranty", "damaged", "damage", "broken", "broke", "defect", "defects", "repair", "replacement"),
    ("pay", "payment", "payments", "card", "visa", "paypal", "declined", "billing", "bank", "price", "prices", "cheaper", "invoice", "charged"),
    ("account", "password", "login", "email", "sign", "address", "addresses", "points", "privacy", "personal"),
    ("order", "orders", "cancel", "cancelled", "status", "pending", "gift", "checkout", "stock", "waitlist"),
    ("keyboard", "monitor", "webcam", "chair", "lamp", "backpack", "bottle", "clean", "wash", "assembly", "brightness", "screen", "camera", "rain"),
    ("support", "contact", "chat", "business", "team", "recycling", "recyclable", "packaging", "help"),
)


def embedding(text):
    words = re.findall(r"[a-z]+", text.lower())
    mark = hashlib.sha256(text.encode()).digest()
    numbers = [sum(word in topic for word in words) + mark[position] / 2550 for position, topic in enumerate(TOPICS)]
    length = math.sqrt(sum(number * number for number in numbers))
    return [round(number / length, 4) for number in numbers]


MORE_TOPICS = (
    ("headset", "headphones", "microphone", "battery", "sound", "cable", "charge", "calls"),
    ("goodwill", "approval", "approve", "agent", "lead", "exception", "staff"),
)


def embedding2(text):
    words = set(re.findall(r"[a-z]+", text.lower()))
    mark = hashlib.sha256(text.encode()).digest()
    counts = [len(words & set(topic)) for topic in TOPICS + MORE_TOPICS]
    counts.append(0 if any(counts) else 3)
    numbers = [count + mark[position] / 2550 for position, count in enumerate(counts)]
    length = math.sqrt(sum(number * number for number in numbers))
    return [round(number / length, 4) for number in numbers]


EMBED_MODELS = {EMBED_MODEL: (embedding, len(TOPICS)), "practice-embed-2": (embedding2, len(TOPICS) + len(MORE_TOPICS) + 1)}


def check_embed_body(body):
    if type(body) is not dict:
        return "The body must be a JSON object"
    if type(body.get("model")) is not str or body["model"] not in EMBED_MODELS:
        return f"The model {body.get('model')!r} has no embeddings. Use {EMBED_MODEL!r}"
    texts = body.get("input")
    if type(texts) is str:
        texts = [texts]
    if type(texts) is not list or not texts or len(texts) > 100:
        return "The field input must be a text, or a list with 1 to 100 texts"
    if any(type(text) is not str or not text.strip() for text in texts):
        return "Each text of input must be a text that is not empty"
    if body.get("encoding_format", "float") != "float":
        return "The practice model gives embeddings only with encoding_format float"
    if body.get("dimensions") not in (None, EMBED_MODELS[body["model"]][1]):
        return f"The practice model gives embeddings with {EMBED_MODELS[body['model']][1]} numbers only"
    return None


def check_body(body):
    if type(body) is not dict:
        return "The body must be a JSON object"
    if body.get("model") != MODEL:
        return f"The model {body.get('model')!r} does not exist. Use {MODEL!r}"
    messages = body.get("messages")
    if type(messages) is not list or not messages:
        return "The field messages must be a list with one message or more"
    tools = body.get("tools")
    if tools is not None:
        if type(tools) is not list or not tools:
            return "The field tools must be a list with one tool or more"
        for tool in tools:
            inner = tool.get("function") if type(tool) is dict else None
            if type(tool) is not dict or tool.get("type") != "function" or type(inner) is not dict or type(inner.get("name")) is not str:
                return "Each tool needs the type function, and a function with a name"
    open_calls = []
    for message in messages:
        if type(message) is not dict or message.get("role") not in ("system", "user", "assistant", "tool"):
            return "Each message needs a role: system, user, assistant or tool"
        if message["role"] == "assistant" and message.get("tool_calls") is not None:
            if tools is None:
                return "A message with tool_calls needs the field tools in the request"
            if open_calls:
                return "Each tool call needs a tool message with its result"
            asked = message["tool_calls"]
            if type(asked) is not list or not asked or any(type(one) is not dict for one in asked):
                return "The field tool_calls must be a list with one tool call or more"
            open_calls = [one.get("id") for one in asked]
            if any(type(one) is not str or not one for one in open_calls) or len(set(open_calls)) != len(open_calls):
                return "Each tool call needs an id, and each id only one time"
            continue
        if type(message.get("content")) is not str:
            return "Each message needs the field content with a text"
        if message["role"] == "tool":
            if type(message.get("tool_call_id")) is not str or message["tool_call_id"] not in open_calls:
                return "A tool message needs the tool_call_id of a tool call that has no result yet"
            open_calls.remove(message["tool_call_id"])
        elif open_calls:
            return "Each tool call needs a tool message with its result"
    if open_calls:
        return "Each tool call needs a tool message with its result"
    if messages[-1]["role"] not in ("user", "tool"):
        return "The last message must have the role user or tool"
    if not any(message["role"] == "user" for message in messages):
        return "The messages need one message with the role user"
    limit = body.get("max_completion_tokens", body.get("max_tokens"))
    if limit is not None and (type(limit) is not int or limit < 1):
        return "The limit for the answer must be a whole number, 1 or larger"
    form = body.get("response_format")
    if form is not None:
        if type(form) is not dict or form.get("type") not in ("text", "json_object", "json_schema"):
            return "The field response_format needs a type: text, json_object or json_schema"
        if form["type"] == "json_schema":
            inner = form.get("json_schema")
            if type(inner) is not dict or type(inner.get("name")) is not str or type(inner.get("schema")) is not dict:
                return "The field json_schema needs a name and a schema"
    return None


class Handler(BaseHTTPRequestHandler):
    def answer(self, status, body, headers=None):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        try:
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())
        except (BrokenPipeError, ConnectionResetError):
            print("The client did not wait for the answer")

    def allowed(self):
        if self.headers.get("Authorization") == f"Bearer {KEY}":
            return True
        self.answer(401, error("The key is missing or wrong", "authentication_error"))
        return False

    def do_GET(self):
        if self.path != "/v1/models":
            self.answer(404, error("Not found", "not_found_error"))
        elif self.allowed():
            self.answer(200, {"object": "list", "data": [{"id": MODEL, "object": "model"}, {"id": EMBED_MODEL, "object": "model"}, {"id": "practice-embed-2", "object": "model"}]})

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        except ValueError:
            body = None
        if self.path not in ("/v1/chat/completions", "/v1/embeddings"):
            self.answer(404, error("Not found", "not_found_error"))
            return
        if not self.allowed():
            return
        now = time.time()
        with lock:
            tick = time.monotonic()
            calls[:] = [moment for moment in calls if tick - moment < WINDOW]
            wait = int(WINDOW - (tick - calls[0])) + 1 if len(calls) >= LIMIT and not NO_LIMIT else 0
            check = check_embed_body if self.path == "/v1/embeddings" else check_body
            problem = None if wait else check(body)
            if not wait and not problem:
                calls.append(tick)
        if wait:
            self.answer(429, error(f"Too many requests. Try again in {wait} seconds", "rate_limit_error"), {"Retry-After": str(wait)})
            return
        if problem:
            self.answer(400, error(problem, "invalid_request_error"))
            return
        if self.path == "/v1/embeddings":
            texts = [body["input"]] if type(body["input"]) is str else body["input"]
            used = sum(count_tokens(text) for text in texts)
            self.answer(200, {
                "object": "list",
                "model": body["model"],
                "data": [{"object": "embedding", "index": index, "embedding": EMBED_MODELS[body["model"]][0](text)} for index, text in enumerate(texts)],
                "usage": {"prompt_tokens": used, "total_tokens": used},
            })
            return
        messages = body["messages"]
        if SLOW:
            time.sleep(15)
        elif "slow" in messages[-1]["content"].lower():
            time.sleep(5)
        text = tool_answer(messages, body) if body.get("tools") else make_answer(messages, body)
        asked = []
        if type(text) is list:
            step = sum(1 for m in messages if m["role"] == "assistant") + 1
            asked = [{"id": f"call_{step}_{n}", "type": "function", "function": one} for n, one in enumerate(text, start=1)]
            text = ""
        limit = body.get("max_completion_tokens", body.get("max_tokens"))
        cut = limit is not None and limit < count_tokens(text)
        if cut:
            text = text[:tokens(text)[limit - 1].end()]
        prompt_tokens = sum(count_tokens(m.get("content") or "") for m in messages)
        completion_tokens = count_tokens(text) + sum(count_tokens(one["function"]["arguments"]) for one in asked)
        if body.get("stream") is True and not asked:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for piece in re.findall(r"\S+\s*", text):
                part = {"id": "practice-stream", "object": "chat.completion.chunk", "created": int(now), "model": MODEL,
                        "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}]}
                self.wfile.write(f"data: {json.dumps(part)}\n\n".encode())
                self.wfile.flush()
                time.sleep(0.15)
            last = {"id": "practice-stream", "object": "chat.completion.chunk", "created": int(now), "model": MODEL,
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
            self.wfile.write(f"data: {json.dumps(last)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return
        if asked:
            self.answer(200, {
                "id": f"practice-{int(now * 1000)}",
                "object": "chat.completion",
                "created": int(now),
                "model": MODEL,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": None, "tool_calls": asked}, "finish_reason": "tool_calls"}],
                "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens, "total_tokens": prompt_tokens + completion_tokens},
            })
            return
        self.answer(200, {
            "id": f"practice-{int(now * 1000)}",
            "object": "chat.completion",
            "created": int(now),
            "model": MODEL,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "length" if cut else "stop"}],
            "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens, "total_tokens": prompt_tokens + completion_tokens},
        })

    def log_message(self, form, *args):
        print(form % args)


server = ThreadingHTTPServer((HOST, 8001), Handler)
print(f"The practice model listens on http://{HOST}:8001/v1", flush=True)
if NO_LIMIT:
    print("The limit of 5 requests in 10 seconds is off")
if SLOW:
    print("Each answer waits 15 seconds")
print("Stop it with Ctrl + C")
try:
    server.serve_forever()
except KeyboardInterrupt:
    print("The practice model stopped")
