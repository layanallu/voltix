"""Local, private telemetry helpers. Nothing here is exposed through the API."""

import json, os, re
from .privacy import sanitized_message


def redact(value, depth=0):
    """Best-effort redaction for developer demo logs, not a PII anonymizer."""
    if depth > 12:
        return "[depth limit]"
    if isinstance(value, dict):
        result = {}
        for k, v in list(value.items())[:50]:
            if re.search(
                r"api.?key|secret|password|credential|authorization|cookie|token|mobile|phone|email|address|otp|access.?code|recovery.?code|card.?number|cvv|challenge.?id",
                str(k),
                re.I,
            ):
                result[k] = "[hidden]"
            else:
                result[k] = redact(v, depth + 1)
        return result
    if isinstance(value, list):
        return [redact(v, depth + 1) for v in value[:40]]
    if isinstance(value, str):
        # Structured model text may contain credentials inside a JSON string.
        if value.lstrip().startswith(("{", "[")):
            try:
                return redact(json.loads(value), depth + 1)
            except (ValueError, TypeError):
                pass
        value = sanitized_message(value)
        value = re.sub(r"(?i)\b(?:sk-or-v1-|sk-|nvapi-|gsk_)[A-Za-z0-9_-]{8,}", "[key hidden]", value)
        value = re.sub(r"(?i)bearer\s+[A-Za-z0-9._~-]+", "Bearer [hidden]", value)
        value = re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", "[email hidden]", value)
        value = re.sub(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)", "[number hidden]", value)
        return value[:12000]
    return value if value is None or isinstance(value, (int, float, bool)) else "[unsupported value]"


def append_private(path, row):
    # Only local private files, never frontend directory or provider requests.
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


