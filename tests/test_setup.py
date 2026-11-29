"""Tests for the interactive `showprojects setup` command."""

from typer.testing import CliRunner

import showprojects.cli as cli
from showprojects.cli import app
from showprojects.config import try_load

runner = CliRunner()


def patch_config_path(tmp_path, monkeypatch) -> object:
    path = tmp_path / "config.toml"
    monkeypatch.setattr(cli, "config_path", lambda: path)
    return path


def test_setup_fresh_prompts_and_saves(tmp_path, monkeypatch):
    path = patch_config_path(tmp_path, monkeypatch)
    # folder, provider, model, base_url, api_key_env
    inp = "C:/my/projects\nopenai\nz-ai/glm-4.6\nhttps://ollama.com/v1\nMY_KEY_ENV\n"
    result = runner.invoke(app, ["setup"], input=inp)
    assert result.exit_code == 0
    cfg = try_load(path)
    assert cfg.roots == ["C:/my/projects"]
    assert cfg.llm.provider == "openai"
    assert cfg.llm.model == "z-ai/glm-4.6"
    assert cfg.llm.base_url == "https://ollama.com/v1"
    assert cfg.llm.api_key_env == "MY_KEY_ENV"
    assert "MY_KEY_VALUE" not in path.read_text(encoding="utf-8")  # name only, never a key
    assert "MY_KEY_ENV" in result.output  # reminder to set the env var


def test_setup_defaults_openai_model_when_blank(tmp_path, monkeypatch):
    path = patch_config_path(tmp_path, monkeypatch)
    inp = "C:/p\nopenai\n\n\n\n"  # blank model, base_url, key env
    result = runner.invoke(app, ["setup"], input=inp)
    assert result.exit_code == 0
    cfg = try_load(path)
    assert cfg.llm.model == "gpt-4o-mini"


def test_setup_edit_existing_keeps_values_on_enter(tmp_path, monkeypatch):
    path = patch_config_path(tmp_path, monkeypatch)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        'roots = [ "C:/old" ]\n'
        'ignore = ["custom1"]\n\n'
        '[llm]\nprovider = "anthropic"\nmodel = "claude-5-sonnet"\n'
        'base_url = "https://proxy.example"\napi_key_env = "OLD_ENV"\n',
        encoding="utf-8")
    # keep folder, change provider to none, keep everything else by pressing Enter
    inp = "\nnone\n\n\n\n"
    result = runner.invoke(app, ["setup"], input=inp)
    assert result.exit_code == 0
    cfg = try_load(path)
    assert cfg.roots == ["C:/old"]
    assert "custom1" in cfg.ignore          # existing ignore preserved
    assert cfg.llm.provider == "none"
    assert cfg.llm.model == "claude-5-sonnet"  # kept via default
    assert cfg.llm.api_key_env == "OLD_ENV"


def test_setup_rejects_bad_provider(tmp_path, monkeypatch):
    path = patch_config_path(tmp_path, monkeypatch)
    inp = "C:/p\nopneai\nopenai\nz-ai/glm-4.6\n\n\n"
    result = runner.invoke(app, ["setup"], input=inp)
    assert result.exit_code == 0
    cfg = try_load(path)
    assert cfg.llm.provider == "openai"
    assert "Please choose" in result.output


def test_setup_empty_folder_reprompt(tmp_path, monkeypatch):
    path = patch_config_path(tmp_path, monkeypatch)
    inp = "\n  \nC:/real\nnone\n\n\n\n\n"
    result = runner.invoke(app, ["setup"], input=inp)
    assert result.exit_code == 0
    assert try_load(path).roots == ["C:/real"]


def test_setup_windows_path_roundtrip(tmp_path, monkeypatch):
    path = patch_config_path(tmp_path, monkeypatch)
    inp = "C:\\Users\\harpr\\My Projects\nnone\n\n\n\n\n"
    result = runner.invoke(app, ["setup"], input=inp)
    assert result.exit_code == 0
    assert try_load(path).roots == [r"C:\Users\harpr\My Projects"]
