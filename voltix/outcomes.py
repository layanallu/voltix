"""Public, typed negative outcomes from authoritative domain services.

Only fixed public messages are returned; ownership and existence failures are
intentionally indistinguishable. No model text may override a denial.
"""

MESSAGES = {
    "checkout_active": (
        "You already have an unconfirmed order quote. You can revise it or discard it before starting a new one.",
        "لديك مسودة طلب غير مؤكدة. يمكنك تعديلها أو إلغاؤها قبل إنشاء مسودة جديدة.",
    ),
    "payment_method": (
        "Choose a payment method compatible with your delivery option.",
        "اختر طريقة دفع تناسب طريقة الاستلام.",
    ),
    "payment_declined": (
        "The test payment was declined. No order was created. Choose another method or retry.",
        "لم تنجح عملية الدفع الاختبارية ولم يُنشأ طلب. اختر طريقة أخرى أو أعد المحاولة.",
    ),
    "claim_not_active": ("This request is no longer awaiting review.", "هذا الطلب لم يعد بانتظار المراجعة."),
    "selection_unavailable": (
        "That selection is unavailable. Please choose another configuration.",
        "هذا الاختيار غير متاح. اختر مواصفات أخرى.",
    ),
    "cancel_ineligible": (
        "Only received or preparing demo orders can be cancelled. This order cannot be cancelled now.",
        "يمكن إلغاء الطلبات التجريبية المستلمة أو قيد التجهيز فقط. لا يمكن إلغاء هذا الطلب الآن.",
    ),
    "quote_changed": (
        "Catalog details changed. Request a fresh quote before confirming.",
        "تغيرت تفاصيل الكتالوج. اطلب عرضًا جديدًا قبل التأكيد.",
    ),
    "proposal_expired": (
        "This draft expired. Please request a new one.",
        "انتهت صلاحية المسودة. اطلب مسودة جديدة.",
    ),
    "not_available": (
        "That order or item is not available to your verified account.",
        "هذا الطلب أو العنصر غير متاح لحسابك المتحقق منه.",
    ),
    "not_delivered": (
        "This item has not been delivered yet, so a return or warranty claim cannot be submitted.",
        "لم يتم تسليم هذا العنصر بعد، لذا لا يمكن تقديم مطالبة إرجاع أو ضمان.",
    ),
    "window_expired": (
        "The claim window for this item has expired.",
        "انتهت مدة تقديم المطالبة لهذا العنصر.",
    ),
    "invalid_reason": (
        "The item does not meet the required claim conditions.",
        "العنصر لا يستوفي شروط المطالبة.",
    ),
    "details_required": (
        "Please describe the device issue before submitting the warranty claim.",
        "صف مشكلة الجهاز قبل تقديم مطالبة الضمان.",
    ),
    "verification_required": (
        "Verify the customer first: ask for the 6-digit access code on their Voltix account, then call verify_customer with the mobile number and code.",
        "تحقق من العميل أولًا: اطلب رمز الدخول المكون من 6 أرقام لحسابه في Voltix ثم تحقق منه مع رقم الجوال.",
    ),
    "verification_failed": (
        "That mobile number and access code do not match a Voltix account, or too many attempts were made. Ask the customer to check both and try again later.",
        "رقم الجوال ورمز الدخول لا يطابقان حسابًا في Voltix، أو تجاوزت عدد المحاولات. اطلب من العميل التأكد منهما والمحاولة لاحقًا.",
    ),
    "existing_claim": (
        "An existing claim already applies to this item. Review that claim before requesting another.",
        "توجد مطالبة مسجلة لهذا العنصر بالفعل. راجعها قبل طلب مطالبة أخرى.",
    ),
}

# Domain-owned conflicts that may be resolved without assuming customer consent.
RECOVERABLE_FAILURES = frozenset({"checkout_active", "verification_required", "verification_failed", "quote_changed", "proposal_expired", "selection_unavailable", "payment_declined"})


def failure_receipt(exc):
    code = getattr(exc, "code", "not_available")
    if code not in MESSAGES:
        code = "not_available"
    details = getattr(exc, "details", {}) if code in ("window_expired", "existing_claim") else {}
    return {
        "error": str(exc),
        "failure": {"code": code, "recoverable": code in RECOVERABLE_FAILURES, **details},
    }


def authoritative_failure(receipt, language):
    failure = receipt.get("failure") if isinstance(receipt, dict) else None
    if not isinstance(failure, dict) or failure.get("code") not in MESSAGES:
        return None
    code = failure["code"]
    message = MESSAGES[code][language == "ar"]
    if code == "window_expired" and isinstance(failure.get("days"), int):
        days = failure["days"]
        date = str(failure.get("delivered_at", ""))[:10]
        message = (
            f"The {days}-day claim window has expired (delivered {date})."
            if language == "en"
            else f"انتهت مدة المطالبة البالغة {days} يومًا (تاريخ التسليم {date})."
        )
    # Explain the authoritative denial and offer a next step without implying another action is eligible.
    if code in ("window_expired", "not_delivered", "invalid_reason"):
        message += (
            " Tell me what you need next and I can check the available options."
            if language == "en"
            else " أخبرني بما تحتاجه وسأتحقق من الخيارات المتاحة."
        )
    return {"text": message, "blocks": [], "status": "denied", "failure_code": code}
