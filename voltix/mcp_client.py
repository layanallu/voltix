import os, sys
from contextlib import asynccontextmanager
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from .store import ROOT


@asynccontextmanager
async def connect(store, token=None, confirm=False, agent=False):
    env = {
        "VOLTIX_DB": str(store.path.resolve()),
        "VOLTIX_CATALOG": str(store.catalog_path.resolve()),
        "PYTHONPATH": str(ROOT),
    }
    if os.getenv("VOLTIX_SIMULATE_DECLINE") == "1":
        env["VOLTIX_SIMULATE_DECLINE"] = "1"
    if token:
        env["VOLTIX_SESSION"] = token
    if confirm:
        env["VOLTIX_CONFIRM_ONLY"] = "1"
    if agent:
        env["VOLTIX_AGENT_MODE"] = "1"
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "voltix.mcp_server"], env=env, cwd=str(ROOT)
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()
            yield session


async def call(session, name, args):
    result = await session.call_tool(name, args)
    if result.isError:
        # Pass the server's validation message through so the agent can correct
        # its arguments instead of guessing. The MCP server never puts secrets here.
        detail = " ".join(getattr(c, "text", "") for c in result.content or [])[:400].strip()
        return {"error": detail or "Tool request denied or invalid"}
    if result.structuredContent is not None:
        return result.structuredContent
    raise RuntimeError("Tool did not return structured data")
