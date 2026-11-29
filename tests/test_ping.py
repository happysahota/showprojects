"""Tests for `showprojects ping` — LLM connectivity check."""

from typer.testing import CliRunner

import showprojects.cli as cli
from showprojects.cli import app
from showprojects.config import Config, LlmConfig
from showprojects.providers import ProviderError

runner = CliRunner()


def patch(tmp_path, monkeypatch, llm: LlmConfig, make=None) -> None:
    monkeypatch.setattr(cli, "try_load",
                        lambda: Config(roots=["C:/p"], llm=llm))
    if make is not None:
        monkeypatch.setattr(cli, "make_provider", make)


class FakeProvider:
    def __init__(self, result=None, error=None):
        self.result = result or {"summary": "pong", "keywords": ["ping"]}
        self.error = error

    def summarize(self, evidence):
        if self.error:
            raise self.error
        return self.result


def test_ping_no_config_exits(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "try_load", lambda: None)
    result = runner.invoke(app, ["ping"])
    assert result.exit_code == 1
    assert "setup" in result.output


def test_ping_provider_none(tmp_path, monkeypatch):
    patch(tmp_path, monkeypatch, LlmConfig(provider="none"))
    result = runner.invoke(app, ["ping"])
    assert result.exit_code == 0
    assert "Provider is `none`" in result.output


def test_ping_ok(tmp_path, monkeypatch):
    llm = LlmConfig(provider="openai", model="z-ai/glm-4.6",
                    base_url="https://ollama.com/v1", api_key_env="SP_PING_KEY")
    patch(tmp_path, monkeypatch, llm, make=lambda l: FakeProvider())
    result = runner.invoke(app, ["ping"])
    assert result.exit_code == 0
    assert "LLM responded" in result.output
    assert '"pong"' in result.output


def test_ping_missing_key_shows_hint(tmp_path, monkeypatch):
    llm = LlmConfig(provider="openai", model="m", base_url="https://ollama.com/v1",
                    api_key_env="SP_DEFINITELY_UNSET_KEY")
    patch(tmp_path, monkeypatch, llm,
          make=lambda l: FakeProvider(error=ProviderError("401")))
    result = runner.invoke(app, ["ping"])
    assert result.exit_code == 1
    assert "failed" in result.output
    assert "SP_DEFINITELY_UNSET_KEY" in result.output  # hint names the env var


def test_ping_local_ollama_hint(tmp_path, monkeypatch):
    import os
    os.environ["SP_PING_LOCAL_KEY"] = "x"
    llm = LlmConfig(provider="openai", model="llama3.2",
                    base_url="http://localhost:11434/v1", api_key_env="SP_PING_LOCAL_KEY")
    patch(tmp_path, monkeypatch, llm,
          make=lambda l: FakeProvider(error=ProviderError("connection refused")))
    result = runner.invoke(app, ["ping"])
    assert result.exit_code == 1
    assert "Ollama running" in result.output
    os.environ.pop("SP_PING_LOCAL_KEY", None)


def test_ping_never_prints_key_value(tmp_path, monkeypatch):
    import os
    os.environ["SP_PING_VALUE_CHECK"] = "sk-super-secret-value"
    llm = LlmConfig(provider="openai", model="m", base_url="https://x/v1",
                    api_key_env="SP_PING_VALUE_CHECK")
    patch(tmp_path, monkeypatch, llm, make=lambda l: FakeProvider(error=ProviderError("401")))
    result = runner.invoke(app, ["ping"])
    assert "sk-super-secret-value" not in (result.output or "")
    os.environ.pop("SP_PING_VALUE_CHECK", None)
