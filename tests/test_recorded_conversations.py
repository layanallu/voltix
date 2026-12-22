"""Replay of real recorded conversations through the agent runtime.

The fixture is a per-turn trace captured from an earlier prototype with Qwen4
35B A3B on OpenRouter. Each replay feeds the model decisions that were actually
recorded (tool calls and the drafted reply) into the new runtime, so it shows
what the customer would now see from the same model output, at no inference cost.
"""

import json
from pathlib import Path

from tests.support.fixtures import AgentCase
from tests.support.scripted import ScriptedModel, tool

TRACE = Path(__file__).parent / "fixtures" / "recorded-qwen-trace.jsonl"


def recorded_turn(index):
    turns = [json.loads(line) for line in TRACE.read_text(encoding="utf-8").splitlines() if line.strip()]
    turn = turns[index]
    message = next(e["details"]["message"] for e in turn["events"] if e["phase"] == "customer_request")
    old_text = next(e["details"]["text"] for e in turn["events"] if e["phase"] == "final_response")
    steps = []
    for event in turn["events"]:
        if event["phase"] != "reasoning":
            continue
        details = event.get("details") or {}
        if details.get("tool_calls"):
            steps.append([tool(c["function"]["name"], **c["function"]["arguments"]) for c in details["tool_calls"]])
        elif isinstance(details.get("draft"), str):
            steps.append(details["draft"])
    return message, old_text, steps, turn


class RecordedFailures(AgentCase):
    def test_laptop_troubleshooting_answer_is_no_longer_replaced(self):
        message, old_text, steps, turn = recorded_turn(0)
        self.assertEqual(old_text, "Voltix help articles")
        result = self.ask(ScriptedModel(*steps), message, guest=self.store.guest())
        self.assertEqual(result["text"], steps[-1])
        self.assertIn("What exactly is happening", result["text"])
        self.assertEqual(result["metrics"]["model_calls"], 2)
        old_calls = sum(e["phase"] in ("reasoning", "review", "presentation") for e in turn["events"])
        self.assertGreater(old_calls, result["metrics"]["model_calls"])

    def test_warranty_question_is_delivered_instead_of_could_not_verify(self):
        message, old_text, steps, turn = recorded_turn(3)
        self.assertEqual(old_text, "I couldn’t verify my response. Please try again.")
        names = [s[0]["function"]["name"] for s in steps if isinstance(s, list)]
        self.assertEqual(names, ["find_customer_orders", "answer", "search_knowledge"])
        model = ScriptedModel(*steps)
        result = self.ask(model, message, token=self.sign_in())
        self.assertEqual(result["text"], steps[-1])
        self.assertNotEqual(result["status"], "unavailable")
        self.assertTrue(any("no tool named answer" in r.get("error", "") for r in model.last_tool_results()))

    def test_symptom_question_reaches_the_customer_as_a_card(self):
        """Prototype: a reviewer step tried to add this card, ran out of tokens, and both were lost."""
        message, _, steps, _ = recorded_turn(0)
        steps[-1] = {
            "content": steps[-1].split("\n\n")[0],
            "tool_calls": [tool("ask_customer", question="What's happening with your laptop?", fields=[{
                "label": "Which best describes the problem?", "kind": "single",
                "options": ["It won't power on", "Screen stays black", "Battery or charging", "Something else"]}])],
        }
        result = self.ask(ScriptedModel(*steps), message, guest=self.store.guest())
        self.assertEqual(len(result["interaction"]["fields"][0]["options"]), 4)
        self.assertTrue(result["text"].startswith("Sorry to hear that"))

    def test_nine_option_picker_is_reported_to_the_model(self):
        """Prototype turn 8: a nine-option picker was dropped silently while the text still pointed at it."""
        _, _, _, turn = recorded_turn(8)
        final = next(e["details"]["draft"] for e in turn["events"] if e["phase"] == "final_response")
        recorded_field = final["interaction"]["fields"][0]
        labels = [o["label"] for o in recorded_field["options"]]
        self.assertEqual(len(labels), 9)
        model = ScriptedModel(
            [tool("ask_customer", question=final["interaction"]["title"], fields=[{"label": recorded_field["label"], "kind": "single", "options": labels}])],
            "Which two products would you like to compare?",
        )
        result = self.ask(model, "Help me compare two products.", guest=self.store.guest())
        self.assertIn("At most 8 options", model.last_tool_results()[0]["error"])
        self.assertNotIn("interaction", result)


class RecordedCost(AgentCase):
    def test_recorded_turn_costs(self):
        """Documents the prototype baseline that the new loop is compared against."""
        turns = [json.loads(line) for line in TRACE.read_text(encoding="utf-8").splitlines() if line.strip()]
        calls = [sum(e["phase"] in ("reasoning", "review", "presentation") for e in t["events"]) for t in turns]
        self.assertEqual(max(calls), 8)
        self.assertGreater(sum(calls) / len(calls), 4)
