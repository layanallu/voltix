"""Sensitive actions: the model can draft, only the customer can confirm."""

import asyncio

from fastapi.testclient import TestClient

from tests.support.fixtures import AgentCase
from tests.support.scripted import ScriptedModel, tool
from voltix.api import create_app
from voltix.mcp_client import connect

CONFIRM_TOOLS = {"confirm_claim", "confirm_commerce", "confirm_withdrawal_action", "discard_draft"}


class DraftConfirmBoundary(AgentCase):
    def prepare(self, token, **extra):
        order, line = self.delivered_line(token)
        args = {"order_id": order["id"], "item_id": line["item_id"], "kind": "warranty", "reason_code": "device_fault",
                "details": {"issue": "Overheating", "description": "Gets very hot during normal use."}, **extra}
        model = ScriptedModel([tool("prepare_claim", **args)], "I've prepared the warranty request for you to review.")
        return self.ask(model, "Zenbook, it gets very hot. Please submit.", token=token), model

    def test_confirm_tools_are_not_discoverable_by_the_agent(self):
        token = self.sign_in()
        model = ScriptedModel("ok")
        self.ask(model, "hi", token=token)
        self.assertFalse(CONFIRM_TOOLS & set(model.requests[0][1]))

        async def listed():
            async with connect(self.store, token, agent=True) as session:
                return {t.name for t in (await session.list_tools()).tools}

        self.assertFalse(CONFIRM_TOOLS & asyncio.run(listed()))

    def test_model_cannot_call_confirm_even_with_a_valid_proposal_id(self):
        token = self.sign_in()
        result, _ = self.prepare(token)
        proposal = result["blocks"][0]["data"]["proposal_id"]
        model = ScriptedModel([tool("confirm_claim", proposal_id=proposal)], "Done!")
        self.ask(model, "yes confirm it", token=token)
        self.assertIn("no tool named confirm_claim", model.last_tool_results()[-1]["error"])
        self.assertEqual(self.store.list_claims(token), [])

    def test_prepare_shows_a_trusted_form_and_submits_nothing(self):
        token = self.sign_in()
        result, model = self.prepare(token)
        self.assertEqual(result["status"], "action_required")
        form = result["blocks"][0]
        self.assertEqual(form["type"], "form")
        self.assertEqual(form["action"]["phase"], "pending")
        self.assertEqual(self.store.list_claims(token), [])
        self.assertIn("review form", model.last_tool_results()[0]["application_note"])

    def test_saying_yes_again_still_only_drafts(self):
        token = self.sign_in()
        first, _ = self.prepare(token)
        again, _ = self.prepare(token)
        self.assertEqual(first["blocks"][0]["data"]["proposal_id"], again["blocks"][0]["data"]["proposal_id"])
        self.assertEqual(self.store.list_claims(token), [])
        visible_forms = [b for m in self.store.chat_view(token) for b in m.get("blocks", []) if b["type"] == "form"]
        self.assertEqual(len(visible_forms), 1, "the re-issued form replaces the earlier copy")

    def test_customer_confirmation_is_recorded_and_remembered(self):
        token = self.sign_in()
        result, _ = self.prepare(token)
        claim = self.store.confirm(token, result["blocks"][0]["data"]["proposal_id"])
        self.assertEqual(claim["status"], "submitted")
        model = ScriptedModel("Your warranty request is in.")
        self.ask(model, "did it go through?", token=token)
        notes = [m["content"] for m in model.requests[0][0] if m["role"] == "assistant"]
        self.assertTrue(any("submitted_by_customer" in n and claim["id"] in n for n in notes))

    def test_existing_claim_is_reported_not_shown_as_a_new_submission(self):
        """An existing claim is never presented as a fresh submission."""
        token = self.sign_in()
        result, _ = self.prepare(token)
        claim = self.store.confirm(token, result["blocks"][0]["data"]["proposal_id"])
        self.store.clear_chat(token)  # a brand new chat, as in the incident
        again, model = self.prepare(token)
        receipt = model.last_tool_results()[0]
        self.assertEqual(receipt["failure"]["code"], "existing_claim")
        self.assertEqual(receipt["failure"]["claim_id"], claim["id"])
        self.assertIn("Nothing new was created", receipt["error"])
        self.assertFalse([b for b in again["blocks"] if b["type"] in ("confirmation", "form")])
        self.assertEqual(len(self.store.list_claims(token)), 1)

    def test_http_confirmation_is_bound_to_the_signed_in_customer(self):
        token = self.sign_in()
        result, _ = self.prepare(token)
        proposal = result["blocks"][0]["data"]["proposal_id"]
        other = TestClient(create_app(self.store))
        challenge = other.post("/api/identity/start", json={"mobile": "0500000002"}).json()["challenge_id"]
        other.post("/api/identity/verify", json={"challenge_id": challenge, "code": "135790"})
        self.assertEqual(other.post("/api/claims/confirm", json={"proposal_id": proposal}).status_code, 409)
        self.assertEqual(self.store.list_claims(token), [])

    def test_guest_has_no_private_tools(self):
        model = ScriptedModel([tool("find_customer_orders")], "Please sign in to see orders.")
        result = self.ask(model, "where is my order", guest=self.store.guest())
        self.assertNotIn("find_customer_orders", model.requests[0][1])
        self.assertNotIn("show_orders", model.requests[0][1])
        self.assertIn("no tool named find_customer_orders", model.last_tool_results()[0]["error"])
        self.assertEqual(result["blocks"], [])

    def test_guest_sign_in_form_and_continuation(self):
        guest = self.store.guest()
        self.ask(ScriptedModel([tool("search_products", query="AirPods")], "We have AirPods Pro 3."), "airpods?", guest=guest)
        result = self.ask(ScriptedModel([tool("request_sign_in")], "Please sign in below to see your orders."),
                          "check my order", guest=guest)
        self.assertTrue(result["verification_required"])
        self.assertEqual(self.store.conversation(None, guest)["state"]["pending_question"], "check my order")
        challenge = self.store.start_recovery(guest, "0500000001")
        token, _ = self.store.verify_recovery(guest, challenge, "246810")
        self.assertEqual(self.store.resume_guest(token, guest), "check my order")
        carried = self.store.conversation(token)
        records = carried["state"]["records"]
        self.assertIn("airpods-pro-3", records["product"])
        self.assertFalse(records.get("order") or records.get("claim"), "no private records carried over")
        self.assertEqual(carried["turns"][-1]["event"]["kind"], "sign_in")
        self.assertEqual(carried["turns"][0]["user"], "airpods?")

    def test_other_customers_orders_cannot_be_displayed(self):
        mine, theirs = self.sign_in(), self.sign_in("0500000002", "135790")
        their_order = self.orders(theirs)[0]["id"]
        model = ScriptedModel([tool("get_order", order_id=their_order)], [tool("show_orders", order_ids=[their_order])], "Not found.")
        result = self.ask(model, f"show order {their_order}", token=mine)
        receipts = model.last_tool_results()
        self.assertIn("error", receipts[0])
        self.assertIn("Unknown order IDs", receipts[1]["error"])
        self.assertEqual(result["blocks"], [])
