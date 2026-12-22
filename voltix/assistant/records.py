"""Authoritative MCP records remembered for the length of a conversation.

Every record the agent has seen through MCP is kept here, keyed by its business
ID. Two things read from it:

* the UI tools, which render cards, comparisons and order views from these raw
  records (never from model-written values), and
* the compact projections sent to the model, which are smaller, single-language
  views of the same records.

The cache belongs to one conversation key (one customer or one guest), so it
cannot leak records across accounts.
"""

from __future__ import annotations

import json
from typing import Any

# Plain meaning of each order status. Cancellation follows the same rule as checkout (commerce.CANCELLABLE).
CANCELLABLE = frozenset(("received", "preparing"))
STATUS_NOTES = {
    "received": "order placed, not yet being prepared; can still be cancelled; return or warranty only after delivery",
    "preparing": "being prepared, not shipped yet; can still be cancelled; return or warranty only after delivery",
    "dispatched": "shipped (or ready for pickup); can no longer be cancelled; return or warranty only after delivery",
    "completed": "delivered or collected; return or warranty may apply",
    "cancelled": "cancelled; nothing will be delivered",
}

# result key -> record kind
COLLECTIONS = {"products": "product", "orders": "order", "articles": "article", "claims": "claim"}
LIMITS = {"product": 60, "order": 30, "article": 30, "claim": 30}


def localized(value: Any, language: str) -> Any:
    """Pick one language from the catalog's bilingual shapes."""
    if isinstance(value, list) and len(value) == 2 and all(isinstance(v, str) for v in value):
        return value[1] if language == "ar" else value[0]
    if isinstance(value, dict) and {"en", "ar"} <= set(value):
        return value["ar"] if language == "ar" else value["en"]
    return value


class Records:
    def __init__(self, data: dict | None = None):
        self.data: dict[str, dict[str, dict]] = {kind: {} for kind in LIMITS}
        for kind, rows in (data or {}).items():
            if kind in self.data and isinstance(rows, dict):
                self.data[kind].update({k: v for k, v in rows.items() if isinstance(v, dict)})

    # ----- intake -------------------------------------------------------
    def put(self, kind: str, record: dict) -> None:
        rid = record.get("id")
        if not isinstance(rid, str) or not rid:
            return
        rows = self.data[kind]
        rows.pop(rid, None)  # re-insert so the newest records survive trimming
        rows[rid] = record
        while len(rows) > LIMITS[kind]:
            rows.pop(next(iter(rows)))

    def absorb(self, result: Any) -> None:
        """Remember every recognisable record in an MCP tool result."""
        if not isinstance(result, dict) or "error" in result:
            return
        for key, kind in COLLECTIONS.items():
            for record in result.get(key) or []:
                if isinstance(record, dict):
                    self.put(kind, record)
                    if kind == "order":
                        self._order_products(record)
        if isinstance(result.get("order"), dict) and result.get("status") is None:
            self.put("order", result["order"])
            self._order_products(result["order"])
        if result.get("status") in ("submitted", "withdrawn") and str(result.get("id", "")).startswith("CL-"):
            self.put("claim", result)

    def _order_products(self, order: dict) -> None:
        for line in order.get("lines") or []:
            if isinstance(line, dict) and isinstance(line.get("product"), dict):
                self.put("product", line["product"])

    def get(self, kind: str, rid: str) -> dict | None:
        return self.data[kind].get(rid)

    def known(self, kind: str) -> list[str]:
        return list(self.data[kind])[-20:]

    def dump(self) -> dict:
        return self.data

    def public_only(self) -> "Records":
        """Catalog and help records only, for carrying a guest chat into an account."""
        return Records({"product": self.data["product"], "article": self.data["article"]})


