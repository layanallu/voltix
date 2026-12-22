"""Entry points used by the web API. The agent itself lives in voltix.assistant."""

import httpx

from .assistant.runtime import run_turn
from .provider_config import configured as configured


async def turn(store, token, message, language="en", provider=None, connection=None, guest=None, progress=None):
    return await run_turn(
        store, token, message, language, guest=guest, model=provider, connection=connection, progress=progress
    )


def error_details(exc):
    """Safe diagnostic types and HTTP status only, including nested MCP exception groups."""
    if isinstance(exc, BaseExceptionGroup):
        return [item for child in exc.exceptions for item in error_details(child)]
    result = {"type": type(exc).__name__}
    status = getattr(exc, "status", None)
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
    if isinstance(status, int):
        result["http_status"] = status
    for name in ("kind", "limit_source"):
        value = getattr(exc, name, None)
        if isinstance(value, str):
            result[name] = value
    return [result]
