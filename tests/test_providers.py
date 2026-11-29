"""Tests for providers over a mocked HTTP transport. No real API calls."""

import json

import httpx
import pytest

from showprojects.config import LlmConfig
from showprojects.providers import (AnthropicProvider, OpenAIProvider, ProviderError,
                                    make_provider, parse_llm_json, validate_result)

OPENAI_REPLY = json.dumps({"summary": "A react dashboard", "keywords": ["react", "dashboard"]})


def test_openai_success():
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": OPENAI_REPLY}}]})
    monkey_key = "SP_TEST_KEY"
    import os
    os.environ[monkey_key] = "k123"
    try:
        p = OpenAIProvider(LlmConfig(provider="openai", model="m1",
                                     base_url="http://mock/v1", api_key_env=monkey_key),
                           transport=httpx.MockTransport(handler))
        result = p.summarize("evidence text")
    finally:
        os.environ.pop(monkey_key, None)
    assert result == {"summary": "A react dashboard", "keywords": ["react", "dashboard"]}
    assert calls[0].headers["Authorization"] == "Bearer k123"
    assert json.loads(calls[0].content)["model"] == "m1"


def test_openai_retries_once_on_failure():
    calls = []
    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(500, text="boom")
        return httpx.Response(200, json={"choices": [{"message": {"content": OPENAI_REPLY}}]})
    p = OpenAIProvider(LlmConfig(provider="openai", model="m", api_key_env="SP_NONE"),
                       transport=httpx.MockTransport(handler))
    assert p.summarize("e")["summary"] == "A react dashboard"
    assert len(calls) == 2  # exactly one retry


def test_openai_fails_after_retry():
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(500, text="boom")
    p = OpenAIProvider(LlmConfig(provider="openai", model="m", api_key_env="SP_NONE"),
                       transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError):
        p.summarize("e")
    assert len(calls) == 2  # no infinite retry


def test_openai_malformed_reply_raises_providererror():
    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": "no json here"}}]})
    p = OpenAIProvider(LlmConfig(provider="openai", model="m", api_key_env="SP_NONE"),
                       transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError):
        p.summarize("e")


def test_anthropic_success():
    def handler(request):
        return httpx.Response(200, json={"content": [{"text": OPENAI_REPLY}]})
    p = AnthropicProvider(LlmConfig(provider="anthropic", model="claude-5-sonnet",
                                    api_key_env="SP_KEY"),
                          transport=httpx.MockTransport(handler))
    import os
    os.environ["SP_KEY"] = "ak"
    try:
        assert p.summarize("e")["summary"] == "A react dashboard"
    finally:
        os.environ.pop("SP_KEY", None)


def test_make_provider_mapping():
    assert make_provider(LlmConfig(provider="none")) is None
    assert make_provider(LlmConfig(provider="")) is None
    assert isinstance(make_provider(LlmConfig(provider="openai")), OpenAIProvider)
    assert isinstance(make_provider(LlmConfig(provider="anthropic")), AnthropicProvider)


def test_parse_llm_json_variants():
    assert parse_llm_json(OPENAI_REPLY)["summary"]
    assert parse_llm_json("```json\n%s\n```" % OPENAI_REPLY)["summary"]
    assert parse_llm_json("Sure! %s hope that helps" % OPENAI_REPLY)["summary"]
    with pytest.raises(ProviderError):
        parse_llm_json("definitely not json")


def test_validate_result():
    assert validate_result({"summary": "s", "keywords": ["a", "b"]})["keywords"] == ["a", "b"]
    assert validate_result({"summary": "s", "keywords": "notalist"})["keywords"] == ["notalist"]
    with pytest.raises(ProviderError):
        validate_result({"keywords": ["a"]})
    with pytest.raises(ProviderError):
        validate_result({"summary": "  "})


def test_summary_truncated():
    long = "x" * 500
    assert len(validate_result({"summary": long, "keywords": []})["summary"]) <= 200
