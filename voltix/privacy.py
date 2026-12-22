"""Masking for free text before it reaches inference or local logs."""

import re


def sanitized_message(message: str) -> str:
    """Hide obvious Saudi mobile numbers and verification codes typed into chat."""
    masked = re.sub(
        r"(?<!\d)(?:\+?[9٩۹][6٦۶][6٦۶]|[0٠۰]{2}[9٩۹][6٦۶][6٦۶]|[0٠۰])[\s()\-]*[5٥۵](?:[\s()\-]*\d){8}(?!\d)",
        "[mobile hidden]",
        message,
    )
    if re.fullmatch(r"\s*\d{6}\s*", masked):
        return "[verification code hidden]"
    return re.sub(
        r"(?i)((?:verification code|recovery code|otp|رمز التحقق|رمز الاستعادة)\s*[:=]?\s*)\d{6}(?!\d)",
        r"\1[verification code hidden]",
        masked,
    )
