from sqlalchemy import text

from database import engine
from docs import index_documents, make_table
from llm import ModelError, connect_embed, embed


def main(real=False):
    client, spec = connect_embed(real)
    try:
        with engine.begin() as connection:
            make_table(connection)
            print("database:", connection.execute(text("SELECT current_database()")).scalar())
            print("table: document_chunks, rows before:", connection.execute(text("SELECT count(*) FROM document_chunks")).scalar())
            report = index_documents(connection, spec, lambda texts: embed(client, spec, texts))
    except (ModelError, ValueError) as error:
        print(f"{type(error).__name__}:", error)
        print("The table was not changed.")
        return
    print(report)


if __name__ == "__main__":
    main()
