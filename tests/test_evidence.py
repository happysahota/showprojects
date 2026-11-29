"""Tests for the evidence builder: budget, sensitive-file skipping, redaction."""

from showprojects.evidence import BUDGET, build_evidence, is_sensitive, redact


def test_is_sensitive_rules(tmp_path):
    assert is_sensitive(tmp_path / ".env")
    assert is_sensitive(tmp_path / "secrets.py")
    assert is_sensitive(tmp_path / "credentials.json")
    assert is_sensitive(tmp_path / "server.pem")
    assert is_sensitive(tmp_path / "my.key")
    assert not is_sensitive(tmp_path / "keychain_helper.py")   # only prefix matches
    assert not is_sensitive(tmp_path / "main.py")


def test_budget_capped(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    for i in range(60):
        d = root / f"pkg{i}"
        d.mkdir()
        (d / "main.py").write_text("def f():\n    pass\n", encoding="utf-8")
    ev = build_evidence(root)
    assert len(ev) <= BUDGET and len(ev) > 500


def test_includes_name_deps_tree_snippet(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "package.json").write_text(
        '{"description": "A web thing", "dependencies": {"react": "^18"}}', encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "index.js").write_text("console.log('hello');\n", encoding="utf-8")
    ev = build_evidence(root)
    assert "Folder: proj" in ev
    assert "react" in ev
    assert "A web thing" in ev
    assert "console.log" in ev
    assert "index.js" in ev  # tree or entry point


def test_python_docstring_and_symbols(tmp_path):
    (tmp_path / "main.py").write_text(
        '"""Download webcomics."""\n\nclass Fetcher:\n    def run(self):\n        pass\n',
        encoding="utf-8")
    ev = build_evidence(tmp_path)
    assert "Download webcomics." in ev
    assert "Fetcher, run" in ev or "Fetcher" in ev


def test_sensitive_files_skipped(tmp_path):
    (tmp_path / ".env").write_text("SECRET_TOKEN=abcdef0123456789abcdef", encoding="utf-8")
    (tmp_path / "secrets.py").write_text("KEY=ghp_abcdefghijklmnopqrstuvwxyz012345", encoding="utf-8")
    (tmp_path / "main.py").write_text("print('hello')\n", encoding="utf-8")
    ev = build_evidence(tmp_path)
    assert "abcdef0123456789" not in ev
    assert "ghp_" not in ev
    assert "SECRET_TOKEN" not in ev
    assert "hello" in ev  # non-sensitive content still there


def test_redact_token_like_strings(tmp_path):
    (tmp_path / "main.py").write_text(
        "URL = 'https://hooks.example.com/aBc1_2-' + '/' * 0\n"
        "HOOK_TOKEN = 'xoxb-1234567890abcdefghijklmn'\n",
        encoding="utf-8")
    ev = build_evidence(tmp_path)
    assert "xoxb-" not in ev
    assert "[REDACTED]" in ev


def test_redact_unit():
    assert redact("short here") == "short here"
    assert redact("tok: ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ12") == "tok: [REDACTED]"
