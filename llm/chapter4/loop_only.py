def answer_question(question, max_steps=4):
    messages = [
        {"role": "system", "content": ASSISTANT_INSTRUCTIONS},
        {"role": "user", "content": question},
    ]
    for step in range(max_steps):
        message = ask_tools(client, model, messages, tools.tool_list())
        messages.append(message)
        if "tool_calls" not in message:
            return message["content"]
        if step == max_steps - 1:
            break
        if len(message["tool_calls"]) > 3:
            raise AnswerError("the model asked for too many tools in one step")
        for call in message["tool_calls"]:
            name = call["function"]["name"]
            print("tool:", name if name in tools.TOOLS else "unknown")
            result = tools.run_tool(name, call["function"]["arguments"])
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
    raise AnswerError("the model did not finish in the allowed steps")
