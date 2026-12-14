"""Native provider routing, request payload builders, and response parsers.

Two wire protocols are supported over `httpx`:
  1. Anthropic Messages API (`POST {base}/v1/messages`)
  2. OpenAI-Compatible Chat Completions API (`POST {base}/chat/completions`,
     plus Azure OpenAI deployment URLs)
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from .errors import LlmError, LlmResponseError

_JSON_REMINDER = "\n\nReply with ONLY the JSON object — no prose, no markdown fences."

_FENCE_BLOCK_RE = re.compile(r"```(?:[a-zA-Z0-9_-]+)?\s*\n([\s\S]*?)\n?```", re.MULTILINE)
_OPEN_FENCE_RE = re.compile(r"^```(?:[a-zA-Z0-9_-]+)?\s*\n?")
_CLOSE_FENCE_RE = re.compile(r"\n?```\s*$")


@dataclass(frozen=True)
class _OpenAIProviderSpec:
    default_base: str
    env_keys: tuple[str, ...]
    default_base_env: str | None = None
    default_key: str | None = None


_OPENAI_PROVIDERS: dict[str, _OpenAIProviderSpec] = {
    "openai": _OpenAIProviderSpec(
        default_base="https://api.openai.com/v1",
        env_keys=("OPENAI_API_KEY",),
    ),
    "ollama": _OpenAIProviderSpec(
        default_base="http://localhost:11434/v1",
        default_base_env="OLLAMA_API_BASE",
        env_keys=("OLLAMA_API_KEY",),
        default_key="ollama",
    ),
    "nvidia_nim": _OpenAIProviderSpec(
        default_base="https://integrate.api.nvidia.com/v1",
        env_keys=("NVIDIA_NIM_API_KEY", "NVIDIA_API_KEY"),
    ),
    "groq": _OpenAIProviderSpec(
        default_base="https://api.groq.com/openai/v1",
        env_keys=("GROQ_API_KEY",),
    ),
    "openrouter": _OpenAIProviderSpec(
        default_base="https://openrouter.ai/api/v1",
        env_keys=("OPENROUTER_API_KEY",),
    ),
    "gemini": _OpenAIProviderSpec(
        default_base="https://generativelanguage.googleapis.com/v1beta/openai",
        env_keys=("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    ),
    "google": _OpenAIProviderSpec(
        default_base="https://generativelanguage.googleapis.com/v1beta/openai",
        env_keys=("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    ),
}


@dataclass(frozen=True)
class ProviderTarget:
    """Resolved wire target for a single LLM model/endpoint configuration."""

    protocol: Literal["anthropic", "openai", "azure"]
    provider: str
    wire_model: str
    endpoint_url: str
    headers: dict[str, str]
    api_key: str | None = field(default=None, repr=False)


def _first_non_empty(*values: str | None) -> str | None:
    for value in values:
        if value is not None:
            stripped = value.strip()
            if stripped:
                return stripped
    return None


def _env_first(*names: str) -> str | None:
    return _first_non_empty(*(os.environ.get(name) for name in names))


def _is_anthropic_model(model: str) -> bool:
    return model.startswith("anthropic/") or model.startswith("claude-")


def _anthropic_endpoint(base: str) -> str:
    cleaned = base.strip().rstrip("/")
    if cleaned.endswith("/messages"):
        return cleaned
    if cleaned.endswith("/v1"):
        return f"{cleaned}/messages"
    return f"{cleaned}/v1/messages"


def _openai_endpoint(base: str) -> str:
    cleaned = base.strip().rstrip("/")
    if cleaned.endswith("/chat/completions"):
        return cleaned
    return f"{cleaned}/chat/completions"


def _azure_endpoint(base: str, deployment: str, api_version: str) -> str:
    cleaned = base.strip().rstrip("/")
    if "/openai/deployments/" in cleaned:
        if "chat/completions" in cleaned:
            return cleaned if "api-version=" in cleaned else f"{cleaned}?api-version={api_version}"
        return f"{cleaned}/chat/completions?api-version={api_version}"
    return f"{cleaned}/openai/deployments/{deployment}/chat/completions?api-version={api_version}"


def resolve_provider(
    model: str,
    api_base: str | None = None,
    api_key: str | None = None,
) -> ProviderTarget:
    """Resolve wire protocol, endpoint URL, model ID, and auth headers."""
    if _is_anthropic_model(model):
        wire_model = model[len("anthropic/") :] if model.startswith("anthropic/") else model
        base = _first_non_empty(api_base) or "https://api.anthropic.com"
        key = _first_non_empty(api_key) or _env_first("ANTHROPIC_API_KEY")
        headers = {
            "Content-Type": "application/json",
            "anthropic-version": "2023-06-01",
        }
        if key:
            headers["x-api-key"] = key
        return ProviderTarget(
            protocol="anthropic",
            provider="anthropic",
            wire_model=wire_model,
            endpoint_url=_anthropic_endpoint(base),
            headers=headers,
            api_key=key,
        )

    if model.startswith("azure/"):
        wire_model = model[len("azure/") :]
        base = _first_non_empty(api_base, os.environ.get("AZURE_API_BASE"))
        if not base:
            raise LlmError("Azure model requires api_base or AZURE_API_BASE environment variable.")
        api_version = _env_first("AZURE_API_VERSION") or "2024-10-21"
        key = _first_non_empty(api_key) or _env_first("AZURE_API_KEY")
        headers = {"Content-Type": "application/json"}
        if key:
            headers["api-key"] = key
        return ProviderTarget(
            protocol="azure",
            provider="azure",
            wire_model=wire_model,
            endpoint_url=_azure_endpoint(base, wire_model, api_version),
            headers=headers,
            api_key=key,
        )

    explicit_base = _first_non_empty(api_base)
    for prefix, spec in _OPENAI_PROVIDERS.items():
        if model.startswith(f"{prefix}/"):
            wire_model = model[len(prefix) + 1 :]
            base = explicit_base or (
                _env_first(spec.default_base_env) if spec.default_base_env else None
            ) or spec.default_base
            fallback_keys = ("GROUNDTRUTH_API_KEY", "OPENAI_API_KEY") if explicit_base else ()
            key = (
                _first_non_empty(api_key)
                or _env_first(*spec.env_keys, *fallback_keys)
                or spec.default_key
            )
            headers = {"Content-Type": "application/json"}
            if key:
                headers["Authorization"] = f"Bearer {key}"
            return ProviderTarget(
                protocol="openai",
                provider=prefix,
                wire_model=wire_model,
                endpoint_url=_openai_endpoint(base),
                headers=headers,
                api_key=key,
            )

    # Generic OpenAI-compatible fallback (custom <provider>/<model> or bare model name).
    base = explicit_base or "https://api.openai.com/v1"
    if explicit_base:
        key = _first_non_empty(api_key) or _env_first("GROUNDTRUTH_API_KEY", "OPENAI_API_KEY")
    else:
        key = _first_non_empty(api_key) or _env_first("OPENAI_API_KEY", "GROUNDTRUTH_API_KEY")
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return ProviderTarget(
        protocol="openai",
        provider="custom" if explicit_base else "openai",
        wire_model=model,
        endpoint_url=_openai_endpoint(base),
        headers=headers,
        api_key=key,
    )


def build_anthropic_payload(
    *,
    wire_model: str,
    system: str,
    user: str,
    max_tokens: int,
    temperature: float,
    top_p: float | None,
    prompt_caching: bool,
    json_schema: dict[str, Any] | None,
    cache_context: str | None,
) -> dict[str, Any]:
    """Build a request body for Anthropic Messages API."""
    user_text = user if json_schema is not None else user + _JSON_REMINDER
    payload: dict[str, Any] = {
        "model": wire_model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
    }
    if top_p is not None:
        payload["top_p"] = top_p

    if system:
        if prompt_caching:
            payload["system"] = [
                {
                    "type": "text",
                    "text": system,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        else:
            payload["system"] = system

    if cache_context:
        context_block: dict[str, Any] = {"type": "text", "text": cache_context}
        if prompt_caching:
            context_block["cache_control"] = {"type": "ephemeral"}
        payload["messages"] = [
            {
                "role": "user",
                "content": [context_block, {"type": "text", "text": user_text}],
            }
        ]
    else:
        payload["messages"] = [{"role": "user", "content": user_text}]

    if json_schema is not None:
        schema = dict(json_schema)
        if "type" not in schema:
            schema["type"] = "object"
        payload["tools"] = [
            {
                "name": "submit_json",
                "description": "Submit the structured JSON response matching the schema.",
                "input_schema": schema,
            }
        ]
        payload["tool_choice"] = {"type": "tool", "name": "submit_json"}

    return payload


def build_openai_payload(
    *,
    wire_model: str,
    system: str,
    user: str,
    max_tokens: int,
    temperature: float,
    top_p: float | None,
    json_schema: dict[str, Any] | None,
    cache_context: str | None,
) -> dict[str, Any]:
    """Build a request body for OpenAI-compatible Chat Completions API."""
    user_body = f"{cache_context}\n\n{user}" if cache_context else user
    user_text = user_body if json_schema is not None else user_body + _JSON_REMINDER
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_text},
    ]
    payload: dict[str, Any] = {
        "model": wire_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if top_p is not None:
        payload["top_p"] = top_p
    if json_schema is not None:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": "response",
                "strict": True,
                "schema": json_schema,
            },
        }
    return payload


def parse_json_content(content: str) -> dict[str, Any]:
    """Parse a JSON object from model text, stripping markdown code fences if present."""
    stripped = content.strip()
    if not stripped:
        raise LlmResponseError("Empty response content from LLM")

    candidates = [stripped]
    if stripped.startswith("```"):
        unwrapped = _OPEN_FENCE_RE.sub("", stripped)
        unwrapped = _CLOSE_FENCE_RE.sub("", unwrapped).strip()
        if unwrapped:
            candidates.append(unwrapped)

    for match in _FENCE_BLOCK_RE.finditer(stripped):
        inner = match.group(1).strip()
        if inner:
            candidates.append(inner)

    last_err: Exception | None = None
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError as exc:
            last_err = exc
            continue
        if not isinstance(parsed, dict):
            raise LlmResponseError(f"Expected JSON object from LLM, got {type(parsed).__name__}")
        return parsed

    raise LlmResponseError(f"Invalid JSON in LLM response: {last_err}") from last_err


@dataclass(frozen=True)
class ParsedProviderResponse:
    parsed_json: dict[str, Any] | None
    raw_text: str
    prompt_tokens: int
    completion_tokens: int
    cached_tokens: int
    cache_write_tokens: int


def extract_anthropic_response(data: dict[str, Any]) -> ParsedProviderResponse:
    """Extract content and usage fields from an Anthropic Messages response."""
    usage = data.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    input_tokens = int(usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or 0)
    cache_read = int(usage.get("cache_read_input_tokens") or 0)
    cache_write = int(usage.get("cache_creation_input_tokens") or 0)
    prompt_tokens = input_tokens + cache_read + cache_write

    blocks = data.get("content")
    if not isinstance(blocks, list):
        blocks = []

    parsed_json: dict[str, Any] | None = None
    text_parts: list[str] = []
    for block in blocks:
        if not isinstance(block, dict):
            continue
        block_type = block.get("type")
        if block_type == "tool_use" and parsed_json is None:
            tool_input = block.get("input")
            if isinstance(tool_input, dict):
                parsed_json = tool_input
                break
            if isinstance(tool_input, str):
                text_parts.append(tool_input)
        elif block_type == "text":
            text = block.get("text")
            if isinstance(text, str):
                text_parts.append(text)

    return ParsedProviderResponse(
        parsed_json=parsed_json,
        raw_text="\n".join(text_parts),
        prompt_tokens=prompt_tokens,
        completion_tokens=output_tokens,
        cached_tokens=cache_read,
        cache_write_tokens=cache_write,
    )


def extract_openai_response(data: dict[str, Any]) -> ParsedProviderResponse:
    """Extract content and usage fields from an OpenAI Chat Completions response."""
    usage = data.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    details = usage.get("prompt_tokens_details")
    cached_tokens = 0
    if isinstance(details, dict) and details.get("cached_tokens") is not None:
        cached_tokens = int(details.get("cached_tokens") or 0)
    elif usage.get("cached_tokens") is not None:
        cached_tokens = int(usage.get("cached_tokens") or 0)

    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LlmResponseError("Provider response contained no choices")
    first = choices[0]
    message = first.get("message") if isinstance(first, dict) else None
    if not isinstance(message, dict):
        raise LlmResponseError("Provider response choice missing message object")

    content = message.get("content")
    if isinstance(content, list):
        raw_text = "\n".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        )
    elif isinstance(content, str):
        raw_text = content
    elif content is None:
        raw_text = ""
    else:
        raw_text = str(content)

    return ParsedProviderResponse(
        parsed_json=None,
        raw_text=raw_text,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cached_tokens=cached_tokens,
        cache_write_tokens=0,
    )


def append_json_reminder_to_payload(payload: dict[str, Any]) -> None:
    """Ensure the user prompt contains `_JSON_REMINDER` after structured-output fallback."""
    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        return
    last = messages[-1]
    if not isinstance(last, dict):
        return
    content = last.get("content")
    if isinstance(content, str):
        if _JSON_REMINDER.strip() not in content:
            last["content"] = content + _JSON_REMINDER
    elif isinstance(content, list) and content:
        last_block = content[-1]
        if isinstance(last_block, dict) and isinstance(last_block.get("text"), str):
            if _JSON_REMINDER.strip() not in last_block["text"]:
                last_block["text"] = last_block["text"] + _JSON_REMINDER
