@app.get("/health")
def health():
    try:
        with Session(engine) as session:
            session.execute(text("SELECT 1"))
    except OperationalError:
        raise HTTPException(status_code=503, detail="The database does not answer")
    return {"status": "ok"}
