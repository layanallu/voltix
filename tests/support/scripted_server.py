"""Run the real web app with a scripted model, for browser checks without inference.

    python -m tests.support.scripted_server <db path> <port>
"""

import sys
from pathlib import Path

import uvicorn

from tests.support.scripted import ScriptedModel, tool
from voltix.api import create_app
from voltix.demo_seed import seed
from voltix.store import Store


def script():
    return ScriptedModel(
        # 1. vague laptop problem -> diagnostic question card
        {"content": "Sorry to hear that. What happens when you try to use it?",
         "tool_calls": [tool("ask_customer", question="What happens when you try to use it?", fields=[{
             "label": "Symptom", "kind": "single",
             "options": ["It won't power on", "It gets very hot", "Battery drains fast"]}])]},
        # 2. the customer taps a choice -> troubleshooting from the knowledge base
        [tool("search_knowledge", query="laptop overheating")],
        "Heat usually comes from blocked vents or heavy apps. Use it on a hard surface and close heavy apps. Is it still hot after that?",
        # 3. comparison
        [tool("search_products", query="MacBook Air"), tool("search_products", query="Zenbook")],
        {"content": "For long university days I'd pick the MacBook Air; the Zenbook gives you more memory for less.",
         "tool_calls": [tool("show_products", product_ids=["macbook-air-m5", "zenbook-a14-ux3407na"], style="compare")]},
    )


if __name__ == "__main__":
    store = Store(Path(sys.argv[1]))
    seed(store)
    uvicorn.run(create_app(store, model=script()), host="127.0.0.1", port=int(sys.argv[2]), log_level="warning")
