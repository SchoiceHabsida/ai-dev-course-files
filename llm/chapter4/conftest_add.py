def no_model(*values, **options):
    raise AssertionError("A test must not call a model. Use a fake.")


@pytest.fixture(autouse=True)
def block_model(monkeypatch):
    monkeypatch.setattr(assistant, "ask", no_model)
    monkeypatch.setattr(assistant, "ask_tools", no_model)
