"""Agent loop behaviour with a scripted model against the real MCP server."""

import json

from tests.support.fixtures import AgentCase
from tests.support.scripted import ScriptedModel, tool
from voltix.assistant.memory import context_messages
from voltix.assistant.runtime import MAX_ROUNDS


class ComponentsAndTools(AgentCase):
    def test_comparison_uses_catalog_records_and_finishes_in_one_round_with_text(self):
        guest = self.store.guest()
        model = ScriptedModel(
            [tool("search_products", query="MacBook Air"), tool("search_products", query="Zenbook")],
            {
                "content": "For university I'd pick the MacBook Air: lighter and longer battery life.",
                "tool_calls": [tool("show_products", product_ids=["macbook-air-m5", "zenbook-a14-ux3407na"], style="compare")],
            },
        )
        result = self.ask(model, "compare the macbook air and zenbook", guest=guest)
        self.assertEqual(len(model.requests), 2, "text written alongside a display call ends the turn")
        self.assertEqual([b["type"] for b in result["blocks"]], ["comparison"])
        products = result["blocks"][0]["data"]["products"]
        catalog = {p.id: p for p in self.store.catalog().products}
        self.assertEqual([p["price"] for p in products], [catalog[p["id"]].price for p in products])
        self.assertIn("specs", products[0])  # full record for the renderer, not model-written values
        self.assertTrue(result["text"].startswith("For university"))

    def test_unknown_ids_come_back_as_a_correctable_error(self):
        guest = self.store.guest()
        model = ScriptedModel(
            [tool("search_products", query="AirPods")],
            [tool("show_products", product_ids=["airpods-pro-9"], style="cards")],
            [tool("show_products", product_ids=["airpods-pro-3"], style="cards")],
            "Here are the AirPods Pro 3.",
        )
        result = self.ask(model, "show me airpods", guest=guest)
        errors = [m for m in model.requests[2][0] if m["role"] == "tool" and "Unknown product IDs" in m["content"]]
        self.assertTrue(errors and "airpods-pro-3" in errors[0]["content"], "error lists the known IDs")
        self.assertEqual(result["blocks"][0]["data"]["products"][0]["id"], "airpods-pro-3")

    def test_question_card_limits_are_reported_not_silently_dropped(self):
        guest = self.store.guest()
        nine = [f"Option {i}" for i in range(9)]
        model = ScriptedModel(
            [tool("ask_customer", question="Which one?", fields=[{"label": "Pick", "kind": "single", "options": nine}])],
            [tool("ask_customer", question="Which one?", fields=[{"label": "Pick", "kind": "single", "options": ["Only"]}])],
            [tool("ask_customer", question="What is happening?", fields=[{"label": "Symptom", "kind": "single",
                                                                           "options": ["Won't turn on", "Overheating", "Battery drains"]}])],
            "Sorry to hear that. What is happening?",
        )
        result = self.ask(model, "my laptop is not working", guest=guest)
        results = model.last_tool_results()
        self.assertIn("At most 8 options", results[0]["error"])
        self.assertIn("at least 2 distinct options", results[1]["error"])
        self.assertEqual([o["label"] for o in result["interaction"]["fields"][0]["options"]],
                         ["Won't turn on", "Overheating", "Battery drains"])

    def test_cards_cannot_ask_for_credentials(self):
        model = ScriptedModel(
            [tool("ask_customer", question="What is your mobile number?", fields=[{"label": "Mobile number", "kind": "text"}])],
            "Could you tell me more?",
        )
        result = self.ask(model, "help", guest=self.store.guest())
        self.assertNotIn("interaction", result)
        self.assertIn("Do not ask for contact details", model.last_tool_results()[0]["error"])

    def test_repeated_identical_read_in_one_turn_is_served_without_a_new_mcp_call(self):
        model = ScriptedModel(
            [tool("search_products", query="AirPods")],
            [tool("search_products", query="AirPods")],
            "AirPods Pro 3 is the one we carry.",
        )
        result = self.ask(model, "airpods?", guest=self.store.guest())
        self.assertEqual(result["metrics"]["mcp_calls"], 1)
        self.assertIn("already made", model.last_tool_results()[-1]["note"])

    def test_hallucinated_tool_gets_a_clear_error_then_plain_text_works(self):
        model = ScriptedModel([tool("answer", text="Hi")], "Hi! How can I help?")
        result = self.ask(model, "hello", guest=self.store.guest())
        self.assertIn("no tool named answer", model.last_tool_results()[0]["error"])
        self.assertEqual(result["text"], "Hi! How can I help?")
        self.assertEqual(result["status"], "dialogue")

    def test_mcp_validation_errors_reach_the_model(self):
        model = ScriptedModel([tool("search_knowledge", query="")], "Could you tell me what you need help with?")
        self.ask(model, "?", guest=self.store.guest())
        error = model.last_tool_results()[0]["error"]
        self.assertNotEqual(error, "Tool request denied or invalid")
        self.assertIn("query", error.lower())

    def test_round_limit_forces_a_text_answer(self):
        steps = [[tool("search_products", query=f"phone {i}")] for i in range(MAX_ROUNDS - 1)] + ["Here is what I found."]
        model = ScriptedModel(*steps)
        result = self.ask(model, "phones", guest=self.store.guest())
        self.assertEqual(model.requests[-1][2], "none")
        self.assertEqual(len(model.requests), MAX_ROUNDS)
        self.assertEqual(result["text"], "Here is what I found.")

    def test_empty_model_reply_is_reported_honestly(self):
        result = self.ask(ScriptedModel(""), "hello", guest=self.store.guest())
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("couldn't finish", result["text"])

    def test_new_mcp_tool_is_discovered_without_prompt_changes(self):
        model = ScriptedModel("ok")
        self.ask(model, "hi", token=self.sign_in())
        names = model.requests[0][1]
        for expected in ("search_products", "find_customer_orders", "prepare_claim", "show_products", "show_orders"):
            self.assertIn(expected, names)
        system = model.requests[0][0][0]["content"]
        for business_tool in ("search_products", "find_customer_orders", "prepare_claim"):
            self.assertNotIn(business_tool, system, "the prompt does not hardcode business tool names")


