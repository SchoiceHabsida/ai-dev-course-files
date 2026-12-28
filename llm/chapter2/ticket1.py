import json

from llm import ask, connect

INSTRUCTIONS = (
    "You work for an online store. Find the category of the message of the customer. "
    "Answer in JSON with the keys category and urgent."
)

client, model = connect()
answer = ask(client, model, [
    {"role": "system", "content": INSTRUCTIONS},
    {"role": "user", "content": "My parcel did not arrive. I need it today!"},
])
print(answer)
ticket = json.loads(answer)
print(ticket["category"], ticket["urgent"])
