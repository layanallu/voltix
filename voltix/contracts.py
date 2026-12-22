from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, model_validator, StringConstraints
from typing import Annotated


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Pair = tuple[str, str]


class Color(Strict):
    en: str
    ar: str
    hex: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")


class Option(Strict):
    label: str
    delta: int = Field(ge=0, description="Additional SAR above product base price")


class Spec(Strict):
    en: str
    ar: str
    value: str


class Product(Strict):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    name: str
    brand: str
    category: str
    price: int = Field(ge=0, description="Product base price in SAR")
    description: list[str] = Field(min_length=2, max_length=2, description="English, then Arabic")
    colors: list[Color] = Field(min_length=1, description="Selectable finishes in zero-based index order")
    options: list[Option] = Field(
        min_length=1, description="Selectable configurations in zero-based index order"
    )
    specs: list[Spec]
    source: str
    available: bool
    media: dict
    features: list[dict]


class Category(Strict):
    id: str
    en: str
    ar: str
    line: list[str]


class Campaign(Strict):
    id: str
    headline: list[str]
    tone: str


class Article(Strict):
    id: str
    title: list[str]
    body: list[str]
    icon: str
    tone: str
    desc: list[str]
    action: list[str]
    route: str
    keywords: list[str] = Field(default_factory=list)


class Policy(Strict):
    return_days: int = Field(gt=0, le=365)
    warranty_days: int = Field(gt=0, le=3650)


class Catalog(Strict):
    products: list[Product] = Field(min_length=1)
    categories: list[Category] = Field(min_length=1)
    campaigns: list[Campaign] = Field(min_length=1)
    articles: list[Article]
    featured: list[str]
    editorial: list[list]
    policies: Policy
    knowledge: list[Article] = Field(default_factory=list)
    search_aliases: dict[str, str] = Field(default_factory=dict)
    knowledge_exclusions: dict[str, list[str]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def references(self):
        ids = {p.id for p in self.products}
        cats = {c.id for c in self.categories}
        if len(ids) != len(self.products) or len(cats) != len(self.categories):
            raise ValueError("Duplicate ID")
        if (
            any(p.category not in cats for p in self.products)
            or any(x.id not in ids for x in self.campaigns)
            or any(i not in ids for i in self.featured)
        ):
            raise ValueError("Invalid reference")
        return self


class Line(Strict):
    id: str = Field(description="Catalog product ID")
    color: int = Field(ge=0, description="Zero-based index in the product colors list")
    option: int = Field(ge=0, description="Zero-based index in the product options list")
    qty: int = Field(ge=1, le=9, description="Number of units")


PaymentMethod = Literal["online", "on_pickup", "on_delivery"]


class Payment(Strict):
    method: PaymentMethod
    status: Literal["pending", "paid", "refunded", "voided"]
    amount: int = Field(ge=0)
    reference: str
    simulated: Literal[True] = True


class Checkout(Strict):
    lines: list[Line] = Field(min_length=1, max_length=30)
    delivery: Literal["delivery", "pickup"]
    request_id: str = Field(min_length=16, max_length=80)
    expected_total: int | None = Field(default=None, ge=0)
    payment_method: PaymentMethod | None = None


class OrderLine(Line):
    unitPrice: int = Field(ge=0, description="Price per unit in Saudi riyals (SAR), as charged when ordered")
    product: Product
    item_id: str


class Order(Strict):
    id: str
    created: str
    delivery: Literal["delivery", "pickup"]
    status: Literal["received", "preparing", "dispatched", "completed", "cancelled"] = Field(
        description="Received/preparing: not shipped or ready, and can still be cancelled. Dispatched: in transit for delivery, ready for pickup. Completed: delivered or collected. Cancelled: not fulfilled."
    )
    lines: list[OrderLine] = Field(description="Items ordered. All prices are in Saudi riyals (SAR).")
    delivered_at: str | None = None
    cancelled_at: str | None = None
    estimated_delivery_at: str | None = None
    payment: Payment | None = None


class Customer(Strict):
    id: str
    mobile: str


Issue = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class ClaimDetails(Strict):
    issue: Issue = Field(description="Short customer-reported issue, without invented diagnosis")
    description: Description = Field(description="Customer-reported symptom and relevant circumstances")


class ClaimInput(Strict):
    order_id: str
    item_id: str
    kind: Literal["return", "warranty"]
    reason_code: Literal["unopened", "device_fault"]
    details: ClaimDetails | None = None


class Claim(Strict):
    id: str
    order_id: str
    item_id: str
    kind: Literal["return", "warranty"]
    status: Literal["submitted", "withdrawn"]
    details: ClaimDetails | None = None
    reason_code: Literal["unopened", "device_fault"] | None = None
    product_name: str | None = None
    submitted_at: str | None = None
    withdrawn_at: str | None = None


class ChatInput(Strict):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    language: Literal["en", "ar"] = "en"


class Confirm(Strict):
    proposal_id: str = Field(min_length=16, max_length=80)
    details: ClaimDetails | None = None


class UIBlock(Strict):
    type: Literal[
        "text",
        "image",
        "card",
        "comparison",
        "timeline",
        "table",
        "form",
        "confirmation",
        "configuration",
        "record",
    ]
    ref: str | None = None
    refs: list[str] | None = Field(default=None, min_length=1, max_length=6)
    ids: list[str] | None = Field(default=None, max_length=12)

    @model_validator(mode="after")
    def reference(self):
        if bool(self.ref) == bool(self.refs):
            raise ValueError("Provide ref or refs, not both")
        return self


class AssistantResponse(Strict):
    text: str = Field(max_length=5000)
    blocks: list[UIBlock] = Field(default_factory=list, max_length=12)


class RecoveryStart(Strict):
    mobile: str = Field(min_length=8, max_length=32)


class RecoveryVerify(Strict):
    challenge_id: str = Field(min_length=16, max_length=80)
    code: str = Field(pattern=r"^[0-9]{6}$")
    resume_pending: bool = False


class Proposal(ClaimInput):
    proposal_id: str
    product_name: str
    status: Literal["confirmation_required"]


class CommerceProposal(Strict):
    proposal_id: str
    kind: Literal["checkout", "cancel"]
    status: Literal["commerce_confirmation_required"]
    order: Order
    total: int = Field(ge=0)
    expires_at: str
    no_payment_collected: Literal[True] = True
    supersedes: str | None = None


class CommerceOutcome(Strict):
    proposal_id: str
    kind: Literal["checkout", "cancel"]
    status: Literal["commerce_confirmed"]
    order: Order
    no_payment_collected: Literal[True] = True


class CommerceConfirm(Strict):
    proposal_id: str = Field(min_length=16, max_length=80)
    payment_method: PaymentMethod | None = None


class CustomerRegistration(Strict):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=70)]
    mobile: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=32)]
    city: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]


