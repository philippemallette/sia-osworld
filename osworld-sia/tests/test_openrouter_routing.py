"""Offline unit tests for the OpenRouter routing logic added to the Pointer clone.

These import only the stdlib-only ``sia_openrouter`` helper (no anthropic/boto3/torch), so
they run with no keys, no network, and no OSWorld install. They lock in the behavior that
makes OpenRouter work: standard Messages params only (no Anthropic-proprietary
betas/effort/thinking), correct base URL + model-slug routing, and provider-aware key needs.

Run:  python -m pytest osworld-sia/tests/test_openrouter_routing.py -q
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]
HELPER = WORKSPACE / "osworld-pointer" / "mm_agents" / "pointer" / "sia_openrouter.py"


def _load_helper():
    spec = importlib.util.spec_from_file_location("sia_openrouter", HELPER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sia = _load_helper()


def test_is_openrouter_accepts_str_and_enumlike():
    class _P:
        value = "openrouter"

    assert sia.is_openrouter("openrouter") is True
    assert sia.is_openrouter("OpenRouter") is True
    assert sia.is_openrouter(_P()) is True
    assert sia.is_openrouter("anthropic") is False
    assert sia.is_openrouter("bedrock") is False


def test_provider_name_from_env(monkeypatch):
    monkeypatch.delenv("POINTER_API_PROVIDER", raising=False)
    assert sia.provider_name_from_env() == "bedrock"
    monkeypatch.setenv("POINTER_API_PROVIDER", "OpenRouter")
    assert sia.provider_name_from_env() == "openrouter"


def test_base_url_default_and_override(monkeypatch):
    monkeypatch.delenv("OPENROUTER_BASE_URL", raising=False)
    assert sia.openrouter_base_url() == "https://openrouter.ai/api"
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://example.test/api/")
    assert sia.openrouter_base_url() == "https://example.test/api"  # trailing slash trimmed


def test_model_slug_routing():
    # Short ids map to slugs; explicit slugs pass through unchanged.
    assert sia.openrouter_model_name("claude-sonnet-4-6") == "anthropic/claude-sonnet-4.6"
    assert sia.openrouter_model_name("claude-opus-4-7") == "anthropic/claude-opus-4.7"
    assert sia.openrouter_model_name("anthropic/claude-3.5-sonnet") == "anthropic/claude-3.5-sonnet"
    assert sia.openrouter_model_name("openai/gpt-5") == "openai/gpt-5"
    # Unknown short id is returned untouched (user can set any live slug).
    assert sia.openrouter_model_name("some-future-model") == "some-future-model"


def test_required_api_key_env():
    assert sia.required_api_key_env("openrouter") == "OPENROUTER_API_KEY"
    assert sia.required_api_key_env("anthropic") == "ANTHROPIC_API_KEY"
    assert sia.required_api_key_env("bedrock") == "ANTHROPIC_API_KEY"


def test_build_messages_call_openrouter_strips_proprietary_params():
    use_beta, kwargs = sia.build_messages_call(
        "openrouter",
        max_tokens=4096,
        messages=[{"role": "user", "content": "hi"}],
        model="anthropic/claude-sonnet-4.6",
        system=[{"type": "text", "text": "sys"}],
        tools=[{"name": "click"}],
        sampling={"temperature": 0.5},
        betas=["effort-2025-11-24"],
        effort="max",
    )
    assert use_beta is False  # must use the plain .messages.create namespace
    # Only standard Anthropic Messages params — nothing OpenRouter would reject.
    assert set(kwargs) == {"max_tokens", "messages", "model", "system", "tools", "temperature"}
    assert "betas" not in kwargs
    assert "output_config" not in kwargs
    assert "extra_body" not in kwargs
    assert kwargs["model"] == "anthropic/claude-sonnet-4.6"
    assert kwargs["temperature"] == 0.5


def test_build_messages_call_anthropic_preserves_proprietary_params():
    use_beta, kwargs = sia.build_messages_call(
        "anthropic",
        max_tokens=4096,
        messages=[{"role": "user", "content": "hi"}],
        model="claude-sonnet-4-6",
        system=[{"type": "text", "text": "sys"}],
        tools=[],
        sampling={},
        betas=["effort-2025-11-24"],
        effort="high",
    )
    assert use_beta is True  # upstream behavior preserved for Anthropic/Bedrock/Vertex
    assert kwargs["betas"] == ["effort-2025-11-24"]
    assert kwargs["output_config"] == {"effort": "high"}
    assert kwargs["extra_body"] == {"thinking": {"type": "adaptive"}}
