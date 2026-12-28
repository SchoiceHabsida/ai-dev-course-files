from llm import connect

QUESTION = "What is the stock of product 2?"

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


def main():
    client, model = connect()
    messages = [{"role": "user", "content": QUESTION}]
    response = client.chat.completions.create(model=model, messages=messages, tools=TOOLS, max_tokens=300)
    choice = response.choices[0]
    print(choice.finish_reason)
    print(choice.message.content)
    for call in choice.message.tool_calls or []:
        print(call.id, call.function.name, call.function.arguments)


if __name__ == "__main__":
    main()
