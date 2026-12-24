"""Tests for the native HTTPX LLM client, provider routing, retries, and pricing.

All tests run against `httpx.MockTransport` — zero real network calls.
"""

from __future__ import annotations

import json
import pathlib
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from groundtruth_review.llm import (
    CostEstimate,
    LlmAuthError,
    LlmClient,
    LlmError,
    LlmRateLimitError,
    LlmResponseError,
    LlmUsage,
    ModelPricing,
    resolve_provider,
)
from groundtruth_review.llm.pricing import get_model_pricing


def _openai_ok(content: str = '{"findings": []}', usage: dict | None = None) -> httpx.Response:
    body: dict = {"choices": [{"message": {"content": content}}]}
    if usage is not None:
        body["usage"] = usage
    return httpx.Response(200, json=body)


def _anthropic_ok(
    *,
    text: str | None = '{"findings": []}',
    tool_input: dict | None = None,
    usage: dict | None = None,
) -> httpx.Response:
    blocks = []
    if tool_input is not None:
        blocks.append({"type": "tool_use", "id": "toolu_1", "name": "submit_json", "input": tool_input})
    elif text is not None:
        blocks.append({"type": "text", "text": text})
    body: dict = {"id": "msg_1", "type": "message", "role": "assistant", "content": blocks}
    if usage is not None:
        body["usage"] = usage
    return httpx.Response(200, json=body)


def _captured_openai_call(monkeypatch=None, **client_kwargs) -> dict:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["payload"] = json.loads(request.content)
        return _openai_ok()

    with LlmClient(
        model=client_kwargs.pop("model", "m"),
        transport=httpx.MockTransport(handler),
        **client_kwargs,
    ) as client:
        client.complete_json("system", "user")
    return captured


# --- zero litellm guarantee -------------------------------------------------


def test_no_litellm_imports_anywhere_in_llm_package():
    llm_dir = pathlib.Path(__file__).resolve().parent.parent / "src" / "groundtruth_review" / "llm"
    py_files = list(llm_dir.glob("*.py"))
    assert py_files
    for path in py_files:
        content = path.read_text()
        assert "litellm" not in content.lower(), f"Found litellm reference in {path}"


# --- cost estimation & pricing ---------------------------------------------


def test_estimate_cost_for_known_models_returns_positive_cost():
    for model in ("gpt-4o-mini", "anthropic/claude-sonnet-5", "gemini/gemini-2.5-flash"):
        client = LlmClient(model=model)
        estimate = client.estimate_cost(system="You are a reviewer.", user="Review this diff: ...")
        assert isinstance(estimate, CostEstimate)
        assert estimate.prompt_tokens > 0
        assert estimate.estimated_cost_usd is not None
        assert estimate.estimated_cost_usd > 0


def test_estimate_cost_for_ollama_model_is_free():
    client = LlmClient(model="ollama/some-local-model")
    estimate = client.estimate_cost(system="sys", user="user")
    assert estimate.prompt_tokens > 0
    assert estimate.estimated_cost_usd == 0.0


def test_estimate_cost_for_unknown_model_degrades_to_none():
    client = LlmClient(model="custom/never-heard-of-this-model")
    estimate = client.estimate_cost(system="sys", user="user")
    assert estimate.prompt_tokens > 0
    assert estimate.estimated_cost_usd is None


def test_estimate_cost_supports_pricing_override_via_params():
    client = LlmClient(
        model="custom/internal-model",
        params={"pricing": {"input_per_1m": 2.0, "output_per_1m": 4.0}},
    )
    estimate = client.estimate_cost(system="a" * 400, user="b" * 400, expected_completion_tokens=500)
    assert estimate.prompt_tokens == 200
    expected = round((200 * 2.0 + 500 * 4.0) / 1_000_000, 6)
    assert estimate.estimated_cost_usd == expected


# --- defaults & params ------------------------------------------------------


def test_defaults_are_low_temperature_and_never_streamed():
    seen = _captured_openai_call()
    payload = seen["payload"]
    assert payload["temperature"] == 0.1
    assert payload["max_tokens"] == 4096
    assert payload["stream"] is False
    assert "top_p" not in payload


