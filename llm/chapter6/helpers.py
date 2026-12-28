import copy
import json

from sqlalchemy import select
from sqlalchemy import text as sql
from sqlalchemy.orm import Session

import assistant
import docs
from auth import make_token
from database import engine
from models import Order, Product, User


def add_user(email, role="member"):
    with Session(engine) as session:
        user = User(email=email, full_name="Test User", hashed_password="no password", role=role)
        session.add(user)
        session.commit()
        return {"Authorization": f"Bearer {make_token(user.id)}"}


def count_products():
    with Session(engine) as session:
        return len(session.scalars(select(Product)).all())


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


def add_order(email, product_name="Desk Lamp", quantity=2, status="paid"):
    with Session(engine) as session:
        user = session.scalars(select(User).where(User.email == email)).one()
        product = Product(name=product_name, category="Office", price=20, stock=5)
        session.add(product)
        session.flush()
        order = Order(user_id=user.id, product_id=product.id, quantity=quantity, status=status)
        session.add(order)
        session.commit()
        return order.id


class FakeEmbed:
    def __init__(self, words):
        self.words = words
        self.calls = []

    def vector(self, text):
        hits = [1.0 if word in text.lower() else 0.0 for word in self.words]
        return hits + [0.0 if any(hits) else 1.0]

    def embed(self, client, spec, texts):
        self.calls.append(list(texts))
        return [self.vector(text) for text in texts]


def add_document(fake, title, content, audience="public"):
    with engine.begin() as connection:
        values = {"title": title, "content": content, "metadata": json.dumps({"audience": audience})}
        connection.execute(sql("INSERT INTO documents (title, content, metadata) VALUES (:title, :content, CAST(:metadata AS jsonb))"), values)
        docs.index_documents(connection, assistant.embed_spec, lambda texts: fake.embed(None, None, texts))
