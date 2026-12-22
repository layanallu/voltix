"""Presentation tools the model calls to put components on screen.

These are local tools, not MCP tools: they hold no business logic and fetch no
data. Their arguments are business IDs that must already be in the
conversation's record cache (that is, the model must have retrieved them
through MCP). The component data itself always comes from those cached MCP
records, so the model cannot invent a price, a stock status or an order state.

A tool that cannot render returns a specific error to the model, which can
correct itself within the same turn. Nothing is dropped silently.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from ..contracts import Interaction
from .records import Records

SENSITIVE = re.compile(
    r"https?://|[<>]|\b(?:password|otp|credit card|card number|cvv|pin code|access code|"
    r"verification code|phone number|mobile number|email address)\b|رمز التحقق|رمز الدخول|"
    r"رقم البطاقة|رقم الجوال|رقم الهاتف|كلمة المرور|البريد الإلكتروني",
    re.I,
)

ID_LIST = {"type": "array", "items": {"type": "string"}, "minItems": 1}


def _spec(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required,
                           "additionalProperties": False},
        },
    }


SHOW_PRODUCTS = _spec(
    "show_products",
    "Display catalog products to the customer as visual components built from catalog records. "
    "Use it whenever your reply recommends, lists or discusses specific products. "
    "style=cards for one or more products (up to 6); style=compare for a side-by-side comparison "
    "table of 2 to 4 products; style=configure for one available product the customer wants to "
    "buy, which shows its colours, options, quantity and fulfilment picker. Use product IDs you "
    "have already received from a catalog tool in this conversation. Do not repeat in your text the "
    "specs or prices the component already shows; add your advice instead.",
    {
        "product_ids": {**ID_LIST, "maxItems": 6, "description": "Catalog product IDs, in display order."},
        "style": {"type": "string", "enum": ["cards", "compare", "configure"]},
    },
    ["product_ids", "style"],
)

SHOW_ORDERS = _spec(
    "show_orders",
    "Display the verified customer's orders as order cards, built from order records you have already "
    "retrieved in this conversation. timeline=true adds the delivery progress, useful for tracking.",
    {
        "order_ids": {**ID_LIST, "maxItems": 6},
        "timeline": {"type": "boolean"},
    },
    ["order_ids"],
)

SHOW_CLAIMS = _spec(
    "show_claims",
    "Display the verified customer's return or warranty requests as status cards, from claim records "
    "you have already retrieved in this conversation.",
    {"claim_ids": {**ID_LIST, "maxItems": 6}},
    ["claim_ids"],
)

SHOW_ARTICLE = _spec(
    "show_article",
    "Attach a help-centre article as an expandable source under your reply, when the customer would "
    "benefit from reading the full policy or guide. Summarise what matters in your own words; do not "
    "paste the article into your text.",
    {"article_ids": {**ID_LIST, "maxItems": 3}},
    ["article_ids"],
)

ASK_CUSTOMER = _spec(
    "ask_customer",
    "Show an interactive question card with tappable answers. Use it when the customer must choose "
    "between a few clear options (for example symptoms, budget range, use case, which purchased item) "
    "or when a slider fits better than typing. The customer can still type freely. Put the same "
    "question as the last sentence of your text. Choices only fill in the customer's reply; they never "
    "authorise any action. Skip it when there is only one sensible option or an open answer is better.",
    {
        "question": {"type": "string", "maxLength": 100},
        "fields": {
            "type": "array",
            "minItems": 1,
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string", "maxLength": 100},
                    "kind": {"type": "string", "enum": ["single", "multiple", "range", "text"]},
                    "options": {
                        "type": "array",
                        "maxItems": 8,
                        "items": {"type": "string", "maxLength": 100},
                        "description": "2 to 8 short answer labels, for single or multiple.",
                    },
                    "minimum": {"type": "integer"},
                    "maximum": {"type": "integer"},
                    "step": {"type": "integer"},
                    "unit": {"type": "string", "maxLength": 14},
                },
                "required": ["label", "kind"],
            },
        },
    },
    ["question", "fields"],
)

REQUEST_SIGN_IN = _spec(
    "request_sign_in",
    "Show the secure sign-in form, for a guest who needs private account data (orders, returns, "
    "warranty, checkout). Never ask for a mobile number or code in chat; this form handles it. Set "
    "new_customer=true to show the registration form instead. After sign-in the customer's request "
    "continues automatically.",
    {"new_customer": {"type": "boolean"}},
    [],
)

UI_NAMES = {"show_products", "show_orders", "show_claims", "show_article", "ask_customer", "request_sign_in"}


def ui_tools(verified: bool) -> list[dict]:
    tools = [SHOW_PRODUCTS, SHOW_ARTICLE, ASK_CUSTOMER]
    return tools + ([SHOW_ORDERS, SHOW_CLAIMS] if verified else [REQUEST_SIGN_IN])


class UIError(ValueError):
    """A correctable problem, reported back to the model as the tool result."""


class Canvas:
    """Components requested by the model during one turn."""

    def __init__(self, records: Records, verified: bool):
        self.records = records
        self.verified = verified
        self.blocks: list[dict] = []
        self.interaction: dict | None = None
        self.sign_in: str | None = None  # "verify" | "register"
        self.shown: list[str] = []  # short notes kept in conversation memory

    # ----- dispatcher ----------------------------------------------------
    def run(self, name: str, args: dict) -> dict:
        try:
            if not isinstance(args, dict):
                raise UIError("Arguments must be a JSON object.")
            handler = getattr(self, "_" + name)
            note = handler(args)
            self.shown.append(note)
            return {"rendered": True, "shown": note}
        except UIError as exc:
            return {"rendered": False, "error": str(exc)}

    def _resolve(self, kind: str, ref: str) -> str:
        """Accept an exact ID, or a record name that matches exactly one cached record."""
        ref = ref.strip()
        if self.records.get(kind, ref):
            return ref
        wanted = ref.casefold()
        rows = self.records.data[kind]
        matches = [rid for rid, r in rows.items() if rid.casefold() == wanted
                   or str(r.get("name") or "").casefold() == wanted]
        return matches[0] if len(matches) == 1 else ref

    def _lookup(self, kind: str, ids: Any, minimum: int, maximum: int) -> list[dict]:
        if isinstance(ids, str):
            ids = [ids]
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise UIError(f"{kind}_ids must be a list of ID strings.")
        ids = list(dict.fromkeys(self._resolve(kind, i) for i in ids))
        if not minimum <= len(ids) <= maximum:
            raise UIError(f"Give between {minimum} and {maximum} {kind} IDs (got {len(ids)}).")
        missing = [i for i in ids if not self.records.get(kind, i)]
        if missing:
            known = ", ".join(self.records.known(kind)) or "none yet"
            raise UIError(
                f"Unknown {kind} IDs: {', '.join(missing)}. Retrieve them with the right tool first. "
                f"{kind.capitalize()} IDs known in this conversation: {known}."
            )
        return [self.records.get(kind, i) for i in ids]

    def _add(self, block: dict) -> None:
        # One component per kind of view: a later call replaces an earlier one.
        self.blocks = [b for b in self.blocks if b["type"] != block["type"]] + [block]

    # ----- tools -----------------------------------------------------------
    def _show_products(self, args: dict) -> str:
        style = str(args.get("style") or "cards").strip().lower()
        style = {"comparison": "compare", "table": "compare", "card": "cards", "grid": "cards", "list": "cards",
                 "configuration": "configure", "buy": "configure", "configurator": "configure"}.get(style, style)
        if style == "compare":
            products = self._lookup("product", args.get("product_ids"), 2, 4)
            self._add({"type": "comparison", "data": {"products": products}})
        elif style == "configure":
            products = self._lookup("product", args.get("product_ids"), 1, 1)
            if not products[0].get("available"):
                raise UIError(f"{products[0].get('name')} is out of stock and cannot be configured for purchase.")
            self._add({"type": "configuration", "data": {"products": products}})
        elif style == "cards":
            products = self._lookup("product", args.get("product_ids"), 1, 6)
            self._add({"type": "card", "data": {"products": products}})
        else:
            raise UIError("style must be cards, compare or configure.")
        return f"{style} of " + ", ".join(p["id"] for p in products)

    def _show_orders(self, args: dict) -> str:
        orders = self._lookup("order", args.get("order_ids"), 1, 6)
        view = "timeline" if args.get("timeline") else "card"
        self._add({"type": view, "data": {"orders": orders}})
        return f"order {view} for " + ", ".join(o["id"] for o in orders)

    def _show_claims(self, args: dict) -> str:
        claims = self._lookup("claim", args.get("claim_ids"), 1, 6)
        self._add({"type": "table", "data": {"claims": claims}})
        return "claim status cards for " + ", ".join(c["id"] for c in claims)

    def _show_article(self, args: dict) -> str:
        articles = self._lookup("article", args.get("article_ids"), 1, 3)
        self._add({"type": "text", "data": {"articles": [{"id": a["id"], "title": a["title"], "body": a["body"]}
                                                          for a in articles]}})
        return "help article " + ", ".join(a["id"] for a in articles)

    def _ask_customer(self, args: dict) -> str:
        question = str(args.get("question") or "").strip()
        fields_in = args.get("fields")
        if not question or not isinstance(fields_in, list) or not fields_in:
            raise UIError("Give a question and at least one field.")
        fields = []
        for raw in fields_in[:3]:
            if not isinstance(raw, dict):
                raise UIError("Each field must be an object.")
            kind = raw.get("kind") or ("single" if raw.get("options") else "text")
            kind = {"choice": "single", "radio": "single", "select": "single", "checkbox": "multiple",
                    "slider": "range", "number": "range", "input": "text", "free_text": "text"}.get(kind, kind)
            field = {"label": str(raw.get("label") or question).strip(), "kind": kind}
            if field["kind"] in ("single", "multiple"):
                labels = [str(o if not isinstance(o, dict) else o.get("label", "")).strip()
                          for o in raw.get("options") or []]
                labels = [x for x in dict.fromkeys(labels) if x]
                if len(labels) < 2:
                    raise UIError(
                        "A choice field needs at least 2 distinct options. With a single option, just "
                        "ask or proceed in text."
                    )
                if len(labels) > 8:
                    raise UIError("At most 8 options fit on the card; group or shorten them.")
                field["options"] = [{"label": x, "value": x} for x in labels]
            elif field["kind"] == "range":
                field.update({k: raw.get(k) for k in ("minimum", "maximum", "step") if raw.get(k) is not None})
                if raw.get("unit"):
                    field["unit"] = str(raw["unit"])[:14]
                field.setdefault("step", 1)
            elif field["kind"] != "text":
                raise UIError("kind must be single, multiple, range or text.")
            fields.append(field)
        payload = {"title": question[:100], "fields": fields}
        texts = [payload["title"]] + [f["label"] for f in fields] + [
            o["label"] for f in fields for o in f.get("options", [])
        ]
        if any(SENSITIVE.search(t) for t in texts):
            raise UIError("Do not ask for contact details, links, codes or payment data on a card.")
        try:
            self.interaction = Interaction.model_validate(payload).model_dump(exclude_none=True)
        except ValidationError as exc:
            problems = "; ".join(e["msg"] for e in exc.errors()[:3])
            raise UIError(f"Invalid question card: {problems}.") from None
        return f"question card: {question[:80]}"

    def _request_sign_in(self, args: dict) -> str:
        if self.verified:
            raise UIError("The customer is already signed in.")
        self.sign_in = "register" if args.get("new_customer") else "verify"
        return "sign-in form" if self.sign_in == "verify" else "registration form"
