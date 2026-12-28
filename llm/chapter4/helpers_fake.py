class FakeModel:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []
        self.tools = []

    def ask(self, client, model, messages, response_format=None):
        self.calls.append(copy.deepcopy(messages))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def ask_tools(self, client, model, messages, tools):
        self.tools.append(copy.deepcopy(tools))
        return self.ask(client, model, messages)


def tool_calls(*calls):
    listed = [
        {"id": f"call_{number}", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}
        for number, (name, arguments) in enumerate(calls, start=1)
    ]
    return {"role": "assistant", "content": None, "tool_calls": listed}


def tool_call(name, **arguments):
    return tool_calls((name, arguments))


def text(content):
    return {"role": "assistant", "content": content}
