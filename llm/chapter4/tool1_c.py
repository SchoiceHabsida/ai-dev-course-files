import json

from llm import connect

QUESTION = "What is the stock of product 2?"
STOCK = {2: {"name": "Nova Headset 2", "stock": 252}}

TOOLS = [{
    "type": "function",
    "function": {
        "name": "get_stock",
        "description": "Get the name and the stock of one product of the store",
        "parameters": {
            "type": "object",
            "properties": {"product_id": {"type": "integer"}},
            "required": ["product_id"],
        },
    },
}]


def run(name, arguments):
    if name != "get_stock":
        return {"error": "Unknown tool"}
    try:
        values = json.loads(arguments)
    except ValueError:
        return {"error": "Wrong arguments"}
    if type(values) is not dict or type(values.get("product_id")) is not int:
        return {"error": "Wrong arguments"}
    if values["product_id"] not in STOCK:
        return {"error": "Product not found"}
    return STOCK[values["product_id"]]


def main():
    client, model = connect()
    messages = [{"role": "user", "content": QUESTION}]
    response = client.chat.completions.create(model=model, messages=messages, tools=TOOLS, max_tokens=300)
    choice = response.choices[0]
    print(choice.finish_reason)
    print(choice.message.content)
    if not choice.message.tool_calls:
        return

    messages.append(choice.message.model_dump(exclude_none=True))
    for call in choice.message.tool_calls:
        print(call.id, call.function.name, call.function.arguments)
        result = run(call.function.name, call.function.arguments)
        messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
    response = client.chat.completions.create(model=model, messages=messages, tools=TOOLS, max_tokens=300)
    print(response.choices[0].finish_reason)
    print(response.choices[0].message.content)


if __name__ == "__main__":
    main()
