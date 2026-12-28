class QuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class AnswerOut(BaseModel):
    answer: str


@app.post("/assistant", response_model=AnswerOut)
def ask_assistant(data: QuestionIn, authorization: str | None = Header(default=None)):
    caller = current_user(authorization)
    if not data.question.strip():
        raise HTTPException(status_code=422, detail="The question is empty")
    try:
        answer = assistant.answer_question(caller, data.question.strip())
    except ModelError:
        raise HTTPException(status_code=503, detail="The assistant is not available. Try again later.")
    except assistant.AnswerError:
        raise HTTPException(status_code=502, detail="The assistant gave no usable answer. Try again later.")
    return {"answer": answer}
