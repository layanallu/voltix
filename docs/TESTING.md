# Testing

Voltix is checked at four levels: automated tests that run in seconds at no inference cost, a real browser, end-to-end runs with a real model, and real sessions in Claude and ChatGPT. The Docker image is built, started and health-checked by the same verification script.

## Summary

| Level | Command | Result |
|---|---|---|
| Backend, MCP server, agent runtime, security | `python -m unittest discover -s tests -t . -p "test_*.py"` | 117 tests pass |
| Frontend logic (mocked DOM) | `node tests/test_logic.cjs` | 119 checks pass |
| Real browser, scripted model | `python tests/browser_agent.py` | 6 of 6 checks pass |
| Docker | `Verify-Voltix.ps1 -Docker` | Build, run and `/health` pass (Windows, Docker Desktop) |
| Real model, end to end | `python -m tests.live_eval --budget 0.20` | DeepSeek and Qwen, 21 journeys / 34 turns each, see [MODEL-SELECTION.md](MODEL-SELECTION.md) |
| Claude and ChatGPT | Connected to the running server | All tools exercised by each app, see [Real AI apps](#real-ai-apps) |
| Model benchmark harness | `python -m unittest discover` in `benchmarks/llm` | 33 offline tests pass |

On Windows, `Verify-Voltix.ps1` runs the offline suites in one step; add `-Docker`, `-Browser` or `-Live`.

## How the agent is tested without paying for inference

`tests/support/scripted.py` replaces only the model. Everything else is real: the MCP server runs as a subprocess, SQLite holds real data, display tools validate real records, and the HTTP API and browser render the result. The scripted model plays back tool calls and replies, so each test pins down what the runtime does with a given model decision, including the mistakes weaker models make.

## Automated suites

| Module | Tests | What it proves |
|---|---:|---|
| `test_mcp_external.py` | 6 | The server as Claude and ChatGPT see it, through the official MCP SDK client over stdio and streamable HTTP: tool annotations, verification before any account data, identical answers for unknown numbers, claim eligibility (not delivered, duplicate, overlapping return and warranty), withdrawal, cancellation, MCP Apps metadata, the bag link, photo serving, session isolation, and Host-header filtering against DNS rebinding. A test also reads the knowledge base and fails if it promises an action no tool provides. |
| `test_mcp_verification.py` | 4 | The verification page flow over HTTP: browse with no account, a masked number on the page, wrong then right code, reused and made-up links, ChatGPT's new session per call with and without the verification value, a second customer in the same conversation, and a link that was never completed. |
| `test_agent_runtime.py` | 17 | The agent loop: comparisons drawn from catalog records, unknown IDs returned to the model with the known ones, question-card limits, no repeated reads, a hallucinated tool, MCP validation messages reaching the model, the bounded last round, honest failure on an empty reply, tool discovery with no business tool named in the prompt, memory across turns, and conversation state (identified customer, order in focus). |
| `test_action_security.py` | 10 | The agent cannot discover or call confirmation tools; drafts never submit; only the customer's button confirms; another customer's session gets HTTP 409; an existing claim is reported, never shown as new; guests get no private tools; sign-in carries a guest's conversation over safely. |
| `test_weak_model_scenarios.py` | 27 | Recovery from model mistakes (broken JSON arguments, wrong ID types, wrong case, `<think>` tags, false "submitted" claims in English and Arabic) and from messy customers (codes typed in chat are masked, demands to skip confirmation, topic changes, 20-turn conversations within the memory budget). |
| `test_recorded_conversations.py` | 5 | Real recorded Qwen turns from an earlier prototype replayed through the runtime: each now produces the reply and component the model intended. |
| `test_failures_and_credit.py` | 13 | Every provider failure (no credit, bad key, rate limit, no connection) maps to a short customer message and a logged reference; credit monitoring and warnings. |
| `test_store_and_checkout.py`, `test_accounts_and_mcp.py` | 22 | Identity and access codes, brute-force limits, cookie isolation, CSRF, checkout pricing and idempotency, claim rules and policy changes, and the agent reading the signed-in customer through an MCP resource. |
| `test_provider_and_api.py` | 5 | The OpenRouter request shape, retries, and the chat and streaming endpoints. |
| `test_connect_claude.py`, `test_encoding_portability.py`, `test_media_assets.py` | 8 | The Claude Desktop config helper, Windows encodings, and product imagery. |

## Real browser

`tests/browser_agent.py` drives Chrome against the running app with a scripted model: a question card renders, tapping an option fills the reply box without sending, the reply and answer appear, the earlier card stays read-only, and a comparison table renders with catalog photos.

## Real model

`tests/live_eval.py` runs 21 customer journeys (34 turns) in English and Arabic through the real web API, agent, MCP server and database, with a budget cap. Both supported models completed the full run; results and the improvements they led to are in [MODEL-SELECTION.md](MODEL-SELECTION.md).

## Real AI apps

All runs on Windows, against the server started by `Start-Voltix.ps1`, with no system prompt: each app chose the tools from their descriptions alone.

**ChatGPT** (custom MCP server, No authentication), in Arabic:

- Browsing and building a bag needed no account; the bag card linked to the website's checkout.
- Asking for orders, ChatGPT asked for the mobile number only, then showed the **Verify on Voltix** card. Saying "done" before verifying was refused with a fresh link; after the code was entered on the Voltix page, every later call in the chat worked without verifying again.
- All nine tools ran: `search_products`, `search_knowledge`, `prepare_cart`, `find_customer_orders`, `get_order`, `list_claims`, `cancel_order`, `start_claim` (a return and a warranty claim) and `withdraw_claim`. ChatGPT asked the customer to approve each write action, then re-read orders and claims to confirm the changes were saved.
- A second customer verified in the same chat, and a link that was not yet completed answered `verification_required`.

**Claude** (custom connector, No sign-in):

- All nine tools, plus the refusal cases: a duplicate claim, a warranty claim while a return is open (`existing_claim` with the open claim's ID), a return of an undelivered item, withdrawing a withdrawn claim, an unknown order, and an unavailable color.
- A second customer verified in the same conversation; the new smartwatch-charging article ranked first for an Arabic question.

**Claude Desktop** (local stdio, `Connect-Claude.ps1`): policy lookup, order lookup, verification with the code, eligibility reasoning across orders, and a submitted return. This run led to `withdraw_claim` being added for outside apps, because the knowledge base promises withdrawal.

## Docker

`Verify-Voltix.ps1 -Docker` runs the test suites, builds the image, starts a container, and waits for `/health`. It passed on Windows with Docker Desktop on the final version.
