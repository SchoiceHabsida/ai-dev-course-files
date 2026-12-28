from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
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


class ProductList(BaseModel):
    items: list[ProductOut]
    total: int


@app.get("/products", response_model=ProductList)
def list_products(limit: int = Query(default=10, ge=1, le=100), offset: int = Query(default=0, ge=0, le=1000000)):
    with Session(engine) as session:
        items = session.scalars(select(Product).order_by(Product.id).limit(limit).offset(offset)).all()
        total = session.scalar(select(func.count()).select_from(Product))
    return {"items": items, "total": total}


@app.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int):
    with Session(engine) as session:
        product = session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product
