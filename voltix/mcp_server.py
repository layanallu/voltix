"""Voltix MCP server (official SDK; stdio or streamable HTTP).

Three tool surfaces, chosen at launch:
- External clients (Claude, ChatGPT, any MCP host): public search tools plus the
  customer tools. A customer is identified by the mobile number on the account and
  verified with that account's access code; the verification is bound to the MCP
  session, never to a model argument that could be replayed.
- The Voltix web agent: launched with the signed-in session as trusted context
  (VOLTIX_SESSION, VOLTIX_AGENT_MODE=1). It never sees access codes.
- The web UI's confirmation edge (VOLTIX_CONFIRM_ONLY=1): submit tools only.
"""

import json, os, re, secrets, sys, warnings, weakref
# A known, harmless warning inside the MCP SDK's settings model; keep the console clean.
warnings.filterwarnings("ignore", message=r"Field .lifespan. has an incomplete definition")
from datetime import timedelta
from typing import Literal, Annotated
from pydantic import Field
from mcp.server.fastmcp import FastMCP, Context
from mcp.server.transport_security import TransportSecuritySettings
from .store import Store, DomainError, now, ROOT
from .contracts import ClaimInput, ClaimDetails, Line, PaymentMethod
from mcp.types import ToolAnnotations
from .lifecycle import prepare_withdrawal, confirm_withdrawal, discard
from .commerce import Commerce
from .retrieval import knowledge, products
from .identity import normalize_mobile
from .outcomes import failure_receipt
from .tool_metadata import action_meta
from .mcp_contracts import (
    Verification,
    KnowledgeQuery,
    CatalogQuery,
    OrderId,
    ItemId,
    ClaimId,
    ProposalId,
    Mobile,
    AccountMobile,
    AccessCode,
    Budget,
    ClaimKind,
    ReasonCode,
    Delivery,
    KnowledgeResult,
    ProductsResult,
    OrdersResponse,
    VerifiedOrdersResponse,
    OrderResponse,
    CartResponse,
    ClaimsResponse,
    CheckoutDraftsResponse,
    PrepareClaimResponse,
    ClaimResponse,
    WithdrawalResponse,
    CommerceDraftResponse,
    CommerceResponse,
    CustomerOrdersResponse,
    CustomerOrderResponse,
    CustomerCancelResponse,
    DiscardResponse,
)

host = os.getenv("VOLTIX_MCP_HOST", "127.0.0.1")
# The SDK blocks unknown Host headers on a loopback bind (DNS-rebinding defence).
# A tunnel that forwards a public hostname must be listed explicitly.
extra_hosts = [h.strip() for h in os.getenv("VOLTIX_MCP_ALLOWED_HOSTS", "").split(",") if h.strip()]
security = None
if extra_hosts:
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*", *extra_hosts],
        allowed_origins=["http://127.0.0.1:*", "http://localhost:*", *(f"https://{h}" for h in extra_hosts)],
    )
store = Store()
port = int(os.getenv("VOLTIX_MCP_PORT", "8765"))
# Customers are identified only when a question needs their account: the mobile number in
# the chat, then the access code on a one-time Voltix verification page (see mcp_verify.py).
public_url = (os.getenv("VOLTIX_MCP_PUBLIC_URL") or (f"https://{extra_hosts[0]}" if extra_hosts else f"http://localhost:{port}")).rstrip("/")
server = FastMCP(
    "Voltix",
    instructions="Voltix electronics store customer support: policies and device help, the product catalog, a verified customer's orders, and return or warranty claims.",
    host=host,
    port=port,
    log_level="WARNING",
    transport_security=security,
)

