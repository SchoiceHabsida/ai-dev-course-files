import json

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import engine
from models import Product


class Args(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class StockArgs(Args):
    product_id: int = Field(ge=1, le=2000000000)


def get_stock(args):
    with Session(engine) as session:
        product = session.get(Product, args.product_id)
        if product is None:
            return {"error": "Product not found"}
        return {"name": product.name, "stock": product.stock}


TOOLS = {
    "get_stock": (StockArgs, get_stock, "Get the name and the stock of one product, by the id of the product"),
}


def tool_list():
    return [
        {"type": "function", "function": {"name": name, "description": text, "parameters": form.model_json_schema()}}
        for name, (form, function, text) in TOOLS.items()
    ]


def run_tool(name, arguments):
    if name not in TOOLS:
        return json.dumps({"error": "Unknown tool"})
    form, function, text = TOOLS[name]
    try:
        args = form.model_validate_json(arguments)
    except ValidationError:
        return json.dumps({"error": "Wrong arguments"})
    return json.dumps(function(args))
