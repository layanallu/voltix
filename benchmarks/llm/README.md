# Voltix benchmark v0.5 — quota-aware pilot

## Run on Windows

Extract into a fresh directory, open PowerShell in `voltix-benchmark`, and run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Start-Pilot.ps1
```

Python 3.11+ and the already installed Groq and OpenAI SDKs are required. If missing, install with `python -m pip install groq==1.7.0 openai==3.72.0` (versions reported installed by the user, not independently installed here). Confirm that Groq is on Free tier and NVIDIA access is the free developer endpoint, without paid billing. Enter each key at its hidden prompt. Keys are process-local and cleared on exit. Do not add credits or share keys. Use `-GroqOnly` or `-NvidiaOnly` to isolate one provider if needed. Share the timestamped JSONL and summary files in results after checking for secrets.

## Scope and evidence

The user successfully retrieved both providers' catalogs. Four pinned candidates from two families are included: GPT-OSS 120B and 20B, Qwen3.8 27B (Groq), Qwen4 35B A3B (NVIDIA). This pilot runs one identical English three-turn order-state case per candidate. The full four-family comparison remains blocked for DeepSeek and Mistral, absent from the user's available chat-model catalogs. OpenRouter is retained but not included in the pilot. NVIDIA's Mistral embedding model is not a chat candidate.

Read-only live model discovery: `python discover_models.py groq` (or `nvidia` / `openrouter`). Discovery lists catalog entries and marks configured candidates; it does not automatically authorize new models. The explicit allowlist is an intentional cost and reproducibility control. New models need documented licensing, tool support and free pricing before selection. Each pilot checks exact availability before inference. No automatic model fallback or retries. Groq and NVIDIA account billing are user-confirmed, not programmatically verified. Quotas may change; usage without dollar telemetry is unknown cost, not zero. Local cap: 40 POST attempts per gateway per run (not daily). Pacing and transport setup are included in latency. NVIDIA SDK default redirect policy is not independently verified.

The original 16 local tests in `results/v04-offline-tests.txt` cover actual stdio MCP and offline routing/scoring guards (mocked catalog/dispatch, no mocked model responses). No live inference, SDK network call, Windows launcher or Docker build was executed in this build environment. SDK-specific response formats, reasoning replay and tool calls still need live validation. The MCP server remains a limited protocol implementation, not an official production SDK. The full bilingual, structured-output, adaptation and security evaluation remains pending. No model has been selected. Earlier ADR and benchmark plan describe the longer-term methodology, not completed results.

Official references:
- https://console.groq.com/docs/rate-limits
- https://console.groq.com/docs/tool-use/overview
- https://build.nvidia.com/qwen/qwen4-35b-a3b
- https://build.nvidia.com/qwen/qwen4-35b-a3b/modelcard
- https://docs.api.nvidia.com/nim/docs/run-anywhere

## v0.5 targeted Qwen smoke retry

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Start-Pilot.ps1 -QwenOnly
```

This selects only Qwen3.8 on Groq. The observed organization output-token limit was 1,000 OTPM; the v0.4 request reserved 2,048 tokens and was rejected. The pinned Qwen configuration now requests at most 768 completion tokens per call and spaces consecutive starts for that model by at least 61 seconds within one process. Do not run overlapping workloads against the same quota. Other quota limits and concurrent usage may still cause rejection; no automatic retry or paid fallback. A truncated completion is not treated as a completed conversation. Other pilot candidates retain their previous 2,048-token budget; a later comparative round should use a shared output budget and report actual truncations and quota-induced delays separately. Current timings include pacing and are not model-only latency.

The date evaluator now normalizes supported Gregorian date formats and Unicode digits/dashes/spaces, and requires the expected date without conflicting recognized dates in the final answer. It is a date-presence check, not semantic entailment or a full bilingual evaluator. `results/v05-offline-tests.txt` records 20 actual local tests, including 4 new regression tests (transport dispatch/pacing mocked, no model outputs generated). `results/v05-rescore-user-evidence.txt` is an offline rescore of the user-provided v0.4 Groq evidence, not a new inference run. Both completed GPT-OSS cases pass the four current automatic checks. The Qwen case remains unevaluated. The v0.5 Windows launcher and live Qwen quota behavior have not been tested here. No final model choice or full benchmark is claimed. Entrim and Cloudflare remain deferred alternatives.

