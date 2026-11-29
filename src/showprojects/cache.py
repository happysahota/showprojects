"""Phase 3: cache. JSON keyed by project path; each entry carries a fingerprint."""

from __future__ import annotations

import json
from pathlib import Path

from .config import cache_path


def load_cache(path: Path | None = None) -> dict:
    path = path or cache_path()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_cache(cache: dict, path: Path | None = None) -> None:
    path = path or cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, indent=2), encoding="utf-8")


def fresh_entry(fingerprint: str, stack: str, keywords: list[str], summary: str,
                last_modified: str | None = None) -> dict:
    """A new entry, provisional until a real summary replaces the deterministic one."""
    return {
        "fingerprint": fingerprint,
        "stack": stack,
        "keywords": keywords,
        "summary": summary,
        "provisional": True,
        "last_modified": last_modified,
    }


def is_fresh(entry: dict | None, fingerprint: str) -> bool:
    """Reusable when the fingerprint matches and a real (non-provisional) summary exists."""
    return bool(entry) and entry["fingerprint"] == fingerprint and not entry.get("provisional")
