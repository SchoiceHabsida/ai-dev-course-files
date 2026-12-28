SIZE = 60
OVERLAP = 15


def chunk_text(text, size=SIZE, overlap=OVERLAP):
    if size < 1 or not 0 <= overlap < size:
        raise ValueError("size must be 1 or more, and overlap from 0 to size - 1")
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        chunks.append(" ".join(words[start:start + size]))
        if start + size >= len(words):
            break
        start += size - overlap
    return chunks
