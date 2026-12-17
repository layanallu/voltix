# ADR-002 — Storefront foundation

Date: 2026-12-17. Status: Accepted for the initial slice; revisable.

## Decision

Use a small FastAPI server, Jinja templates, CSS and progressive-enhancement JavaScript with SQLite. No Node build step is needed for this slice. The choice is deliberately reversible; if later interaction needs justify a client framework, the catalog query layer and HTTP contract can remain. Catalog seed data is separate from queries and rendering. The catalog is read-only and initialized once. Existing data is not reset on startup. Product prices and descriptions are fictional merchandising data; manufacturer URLs document actual product identity, not prices, inventory or verified SKU specifications. Original CSS silhouettes are temporary category-level artwork, not official photos. English-first storefront is a starting design choice, not a rejection of Arabic or RTL requirements. Accessibility includes semantic markup, labeled controls, focus styles and reduced-motion CSS; full accessibility testing is pending.

## Boundary

The public storefront is not the AI agent. Its backend may read public catalog data directly. The future agent may only retrieve business facts through an MCP client; it must never import the catalog repository, access SQLite or use a hidden business-data API. MCP handlers will be the trusted business boundary. Keep the benchmark isolated under `benchmarks/llm`; its synthetic grants, test tool aliases, data and custom transport must not be treated as production security or copied into the application.

## Next vertical slice: order tracking

1. Add customers, orders and order items as separate seed and persistence data, with a development-only authentication flow clearly labeled synthetic.
2. Use an official MCP SDK, select a pinned compatible release, and test stdio and Streamable HTTP as appropriate. Prefer official SDK over maintaining custom JSON-RPC. SDK installation was blocked by this environment's package access, so no unverified SDK integration is included yet.
3. Add session-scoped agent history and dynamic MCP discovery with native tool calls. Make provider/model explicit configuration, no auto fallback. Keep provider keys server-side. Only synthetic data until privacy/provider approval.
4. Demonstrate an order lookup in the web support experience, with trusted order cards and multi-turn follow-up. Do not fabricate answers when the provider or tool fails.
5. Add knowledge and claims as separate slices, including independent confirmation, ownership checks, idempotency, status semantics, and actual ChatGPT/Claude compatibility tests. Do not expose a public unauthenticated MCP endpoint.

Official SDK research: https://py.sdk.modelcontextprotocol.io/run/ and https://py.sdk.modelcontextprotocol.io/migration/ (v1/v2 transport/API differences require an explicit version choice).