# ----- compact views for the model ------------------------------------------
def product_view(p: dict, language: str) -> dict:
    view = {
        "id": p.get("id"),
        "name": p.get("name"),
        "brand": p.get("brand"),
        "category": p.get("category"),
        "price_from": p.get("price"),
        "available": p.get("available"),
        "description": localized(p.get("description"), language),
        # Explicit indexes: checkout tools take the zero-based colour and option index.
        "colors": [{"index": i, "name": localized(c, language)} for i, c in enumerate(p.get("colors") or [])],
        "options": [
            {"index": i, "label": o.get("label"), "price": (p.get("price") or 0) + (o.get("delta") or 0)}
            for i, o in enumerate(p.get("options") or [])
        ],
        "specs": {localized(s, language): s.get("value") for s in p.get("specs") or [] if isinstance(s, dict)},
        "highlights": [localized(f.get("title"), language) for f in p.get("features") or [] if isinstance(f, dict)],
    }
    return {k: v for k, v in view.items() if v not in (None, [], {})}


def order_view(o: dict, language: str) -> dict:
    lines = []
    for line in o.get("lines") or []:
        product = line.get("product") or {}
        colors, options = product.get("colors") or [], product.get("options") or []
        color, option = line.get("color"), line.get("option")
        lines.append(
            {
                "item_id": line.get("item_id"),
                "product_id": line.get("id"),
                "name": product.get("name"),
                "color": localized(colors[color], language) if isinstance(color, int) and color < len(colors) else color,
                "option": options[option].get("label") if isinstance(option, int) and option < len(options) else option,
                "qty": line.get("qty"),
                "unit_price": line.get("unitPrice"),
            }
        )
    keep = ("id", "status", "fulfillment_status", "delivery", "created", "delivered_at",
            "estimated_delivery_at", "cancelled_at")
    view = {k: o.get(k) for k in keep if o.get(k) is not None}
    status = o.get("status")
    if status in STATUS_NOTES:
        # Spell out what each status allows, so the model never infers it from the word alone.
        view["status_note"] = STATUS_NOTES[status]
        view["can_cancel"] = status in CANCELLABLE
        view["return_or_warranty_possible"] = status == "completed"  # the server still checks the time window
    if isinstance(o.get("payment"), dict):
        view["payment"] = {k: v for k, v in o["payment"].items() if k in ("method", "status")}
    view["lines"] = lines
    return view


def article_view(a: dict, language: str) -> dict:
    return {"id": a.get("id"), "title": localized(a.get("title"), language), "body": localized(a.get("body"), language)}


def _generic(value: Any, language: str, depth: int = 0) -> Any:
    if depth > 8:
        return None
    value = localized(value, language)
    if isinstance(value, dict):
        return {
            k: _generic(v, language, depth + 1)
            for k, v in value.items()
            if k not in ("media", "source", "features", "hex") and v is not None
        }
    if isinstance(value, list):
        return [_generic(v, language, depth + 1) for v in value]
    return value


def model_view(result: Any, language: str) -> Any:
    """Single-language, trimmed projection of a tool result for the model."""
    if not isinstance(result, dict):
        return result
    if "error" in result:
        return {k: result[k] for k in ("error", "failure") if k in result}
    out = {}
    for key, value in result.items():
        if key == "products" and isinstance(value, list):
            out[key] = [product_view(p, language) for p in value if isinstance(p, dict)]
        elif key == "orders" and isinstance(value, list):
            out[key] = [order_view(o, language) for o in value if isinstance(o, dict)]
        elif key == "order" and isinstance(value, dict):
            out[key] = order_view(value, language)
        elif key == "articles" and isinstance(value, list):
            out[key] = [article_view(a, language) for a in value if isinstance(a, dict)]
        else:
            out[key] = _generic(value, language)
    return out


def bounded_json(value: Any, max_chars: int) -> str:
    """Serialise for the model, dropping whole list items rather than cutting JSON mid-way."""
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if len(text) <= max_chars or not isinstance(value, dict):
        return text if len(text) <= max_chars else text[:max_chars]
    for key in ("products", "orders", "articles", "claims", "checkout_drafts"):
        items = value.get(key)
        if isinstance(items, list):
            kept: list = []
            for item in items:
                trial = {**value, key: kept + [item], "truncated": f"{len(kept) + 1} of {len(items)} shown"}
                if len(json.dumps(trial, ensure_ascii=False, separators=(",", ":"))) > max_chars:
                    break
                kept.append(item)
            trimmed = {**value, key: kept, "truncated": f"{len(kept)} of {len(items)} shown; narrow the request"}
            return json.dumps(trimmed, ensure_ascii=False, separators=(",", ":"))
    return text[:max_chars]
