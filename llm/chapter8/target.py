from sqlalchemy import text

from database import engine

TABLES = ("users", "documents")


def confirm():
    name = engine.url.database
    print("database:", name, "at", engine.url.host)
    with engine.connect() as connection:
        for table in TABLES:
            if connection.execute(text("SELECT to_regclass(:name)"), {"name": f"public.{table}"}).scalar() is None:
                print(f"  {table}: no table")
            else:
                print(f"  {table}:", connection.execute(text(f"SELECT count(*) FROM public.{table}")).scalar(), "rows")
    if name == "store_test":
        raise SystemExit("This is the database of the tests. Nothing was saved.")
    if input("Type the name of this database to write to it: ").strip() != name:
        raise SystemExit("Nothing was saved.")
