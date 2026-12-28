from sqlalchemy import text

from database import engine
from docs import chunk_text

with engine.connect() as connection:
    content = connection.execute(text("SELECT content FROM documents WHERE id = 101")).scalar()

print("words:", len(content.split()))
for overlap in (0, 15):
    print("overlap:", overlap)
    for number, chunk in enumerate(chunk_text(content, 60, overlap)):
        words = chunk.split()
        print(f"  {number}  {len(words)} words: {' '.join(words[:5])} ... {' '.join(words[-5:])}")
