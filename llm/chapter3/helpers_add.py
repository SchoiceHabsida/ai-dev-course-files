class FakeModel:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def ask(self, client, model, messages, response_format=None):
        self.calls.append(list(messages))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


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
