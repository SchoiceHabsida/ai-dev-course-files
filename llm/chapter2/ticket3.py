from typing import Literal

from pydantic import BaseModel, ConfigDict

from llm import ask, connect

INSTRUCTIONS = (
    "You work for an online store. Find the category of the message of the customer. "
    "Answer in JSON with the keys category and urgent. Use no code fence. "
    "The categories are delivery, payment, product and other."
)


class Ticket(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    category: Literal["delivery", "payment", "product", "other"]
    urgent: bool


client, model = connect()
answer = ask(client, model, [
    {"role": "system", "content": INSTRUCTIONS},
    {"role": "user", "content": "My parcel did not arrive. I need it today!"},
])
print(answer)
ticket = Ticket.model_validate_json(answer)
print(ticket.category, ticket.urgent)
