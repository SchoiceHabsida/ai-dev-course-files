class DraftIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@app.post("/products/draft", response_model=assistant.ProductDraft)
def product_draft(data: DraftIn, authorization: str | None = Header(default=None)):
    current_admin(authorization)
    if not data.text.strip():
        raise HTTPException(status_code=422, detail="The text is empty")
    try:
        return assistant.draft_product(data.text)
    except ModelError:
        raise HTTPException(status_code=503, detail="The assistant is not available. Try again later.")
    except assistant.AnswerError:
        raise HTTPException(status_code=502, detail="The assistant gave no usable draft. Try again, or write the product by hand.")
