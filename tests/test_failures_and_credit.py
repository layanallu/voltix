"""Why a reply failed, what the customer is told, and the low-credit warning. No paid inference."""

import asyncio
import json
import os
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from tests.support.fixtures import AgentCase
from voltix.api import create_app, failure_code
from voltix.assistant.credit import CreditMonitor, credit_state
from voltix.assistant.llm import ChatModel, ProviderError

ENV = {"VOLTIX_PROVIDER": "openrouter", "OPENROUTER_API_KEY": "test-key", "VOLTIX_ENABLE_INFERENCE": "1"}


async def no_wait(*_):
    return None


def failing(exc):
    class Failing:
        label = "failing"

        async def complete(self, *args, **kwargs):
            raise exc

    return Failing()


def key_reply(**data):
    return lambda request: httpx.Response(200, json={"data": {"label": "Voltix", **data}})


class ProviderFailureKinds(AgentCase):
    def call(self, handler):
        with patch.dict(os.environ, ENV), patch("voltix.assistant.llm.asyncio.sleep", new=no_wait):
            model = ChatModel(transport=httpx.MockTransport(handler))
            with self.assertRaises(ProviderError) as caught:
                asyncio.run(model.complete([{"role": "user", "content": "hi"}], []))
        return caught.exception

    def test_402_is_out_of_credit_with_openrouters_reason(self):
        error = self.call(lambda r: httpx.Response(402, json={
            "error": {"code": 402, "message": "Key limit exceeded",
                      "metadata": {"limit_source": "openrouter_key_limit"}}}))
        self.assertEqual((error.kind, error.status, error.limit_source), ("out_of_credit", 402, "openrouter_key_limit"))

    def test_rejected_key_and_rate_limit(self):
        self.assertEqual(self.call(lambda r: httpx.Response(401, json={})).kind, "auth")
        self.assertEqual(self.call(lambda r: httpx.Response(429, json={})).kind, "rate_limited")
        self.assertEqual(self.call(lambda r: httpx.Response(500, text="oops")).kind, "unavailable")

    def test_no_connection_is_unreachable_after_retries(self):
        attempts = []

        def handler(request):
            attempts.append(1)
            raise httpx.ConnectError("no route", request=request)

        error = self.call(handler)
        self.assertEqual((error.kind, error.status, len(attempts)), ("unreachable", None, 3))

    def test_failure_code_reads_nested_errors(self):
        self.assertEqual(failure_code([{"type": "ExceptionGroup"}, {"kind": "out_of_credit", "http_status": 402}]),
                         "provider_out_of_credit")
        self.assertEqual(failure_code([{"http_status": 403}]), "provider_auth")
        self.assertEqual(failure_code([{"type": "ValueError"}]), "assistant_unavailable")


class FailureApi(AgentCase):
    def records(self):
        path = self.store.path.parent / "agent-errors.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def test_out_of_credit_reply_code_status_and_record(self):
        client = TestClient(create_app(self.store, model=failing(
            ProviderError(402, "HTTP 402", limit_source="openrouter_credits"))))
        response = client.post("/api/chat", json={"message": "hi", "language": "en"})
        self.assertEqual(response.status_code, 503)
        detail = response.json()["detail"]
        self.assertEqual(detail["code"], "provider_out_of_credit")
        self.assertNotIn("operator", detail, "provider detail stays off the page by default")
        record = self.records()[-1]
        self.assertEqual((record["event"], record["code"], record["reference"]),
                         ("assistant_failure", "provider_out_of_credit", detail["reference"]))
        self.assertIn("utc", record)
        self.assertEqual(record["errors"][0]["limit_source"], "openrouter_credits")
        self.assertNotIn("hi", json.dumps(record["errors"]), "no message text in the log")

    def test_stream_carries_operator_detail_only_when_enabled(self):
        client = TestClient(create_app(self.store, model=failing(ProviderError(401, "HTTP 401"))))
        with patch.dict(os.environ, {"VOLTIX_OPERATOR_NOTICES": "1"}):
            lines = [json.loads(x) for x in client.post(
                "/api/chat/stream", json={"message": "hi", "language": "en"}).text.splitlines()]
        error = lines[-1]
        self.assertEqual((error["type"], error["code"]), ("error", "provider_auth"))
        self.assertEqual(error["operator"]["http_status"], 401)

    def test_unreachable_maps_to_gateway_timeout(self):
        client = TestClient(create_app(self.store, model=failing(ProviderError(None, "ConnectError", kind="unreachable"))))
        response = client.post("/api/chat", json={"message": "hi", "language": "en"})
        self.assertEqual((response.status_code, response.json()["detail"]["code"]), (504, "provider_unreachable"))


