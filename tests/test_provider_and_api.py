"""The provider client's wire format and the chat API, without paid inference."""

import asyncio
import json
import os
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from tests.support.fixtures import AgentCase
from tests.support.scripted import ScriptedModel, tool
from voltix.api import create_app
from voltix.assistant.llm import ChatModel, ProviderError

ENV = {"VOLTIX_PROVIDER": "openrouter", "OPENROUTER_API_KEY": "test-key", "VOLTIX_ENABLE_INFERENCE": "1",
       "VOLTIX_MODEL": "qwen/qwen4-35b-a3b"}


class ProviderWire(AgentCase):
    def test_openrouter_request_shape(self):
        seen = {}

        def handler(request):
            seen["body"] = json.loads(request.content)
            seen["auth"] = request.headers["authorization"]
            return httpx.Response(200, json={
                "choices": [{"message": {"role": "assistant", "content": "Hi"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 2, "cost": 0.00001},
            })

        with patch.dict(os.environ, ENV):
            model = ChatModel(transport=httpx.MockTransport(handler))
            done = asyncio.run(model.complete([{"role": "user", "content": "hi"}],
                                              [{"type": "function", "function": {"name": "x", "parameters": {}}}], "none"))
        body = seen["body"]
        self.assertEqual(body["model"], "qwen/qwen4-35b-a3b")
        self.assertEqual(body["tool_choice"], "none")
        self.assertEqual(body["reasoning"]["effort"], "low")
        self.assertNotIn("response_format", body, "no JSON mode mixed with native tools")
        self.assertEqual(seen["auth"], "Bearer test-key")
        self.assertEqual(done.message["content"], "Hi")
        self.assertEqual(done.usage["cost"], 0.00001)

    def test_provider_errors_are_typed_and_retried(self):
        attempts = []

        def handler(request):
            attempts.append(1)
            return httpx.Response(429, json={"error": {"message": "rate limited"}})

        async def no_wait(*_):
            return None

        with patch.dict(os.environ, ENV), patch("voltix.assistant.llm.asyncio.sleep", new=no_wait):
            model = ChatModel(transport=httpx.MockTransport(handler))
            with self.assertRaises(ProviderError) as caught:
                asyncio.run(model.complete([{"role": "user", "content": "hi"}], []))
        self.assertEqual(caught.exception.status, 429)
        self.assertEqual(len(attempts), 3)


class ChatApi(AgentCase):
    def test_chat_endpoint_returns_reply_components_and_history(self):
        model = ScriptedModel(
            [tool("search_products", query="AirPods")],
            {"content": "AirPods Pro 3 is our pick for noise cancelling.",
             "tool_calls": [tool("show_products", product_ids=["airpods-pro-3"], style="cards")]},
        )
        client = TestClient(create_app(self.store, model=model))
        response = client.post("/api/chat", json={"message": "best earbuds?", "language": "en"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["blocks"][0]["type"], "card")
        self.assertFalse(body["session_verified"])
        history = client.get("/api/session").json()["messages"]
        self.assertEqual([m["role"] for m in history], ["user", "assistant"])
        self.assertEqual(history[1]["text"], "AirPods Pro 3 is our pick for noise cancelling.")

    def test_stream_endpoint_reports_tool_progress(self):
        model = ScriptedModel([tool("search_knowledge", query="returns")], "You can return unopened items within the window.")
        client = TestClient(create_app(self.store, model=model))
        lines = [json.loads(x) for x in client.post("/api/chat/stream", json={"message": "returns?", "language": "en"}).text.splitlines()]
        stages = [x.get("stage") for x in lines if x["type"] == "progress"]
        self.assertIn("tool", stages)
        self.assertEqual(lines[-1]["type"], "result")

    def test_provider_failure_maps_to_rate_limit_code(self):
        class Failing:
            label = "failing"

            async def complete(self, *args, **kwargs):
                raise ProviderError(429, "rate limited")

        client = TestClient(create_app(self.store, model=Failing()))
        response = client.post("/api/chat", json={"message": "hi", "language": "en"})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["detail"]["code"], "provider_rate_limited")
