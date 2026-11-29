"""Config: load, save and first-run setup on top of platformdirs."""

from __future__ import annotations

import dataclasses
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import platformdirs

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - exercised on 3.10 only
    import tomli as tomllib

APP_NAME = "showprojects"

# Dirs that are never considered projects or scanned inside them.
DEFAULT_IGNORE = [
    "node_modules",
    ".git",
    "venv",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    ".tox",
    ".cache",
    "$RECYCLE.BIN",
    "System Volume Information",
]

DEFAULT_PROMPT_FN = input  # swappable so tests (and later Typer prompts) can replace it


@dataclass
class LlmConfig:
    provider: str = "none"
    model: str = ""
    base_url: str = ""
    api_key_env: str = ""


@dataclass
class Config:
    roots: list[str]
    ignore: list[str] = dataclasses.field(default_factory=lambda: list(DEFAULT_IGNORE))
    llm: LlmConfig = dataclasses.field(default_factory=LlmConfig)


def config_path() -> Path:
    return Path(platformdirs.user_config_dir(APP_NAME)) / "config.toml"


def cache_path() -> Path:
    return Path(platformdirs.user_cache_dir(APP_NAME)) / "cache.json"


def _load(data: bytes) -> dict:
    return tomllib.loads(data.decode("utf-8"))


def _parse(data: dict) -> Config:
    llm = data.get("llm", {})
    return Config(
        roots=[str(r) for r in data.get("roots", [])],
        ignore=[str(i) for i in data.get("ignore", DEFAULT_IGNORE)],
        llm=LlmConfig(
            provider=str(llm.get("provider", "none")),
            model=str(llm.get("model", "")),
            base_url=str(llm.get("base_url", "")),
            api_key_env=str(llm.get("api_key_env", "")),
        ),
    )


def try_load(path: Path | None = None) -> Config | None:
    """Load the config if it exists, else None. Never prompts, never writes."""
    path = path or config_path()
    if not path.exists():
        return None
    return _parse(_load(path.read_bytes()))


def load_or_create(path: Path | None = None, prompt_fn=DEFAULT_PROMPT_FN) -> Config:
    """Load the config, or run first-run setup and write it."""
    path = path or config_path()
    if path.exists():
        return _parse(_load(path.read_bytes()))
    cfg = first_run(prompt_fn)
    save_config(cfg, path)
    return cfg


def first_run(prompt_fn=DEFAULT_PROMPT_FN) -> Config:
    folder = prompt_fn("Path to your projects folder: ").strip()
    provider = prompt_fn("LLM provider [openai/anthropic/none]: ").strip().lower() or "none"
    while provider not in ("openai", "anthropic", "none"):
        provider = prompt_fn("Please choose openai, anthropic or none: ").strip().lower()
    while not folder:
        folder = prompt_fn("Path to your projects folder: ").strip()
    return Config(roots=[folder], ignore=list(DEFAULT_IGNORE), llm=LlmConfig(provider=provider))


def save_config(cfg: Config, path: Path | None = None) -> None:
    """Write config.toml. Only the env-var *name* for the API key is stored, never a key."""
    path = path or config_path()
    # json.dumps escapes exactly like TOML basic strings (backslashes, quotes, control chars)
    root_lines = "\n".join(f"    {json.dumps(root)}," for root in cfg.roots)
    ignore = ", ".join(json.dumps(i) for i in cfg.ignore)
    text = f"""# showprojects configuration
roots = [
{root_lines}
]
ignore = [{ignore}]

[llm]
provider = "{cfg.llm.provider}"
model = "{cfg.llm.model}"
base_url = "{cfg.llm.base_url}"
api_key_env = "{cfg.llm.api_key_env}"
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
