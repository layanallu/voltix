"""What a customer does over HTTP: get the verification link, type the code on that page."""

from urllib.parse import urlparse

import httpx

from voltix.mcp_client import call


async def verify_by_link(mcp, base, mobile, code):
    """Returns (verification value, the tool's answer, the page, the page's answer to the code)."""
    asked = await call(mcp, "find_customer_orders", {"mobile": mobile})
    url = asked["failure"]["verify_url"]
    path = urlparse(url).path
    async with httpx.AsyncClient(trust_env=False) as web:
        page = await web.get(base + path)
        answer = await web.post(base + path, data={"code": code})
    assert asked["failure"]["verification"] == path.rsplit("/", 1)[1]
    return asked["failure"]["verification"], asked, page, answer
