"""Replaceable inference settings. Secrets remain in process environment."""

import os

PROVIDERS = {
    "nvidia": (
        "https://integrate.api.nvidia.com/v1/chat/completions",
        "qwen/qwen4-35b-a3b",
        "NVIDIA_API_KEY",
    ),
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-120b", "GROQ_API_KEY"),
    "openrouter": (
        "https://openrouter.ai/api/v1/chat/completions",
        "deepseek/deepseek-v4.1-flash-1214",
        "OPENROUTER_API_KEY",
    ),
}


def settings():
    provider = os.getenv("VOLTIX_PROVIDER", "openrouter")
    url, default, key = PROVIDERS[provider]
    model = os.getenv("VOLTIX_MODEL", "").strip() or default
    temperature = float(os.getenv("VOLTIX_TEMPERATURE", "0.3"))
    if not 0 <= temperature <= 1:
        raise ValueError("VOLTIX_TEMPERATURE must be between 0 and 1")
    # Low reasoning keeps simple turns fast and cheap; raise it for harder evaluations.
    effort = os.getenv("VOLTIX_REASONING_EFFORT", "low")
    if effort not in ("none", "low", "medium", "high", "default"):
        raise ValueError("Invalid VOLTIX_REASONING_EFFORT")
    return provider, url, model, key, temperature, effort


def configured():
    provider = os.getenv("VOLTIX_PROVIDER", "openrouter")
    return (
        os.getenv("VOLTIX_ENABLE_INFERENCE") == "1"
        and provider in PROVIDERS
        and bool(os.getenv(PROVIDERS[provider][2], "").strip())
    )
