import os
from pathlib import Path

from dotenv import dotenv_values

MIN_SCORE_PRACTICE = 0.6
NAMES = ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL")


def read_values():
    values = dotenv_values(Path(__file__).with_name(".env"))
    return values | {name: value for name, value in os.environ.items() if name.startswith("LLM_")}


def practice_url():
    return read_values().get("LLM_PRACTICE_URL") or "http://127.0.0.1:8001/v1"


def settings(real=False):
    if not real:
        return practice_url(), "practice-key", "practice-1"
    values = read_values()
    missing = [name for name in NAMES if not values.get(name)]
    if missing:
        raise SystemExit(f"Add to the settings: {', '.join(missing)}")
    return tuple(values[name] for name in NAMES)


def embed_settings(real=False):
    if not real:
        return practice_url(), "practice-key", "practice-embed-2", None
    values = read_values()

    def get(name):
        return (values.get(name) or "").strip()

    base_url, api_key = get("LLM_EMBED_BASE_URL"), get("LLM_EMBED_API_KEY")
    if bool(base_url) != bool(api_key):
        raise SystemExit("Set both LLM_EMBED_BASE_URL and LLM_EMBED_API_KEY, or none of them")
    if not base_url:
        base_url, api_key = get("LLM_BASE_URL"), get("LLM_API_KEY")
    found = {"LLM_BASE_URL": base_url, "LLM_API_KEY": api_key, "LLM_EMBED_MODEL": get("LLM_EMBED_MODEL")}
    missing = [name for name, value in found.items() if not value]
    if missing:
        raise SystemExit(f"Add to the settings: {', '.join(missing)}")
    size = get("LLM_EMBED_SIZE")
    if size and not (size.isdecimal() and 1 <= int(size) <= 16000):
        raise SystemExit("LLM_EMBED_SIZE must be a whole number from 1 to 16000, or empty")
    return base_url, api_key, found["LLM_EMBED_MODEL"], int(size) if size else None


def min_score(real=False):
    if not real:
        return MIN_SCORE_PRACTICE
    value = (read_values().get("LLM_EMBED_MIN_SCORE") or "").strip()
    try:
        number = float(value)
    except ValueError:
        number = -1
    if not 0 <= number <= 1:
        raise SystemExit("Add to the settings: LLM_EMBED_MIN_SCORE, a number from 0 to 1. Lesson 6.5 shows how to find it")
    return number
