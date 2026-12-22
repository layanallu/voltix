"""Trusted application events recorded into the conversation the agent remembers.

Confirmations, withdrawals and discards happen through trusted UI endpoints,
not through the model. They are appended here so the next agent turn knows
what the customer actually did.
"""

MEMORY_TURNS = 16


def record_event(history, event):
    history["turns"] = (history.get("turns", []) + [{"v": 2, "event": event}])[-MEMORY_TURNS:]


def clear_pending(state, ids):
    """Kept for store/lifecycle callers; pending ids are tracked on visible blocks."""
    pending = [i for i in state.get("pending_action_ids", []) if i not in ids]
    if pending:
        state["pending_action_ids"] = pending
    else:
        state.pop("pending_action_ids", None)
    state.pop("pending_action_id", None)
