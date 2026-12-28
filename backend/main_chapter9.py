from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from auth import check_password, current_admin, current_user, hash_password, make_token
from database import engine
from models import Product, User

app = FastAPI(title="Store API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500"],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


class ProductIn(BaseModel):
    name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    price: float = Field(ge=0, le=100000)
    stock: int = Field(default=0, ge=0, le=1000000)


class PriceChange(BaseModel):
    price: float = Field(ge=0, le=100000)


class ProductOut(BaseModel):
    id: int
    name: str
    category: str
    price: float
    stock: int


class ProductList(BaseModel):
    items: list[ProductOut]
    total: int


class UserIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8, max_length=72)


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str


class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class TokenOut(BaseModel):
    access_token: str
    token_type: str


@app.get("/health")
def health():
    try:
        with Session(engine) as session:
            session.execute(text("SELECT 1"))
    except OperationalError:
        raise HTTPException(status_code=503, detail="The database does not answer")
    return {"status": "ok"}


@app.get("/products", response_model=ProductList)
def list_products(
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1000000),
    category: str | None = None,
):
    items_query = select(Product).order_by(Product.id)
    count_query = select(func.count()).select_from(Product)
    if category is not None:
        items_query = items_query.where(Product.category == category)
        count_query = count_query.where(Product.category == category)
    with Session(engine) as session:
        items = session.scalars(items_query.limit(limit).offset(offset)).all()
        total = session.scalar(count_query)
    return {"items": items, "total": total}


@app.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int):
    with Session(engine) as session:
        product = session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@app.post("/products", status_code=201, response_model=ProductOut)
def create_product(data: ProductIn, authorization: str | None = Header(default=None)):
    current_admin(authorization)
    with Session(engine) as session:
        product = Product(name=data.name, category=data.category, price=data.price, stock=data.stock)
        session.add(product)
        session.commit()
        session.refresh(product)
    return product


@app.patch("/products/{product_id}", response_model=ProductOut)
def change_price(product_id: int, change: PriceChange, authorization: str | None = Header(default=None)):
    current_admin(authorization)
    with Session(engine) as session:
        product = session.get(Product, product_id)
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")
        product.price = change.price
        session.commit()
        session.refresh(product)
    return product


@app.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, authorization: str | None = Header(default=None)):
    current_admin(authorization)
    with Session(engine) as session:
        product = session.get(Product, product_id)
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")
        session.delete(product)
        try:
            session.commit()
        except IntegrityError:
            raise HTTPException(status_code=409, detail="The product has orders")


@app.post("/users", status_code=201, response_model=UserOut)
def register(data: UserIn):
    if len(data.password.encode()) > 72:
        raise HTTPException(status_code=422, detail="The password is too long")
    with Session(engine) as session:
        user = User(email=data.email.lower(), full_name=data.full_name, hashed_password=hash_password(data.password))
        session.add(user)
        try:
            session.commit()
        except IntegrityError:
            raise HTTPException(status_code=409, detail="The email is in use")
        session.refresh(user)
    return user


@app.post("/login", response_model=TokenOut)
def login(data: LoginIn):
    with Session(engine) as session:
        user = session.scalars(select(User).where(User.email == data.email.lower())).first()
    if user is None or not check_password(data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Wrong email or password")
    return {"access_token": make_token(user.id), "token_type": "bearer"}


@app.get("/me", response_model=UserOut)
def get_me(authorization: str | None = Header(default=None)):
    return current_user(authorization)


@app.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: int, authorization: str | None = Header(default=None)):
    caller = current_user(authorization)
    if caller.id != user_id and caller.role != "admin":
        raise HTTPException(status_code=403, detail="Not your account")
    with Session(engine) as session:
        user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user
