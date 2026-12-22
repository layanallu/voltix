"""Wire contracts for independently discoverable MCP capabilities.

Success bodies reuse domain models. Expected business denials have a typed
alternative; invalid arguments and unexpected exceptions are MCP errors.
RootModel preserves existing flat structuredContent instead of introducing a
"result" wrapper. The root schema is explicitly object-shaped for MCP.
"""

from typing import Annotated, Literal
from pydantic import Field, RootModel, ConfigDict
from .contracts import (
    Strict,
    Article,
    Product,
    Order,
    Claim,
    Proposal,
    CommerceProposal,
    CommerceOutcome,
    WithdrawalDraft,
    OrderLine,
)
from .outcomes import MESSAGES

KnowledgeQuery = Annotated[
    str, Field(min_length=1, max_length=300, description="Support topic or question in Arabic or English.")
]
CatalogQuery = Annotated[
    str,
    Field(
        max_length=300, description="Model, brand, or product description. Empty when browsing a category."
    ),
]
OrderId = Annotated[
    str,
    Field(
        min_length=1, max_length=100, description="Exact order ID from the verified customer's order records."
    ),
]
ItemId = Annotated[
    str,
    Field(
        min_length=1,
        max_length=100,
        description="Exact order-line item_id from the selected order; not a catalog product ID.",
    ),
]
ClaimId = Annotated[
    str, Field(min_length=1, max_length=100, description="Exact claim ID from the customer's claims.")
]
ProposalId = Annotated[
    str,
    Field(
        min_length=1,
        max_length=100,
        description="Exact proposal_id returned by the preparation/revision operation.",
    ),
]
Mobile = Annotated[
    str,
    Field(
        min_length=8,
        max_length=32,
        description="Optional account mobile; must match the verified session. Not an authentication credential.",
    ),
]
AccountMobile = Annotated[
    str,
    Field(
        min_length=8,
        max_length=32,
        description="Mobile number on the customer's Voltix account, as the customer gave it, e.g. 0500000001 or +966500000001.",
    ),
]
Verification = Annotated[
    str,
    Field(
        min_length=8,
        max_length=64,
        description="The verification value from find_customer_orders (failure.verification, valid once the customer completes the verification link) or from verify_customer in local apps. Pass it on account calls after the customer is verified: some apps open a new connection for each call.",
    ),
]
AccessCode = Annotated[
    str,
    Field(
        pattern=r"^[0-9]{6}$",
        description="The 6-digit access code the customer reads from their Voltix account. Ask the customer; never guess it.",
    ),
]
Budget = Annotated[int, Field(strict=True, ge=0, description="Maximum product base price in SAR, inclusive.")]
ClaimKind = Annotated[
    Literal["return", "warranty"],
    Field(description="Return an unopened item, or report a device fault under warranty."),
]
ReasonCode = Annotated[
    Literal["unopened", "device_fault"],
    Field(description="Use unopened for a return; device_fault for a warranty claim."),
]
Delivery = Annotated[
    Literal["delivery", "pickup"], Field(description="Customer-selected delivery or store pickup.")
]
FailureCode = Literal[tuple(MESSAGES)]


class FailureInfo(Strict):
    code: FailureCode
    recoverable: bool = Field(
        default=False,
        description="A different valid request may resolve this conflict; never grants consent.",
    )
    days: int | None = Field(default=None, description="Claim window in days, when relevant.")
    delivered_at: str | None = Field(
        default=None, description="Delivery date for an expired claim window, when relevant."
    )
    claim_id: str | None = Field(default=None, description="The existing claim that blocks a new one.")
    submitted_at: str | None = Field(default=None, description="When that existing claim was submitted.")
    verify_url: str | None = Field(default=None, description="Verification link for the customer; they enter their access code on that page.")
    verification: str | None = Field(default=None, description="Verification value that becomes valid once the customer completes the link.")


class BusinessDenial(Strict):
    error: str = Field(description="Public domain-owned explanation; no operation was authorized.")
    failure: FailureInfo


class KnowledgeResult(Strict):
    articles: list[Article] = Field(
        description="Matching authoritative bilingual articles. Empty means no matching article."
    )


class ProductsResult(Strict):
    products: list[Product] = Field(
        description="Matching catalog products; missing specifications are unknown."
    )


