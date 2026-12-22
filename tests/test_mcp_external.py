"""Part A through the eyes of an external MCP host (Claude, ChatGPT, any SDK client).

The host has no Voltix session. It must find orders from the mobile number on the
account, after the customer gives the access code, and start a claim. Both
transports are exercised with the official MCP SDK client, as a host would.
"""

import asyncio, os, socket, subprocess, sys, tempfile, time, unittest
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from voltix.demo_seed import seed
from voltix.mcp_client import call, connect
from voltix.store import ROOT, Store

from tests.support.verify_link import verify_by_link

CUSTOMER_TOOLS = {
    "search_knowledge",
    "search_products",
    "find_customer_orders",
    "verify_customer",
    "get_order",
    "start_claim",
    "list_claims",
    "withdraw_claim",
    "cancel_order",
    "prepare_cart",
}
# Over HTTP the code is typed on a Voltix page, so the code-in-chat tool is not offered.
HTTP_TOOLS = CUSTOMER_TOOLS - {"verify_customer"}


class ExternalHostTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        catalog = Path(self.tmp.name) / "catalog.json"
        catalog.write_bytes((ROOT / "data/catalog.json").read_bytes())
        self.store = Store(Path(self.tmp.name) / "store.sqlite", catalog)
        seed(self.store)

    def test_stdio_host_verifies_then_reads_orders_and_starts_a_claim(self):
        async def scenario():
            async with connect(self.store) as mcp:
                tools = {t.name: t for t in (await mcp.list_tools()).tools}
                self.assertEqual(set(tools), CUSTOMER_TOOLS)
                # Every tool is described well enough to be picked without a system prompt.
                for tool in tools.values():
                    self.assertGreater(len(tool.description or ""), 60, tool.name)
                    self.assertIsNotNone(tool.annotations, tool.name)
                    self.assertNotIn("ctx", tool.inputSchema.get("properties", {}), tool.name)
                self.assertTrue(tools["find_customer_orders"].annotations.readOnlyHint)
                self.assertFalse(tools["start_claim"].annotations.readOnlyHint)
                self.assertNotIn("mobile", tools["list_claims"].inputSchema.get("properties", {}))

                first = await call(mcp, "find_customer_orders", {"mobile": "0500000001"})
                self.assertEqual(first["failure"]["code"], "verification_required")
                self.assertNotIn("orders", first)
                unknown = await call(mcp, "find_customer_orders", {"mobile": "0500000099"})
                self.assertEqual(unknown["failure"], first["failure"], "must not reveal which numbers exist")
                self.assertEqual((await call(mcp, "list_claims", {}))["failure"]["code"], "verification_required")

                wrong = await call(mcp, "verify_customer", {"mobile": "0500000001", "code": "000000"})
                self.assertEqual(wrong["failure"]["code"], "verification_failed")
                self.assertIn("error", await call(mcp, "verify_customer", {"mobile": "0500000001", "code": "12"}))

                ok = await call(mcp, "verify_customer", {"mobile": "+966 50 000 0001", "code": "246810"})
                self.assertTrue(ok["verified"])
                self.assertEqual(ok["customer_name"], "Layan Allhidaan")
                self.assertEqual(len(ok["orders"]), 5)
                again = await call(mcp, "find_customer_orders", {"mobile": "0500000001"})
                self.assertEqual(again["orders"], ok["orders"])
                # Verification covers one account only.
                other = await call(mcp, "find_customer_orders", {"mobile": "0500000002"})
                self.assertEqual(other["failure"]["code"], "verification_required")

                orders = {o["status"]: o for o in ok["orders"]}
                one = await call(mcp, "get_order", {"order_id": orders["dispatched"]["id"]})
                self.assertEqual(one["order"]["status"], "dispatched")

                dispatched = orders["dispatched"]
                early = await call(mcp, "start_claim", {
                    "order_id": dispatched["id"], "item_id": dispatched["lines"][0]["item_id"],
                    "kind": "return", "reason_code": "unopened"})
                self.assertEqual(early["failure"]["code"], "not_delivered")

                recent = max((o for o in ok["orders"] if o["status"] == "completed"), key=lambda o: o["delivered_at"])
                item = recent["lines"][0]["item_id"]
                claim = await call(mcp, "start_claim", {
                    "order_id": recent["id"], "item_id": item, "kind": "return", "reason_code": "unopened"})
                self.assertEqual(claim["status"], "submitted")
                self.assertTrue(claim["id"].startswith("CL-"))
                duplicate = await call(mcp, "start_claim", {
                    "order_id": recent["id"], "item_id": item, "kind": "return", "reason_code": "unopened"})
                self.assertEqual(duplicate["failure"]["code"], "existing_claim")
                self.assertEqual(duplicate["failure"]["claim_id"], claim["id"])
                # A warranty claim while the return is open names the open claim the same way.
                overlap = await call(mcp, "start_claim", {
                    "order_id": recent["id"], "item_id": item, "kind": "warranty", "reason_code": "device_fault",
                    "details": {"issue": "Does not charge", "description": "It stopped charging."}})
                self.assertEqual((overlap["failure"]["code"], overlap["failure"]["claim_id"]), ("existing_claim", claim["id"]))
                self.assertIn(claim["id"], overlap["error"])
                self.assertEqual([c["id"] for c in (await call(mcp, "list_claims", {}))["claims"]], [claim["id"]])
                withdrawn = await call(mcp, "withdraw_claim", {"claim_id": claim["id"]})
                self.assertEqual(withdrawn["status"], "withdrawn")
                again = await call(mcp, "withdraw_claim", {"claim_id": claim["id"]})
                self.assertEqual(again["failure"]["code"], "claim_not_active")
                resubmitted = await call(mcp, "start_claim", {
                    "order_id": recent["id"], "item_id": item, "kind": "return", "reason_code": "unopened"})
                self.assertEqual(resubmitted["status"], "submitted", "a new claim is allowed after withdrawing")

                older = min((o for o in ok["orders"] if o["status"] == "completed"), key=lambda o: o["delivered_at"])
                no_details = await call(mcp, "start_claim", {
                    "order_id": older["id"], "item_id": older["lines"][0]["item_id"],
                    "kind": "warranty", "reason_code": "device_fault"})
                self.assertEqual(no_details["failure"]["code"], "details_required")
                warranty = await call(mcp, "start_claim", {
                    "order_id": older["id"], "item_id": older["lines"][0]["item_id"],
                    "kind": "warranty", "reason_code": "device_fault",
                    "details": {"issue": "Does not power on", "description": "Laptop stays dark since yesterday, charger connected."}})
                self.assertEqual((warranty["kind"], warranty["status"]), ("warranty", "submitted"))

        asyncio.run(scenario())

    def test_cancel_and_customer_view_for_mcp_apps_hosts(self):
        async def scenario():
            async with connect(self.store) as mcp:
                caps = mcp.get_server_capabilities().model_dump()
                self.assertEqual(caps["extensions"]["io.modelcontextprotocol/ui"]["mimeTypes"], ["text/html;profile=mcp-app"])
                tools = {t.name: t for t in (await mcp.list_tools()).tools}
                for name in ("find_customer_orders", "verify_customer", "get_order", "start_claim",
                             "withdraw_claim", "cancel_order", "list_claims", "search_products"):
                    self.assertEqual(tools[name].meta["ui"]["resourceUri"], "ui://voltix/customer-view.html", name)
                self.assertNotIn("ui", tools["search_knowledge"].meta or {})
                resources = {str(r.uri): r for r in (await mcp.list_resources()).resources}
                view = resources["ui://voltix/customer-view.html"]
                self.assertEqual(view.mimeType, "text/html;profile=mcp-app")
                html = (await mcp.read_resource("ui://voltix/customer-view.html")).contents[0].text
                for needle in ("ui/initialize", "ui/notifications/tool-result", "ui/notifications/size-changed", "structuredContent"):
                    self.assertIn(needle, html)
                self.assertNotIn("http://", html.replace("http://www.w3.org", ""), "no outside requests from the view")

                await call(mcp, "verify_customer", {"mobile": "0500000001", "code": "246810"})
                orders = {o["status"]: o for o in (await call(mcp, "find_customer_orders", {"mobile": "0500000001"}))["orders"]}
                refused = await call(mcp, "cancel_order", {"order_id": orders["dispatched"]["id"]})
                self.assertIn("failure", refused)
                done = await call(mcp, "cancel_order", {"order_id": orders["received"]["id"]})
                self.assertEqual((done["kind"], done["order"]["status"]), ("cancel", "cancelled"))
                self.assertEqual((orders["received"]["payment"]["status"], done["order"]["payment"]["status"]), ("paid", "refunded"))
                again = await call(mcp, "get_order", {"order_id": orders["received"]["id"]})
                self.assertEqual(again["order"]["status"], "cancelled")

        asyncio.run(scenario())

    def test_prepare_cart_hands_checkout_to_the_website(self):
        # Outside AI apps never place orders or take payment: they build the bag and link to the store.
        async def scenario():
            async with connect(self.store) as mcp:
                tool = {t.name: t for t in (await mcp.list_tools()).tools}["prepare_cart"]
                self.assertTrue(tool.annotations.readOnlyHint)
                self.assertEqual(tool.meta["ui"]["resourceUri"], "ui://voltix/customer-view.html")
                bag = await call(mcp, "prepare_cart", {"lines": [
                    {"id": "iphone-18-pro", "color": 0, "option": 1, "qty": 1},
                    {"id": "pixel-11-pro", "color": 0, "option": 0, "qty": 2}]})
                self.assertFalse(bag["placed"])
                self.assertEqual(bag["total"], sum(l["unit_price"] * l["qty"] for l in bag["cart"]))
                self.assertEqual(bag["checkout_url"], "http://127.0.0.1:8000/#/cart?items=iphone-18-pro.0.1.1,pixel-11-pro.0.0.2")
                self.assertEqual(bag["cart"][0]["option"], "512 GB")
                bad = await call(mcp, "prepare_cart", {"lines": [{"id": "iphone-18-pro", "color": 9, "option": 0, "qty": 1}]})
                self.assertEqual(bad["failure"]["code"], "selection_unavailable")
                html = (await mcp.read_resource("ui://voltix/customer-view.html")).contents[0].text
                self.assertIn("ui/open-link", html)

        asyncio.run(scenario())

    def test_every_action_the_knowledge_base_promises_has_an_external_tool(self):
        # Claude Desktop once offered to withdraw a claim because an article says the assistant can,
        # but outside hosts had no tool for it. Each promised action must map to a tool here.
        import json, re
        text = json.dumps(json.loads((ROOT / "data/catalog.json").read_text(encoding="utf-8")), ensure_ascii=False)
        promises = {m.group(0) for m in re.finditer(r"[^.\\\"]*Voltix Assistant[^.\\\"]*", text)} - {"Open Voltix Assistant"}
        actions = {"return": "start_claim", "warranty": "start_claim", "describe what happened": "start_claim",
                   "withdraw": "withdraw_claim", "cancel": "cancel_order", "troubleshoot": "search_knowledge"}
        self.assertGreaterEqual(len(promises), 6)
        for promise in promises:
            tools = {tool for word, tool in actions.items() if word in promise.lower()}
            self.assertTrue(tools, f"no tool covers: {promise!r}")
            self.assertLessEqual(tools, CUSTOMER_TOOLS, promise)

    def test_agent_launch_without_a_session_never_offers_verification(self):
        # The web agent collects the code in a secure form, never through the model.
        async def scenario():
            async with connect(self.store, agent=True) as mcp:
                names = {t.name for t in (await mcp.list_tools()).tools}
                self.assertEqual(names, {"search_knowledge", "search_products"})

        asyncio.run(scenario())

    def test_streamable_http_sessions_are_isolated(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = {**os.environ, "VOLTIX_DB": str(self.store.path), "VOLTIX_CATALOG": str(self.store.catalog_path),
               "VOLTIX_MCP_PORT": str(port), "VOLTIX_MCP_ALLOWED_HOSTS": "voltix.example.test"}
        env.pop("VOLTIX_SESSION", None)
        proc = subprocess.Popen([sys.executable, "-m", "voltix.mcp_server", "--http"], cwd=ROOT, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (proc.terminate(), proc.wait(timeout=10)))
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            self.fail("HTTP MCP server did not start")
        url = f"http://127.0.0.1:{port}/mcp"

        def client(**kwargs):
            return httpx.AsyncClient(**kwargs, trust_env=False)

        async def scenario():
            async with streamablehttp_client(url, httpx_client_factory=client) as (r1, w1, _):
                async with ClientSession(r1, w1) as alice:
                    await alice.initialize()
                    self.assertEqual({t.name for t in (await alice.list_tools()).tools}, HTTP_TOOLS)
                    v, asked, page, answer = await verify_by_link(alice, f"http://127.0.0.1:{port}", "0500000002", "135790")
                    self.assertTrue(asked["failure"]["verify_url"].startswith("https://voltix.example.test/verify/vx_"))
                    self.assertIn(asked["failure"]["verify_url"], asked["error"])
                    # Data only, no instructions inside the result (hosts treat those as suspicious).
                    for word in ("call ", "never", "ask "):
                        self.assertNotIn(word, asked["error"].lower())
                    self.assertEqual((page.status_code, answer.status_code), (200, 200))
                    self.assertNotIn("0500000002", page.text)
                    ok = await call(alice, "find_customer_orders", {"mobile": "0500000002", "verification": v})
                    self.assertEqual(len(ok["orders"]), 2)
                    async with streamablehttp_client(url, httpx_client_factory=client) as (r2, w2, _):
                        async with ClientSession(r2, w2) as mallory:
                            await mallory.initialize()
                            denied = await call(mallory, "find_customer_orders", {"mobile": "0500000002"})
                            self.assertEqual(denied["failure"]["code"], "verification_required")
                            self.assertEqual((await call(mallory, "list_claims", {}))["failure"]["code"],
                                             "verification_required")
                    still = await call(alice, "find_customer_orders", {"mobile": "0500000002"})
                    self.assertEqual(still["orders"], ok["orders"])
                # ChatGPT opens a new MCP session for each call: the verification value carries over.
                    self.assertTrue(v.startswith("vx_"))
                    for args, expect in ((({"mobile": "0500000002", "verification": v}), "orders"),
                                         (({"mobile": "0500000002", "verification": "vx_not-a-real-value"}), "failure"),
                                         (({"mobile": "0500000001", "verification": v}), "failure")):
                        async with streamablehttp_client(url, httpx_client_factory=client) as (r3, w3, _):
                            async with ClientSession(r3, w3) as fresh:
                                await fresh.initialize()
                                self.assertIn(expect, await call(fresh, "find_customer_orders", args), args)
                    async with streamablehttp_client(url, httpx_client_factory=client) as (r4, w4, _):
                        async with ClientSession(r4, w4) as fresh:
                            await fresh.initialize()
                            target = next(o for o in ok["orders"] if o["status"] in ("received", "preparing", "dispatched"))
                            seen = await call(fresh, "get_order", {"order_id": target["id"], "verification": v})
                            self.assertEqual(seen["order"]["id"], target["id"])
                            self.assertIn("claims", await call(fresh, "list_claims", {"verification": v}))

        asyncio.run(scenario())
        # A tunnel hostname is accepted only when listed; anything else is refused.
        probe = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "probe", "version": "1"}}}
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        with httpx.Client(trust_env=False) as http:
            listed = http.post(url, json=probe, headers={**headers, "Host": "voltix.example.test"})
            other = http.post(url, json=probe, headers={**headers, "Host": "evil.example.test"})
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(other.status_code, 421)
        # Product photos for the cards come from this server over the tunnel, and nothing else does.
        with httpx.Client(trust_env=False) as http:
            photo = http.get(f"http://127.0.0.1:{port}/media/iphone-18-pro/0-catalog.webp")
            self.assertEqual((photo.status_code, photo.headers["content-type"]), (200, "image/webp"))
            for bad in ("/media/iphone-18-pro/..%2F..%2Fdata%2Fcatalog.json", "/media/..%2Fvoltix/mcp_server.py",
                        "/media/iphone-18-pro/0-detail.webp", "/media/nope/0-catalog.webp"):
                self.assertEqual(http.get(f"http://127.0.0.1:{port}{bad}").status_code, 404, bad)

        async def products_scenario():
            async with streamablehttp_client(url, httpx_client_factory=client) as (r, w, _):
                async with ClientSession(r, w) as host:
                    await host.initialize()
                    found = (await call(host, "search_products", {"query": "iPhone"}))["products"][0]
                    self.assertEqual(found["media"]["image"], f"https://voltix.example.test/media/{found['id']}/0-catalog.webp")
                    self.assertEqual(found["media"]["page"], f"http://127.0.0.1:8000/#/product/{found['id']}")
                    view = next(r for r in (await host.list_resources()).resources if str(r.uri).startswith("ui://"))
                    self.assertEqual(view.meta["ui"]["csp"]["resourceDomains"], ["https://voltix.example.test"])

        asyncio.run(products_scenario())


if __name__ == "__main__":
    unittest.main()
