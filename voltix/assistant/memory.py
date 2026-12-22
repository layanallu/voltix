"""What the agent remembers between turns.

Each saved turn keeps the customer's message, the model's own tool calls and
(compacted) tool results, and the model's actual reply. The model therefore
sees the real conversation, including what it already looked up and what it
put on screen, so it does not need to search again for facts it already has.

Older turns are reduced to their text to keep requests small. Trusted
application events (a customer confirming or withdrawing a request in the UI)
are replayed as short notes so the agent knows what really happened.
"""

from __future__ import annotations

import json
from typing import Any

from ..conversation import MEMORY_TURNS
from .records import bounded_json

FULL_TURNS = 2  # newest turns replayed with every tool result
TRIMMED_TURNS = 2  # next turns replayed with shortened tool results
TRIMMED_RESULT_CHARS = 1200
MAX_CONTEXT_CHARS = 28000


def _event_note(event: dict) -> str:
    fields = ", ".join(f"{k}={v}" for k, v in event.items() if v is not None)
    return f"(Application record, not written by the assistant: {fields}.)"


def _legacy_text(content: Any) -> str:
    """Turns saved by earlier versions stored JSON envelopes as assistant content."""
    if not isinstance(content, str):
        return ""
    try:
        data = json.loads(content)
    except (TypeError, ValueError):
        return content
    if isinstance(data, dict) and isinstance(data.get("text"), str):
        return data["text"]
    return ""


def _shorten(content: str) -> str:
    if len(content) <= TRIMMED_RESULT_CHARS:
        return content
    try:
        return bounded_json(json.loads(content), TRIMMED_RESULT_CHARS)
    except (TypeError, ValueError):
        return content[:TRIMMED_RESULT_CHARS]


def turn_messages(turn: Any, detail: str) -> list[dict]:
    """Expand one stored turn. detail is 'full', 'trimmed' or 'text'."""
    if isinstance(turn, dict) and turn.get("v") == 2:
        if "event" in turn:
            return [{"role": "assistant", "content": _event_note(turn["event"])}]
        out = [{"role": "user", "content": turn.get("user", "")}]
        if detail != "text":
            for m in turn.get("messages", []):
                if m.get("role") == "tool" and detail == "trimmed":
                    m = {**m, "content": _shorten(m.get("content", ""))}
                out.append(m)
        if turn.get("reply"):
            out.append({"role": "assistant", "content": turn["reply"]})
        return out
    if isinstance(turn, list):  # earlier storage format: keep plain text only
        out = []
        for m in turn:
            if not isinstance(m, dict) or m.get("tool_calls"):
                continue
            if m.get("role") == "user":
                out.append({"role": "user", "content": str(m.get("content", ""))[:2000]})
            elif m.get("role") == "assistant":
                text = _legacy_text(m.get("content"))
                if text:
                    out.append({"role": "assistant", "content": text[:2000]})
        return out
    return []


def context_messages(turns: list) -> list[dict]:
    """Replay saved turns, newest in most detail, within a character budget."""
    turns = [t for t in turns if t][-MEMORY_TURNS:]
    groups: list[list[dict]] = []
    total = 0
    real_turns = 0
    for turn in reversed(turns):
        is_event = isinstance(turn, dict) and "event" in turn
        if not is_event:
            real_turns += 1
        detail = "full" if real_turns <= FULL_TURNS else "trimmed" if real_turns <= FULL_TURNS + TRIMMED_TURNS else "text"
        group = turn_messages(turn, detail)
        size = len(json.dumps(group, ensure_ascii=False))
        if groups and total + size > MAX_CONTEXT_CHARS:
            break
        groups.append(group)
        total += size
    messages = [m for group in reversed(groups) for m in group]
    # Providers reject a history that starts with an orphaned assistant or tool message.
    while messages and messages[0]["role"] == "tool":
        messages.pop(0)
    return messages


def new_turn(user: str, messages: list[dict], reply: str) -> dict:
    return {"v": 2, "user": user, "messages": messages, "reply": reply}