def test_configured_settings_reach_the_call_and_pricing_is_not_sent():
    seen = _captured_openai_call(
        params={
            "temperature": 1.0,
            "top_p": 1.0,
            "max_tokens": 16384,
            "pricing": {"input_per_1m": 1.0, "output_per_1m": 2.0},
        }
    )
    payload = seen["payload"]
    assert (payload["temperature"], payload["top_p"], payload["max_tokens"]) == (1.0, 1.0, 16384)
    assert payload["stream"] is False
    assert "pricing" not in payload


# --- OpenAI-compatible routing ---------------------------------------------


def test_openai_routing_and_env_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-key")
    seen = _captured_openai_call(model="openai/gpt-4o")
    assert seen["url"] == "https://api.openai.com/v1/chat/completions"
    assert seen["payload"]["model"] == "gpt-4o"
    assert seen["headers"]["authorization"] == "Bearer sk-test-openai-key"


def test_ollama_routing_defaults_and_env_base(monkeypatch):
    monkeypatch.delenv("OLLAMA_API_BASE", raising=False)
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    seen = _captured_openai_call(model="ollama/qwen2.5-coder:7b")
    assert seen["url"] == "http://localhost:11434/v1/chat/completions"
    assert seen["payload"]["model"] == "qwen2.5-coder:7b"
    assert seen["headers"]["authorization"] == "Bearer ollama"

    monkeypatch.setenv("OLLAMA_API_BASE", "http://ollama.internal:11434/v1/")
    monkeypatch.setenv("OLLAMA_API_KEY", "custom-ollama-token")
    seen2 = _captured_openai_call(model="ollama/llama3.2")
    assert seen2["url"] == "http://ollama.internal:11434/v1/chat/completions"
    assert seen2["headers"]["authorization"] == "Bearer custom-ollama-token"


def test_nvidia_nim_strips_only_nvidia_nim_prefix(monkeypatch):
    monkeypatch.delenv("NVIDIA_NIM_API_KEY", raising=False)
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-fallback-key")
    seen = _captured_openai_call(model="nvidia_nim/openai/gpt-oss-20b")
    assert seen["url"] == "https://integrate.api.nvidia.com/v1/chat/completions"
    assert seen["payload"]["model"] == "openai/gpt-oss-20b"
    assert seen["headers"]["authorization"] == "Bearer nvapi-fallback-key"

    monkeypatch.setenv("NVIDIA_NIM_API_KEY", "nvapi-primary-key")
    seen2 = _captured_openai_call(model="nvidia_nim/meta/llama-3.3-70b-instruct")
    assert seen2["headers"]["authorization"] == "Bearer nvapi-primary-key"


