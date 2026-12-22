"""OpenAI-compatible chat-completions client (OpenRouter, NVIDIA, Groq).

One class, one method. Any object with the same ``complete`` coroutine can
stand in for it, which is how the replay tests run without paid inference.
"""

from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass, field

import httpx

from ..provider_config import settings

MAX_OUTPUT_TOKENS = int(os.getenv("VOLTIX_MAX_OUTPUT_TOKENS", "1500"))


@dataclass
class Completion:
    message: dict
    finish_reason: str
    usage: dict = field(default_factory=dict)
    elapsed_s: float = 0.0


class ProviderError(RuntimeError):
    """A failed model call, with a ``kind`` the UI and the error log can act on.

    Kinds: ``out_of_credit`` (HTTP 402), ``auth`` (401/403), ``rate_limited`` (429),
    ``unreachable`` (no connection or timeout) and ``unavailable`` (anything else).
    ``limit_source`` is OpenRouter's reason for a 402, when it sends one.
    """

    def __init__(self, status: int | None, message: str, kind: str | None = None, limit_source: str | None = None):
        super().__init__(message)
        self.status = status
        self.kind = kind or failure_kind(status)
        self.limit_source = limit_source


def failure_kind(status: int | None) -> str:
    if status == 402:
        return "out_of_credit"
    if status in (401, 403):
        return "auth"
    if status == 429:
        return "rate_limited"
    return "unavailable"


def limit_source(response: httpx.Response) -> str | None:
    """OpenRouter puts the reason for a 402 in error.metadata.limit_source."""
    try:
        source = response.json()["error"]["metadata"]["limit_source"]
    except (ValueError, KeyError, TypeError):
        return None
    return source if isinstance(source, str) and len(source) < 80 else None


class ChatModel:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self.transport = transport
        self.provider, self.url, self.model, self.key_env, self.temperature, self.effort = settings()

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.model}"

    async def complete(self, messages: list[dict], tools: list[dict], tool_choice: str = "auto") -> Completion:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": MAX_OUTPUT_TOKENS,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
            payload["parallel_tool_calls"] = True
        if self.provider == "openrouter":
            payload["usage"] = {"include": True}
            if self.effort != "default":
                payload["reasoning"] = {"effort": self.effort, "exclude": False}
        elif self.provider == "nvidia":
            payload["chat_template_kwargs"] = {"enable_thinking": self.effort != "none"}
        headers = {"Authorization": "Bearer " + os.environ[self.key_env].strip()}
        if self.provider == "openrouter":
            headers.update({"HTTP-Referer": "http://localhost:8000", "X-Title": "Voltix demo"})
        start = time.monotonic()
        async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=8), transport=self.transport) as client:
            for attempt in range(3):
                try:
                    response = await client.post(self.url, headers=headers, json=payload)
                except (httpx.ConnectError, httpx.ReadTimeout, httpx.ConnectTimeout) as exc:
                    if attempt == 2:
                        raise ProviderError(None, type(exc).__name__, kind="unreachable") from exc
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                if response.status_code in (429, 502, 503, 504) and attempt < 2:
                    await asyncio.sleep(0.8 * (attempt + 1))
                    continue
                break
        if response.status_code >= 400:
            raise ProviderError(
                response.status_code,
                f"Provider returned HTTP {response.status_code}",
                limit_source=limit_source(response) if response.status_code == 402 else None,
            )
        body = response.json()
        choice = (body.get("choices") or [{}])[0]
        message = choice.get("message")
        if not isinstance(message, dict) or body.get("error"):
            raise ProviderError(None, "Provider returned no message")
        return Completion(
            message=message,
            finish_reason=choice.get("finish_reason") or "stop",
            usage=body.get("usage") or {},
            elapsed_s=round(time.monotonic() - start, 3),
        )
