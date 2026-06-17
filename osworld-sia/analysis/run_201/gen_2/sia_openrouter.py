"""OpenRouter support for the Pointer LLM client (added for the SIA experiment).

Pointer is built on the Anthropic **Messages API**. OpenRouter exposes an
Anthropic-compatible Messages endpoint (``/api/v1/messages``) and supports Anthropic
explicit ``cache_control`` prompt caching, so we can drive Pointer through OpenRouter with
the same Anthropic SDK — we just must NOT send Anthropic-proprietary request params
(``betas``, ``output_config`` effort, ``extra_body`` adaptive thinking), which OpenRouter
does not accept.

This module keeps that routing logic **pure and dependency-free** (stdlib only) so it can be
unit-tested offline without the heavy OSWorld/Anthropic stack. The integration points in
``llm_client.py`` / ``utils.py`` / ``config.py`` call into here.
"""

from __future__ import annotations

import os
from typing import Any

# The Anthropic SDK appends ``/v1/messages`` to base_url, so point it at ``/api``.
DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api"

# Convenience map from Pointer's short model ids to OpenRouter slugs. Anything already
# containing "/" (an explicit slug like ``anthropic/claude-sonnet-4.6``) passes through
# unchanged, so users can set ``POINTER_*_MODEL`` to any live OpenRouter slug.
_DEFAULT_OPENROUTER_SLUGS: dict[str, str] = {
    "claude-opus-4-7": "anthropic/claude-opus-4.7",
    "claude-opus-4-6": "anthropic/claude-opus-4.6",
    "claude-sonnet-4-6": "anthropic/claude-sonnet-4.6",
    "claude-sonnet-4-5": "anthropic/claude-sonnet-4.5",
    "claude-haiku-4-5": "anthropic/claude-haiku-4.5",
}


def provider_name_from_env(default: str = "bedrock") -> str:
    """The configured LLM API provider name (lowercased), from POINTER_API_PROVIDER."""
    return os.getenv("POINTER_API_PROVIDER", default).strip().lower()


def is_openrouter(provider: Any) -> bool:
    """True if ``provider`` is the OpenRouter provider (accepts an enum or a string)."""
    value = getattr(provider, "value", provider)
    return str(value).strip().lower() == "openrouter"


def openrouter_base_url() -> str:
    """OpenRouter base URL (overridable via OPENROUTER_BASE_URL for forward-compat)."""
    return os.getenv("OPENROUTER_BASE_URL", DEFAULT_OPENROUTER_BASE_URL).rstrip("/")


def openrouter_model_name(model: str) -> str:
    """Map a Pointer short model id to an OpenRouter slug; pass slugs through unchanged."""
    if "/" in model:
        return model
    return _DEFAULT_OPENROUTER_SLUGS.get(model, model)


def required_api_key_env(provider: Any) -> str:
    """Name of the env var that must be set for ``provider``'s model calls."""
    return "OPENROUTER_API_KEY" if is_openrouter(provider) else "ANTHROPIC_API_KEY"


def build_messages_call(
    provider: Any,
    *,
    max_tokens: int,
    messages: list,
    model: str,
    system: list,
    tools: list,
    sampling: dict[str, Any],
    betas: list[str],
    effort: str,
    thinking_adaptive: bool = True,
) -> tuple[bool, dict[str, Any]]:
    """Build the kwargs for ``client.[beta.]messages.create`` for the given provider.

    Returns ``(use_beta_namespace, kwargs)``:
    - **OpenRouter** → ``(False, kwargs)`` with ONLY standard Messages API params (no
      ``betas`` / ``output_config`` / ``extra_body``), so the request is portable.
    - **Anthropic / Bedrock / Vertex** → ``(True, kwargs)`` preserving the upstream behavior
      (effort beta + adaptive thinking + output_config).
    """
    kwargs: dict[str, Any] = {
        "max_tokens": max_tokens,
        "messages": messages,
        "model": model,
        "system": system,
        "tools": tools,
        **sampling,
    }
    if is_openrouter(provider):
        return False, kwargs
    kwargs["betas"] = betas
    kwargs["extra_body"] = {"thinking": {"type": "adaptive"}} if thinking_adaptive else {}
    kwargs["output_config"] = {"effort": effort}
    return True, kwargs
