def no_model(client, model, messages, response_format=None):
    raise AssertionError("A test must not call a model. Use a fake.")


@pytest.fixture(autouse=True)
def block_model(monkeypatch):
    monkeypatch.setattr(assistant, "ask", no_model)
