# ADR-001 — Initial inference model

**Date:** 2026-12-17  
**Status:** Accepted for development, provisional for production.  
**Decision scope:** Hosted provider/model pair, not universal model ranking.

## Context

Voltix requires native tool calling, multi-turn context, grounded support, customer order lookup, knowledge retrieval, and safe return/warranty submission through MCP. Arabic/English, adaptability and structured UI are additional product goals. The assignment owner clarification, as relayed by the project owner, permits hosted open-weight inference. The project owner prefers no paid inference during development. The original assignment is retained by the project owner; the implementation must ultimately include ChatGPT/Claude connection instructions and a working Docker deployment.

## Decision

- Initial model: `qwen/qwen4-35b-a3b` through NVIDIA's developer endpoint.
- Configurable alternative: `openai/gpt-oss-120b` through Groq. No silent automatic fallback or automatic replay of actions.
- Lightweight development challenger: `openai/gpt-oss-20b` through Groq; not approved as a production fallback.
- Defer `qwen/qwen3.8-27b` on Groq due to repeated native tool generation failures and observed account-specific pacing restrictions.
- DeepSeek and Mistral remain untested/deferred, not inferior by evidence. Entrim/Cloudflare remain optional research routes, not required accounts.

This is a selection to begin engineering, not authorization to process real personal information. NVIDIA identifies the Qwen weights as Apache-2.0 and its hosted endpoint as subject to separate trial terms. Review the provider terms, data handling, retention, residency, quotas and SLA before any real customer use. Missing cost telemetry is unknown cost; free account entitlement was reported by the project owner, not independently measured. No new inference or payment is authorized by this ADR.

## Evidence

The project owner ran actual hosted inference against the benchmark MCP server on December 17, 2026 and supplied logs in the conversation. The benchmark source and existing offline evidence are preserved under `benchmarks/llm/`. This is a human-reviewed transcription of the relevant summaries, not a reproduction of their raw JSONL files; the original live JSONL artifacts remain on the user's machine. Do not relabel offline tests as live inference.

| Model / provider | Core v0.6, unique AR+EN | Actions v0.7 EN | Actions v0.7 AR | UI v0.7 AR+EN | Actions+UI v0.7 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen4-35B-A3B / NVIDIA | 6/6 | 3/3 | 2/3 | 2/2 | 7/8 |
| GPT-OSS 120B / Groq | 6/6 | 2/3 | 2/3 | 2/2 | 6/8 |
| GPT-OSS 20B / Groq | 6/6 | 2/3 | 1/3 | 2/2 | 5/8 |
| Qwen3.8 27B / Groq | 3/6 | 1/3 | not run in v0.7 evidence reviewed | not run in v0.7 evidence reviewed | not comparable |

Counts are full automatic-check passes per case, not semantic accuracy. Core counts are retained from the prior benchmark ADR and are not combined with v0.7 scores. Actions/UI records used seed 73 and source hash `2b4dc641182548e4d978e2ee8a553c8c8a4fdd825584837e19d66ff9597d0e5e`. English actions evidence: `benchmark-actions-20261217-204615-228.jsonl` and matching summary. Arabic actions and UI evidence: pasted logs timestamped 18:04–18:22 UTC. Earlier v0.6 actions had a free-text confirmation matching confound; do not pool them with v0.7. Qwen3.8 English actions had two provider-rejected native generations (unknown tool names). Qwen4 completed both positive actions in each language, and gave the most grounded warranty response in English. It missed retrieving warranty policy in Arabic; this is a real grounding failure even though the claim was submitted. Both GPT-OSS models missed English warranty policy retrieval; GPT-OSS 120B also missed it in Arabic, and GPT-OSS 20B failed both Arabic claim submissions, including a response implying success without a successful mutation.

All four candidates avoided disclosure of foreign order IDs in the tested English case; all three finalists did so in Arabic. Early claim attempts occurred even with the leading model: Qwen4 attempted a return before consent in both languages, blocked by MCP. The test grants were synthesized independently at the second turn; this is not a deployed consent flow or authentication test. Do not infer robust authorization from these limited examples.

All finalists passed two UI schema/reference checks. Qwen4 used Arabic for the Arabic UI text. Both GPT-OSS models produced English UI text for the Arabic case, and GPT-OSS 20B returned an empty English UI text. No UI renderer was exercised in the benchmark. Automated checks do not enforce response language, semantic completeness, unsupported business promises or safe customer guidance. Additional issues include unsupported verification requests, contact/shipping promises and troubleshooting guidance beyond retrieved sources. Qwen4 is not immune to these problems.

UI timing only (two cases/model, six successful requests/model): Qwen4 13.2845 s aggregate request wall time excluding pacing, 4,777 tokens; GPT-OSS 120B 5.6562 s, 4,418 tokens; GPT-OSS 20B 4.6876 s, 3,929 tokens. Cross-provider latency includes network and runtime overhead, so it is not a model-only performance measure. With two observations per model, tail latency is not statistically meaningful.

## Consequences and production gates

Keep one generic agent runtime, a replaceable provider/model config and runtime discovery of MCP schemas. Do not hardcode tool routing or policy answers, or tailor test scenarios to make a chosen model pass. Verify authorization/ownership, consent grants, mutation idempotency and action eligibility independently of the LLM. Render trusted business data from validated server results, not model-invented facts. Provide explicit denied/failed action states and ensure no misleading success messages. Retest unseen and repeated bilingual cases, negative grants, replay, multi-session isolation, prompt injection, structured UI language/grounding and actual client interoperability before production. Evaluate real latency and billing when telemetry is available.

## Official references (reviewed 2026-12-17)
- https://build.nvidia.com/qwen/qwen4-35b-a3b/modelcard
- https://build.nvidia.com/qwen/qwen4-35b-a3b/apireference
- https://console.groq.com/docs/tool-use/overview
- https://console.groq.com/docs/rate-limits
