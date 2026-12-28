import json

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import engine
from models import Order, Product


class Args(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class StockArgs(Args):
    product_id: int = Field(ge=1, le=2000000000)


class NameArgs(Args):
    name: str = Field(min_length=1, max_length=100, pattern="^[^\\x00]+$")


class OrderArgs(Args):
    order_id: int = Field(ge=1, le=2000000000)


class NoArgs(Args):
    pass


def get_stock(user, args):
    with Session(engine) as session:
        product = session.get(Product, args.product_id)
        if product is None:
            return {"error": "Product not found"}
        return {"name": product.name, "stock": product.stock}


def find_products(user, args):
    query = select(Product).where(Product.name.icontains(args.name, autoescape=True)).order_by(Product.id).limit(5)
    with Session(engine) as session:
        return [{"id": product.id, "name": product.name} for product in session.scalars(query)]


def get_order(user, args):
    query = select(Order).where(Order.id == args.order_id, Order.user_id == user.id)
    with Session(engine) as session:
        order = session.scalars(query).first()
        if order is None:
            return {"error": "Order not found"}
        product = session.get(Product, order.product_id)
        return {"id": order.id, "product": product.name, "quantity": order.quantity, "status": order.status}


def list_my_orders(user, args):
    query = (
        select(Order, Product)
        .join(Product, Product.id == Order.product_id)
        .where(Order.user_id == user.id)
        .order_by(Order.id.desc())
        .limit(5)
    )
    with Session(engine) as session:
        return [
            {"id": order.id, "product": product.name, "quantity": order.quantity, "status": order.status}
            for order, product in session.execute(query)
        ]


TOOLS = {
    "get_stock": (StockArgs, get_stock, "Get the name and the stock of one product, by the id of the product"),
    "find_products": (NameArgs, find_products, "Find products by a part of the name. It returns up to 5 products with id and name"),
    "get_order": (OrderArgs, get_order, "Get one order of the user who asks, by the id of the order"),
    "list_my_orders": (NoArgs, list_my_orders, "List the last 5 orders of the user who asks"),
}


def tool_list():
    return [
        {"type": "function", "function": {"name": name, "description": text, "parameters": form.model_json_schema()}}
        for name, (form, function, text) in TOOLS.items()
    ]


def run_tool(user, name, arguments):
    if name not in TOOLS:
        return json.dumps({"error": "Unknown tool"})
    form, function, text = TOOLS[name]
    try:
        args = form.model_validate_json(arguments)
    except ValidationError:
        return json.dumps({"error": "Wrong arguments"})
    return json.dumps(function(user, args))
