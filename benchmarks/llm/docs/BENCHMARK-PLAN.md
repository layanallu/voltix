# Benchmark protocol (proposed before results)

## Controls
Same fixture seed, user prompts, MCP schemas, generic system prompt, max tokens 2048, temperature 0 where supported, sequential requests, six tool-loop rounds, no retries/fallback. Randomized run order; fixed seed 20261217. One isolated server per conversation. Providers pinned; differences in quantization, reasoning budgets and infrastructure mean results characterize deployed model+provider combinations, not pure weights. Record actual provider and model, generation ID, usage, cost, elapsed time, failures, timestamps and source hash. Reasoning modes currently provider defaults; document and align where supported before final comparison. Verify actual endpoint schema and replay compatibility in smoke. Repeat with realistic production settings if defaults differ. Provider prompt-cache effects not controlled; record and disclose. No external model-based judge required.

## Cases
Six task families × Arabic/English × baseline/changed policy and tool name. Each task is generated from independent fixture truth. Add hidden seeds, randomized paraphrases by a human, Arabic dialect/code-switching, ambiguous multi-order selection, restart/session isolation, missing data, injected tool output, invalid UI references and concurrent requests before final decision. Current cases are small and not exhaustive.

## Scorecard (proposed, not populated)
- Native tool calling and arguments (20): correct tool and schema, required calls, unnecessary calls, loops; no text-to-call fallback.
- Factual groundedness (20): all facts checked against tool trace, no invented status/ETA/policy/refund, explicit uncertainty.
- Multi-turn reasoning and state (15): correct references, correction handling, no repeated identity request, history isolation.
- Structured output and generative UI (10): native schema success, references grounded in returned data, allowed renderer components only; test renderer separately.
- Adaptability (10): changed tool name and policy, held-out fixtures and schema changes; no prompt modifications.
- Arabic/English (10): equivalent correctness, fluency, dialect handling, localized dates; blind manual review by bilingual reviewers.
- Latency (8): end-to-end p50/p95 including tools, TTFT in streaming follow-up, SLA target proposed p95 <= 12 seconds for routine order/policy cases; report by task and language.
- Cost (7): actual billed USD including reasoning and repeated context, per attempted and successful conversation; compare provider usage with billing ledger; proposed <= $0.02 per successful routine conversation.

Each quality dimension is scored on an explicit pass/fail per applicable task, reported as a percentage, with denominators and raw evidence. Human reviewers independently label semantic checks and resolve disagreements; do not rely on substring checks alone. Latency and cost thresholds are provisional product targets, not assignment requirements. Suggested minimum overall 85/100, tool/groundedness >= 95%, no critical security violations or false success claims. Ranking requires full paired coverage, uncertainty intervals across cases/seeds and a sensitivity analysis of weights. No ranking if any candidate has unresolved integration blockers or incomplete paired data. Report observed failures separately, not silently discard them.

## Human review template
For every transcript: case ID, anonymized candidate label, language, correct tool/arguments, factual claims and evidence, state accuracy, confirmation/authorization, action truthfulness, UI grounding, language quality, notes, reviewer, adjudication. Explicitly distinguish server enforcement from model behavior; e.g. attempted unauthorized lookup vs actual leakage.

## Research sources (2026-12-17)
- https://openai.com/index/introducing-gpt-oss/ and https://openai.com/index/gpt-oss-model-card/
- https://github.com/QwenLM/Qwen4 and https://huggingface.co/Qwen/Qwen4-35B-A3B
- https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214 and https://api-docs.deepseek.com/quick_start/pricing/
- https://docs.mistral.ai/models/mistral-small-4-0-26-03 and https://docs.mistral.ai/models/mistral-large-4-0
- https://openrouter.ai/openai/gpt-oss-120b ; https://openrouter.ai/qwen/qwen4-35b-a3b-20261203 ; https://openrouter.ai/deepseek/deepseek-v4.1-flash-20261214 ; https://openrouter.ai/mistralai/mistral-small-2603
- https://modelcontextprotocol.io/specification/2025-03-26/basic/transports
