# Assignment requirements

Source: "Technical Assignment: Building AI Agents and MCP Tools" (December 8, 2026). Each requirement, where it is implemented, and how it is verified.

## Part A: MCP server

| Requirement | Implementation | Verified by |
|---|---|---|
| Access to orders and the knowledge base | `voltix/mcp_server.py` over SQLite (`voltix/store.py`) and `data/catalog.json` | `test_mcp_external.py`, `test_accounts_and_mcp.py` |
| The model picks the right tool without system-prompt help | Outcome-oriented tools with precise descriptions, typed input and output schemas, and MCP annotations; no prompt names a business tool | Claude, Claude Desktop and ChatGPT chose every tool with no system prompt ([TESTING.md](TESTING.md#real-ai-apps)); `test_agent_runtime.py` checks the agent prompt names no tool |
| Search the knowledge base (returns, warranty, shipping, troubleshooting) | `search_knowledge`, bilingual ranked retrieval in `voltix/retrieval.py` | Retrieval and policy-change tests; real app runs |
| Find a customer's orders from the account's mobile number | `find_customer_orders(mobile)`, then a one-time verification page for the access code | `test_mcp_external.py`, `test_mcp_verification.py`, ChatGPT and Claude runs |
| Start a return or warranty claim for an order item | `start_claim` (outside apps, host approval) and `prepare_claim` plus customer confirmation (web agent); eligibility enforced by the store | Claim tests in `test_mcp_external.py` and `test_action_security.py`; real app runs |
| Works with Claude and ChatGPT, with connection steps | Streamable HTTP for Claude.ai and ChatGPT, stdio for Claude Desktop and Claude Code; steps in the README | Real sessions in ChatGPT, Claude and Claude Desktop |

## Part B: Conversational agent

| Requirement | Implementation | Verified by |
|---|---|---|
| Connects to the MCP server as an MCP client | `voltix/mcp_client.py`, `voltix/assistant/runtime.py` | Every agent test runs the real server as a subprocess |
| Reaches data only through MCP | Business tools, records and the signed-in customer (MCP resource `voltix://session/customer`) all come from the server; display tools only show records MCP returned | `test_agent_learns_who_is_signed_in_through_mcp`; display tools reject IDs not retrieved through MCP |
| Asks for the mobile number, then finds the orders | In-chat sign-in form (mobile first, prefilled if typed in the chat, masked for the model), then the session-scoped order tools | `test_action_security.py`, frontend checks |
| Answers questions about orders and policies | Agent loop with MCP tools and the knowledge base | Agent tests; 34-turn live runs with DeepSeek and Qwen |
| Keeps conversation history | `voltix/assistant/memory.py`: saved turns with tool results, newest in most detail | Memory tests in `test_agent_runtime.py` |
| Manages conversation state (identified customer, order in discussion) | Session identity, per-conversation record cache, and a state line with the focused order, item and products | State tests in `test_agent_runtime.py` |

## Part C: Testing

| Requirement | Implementation |
|---|---|
| Show that the server and agent behave correctly | 117 Python tests, 119 frontend checks, a real-browser check, live model evaluation, real Claude and ChatGPT sessions, and the model benchmark ([TESTING.md](TESTING.md)) |

## Deliverables

| Requirement | Implementation |
|---|---|
| One Git repository | This repository |
| Working Dockerfile that builds and runs the project | `Dockerfile`; built, run and health-checked by `Verify-Voltix.ps1 -Docker` |
| README with setup, run instructions and assumptions | `README.md` |
| Own sample data for customers, orders and articles | `data/catalog.json` (products, policies, 13 help articles), `voltix/demo_seed.py` (two demo customers with orders dated relative to the start day) |

## Beyond the brief

A bilingual storefront with right-to-left Arabic, simulated checkout and cancellation, claim withdrawal, interactive components chosen by the model, MCP Apps cards inside Claude and ChatGPT, a shopping bag handed from AI apps to the website, provider failure handling with credit monitoring, per-turn cost telemetry, and a one-command Windows launcher.