# MCP Apps (io.modelcontextprotocol/ui): hosts that support it (Claude, ChatGPT) show
# orders, claims and products as cards. Hosts that don't still get the structured result.
UI_URI = "ui://voltix/customer-view.html"
UI_MIME = "text/html;profile=mcp-app"
UI_TOOL = {"ui": {"resourceUri": UI_URI}, "openai/outputTemplate": UI_URI}
# ChatGPT: no app sign-in is needed; account tools verify the customer themselves.
ACCOUNT_TOOL = {**UI_TOOL, "securitySchemes": [{"type": "noauth"}]}
PUBLIC_TOOL = {**UI_TOOL, "securitySchemes": [{"type": "noauth"}]}
commerce = Commerce(store)
http_mode = "--http" in sys.argv
token = None if http_mode else os.getenv("VOLTIX_SESSION")
agent_mode = not http_mode and os.getenv("VOLTIX_AGENT_MODE") == "1"
private_scope = not http_mode and bool(store.account(token))
confirm_scope = private_scope and not agent_mode and os.getenv("VOLTIX_CONFIRM_ONLY") == "1"
# Any host without a trusted launch session identifies the customer itself, in-session.
customer_scope = http_mode or not (token or agent_mode or os.getenv("VOLTIX_CONFIRM_ONLY") == "1")
if customer_scope and os.getenv("VOLTIX_SEED_DEMO") == "1":
    from .demo_seed import seed

    seed(store)  # idempotent; lets a host-launched server work on a fresh database

# Where outside hosts get product photos and store links. Through the tunnel, this server
# serves the catalog photos itself over HTTPS; otherwise they come from the local website.
STORE_URL = os.getenv("VOLTIX_STORE_URL", "http://127.0.0.1:8000").rstrip("/")
PHOTOS = ROOT / "frontend" / "assets" / "photos"
MEDIA_BASE = f"https://{extra_hosts[0]}/media" if (http_mode and extra_hosts) else f"{STORE_URL}/static/assets/photos"
MEDIA_ORIGIN = re.match(r"^https?://[^/]+", MEDIA_BASE).group(0)


def with_media(product: dict) -> dict:
    """A product with its photo and store page, for the MCP Apps card (outside hosts only)."""
    photo = PHOTOS / product["id"] / "0-catalog.webp"
    media = {"page": f"{STORE_URL}/#/product/{product['id']}"}
    if photo.is_file():
        media["image"] = f"{MEDIA_BASE}/{product['id']}/0-catalog.webp"
    return {**product, "media": media}


if http_mode:
    from starlette.responses import FileResponse, Response

    @server.custom_route("/health", methods=["GET"])
    async def health(request):
        return Response("ok", media_type="text/plain")

    @server.custom_route("/media/{product}/{name}", methods=["GET"])
    async def product_photo(request):
        product, name = request.path_params["product"], request.path_params["name"]
        if not re.fullmatch(r"[a-z0-9-]{1,64}", product) or not re.fullmatch(r"[0-9]{1,2}-catalog\.webp", name):
            return Response(status_code=404)
        photo = PHOTOS / product / name
        if not photo.is_file():
            return Response(status_code=404)
        return FileResponse(photo, media_type="image/webp", headers={"Cache-Control": "public, max-age=3600"})


if customer_scope:
    from pathlib import Path

    @server.resource(
        UI_URI,
        name="Voltix customer view",
        description="Cards for a customer's orders, return and warranty requests, and products.",
        mime_type=UI_MIME,
        meta={
            "ui": {"prefersBorder": False, "csp": {"connectDomains": [], "resourceDomains": [MEDIA_ORIGIN]}},
            "openai/widgetCSP": {"connect_domains": [], "resource_domains": [MEDIA_ORIGIN]},
        },
    )
    def customer_view() -> str:
        return (Path(__file__).with_name("mcp_app.html")).read_text(encoding="utf-8")

    _capabilities = server._mcp_server.get_capabilities

    def _with_ui_extension(*args, **kwargs):
        caps = _capabilities(*args, **kwargs)
        return caps.model_copy(update={"extensions": {"io.modelcontextprotocol/ui": {"mimeTypes": [UI_MIME]}}})

    server._mcp_server.get_capabilities = _with_ui_extension
