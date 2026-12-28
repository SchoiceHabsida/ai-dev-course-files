from llm import connect

QUESTION = "What is the stock of product 2?"


def main():
    client, model = connect()
    messages = [{"role": "user", "content": QUESTION}]
    response = client.chat.completions.create(model=model, messages=messages, max_tokens=300)
    print(response.choices[0].finish_reason)
    print(response.choices[0].message.content)


if __name__ == "__main__":
    main()
