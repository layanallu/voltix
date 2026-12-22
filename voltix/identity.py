"""Synthetic account recovery only; never sends SMS or validates real phone ownership."""

import re, unicodedata, hashlib, secrets


def normalize_mobile(value):
    value = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in value)
    value = re.sub(r"[\s()-]", "", value)
    if value.startswith("00966"):
        value = "+" + value[2:]
    if value.startswith("05"):
        value = "+966" + value[1:]
    if not re.fullmatch(r"\+9665[0-9]{8}", value):
        raise ValueError("Invalid demo mobile format")
    return value


def credential(code, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt, hashlib.pbkdf2_hmac("sha256", code.encode(), bytes.fromhex(salt), 210000).hex()
