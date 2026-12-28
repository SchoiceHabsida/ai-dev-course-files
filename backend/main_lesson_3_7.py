from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

app = FastAPI(title="Store API")

products = [
    {"id": 1, "name": "Nova Laptop Stand", "price": 6.54},
    {"id": 2, "name": "Pulse Keyboard", "price": 246.13},
    {"id": 3, "name": "Vertex Headset", "price": 5.52},
    {"id": 4, "name": "Quartz Backpack", "price": 309.08},
]
counter = {"last_id": 4}


class ProductIn(BaseModel):
    name: str = Field(min_length=1)
    price: float = Field(ge=0, le=100000)


class PriceChange(BaseModel):
    price: float = Field(ge=0, le=100000)


@app.get("/products")
def list_products(limit: int = Query(default=10, ge=1, le=100), offset: int = Query(default=0, ge=0)):
    return {"items": products[offset : offset + limit], "total": len(products)}


@app.get("/products/{product_id}")
def get_product(product_id: int):
    for product in products:
        if product["id"] == product_id:
            return product
    raise HTTPException(status_code=404, detail="Product not found")


@app.post("/products", status_code=201)
def create_product(product: ProductIn):
    counter["last_id"] += 1
    new_product = {"id": counter["last_id"], "name": product.name, "price": product.price}
    products.append(new_product)
    return new_product


@app.patch("/products/{product_id}")
def change_price(product_id: int, change: PriceChange):
    for product in products:
        if product["id"] == product_id:
            product["price"] = change.price
            return product
    raise HTTPException(status_code=404, detail="Product not found")


@app.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int):
    for product in products:
        if product["id"] == product_id:
            products.remove(product)
            return
    raise HTTPException(status_code=404, detail="Product not found")