## v0.6 — Comparative benchmark (two families; four candidates)

The v0.5 user-supplied Qwen3.8 log establishes a completed English order-state case (four inference requests, one real MCP call, correct final date). All four currently available candidates have completed the basic smoke case. DeepSeek and Mistral remain deferred by user choice; no claim of a four-family comparison or final selection.

Run the first bilingual Core batch in Windows PowerShell, using the same installed SDKs and free accounts:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Start-Benchmark.ps1
```

Core schedules six conversations per candidate, 24 in total: order-state, original return policy, and changed return policy, in both English and Arabic. The new fixture seed is 73; all candidates receive the same data-derived inputs and a common 768-token output cap. The changed environment renames the knowledge tool and changes the return window from 14 to 7 days. The baseline and changed variants use isolated conversations, so this evaluates cross-environment adaptation, not mid-session tool changes. Cases are interleaved deterministically. The existing rate guard spaces Qwen3.8 calls by 61 seconds and does not retry; do not run concurrent batches. The default local ceiling is 40 POST attempts per gateway per invocation, not a daily quota. The Core plan requires about 36 Groq and 12 NVIDIA requests if the models use the expected minimal path; extra tool calls can cause the cap to interrupt the batch. Missing or interrupted cases remain unevaluated. No billing guarantee is available from the Groq or NVIDIA APIs; only run after confirming free entitlement.

The launcher also supports `-Language en` or `-Language ar`, `-Seed 97`, and `-ModelId 'qwen/qwen3.8-27b'` to isolate a candidate. After reviewing Core evidence, the actions suite (`-Suite actions -Language en`, then Arabic) covers returns, warranty and unauthorized access. The UI suite (`-Suite ui`) tests strict schema and data references, not actual visual rendering. These suites are implemented using the existing case definitions but not yet run against any live model. Do not launch all suites simultaneously. A provider permission, transport or quota error stops further requests for that candidate within the current batch; other eligible candidates can continue.

Latency output separates measured local pacing, request wall time excluding pacing (including transport and SDK overhead), provider-reported processing time when present, and complete conversation wall time. Older logs without pacing telemetry remain unknown for this breakdown. Provider processing metrics may use different definitions. Missing billing or timing data stays null. The automatic checks remain partial evidence (numeric policy match, dates, exact tool evidence, structural checks), not semantic or bilingual human review. Inspect unsupported promises, groundedness, response clarity, privacy, claim semantics, truncations and repeated-trial consistency before assigning a weighted score. Neither the hosted provider nor model version is normalized at the weight/runtime level.

Local verification: `python -m unittest discover -v` passed 26 tests, including actual stdio MCP and offline checks of scheduling, rate/cost guards and timing. No external inference was executed in the v0.6 build environment; Windows PowerShell launcher, strict structured response compatibility, and actual batch quota behavior remain unverified. Do not use this limited benchmark MCP server as production authentication or expose it to the internet. See `results/v06-offline-tests.txt`.

## v0.7 — action contract correction

The v0.6 action evidence showed exact string matching of claim reasons as a confound. The v0.7 benchmark uses a typed `reason_code` and an independently supplied grant with customer reason text. Supported values are intentionally limited to the synthetic fixtures (`unopened` for returns and `device_fault` for warranty). Topic and claim categories are exposed through JSON Schema enums. The runner emits synthetic confirmation-grant events; the evaluator requires a matching claim ID, kind, order, item, reason code and post-confirmation turn. Early attempts and confirmation denials are logged separately from successful early mutations. Invalid native tool generations receive a distinct classification. Existing results remain historical; do not merge action scores across versions. All external requests remain explicitly opt-in, guarded by the same free-tier confirmations, provider limits and 40-request local cap. No real customer verification or confirmation UI is implemented.

Run the English action suite from PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Start-Benchmark.ps1 -Suite actions -Language en
```

If the local cap interrupts a case, target that specific case and model without re-running completed cases (example):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Start-Benchmark.ps1 -Suite actions -Language en -Case warranty -ModelId "openai/gpt-oss-20b"
```

`python -m unittest discover -v` runs offline protocol, schema, guard and metric regressions. These tests do not establish LLM accuracy or production readiness. Live inference and Windows launcher execution were not performed during v0.7 development.
