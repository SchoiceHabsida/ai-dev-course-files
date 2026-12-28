def no_model(*values, **options):
    raise AssertionError("A test must not call a model. Use a fake.")


@pytest.fixture(autouse=True)
def block_model(monkeypatch):
    monkeypatch.setattr(assistant, "ask", no_model)
    monkeypatch.setattr(assistant, "ask_tools", no_model)
    monkeypatch.setattr(assistant, "embed", no_model)


DOCUMENTS = """
    CREATE TABLE IF NOT EXISTS documents (
        id SERIAL PRIMARY KEY,
        title TEXT NOT NULL,
        content TEXT NOT NULL,
        source TEXT,
        metadata JSONB NOT NULL DEFAULT '{}'
    )
"""


@pytest.fixture
def client():
    with engine.begin() as connection:
        check_database(connection)
        connection.execute(text(DOCUMENTS))
        docs.make_table(connection)
        cache.make_cache_table(connection)
        connection.execute(text("TRUNCATE answer_cache, document_chunks, documents, orders, products, users RESTART IDENTITY"))
    return TestClient(app)
