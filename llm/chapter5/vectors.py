import json
import math

from llm import usable


def similarity(a, b):
    if len(a) != len(b) or not a:
        raise ValueError("The vectors need the same size")
    dot = sum(x * y for x, y in zip(a, b))
    length_a = math.sqrt(sum(x * x for x in a))
    length_b = math.sqrt(sum(y * y for y in b))
    if length_a == 0 or length_b == 0:
        raise ValueError("A vector of zeros has no direction")
    return dot / (length_a * length_b)


def nearest(query, items, k=3):
    scored = [(similarity(query, item["vector"]), item) for item in items]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[:k]


def read(path):
    with open(path) as file:
        saved = json.load(file)
    items = saved.get("items")
    ids = [item.get("id") for item in items] if type(items) is list else []
    if not ids or len(set(ids)) != len(ids) or not all(usable(item.get("vector"), saved.get("size")) for item in items):
        raise SystemExit(f"{path} is damaged. Run embed_docs.py again")
    return saved


def load(path, spec):
    saved = read(path)
    if (saved.get("host"), saved.get("model")) != (spec["host"], spec["model"]) or spec["size"] not in (None, saved["size"]):
        print(f"{path} has: {saved.get('model')} at {saved.get('host')}, size {saved['size']}")
        print(f"Your settings: {spec['model']} at {spec['host']}, size {spec['size'] or 'not set'}")
        raise SystemExit("Stopped with no request. Check the settings first. Then run embed_docs.py for them")
    return saved
