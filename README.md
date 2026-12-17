# Voltix — Storefront foundation 0.1

A fictional electronics store with an intelligent MCP-based customer-support experience as its target product. This is the first end-to-end **catalog** slice, not a finished store or a connected AI agent.

## Run locally (Windows)

Python 3.11–3.13 recommended (tested here on 3.13.5; Python 3.15 has not been tested). Extract the ZIP and open PowerShell in the `voltix` folder:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Start-Voltix.ps1
```

The launcher creates `.venv`, installs pinned direct dependencies and starts the server on `127.0.0.1:8000`. It needs package-index access on first setup. No API keys, Node.js, payments or model requests are required. Visit http://127.0.0.1:8000. Ctrl+C stops it. If the user only has a Python release with unavailable dependency wheels, install Python 3.13 and create the virtual environment with `py -3.13 -m venv .venv` before launching. Windows launcher not executed here.

Manual Linux/macOS run:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## What works

- Home: featured product and category navigation; data-driven featured list.
- Catalog: combined category/brand/search filters, empty state and product detail navigation.
- Product detail: product info, sample prices, manufacturer link, related category products and 404.
- SQLite catalog with seven real product names across three brands and five categories. All prices are fictional demo values. Manufacturer links are sources for product identities; no exact variant or live inventory is represented.
- Same catalog query layer for HTML and JSON API (`/api/catalog`, `/api/products/{slug}`), plus `/health`.
- Responsive styles and reduced-motion support implemented; visual rendering and accessibility certification pending.

## Data and design

`app/seed/catalog.json` is the one-time sample dataset. `app/schema.sql` defines the schema; `app/db.py` bootstraps SQLite. The default database is `data/catalog.sqlite3` (ignored by Git); override using `VOLTIX_DB`. Seed initialization is idempotent and preserves edits; changing the seed JSON does not rewrite an existing database. For a fresh demo use a different database path, not destructive reset. Additional products/categories can be inserted into the database without changing queries/templates. CSS artwork is original, illustrative and intentionally temporary: manufacturer photo assets could not be downloaded here, and asset usage rights have not been reviewed. No checkout, cart, support chat or customer account UI is presented as functional. No actual commerce operations occur.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
```

See `evidence/` for actual test output. Three local integration tests cover all product detail routes/API records, filtering, empty/404 state, SQL parameterization and HTML escaping, request length validation, dynamic catalog updates and non-destructive startup. A real local Uvicorn health HTTP request succeeded. Chromium refused local navigation due to environment administrator URL policy; visual viewport, browser interaction, motion, keyboard and screen reader tests are not verified. Docker is unavailable in this environment and its build/run is unverified. No live LLM call or MCP integration belongs to this slice.

## Docker (recipe supplied, not yet executed)

```sh
docker build -t voltix:0.1 .
docker run --rm -p 127.0.0.1:8000:8000 -v voltix-data:/data voltix:0.1
```

A named volume keeps data across restarts. Direct dependencies are pinned, transitive lockfile and image digest remain future work.

## Architecture and progress

- `app/`: first catalog slice (HTML, JSON endpoints, catalog queries and seed).
- `docs/ADR-001-model-selection.md`: accepted provisional Qwen4 decision based on actual user-run benchmark evidence.
- `docs/ADR-002-first-vertical-slice.md`: stack and boundaries, next order-tracking slice.
- `benchmarks/llm/`: archived v0.7 source and historical offline evidence. This is a separate experimental harness; historical ADR/README statements describe their respective old versions. It is not the product runtime. The current ADR supersedes its model selection status.
- `tests/`: integration tests.

The next slice connects order lookup to a real MCP server and a stateful agent, then knowledge and returns/warranty. No production identity, public MCP endpoint, external client interoperability, or finished Generative UI is claimed. ChatGPT/Claude instructions will be provided and verified with the actual product MCP transport; the benchmark is not that integration.
