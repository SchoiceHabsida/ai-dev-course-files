class SummaryOut(BaseModel):
    order_id: int
    summary: str


@app.get("/orders/{order_id}/summary", response_model=SummaryOut)
def order_summary(order_id: int, authorization: str | None = Header(default=None)):
    caller = current_user(authorization)
    with Session(engine) as session:
        order = session.get(Order, order_id)
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")
        if order.user_id != caller.id and caller.role != "admin":
            raise HTTPException(status_code=403, detail="Not your order")
        product = session.get(Product, order.product_id)
        name, quantity, status = product.name, order.quantity, order.status
    try:
        summary = assistant.summarize_order(name, quantity, status)
    except ModelError:
        raise HTTPException(status_code=503, detail="The assistant is not available. Try again later.")
    return {"order_id": order_id, "summary": summary}
