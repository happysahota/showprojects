"""Tests for the cache and the fingerprint-based refresh behaviour."""

from showprojects.cache import fresh_entry, is_fresh, load_cache, save_cache
from showprojects.cli import scan_project


def test_missing_cache_file_is_empty(tmp_path):
    assert load_cache(tmp_path / "nope.json") == {}


def test_roundtrip(tmp_path):
    path = tmp_path / "cache.json"
    save_cache({"a": fresh_entry("fp", "Python", ["k"], "sum", "2024-01-01T00:00:00+00:00")}, path)
    loaded = load_cache(path)
    assert loaded["a"]["fingerprint"] == "fp"
    assert loaded["a"]["provisional"] is True


def test_corrupt_cache_is_empty(tmp_path):
    path = tmp_path / "cache.json"
    path.write_text("{not json", encoding="utf-8")
    assert load_cache(path) == {}


def test_is_fresh_rules():
    entry = {"fingerprint": "fp", "provisional": False, "summary": "real"}
    assert is_fresh(entry, "fp") is True
    assert is_fresh(entry, "other") is False     # changed project -> refresh
    assert is_fresh(None, "fp") is False
    provisional = {"fingerprint": "fp", "provisional": True}
    assert is_fresh(provisional, "fp") is False  # provisional never reused


def test_scan_creates_provisional_entry(tmp_path):
    proj = tmp_path / "myproj"
    proj.mkdir()
    (proj / "requirements.txt").write_text("flask==2.0", encoding="utf-8")
    cache = {}
    entry, refreshed = scan_project(proj, cache)
    assert refreshed and entry["provisional"]
    assert "Flask" in entry["stack"]
    from showprojects.extract import extract as extract_fn
    assert entry["summary"] == extract_fn(proj)["description"]  # deterministic fallback


def test_scan_unchanged_reuses_existing_summary(tmp_path):
    proj = tmp_path / "myproj"
    proj.mkdir()
    (proj / "requirements.txt").write_text("flask==2.0", encoding="utf-8")
    entry0, _ = scan_project(proj, {})
    cache = {str(proj): dict(entry0, provisional=False, summary="LLM summary")}
    entry, refreshed = scan_project(proj, cache)
    assert not refreshed
    assert entry["summary"] == "LLM summary"          # kept: fingerprint matches
    assert entry["provisional"] is False


def test_manifest_edit_triggers_refresh(tmp_path):
    proj = tmp_path / "myproj"
    proj.mkdir()
    (proj / "requirements.txt").write_text("flask==2.0", encoding="utf-8")
    (proj / "app.py").write_text("print(1)", encoding="utf-8")
    cache = {}
    fp1 = scan_project(proj, cache)[0]["fingerprint"]
    # real summary in cache, then edit code inside an existing file -> no refresh
    cache[str(proj)] = {"fingerprint": fp1, "provisional": False, "summary": "real one",
                        "keywords": [], "stack": "Python + Flask", "last_modified": None}
    (proj / "app.py").write_text("print(2)", encoding="utf-8")
    entry, refreshed = scan_project(proj, cache)
    assert not refreshed and entry["summary"] == "real one"
    # dependency bump -> refresh back to a provisional fallback
    (proj / "requirements.txt").write_text("flask==2.1", encoding="utf-8")
    entry, refreshed = scan_project(proj, cache)
    assert refreshed and entry["provisional"]


def test_dep_bump_changes_fingerprint(tmp_path):
    proj = tmp_path / "myproj"
    proj.mkdir()
    (proj / "package.json").write_text('{"dependencies": {}}', encoding="utf-8")
    cache = {}
    fp1 = scan_project(proj, cache)[0]["fingerprint"]
    (proj / "package.json").write_text('{"dependencies": {"react": "^18"}}', encoding="utf-8")
    fp2 = scan_project(proj, cache)[0]["fingerprint"]
    assert fp1 != fp2


def test_last_modified_is_iso_string(tmp_path):
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / "a.py").write_text("x", encoding="utf-8")
    entry, _ = scan_project(proj, {})
    from datetime import datetime
    datetime.fromisoformat(entry["last_modified"])  # must not raise
