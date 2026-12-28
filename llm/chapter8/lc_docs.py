from types import SimpleNamespace

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from langchain_openai import ChatOpenAI

import assistant
import docs
from database import engine
from llm import embed

READER = SimpleNamespace(role="member")
QUESTIONS = [
    "How long is the warranty of a battery?",
    "How do I make coffee?",
]


def search(question):
    vector = embed(assistant.embed_client, assistant.embed_spec, [question])[0]
    with engine.connect() as connection:
        chunks = assistant.fit(docs.find_chunks(connection, assistant.embed_spec, vector, docs.audiences(READER), least=assistant.MIN_SCORE))
    sources = "\n".join(f'<source id="{number}">{assistant.as_data(chunk["content"])}</source>' for number, chunk in enumerate(chunks, start=1))
    return {"instructions": assistant.DOCS_INSTRUCTIONS, "sources": sources, "question": assistant.as_data(question)}


prompt = ChatPromptTemplate.from_messages([
    ("system", "{instructions}"),
    ("human", "{sources}\n<question>{question}</question>"),
])
model = ChatOpenAI(
    model=assistant.model,
    base_url=str(assistant.client.base_url),
    api_key=assistant.client.api_key,
    timeout=10,
    max_retries=0,
    max_tokens=300,
)
chain = RunnableLambda(search) | prompt | model.with_structured_output(assistant.DocsAnswer, method="json_schema")


def main():
    if assistant.MODE != "practice":
        raise SystemExit("This script is for the practice model. Set LLM_MODE=practice in .env.")
    for question in QUESTIONS:
        print(question)
        try:
            result = chain.invoke(question)
            print(" ", result.answer, result.sources)
        except Exception as error:
            print("  error:", type(error).__name__)


if __name__ == "__main__":
    main()
