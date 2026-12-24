"""Bundled model pricing registry and local token/cost helpers.

Local model pricing registry with a lightweight, deterministic
table covering common Anthropic, OpenAI, Gemini, DeepSeek, Groq, and local
Ollama models, plus optional per-client overrides.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class ModelPricing:
    """Per-1M-token USD pricing for a model."""

    input_per_1m: float
    output_per_1m: float
    cached_input_per_1m: float | None = None
    cache_write_per_1m: float | None = None


# Prices are in USD per 1M tokens.
MODEL_PRICING: dict[str, ModelPricing] = {
    # Anthropic
    "claude-opus-5-6": ModelPricing(4.0, 20.0, 0.20, 5.0),
    "claude-opus-5.6": ModelPricing(4.0, 20.0, 0.20, 5.0),  # OpenRouter's spelling
    "claude-opus-5-5": ModelPricing(4.0, 20.0, 0.20, 5.0),
    "claude-opus-5.5": ModelPricing(4.0, 20.0, 0.20, 5.0),
    "claude-opus-5": ModelPricing(5.0, 25.0, 0.50, 6.25),
    "claude-opus-4-5": ModelPricing(5.0, 25.0, 0.50, 6.25),
    "claude-opus-4-1": ModelPricing(15.0, 75.0, 1.50, 18.75),
    "claude-opus-4": ModelPricing(15.0, 75.0, 1.50, 18.75),
    "claude-3-opus": ModelPricing(15.0, 75.0, 1.50, 18.75),
    "claude-sonnet-5": ModelPricing(3.0, 15.0, 0.30, 3.75),
    "claude-sonnet-4-5": ModelPricing(3.0, 15.0, 0.30, 3.75),
    "claude-sonnet-4": ModelPricing(3.0, 15.0, 0.30, 3.75),
    "claude-3-7-sonnet": ModelPricing(3.0, 15.0, 0.30, 3.75),
    "claude-3-5-sonnet": ModelPricing(3.0, 15.0, 0.30, 3.75),
    "claude-3-sonnet": ModelPricing(3.0, 15.0, 0.30, 3.75),
    "claude-haiku-4-5": ModelPricing(1.0, 5.0, 0.10, 1.25),
    "claude-3-5-haiku": ModelPricing(0.80, 4.0, 0.08, 1.0),
    "claude-3-haiku": ModelPricing(0.25, 1.25, 0.03, 0.30),
    # OpenAI
    "gpt-4o-mini": ModelPricing(0.15, 0.60, 0.075),
    "gpt-4o": ModelPricing(2.50, 10.0, 1.25),
    "gpt-4-turbo": ModelPricing(10.0, 30.0),
    "gpt-4": ModelPricing(30.0, 60.0),
    "gpt-3.5-turbo": ModelPricing(0.50, 1.50),
    "gpt-4.1-mini": ModelPricing(0.40, 1.60, 0.10),
    "gpt-4.1-nano": ModelPricing(0.10, 0.40, 0.025),
    "gpt-4.1": ModelPricing(2.0, 8.0, 0.50),
    "gpt-5-mini": ModelPricing(0.25, 2.0, 0.025),
    "gpt-5-nano": ModelPricing(0.05, 0.40, 0.005),
    "gpt-5": ModelPricing(1.25, 10.0, 0.125),
    "o1-pro": ModelPricing(150.0, 600.0),
    "o1-mini": ModelPricing(1.10, 4.40, 0.55),
    "o1": ModelPricing(15.0, 60.0, 7.50),
    "o3-mini": ModelPricing(1.10, 4.40, 0.55),
    "o3": ModelPricing(2.0, 8.0, 0.50),
    "o4-mini": ModelPricing(1.10, 4.40, 0.275),
    # Google Gemini
    "gemini-2.5-pro": ModelPricing(1.25, 10.0, 0.3125),
    "gemini-2.5-flash-lite": ModelPricing(0.10, 0.40, 0.025),
    "gemini-2.5-flash": ModelPricing(0.30, 2.50, 0.075),
    "gemini-2.0-flash-lite": ModelPricing(0.075, 0.30),
    "gemini-2.0-flash": ModelPricing(0.10, 0.40, 0.025),
    "gemini-1.5-pro": ModelPricing(1.25, 5.0, 0.3125),
    "gemini-1.5-flash": ModelPricing(0.075, 0.30, 0.01875),
    # DeepSeek
    "deepseek-reasoner": ModelPricing(0.55, 2.19, 0.14),
    "deepseek-chat": ModelPricing(0.27, 1.10, 0.07),
    "deepseek-r1": ModelPricing(0.55, 2.19, 0.14),
    "deepseek-v3": ModelPricing(0.27, 1.10, 0.07),
    # Groq / hosted open-weights
    "llama-3.3-70b-versatile": ModelPricing(0.59, 0.79),
    "llama-3.1-70b-versatile": ModelPricing(0.59, 0.79),
    "llama-3.1-8b-instant": ModelPricing(0.05, 0.08),
    "mixtral-8x7b-32768": ModelPricing(0.24, 0.24),
    "qwen-qwq-32b": ModelPricing(0.29, 0.39),
}

_ZERO_PRICING = ModelPricing(0.0, 0.0, 0.0, 0.0)

_KNOWN_PREFIXES = (
    "openrouter/",
    "nvidia_nim/",
    "openai/",
    "anthropic/",
    "groq/",
    "gemini/",
    "google/",
    "azure/",
    "deepseek/",
    "meta/",
    "meta-llama/",
    "deepseek-ai/",
    "mistralai/",
    "qwen/",
)

# Longest keys first so specific variants (e.g. gpt-4o-mini) match before prefixes (gpt-4o).
_SORTED_PRICING_KEYS = sorted(MODEL_PRICING.keys(), key=lambda k: (-len(k), k))
_BOUNDARY_CHARS = frozenset({"-", "_", ":", ".", "/"})


def parse_pricing_override(raw: ModelPricing | Mapping[str, float | int] | None) -> ModelPricing | None:
    """Validate and normalize an explicit pricing override."""
    if raw is None:
        return None
    if isinstance(raw, ModelPricing):
        return raw
    if not isinstance(raw, Mapping):
        raise ValueError(f"pricing override must be ModelPricing or mapping, not {type(raw).__name__}")
    if "input_per_1m" not in raw or "output_per_1m" not in raw:
        raise ValueError("pricing override mapping must include 'input_per_1m' and 'output_per_1m'")
    cached = raw.get("cached_input_per_1m")
    cache_write = raw.get("cache_write_per_1m")
    return ModelPricing(
        input_per_1m=float(raw["input_per_1m"]),
        output_per_1m=float(raw["output_per_1m"]),
        cached_input_per_1m=float(cached) if cached is not None else None,
        cache_write_per_1m=float(cache_write) if cache_write is not None else None,
    )


def _strip_known_prefixes(model: str) -> str:
    cleaned = model.strip().lower()
    changed = True
    while changed:
        changed = False
        for prefix in _KNOWN_PREFIXES:
            if cleaned.startswith(prefix):
                cleaned = cleaned[len(prefix):]
                changed = True
                break
    return cleaned


def _match_key(candidate: str) -> ModelPricing | None:
    if candidate in MODEL_PRICING:
        return MODEL_PRICING[candidate]

    for key in _SORTED_PRICING_KEYS:
        if candidate.startswith(key):
            rest = candidate[len(key):]
            if not rest or rest[0] in _BOUNDARY_CHARS:
                return MODEL_PRICING[key]

    for key in _SORTED_PRICING_KEYS:
        idx = candidate.find(key)
        if idx == -1:
            continue
        before_ok = idx == 0 or candidate[idx - 1] in _BOUNDARY_CHARS
        after_idx = idx + len(key)
        after_ok = after_idx == len(candidate) or candidate[after_idx] in _BOUNDARY_CHARS
        if before_ok and after_ok:
            return MODEL_PRICING[key]

    return None


def get_model_pricing(
    model: str,
    override: ModelPricing | Mapping[str, float | int] | None = None,
) -> ModelPricing | None:
    """Resolve USD per-1M pricing for `model`, or None when unknown."""
    parsed_override = parse_pricing_override(override)
    if parsed_override is not None:
        return parsed_override

    raw = model.strip().lower()
    if not raw:
        return None
    if raw.startswith("ollama/"):
        return _ZERO_PRICING

    stripped = _strip_known_prefixes(raw)
    candidates = [stripped]
    if "/" in stripped:
        candidates.append(stripped.rsplit("/", 1)[-1])

    # First check exact/prefix/substring without dot->hyphen conversion (preserves gpt-4.1 etc.)
    for candidate in candidates:
        matched = _match_key(candidate)
        if matched is not None:
            return matched

    # Second pass converts dots to hyphens (e.g. claude-3.5-sonnet -> claude-3-5-sonnet).
    for candidate in candidates:
        hyphenated = candidate.replace(".", "-")
        if hyphenated != candidate:
            matched = _match_key(hyphenated)
            if matched is not None:
                return matched

    return None


def estimate_prompt_tokens(system: str, user: str) -> int:
    """Rough local token count (~4 chars/token) for pre-call cost guardrails."""
    return max(1, (len(system) + len(user)) // 4)


def calculate_cost(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
    cache_write_tokens: int = 0,
    pricing: ModelPricing | Mapping[str, float | int] | None = None,
) -> float | None:
    """Compute USD cost from token counts, or None when the model is unknown."""
    model_pricing = get_model_pricing(model, override=pricing)
    if model_pricing is None:
        return None

    non_cached_tokens = max(0, prompt_tokens - cached_tokens - cache_write_tokens)
    cached_rate = (
        model_pricing.cached_input_per_1m
        if model_pricing.cached_input_per_1m is not None
        else model_pricing.input_per_1m
    )
    write_rate = (
        model_pricing.cache_write_per_1m
        if model_pricing.cache_write_per_1m is not None
        else model_pricing.input_per_1m
    )
    total = (
        non_cached_tokens * model_pricing.input_per_1m
        + cached_tokens * cached_rate
        + cache_write_tokens * write_rate
        + completion_tokens * model_pricing.output_per_1m
    ) / 1_000_000.0
    return round(total, 8)