CategoryId = Literal[tuple(c.id for c in store.catalog().categories)]
CategoryFilter = Annotated[
    CategoryId, Field(description="Exact category ID discovered from the current catalog.")
]
SelectionLines = Annotated[
    list[Line],
    Field(
        min_length=1,
        max_length=30,
        description="Selected catalog product IDs, finish/option indexes and quantities.",
    ),
]
DeltaLines = Annotated[
    list[Line], Field(max_length=30, description="Only the requested line changes; quantities are deltas.")
]
READ = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
DRAFT = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
REVISION = ToolAnnotations(
    readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False
)
CONFIRM = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)
if not confirm_scope:

    @server.tool(structured_output=True, annotations=READ, meta={"voltix.public_articles": True, **({"securitySchemes": [{"type": "noauth"}]} if customer_scope else {})})
    def search_knowledge(query: KnowledgeQuery) -> KnowledgeResult:
        """Search current bilingual Voltix policy and device support: returns, warranty, shipping, troubleshooting, compatibility and claim next steps. Use the latest device and symptom together in Arabic or English. Exclude superseded devices. Results are ranked candidates. Check relevance before citing. Product specifications belong in catalog search. Avoid speculative topics or rephrasing an answered question."""
        if not query.strip():
            raise ValueError("Provide a support topic")
        return {"articles": knowledge(query, store.business_catalog())}

    @server.tool(structured_output=True, annotations=READ, meta=PUBLIC_TOOL if customer_scope else None)
    def search_products(
        query: CatalogQuery = "",
        category: CategoryFilter | None = None,
        max_price: Budget | None = None,
        available_only: Annotated[
            bool, Field(strict=True, description="Return only currently available products.")
        ] = False,
    ) -> ProductsResult:
        """Find current catalog products by model, brand or specifications; not purchase history. Filter by exact category ID, maximum base price (SAR) and available_only. Search by what the customer names (for example headphones or iPhone); browse a whole category (category with an empty query) only when they ask to see all of it. The app shows the results to the customer as cards, so keep your reply short and do not repeat every product's details. Retain relevant previous shopping constraints. Results contain recorded specs and selectable finishes/options; absent attributes are unknown."""
        if not query.strip() and category is None:
            raise ValueError("Provide query or category")
        catalog = store.business_catalog()
        if category is not None and category not in {c["id"] for c in catalog["categories"]}:
            raise ValueError("Unknown catalog category")
        candidates = [
            p
            for p in catalog["products"]
            if (category is None or p["category"] == category)
            and (max_price is None or p["price"] <= max_price)
            and (not available_only or p["available"])
        ]
        catalog = {**catalog, "products": candidates}
        found = products(query, catalog) if query.strip() else candidates[:20]
        return {"products": [with_media(p) for p in found] if customer_scope else found}


SESSION_URI = "voltix://session/customer"

if agent_mode:
    # Read by the agent application (not offered to the model) to know who is signed in.
    # The mobile number never leaves the server in full.
    @server.resource(
        SESSION_URI,
        name="Signed-in customer",
        description="Whether this agent session has a verified customer, their name and the last digits of their mobile.",
        mime_type="application/json",
    )
    def session_customer() -> str:
        a = store.account(token)
        if not a:
            return json.dumps({"verified": False})
        mobile = str(a.get("mobile") or "")
        return json.dumps({"verified": True, "name": a.get("name") or "", "mobile_last3": mobile[-3:]}, ensure_ascii=False)


