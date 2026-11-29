"""Tests for deterministic extraction and the fingerprint."""

from datetime import datetime

from showprojects.extract import fingerprint, last_modified, extract, walk_files


def make_project(tmp_path, name="proj", manifests=None, files=None, dirs=()):
    root = tmp_path / name
    root.mkdir()
    for fname, content in (manifests or {}).items():
        p = root / fname
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    for fname, content in (files or {}).items():
        p = root / fname
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    for d in dirs:
        (root / d).mkdir(parents=True, exist_ok=True)
    return root


def test_empty_folder(tmp_path):
    root = make_project(tmp_path)
    assert extract(root)["description"] == "Empty folder"
    assert fingerprint(root)  # empty tree still hashes


def test_node_react_stack(tmp_path):
    root = make_project(tmp_path, manifests={
        "package.json": '{"dependencies": {"react": "^18", "react-dom": "^18"}}',
        "tsconfig.json": '{}',
    })
    e = extract(root)
    assert "Node.js" in e["stack"] and "React" in e["stack"] and "TypeScript" in e["stack"]
    assert e["keywords"] == ["proj", e["stack"]]
    assert "React" in e["description"] or "Node.js" in e["description"]


def test_python_fastapi_stack(tmp_path):
    root = make_project(tmp_path, manifests={
        "pyproject.toml": '[project]\nname = "x"\ndependencies = ["fastapi==1.0", "uvicorn"]',
    })
    e = extract(root)
    assert e["stack"] == "Python + FastAPI"


def test_requirements_txt(tmp_path):
    root = make_project(tmp_path, manifests={
        "requirements.txt": "# comment\nflask==2.3\nsomething>=1.0\n",
    })
    e = extract(root)
    assert "Python + Flask" in e["stack"]


def test_unknown_stack_fallback(tmp_path):
    root = make_project(tmp_path, files={"src/main.rs": "fn main() {}"})
    e = extract(root)
    assert e["stack"] == "" and e["description"] == "1 Rust file"
    assert e["keywords"] == ["proj", "main.rs"]


def test_no_manifest_describes_file_types(tmp_path):
    root = make_project(tmp_path, files={"vision.py": "x = 1", "a.png": "", "b.jpg": ""})
    e = extract(root)
    assert e["description"] == "2 images, 1 Python file"
    assert e["keywords"] == ["proj", "a.png", "b.jpg", "vision.py"]


def test_lone_python_docstring(tmp_path):
    root = make_project(tmp_path, files={"one.py": '"""Screenshot analysis demo."""\nx = 1\n'})
    e = extract(root)
    assert e["description"] == "Screenshot analysis demo. (1 Python file)"
    assert e["keywords"] == ["proj", "one.py"]


def test_fingerprint_ignores_code_edits(tmp_path):
    root = make_project(tmp_path, manifests={"package.json": '{"dependencies": {}}'},
                        files={"src/index.js": "console.log(1)"})
    fp1 = fingerprint(root)
    (root / "src" / "index.js").write_text("console.log(2); // edited", encoding="utf-8")
    assert fingerprint(root) == fp1


def test_fingerprint_changes_on_manifest_change(tmp_path):
    root = make_project(tmp_path, manifests={"package.json": '{"dependencies": {}}'})
    fp1 = fingerprint(root)
    (root / "package.json").write_text('{"dependencies": {"react": "^18"}}', encoding="utf-8")
    assert fingerprint(root) != fp1


def test_fingerprint_changes_when_file_added_or_removed(tmp_path):
    root = make_project(tmp_path, files={"a.py": "x = 1"})
    fp1 = fingerprint(root)
    (root / "b.py").write_text("y = 2", encoding="utf-8")
    fp2 = fingerprint(root)
    assert fp2 != fp1
    (root / "b.py").unlink()
    assert fingerprint(root) == fp1


def test_fingerprint_ignores_skipped_dirs(tmp_path):
    root = make_project(tmp_path, manifests={"package.json": "{}"},
                        files={"node_modules/left-pad/index.js": "junk"})
    fp1 = fingerprint(root)
    (root / "node_modules" / "left-pad" / "more.js").write_text("more junk", encoding="utf-8")
    assert fingerprint(root) == fp1
    # and the whole dir is invisible to walks
    assert all("node_modules" not in str(f) for f in walk_files(root))


def test_readme_change_refreshes_fingerprint(tmp_path):
    root = make_project(tmp_path, manifests={"pyproject.toml": ""},
                        files={"README.md": "old"})
    fp1 = fingerprint(root)
    (root / "README.md").write_text("new docs", encoding="utf-8")
    (root / "nested" / ".about").mkdir(parents=True, exist_ok=True)
    (root / "nested" / "README.rst").write_text("nested", encoding="utf-8")
    assert fingerprint(root) != fp1


def test_fingerprint_stable_across_mtime_changes(tmp_path):
    root = make_project(tmp_path, files={"a.py": "x = 1"})
    fp1 = fingerprint(root)
    import os
    os.utime(root / "a.py", (0, 0))
    assert fingerprint(root) == fp1


def test_last_modified(tmp_path):
    root = make_project(tmp_path, files={"a.py": "x"})
    lm = last_modified(root)
    assert isinstance(lm, datetime) and lm.tzinfo is not None


def test_last_modified_empty(tmp_path):
    root = make_project(tmp_path)
    assert last_modified(root) is None
