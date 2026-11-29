"""Tests for config loading, first-run setup and TOML round-trip."""

import json

import pytest

from showprojects.config import Config, LlmConfig, first_run, load_or_create, save_config


def test_save_and_load_roundtrip(tmp_path):
    cfg = Config(roots=["/tmp/proj"], ignore=["node_modules", ".secret"],
                 llm=LlmConfig(provider="openai", model="gpt-4o", base_url="http://localhost",
                               api_key_env="MY_KEY_ENV"))
    path = tmp_path / "config.toml"
    save_config(cfg, path)
    loaded = load_or_create(path)
    assert loaded.roots == ["/tmp/proj"]
    assert loaded.ignore == ["node_modules", ".secret"]
    assert loaded.llm.provider == "openai"
    assert loaded.llm.api_key_env == "MY_KEY_ENV"


def test_windows_backslash_paths_survive_roundtrip(tmp_path):
    cfg = Config(roots=[r"C:\Users\harpr\My Projects"], ignore=[])
    path = tmp_path / "config.toml"
    save_config(cfg, path)
    assert load_or_create(path).roots == [r"C:\Users\harpr\My Projects"]


def test_quotes_and_defaults(tmp_path):
    cfg = Config(roots=['weird"root'], ignore=[], llm=LlmConfig())
    path = tmp_path / "config.toml"
    save_config(cfg, path)
    loaded = load_or_create(path)
    assert loaded.roots == ['weird"root']
    assert loaded.llm.provider == "none"  # defaults filled in


def test_first_run_prompts_and_writes(tmp_path):
    answers = iter([r"C:\proj", "none"])
    cfg = first_run(prompt_fn=lambda _q: next(answers))
    path = tmp_path / "config.toml"
    save_config(cfg, path)
    loaded = load_or_create(path)
    assert loaded.roots == [r"C:\proj"]
    assert loaded.llm.provider == "none"


def test_load_or_create_missing_prompts(tmp_path):
    answers = iter(["/data/projects", ""])
    cfg = load_or_create(tmp_path / "new.toml", prompt_fn=lambda _q: next(answers))
    assert cfg.roots == ["/data/projects"]
    assert (tmp_path / "new.toml").exists()


def test_empty_folder_root_rejected(tmp_path):
    # first_run keeps asking until it gets a non-empty folder
    answers = iter(["", "  ", "/real/path", "none"])
    cfg = first_run(prompt_fn=lambda _q: next(answers))
    assert cfg.roots == ["/real/path"]


def test_api_key_value_never_written(tmp_path):
    cfg = Config(roots=["/x"], ignore=[], llm=LlmConfig(api_key_env="SHOWPROJECTS_KEY"))
    path = tmp_path / "config.toml"
    save_config(cfg, path)
    text = path.read_text(encoding="utf-8")
    assert "SHOWPROJECTS_KEY" in text and "sk-" not in text


def test_config_json_toml_string_equivalence(tmp_path):
    # json.dumps output must be valid TOML (checked via roundtrip above); smoke the format
    assert json.dumps("a\\b") == '"a\\\\b"'