# The agent's authenticated session is trusted launch context, not LLM input.
# External/local clients retain the original phone lookup contract and authorization.
if private_scope and not confirm_scope:
    if agent_mode:

        @server.tool(structured_output=True, annotations=READ)
        def find_customer_orders() -> OrdersResponse:
            """List this verified customer’s purchases, including order/item IDs, status, delivery and line details. Use for order history, active orders, or locating an item for support. Session supplies customer identity; no mobile argument."""
            try:
                return {"orders": store.list_orders(token)}
            except DomainError as exc:
                return failure_receipt(exc)
    else:

        @server.tool(structured_output=True, annotations=READ)
        def find_customer_orders(mobile: Mobile | None = None) -> OrdersResponse:
            """Find the verified demo customer’s orders, including status, delivery and item IDs. Optional mobile must match the authenticated account; it is not an authentication credential."""
            try:
                a = store.require(token)
                if mobile is not None and normalize_mobile(mobile) != a["mobile"]:
                    raise DomainError("Account not available")
                return {"orders": store.list_orders(token)}
            except (DomainError, ValueError):
                return failure_receipt(DomainError("Account not available"))

    @server.tool(structured_output=True, annotations=READ)
    def get_order(order_id: OrderId) -> OrderResponse:
        """Retrieve one owned order by its exact order ID, with current status, fulfillment method, payment and line items. Received/preparing does not mean ready for pickup; dispatched means ready only for pickup orders. No real notifications or tracking links are sent."""
        try:
            return {"order": store.order(token, order_id)}
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(
        structured_output=True,
        annotations=DRAFT,
        meta=action_meta(("confirmation_required", "pending", "form", "proposal_id")),
    )
    def prepare_claim(
        order_id: OrderId,
        item_id: ItemId,
        kind: ClaimKind,
        reason_code: ReasonCode,
        details: ClaimDetails | None = None,
    ) -> PrepareClaimResponse:
        """Check eligibility and draft an explicitly requested return or warranty claim for an exact order item. Use order and item IDs obtained from customer orders. Return requires unopened; warranty requires a device fault. Warranty details describe customer-reported symptoms, not invented diagnoses. Returns a draft (status confirmation_required) that the customer reviews and submits in a trusted form; nothing is submitted by this tool. If the item already has a submitted claim, returns failure code existing_claim with its claim_id instead of a draft."""
        try:
            return store.prepare(
                token,
                ClaimInput(
                    order_id=order_id, item_id=item_id, kind=kind, reason_code=reason_code, details=details
                ),
            )
        except DomainError as exc:
            # Only the safe, domain-owned message; never an exception traceback.
            return failure_receipt(exc)

    @server.tool(
        structured_output=True,
        annotations=DRAFT,
        meta=action_meta(("withdrawal_confirmation_required", "pending", "withdrawal_form", "proposal_id")),
    )
    def prepare_claim_withdrawal(claim_id: ClaimId) -> WithdrawalResponse:
        """Prepare withdrawal of an owned submitted support request. Acknowledgement or a status question is not a withdrawal request. Requires explicit customer confirmation before changing status."""
        try:
            return prepare_withdrawal(store, token, claim_id)
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(structured_output=True, annotations=READ)
    def list_claims() -> ClaimsResponse:
        """List the verified customer’s submitted or withdrawn support claims with IDs and current statuses. Use for claim status, history or locating a claim for withdrawal. General next steps are in the knowledge base; submission does not mean approval or refund."""
        try:
            return {"claims": store.list_claims(token)}
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(structured_output=True, annotations=READ)
    def get_checkout_drafts() -> CheckoutDraftsResponse:
        """Read the verified customer's active, UNPLACED checkout quotes, including complete selected lines, quote IDs, total and fulfillment. Use for questions about a draft or when a user adds/removes/changes items before confirming. These are not order-history records."""
        try:
            return {"checkout_drafts": commerce.active_checkouts(token)}
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(
        structured_output=True,
        annotations=REVISION,
        meta=action_meta(("commerce_confirmation_required", "pending", "commerce_form", "proposal_id")),
    )
    def revise_checkout(
        proposal_id: ProposalId,
        add_lines: DeltaLines | None = None,
        remove_lines: DeltaLines | None = None,
        delivery: Delivery | None = None,
    ) -> CommerceDraftResponse:
        """Revise a current unplaced quote after the customer asks to add/remove/change an item, quantity, variant or fulfillment. Read get_checkout_drafts first. Supply only the requested changes; every other existing line and the previous fulfillment are retained. For a variant change remove the old variant and add the new variant. Reprices all lines and invalidates the old confirmation. Nothing is purchased until explicit review and confirmation."""
        try:
            return commerce.revise_checkout(token, proposal_id, add_lines, remove_lines, delivery)
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(
        structured_output=True,
        annotations=DRAFT,
        meta=action_meta(("commerce_confirmation_required", "pending", "commerce_form", "proposal_id")),
    )
    def prepare_demo_checkout(lines: SelectionLines, delivery: Delivery) -> CommerceDraftResponse:
        """Draft a new simulated purchase when explicitly requested and no active quote exists. Supply catalog product IDs, zero-based finish/option indexes, quantities and customer-selected fulfillment. If choice is ambiguous or missing, ask the customer first; never guess a selection. Revise an existing quote instead of creating another. No purchase or payment occurs until trusted confirmation."""
        try:
            return commerce.prepare_checkout(token, lines, delivery)
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(
        structured_output=True,
        annotations=DRAFT,
        meta=action_meta(("commerce_confirmation_required", "pending", "commerce_form", "proposal_id")),
    )
    def prepare_demo_cancellation(order_id: OrderId) -> CommerceDraftResponse:
        """Prepare cancellation of a verified customer's received/preparing demo order. No order mutation or real refund. Explicit customer confirmation is required."""
        try:
            return commerce.prepare_cancel(token, order_id)
        except DomainError as exc:
            return failure_receipt(exc)


