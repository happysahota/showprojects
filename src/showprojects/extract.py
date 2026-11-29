"""Phase 2: deterministic extraction — stack, keywords, description, fingerprint."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Dirs pruned everywhere during scans (fingerprint + extraction).
SKIP_DIRS = {
    "node_modules", ".git", "venv", ".venv", "env", "__pycache__",
    ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build",
    ".idea", ".vscode", "site-packages", "vendor", "coverage", ".next", ".nuxt",
}

# Contents of these files feed the fingerprint, so a dependency bump refreshes
# the project but editing source inside existing files does not.
MANIFEST_CONTENT_FILES = (
    "package.json", "pyproject.toml", "build.gradle", "build.gradle.kts", "requirements.txt",
)
# Any README* / .about anywhere in the project also feeds the fingerprint.
README_NAMES = (".about", "README", "README.md", "README.rst", "README.txt")

# Known stacks by manifest.
KNOWN_DEPS = {
    "react": "React", "vue": "Vue", "svelte": "Svelte", "next": "Next.js",
    "nuxt": "Nuxt", "vite": "Vite", "express": "Express", "electron": "Electron",
    "django": "Django", "flask": "Flask", "fastapi": "FastAPI", "scrapy": "Scrapy",
}


def walk_files(project_dir: Path) -> list[Path]:
    """All file paths not under a skipped dir. Tolerant of permission errors."""
    out = []
    try:
        for dirpath, dirnames, filenames in os.walk(project_dir, onerror=lambda e: None):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for name in filenames:
                out.append(Path(dirpath) / name)
    except OSError:
        return []
    return out


def fingerprint(project_dir: Path) -> str:
    """Hash of sorted relative paths + manifest/README contents."""
    files = walk_files(project_dir)
    rel_named: dict[str, str] = {}
    for f in files:
        rel = f.relative_to(project_dir).as_posix()
        name = f.name
        if name in MANIFEST_CONTENT_FILES or name in README_NAMES or name.startswith("README"):
            try:
                rel_named[rel] = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                rel_named[rel] = ""
    payload = json.dumps(
        {
            "files": sorted(f.relative_to(project_dir).as_posix() for f in files),
            "manifests": [(r, rel_named[r]) for r in sorted(rel_named)],
        }
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def last_modified(project_dir: Path) -> datetime | None:
    """Newest file mtime, excluding skipped dirs. Stored separately from the fingerprint."""
    latest = None
    for f in walk_files(project_dir):
        try:
            m = f.stat().st_mtime
        except OSError:
            continue
        if latest is None or m > latest:
            latest = m
    if latest is None:
        return None
    return datetime.fromtimestamp(latest, tz=timezone.utc)


def parse_json_or_none(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None


def parse_pyproject_deps(path: Path) -> list[str]:
    if path.name == "requirements.txt":
        deps = []
        try:
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if line and not line.startswith(("#", "-")):
                    deps.append(line.split("==")[0].split(">=")[0].split("[")[0].strip().lower())
        except OSError:
            pass
        return deps
    # pyproject.toml: project.dependencies or poetry style
    if sys.version_info >= (3, 11):
        import tomllib
    else:
        import tomli as tomllib
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return []
    deps = []
    proj = data.get("project", {})
    for d in proj.get("dependencies", []):
        if isinstance(d, str):
            deps.append(d.split("==")[0].split(">=")[0].split("[")[0].split("<")[0].strip().lower())
    poetry = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
    if isinstance(poetry, dict):
        deps += [str(k).lower() for k in poetry if k != "python"]
    return deps


def detect_stack(project_dir: Path, files: list[Path]) -> str | None:
    names = {f.name for f in files}
    frameworks = []
    if "package.json" in names:
        frameworks.append("Node.js")
        data = parse_json_or_none(project_dir / "package.json") or {}
        for dep in list(data.get("dependencies", {})) + list(data.get("devDependencies", {})):
            if dep.lower() in KNOWN_DEPS:
                frameworks.append(KNOWN_DEPS[dep.lower()])
        if "tsconfig.json" in names:
            frameworks.append("TypeScript")
    if "pyproject.toml" in names or "requirements.txt" in names:
        frameworks.append("Python")
        for src in ("pyproject.toml", "requirements.txt"):
            for dep in parse_pyproject_deps(project_dir / src):
                if dep in KNOWN_DEPS:
                    frameworks.append(KNOWN_DEPS[dep])
    if "go.mod" in names:
        frameworks.append("Go")
    if "build.gradle" in names or "build.gradle.kts" in names:
        frameworks.append("Kotlin" if "build.gradle.kts" in names else "Java")
    if "Cargo.toml" in names:
        frameworks.append("Rust")
    if "Gemfile" in names:
        frameworks.append("Ruby")
    deduped = list(dict.fromkeys(frameworks))
    return " + ".join(deduped) if deduped else None


EXT_NAMES = {
    ".py": "Python file", ".js": "JavaScript file", ".ts": "TypeScript file",
    ".jsx": "JavaScript file", ".tsx": "TypeScript file", ".java": "Java file",
    ".c": "C file", ".cpp": "C++ file", ".rs": "Rust file", ".go": "Go file",
    ".rb": "Ruby file", ".php": "PHP file", ".kt": "Kotlin file", ".cs": "C# file",
    ".ipynb": "notebook", ".html": "HTML file", ".md": "Markdown file",
    ".txt": "text file", ".pdf": "PDF", ".png": "image", ".jpg": "image",
    ".jpeg": "image", ".gif": "image", ".svg": "image", ".webp": "image",
    ".sh": "script", ".ps1": "script", ".bat": "script", ".sql": "SQL file",
    ".json": "data file", ".toml": "config file", ".yaml": "config file",
    ".yml": "config file", ".csv": "data file",
}


def describe_files(files: list[Path], project_dir: Path) -> str:
    counts: dict[str, int] = {}
    for f in files:
        label = EXT_NAMES.get(f.suffix.lower(), f.suffix.lstrip(".").lower() or "other")
        counts[label] = counts.get(label, 0) + 1
    return ", ".join(
        f"{n} {label}{'' if n == 1 else 's'}"
        for label, n in sorted(counts.items(), key=lambda kv: -kv[1])
    )


def lone_python_docstring(files: list[Path], project_dir: Path) -> str | None:
    """First line of the module docstring when the folder is a single .py file."""
    if len(files) != 1 or files[0].suffix.lower() != ".py":
        return None
    try:
        tree = ast.parse(files[0].read_bytes()[:64 * 1024])
        doc = ast.get_docstring(tree)
    except Exception:
        return None
    if not doc:
        return None
    return doc.strip().splitlines()[0][:100]


def extract(project_dir: Path) -> dict:
    """Deterministic fallback description. Returns {stack, keywords, description}."""
    files = walk_files(project_dir)
    stack = detect_stack(project_dir, files)
    top_dirs = sorted(
        {
            f.relative_to(project_dir).parts[0]
            for f in files
            if len(f.relative_to(project_dir).parts) > 1
        }
    )[:4]
    if stack:
        description = f"{stack} project"
        if top_dirs:
            description += f" ({', '.join(top_dirs)})"
    elif files:
        description = describe_files(files, project_dir)
        hint = lone_python_docstring(files, project_dir)
        if hint:
            description = f"{hint} ({description})"
    else:
        description = "Empty folder"
    keywords = [project_dir.name, stack] if stack else [project_dir.name]
    # file names help find in manifest-less folders, capped to keep JSON small
    if not stack:
        keywords += [f.name for f in sorted(files)[:3]]
    keywords = [k for k in keywords if k]
    return {"stack": stack or "", "keywords": keywords, "description": description}
