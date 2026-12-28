from llm import ask, connect

INSTRUCTIONS = "You work for an online store. Say which category the message of the customer has."
MESSAGES = [
    "My parcel did not arrive. I need it today!",
    "You charged my card two times.",
    "Do you have a shop in Lisbon?",
]

client, model = connect()
for message in MESSAGES:
    answer = ask(client, model, [
        {"role": "system", "content": INSTRUCTIONS},
        {"role": "user", "content": message},
    ])
    print(answer)
