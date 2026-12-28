from pathlib import Path

from dotenv import dotenv_values

PRACTICE = ("http://127.0.0.1:8001/v1", "practice-key", "practice-1")
EMBED_PRACTICE = ("http://127.0.0.1:8001/v1", "practice-key", "practice-embed-1", None)
NAMES = ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL")


def settings(real=False):
    if not real:
        return PRACTICE
    values = dotenv_values(Path(__file__).with_name(".env"))
    missing = [name for name in NAMES if not values.get(name)]
    if missing:
        raise SystemExit(f"Add to .env: {', '.join(missing)}")
    return tuple(values[name] for name in NAMES)


def embed_settings(real=False):
    if not real:
        return EMBED_PRACTICE
    values = dotenv_values(Path(__file__).with_name(".env"))

    def get(name):
        return (values.get(name) or "").strip()

    base_url, api_key = get("LLM_EMBED_BASE_URL"), get("LLM_EMBED_API_KEY")
    if bool(base_url) != bool(api_key):
        raise SystemExit("Set both LLM_EMBED_BASE_URL and LLM_EMBED_API_KEY in .env, or none of them")
    if not base_url:
        base_url, api_key = get("LLM_BASE_URL"), get("LLM_API_KEY")
    found = {"LLM_BASE_URL": base_url, "LLM_API_KEY": api_key, "LLM_EMBED_MODEL": get("LLM_EMBED_MODEL")}
    missing = [name for name, value in found.items() if not value]
    if missing:
        raise SystemExit(f"Add to .env: {', '.join(missing)}")
    size = get("LLM_EMBED_SIZE")
    if size and not (size.isdecimal() and 1 <= int(size) <= 16000):
        raise SystemExit("LLM_EMBED_SIZE in .env must be a whole number from 1 to 16000, or empty")
    return base_url, api_key, found["LLM_EMBED_MODEL"], int(size) if size else None
