"""Local payment simulator. No network, card credentials, or funds."""

import os
from .contracts import Payment
from .store import DomainError, uid


def collect(method, delivery, amount):
    if method is None:
        return None  # legacy orders, not inferred as paid
    allowed = ("online", "on_pickup" if delivery == "pickup" else "on_delivery")
    if method not in allowed:
        raise DomainError("Payment method does not match fulfillment", "payment_method")
    if method == "online" and os.getenv("VOLTIX_SIMULATE_DECLINE") == "1":
        raise DomainError("Test payment declined; no order created", "payment_declined")
    return Payment(
        method=method,
        status="paid" if method == "online" else "pending",
        amount=amount,
        reference="PAY-" + uid(),
    )


def reverse(payment):
    if payment is None:
        return None
    return payment.model_copy(update={"status": "refunded" if payment.status == "paid" else "voided"})
