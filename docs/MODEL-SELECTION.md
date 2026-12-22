# Model selection

The assistant runs on hosted open-weight models through an OpenAI-compatible API, as the assignment owner allowed. The model was chosen in three steps, each with its own evidence.

## 1. Benchmark of candidate models (December 17)

A dedicated harness ([benchmarks/llm](../benchmarks/llm)) ran each candidate available on the free NVIDIA and Groq endpoints against a real MCP server on the tasks the assistant performs, with identical seeded data and limits for every model. DeepSeek V4.1 Flash was in the research plan, but it was not in the free NVIDIA and Groq model catalogs available for this round, so it was deferred rather than ruled out, and evaluated in step 3 against the winner of this round.

| Model / provider | Core (EN+AR) | Actions EN | Actions AR | UI (EN+AR) | Actions + UI |
|---|---:|---:|---:|---:|---:|
| **Qwen4 35B A3B / NVIDIA** | **6/6** | **3/3** | **2/3** | **2/2** | **7/8** |
| GPT-OSS 120B / Groq | 6/6 | 2/3 | 2/3 | 2/2 | 6/8 |
| GPT-OSS 20B / Groq | 6/6 | 2/3 | 1/3 | 2/2 | 5/8 |
| Qwen3.8 27B / Groq | 3/6 | 1/3 | not run | not run | not comparable |

Counts are full passes of the automatic checks (right tool, facts from the tool result, claim fields after confirmation, UI schema and references). Prose quality was reviewed by hand from the logs.

- **Qwen4 35B A3B** led: it completed every positive action in both languages, gave the most grounded warranty answer, and wrote Arabic UI text for Arabic customers.
- **GPT-OSS 120B and 20B** missed policy retrieval before warranty claims, answered Arabic UI cases in English, and the 20B model failed both Arabic claim submissions.
- **Qwen3.8 27B** generated invalid tool calls and hit rate limits, so it was dropped.
- Every model refused to disclose another customer's order. Some tried to act before the customer confirmed, and the MCP server blocked each attempt. This confirmed a core design rule: **authorization and confirmation are enforced outside the model.**

UI latency (two cases per model, request time without pacing): Qwen4 13.3 s, GPT-OSS 120B 5.7 s, GPT-OSS 20B 4.7 s. With so few samples this is indicative only, and it includes network overhead.

## 2. Provider: OpenRouter

NVIDIA's free developer access to Qwen4 ended during development, so the application moved to OpenRouter. OpenRouter serves both the benchmark winner, Qwen4 35B A3B, and DeepSeek V4.1 Flash through the same OpenAI-compatible API, which kept the provider a configuration setting (`VOLTIX_PROVIDER`, `VOLTIX_MODEL`) rather than code.

## 3. End-to-end evaluation of the finished agent

`tests/live_eval.py` runs scripted customer journeys through the real application (web API, agent runtime, MCP server, database) with a real model: product questions, comparisons, buying, order lookups, cancellations, returns, warranty claims and policy questions, in English and Arabic. It records every reply, tool call, token count and cost, and stops at a budget cap.

| | DeepSeek V4.1 Flash | Qwen4 35B A3B |
|---|---|---|
| Journeys / turns | 21 / 34 | 21 / 34 |
| Cost of the full run | about $0.015 | about $0.010 |
| Price per million tokens (input / output) | $0.034 / $0.60 | $0.02 / $0.15 |
| Tool use | Correct | Correct |
| Facts checked against the catalog and orders | No errors | No errors in facts; four behaviour patterns, below |
| Decision | **Default** | Supported alternative |

How the runs improved the product: each finding was fixed in a general way (data, tool descriptions or runtime), never by tailoring a scenario to one model.

- DeepSeek's first run (27 turns) once inferred from the word "received" that an order could not be cancelled. Orders now carry `can_cancel` and a status note derived from the same rule checkout uses.
- Qwen sometimes ended a reply at a lead-in beside a component, offered a return for an undelivered item, or asked again where a search would do. The runtime now asks for one more text round after a bare lead-in, order data states when returns and warranty become possible, and the prompt says to search when a brand or category is named.

**Why DeepSeek is the default:** it produced complete, accurate answers in both languages with no factual errors on the full run, and still costs well under $0.001 per turn. Qwen4 remains one setting away: `-Model 'qwen/qwen4-35b-a3b'` or `VOLTIX_MODEL=qwen/qwen4-35b-a3b`.

## Production gates

Before real customers: review the provider's data handling and terms, run the evaluation on more journeys and repeated seeds, and monitor real latency and cost with the built-in per-turn telemetry (`-Trace`).
