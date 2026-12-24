"""Native HTTPX LLM client with Anthropic Messages and OpenAI-compatible drivers.

Direct `httpx` calls, provider routing, prompt caching,
structured JSON output, reasoning-model parameter adaptation, retries with
exponential backoff + jitter, and real token/cost tracking.
"""

from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Mapping

import httpx

from ..redact import mask_secrets
from .errors import (
    LlmAuthError,
    LlmError,
    LlmRateLimitError,
    LlmResponseError,
    sanitize_error_text,
)
from .pricing import (
    ModelPricing,
    calculate_cost,
    estimate_prompt_tokens,
    parse_pricing_override,
)
from .providers import (
    append_json_reminder_to_payload,
    build_anthropic_payload,
    build_openai_payload,
    extract_anthropic_response,
    extract_openai_response,
    parse_json_content,
    resolve_provider,
)

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
_AUTH_STATUS_CODES = frozenset({401, 403})
_MAX_PARAM_ADAPTATIONS = 4


@dataclass(frozen=True)
class CostEstimate:
    model: str
    prompt_tokens: int
    estimated_completion_tokens: int
    estimated_cost_usd: float | None  # None when the model isn't in the pricing registry


@dataclass(frozen=True)
class LlmUsage:
    """Actual token and cost usage recorded from provider responses.

    `prompt_tokens` is total input tokens processed (including `cached_tokens`
    on both OpenAI-compatible and Anthropic responses).
    """

    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    calls: int = 0
    cost_usd: float | None = 0.0

    def __add__(self, other: LlmUsage) -> LlmUsage:
        if not isinstance(other, LlmUsage):
            return NotImplemented
        if self.cost_usd is None or other.cost_usd is None:
            total_cost: float | None = None
        else:
            total_cost = round(self.cost_usd + other.cost_usd, 8)
        return LlmUsage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            cached_tokens=self.cached_tokens + other.cached_tokens,
            calls=self.calls + other.calls,
            cost_usd=total_cost,
        )


def _parse_retry_after(headers: httpx.Headers) -> float | None:
    raw = headers.get("retry-after")
    if not raw:
        return None
    cleaned = raw.strip()
    try:
        return max(0.0, float(cleaned))
    except ValueError:
        pass
    try:
        target = parsedate_to_datetime(cleaned)
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        delay = (target - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, delay)
    except (TypeError, ValueError):
        return None


def _extract_error_info(response: httpx.Response) -> tuple[str, str | None]:
    try:
        body = response.json()
    except ValueError:
        return response.text, None
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            msg = str(err.get("message") or body.get("message") or response.text)
            param = err.get("param")
            return msg, str(param) if param is not None else None
        if isinstance(err, str):
            return err, None
        if "message" in body:
            return str(body["message"]), None
    return response.text, None


def _adapt_payload_for_400(
    protocol: str,
    payload: dict[str, Any],
    response: httpx.Response,
    adapted: set[str],
) -> bool:
    """Adapt known incompatible parameters on HTTP 400; return True if payload changed."""
    msg, param = _extract_error_info(response)
    msg_lower = msg.lower()
    param_lower = (param or "").lower()
    changed = False

    if protocol in ("openai", "azure"):
        if (
            "response_format" in payload
            and "response_format" not in adapted
            and (
                param_lower == "response_format"
                or "response_format" in msg_lower
                or "json_schema" in msg_lower
                or "structured" in msg_lower
            )
        ):
            payload.pop("response_format", None)
            append_json_reminder_to_payload(payload)
            adapted.add("response_format")
            changed = True

        if (
            "max_tokens" in payload
            and "max_tokens" not in adapted
            and (
                param_lower == "max_tokens"
                or "max_tokens" in msg_lower
                or "max_completion_tokens" in msg_lower
            )
        ):
            payload["max_completion_tokens"] = payload.pop("max_tokens")
            adapted.add("max_tokens")
            changed = True

        if (
            "temperature" in payload
            and "temperature" not in adapted
            and (param_lower == "temperature" or "temperature" in msg_lower)
        ):
            payload.pop("temperature", None)
            adapted.add("temperature")
            changed = True

        if (
            "top_p" in payload
            and "top_p" not in adapted
            and (param_lower == "top_p" or "top_p" in msg_lower)
        ):
            payload.pop("top_p", None)
            adapted.add("top_p")
            changed = True

    elif protocol == "anthropic":
        if (
            "tools" in payload
            and "tools" not in adapted
            and (
                param_lower in ("tools", "tool_choice")
                or "tool" in msg_lower
                or "input_schema" in msg_lower
            )
        ):
            payload.pop("tools", None)
            payload.pop("tool_choice", None)
            append_json_reminder_to_payload(payload)
            adapted.add("tools")
            changed = True

        if (
            "top_p" in payload
            and "top_p" not in adapted
            and (param_lower == "top_p" or "top_p" in msg_lower)
        ):
            payload.pop("top_p", None)
            adapted.add("top_p")
            changed = True

        if (
            "temperature" in payload
            and "temperature" not in adapted
            and (param_lower == "temperature" or "temperature" in msg_lower)
        ):
            payload.pop("temperature", None)
            adapted.add("temperature")
            changed = True

    return changed