class Memory(AgentCase):
    def test_second_turn_sees_previous_results_and_reuses_cached_records(self):
        guest = self.store.guest()
        self.ask(ScriptedModel([tool("search_products", query="AirPods")], "We have AirPods Pro 3 at 999 SAR."),
                 "do you have airpods", guest=guest)
        model = ScriptedModel(
            {"content": "Great choice. Pick your options below.",
             "tool_calls": [tool("show_products", product_ids=["airpods-pro-3"], style="configure")]}
        )
        result = self.ask(model, "I'll take them", guest=guest)
        context = model.requests[0][0]
        self.assertTrue(any(m["role"] == "tool" and "airpods-pro-3" in m["content"] for m in context))
        self.assertTrue(any(m["role"] == "assistant" and m.get("content") == "We have AirPods Pro 3 at 999 SAR." for m in context))
        self.assertEqual(result["metrics"]["mcp_calls"], 0, "no repeat search needed")
        self.assertEqual(result["blocks"][0]["type"], "configuration")

    def test_reply_saved_is_the_model_reply_not_an_app_fallback(self):
        guest = self.store.guest()
        self.ask(ScriptedModel("Which laptop is it, and what happens when you press power?"), "my laptop is broken", guest=guest)
        turns = self.store.conversation(None, guest)["turns"]
        self.assertEqual(turns[-1]["reply"], "Which laptop is it, and what happens when you press power?")

    def test_older_turns_shrink_to_text(self):
        guest = self.store.guest()
        for i in range(5):
            self.ask(ScriptedModel([tool("search_knowledge", query="warranty")], f"answer {i}"), f"q{i}", guest=guest)
        messages = context_messages(self.store.conversation(None, guest)["turns"])
        tool_messages = [m for m in messages if m["role"] == "tool"]
        self.assertEqual(len(tool_messages), 4, "only the newest four turns replay tool results")
        self.assertEqual([m["content"] for m in messages if m["role"] == "user"], [f"q{i}" for i in range(5)])

    def test_legacy_saved_turns_still_load(self):
        legacy = [[{"role": "user", "content": "hi"}, {"role": "assistant", "content": json.dumps({"text": "Hello!"})}]]
        self.assertEqual(context_messages(legacy), [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hello!"}])

    def test_records_are_isolated_per_conversation(self):
        first, second = self.store.guest(), self.store.guest()
        self.ask(ScriptedModel([tool("search_products", query="AirPods")], "ok"), "airpods", guest=first)
        model = ScriptedModel([tool("show_products", product_ids=["airpods-pro-3"], style="cards")], "ok")
        result = self.ask(model, "show airpods", guest=second)
        self.assertEqual(result["blocks"], [])
        self.assertIn("Unknown product IDs", model.last_tool_results()[0]["error"])


class ConversationState(AgentCase):
    def test_identified_customer_and_discussed_order_are_tracked(self):
        token = self.sign_in()
        order = self.orders(token)[0]["id"]
        self.ask(ScriptedModel([tool("get_order", order_id=order)], "It is on its way."), "where is my order", token=token)
        model = ScriptedModel("It should arrive soon.")
        self.ask(model, "when will it arrive?", token=token)
        system = model.requests[0][0][0]["content"]
        self.assertIn("identified customer: Layan Allhidaan (mobile ending 001)", system)
        self.assertIn(order, system)

    def test_denied_lookups_do_not_become_the_focus(self):
        mine, theirs = self.sign_in(), self.sign_in("0500000002", "135790")
        foreign = self.orders(theirs)[0]["id"]
        self.ask(ScriptedModel([tool("get_order", order_id=foreign)], "Not found."), "order?", token=mine)
        self.assertNotIn("order_id", self.store.conversation(mine)["state"].get("focus", {}))