class OrdersResult(Strict):
    orders: list[Order] = Field(description="Orders belonging to the verified session only.")


class OrderResult(Strict):
    order: Order


# What outside AI apps get for an order: what a customer would ask about, without the
# full catalog record of every product.
class CustomerOrderLine(Strict):
    item_id: str = Field(description="Use for return or warranty claims.")
    product_id: str
    name: str
    finish: str | None = Field(default=None, description="Color or finish chosen.")
    hex: str | None = None
    option: str | None = Field(default=None, description="Storage or other option chosen.")
    qty: int
    unit_price: int = Field(description="Price per unit in Saudi riyals (SAR), as charged.")


class CustomerPayment(Strict):
    method: Literal["online", "on_pickup", "on_delivery"]
    status: Literal["pending", "paid", "refunded", "voided"] = Field(
        description="Refunded/voided are simulated in this demo; no real money moves."
    )
    amount: int


class CustomerOrder(Strict):
    id: str
    created: str
    status: Literal["received", "preparing", "dispatched", "completed", "cancelled"] = Field(
        description="Received/preparing: not shipped yet. Dispatched: on the way, or ready for pickup. Completed: delivered or collected."
    )
    can_cancel: bool = Field(description="True only while received or preparing.")
    delivery: Literal["delivery", "pickup"]
    total: int = Field(description="Order total in Saudi riyals (SAR).")
    estimated_delivery_at: str | None = None
    delivered_at: str | None = None
    cancelled_at: str | None = None
    payment: CustomerPayment | None = None
    lines: list[CustomerOrderLine]


class CustomerOrdersResult(Strict):
    orders: list[CustomerOrder] = Field(description="Orders on the verified account, newest first.")


class CustomerOrderResult(Strict):
    order: CustomerOrder


class CustomerCancelResult(Strict):
    kind: Literal["cancel"]
    order: CustomerOrder


class VerifiedOrdersResult(Strict):
    verified: Literal[True]
    customer_name: str = Field(description="Name on the verified account, for a personal greeting.")
    verification: str = Field(
        description="Pass this as verification on every later account call in this conversation (orders, claims, cancellation)."
    )
    orders: list[CustomerOrder] = Field(description="All orders on the verified account, newest first.")


class CustomerOrdersResponse(RootModel[CustomerOrdersResult | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class CustomerOrderResponse(RootModel[CustomerOrderResult | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class CustomerCancelResponse(RootModel[CustomerCancelResult | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class ClaimsResult(Strict):
    claims: list[Claim]


class CheckoutDraftsResult(Strict):
    checkout_drafts: list[CommerceProposal] = Field(description="Unplaced active quotes, not order history.")


class CartLine(Strict):
    product_id: str
    name: str
    finish: str = Field(description="Chosen color.")
    option: str = Field(description="Chosen configuration, such as storage.")
    qty: int
    unit_price: int = Field(description="Price per unit in Saudi riyals (SAR).")
    hex: str = Field(description="Color swatch for display.")
    image: str | None = Field(default=None, description="Product photo for display.")


class CartResult(Strict):
    cart: list[CartLine]
    total: int = Field(description="Total in Saudi riyals (SAR). Delivery and store pickup are free.")
    checkout_url: str = Field(
        description="Link that opens this bag on the Voltix website. Give it to the customer: they sign in, choose delivery and payment, and place the order there."
    )
    placed: Literal[False] = Field(description="Always false: no order is placed and nothing is charged here.")


class DiscardResult(Strict):
    discarded: Literal[True]


# Explicit alternatives retain the existing response shape and disallow
# mixing a failure with a success record.
class VerifiedOrdersResponse(RootModel[VerifiedOrdersResult | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class OrderResponse(RootModel[OrderResult | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class OrdersResponse(RootModel[OrdersResult | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class ClaimsResponse(RootModel[ClaimsResult | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class CheckoutDraftsResponse(RootModel[CheckoutDraftsResult | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class PrepareClaimResponse(RootModel[Proposal | Claim | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class ClaimResponse(RootModel[Claim | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class WithdrawalResponse(RootModel[WithdrawalDraft | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class CommerceDraftResponse(RootModel[CommerceProposal | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class CommerceResponse(RootModel[CommerceOutcome | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class DiscardResponse(RootModel[DiscardResult | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class CartResponse(RootModel[CartResult | BusinessDenial]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})
