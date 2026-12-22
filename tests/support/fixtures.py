import asyncio
import tempfile
import unittest
from pathlib import Path

from voltix.agent import turn
from voltix.demo_seed import seed
from voltix.store import ROOT, Store


class AgentCase(unittest.TestCase):
    """Real store, real MCP server subprocess, scripted model."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        catalog = Path(self.tmp.name) / "catalog.json"
        catalog.write_bytes((ROOT / "data" / "catalog.json").read_bytes())
        self.store = Store(Path(self.tmp.name) / "store.sqlite", catalog)
        seed(self.store)

    def sign_in(self, mobile="0500000001", code="246810"):
        guest = self.store.guest()
        challenge = self.store.start_recovery(guest, mobile)
        token, _ = self.store.verify_recovery(guest, challenge, code)
        return token

    def ask(self, model, message, token=None, guest=None, language="en"):
        return asyncio.run(turn(self.store, token, message, language, provider=model, guest=guest))

    def orders(self, token):
        return self.store.list_orders(token)

    def delivered_line(self, token):
        for order in self.orders(token):
            if order.get("delivered_at"):
                return order, order["lines"][0]
        raise AssertionError("no delivered order in fixture")
