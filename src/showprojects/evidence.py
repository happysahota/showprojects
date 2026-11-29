"""Phase 4: evidence builder — a compact, redacted, budget-capped text blurb per project."""

from __future__ import annotations

import re
from pathlib import Path

from .extract import SKIP_DIRS, parse_json_or_none, parse_pyproject_deps, walk_files

BUDGET = 6000  # evidence text is capped here, spec asks for 4-6 KB

SENSITIVE_NAMES = {".env", ".env.local", ".env.production"}
SENSITIVE_PREFIXES = ("secrets", "credentials")
SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".pfx")

MANIFEST_FILES = ("package.json", "pyproject.toml", "requirements.txt",
                  "build.gradle", "build.gradle.kts")
ENTRY_FILES = ("main.py", "app.py", "cli.py", "manage.py", "server.py",
               "index.js", "index.ts", "main.js", "main.ts", "main.go", "main.rs")

# 25+ char blobs of key-alphabet chars; redacted only when they look token-like
# (contain a digit, or start with a known secret prefix), so long folder names survive.
REDACT_RE = re.compile(r"[A-Za-z0-9_\-./+=]{25,}")
SECRET_PREFIXES = ("ghp_", "sk-", "xoxb-", "xoxp-", "anthropic")
DOCSTRING_RE = re.compile(r'"""(.{5,300}?)"""', re.S)
SYMBOL_RE = re.compile(r"^(?:def|class)\s+([A-Za-z_]\w*)", re.M)


def is_sensitive(path: Path) -> bool:
    name = path.name.lower()
    return (name in SENSITIVE_NAMES
            or name.startswith(SENSITIVE_PREFIXES)
            or name.endswith(SENSITIVE_SUFFIXES))


def redact(text: str) -> str:
    def repl(match: re.Match) -> str:
        blob = match.group(0)
        if any(c.isdigit() for c in blob) or blob.lower().startswith(SECRET_PREFIXES):
            return "[REDACTED]"
        return blob

    return REDACT_RE.sub(repl, text)


def tree_lines(project_dir: Path, depth: int = 3, max_lines: int = 100) -> list[str]:
    lines: list[str] = []

    def rec(d: Path, prefix: str, level: int) -> None:
        if len(lines) >= max_lines or level > depth:
            return
        try:
            entries = sorted(d.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            return
        for e in entries:
            if len(lines) >= max_lines:
                break
            if e.name in SKIP_DIRS:
                continue
            lines.append(prefix + e.name + ("/" if e.is_dir() else ""))
            if e.is_dir():
                rec(e, prefix + "  ", level + 1)

    rec(project_dir, "", 1)
    return lines


def _first_lines(path: Path, n: int) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[:n]
    except OSError:
        return ""
    return "\n".join(lines)


def _deps(project_dir: Path, files: list[Path]) -> list[str]:
    deps: list[str] = []
    for f in files:
        if f.name == "package.json":
            data = parse_json_or_none(f) or {}
            deps += [str(k) for k in data.get("dependencies", {})]
        elif f.name in ("pyproject.toml", "requirements.txt"):
            deps += parse_pyproject_deps(f)
    return sorted(set(deps))[:40]


def _docstrings_and_symbols(files: list[Path]) -> list[str]:
    out = []
    py_files = [f for f in files if f.suffix == ".py" and not is_sensitive(f)][:4]
    for f in py_files:
        text = _first_lines(f, 120)
        syms = SYMBOL_RE.findall(text)[:15]
        if syms:
            out.append(f"{f.name}: " + ", ".join(syms))
        m = DOCSTRING_RE.search(text)
        if m:
            out.append(f"{f.name} docstring: {' '.join(m.group(1).split())[:200]}")
    return out


def build_evidence(project_dir: Path) -> str:
    files = walk_files(project_dir)
    parts: list[str] = [f"Folder: {project_dir.name}"]

    deps = _deps(project_dir, files)
    if deps:
        parts.append("Dependencies: " + ", ".join(deps))

    names = {f.name: f for f in files}
    pkg = names.get("package.json")
    if pkg:
        data = parse_json_or_none(pkg) or {}
        if str(data.get("description", "")).strip():
            parts.append(f"Description: {data['description']}")
    readme = next((names[n] for n in
                   ("README.md", "README.rst", "README.txt", "README") if n in names), None)
    if readme:
        parts.append("README (head):\n" + _first_lines(readme, 15))

    parts.append("Tree:\n" + "\n".join(tree_lines(project_dir)))

    included = 0
    for entry in ENTRY_FILES:
        if included >= 2:
            break
        f = names.get(entry) or names.get(f"src/{entry}")
        if f and not is_sensitive(f):
            parts.append(f"Entry point {f.name} (head):\n" + _first_lines(f, 25))
            included += 1

    parts += _docstrings_and_symbols(files)

    evidence = redact("\n\n".join(parts))
    return evidence[:BUDGET]
