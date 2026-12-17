# Voltix

Premium electronics storefront and intelligent MCP-powered customer support agent (planned product).

## Current status — model selection

The repository currently preserves the LLM benchmark and provisional model-selection decision. The initial storefront prototype is not approved and has been removed from the active branch. Product implementation and design will resume in a separate, incremental development phase.

- `benchmarks/llm/`: v0.7 benchmark harness, configurations, tests and historical offline evidence.
- `docs/ADR-001-model-selection.md`: provisional model selection and evidence-based limitations.

The provisional primary development model is Qwen4-35B-A3B via NVIDIA. GPT-OSS-120B via Groq remains a selectable fallback. Production approval is pending. See the model-selection ADR for details.

## Engineering principles

- Develop incrementally through end-to-end vertical slices.
- Keep business data and policy separate from application logic.
- Use native tool calling and runtime MCP discovery; agent business access must go through MCP.
- Enforce authorization and confirmation outside the model.
- Preserve benchmark evidence, architecture decisions and test results; distinguish verified behavior from planned work.
- Keep credentials, personal data and local databases out of Git.

The benchmark is an experimental harness, not a production agent or storefront. No UI design is approved at this stage.
