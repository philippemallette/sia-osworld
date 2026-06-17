"""Functional test of the REAL edited Pointer ``llm_client`` against a fake transport.

Unlike ``test_openrouter_routing.py`` (which tests the pure helper), this imports the actual
``mm_agents/pointer/llm_client.py`` from the clone and drives ``LLMClient.generate()`` to prove
the integration wiring:

  * OpenRouter → client points at the OpenRouter base URL, and ``generate()`` calls the plain
    ``client.messages.create`` with NO Anthropic-proprietary params (betas/effort/thinking),
    while still caching the system prompt via ``cache_control``.
  * Anthropic → ``generate()`` uses ``client.beta.messages.create`` WITH those params (upstream
    behavior preserved).

It needs the Anthropic SDK (+ boto3/PIL that ``utils`` imports), so it is skipped unless those
are installed. Run it in the clone's venv (or the slim test venv):

    /tmp/oropytest/bin/python -m pytest osworld-sia/tests/test_llm_client_openrouter.py -q
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest

pytest.importorskip("anthropic")
pytest.importorskip("boto3")
pytest.importorskip("PIL")

WORKSPACE = Path(__file__).resolve().parents[2]
POINTER_DIR = WORKSPACE / "osworld-pointer" / "mm_agents" / "pointer"


def _import_pointer_module(modname: str):
    """Import a single ``mm_agents.pointer.*`` module without running the heavy package __init__.

    We register lightweight parent packages (with ``__path__``) so relative imports resolve, but
    the real ``mm_agents/pointer/__init__.py`` (which pulls torch/desktop_env/parallel + the key
    validators) never executes.
    """
    mm_root = POINTER_DIR.parent
    for name, path in (("mm_agents", mm_root), ("mm_agents.pointer", POINTER_DIR)):
        if name not in sys.modules:
            mod = types.ModuleType(name)
            mod.__path__ = [str(path)]
            sys.modules[name] = mod
    full = f"mm_agents.pointer.{modname}"
    if full in sys.modules:
        return sys.modules[full]
    spec = importlib.util.spec_from_file_location(full, POINTER_DIR / f"{modname}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[full] = module
    spec.loader.exec_module(module)
    return module


class _FakeUsage:
    input_tokens = 11
    output_tokens = 7


class _FakeResponse:
    def __init__(self):
        self.usage = _FakeUsage()
        self.content = []
        self.stop_reason = "end_turn"


class _Recorder:
    """Stands in for ``client.messages`` / ``client.beta.messages`` and records create() calls."""

    def __init__(self, label, sink):
        self.label = label
        self.sink = sink

    def create(self, **kwargs):
        self.sink.append((self.label, kwargs))
        return _FakeResponse()


class _FakeClient:
    def __init__(self):
        self.calls: list = []
        self.messages = _Recorder("plain", self.calls)
        self.beta = types.SimpleNamespace(messages=_Recorder("beta", self.calls))


def _make_client(provider_value, model, monkeypatch):
    monkeypatch.setenv("POINTER_API_PROVIDER", provider_value)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-or-key")
    monkeypatch.setenv("PARALLEL_API_KEY", "disabled")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)  # force token-count estimation

    llm_client = _import_pointer_module("llm_client")
    utils = _import_pointer_module("utils")
    provider = utils.APIProvider(provider_value)

    llm = llm_client.LLMClient(
        name="executor",
        system_prompt="SYSTEM PROMPT BODY",
        tools=[{"name": "click", "description": "click", "input_schema": {"type": "object"}}],
        model=model,
        provider=provider,
    )
    fake = _FakeClient()
    llm.client = fake
    llm.add_user_message("please proceed")
    return llm, fake


def test_openrouter_client_targets_openrouter_base_url(monkeypatch):
    llm, _ = _make_client("openrouter", "claude-sonnet-4-6", monkeypatch)
    # Short id was routed to an OpenRouter slug ...
    assert llm.model_name == "anthropic/claude-sonnet-4.6"
    # ... and the underlying (pre-monkeypatch) client pointed at OpenRouter.
    llm2_client = llm._create_client(llm.provider)
    assert "openrouter.ai" in str(llm2_client.base_url)


def test_generate_openrouter_uses_plain_messages_without_proprietary_params(monkeypatch):
    llm, fake = _make_client("openrouter", "anthropic/claude-sonnet-4.6", monkeypatch)

    llm.generate()

    assert len(fake.calls) == 1
    label, kwargs = fake.calls[0]
    assert label == "plain", "OpenRouter must use client.messages.create, not the beta namespace"
    assert "betas" not in kwargs
    assert "output_config" not in kwargs
    assert "extra_body" not in kwargs
    assert kwargs["model"] == "anthropic/claude-sonnet-4.6"
    # System prompt is sent and marked cacheable.
    assert kwargs["system"][0]["text"] == "SYSTEM PROMPT BODY"
    assert kwargs["system"][0].get("cache_control") == {"type": "ephemeral"}


def test_generate_anthropic_uses_beta_with_proprietary_params(monkeypatch):
    llm, fake = _make_client("anthropic", "claude-sonnet-4-6", monkeypatch)

    llm.generate()

    assert len(fake.calls) == 1
    label, kwargs = fake.calls[0]
    assert label == "beta", "Anthropic path must keep using the beta namespace"
    assert kwargs["betas"] == llm.betas
    assert kwargs["output_config"] == {"effort": llm.effort}
    assert kwargs["extra_body"] == {"thinking": {"type": "adaptive"}}
