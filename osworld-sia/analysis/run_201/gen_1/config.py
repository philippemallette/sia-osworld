import os

from .utils import APIProvider


def _provider_from_env() -> APIProvider:
    """Select the LLM API provider at runtime via POINTER_API_PROVIDER (SIA patch).

    Decoupled from the *VM* provider (``--provider_name``): you can run VMs on AWS while
    sending model calls to OpenRouter (recommended here — no throttling + prompt caching)
    or the Anthropic API directly.
    """
    name = os.getenv("POINTER_API_PROVIDER", "bedrock").strip().lower()
    return {
        "anthropic": APIProvider.ANTHROPIC,
        "bedrock": APIProvider.BEDROCK,
        "aws": APIProvider.BEDROCK,
        "vertex": APIProvider.VERTEX,
        "openrouter": APIProvider.OPENROUTER,
    }.get(name, APIProvider.BEDROCK)


class Config:
    # Feasibility gate settings
    gate_model: str = os.getenv("POINTER_GATE_AGENT_MODEL", "claude-sonnet-4-6")
    gate_max_steps: int = int(os.getenv("POINTER_GATE_AGENT_MAX_STEPS", 20))
    gate_effort: str = os.getenv("POINTER_GATE_AGENT_EFFORT_LEVEL", "high")
    gate_n_recent_images: int = int(os.getenv("POINTER_GATE_AGENT_N_RECENT_IMAGES", 5))

    # Planner settings
    planner_model: str = os.getenv("POINTER_PLANNER_AGENT_MODEL", "claude-sonnet-4-6")
    planner_max_steps: int = int(os.getenv("POINTER_PLANNER_AGENT_MAX_STEPS", 20))
    planner_effort: str = os.getenv("POINTER_PLANNER_AGENT_EFFORT_LEVEL", "max")
    planner_n_recent_images: int = int(os.getenv("POINTER_PLANNER_AGENT_N_RECENT_IMAGES", 3))
    max_replan_count: int = int(os.getenv("POINTER_MAX_REPLAN_COUNT", 1))

    # Executor settings — default step budget raised 20‒30 (P3) to reduce premature
    # loop-limit exhaustion on multi-step tasks. 40 left for SIA to discover.
    executor_model: str = os.getenv("POINTER_EXECUTOR_AGENT_MODEL", "claude-opus-4-7")
    executor_max_steps: int = int(os.getenv("POINTER_EXECUTOR_AGENT_MAX_STEPS", 30))
    executor_effort: str = os.getenv("POINTER_EXECUTOR_AGENT_EFFORT_LEVEL", "max")
    executor_n_recent_images: int = int(os.getenv("POINTER_EXECUTOR_AGENT_N_RECENT_IMAGES", 5))

    verifier_model: str = os.getenv("POINTER_VERIFIER_AGENT_MODEL", "claude-sonnet-4-6")
    verifier_max_steps: int = int(os.getenv("POINTER_VERIFIER_AGENT_MAX_STEPS", 50))
    verifier_effort: str = os.getenv("POINTER_VERIFIER_AGENT_EFFORT_LEVEL", "max")
    verifier_n_recent_images: int = int(os.getenv("POINTER_VERIFIER_AGENT_N_RECENT_IMAGES", 3))

    provider: APIProvider = _provider_from_env()
    max_tokens: int = os.getenv("POINTER_MAX_TOKENS", 4096)
    summarization_model: str = os.getenv("POINTER_SUMMARIZATION_MODEL", "claude-haiku-4-5")
    max_input_token_threshold: int = int(os.environ.get("POINTER_MAX_INPUT_TOKEN_THRESHOLD", 256_000))


config = Config()
