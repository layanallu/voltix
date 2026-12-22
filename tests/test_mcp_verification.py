"""The MCP server as ChatGPT and Claude reach it over HTTP: anyone can browse, and a customer
is verified only when a question needs their account, by typing the access code on a one-time
Voltix page (never in the chat). Covers ChatGPT's new-session-per-call behaviour, a second
customer in the same conversation, and links that were never completed.
"""

import asyncio, os, socket, subprocess, sys, tempfile, time, unittest
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from voltix.demo_seed import seed
from voltix.mcp_client import call
from voltix.store import ROOT, Store

from tests.support.verify_link import verify_by_link


class VerificationLinkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        catalog = Path(tmp.name) / "catalog.json"
        catalog.write_bytes((ROOT / "data/catalog.json").read_bytes())
        self.store = Store(Path(tmp.name) / "store.sqlite", catalog)
        seed(self.store)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.base = f"http://localhost:{self.port}"
        env = {**os.environ, "VOLTIX_DB": str(self.store.path), "VOLTIX_CATALOG": str(self.store.catalog_path),
               "VOLTIX_MCP_PORT": str(self.port)}
        for key in ("VOLTIX_SESSION", "VOLTIX_MCP_PUBLIC_URL", "VOLTIX_MCP_ALLOWED_HOSTS"):
            env.pop(key, None)
        proc = subprocess.Popen([sys.executable, "-m", "voltix.mcp_server", "--http"], cwd=ROOT, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (proc.terminate(), proc.wait(timeout=10)))
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            self.fail("server did not start")

    def session(self):
        return streamablehttp_client(f"{self.base}/mcp",
                                     httpx_client_factory=lambda **kw: httpx.AsyncClient(**kw, trust_env=False))


    def test_browse_freely_then_verify_on_the_voltix_page(self):
        with httpx.Client(trust_env=False) as web:
            self.assertEqual(web.get(f"{self.base}/health").text, "ok")

        async def scenario():
            async with self.session() as (r, w, _):
                async with ClientSession(r, w) as mcp:
                    await mcp.initialize()
                    tools = {t.name: t for t in (await mcp.list_tools()).tools}
                    self.assertNotIn("verify_customer", tools)
                    for name in ("search_products", "cancel_order", "find_customer_orders"):
                        self.assertEqual(tools[name].meta["securitySchemes"], [{"type": "noauth"}], name)
                    self.assertNotIn("connected", tools["find_customer_orders"].description)
                    self.assertTrue((await call(mcp, "search_products", {"query": "iPhone"}))["products"])
                    asked = await mcp.call_tool("find_customer_orders", {})
                    self.assertNotIn("mcp/www_authenticate", asked.meta or {})
                    self.assertIn("mobile number", str(asked.structuredContent))
                    self.assertIn("never ask for the code in the chat", tools["find_customer_orders"].description)
                    # The customer opens the link: the page asks for the code only, and a wrong code is refused.
                    v, first, page, wrong = await verify_by_link(mcp, self.base, "0500000001", "000000")
                    self.assertEqual(first["failure"]["code"], "verification_required")
                    self.assertEqual((page.status_code, wrong.status_code), (200, 400))
                    self.assertEqual(page.headers["x-frame-options"], "DENY")
                    self.assertNotIn('name="mobile"', page.text)
                    self.assertIn("05••••••01", page.text)
                    self.assertIn("verification_required", str(await call(mcp, "find_customer_orders", {"mobile": "0500000001", "verification": v})))
                    async with httpx.AsyncClient(trust_env=False) as web:
                        right = await web.post(f"{self.base}/verify/{v}", data={"code": "246810"})
                        again = await web.get(f"{self.base}/verify/{v}")
                        made_up = await web.get(f"{self.base}/verify/vx_made-up")
                    self.assertIn("Verification complete", right.text)
                    self.assertIn("Verification complete", again.text)
                    self.assertEqual(made_up.status_code, 400)
                    ok = await call(mcp, "find_customer_orders", {"mobile": "0500000001", "verification": v})
                    self.assertEqual(len(ok["orders"]), 5)
                    received = next(o for o in ok["orders"] if o["status"] == "received")
                    done = await call(mcp, "cancel_order", {"order_id": received["id"], "verification": v})
                    self.assertEqual(done["order"]["status"], "cancelled")

        asyncio.run(scenario())

    def test_a_second_customer_can_verify_in_the_same_conversation(self):
        """Regression: after customer A, customer B's completed link must be accepted, and B's
        unfinished link must never fall back to A."""
        async def scenario():
            async with self.session() as (r, w, _):
                async with ClientSession(r, w) as mcp:
                    await mcp.initialize()
                    a, *_ = await verify_by_link(mcp, self.base, "0500000001", "246810")
                    a_orders = (await call(mcp, "find_customer_orders", {"mobile": "0500000001", "verification": a}))["orders"]
                    b_pending = await call(mcp, "find_customer_orders", {"mobile": "0500000002", "verification": a})
                    pending = b_pending["failure"]["verification"]
                    # B's link is not completed yet: verification_required, not A's not_available.
                    self.assertEqual((await call(mcp, "get_order", {"order_id": a_orders[0]["id"], "verification": pending}))["failure"]["code"], "verification_required")
                    async with httpx.AsyncClient(trust_env=False) as web:
                        self.assertEqual((await web.post(f"{self.base}/verify/{pending}", data={"code": "135790"})).status_code, 200)
                    b_orders = (await call(mcp, "find_customer_orders", {"mobile": "0500000002", "verification": pending}))["orders"]
                    self.assertEqual(len(b_orders), 2)
                    self.assertFalse({o["id"] for o in b_orders} & {o["id"] for o in a_orders})
                    # A's value still proves A.
                    self.assertEqual(len((await call(mcp, "find_customer_orders", {"mobile": "0500000001", "verification": a}))["orders"]), 5)

        asyncio.run(scenario())

    def test_chatgpt_second_customer_without_the_value(self):
        chat = {"openai/session": "conv-9", "openai/subject": "user-9"}

        async def once(name, args):
            async with self.session() as (r, w, _):
                async with ClientSession(r, w) as mcp:
                    await mcp.initialize()
                    return (await mcp.call_tool(name, args, meta=chat)).structuredContent

        async def finish(asked, code):
            async with httpx.AsyncClient(trust_env=False) as web:
                await web.post(f"{self.base}/verify/{asked['failure']['verification']}", data={"code": code})

        async def scenario():
            await finish(await once("find_customer_orders", {"mobile": "0500000001"}), "246810")
            self.assertEqual(len((await once("find_customer_orders", {"mobile": "0500000001"}))["orders"]), 5)
            await finish(await once("find_customer_orders", {"mobile": "0500000002"}), "135790")
            self.assertEqual(len((await once("find_customer_orders", {"mobile": "0500000002"}))["orders"]), 2)

        asyncio.run(scenario())

    def test_chatgpt_conversation_stays_verified_without_the_value(self):
        """ChatGPT opens a new MCP session per call and its model may not pass the verification
        value back; its own conversation id in _meta carries the verification instead."""
        chat = {"openai/session": "conv-1", "openai/subject": "user-1"}
        other_chat = {"openai/session": "conv-2", "openai/subject": "user-1"}

        async def once(name, args, meta):
            async with self.session() as (r, w, _):
                async with ClientSession(r, w) as mcp:
                    await mcp.initialize()
                    result = await mcp.call_tool(name, args, meta=meta)
                    return result.structuredContent

        async def scenario():
            asked = await once("find_customer_orders", {"mobile": "0500000001"}, chat)
            url = asked["failure"]["verify_url"]
            async with httpx.AsyncClient(trust_env=False) as web:
                self.assertEqual((await web.post(f"{self.base}/verify/{url.rsplit('/', 1)[1]}", data={"code": "246810"})).status_code, 200)
            self.assertTrue(asked["failure"]["recoverable"])
            orders = (await once("find_customer_orders", {"mobile": "0500000001"}, chat))["orders"]
            self.assertEqual(len(orders), 5)
            # Compact orders: what a customer asks about, not the catalog record of each product.
            first = orders[0]["lines"][0]
            self.assertNotIn("product", first)
            self.assertTrue({"item_id", "name", "unit_price", "qty"} <= set(first))
            self.assertEqual({o["status"] in ("received", "preparing") for o in orders}, {o["can_cancel"] for o in orders})
            self.assertEqual((await once("get_order", {"order_id": orders[0]["id"]}, chat))["order"]["id"], orders[0]["id"])
            self.assertIn("claims", await once("list_claims", {}, chat))
            received = next(o for o in orders if o["status"] == "received")
            cancelled = (await once("cancel_order", {"order_id": received["id"]}, chat))["order"]
            self.assertEqual((cancelled["status"], cancelled["can_cancel"], cancelled["estimated_delivery_at"]), ("cancelled", False, None))
            # Another conversation, or no conversation id, is not verified.
            self.assertEqual((await once("list_claims", {}, other_chat))["failure"]["code"], "verification_required")
            self.assertEqual((await once("list_claims", {}, None))["failure"]["code"], "verification_required")
            self.assertEqual((await once("find_customer_orders", {"mobile": "0500000002"}, chat))["failure"]["code"], "verification_required")

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
