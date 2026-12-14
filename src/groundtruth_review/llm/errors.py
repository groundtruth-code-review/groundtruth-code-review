"""Exception hierarchy for the native LLM client."""

from __future__ import annotations

from ..redact import redact


class LlmError(Exception):
    """Base error for all LLM client failures."""


class LlmAuthError(LlmError):
    """Authentication or authorization failure (HTTP 401/403). Never retried."""


class LlmRateLimitError(LlmError):
    """Provider rate limit exhausted after configured retries (HTTP 429)."""


class LlmResponseError(LlmError):
    """Invalid request, unexpected HTTP status, or malformed/non-JSON model response."""


def sanitize_error_text(text: str, api_key: str | None = None, *, max_len: int = 400) -> str:
    """Strip any secret keys and trim long provider error bodies."""
    cleaned = text.strip()
    if api_key:
        cleaned = cleaned.replace(api_key, "[redacted]")
    cleaned = redact(cleaned)
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 3] + "..."
    return cleaned
