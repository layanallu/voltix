# Voltix

Premium electronics storefront with an intelligent MCP-powered support agent.

## Repository status

Repository initialized on 2026-12-17. The existing, locally tested storefront foundation and LLM benchmark are pending import from the versioned `voltix-v0.1-storefront.zip` package. This commit does not claim that the application or benchmark is already present here.

## Engineering principles

- Develop incrementally through end-to-end vertical slices.
- Keep business data and policy separate from application logic.
- Use native tool calling and runtime MCP discovery; agent business access must go through MCP.
- Enforce authorization and confirmation outside the model.
- Preserve benchmark evidence, architecture decisions and test results; distinguish verified behavior from planned work.
- Keep credentials, personal data and local databases out of Git.

The provisional development model is Qwen4-35B-A3B via NVIDIA; production approval remains pending. The first application slice is the catalog; the next slice is order tracking through MCP.
