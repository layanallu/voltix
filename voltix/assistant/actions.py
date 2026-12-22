"""Trusted action components, built only from MCP draft-tool results.

When a tool marked as a draft action (``voltix.action: draft`` in its MCP
metadata) returns a proposal, the application renders the matching review form
itself. The model never writes these forms and cannot mark anything as
confirmed: confirmation happens only when the customer presses the form's
button, which calls a separate, non-discoverable MCP scope.
"""

from __future__ import annotations

from ..contracts import ACTION_MODELS
from ..tool_metadata import ACTION_META
from .records import model_view

PENDING_VIEWS = frozenset(("form", "commerce_form", "withdrawal_form"))


def action_block(tool, data: dict, language: str) -> dict | None:
    meta = getattr(tool, "meta", None) or {}
    if meta.get("voltix.action") != "draft" or not isinstance(data, dict) or "error" in data:
        return None
    descriptor = (meta.get(ACTION_META) or {}).get(data.get("status"))
    if not isinstance(descriptor, dict):
        return None
    phase, view, id_field = (descriptor.get(k) for k in ("phase", "view", "id_field"))
    identifier = data.get(id_field) if isinstance(id_field, str) else None
    if phase != "pending" or not isinstance(identifier, str) or not identifier or len(identifier) > 128:
        return None
    if view in ACTION_MODELS and view in PENDING_VIEWS:
        try:
            payload = ACTION_MODELS[view].model_validate(data).model_dump(mode="json")
        except (ValueError, TypeError):
            return None
    else:
        # A new draft tool without a dedicated renderer is shown read-only.
        view, payload = "record", model_view(data, language)
    action = {"phase": phase, "id": identifier}
    predecessor = data.get("supersedes")
    if isinstance(predecessor, str) and predecessor != identifier:
        action["supersedes"] = predecessor
    return {"type": view, "data": payload, "action": action}


def merge_actions(blocks: list[dict]) -> list[dict]:
    """Keep the newest form per proposal and drop drafts a revision replaced."""
    by_id: dict[str, dict] = {}
    for block in blocks:
        by_id[block["action"]["id"]] = block
    superseded = {b["action"].get("supersedes") for b in by_id.values()}
    result = []
    for identifier, block in by_id.items():
        if identifier in superseded:
            continue
        chain, prev = [], block["action"].get("supersedes")
        while prev and prev not in chain:
            chain.append(prev)
            prev = by_id.get(prev, {}).get("action", {}).get("supersedes")
        if chain:
            block["action"]["replaces"] = chain
        result.append(block)
    return result


def pending_id(block: dict) -> str | None:
    if block.get("action", {}).get("phase") == "pending":
        return block["action"].get("id")
    if block.get("type") in PENDING_VIEWS:
        return block.get("data", {}).get("proposal_id")
    return None


def prune_replaced(visible: list[dict], new_blocks: list[dict]) -> list[dict]:
    """Remove older copies of a form that this turn re-issued or replaced."""
    ids = {
        i
        for b in new_blocks
        for i in (pending_id(b), b.get("action", {}).get("supersedes"), *b.get("action", {}).get("replaces", []))
        if i
    }
    if not ids:
        return visible
    return [
        {**m, "blocks": [b for b in m["blocks"] if pending_id(b) not in ids]} if m.get("blocks") else m
        for m in visible
    ]
