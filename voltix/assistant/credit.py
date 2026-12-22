"""Watches the OpenRouter key's remaining credit, so the store team is warned early.

OpenRouter's ``GET /api/v1/key`` works with the same key the assistant uses and
costs nothing. It reports the key's own spending cap (``limit_remaining``), but
not the account balance: reading that needs a separate management key, which
Voltix does not ask for. So:

* a key with a credit limit gives ``ok``, ``low`` or ``exhausted``;
* a key without one gives ``untracked`` (usage only);
* a real HTTP 402 from a chat call marks the credit ``exhausted`` whatever the
  key endpoint says, because that also covers an empty account balance.

State changes to ``low`` and ``exhausted`` are written once to the error log.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Callable

import httpx

from ..provider_config import configured, settings

KEY_URL = "https://openrouter.ai/api/v1/key"
CACHE_SECONDS = 120


def warn_below() -> float:
    try:
        return max(0.0, float(os.getenv("VOLTIX_CREDIT_WARN_USD", "1.00")))
    except ValueError:
        return 1.0


def money(value) -> float | None:
    return round(float(value), 4) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def credit_state(data: dict, threshold: float) -> dict:
    """Turn OpenRouter's key data into the small record the UI shows."""
    limit = money(data.get("limit"))
    remaining = money(data.get("limit_remaining"))
    usage = money(data.get("usage"))
    if limit is None or remaining is None:
        state = "untracked"
    elif remaining <= 0:
        state = "exhausted"
    elif remaining < threshold:
        state = "low"
    else:
        state = "ok"
    return {
        "state": state,
        "limit_usd": limit,
        "remaining_usd": remaining,
        "usage_usd": usage,
        "usage_today_usd": money(data.get("usage_daily")),
        "warn_below_usd": threshold,
    }


class CreditMonitor:
    def __init__(
        self,
        log: Callable[[dict], None] = lambda event: None,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.log = log
        self.transport = transport
        self.clock = clock
        self.cached: dict | None = None
        self.checked_at = -CACHE_SECONDS
        self.failure: dict | None = None  # set by a real 402, cleared by the next good reply
        self.reported: str | None = None

    def enabled(self) -> bool:
        return configured() and os.getenv("VOLTIX_PROVIDER", "openrouter") == "openrouter"

    async def status(self, force: bool = False) -> dict:
        if not self.enabled():
            return {"state": "not_applicable"}
        if force or self.cached is None or self.clock() - self.checked_at >= CACHE_SECONDS:
            self.cached = await self._fetch()
            self.checked_at = self.clock()
        result = dict(self.cached)
        if self.failure and result["state"] != "exhausted":
            result.update(self.failure)
        self._report(result)
        return result

    async def _fetch(self) -> dict:
        key_env = settings()[3]
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(8, connect=4), transport=self.transport) as client:
                response = await client.get(
                    KEY_URL, headers={"Authorization": "Bearer " + os.environ[key_env].strip()}
                )
        except httpx.HTTPError:
            return {"state": "unknown", "reason": "unreachable"}
        if response.status_code in (401, 403):
            return {"state": "unknown", "reason": "key_rejected"}
        if response.status_code >= 400:
            return {"state": "unknown", "reason": f"http_{response.status_code}"}
        try:
            data = response.json()["data"]
        except (ValueError, KeyError, TypeError):
            return {"state": "unknown", "reason": "unexpected_reply"}
        return credit_state(data if isinstance(data, dict) else {}, warn_below())

    def note_failure(self, details: list[dict]) -> None:
        for item in details:
            if item.get("kind") == "out_of_credit":
                self.failure = {"state": "exhausted", "limit_source": item.get("limit_source")}
                self.checked_at = -CACHE_SECONDS  # read the key again on the next status check

    def note_success(self) -> None:
        if self.failure:
            self.failure = None
            self.checked_at = -CACHE_SECONDS

    def _report(self, result: dict) -> None:
        state = result["state"]
        if state in ("low", "exhausted") and state != self.reported:
            event = {
                "event": "credit_" + state,
                "remaining_usd": result.get("remaining_usd"),
                "limit_usd": result.get("limit_usd"),
                "limit_source": result.get("limit_source"),
            }
            logging.getLogger("voltix.agent").warning("OpenRouter credit %s: %s", state, event)
            self.log(event)
        if state in ("ok", "low", "exhausted"):
            self.reported = state if state != "ok" else None
