class FakeEmbed:
    def __init__(self, words):
        self.words = words
        self.calls = []

    def vector(self, text):
        hits = [1.0 if word in text.lower() else 0.0 for word in self.words]
        return hits + [0.0 if any(hits) else 1.0]

    def embed(self, client, spec, texts):
        self.calls.append(list(texts))
        return [self.vector(text) for text in texts]


def add_document(fake, title, content, audience="public"):
    with engine.begin() as connection:
        values = {"title": title, "content": content, "metadata": json.dumps({"audience": audience})}
        connection.execute(sql("INSERT INTO documents (title, content, metadata) VALUES (:title, :content, CAST(:metadata AS jsonb))"), values)
        docs.index_documents(connection, assistant.embed_spec, lambda texts: fake.embed(None, None, texts))