# Submission is not model-discoverable: trusted customer-confirmation edge obtains a separately scoped MCP session.
if confirm_scope:

    @server.tool(structured_output=True, annotations=CONFIRM)
    def confirm_claim(proposal_id: ProposalId, details: ClaimDetails | None = None) -> ClaimResponse:
        """Submit previously prepared claim after trusted explicit customer confirmation."""
        try:
            return store.confirm(token, proposal_id, details)
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(structured_output=True, annotations=CONFIRM)
    def confirm_commerce(
        proposal_id: ProposalId, payment_method: PaymentMethod | None = None
    ) -> CommerceResponse:
        """Trusted explicit user confirmation only; rechecks current price, availability, ownership and state."""
        try:
            return commerce.confirm(token, proposal_id, payment_method)
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(structured_output=True, annotations=CONFIRM)
    def confirm_withdrawal_action(proposal_id: ProposalId) -> ClaimResponse:
        """Trusted UI confirmation only."""
        try:
            return confirm_withdrawal(store, token, proposal_id)
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(structured_output=True, annotations=CONFIRM)
    def discard_draft(
        proposal_id: ProposalId, kind: Literal["claim", "commerce", "withdrawal"]
    ) -> DiscardResponse:
        """Trusted customer discards an unconfirmed owned draft."""
        try:
            return discard(store, token, proposal_id, kind)
        except DomainError as exc:
            return failure_receipt(exc)


# ---- External MCP hosts: identify, verify, then read orders and start claims ----
# Verification lives on the MCP session object (one per stdio process, one per
# streamable-HTTP session id) and expires. Some hosts (ChatGPT) open a new MCP session
# for each tool call, so verify_customer also returns an opaque verification value the
# model passes back. It maps, in this server's memory only, to the same 30-minute grant;
# it is not the store's session token and cannot sign anyone in to the website.
VERIFIED_FOR = timedelta(minutes=30)
_sessions = weakref.WeakKeyDictionary()
_grants: dict[str, dict] = {}
# Over HTTP (ChatGPT, Claude connectors) the access code is typed on a Voltix page from a
# one-time link, never in the chat; verify_customer (code in the chat) is for local stdio hosts.
links = None
if http_mode:
    from .mcp_verify import VerificationLinks

    links = VerificationLinks(store, public_url, _grants, VERIFIED_FOR, now)
    server.custom_route("/verify/{value}", methods=["GET", "POST"])(links.page)


_conversations: dict[str, dict] = {}


def _conversation_key(ctx):
    """ChatGPT opens a new MCP session for each tool call but sends its own conversation id in
    the request's _meta ("openai/session", with "openai/subject" for the user). The app sets
    these, not the model, so verification can follow the conversation."""
    meta = getattr(ctx.request_context, "meta", None)
    extra = (getattr(meta, "model_extra", None) or {}) if meta is not None else {}
    session = extra.get("openai/session")
    if not isinstance(session, str) or not session:
        return None
    subject = extra.get("openai/subject")
    return f"{subject if isinstance(subject, str) else ''}|{session}"


