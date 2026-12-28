from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import engine
from models import Product

app = FastAPI(title="Store API")


class ProductOut(BaseModel):
    id: int
    name: str
    category: str
    price: float
    stock: int


@app.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int):
    with Session(engine) as session:
        product = session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product
