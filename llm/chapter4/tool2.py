import tools
from llm import ModelError, ask_tools, connect

QUESTION = "What is the stock of product 2?"


def main(real=False):
    client, model = connect(real)
    messages = [{"role": "user", "content": QUESTION}]
    try:
        message = ask_tools(client, model, messages, tools.tool_list())
        if "tool_calls" not in message:
            print("answer with no tool:", message["content"])
            return
        messages.append(message)
        for call in message["tool_calls"]:
            name, arguments = call["function"]["name"], call["function"]["arguments"]
            result = tools.run_tool(name, arguments)
            print("tool:", name, arguments)
            print("result:", result)
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
        message = ask_tools(client, model, messages, tools.tool_list())
    except ModelError as error:
        print("ModelError:", error)
        return
    if "tool_calls" in message:
        print("The model asks for one more tool. Lesson 4.4 handles this case.")
    else:
        print("answer:", message["content"])


if __name__ == "__main__":
    main()