class LlmClient:
    def __init__(
        self,
        model: str,
        api_base: str | None = None,
        api_key: str | None = None,
        max_output_tokens: int = 4096,
        params: dict | None = None,
        *,
        max_retries: int = 3,
        base_delay: float = 0.5,
        prompt_caching: bool = True,
        transport: httpx.BaseTransport | None = None,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] | None = None,
        pricing: ModelPricing | Mapping[str, float | int] | None = None,
    ):
        """Native `httpx` LLM client.

        `api_base` left unset calls the provider's own default endpoint. Set it
        to route through an OpenAI-compatible or Anthropic-compatible proxy.
        """
        if max_retries < 0:
            raise ValueError(f"max_retries must be >= 0, got {max_retries}")
        self.model = model
        self.api_base = api_base
        self.api_key = api_key
        self.max_output_tokens = max_output_tokens
        self.params = dict(params or {})
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.prompt_caching = prompt_caching
        self.pricing = parse_pricing_override(
            pricing if pricing is not None else self.params.get("pricing")
        )

        self._http = client if client is not None else httpx.Client(transport=transport)
        self._owns_client = client is None
        self._sleep = sleep if sleep is not None else time.sleep
        self._usage_lock = threading.Lock()
        self._usage = LlmUsage()
        self._last_usage = LlmUsage()

    @property
    def usage(self) -> LlmUsage:
        with self._usage_lock:
            return self._usage

    @property
    def last_usage(self) -> LlmUsage:
        with self._usage_lock:
            return self._last_usage

    def close(self) -> None:
        if self._owns_client:
            self._http.close()

    def __enter__(self) -> LlmClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _compute_backoff(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return retry_after
        base = min(60.0, self.base_delay * (2**attempt))
        return base + random.uniform(0.0, base * 0.25)

    def _record_usage(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        cached_tokens: int,
        cache_write_tokens: int,
    ) -> None:
        cost = calculate_cost(
            self.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached_tokens=cached_tokens,
            cache_write_tokens=cache_write_tokens,
            pricing=self.pricing,
        )
        call_usage = LlmUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached_tokens=cached_tokens,
            calls=1,
            cost_usd=cost,
        )
        with self._usage_lock:
            self._last_usage = call_usage
            self._usage = self._usage + call_usage

    def complete_json(
        self,
        system: str,
        user: str,
        timeout: float = 120.0,
        *,
        json_schema: dict[str, Any] | None = None,
        cache_context: str | None = None,
    ) -> dict:
        """One call, JSON in, JSON out.

        Raises `LlmAuthError`, `LlmRateLimitError`, `LlmResponseError`, or
        `LlmError` on failure; messages never contain API keys.

        Every model call goes through here, so this is where secrets in the
        reviewed code are masked: none of the prompts can skip it.
        """
        system, user = mask_secrets(system), mask_secrets(user)
        cache_context = mask_secrets(cache_context) if cache_context else cache_context
        target = resolve_provider(self.model, api_base=self.api_base, api_key=self.api_key)
        temperature = self.params.get("temperature", 0.1)
        max_tokens = self.params.get("max_tokens", self.max_output_tokens)
        top_p = self.params.get("top_p")

        if target.protocol == "anthropic":
            payload = build_anthropic_payload(
                wire_model=target.wire_model,
                system=system,
                user=user,
                max_tokens=max_tokens,
                temperature=temperature,
                top_p=top_p,
                prompt_caching=self.prompt_caching,
                json_schema=json_schema,
                cache_context=cache_context,
            )
        else:
            payload = build_openai_payload(
                wire_model=target.wire_model,
                system=system,
                user=user,
                max_tokens=max_tokens,
                temperature=temperature,
                top_p=top_p,
                json_schema=json_schema,
                cache_context=cache_context,
            )

        adapted: set[str] = set()
        attempt = 0

        while True:
            try:
                response = self._http.post(
                    target.endpoint_url,
                    headers=target.headers,
                    json=payload,
                    timeout=timeout,
                )
            except (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                safe_msg = sanitize_error_text(str(exc), target.api_key)
                if attempt < self.max_retries:
                    delay = self._compute_backoff(attempt, None)
                    attempt += 1
                    self._sleep(delay)
                    continue
                raise LlmResponseError(
                    f"Request failed after {self.max_retries + 1} attempts "
                    f"for model '{self.model}': {safe_msg}"
                ) from exc
            except httpx.HTTPError as exc:
                safe_msg = sanitize_error_text(str(exc), target.api_key)
                raise LlmResponseError(
                    f"HTTP client error for model '{self.model}': {safe_msg}"
                ) from exc

            status = response.status_code
            if status in _AUTH_STATUS_CODES:
                msg, _ = _extract_error_info(response)
                safe_msg = sanitize_error_text(msg, target.api_key)
                raise LlmAuthError(
                    f"Authentication failed (HTTP {status}) for model '{self.model}': {safe_msg}"
                )

            if status == 400:
                if len(adapted) < _MAX_PARAM_ADAPTATIONS and _adapt_payload_for_400(
                    target.protocol, payload, response, adapted
                ):
                    continue
                msg, _ = _extract_error_info(response)
                safe_msg = sanitize_error_text(msg, target.api_key)
                raise LlmResponseError(
                    f"Bad request (HTTP 400) for model '{self.model}': {safe_msg}"
                )

            if status in _RETRYABLE_STATUS_CODES:
                msg, _ = _extract_error_info(response)
                safe_msg = sanitize_error_text(msg, target.api_key)
                if attempt < self.max_retries:
                    retry_after = _parse_retry_after(response.headers)
                    delay = self._compute_backoff(attempt, retry_after)
                    attempt += 1
                    self._sleep(delay)
                    continue
                if status == 429:
                    raise LlmRateLimitError(
                        f"Rate limit exceeded (HTTP 429) for model '{self.model}': {safe_msg}"
                    )
                raise LlmResponseError(
                    f"Provider error (HTTP {status}) after {self.max_retries + 1} attempts "
                    f"for model '{self.model}': {safe_msg}"
                )

            if status >= 400:
                msg, _ = _extract_error_info(response)
                safe_msg = sanitize_error_text(msg, target.api_key)
                raise LlmResponseError(
                    f"Provider error (HTTP {status}) for model '{self.model}': {safe_msg}"
                )

            try:
                body = response.json()
            except ValueError as exc:
                safe_body = sanitize_error_text(response.text, target.api_key)
                raise LlmResponseError(
                    f"Non-JSON HTTP response from provider for model '{self.model}': {safe_body}"
                ) from exc

            if not isinstance(body, dict):
                raise LlmResponseError(
                    f"Expected JSON object envelope from provider, got {type(body).__name__}"
                )

            parsed = (
                extract_anthropic_response(body)
                if target.protocol == "anthropic"
                else extract_openai_response(body)
            )
            self._record_usage(
                prompt_tokens=parsed.prompt_tokens,
                completion_tokens=parsed.completion_tokens,
                cached_tokens=parsed.cached_tokens,
                cache_write_tokens=parsed.cache_write_tokens,
            )

            if parsed.parsed_json is not None:
                return parsed.parsed_json
            return parse_json_content(parsed.raw_text)

    def estimate_cost(
        self,
        system: str,
        user: str,
        expected_completion_tokens: int = 800,
    ) -> CostEstimate:
        """A before-the-call estimate for the personal-use safety ceiling."""
        prompt_tokens = estimate_prompt_tokens(system, user)
        cost = calculate_cost(
            self.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=expected_completion_tokens,
            pricing=self.pricing,
        )
        estimated_cost = round(cost, 6) if cost is not None else None
        return CostEstimate(
            model=self.model,
            prompt_tokens=prompt_tokens,
            estimated_completion_tokens=expected_completion_tokens,
            estimated_cost_usd=estimated_cost,
        )

__all__ = [
    "CostEstimate",
    "LlmAuthError",
    "LlmClient",
    "LlmError",
    "LlmRateLimitError",
    "LlmResponseError",
    "LlmUsage",
]