def test_groq_openrouter_and_gemini_routing(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    groq = _captured_openai_call(model="groq/llama-3.3-70b-versatile")
    assert groq["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert groq["payload"]["model"] == "llama-3.3-70b-versatile"
    assert groq["headers"]["authorization"] == "Bearer gsk-test"

    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")
    orouter = _captured_openai_call(model="openrouter/anthropic/claude-3.5-sonnet")
    assert orouter["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert orouter["payload"]["model"] == "anthropic/claude-3.5-sonnet"
    assert orouter["headers"]["authorization"] == "Bearer or-test"

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "goog-test")
    gem = _captured_openai_call(model="gemini/gemini-2.5-flash")
    assert gem["url"] == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert gem["payload"]["model"] == "gemini-2.5-flash"
    assert gem["headers"]["authorization"] == "Bearer goog-test"


def test_azure_routing_headers_and_missing_base_error(monkeypatch):
    monkeypatch.delenv("AZURE_API_BASE", raising=False)
    monkeypatch.delenv("AZURE_API_VERSION", raising=False)
    with pytest.raises(LlmError, match="AZURE_API_BASE"):
        resolve_provider("azure/gpt-4o-deploy")

    monkeypatch.setenv("AZURE_API_BASE", "https://my-resource.openai.azure.com/")
    monkeypatch.setenv("AZURE_API_KEY", "az-secret")
    seen = _captured_openai_call(model="azure/gpt-4o-deploy")
    assert (
        seen["url"]
        == "https://my-resource.openai.azure.com/openai/deployments/gpt-4o-deploy/chat/completions"
        "?api-version=2024-10-21"
    )
    assert seen["headers"]["api-key"] == "az-secret"
    assert "authorization" not in seen["headers"]


def test_custom_api_base_trailing_slash_normalization_and_generic_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("GROUNDTRUTH_API_KEY", "gt-proxy-key")

    seen_v1 = _captured_openai_call(
        model="together/deepseek-r1",
        api_base="https://proxy.internal/v1/",
    )
    assert seen_v1["url"] == "https://proxy.internal/v1/chat/completions"
    assert "/v1/v1" not in seen_v1["url"]
    assert seen_v1["payload"]["model"] == "together/deepseek-r1"
    assert seen_v1["headers"]["authorization"] == "Bearer gt-proxy-key"

    seen_root = _captured_openai_call(
        model="gpt-4o",
        api_base="https://proxy.internal/",
    )
    assert seen_root["url"] == "https://proxy.internal/chat/completions"


# --- Anthropic Messages API & prompt caching -------------------------------


def test_anthropic_messages_api_headers_prefix_stripping_and_prompt_caching(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["payload"] = json.loads(request.content)
        return _anthropic_ok(
            usage={
                "input_tokens": 100,
                "output_tokens": 25,
                "cache_read_input_tokens": 400,
            }
        )

    client = LlmClient(
        model="anthropic/claude-sonnet-5",
        transport=httpx.MockTransport(handler),
    )
    result = client.complete_json("You are a reviewer.", "Diff body", cache_context="Shared repo context")
    assert result == {"findings": []}
    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["headers"]["x-api-key"] == "sk-ant-test-key"
    assert captured["headers"]["anthropic-version"] == "2023-06-01"
    payload = captured["payload"]
    assert payload["model"] == "claude-sonnet-5"
    assert payload["system"] == [
        {
            "type": "text",
            "text": "You are a reviewer.",
            "cache_control": {"type": "ephemeral"},
        }
    ]
    user_blocks = payload["messages"][0]["content"]
    assert len(user_blocks) == 2
    assert user_blocks[0] == {
        "type": "text",
        "text": "Shared repo context",
        "cache_control": {"type": "ephemeral"},
    }
    assert user_blocks[1]["type"] == "text"
    assert user_blocks[1]["text"].startswith("Diff body")
    assert "cache_control" not in user_blocks[1]


def test_anthropic_bare_claude_prefix_and_prompt_caching_disabled(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["payload"] = json.loads(request.content)
        return _anthropic_ok()

    client = LlmClient(
        model="claude-3-5-sonnet-20241022",
        api_base="https://anthropic-proxy.internal/v1/",
        prompt_caching=False,
        transport=httpx.MockTransport(handler),
    )
    client.complete_json("sys", "usr")
    assert captured["url"] == "https://anthropic-proxy.internal/v1/messages"
    assert captured["payload"]["model"] == "claude-3-5-sonnet-20241022"
    assert captured["payload"]["system"] == "sys"


def test_anthropic_structured_json_schema_via_tool_use_and_fallback():
    schema = {
        "type": "object",
        "properties": {"findings": {"type": "array"}},
        "required": ["findings"],
        "additionalProperties": False,
    }
    seen_payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        seen_payloads.append(payload)
        if len(seen_payloads) == 1:
            return _anthropic_ok(tool_input={"findings": [{"title": "bug"}]})
        return _anthropic_ok(text='```json\n{"findings": []}\n```')

    client = LlmClient(
        model="anthropic/claude-sonnet-5",
        api_key="sk-ant-1",
        transport=httpx.MockTransport(handler),
    )
    res = client.complete_json("sys", "usr", json_schema=schema)
    assert res == {"findings": [{"title": "bug"}]}
    assert seen_payloads[0]["tool_choice"] == {"type": "tool", "name": "submit_json"}
    assert seen_payloads[0]["tools"][0]["input_schema"] == schema

    # Also verify fallback if an Anthropic-compat proxy rejects tools with 400
    attempts = []

    def fallback_handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        attempts.append(payload)
        if "tools" in payload:
            return httpx.Response(400, json={"error": {"message": "tools parameter not supported"}})
        return _anthropic_ok(text='{"findings": []}')

    client2 = LlmClient(
        model="anthropic/claude-sonnet-5",
        api_key="sk-ant-1",
        transport=httpx.MockTransport(fallback_handler),
    )
    assert client2.complete_json("sys", "usr", json_schema=schema) == {"findings": []}
    assert len(attempts) == 2
    assert "tools" in attempts[0]
    assert "tools" not in attempts[1]


def test_opus_5_6_rejecting_temperature_and_forced_tools_still_gets_a_priced_review():
    attempts: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        attempts.append(payload)
        if "temperature" in payload:
            return httpx.Response(400, json={"error": {"message": "temperature is not supported"}})
        if payload.get("tool_choice", {}).get("type") in ("any", "tool"):
            return httpx.Response(
                400,
                json={
                    "error": {
                        "message": 'tool_choice: type "tool" and "any" are not supported for this model.'
                    }
                },
            )
        return _anthropic_ok(text='{"findings": []}')

    client = LlmClient(
        model="anthropic/claude-opus-5-6", api_key="k", transport=httpx.MockTransport(handler)
    )
    assert client.complete_json("sys", "usr", json_schema={"type": "object"}) == {"findings": []}
    assert attempts[-1]["model"] == "claude-opus-5-6"
    assert "temperature" not in attempts[-1] and "tools" not in attempts[-1]
    # an unpriced model would silently switch max_cost_per_run off
    for name in ("anthropic/claude-opus-5-6", "openrouter/anthropic/claude-opus-5.6"):
        assert get_model_pricing(name) == ModelPricing(4.0, 20.0, 0.20, 5.0)


# --- Structured output, reasoning-model adaptation, fence stripping --------


def test_openai_structured_output_and_400_fallback():
    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}
    payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        payloads.append(payload)
        if "response_format" in payload:
            return httpx.Response(
                400,
                json={
                    "error": {
                        "message": "response_format json_schema unsupported",
                        "param": "response_format",
                    }
                },
            )
        return _openai_ok('{"ok": true}')

    client = LlmClient(model="openai/gpt-4o", api_key="k", transport=httpx.MockTransport(handler))
    res = client.complete_json("sys", "usr", json_schema=schema)
    assert res == {"ok": True}
    assert len(payloads) == 2
    assert payloads[0]["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "response", "strict": True, "schema": schema},
    }
    assert "response_format" not in payloads[1]
    assert "Reply with ONLY the JSON object" in payloads[1]["messages"][-1]["content"]


def test_reasoning_model_adapts_max_tokens_and_temperature_on_400():
    payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        payloads.append(payload)
        if "max_tokens" in payload:
            return httpx.Response(
                400,
                json={
                    "error": {
                        "message": "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens'.",
                        "param": "max_tokens",
                    }
                },
            )
        if "temperature" in payload:
            return httpx.Response(
                400,
                json={
                    "error": {
                        "message": "Unsupported value: 'temperature' not allowed",
                        "param": "temperature",
                    }
                },
            )
        return _openai_ok('{"findings": []}')

    client = LlmClient(model="openai/o3-mini", api_key="k", transport=httpx.MockTransport(handler))
    res = client.complete_json("sys", "usr")
    assert res == {"findings": []}
    assert len(payloads) == 3
    assert "max_tokens" in payloads[0] and "temperature" in payloads[0]
    assert "max_tokens" not in payloads[1] and payloads[1]["max_completion_tokens"] == 4096
    assert "temperature" not in payloads[2] and payloads[2]["max_completion_tokens"] == 4096


def test_markdown_fence_stripping_and_bad_json_errors():
    responses = iter(
        [
            _openai_ok('```json\n{"a": 1}\n```'),
            _openai_ok('Here is the JSON:\n```\n{"b": 2}\n```'),
            _openai_ok("not json at all"),
            _openai_ok("[1, 2, 3]"),
            _openai_ok(""),
        ]
    )
    client = LlmClient(
        model="openai/gpt-4o",
        api_key="k",
        transport=httpx.MockTransport(lambda req: next(responses)),
    )
    assert client.complete_json("s", "u") == {"a": 1}
    assert client.complete_json("s", "u") == {"b": 2}
    with pytest.raises(LlmResponseError):
        client.complete_json("s", "u")
    with pytest.raises(LlmResponseError, match="Expected JSON object"):
        client.complete_json("s", "u")
    with pytest.raises(LlmResponseError, match="Empty response"):
        client.complete_json("s", "u")


# --- Retries, non-retries, and secret redaction ----------------------------


def test_retries_on_429_respecting_retry_after_and_503():
    sleeps: list[float] = []
    responses = iter(
        [
            httpx.Response(429, headers={"Retry-After": "1.5"}, json={"error": {"message": "slow down"}}),
            httpx.Response(503, json={"error": {"message": "temporarily unavailable"}}),
            _openai_ok('{"ok": true}'),
        ]
    )

    client = LlmClient(
        model="openai/gpt-4o",
        api_key="k",
        max_retries=3,
        base_delay=0.25,
        sleep=sleeps.append,
        transport=httpx.MockTransport(lambda req: next(responses)),
    )
    assert client.complete_json("s", "u") == {"ok": True}
    assert len(sleeps) == 2
    assert sleeps[0] == 1.5
    # Attempt 1 (second retry) uses exponential backoff: 0.25 * 2^1 + jitter in [0, 0.125]
    assert 0.5 <= sleeps[1] <= 0.625


def test_retries_on_transient_timeout_and_raises_rate_limit_when_exhausted():
    sleeps: list[float] = []
    attempts = 0

    def timeout_then_429(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(429, json={"error": {"message": "rate limit"}})

    client = LlmClient(
        model="openai/gpt-4o",
        api_key="k",
        max_retries=2,
        base_delay=0.1,
        sleep=sleeps.append,
        transport=httpx.MockTransport(timeout_then_429),
    )
    with pytest.raises(LlmRateLimitError):
        client.complete_json("s", "u")
    assert attempts == 3
    assert len(sleeps) == 2


def test_no_retry_on_401_or_unrecoverable_400_and_api_key_never_leaks():
    secret = "sk-supersecretkeyvalue123456"

    for status in (401, 403, 400):
        sleeps: list[float] = []
        calls = 0

        def handler(request: httpx.Request, _status=status) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(
                _status,
                json={"error": {"message": f"Invalid key provided: {secret}"}},
            )

        client = LlmClient(
            model="openai/gpt-4o",
            api_key=secret,
            max_retries=3,
            sleep=sleeps.append,
            transport=httpx.MockTransport(handler),
        )
        expected_exc = LlmAuthError if status in (401, 403) else LlmResponseError
        with pytest.raises(expected_exc) as exc_info:
            client.complete_json("s", "u")
        assert calls == 1
        assert sleeps == []
        assert secret not in str(exc_info.value)
        assert "[redacted]" in str(exc_info.value)


# --- Real usage & cost tracking --------------------------------------------


def test_usage_tracking_openai_and_anthropic_and_usage_addition():
    # OpenAI with cached tokens
    openai_client = LlmClient(
        model="openai/gpt-4o-mini",
        api_key="k",
        transport=httpx.MockTransport(
            lambda req: _openai_ok(
                usage={
                    "prompt_tokens": 1000,
                    "completion_tokens": 200,
                    "prompt_tokens_details": {"cached_tokens": 400},
                }
            )
        ),
    )
    openai_client.complete_json("s", "u")
    assert openai_client.last_usage.prompt_tokens == 1000
    assert openai_client.last_usage.completion_tokens == 200
    assert openai_client.last_usage.cached_tokens == 400
    assert openai_client.last_usage.calls == 1
    expected_openai_cost = round((600 * 0.15 + 400 * 0.075 + 200 * 0.60) / 1_000_000, 8)
    assert openai_client.last_usage.cost_usd == expected_openai_cost

    # Anthropic with cache read & cache creation tokens
    anth_client = LlmClient(
        model="anthropic/claude-sonnet-5",
        api_key="k",
        transport=httpx.MockTransport(
            lambda req: _anthropic_ok(
                usage={
                    "input_tokens": 100,
                    "output_tokens": 50,
                    "cache_read_input_tokens": 500,
                    "cache_creation_input_tokens": 200,
                }
            )
        ),
    )
    anth_client.complete_json("s", "u")
    assert anth_client.last_usage.prompt_tokens == 800
    assert anth_client.last_usage.completion_tokens == 50
    assert anth_client.last_usage.cached_tokens == 500
    assert anth_client.last_usage.calls == 1
    expected_anth_cost = round((100 * 3.0 + 500 * 0.30 + 200 * 3.75 + 50 * 15.0) / 1_000_000, 8)
    assert anth_client.last_usage.cost_usd == expected_anth_cost

    # LlmUsage addition including unknown cost propagation
    combined = openai_client.usage + anth_client.usage
    assert combined.calls == 2
    assert combined.prompt_tokens == 1800
    assert combined.cost_usd == round(expected_openai_cost + expected_anth_cost, 8)
    unknown = LlmUsage(prompt_tokens=10, completion_tokens=5, calls=1, cost_usd=None)
    assert (combined + unknown).cost_usd is None


def test_usage_accumulation_is_thread_safe():
    client = LlmClient(
        model="openai/gpt-4o-mini",
        api_key="k",
        pricing=ModelPricing(input_per_1m=1.0, output_per_1m=2.0),
        transport=httpx.MockTransport(
            lambda req: _openai_ok(usage={"prompt_tokens": 100, "completion_tokens": 50})
        ),
    )

    def worker(_: int) -> None:
        client.complete_json("s", "u")

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(40)))

    assert client.usage.calls == 40
    assert client.usage.prompt_tokens == 4000
    assert client.usage.completion_tokens == 2000
    expected_total = round(40 * ((100 * 1.0 + 50 * 2.0) / 1_000_000), 8)
    assert client.usage.cost_usd == expected_total


def test_retries_on_connect_error_and_http_date_retry_after():
    from datetime import datetime, timedelta, timezone
    from email.utils import format_datetime

    sleeps: list[float] = []
    future = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=3))
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ConnectError("connection reset", request=request)
        if attempts == 2:
            return httpx.Response(503, headers={"Retry-After": future}, json={"error": "busy"})
        return _openai_ok('{"ok": true}')

    client = LlmClient(
        model="openai/gpt-4o",
        api_key="k",
        max_retries=3,
        base_delay=0.1,
        sleep=sleeps.append,
        transport=httpx.MockTransport(handler),
    )
    assert client.complete_json("s", "u") == {"ok": True}
    assert attempts == 3
    assert len(sleeps) == 2
    assert 1.0 <= sleeps[1] <= 4.0


def test_no_part_of_a_prompt_carries_a_secret_to_the_provider():
    secret = "demo-4f9a81c2d7e6"
    line = f'bank_api_key = "{secret}"'
    for model in ("anthropic/claude-opus-5-6", "openai/gpt-4o"):
        sent = []

        def handler(request):
            sent.append(request.content.decode())
            if "anthropic" in str(request.url):
                return httpx.Response(200, json={"content": [{"type": "text", "text": "{}"}], "usage": {}})
            return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}], "usage": {}})

        with LlmClient(model=model, api_key="k", transport=httpx.MockTransport(handler)) as client:
            client.complete_json(f"rules {line}", f"diff {line}", cache_context=f"context {line}")
        assert len(sent) == 1 and secret not in sent[0]
        assert sent[0].count("[redacted]") == 3