class CreditWarnings(AgentCase):
    def monitor(self, handler, events=None):
        clock = [1000.0]
        monitor = CreditMonitor(log=(events if events is not None else []).append,
                                transport=httpx.MockTransport(handler), clock=lambda: clock[0])
        return monitor, clock

    def test_states_from_key_limit(self):
        self.assertEqual(credit_state({"limit": 5, "limit_remaining": 3.2}, 1.0)["state"], "ok")
        self.assertEqual(credit_state({"limit": 5, "limit_remaining": 0.42}, 1.0)["state"], "low")
        self.assertEqual(credit_state({"limit": 5, "limit_remaining": 0}, 1.0)["state"], "exhausted")
        untracked = credit_state({"limit": None, "limit_remaining": None, "usage": 0.15}, 1.0)
        self.assertEqual((untracked["state"], untracked["usage_usd"]), ("untracked", 0.15))

    def test_low_credit_is_logged_once_and_cached(self):
        calls, events = [], []

        def handler(request):
            calls.append(request.headers["authorization"])
            return key_reply(limit=5, limit_remaining=0.4, usage=4.6)(request)

        with patch.dict(os.environ, ENV):
            monitor, clock = self.monitor(handler, events)
            first = asyncio.run(monitor.status())
            asyncio.run(monitor.status())
            clock[0] += 200
            asyncio.run(monitor.status())
        self.assertEqual((first["state"], first["remaining_usd"]), ("low", 0.4))
        self.assertEqual(calls, ["Bearer test-key", "Bearer test-key"], "cached between checks")
        self.assertEqual([e["event"] for e in events], ["credit_low"])

    def test_a_real_402_marks_credit_exhausted_until_a_good_reply(self):
        events = []
        with patch.dict(os.environ, ENV):
            monitor, _ = self.monitor(key_reply(limit=None, limit_remaining=None, usage=4.99), events)
            self.assertEqual(asyncio.run(monitor.status())["state"], "untracked")
            monitor.note_failure([{"kind": "out_of_credit", "limit_source": "openrouter_credits"}])
            after = asyncio.run(monitor.status())
            monitor.note_success()
            recovered = asyncio.run(monitor.status())
        self.assertEqual((after["state"], after["limit_source"]), ("exhausted", "openrouter_credits"))
        self.assertEqual(recovered["state"], "untracked")
        self.assertEqual([e["event"] for e in events], ["credit_exhausted"])

    def test_key_endpoint_problems_are_unknown_not_errors(self):
        with patch.dict(os.environ, ENV):
            rejected, _ = self.monitor(lambda r: httpx.Response(401, json={}))
            offline, _ = self.monitor(lambda r: (_ for _ in ()).throw(httpx.ConnectError("down", request=r)))
            self.assertEqual(asyncio.run(rejected.status())["reason"], "key_rejected")
            self.assertEqual(asyncio.run(offline.status())["reason"], "unreachable")

    def test_status_endpoint_shows_figures_only_to_the_store_team(self):
        with patch.dict(os.environ, ENV):
            monitor, _ = self.monitor(key_reply(limit=5, limit_remaining=0))
            client = TestClient(create_app(self.store, credit=monitor))
            customer = client.get("/api/assistant/status").json()
            with patch.dict(os.environ, {"VOLTIX_OPERATOR_NOTICES": "1"}):
                team = client.get("/api/assistant/status").json()
        self.assertEqual(customer, {"enabled": True, "available": False, "operator": False})
        self.assertEqual((team["credit"]["state"], team["credit"]["limit_usd"]), ("exhausted", 5.0))
        self.assertEqual(self.records()[-1]["event"], "credit_exhausted")

    def test_other_providers_skip_the_check(self):
        with patch.dict(os.environ, {**ENV, "VOLTIX_PROVIDER": "groq", "GROQ_API_KEY": "k"}):
            monitor, _ = self.monitor(lambda r: self.fail("must not call OpenRouter"))
            self.assertEqual(asyncio.run(monitor.status())["state"], "not_applicable")

    records = FailureApi.records
