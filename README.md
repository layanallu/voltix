# Voltix: AI customer support over MCP

Voltix is a fictional electronics store with an AI assistant for shopping and after-sales support. It is built around a single **MCP server** that exposes the store's catalog, help center, orders and claims, and two kinds of clients that use it:

- **The Voltix assistant**, a conversational agent embedded in a bilingual (English and Arabic) storefront. It is an MCP client: every fact it states and every action it takes goes through the MCP server.
- **Claude and ChatGPT**, which connect to the same server as a custom connector and serve Voltix customers inside their own apps, with interactive cards.

![The Voltix assistant comparing two laptops from catalog data](docs/screens/assistant-comparison.png)

## Contents

- [Highlights](#highlights)
- [Quick start](#quick-start)
- [The website](#the-website)
- [Part A: the MCP server](#part-a-the-mcp-server)
- [Part B: the assistant (MCP client)](#part-b-the-assistant-mcp-client)
- [Model selection and benchmark](#model-selection-and-benchmark)
- [Part C: testing](#part-c-testing)
- [Configuration](#configuration)
- [Assumptions and design decisions](#assumptions-and-design-decisions)
- [Project structure](#project-structure)

Further reading: [Architecture](docs/ARCHITECTURE.md) · [Model selection](docs/MODEL-SELECTION.md) · [Testing](docs/TESTING.md) · [Requirements map](docs/COMPLIANCE.md) · [Benchmark harness](benchmarks/llm/README.md)

## Highlights

- **One MCP server, three clients.** The website's assistant, Claude and ChatGPT all use the same tools, rules and data. All three were tested end to end, with Claude and ChatGPT choosing tools from their descriptions alone, with no system prompt.
- **Privacy by design.** Browsing, help articles and building a bag need no account. Order data is shown only after the customer verifies; in Claude and ChatGPT the access code is typed on a Voltix page, so the AI app never sees it. Unknown numbers get the same answer as real ones, so accounts cannot be probed.
- **Safe actions.** Returns, warranty claims, withdrawals and cancellations are checked by the store, never decided by the model. In the website the assistant drafts and the customer confirms with a button; in Claude and ChatGPT write tools are annotated so the app asks the customer first.
- **Generative UI.** The model chooses product cards, comparison tables, order and claim cards, articles and quick-reply options, all built from records the MCP server returned. In Claude and ChatGPT the same data renders as MCP Apps cards.
- **Bilingual.** English and Arabic throughout, with a full right-to-left layout and Arabic search over the help center and catalog.
- **Measured model choice.** Candidate models were benchmarked on the assistant's real tasks, then the finished agent was evaluated end to end with DeepSeek and Qwen, with cost per turn tracked.
- **Tested at every level.** 117 automated tests, 119 frontend checks, a real-browser check, live model runs, real Claude and ChatGPT sessions, and a verified Docker build.
- **One command to run it all** on Windows: the website, the assistant and a public link for Claude and ChatGPT.

## Quick start

You need an [OpenRouter](https://openrouter.ai/keys) API key for the assistant. A few cents covers a full review: a typical turn costs well under $0.001.

### Windows (recommended): one command

Requirements: Python 3.12+. From the project folder in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\Start-Voltix.ps1
```

The script sets up a virtual environment, asks for your OpenRouter key (hidden input, kept only for this run), seeds the demo data and starts:

| What | Where |
|---|---|
| The website and its assistant (DeepSeek V4.1 Flash) | http://127.0.0.1:8000 |
| The MCP server for Claude and ChatGPT | A public `https://….trycloudflare.com/mcp` link, printed and copied to the clipboard |

The public link uses a free Cloudflare quick tunnel; the script offers to install `cloudflared` with winget if it is missing. To connect:

- **ChatGPT** (web): chatgpt.com/plugins > **+** > Add custom MCP server. Paste the link, choose **No authentication**, accept the notice, then **Create as a plugin**.
- **Claude** (web or desktop app): claude.ai/customize/connectors > **+ Add** > Add custom connector. Paste the link and choose **No sign-in**. Turn it on in a chat from the **+** menu > Connectors.

The link is new on each run, so update the connector after restarting. Ctrl+C stops everything.

Useful options: `-Model 'qwen/qwen4-35b-a3b'` (the alternative model), `-NoTunnel` (website only), `-Trace` (per-turn model calls, tokens and cost in `runtime/agent-activity.jsonl`), `-CustomerView` (hide store-team notices).

### Docker

```sh
docker build -t voltix .
docker run --rm -p 127.0.0.1:8000:8000 -v voltix-data:/data \
  -e VOLTIX_ENABLE_INFERENCE=1 -e OPENROUTER_API_KEY voltix
```

Set `OPENROUTER_API_KEY` in your shell first; `-e OPENROUTER_API_KEY` passes it without writing it on the command line. Open http://127.0.0.1:8000. The image runs as a non-root user and seeds the demo data. The MCP server for Claude and ChatGPT runs from the same image:

```sh
docker run --rm -p 127.0.0.1:8765:8765 -v voltix-data:/data \
  -e VOLTIX_MCP_HOST=0.0.0.0 -e VOLTIX_MCP_ALLOWED_HOSTS=<name>.trycloudflare.com \
  voltix python -m voltix.mcp_server --http
cloudflared tunnel --url http://127.0.0.1:8765      # prints https://<name>.trycloudflare.com
```

### Linux or macOS

```sh
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export VOLTIX_SEED_DEMO=1 VOLTIX_ENABLE_INFERENCE=1
read -rs OPENROUTER_API_KEY && export OPENROUTER_API_KEY     # paste the key, hidden
uvicorn voltix.api:app --port 8000
```

For Claude and ChatGPT, in a second terminal: `cloudflared tunnel --url http://127.0.0.1:8765`, then `VOLTIX_MCP_ALLOWED_HOSTS=<name>.trycloudflare.com python -m voltix.mcp_server --http`. The connector URL is `https://<name>.trycloudflare.com/mcp`.

### Claude Desktop, locally (no tunnel)

`Connect-Claude.ps1` (Windows) or `python -m voltix.connect_claude` (macOS, Linux) adds Voltix to Claude Desktop's configuration as a local stdio server, keeping your other settings and a backup. Claude Code: `claude mcp add voltix -e VOLTIX_SEED_DEMO=1 -- python -m voltix.mcp_server`.

### Demo accounts

Order dates are set relative to the day the app starts, so there is always a recent delivery, an order on its way and one past the return window. These are fictional credentials.

| Customer | Mobile | Access code | Orders |
|---|---|---|---|
| Layan Allhidaan, Riyadh | `0500000001` | `246810` | 5: received, preparing, dispatched, recently delivered, older delivered |
| Omar Alqahtani, Jeddah | `0500000002` | `135790` | 2: recently delivered, dispatched |

### Try these

| In | Ask |
|---|---|
| Website or any AI app | "What is your return policy?" · "My AirPods won't pair" · "Compare the MacBook Air and the Zenbook" |
| Website or any AI app | "Where are my orders? My number is 0500000001" (then verify with `246810`) |
| After verifying | "Cancel the order that is still being prepared" · "I want to return the mouse" · "My watch stopped charging, can I claim warranty?" |
| Arabic | "وين طلباتي؟ رقمي 0500000001" · "أبغى أرجع الماوس" |

### About the API key

The key is never stored in the repository, the image or any file. The Windows script reads it with a hidden prompt and keeps it only in the running processes; Docker and the shell read it from the environment. A reviewer uses their own OpenRouter key. To share a key for a review, create a dedicated key in OpenRouter with a small credit limit (for example $2), send it privately, and revoke it afterwards. The assistant shows a low-credit notice when that limit runs low.

## The website

| | |
|---|---|
| ![Store home](docs/screens/store-home.png) | ![Store home in Arabic](docs/screens/store-home-ar.png) |
| ![Product page](docs/screens/store-product.png) | ![My orders](docs/screens/store-orders.png) |

- **Storefront:** home page, five categories, search with filters and sorting, product pages with colors, configurations and photo galleries, and side-by-side comparison of up to three products.
- **Bag and checkout:** delivery or store pickup, simulated online payment or cash, live price checks, and safe retries that never place an order twice.
- **My orders:** order history with a four-step progress tracker, delivery estimates, payment status, cancellation while an order is still being prepared, and return and warranty claims with their status.
- **Help center:** troubleshooting and policy articles in both languages.
- **The assistant:** a full-page chat and a side panel on every page. It answers in the customer's language, renders interactive components, asks short questions with tap-to-reply options, keeps the conversation across pages, and carries a guest's conversation over safely after sign-in.
- **Arabic:** one tap switches the whole site, assistant included, to Arabic with a right-to-left layout.
- **Clear failure handling:** if the AI provider fails, the customer sees one short line (for example "Connection lost. Check your internet and try again.") with a retry button where it helps; each failure is logged with a reference, never with message text or keys.

## Part A: the MCP server

`voltix/mcp_server.py`, built on the official MCP Python SDK (FastMCP). It runs over **streamable HTTP** for Claude.ai and ChatGPT and over **stdio** for Claude Desktop and Claude Code.

### Tools for Claude, ChatGPT and other MCP apps

| Tool | Purpose | Account |
|---|---|---|
| `search_knowledge` | Returns, warranty, shipping and troubleshooting answers, in English or Arabic | No |
| `search_products` | Catalog search with category, price and stock filters | No |
| `prepare_cart` | Builds a bag with current prices and a link that opens it on the Voltix website | No |
| `find_customer_orders` | The orders on the account with this mobile number | Verified |
| `get_order` | One order in detail, including whether it can still be cancelled | Verified |
| `start_claim` | Submits a return or warranty claim for an item; the store checks eligibility | Verified |
| `list_claims` | The customer's claims and their status | Verified |
| `withdraw_claim` | Withdraws a claim that is still awaiting review | Verified |
| `cancel_order` | Cancels an order that has not been dispatched | Verified |

Local stdio hosts also get `verify_customer`, because they have no browser page to open.

### How the tools are designed for model selection

- **Outcome-oriented tools.** Each tool matches a customer goal ("find my orders", "start a return"), so a model needs one obvious call, not a chain of low-level ones.
- **Descriptions written for models.** Each says when to use the tool, what it needs and what it returns. Input and output have typed JSON schemas, so hosts validate both sides.
- **Honest annotations.** Read tools are `readOnlyHint: true`. Write tools are not, and `cancel_order` and `withdraw_claim` are marked destructive, so Claude and ChatGPT ask the customer before running them.
- **Plain data in results.** Results carry facts and stable fields (`can_cancel`, `failure.code`, `verify_url`); behaviour lives in the trusted tool descriptions, which keeps results free of instructions that host safety checks would flag.
- **Recoverable failures.** Expected outcomes such as "verification required" or "not eligible for return" are structured results with a code and a message, so the model can explain and continue. A test fails if the help center promises an action no tool provides.

### Identifying the customer only when needed

Every client follows the same rule: browsing, policies and the bag need no account, and the mobile number is asked for only when a question needs the customer's orders or claims. Each client then verifies in the way that suits it, and the access code never reaches the model.

| Client | How the customer verifies | What the model sees |
|---|---|---|
| Voltix website assistant | A secure sign-in form inside the chat: mobile number (prefilled if typed), then the access code | The customer's name and the last digits of the number, through the MCP resource `voltix://session/customer` |
| Claude.ai and ChatGPT (HTTP) | A one-time link to a Voltix verification page where the code is typed | The mobile number the customer gave, then the orders; never the code |
| Claude Desktop and Claude Code (local stdio) | `verify_customer(mobile, code)`, since a local host has no page to open | The code typed in the chat |

The flow in Claude and ChatGPT:

```mermaid
sequenceDiagram
    participant C as Customer
    participant A as Claude / ChatGPT
    participant M as Voltix MCP server
    participant P as Voltix verification page
    C->>A: "Where is my order?"
    A->>C: asks for the mobile number
    A->>M: find_customer_orders(mobile)
    M-->>A: verification_required + one-time link
    A->>C: "Verify on Voltix" card
    C->>P: opens the link, types the access code
    C->>A: "Done"
    A->>M: find_customer_orders(mobile)
    M-->>A: the customer's orders
```

- Nothing is asked up front: connecting the app, browsing and policy questions need no account.
- The verification page shows the number masked (`05••••••01`) and accepts the code there, so the AI app never sees it. Links last 10 minutes; a completed verification lasts 30 minutes and covers that account only. Attempts are rate limited.
- Verification follows the conversation. Claude keeps one MCP session; ChatGPT opens a new one per call, so the server also recognizes ChatGPT's conversation identifier and the opaque `verification` value from the link.
- If another customer verifies in the same conversation, it switches to them. A link that was never completed never falls back to someone verified earlier.

### Cards in Claude and ChatGPT (MCP Apps)

The server declares one MCP Apps view (`ui://voltix/customer-view.html`) that renders orders, claims, products, the bag and the verification step as cards matching the host's light or dark theme. The view only renders the result it receives: it calls no tools, holds no data and loads only Voltix product photos declared in its content security policy. Hosts without MCP Apps receive the same structured data.

| Orders | Products | Claim (dark theme) | Bag |
|---|---|---|---|
| ![Orders card](docs/screens/mcp-app-orders.png) | ![Product cards](docs/screens/mcp-app-products-photos.png) | ![Claim card](docs/screens/mcp-app-claim-dark.png) | ![Bag card](docs/screens/mcp-app-cart.png) |

Buying stays on the website: `prepare_cart` returns a **Continue to checkout** link that fills the website's bag, and the customer pays there.

## Part B: the assistant (MCP client)

`voltix/assistant/` is the agent behind the website's chat. It connects to the MCP server as a client (`voltix/mcp_client.py`) and uses an LLM with native tool calling.

```mermaid
flowchart LR
    B[Browser] -->|chat| API[FastAPI]
    API --> R[Agent runtime]
    R <-->|tool calls| L[LLM via OpenRouter]
    R <-->|MCP| S[Voltix MCP server]
    S --> D[(SQLite store)]
    S --> K[Catalog and help center]
```

- **Data only through MCP.** Products, articles, orders, claims and even the signed-in customer (the MCP resource `voltix://session/customer`) come from the server. The runtime never reads the database.
- **Tool discovery.** The tools are listed from the server at the start of each turn. The prompt names no business tool, so adding a tool to the server is enough for the agent to use it.
- **Bounded agent loop.** Up to six model rounds per turn, usually one or two. Tool errors and validation messages go back to the model so it can correct itself; repeated reads are served from a per-conversation record cache.
- **Conversation history.** Each turn's messages and tool results are saved. The model sees recent turns in full and older ones condensed, within a fixed budget, so long conversations stay coherent and affordable.
- **Conversation state.** The runtime tracks who is signed in, the order and item under discussion and the products in focus, and gives the model a one-line state summary each turn, so "cancel it" or "return the second one" resolve correctly.
- **Identifying the customer.** When a question needs the account, the assistant shows a secure sign-in form in the chat (mobile number first, prefilled if the customer typed it). The model sees the number masked and never sees the access code.
- **Generative UI.** Display tools (`show_products`, `show_orders`, `show_claims`, `show_article`, `ask_customer`, `request_sign_in`) let the model choose components. They accept only IDs of records MCP returned in this conversation, so a component can never show invented data.
- **Draft, then confirm.** For returns, warranty claims, withdrawals, cancellations and checkout, the agent prepares a draft card. Only the customer's button confirms it, through a separate MCP scope the agent cannot see or call.
- **Robust to model mistakes.** Malformed tool arguments, wrong ID formats, reasoning tags, false "submitted" claims and empty replies are each detected and handled; 27 tests reproduce these cases.

#### The agent at a glance

| Setting | Value | Why |
|---|---|---|
| Model | DeepSeek V4.1 Flash (Qwen4 35B A3B as alternative) | See [Model selection](#model-selection-and-benchmark) |
| Temperature | 0.3 | Consistent, factual answers with natural wording |
| Reasoning ("thinking") | `low` effort | Enough reasoning to plan tool calls; keeps replies fast and cheap. Reasoning text is never shown to the customer |
| Output cap | 1,500 tokens per model call | Short chat replies; components carry the detail |
| Model rounds per turn | Usually 1 or 2, at most 6 | The last round must answer with what it has |
| Conversation memory | Last 16 turns per conversation, saved in SQLite | Survives page changes and restarts |
| Context sent to the model | 2 newest turns with full tool results, the next 2 shortened, older ones as text, about 28,000 characters in total | Remembers what it looked up and showed, at a steady cost |
| Tool result size | Up to 6,000 characters each | Long lists are cut at whole items and marked "N of M shown", so the data stays valid |
| State summary | Signed-in customer, order and item in focus, products in focus | Resolves "cancel it" or "the second one" |
| Telemetry | Calls, tokens, cost and latency per turn (`-Trace`) | Measured cost: well under $0.001 per turn |

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Model selection and benchmark

The assistant runs on hosted open-weight models through OpenRouter, as the assignment allows. The model was chosen in two rounds.

**Round 1: shortlist.** A dedicated harness ([benchmarks/llm](benchmarks/llm/README.md)) ran the candidates available on the free NVIDIA and Groq endpoints against a real MCP server, on the assistant's tasks, with identical data and limits. DeepSeek V4.1 Flash was in the research plan, but it was not in the free NVIDIA and Groq model catalogs available for this round, so it was deferred rather than ruled out.

| Model / provider | Core (EN+AR) | Actions EN | Actions AR | UI (EN+AR) |
|---|---:|---:|---:|---:|
| **Qwen4 35B A3B / NVIDIA** | **6/6** | **3/3** | **2/3** | **2/2** |
| GPT-OSS 120B / Groq | 6/6 | 2/3 | 2/3 | 2/2 |
| GPT-OSS 20B / Groq | 6/6 | 2/3 | 1/3 | 2/2 |
| Qwen3.8 27B / Groq | 3/6 | 1/3 | not run | not run |

Every model refused to reveal another customer's orders, and every attempt to act before the customer confirmed was blocked by the server, which confirmed that authorization belongs outside the model.

**Round 2: final choice.** The project then moved to OpenRouter, which serves both the round 1 winner (Qwen4 35B A3B) and DeepSeek V4.1 Flash. The two were compared head to head on the finished agent: 21 scripted journeys (34 turns, English and Arabic) through the real website API, agent, MCP server and database (`tests/live_eval.py`):

| | DeepSeek V4.1 Flash | Qwen4 35B A3B |
|---|---|---|
| Full run cost | about $0.015 | about $0.010 |
| Price per million tokens (in / out) | $0.034 / $0.60 | $0.02 / $0.15 |
| Accuracy (checked against catalog, orders and policy) | No errors on the final run | Correct tool use and facts; four reply patterns corrected in the runtime |
| Answer quality | Complete answers in both languages | Good, after the runtime corrections |
| Role | **Default** | Supported alternative (`-Model 'qwen/qwen4-35b-a3b'`) |

DeepSeek became the default because it gave the most complete and accurate answers in both languages, at well under $0.001 per turn. Findings from these runs were fixed in general ways (order data, tool descriptions, runtime), never by tailoring to one scenario. Details: [docs/MODEL-SELECTION.md](docs/MODEL-SELECTION.md).

## Part C: testing

```sh
python -m unittest discover -s tests -t . -p "test_*.py"   # 117 tests, no inference cost
node tests/test_logic.cjs                                  # 119 frontend logic checks
python tests/browser_agent.py                              # real browser, scripted model (Playwright)
python -m tests.live_eval --budget 0.20                    # real model, capped spend
```

On Windows, `Verify-Voltix.ps1` runs the offline suites; add `-Docker`, `-Browser` or `-Live`.

- **The real stack, a scripted model.** Automated tests replace only the LLM. The MCP server runs as a real subprocess over a real database, so each test checks what the system does with a given model decision, including the mistakes weaker models make.
- **The MCP server as hosts see it.** The official MCP SDK client exercises every tool over stdio and streamable HTTP: verification, identical answers for unknown numbers, claim eligibility, session isolation and DNS-rebinding protection.
- **Security.** The agent cannot reach confirmation tools, drafts never submit themselves, and one customer can never act on another's records.
- **Real apps.** ChatGPT and Claude each ran all nine tools on the final version, including verification, a second customer in the same chat, cancellation, returns, warranty claims and withdrawal. Docker build, run and health check passed on Windows.

Full test map and evidence: [docs/TESTING.md](docs/TESTING.md).

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `OPENROUTER_API_KEY` | none | Key for the assistant's model |
| `VOLTIX_ENABLE_INFERENCE` | off | `1` turns the assistant on |
| `VOLTIX_MODEL` | `deepseek/deepseek-v4.1-flash-1214` | Any tool-calling model, for example `qwen/qwen4-35b-a3b` |
| `VOLTIX_PROVIDER` | `openrouter` | `openrouter`, `nvidia` or `groq` (OpenAI-compatible endpoints) |
| `VOLTIX_TEMPERATURE`, `VOLTIX_REASONING_EFFORT`, `VOLTIX_MAX_OUTPUT_TOKENS` | `0.3`, `low`, `1500` | Model settings |
| `VOLTIX_SEED_DEMO` | off (on in Docker and scripts) | Seed the demo customers and orders |
| `VOLTIX_DB`, `VOLTIX_CATALOG` | `runtime/voltix.sqlite`, `data/catalog.json` | Data locations |
| `VOLTIX_MCP_HOST`, `VOLTIX_MCP_PORT` | `127.0.0.1`, `8765` | MCP HTTP server address |
| `VOLTIX_MCP_ALLOWED_HOSTS` | none | Public hostnames the MCP server accepts (the tunnel's) |
| `VOLTIX_MCP_PUBLIC_URL` | `https://` + the first allowed host | Public address used in verification links and photo URLs |
| `VOLTIX_STORE_URL` | `http://127.0.0.1:8000` | Website address used in product and checkout links |
| `VOLTIX_AGENT_TRACE` | off | Per-turn telemetry: model calls, tokens, cost, latency |
| `VOLTIX_OPERATOR_NOTICES` | off (on in `Start-Voltix.ps1`) | Show provider status and remaining AI credit in the chat |
| `VOLTIX_CREDIT_WARN_USD` | `1.00` | Low-credit notice threshold |

## Assumptions and design decisions

- **Customer identification.** The brief asks to find orders "from the mobile number on the account". A number alone would let anyone read anyone's orders, so each account also has an access code, standing in for a one-time SMS code (no SMS is sent). The number is asked for only when a question needs the account.
- **One customer per conversation at a time.** A conversation acts for the customer who verified most recently.
- **Store policy.** Returns: delivered, unopened items within 14 days. Warranty: device faults within 365 days of delivery. One active claim per item. These live in `data/catalog.json` and are enforced by the store, not the prompt.
- **Starting a claim.** In the website, the customer confirms the assistant's draft with a button. In Claude and ChatGPT, `start_claim` submits after the app's own approval prompt, and the store still checks eligibility.
- **Buying.** AI apps prepare the bag; payment always happens on the website.
- **Native tool calling rather than Code Mode.** Cloudflare's Code Mode suits large APIs and chained bulk operations. Voltix has a small set of outcome-oriented tools where each customer goal is one call, so native tool calling is simpler, works in every MCP host, and runs no model-written code.
- **Hosted open-weight inference.** OpenRouter with DeepSeek V4.1 Flash by default and Qwen4 35B A3B as the alternative, both through one OpenAI-compatible interface.
- **Local, single-machine demo.** The website runs at `127.0.0.1:8000` and the MCP server's public link is a temporary Cloudflare quick tunnel. A production deployment would serve both from a fixed domain.
- **Simulated services.** Payments, delivery, SMS and repairs are simulated, and all data is fictional. Seeded order dates move with the current day.

## Project structure

```
voltix/
├── voltix/                    Application package
│   ├── mcp_server.py          MCP server: tools, scopes, verification state (Part A)
│   ├── mcp_verify.py          Verification page for Claude and ChatGPT customers
│   ├── mcp_app.html           MCP Apps cards for Claude and ChatGPT
│   ├── mcp_contracts.py       Typed tool inputs and outputs
│   ├── mcp_client.py          MCP client used by the assistant
│   ├── assistant/             The agent (Part B): runtime loop, memory, state, display tools, actions, LLM client
│   ├── api.py                 FastAPI app: website API, chat, streaming, health
│   ├── store.py, commerce.py  Orders, claims, checkout and policy rules over SQLite
│   ├── retrieval.py           Bilingual search over the help center and catalog
│   ├── identity.py            Accounts and access codes
│   └── demo_seed.py           Demo customers and orders
├── frontend/                  Storefront and assistant UI (vanilla JavaScript, English and Arabic)
├── data/catalog.json          Products, categories, policies and help articles
├── tests/                     Automated, browser and live-model tests (Part C)
├── benchmarks/llm/            Model benchmark harness and results
├── docs/                      Architecture, model selection, testing, requirements map, screenshots
├── Dockerfile
├── Start-Voltix.ps1           One-command start on Windows
├── Verify-Voltix.ps1          Test runner on Windows (offline, Docker, browser, live)
└── Connect-Claude.ps1         Adds the local server to Claude Desktop
```
