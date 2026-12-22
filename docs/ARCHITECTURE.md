# Architecture

Voltix is a simulated electronics store with a conversational assistant. The assistant is an MCP client: every business fact and every business operation goes through the Voltix MCP server. The same server also serves Claude and ChatGPT directly.

## Components

```mermaid
flowchart LR
    B[Browser storefront<br/>frontend/app.js] -->|/api/chat/stream| A[FastAPI app<br/>voltix/api.py]
    A --> R[Agent runtime<br/>voltix/assistant/runtime.py]
    R -->|chat completions + tools| L[LLM via OpenRouter<br/>DeepSeek V4.1 Flash or Qwen4 35B A3B]
    R -->|MCP stdio, agent scope| M[Voltix MCP server<br/>voltix/mcp_server.py]
    M --> S[(SQLite store<br/>customers, orders, claims, drafts)]
    M --> C[(catalog.json<br/>products, policies, help articles)]
    B -->|confirm button| A
    A -->|MCP stdio, confirm scope| M
    X[Claude / ChatGPT] -->|MCP streamable HTTP via tunnel,<br/>or stdio for Claude Desktop| M
    X -.->|customer opens the one-time link| V[Verification page<br/>voltix/mcp_verify.py]
    V --> M
```

| Module | Responsibility |
|---|---|
| `voltix/assistant/runtime.py` | The agent loop: build context, call the model, run tool calls, assemble the reply. |
| `voltix/assistant/prompt.py` | System prompt. Behaviour only; no business rules or tool names. |
| `voltix/assistant/memory.py` | Replays saved turns to the model, newest in most detail. |
| `voltix/assistant/records.py` | Per-conversation cache of MCP records, and compact single-language views for the model. |
| `voltix/assistant/ui.py` | Display tools the model calls to put components on screen. |
| `voltix/assistant/actions.py` | Trusted review forms built from draft-tool results. |
| `voltix/assistant/llm.py` | OpenAI-compatible client for OpenRouter, NVIDIA or Groq. |
| `voltix/assistant/trace.py` | Per-turn telemetry: calls, tokens, cost, latency. |
| `voltix/mcp_server.py` | MCP tools in three scopes: customer (Claude, ChatGPT and other hosts: catalog, help, bag, and verified orders and claims), agent (the web assistant, with the signed-in session read through an MCP resource) and confirm (web UI buttons only). |
| `voltix/mcp_verify.py` | One-time verification links: the customer types the access code on a Voltix page, never in the AI chat. |
| `voltix/mcp_app.html` | MCP Apps view that renders orders, claims, products and the bag as cards inside Claude and ChatGPT. |
| `voltix/store.py`, `commerce.py`, `lifecycle.py` | Business rules, eligibility, drafts, confirmation, idempotency. |

## One turn

```mermaid
sequenceDiagram
    participant C as Customer
    participant R as Runtime
    participant L as Model
    participant M as MCP server
    C->>R: message
    R->>R: system prompt + remembered turns + message
    R->>M: list_tools (scope follows the session)
    loop at most 6 rounds
        R->>L: messages + MCP tools + display tools
        alt tool calls
            L-->>R: e.g. search_products, show_products
            R->>M: MCP call
            M-->>R: structured result (records cached)
            R-->>L: compact result, or a display error to fix
        else text
            L-->>R: reply
        end
    end
    R->>C: reply text + components (+ review form if a draft was prepared)
```

Rules the loop applies:

- **Plain replies.** The model replies in plain text. Components come from tool calls, not from JSON inside the reply.
- **Early finish.** If the model writes its reply in the same response as display calls that all succeed, the turn ends there. Most turns take one or two model calls.
- **Bounded.** On the sixth round the model is called with `tool_choice: none`, so it must answer with what it has.
- **No silent repeats.** An identical read call in the same turn is answered from the earlier result without another MCP call.
- **Errors go back to the model.** MCP validation messages and display-tool errors are returned as the tool result, so the model can correct the call in the same turn. Nothing is dropped silently.
- **Honest failure.** If the model returns nothing, the customer sees a short "couldn't finish" message with status `unavailable`. A model reply is never replaced by a generic string.

## Conversation state

Each conversation (one per customer, or one per guest cookie) stores:

- `turns`: the last 16 turns. Each saved turn holds the customer's message, the model's tool calls with compact results, and the model's actual reply. Trusted UI events (claim submitted, draft discarded, sign-in) are saved as event turns.
- `visible`: what the browser shows, including components, for history and paging.
- `state.records`: every MCP record seen in the conversation, keyed by ID (products, orders, articles, claims).

When building the next request, `memory.context_messages` replays the two newest turns with full tool results, the next two with shortened results, and older turns as text, within about 28,000 characters. The model therefore remembers what it looked up and what it showed, and refers to products or orders by ID without searching again.