def _state(ctx):
    key = _conversation_key(ctx)
    if key is None:
        return _sessions.setdefault(ctx.session, {})
    cutoff = now() - timedelta(hours=2)
    for old in [k for k, s in _conversations.items() if s["seen"] < cutoff]:
        _conversations.pop(old, None)
    if key not in _conversations:
        # One line per new conversation, without the id, so a run shows whether the app sends one.
        print("Voltix MCP: app conversation id received; verification follows this conversation.", file=sys.stderr, flush=True)
    state = _conversations.setdefault(key, {"seen": now()})
    state["seen"] = now()
    return state


def _grant(state):
    for key in [k for k, g in _grants.items() if g["until"] <= now()]:
        _grants.pop(key, None)
    value = "vx_" + secrets.token_urlsafe(18)
    _grants[value] = {k: state[k] for k in ("token", "mobile", "until")}
    return value


def _mobile_needed():
    return failure_receipt(DomainError(
        "The mobile number on the customer's Voltix account is needed to find their orders.",
        "verification_required",
    ))


def _verified(ctx, mobile=None, verification=None):
    """The verified customer's store token for this MCP session (or a verification value), or None."""
    state = _state(ctx)
    want = None
    if mobile is not None:
        try:
            want = normalize_mobile(mobile)
        except ValueError:
            return None
    if links is not None and verification in links.links:
        # A link the customer has not completed yet names the customer this call is for:
        # never fall back to someone else who was verified earlier in the conversation.
        want, verification = links.links[verification]["mobile"], None
    grant = _grants.get(verification or "")
    key = _conversation_key(ctx)
    if not grant and key and (not state.get("token") or (want and want != state.get("mobile"))):
        grant = next((g for g in _grants.values() if g.get("conversation") == key and g["until"] > now()
                      and (want is None or g["mobile"] == want)), None)
    if grant and grant["until"] > now():
        # A completed verification switches the conversation to that customer, so a second
        # customer can verify after the first (each grant exists only after their own code).
        state.update({k: grant[k] for k in ("token", "mobile", "until")})
    token, mobile_on_file, until = state.get("token"), state.get("mobile"), state.get("until")
    if not token or until is None or until <= now() or not store.account(token):
        state.pop("token", None)
        return None
    if want is not None and want != mobile_on_file:
        return None
    return token


def _verification_required(mobile=None, conversation=None):
    if links is None:
        return failure_receipt(DomainError(
            "The 6-digit access code on this Voltix account is required (verify_customer).",
            "verification_required",
        ))
    if mobile is None:
        return failure_receipt(DomainError(
            "This customer is not verified in this conversation yet.",
            "verification_required",
        ))
    # Plain data only. What to do with it is in the tool descriptions: hosts such as ChatGPT
    # treat instructions inside tool results as suspicious and may block the next action.
    value, url = links.new(normalize_mobile(mobile), conversation)
    denial = failure_receipt(DomainError(f"Verification required. Verification link: {url}", "verification_required"))
    denial["failure"].update(verify_url=url, verification=value)
    return denial


def _order_view(o):
    """An order as outside AI apps see it: no full catalog record per line."""
    lines = []
    for l in o["lines"]:
        p = l.get("product") or {}
        color = (p.get("colors") or [])[l["color"]] if l["color"] < len(p.get("colors") or []) else {}
        option = (p.get("options") or [])[l["option"]] if l["option"] < len(p.get("options") or []) else {}
        lines.append({
            "item_id": l["item_id"], "product_id": l["id"], "name": p.get("name") or l["id"],
            "finish": color.get("en"), "hex": color.get("hex"), "option": option.get("label"),
            "qty": l["qty"], "unit_price": l["unitPrice"],
        })
    pay = o.get("payment")
    return {
        "id": o["id"], "created": o["created"], "status": o["status"],
        "can_cancel": o["status"] in ("received", "preparing"), "delivery": o["delivery"],
        "total": sum(l["unit_price"] * l["qty"] for l in lines),
        "estimated_delivery_at": None if o["status"] in ("cancelled", "completed") else o.get("estimated_delivery_at"),
        "delivered_at": o.get("delivered_at"), "cancelled_at": o.get("cancelled_at"),
        "payment": {k: pay[k] for k in ("method", "status", "amount")} if pay else None,
        "lines": lines,
    }


