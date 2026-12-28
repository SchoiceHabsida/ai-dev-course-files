import os

from dotenv import load_dotenv

from llm import ask, connect

load_dotenv()

MODE = os.getenv("LLM_MODE", "practice")
if MODE not in ("practice", "real"):
    raise SystemExit("LLM_MODE must be practice or real")
print("mode:", MODE)
client, model = connect(real=MODE == "real", timeout=10)

SUMMARY_INSTRUCTIONS = (
    "You write for the customers of an online store. "
    "Write a summary of one order in one short sentence. "
    "Use only the data of the order."
)


def summarize_order(product_name, quantity, status):
    return ask(client, model, [
        {"role": "system", "content": SUMMARY_INSTRUCTIONS},
        {"role": "user", "content": f"Product: {product_name}\nQuantity: {quantity}\nStatus: {status}"},
    ])