When a guest signs in mid-conversation, the guest's turns and public records (products, articles) carry over to the account, followed by a sign-in event, and the interrupted request is replayed once.

## Generative UI

The model has six display tools. They take IDs, never values:

| Tool | Renders | Data source |
|---|---|---|
| `show_products` style `cards` / `compare` / `configure` | Product cards, comparison table, purchase configurator | Cached catalog records |
| `show_orders` (verified only) | Order cards or delivery timeline | Cached order records |
| `show_claims` (verified only) | Return/warranty status cards | Cached claim records |
| `show_article` | Expandable help article | Cached knowledge records |
| `ask_customer` | Tappable question card: single, multiple, range or text | Model-written labels (non-binding) |
| `request_sign_in` (guests only) | Secure sign-in or registration form | Application |

The browser renders these with the existing components in `frontend/app.js`. An ID the conversation has not retrieved through MCP is rejected with the list of known IDs. Question cards allow 2 to 8 options and reject requests for contact details, links or codes. Tapping an option fills the customer's reply box; it never sends or authorises anything by itself.

## Sensitive actions

```mermaid
flowchart LR
    I[Customer asks] --> D[Model calls a prepare_ tool]
    D --> P[MCP creates a draft<br/>bound to customer, 10 min expiry]
    P --> F[Application renders the review form<br/>from the draft result]
    F -->|customer presses Confirm| E[/api/.../confirm/]
    E --> Q[Separate MCP confirm scope<br/>rechecks owner, expiry, eligibility]
    Q --> O[(Recorded once, idempotent)]
```

- Draft tools are marked in MCP metadata (`voltix.action: draft`). Their results become review forms rendered by the application, not by the model.
- Confirm tools exist only in a separate MCP scope that the agent never connects to. The agent cannot discover or call them; asking for `confirm_claim` returns "no tool named confirm_claim".
- Confirmation endpoints require the signed-in session that owns the draft; a draft from one customer cannot be confirmed by another.
- If an item already has a submitted claim, `prepare_claim` returns the failure code `existing_claim` with the claim ID and submission date. It never returns the old claim as if it were a new result.
- The customer's confirmation is written into the conversation as an event, so the next turn knows it happened.

## Customers in Claude and ChatGPT

Outside AI apps get the customer scope: nine tools over HTTP (and `verify_customer` for local stdio hosts).

```mermaid
sequenceDiagram
    participant U as Customer
    participant H as Claude / ChatGPT
    participant M as MCP server
    participant V as Verification page
    U->>H: "Where is my order?"
    H->>U: asks for the mobile number
    H->>M: find_customer_orders(mobile)
    M-->>H: verification_required + one-time link (same answer for unknown numbers)
    H->>U: "Verify on Voltix" card
    U->>V: opens the link, types the access code
    V->>M: grant for this customer (30 minutes)
    U->>H: "Done"
    H->>M: find_customer_orders(mobile, verification)
    M-->>H: orders (compact view, can_cancel)
```

- **Verification follows the conversation.** Claude keeps one MCP session, so the grant lives on the session. ChatGPT opens a new session for each call, so the grant also follows its conversation id (`_meta["openai/session"]`) and the `verification` value the model passes back. Either is enough; neither is set by the model alone.
- **One customer at a time.** A completed verification switches the conversation to that customer. A link that was never completed never falls back to someone verified earlier.
- **Results are data, not instructions.** Tool results carry fields such as `verify_url` and `verification`; what to do with them is in the tool descriptions, which hosts trust.
- **Write tools are annotated honestly.** `start_claim`, `cancel_order` and `withdraw_claim` are not read-only, and cancellation and withdrawal are marked destructive, so the host asks the customer before each one. The store still checks ownership and eligibility.
- **Buying stays on the website.** `prepare_cart` returns current prices and a link that fills the website's bag; the customer checks out there.

## Adding a capability

- **New business tool:** add it to `voltix/mcp_server.py` with a clear description and schema. The agent discovers it on the next turn; no prompt or runtime change is needed. If it prepares an action, add `action_meta(...)` and a trusted confirm path.
- **New product, category or policy:** edit `data/catalog.json`. Policies and help articles are retrieved through `search_knowledge`.
- **New component:** add a renderer in `frontend/app.js` and a display tool in `voltix/assistant/ui.py` that resolves IDs from `Records`.
- **Different model or provider:** set `VOLTIX_PROVIDER`, `VOLTIX_MODEL`, `VOLTIX_TEMPERATURE` and `VOLTIX_REASONING_EFFORT`. Anything with the `ChatModel.complete` signature can replace the client.