def _orders(token):
    return [_order_view(o) for o in store.list_orders(token)]


FIND_ORDERS = (
    "Find a customer's Voltix orders from the mobile number on their account: order IDs, status (received, preparing, "
    "dispatched, completed), delivery or store pickup, dates, payment and every item with its item_id. Prices are in "
    "Saudi riyals (SAR). Use it only when the customer asks about their own orders, a delivery, a cancellation, or a "
    "return or warranty claim; product and policy questions never need it. Then ask for their mobile number only, and "
    "call this with it. The app shows the orders to the customer as cards, so keep your reply short: answer the question about the order they mean and do not list every order again. "
    + ("If it returns failure code verification_required, give the customer failure.verify_url: they enter their "
       "access code on that Voltix page, so never ask for the code in the chat. When they come back, call this again "
       "with the same mobile and verification set to failure.verification, and pass that verification value to the "
       "other account tools."
       if http_mode else
       "Do not ask for the access code yet. If it returns failure code verification_required, ask for the access code "
       "and call verify_customer. After that, pass the verification value it returned.")
)


if customer_scope:

    @server.tool(structured_output=True, annotations=READ, meta=ACCOUNT_TOOL, description=FIND_ORDERS)
    def find_customer_orders(ctx: Context, mobile: AccountMobile | None = None, verification: Verification | None = None) -> CustomerOrdersResponse:
        if mobile is None:
            verified = _verified(ctx, verification=verification)
            return {"orders": _orders(verified)} if verified else _mobile_needed()
        try:
            normalize_mobile(mobile)
        except ValueError:
            raise ValueError("Use the Saudi mobile number on the account, e.g. 0500000001") from None
        verified = _verified(ctx, mobile, verification)
        if not verified:
            # Same answer whether or not the number has an account: no enumeration.
            return _verification_required(mobile, _conversation_key(ctx))
        return {"orders": _orders(verified)}

    @(server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False), meta=ACCOUNT_TOOL)
      if not http_mode else (lambda f: f))
    def verify_customer(mobile: AccountMobile, code: AccessCode, ctx: Context) -> VerifiedOrdersResponse:
        """Call this only after find_customer_orders returned verification_required for this mobile number; never ask for the access code before that. Verifies the customer with the mobile number on their Voltix account and the 6-digit access code they give you, then returns their orders (prices in Saudi riyals, SAR). Attempts are rate limited."""
        state = _state(ctx)
        try:
            state["guest"] = store.guest(state.get("guest"))
            challenge = store.start_recovery(state["guest"], mobile)
            new_token, account = store.verify_recovery(state["guest"], challenge, code)
        except DomainError:
            return failure_receipt(DomainError(
                "The mobile number and access code do not match a Voltix account, or too many attempts were made.",
                "verification_failed",
            ))
        store.logout(state.get("token"))
        state.update(token=new_token, mobile=account["mobile"], until=now() + VERIFIED_FOR)
        return {
            "verified": True,
            "verification": _grant(state),
            "customer_name": store.account(new_token)["name"],
            "orders": _orders(new_token),
        }

    @server.tool(structured_output=True, annotations=READ, meta=ACCOUNT_TOOL)
    def get_order(order_id: OrderId, ctx: Context, verification: Verification | None = None) -> CustomerOrderResponse:
        """Get one of the verified customer's orders by its exact order ID: status, delivery or pickup, dates, payment and items. Received or preparing orders are not yet shipped; dispatched means on the way (or ready, for store pickup)."""
        verified = _verified(ctx, verification=verification)
        if not verified:
            return _verification_required()
        try:
            return {"order": _order_view(store.order(verified, order_id))}
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False), meta=ACCOUNT_TOOL)
    def start_claim(
        order_id: OrderId,
        item_id: ItemId,
        kind: ClaimKind,
        reason_code: ReasonCode,
        ctx: Context,
        details: ClaimDetails | None = None,
        verification: Verification | None = None,
    ) -> ClaimResponse:
        """Submit a return or warranty claim for one item of the verified customer's order, after the customer has asked for it and agreed to the details. Return: unopened item, within the return window after delivery (reason unopened); ask the customer why they are returning it and pass their answer in details (issue: short reason, description: their words). Warranty: a device fault (reason device_fault), with details of the customer's own description of the problem. The store checks eligibility; a denial explains why (not delivered, window expired, existing claim). A submitted claim is a request for review, not an approval or refund."""
        verified = _verified(ctx, verification=verification)
        if not verified:
            return _verification_required()
        try:
            draft = store.prepare(
                verified,
                ClaimInput(order_id=order_id, item_id=item_id, kind=kind, reason_code=reason_code, details=details),
            )
            return store.confirm(verified, draft["proposal_id"])
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False), meta=ACCOUNT_TOOL)
    def withdraw_claim(claim_id: ClaimId, ctx: Context, verification: Verification | None = None) -> ClaimResponse:
        """Withdraw one of the verified customer's return or warranty claims that is still awaiting review (status submitted), after the customer has asked to withdraw it. It stays in their history as withdrawn, and they can submit a new eligible claim later. A status question or thanks is not a request to withdraw."""
        verified = _verified(ctx, verification=verification)
        if not verified:
            return _verification_required()
        try:
            draft = prepare_withdrawal(store, verified, claim_id)
            return confirm_withdrawal(store, verified, draft["proposal_id"])
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False), meta=ACCOUNT_TOOL)
    def cancel_order(order_id: OrderId, ctx: Context, verification: Verification | None = None) -> CustomerCancelResponse:
        """Cancel one of the verified customer's orders after they ask to, while it is still received or preparing (can_cancel is true). Dispatched, ready or delivered orders can't be cancelled; offer a return after delivery instead. Paid orders are marked refunded in the demo; no real money moves."""
        verified = _verified(ctx, verification=verification)
        if not verified:
            return _verification_required()
        try:
            draft = commerce.prepare_cancel(verified, order_id)
            done = commerce.confirm(verified, draft["proposal_id"])
            done = done.model_dump(mode="json") if hasattr(done, "model_dump") else done
            return {"kind": "cancel", "order": _order_view(done["order"])}
        except DomainError as exc:
            return failure_receipt(exc)

    @server.tool(structured_output=True, annotations=READ, meta=PUBLIC_TOOL)
    def prepare_cart(lines: SelectionLines) -> CartResponse:
        """Put together a shopping bag when the customer wants to buy: catalog product IDs from search_products, with the chosen color and option indexes and quantities. Returns the current prices in Saudi riyals (SAR) and a checkout link to the Voltix website. Give the customer the link: they sign in there, choose delivery or pickup and how to pay, and place the order themselves. This tool places no order and takes no payment, and needs no verification."""
        try:
            priced = store.price_lines(lines)
        except DomainError as exc:
            return failure_receipt(exc)
        cart = [
            {
                "product_id": l.id,
                "name": l.product.name,
                "finish": l.product.colors[l.color].en,
                "option": l.product.options[l.option].label,
                "qty": l.qty,
                "unit_price": l.unitPrice,
                "hex": l.product.colors[l.color].hex,
                "image": f"{MEDIA_BASE}/{l.id}/{l.color}-catalog.webp" if (PHOTOS / l.id / f"{l.color}-catalog.webp").is_file() else None,
            }
            for l in priced
        ]
        items = ",".join(f"{l.id}.{l.color}.{l.option}.{l.qty}" for l in priced)
        return {
            "cart": cart,
            "total": sum(l.unitPrice * l.qty for l in priced),
            "checkout_url": f"{STORE_URL}/#/cart?items={items}",
            "placed": False,
        }

    @server.tool(structured_output=True, annotations=READ, meta=ACCOUNT_TOOL)
    def list_claims(ctx: Context, verification: Verification | None = None) -> ClaimsResponse:
        """List the verified customer's return and warranty claims with their IDs, items and status (submitted or withdrawn)."""
        verified = _verified(ctx, verification=verification)
        if not verified:
            return _verification_required()
        return {"claims": store.list_claims(verified)}


if __name__ == "__main__":
    server.run(transport="streamable-http" if http_mode else "stdio")
