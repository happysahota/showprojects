"""End-to-end tests: scan through the CLI, provider integration, and the find command."""

import json

from typer.testing import CliRunner

import showprojects.cli as cli
from showprojects.config import Config, LlmConfig
from showprojects.cli import app
from showprojects.providers import ProviderError

runner = CliRunner()


def setup_scan(tmp_path, monkeypatch, ignore=("node_modules",), provider_llm=None):
    roots = tmp_path / "projects"
    roots.mkdir()
    cfg = Config(roots=[str(roots)], ignore=list(ignore), llm=provider_llm or LlmConfig())
    monkeypatch.setattr(cli, "load_or_create", lambda prompt_fn: cfg)
    cache_file = tmp_path / "cache.json"
    monkeypatch.setattr(cli.cache_mod, "cache_path", lambda: cache_file)
    return roots, cfg, cache_file


def test_scan_prints_blocks_and_writes_cache(tmp_path, monkeypatch):
    roots, cfg, cache_file = setup_scan(tmp_path, monkeypatch)
    (roots / "webapp").mkdir()
    (roots / "webapp" / "package.json").write_text(
        '{"dependencies": {"react": "^18"}}', encoding="utf-8")
    (roots / "webapp" / "src").mkdir()
    (roots / "webapp" / "src" / "index.js").write_text("console.log(1)", encoding="utf-8")
    (roots / "notwebapp").mkdir()
    (roots / "notwebapp" / "requirements.txt").write_text("pyramid", encoding="utf-8")
    (roots / "node_modules").mkdir()  # in the ignore list -> not shown

    result = runner.invoke(app, [])
    assert result.exit_code == 0
    out = result.output
    assert "webapp" in out and "React" in out
    assert "provisional" in out  # no LLM configured -> deterministic fallback
    assert "notwebapp" in out and "node_modules" not in out
    assert str(roots / "webapp") in out  # full path on its own line

    saved = json.loads(cache_file.read_text(encoding="utf-8"))
    assert str(roots / "webapp") in saved
    assert saved[str(roots / "webapp")]["provisional"] is True


def test_scan_missing_root_warns(tmp_path, monkeypatch):
    roots, cfg, cache_file = setup_scan(tmp_path, monkeypatch)
    cfg.roots = [str(tmp_path / "does-not-exist")]
    result = runner.invoke(app, [])
    assert result.exit_code == 0
    assert "Warning" in result.output


class FakeProvider:
    name = "fake"

    def __init__(self, result=None, error=None):
        self.result = result or {"summary": "AI generated summary", "keywords": ["ai"]}
        self.error = error
        self.calls = []

    def summarize(self, evidence):
        self.calls.append(evidence)
        if self.error:
            raise self.error
        return self.result


def test_scan_with_provider_clears_provisional(tmp_path, monkeypatch):
    roots, cfg, cache_file = setup_scan(tmp_path, monkeypatch,
                                        provider_llm=LlmConfig(provider="openai"))
    (roots / "tool").mkdir()
    (roots / "tool" / "requirements.txt").write_text("flask", encoding="utf-8")
    fake = FakeProvider()
    monkeypatch.setattr(cli, "make_provider", lambda llm: fake)

    result = runner.invoke(app, [])
    assert result.exit_code == 0
    assert "AI generated summary" in result.output
    assert "provisional" not in result.output
    saved = json.loads(cache_file.read_text(encoding="utf-8"))
    assert saved[str(roots / "tool")]["provisional"] is False
    assert fake.calls and "flask" in fake.calls[0]


def test_scan_provider_failure_keeps_provisional(tmp_path, monkeypatch):
    roots, cfg, cache_file = setup_scan(tmp_path, monkeypatch,
                                        provider_llm=LlmConfig(provider="openai"))
    (roots / "tool").mkdir()
    (roots / "tool" / "requirements.txt").write_text("flask", encoding="utf-8")
    monkeypatch.setattr(cli, "make_provider",
                        lambda llm: FakeProvider(error=ProviderError("down")))
    result = runner.invoke(app, [])
    assert result.exit_code == 0  # never crashes on provider errors
    assert "retry next run" in " ".join(result.output.split())  # rich may wrap lines
    saved = json.loads(cache_file.read_text(encoding="utf-8"))
    assert saved[str(roots / "tool")]["provisional"] is True


def test_find_matches_across_fields(tmp_path, monkeypatch):
    roots, cfg, cache_file = setup_scan(tmp_path, monkeypatch)
    (roots / "greeter").mkdir()   # will be found uncached by find
    pre = {
        str(roots / "djblog"): {"fingerprint": "x", "provisional": False,
                                "summary": "A Django blogging site", "keywords": ["django"],
                                "stack": "Python + Django", "last_modified": None},
        str(roots / "rustlib"): {"fingerprint": "y", "provisional": False,
                                 "summary": "Web scraper", "keywords": ["http"],
                                 "stack": "Rust", "last_modified": None},
    }
    cache_file.write_text(json.dumps(pre), encoding="utf-8")

    # name match
    assert "greeter" in runner.invoke(app, ["find", "greeter"]).output
    # summary match
    out = runner.invoke(app, ["find", "blogging"]).output
    assert "djblog" in out and "rustlib" not in out
    # case-insensitive + stack match
    assert "djblog" in runner.invoke(app, ["find", "python"]).output
    # keywords match
    assert "rustlib" in runner.invoke(app, ["find", "HTTP"]).output
    # all terms must match
    both = runner.invoke(app, ["find", "django", "blogging"]).output
    assert "djblog" in both and "rustlib" not in both
    # no match
    assert "No matches" in runner.invoke(app, ["find", "zzz"]).output
