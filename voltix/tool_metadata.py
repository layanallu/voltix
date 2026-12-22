"""Voltix MCP metadata contract; independent of storefront and provider adapters."""

ACTION_META = "voltix.presentation"


def action_meta(*outcomes):
    """Build discovery metadata from (wire status, phase, view, id field)."""
    return {
        "voltix.action": "draft",
        ACTION_META: {
            status: {"phase": phase, "view": view, "id_field": id_field}
            for status, phase, view, id_field in outcomes
        },
    }