class WithdrawalDraft(Strict):
    proposal_id: str
    status: Literal["withdrawal_confirmation_required"]
    claim: Claim
    expires_at: str


class DraftDiscard(Strict):
    proposal_id: str = Field(min_length=16, max_length=80)
    kind: Literal["claim", "commerce", "withdrawal"]


SuggestionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
SuggestionDraft = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]


class Suggestion(Strict):
    label: SuggestionText
    draft: SuggestionDraft


class InteractionOption(Strict):
    label: SuggestionText
    value: SuggestionDraft


class InteractionField(Strict):
    label: SuggestionText
    kind: Literal["single", "multiple", "range", "text"]
    options: list[InteractionOption] | None = Field(default=None, min_length=1, max_length=8)
    minimum: int | None = Field(default=None, ge=0, le=1000000)
    maximum: int | None = Field(default=None, ge=0, le=1000000)
    step: int | None = Field(default=None, ge=1, le=1000000)
    unit: str | None = Field(default=None, max_length=14)

    @model_validator(mode="after")
    def shape(self):
        if self.kind in ("single", "multiple"):
            if not self.options or any(
                x is not None for x in (self.minimum, self.maximum, self.step, self.unit)
            ):
                raise ValueError("Choice options required")
            if len({x.label.casefold() for x in self.options}) != len(self.options):
                raise ValueError("Ambiguous labels")
            if len({x.value for x in self.options}) != len(self.options):
                raise ValueError("Duplicate choices")
        elif self.kind == "range":
            if (
                self.options
                or None in (self.minimum, self.maximum, self.step)
                or self.minimum >= self.maximum
                or self.step > self.maximum - self.minimum
            ):
                raise ValueError("Invalid range")
        elif any(x is not None for x in (self.options, self.minimum, self.maximum, self.step, self.unit)):
            raise ValueError("Text field has no options")
        return self


class Interaction(Strict):
    title: SuggestionText
    fields: list[InteractionField] = Field(min_length=1, max_length=4)


# Shared action-view contract, referenced by validation and trusted assembly.
ACTION_MODELS = {
    "form": Proposal,
    "withdrawal_form": WithdrawalDraft,
    "commerce_form": CommerceProposal,
    "confirmation": Claim,
    "commerce_confirmation": CommerceOutcome,
}
