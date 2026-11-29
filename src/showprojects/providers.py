"""Phase 4: providers — summarize(evidence) -> {summary, keywords}, raw httpx, one retry."""

from __future__ import annotations

import json
import os

import httpx

from .config import LlmConfig

TIMEOUT = 20.0

SYSTEM_PROMPT = (
    "You describe coding projects for a personal catalog. Reply with ONLY a JSON object, "
    'no prose, exactly: {"summary": "<one line under 100 chars>", "keywords": ["<up to 6 short words>"]}'
)


class ProviderError(Exception):
    """Any provider failure (HTTP, JSON, shape). The CLI catches this and falls back."""


def parse_llm_json(text: str) -> dict:
    """Tolerant JSON parser: handles fenced code blocks and leading/trailing prose."""
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        if t.lower().startswith("json"):
            t = t[4:]
        t = t.strip()
    try:
        return json.loads(t)
    except ValueError:
        pass
    i, j = t.find("{"), t.rfind("}")
    if 0 <= i < j:
        try:
            return json.loads(t[i:j + 1])
        except ValueError:
            pass
    raise ProviderError("no JSON object in model reply")


def validate_result(data: dict) -> dict:
    if not isinstance(data, dict) or not str(data.get("summary", "")).strip():
        raise ProviderError("missing summary in model reply")
    summary = str(data["summary"]).strip()[:200]
    raw_keywords = data.get("keywords") or []
    if isinstance(raw_keywords, str):
        raw_keywords = raw_keywords.split(",")
    keywords = [str(k).strip() for k in raw_keywords][:8]
    return {"summary": summary, "keywords": [k for k in keywords if k]}


def _send(transport, url: str, body: dict, headers: dict, extract_content) -> dict:
    """One HTTP attempt; last error wins across retries."""
    try:
        with httpx.Client(timeout=TIMEOUT, transport=transport) as client:
            response = client.post(url, json=body, headers=headers)
        response.raise_for_status()
        raw = extract_content(response.json())
        return validate_result(parse_llm_json(raw))
    except (httpx.HTTPError, ProviderError, ValueError, KeyError, IndexError, TypeError) as e:
        raise ProviderError(f"{type(e).__name__}: {e}") from e


def summarize_with_retry(provider_name: str, transport, url: str, body: dict,
                         headers: dict, extract_content) -> dict:
    """Single HTTP retry, per spec. Raises ProviderError after the second failure."""
    err: Exception = ProviderError(f"{provider_name}: no attempt made")
    for _ in range(2):
        try:
            return _send(transport, url, body, headers, extract_content)
        except ProviderError as e:
            err = e
    raise err


class OpenAIProvider:
    """OpenAI-compatible chat/completions: covers OpenAI, Ollama, LM Studio, OpenRouter."""

    name = "openai"

    def __init__(self, llm: LlmConfig, transport=None):
        self.llm = llm
        self.transport = transport

    def summarize(self, evidence: str) -> dict:
        base = (self.llm.base_url or "https://api.openai.com/v1").rstrip("/")
        key = os.environ.get(self.llm.api_key_env, "")
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        body = {
            "model": self.llm.model,
            "temperature": 0.2,
            "max_tokens": 200,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": "Project evidence:\n" + evidence},
            ],
        }
        return summarize_with_retry(
            self.name, self.transport, base + "/chat/completions", body, headers,
            lambda r: r["choices"][0]["message"]["content"],
        )


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, llm: LlmConfig, transport=None):
        self.llm = llm
        self.transport = transport

    def summarize(self, evidence: str) -> dict:
        base = (self.llm.base_url or "https://api.anthropic.com").rstrip("/")
        key = os.environ.get(self.llm.api_key_env, "")
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {
            "model": self.llm.model,
            "max_tokens": 200,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": "Project evidence:\n" + evidence}],
        }
        return summarize_with_retry(
            self.name, self.transport, base + "/v1/messages", body, headers,
            lambda r: r["content"][0]["text"],
        )


def make_provider(llm: LlmConfig, transport=None) -> object | None:
    """Returns a provider or None when no LLM is configured ("none"/unknown)."""
    if llm.provider == "openai":
        return OpenAIProvider(llm, transport)
    if llm.provider == "anthropic":
        return AnthropicProvider(llm, transport)
    return None
