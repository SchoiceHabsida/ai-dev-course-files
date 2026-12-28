from fastapi import FastAPI, HTTPException

app = FastAPI(title="Store API")

products = [
    {"id": 1, "name": "Nova Laptop Stand", "price": 6.54},
    {"id": 2, "name": "Pulse Keyboard", "price": 246.13},
    {"id": 3, "name": "Vertex Headset", "price": 5.52},
    {"id": 4, "name": "Quartz Backpack", "price": 309.08},
]


@app.get("/products")
def list_products(limit: int = 10, offset: int = 0):
    return {"items": products[offset : offset + limit], "total": len(products)}


@app.get("/products/{product_id}")
def get_product(product_id: int):
    for product in products:
        if product["id"] == product_id:
            return product
    raise HTTPException(status_code=404, detail="Product not found")
