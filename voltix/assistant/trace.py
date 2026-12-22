"""Per-turn telemetry: model calls, tool calls, tokens, cost and latency.

Enabled with VOLTIX_AGENT_TRACE=1 (metadata only) or VOLTIX_AGENT_DEBUG_TRACE=1
(adds redacted text, arguments and replies). Written to runtime/agent-activity.jsonl.
No extra inference is spent on telemetry.
"""

from __future__ import annotations

import os
import time
import uuid
from datetime import datetime, timezone

from ..activity import append_private, redact


def enabled() -> bool:
    return os.getenv("VOLTIX_AGENT_TRACE") == "1" or debug()


def debug() -> bool:
    return os.getenv("VOLTIX_AGENT_DEBUG_TRACE") == "1"


class Trace:
    def __init__(self, model_label: str, message: str, verified: bool):
        self.started = time.monotonic()
        self.row = {
            "turn_id": uuid.uuid4().hex,
            "utc": datetime.now(timezone.utc).isoformat(),
            "model": model_label,
            "verified": verified,
            "model_calls": [],
            "tool_calls": [],
        }
        if debug():
            self.row["message"] = redact(message)

    def model_call(self, completion, round_index: int, context_chars: int) -> None:
        usage = completion.usage or {}
        entry = {
            "round": round_index,
            "finish": completion.finish_reason,
            "elapsed_s": completion.elapsed_s,
            "context_chars": context_chars,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
            "cost": usage.get("cost"),
            "tool_calls": [c.get("function", {}).get("name") for c in completion.message.get("tool_calls") or []],
        }
        if debug():
            entry["content"] = redact(completion.message.get("content") or "")
        self.row["model_calls"].append(entry)

    def tool_call(self, name: str, kind: str, ok: bool, elapsed_s: float, chars: int, cached: bool, args=None) -> None:
        entry = {"name": name, "kind": kind, "ok": ok, "elapsed_s": elapsed_s, "result_chars": chars, "cached": cached}
        if debug():
            entry["arguments"] = redact(args)
        self.row["tool_calls"].append(entry)

    def finish(self, store, result: dict) -> dict:
        calls = self.row["model_calls"]
        summary = {
            "elapsed_s": round(time.monotonic() - self.started, 3),
            "model_calls": len(calls),
            "mcp_calls": sum(t["kind"] == "mcp" and not t["cached"] for t in self.row["tool_calls"]),
            "ui_calls": sum(t["kind"] == "ui" for t in self.row["tool_calls"]),
            "repeated_calls_served_from_memory": sum(t["cached"] for t in self.row["tool_calls"]),
            "prompt_tokens": sum(c["prompt_tokens"] or 0 for c in calls),
            "completion_tokens": sum(c["completion_tokens"] or 0 for c in calls),
            "cost": round(sum(c["cost"] or 0 for c in calls), 6),
            "status": result.get("status"),
            "components": [b["type"] for b in result.get("blocks", [])]
            + (["interaction"] if result.get("interaction") else []),
        }
        self.row["summary"] = summary
        if debug():
            self.row["reply"] = redact(result.get("text", ""))
        if enabled():
            append_private(store.path.parent / "agent-activity.jsonl", self.row)
        return summary
