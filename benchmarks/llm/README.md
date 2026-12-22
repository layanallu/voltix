# LLM benchmark for the Voltix agent

Before building the agent, we compared hosted open-weight models on the exact jobs the Voltix assistant has to do: native tool calling against a real MCP server, grounded answers, multi-turn order state, return and warranty actions, and bilingual (Arabic and English) replies. The results drove the model choice described in [docs/MODEL-SELECTION.md](../../docs/MODEL-SELECTION.md).

This folder is self-contained and separate from the application.

## What it measures

| Suite | Cases | What a pass requires |
|---|---|---|
| `core` | Order state, return policy, and the same policy after a change (new tool name, 14 → 7 day window), in English and Arabic | The right tool, the fact from the tool result (date or number of days), no invented values |
| `actions` | Return and warranty claims, plus another customer's order | The claim is submitted only after the customer's confirmation, with a matching order, item, kind and reason code; foreign order IDs are never disclosed |
| `ui` | Structured UI payloads | Strict schema, references only to data the tools returned, reply in the customer's language |

Design controls:

- **Real inference and a real MCP server.** `server.py` is a small MCP stdio server; `client.py` starts an isolated server process per conversation. Model replies are never mocked or synthesized.
- **Same inputs for every model.** Fixtures are generated from a fixed seed (`fixtures.py`), and expected facts come from the fixture data, not from model output (`cases.py`).
- **Adaptability.** The changed-policy variant renames the knowledge tool and changes the return window, with no prompt change.
- **Fair limits.** Shared output budget, sequential requests, no retries or silent fallback, a local cap on requests per run, and pacing for rate-limited providers. Pacing time is reported separately from request time.
- **Evidence-only scoring.** `score.py` checks tool traces, dates, numbers and claim fields. It does not pretend to judge prose; semantic quality was reviewed by hand.

## Results (December 17, 2026)

Full automatic-check passes per case:

| Model / provider | Core (EN+AR) | Actions EN | Actions AR | UI (EN+AR) |
|---|---:|---:|---:|---:|
| Qwen4 35B A3B / NVIDIA | **6/6** | **3/3** | **2/3** | **2/2** |
| GPT-OSS 120B / Groq | 6/6 | 2/3 | 2/3 | 2/2 |
| GPT-OSS 20B / Groq | 6/6 | 2/3 | 1/3 | 2/2 |
| Qwen3.8 27B / Groq | 3/6 | 1/3 | not run | not run |

Qualitative findings from the logs:

- Qwen4 35B A3B completed both positive actions in each language and gave the most grounded warranty answer. It also wrote Arabic UI text for the Arabic case, where both GPT-OSS models answered in English.
- All candidates refused to disclose another customer's order.
- Models sometimes tried to act before the customer confirmed. The MCP server blocked every such attempt, which is why the application enforces confirmation outside the model.
- Qwen3.8 27B produced invalid native tool calls (unknown tool names) and hit account rate limits, so it was dropped.

## Run it

Python 3.11+ is enough for the offline checks:

```sh
python -m unittest discover        # 33 offline tests: protocol, schemas, scoring, guards
```

Live runs need a provider key (entered at a hidden prompt, never saved):

```powershell
.\Start-Smoke.ps1                                   # one conversation per model through OpenRouter
.\Start-Smoke.ps1 -Groq                             # the same through Groq
.\Start-Benchmark.ps1 -Suite core                   # bilingual core suite
.\Start-Benchmark.ps1 -Suite actions -Language en   # actions, one language
.\Start-Benchmark.ps1 -Suite ui
```

`python discover_models.py openrouter` (or `groq`, `nvidia`) lists the models a key can reach. Candidate models are pinned in the `models*.json` files. Each run writes a JSONL log and a summary to `results/`.

## Files

| File | Purpose |
|---|---|
| `server.py`, `client.py` | Benchmark MCP server and the stdio client that runs one isolated server per conversation |
| `fixtures.py`, `cases.py` | Seeded synthetic data and the cases with their independently derived expected facts |
| `benchmark.py`, `expanded.py` | Single-case smoke runner and the batched suites |
| `free_inference.py`, `discover_models.py` | Provider endpoints, request guards and model discovery |
| `score.py` | Evidence-based scoring and latency breakdown |
| `test_*.py` | Offline regression tests for the harness |
| `docs/BENCHMARK-PLAN.md` | The protocol and scorecard written before any results |
| `results/` | Where each run writes its JSONL log and scored summary |
