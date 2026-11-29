"""CLI entry point. Phase 1 skeleton: scan configured roots and print project blocks."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import typer
from rich.console import Console

from . import cache as cache_mod
from . import extract as extract_mod
from .config import Config, cache_path, load_or_create
from .evidence import build_evidence
from .providers import ProviderError, make_provider

app = typer.Typer(add_completion=False, invoke_without_command=True)
console = Console()
err_console = Console(stderr=True)


def _typer_prompt(text: str) -> str:
    if text.startswith("LLM provider"):
        return typer.prompt(text, default="none", show_default=True)
    return typer.prompt(text)


def rel_time(dt: datetime | None) -> str:
    if dt is None:
        return "unknown"
    secs = (datetime.now(tz=timezone.utc) - dt).total_seconds()
    if secs < 90:
        return "just now"
    mins = secs / 60
    if mins < 90:
        return f"{int(mins)}m ago"
    hours = mins / 60
    if hours < 36:
        return f"{int(round(hours))}h ago"
    return f"{int(round(hours / 24))}d ago"


def scan_project(project_dir: Path, cache: dict) -> tuple[dict, bool]:
    """Return (entry, refreshed). Reuses cached data when the fingerprint matches."""
    key = str(project_dir)
    fp = extract_mod.fingerprint(project_dir)
    lm = extract_mod.last_modified(project_dir)
    lm_iso = lm.isoformat() if lm else None
    entry = cache.get(key)
    if cache_mod.is_fresh(entry, fp):
        entry["last_modified"] = lm_iso
        cache[key] = entry
        return entry, False
    stack, keywords, description = "", [], ""
    try:
        result = extract_mod.extract(project_dir)
        stack, keywords, description = result["stack"], result["keywords"], result["description"]
    except OSError:
        pass
    entry = cache_mod.fresh_entry(fp, stack, keywords, description, lm_iso)
    cache[key] = entry
    return entry, True


def run_scan(cfg: Config, cache_file: Path | None = None) -> None:
    cache = cache_mod.load_cache(cache_file)
    provider = make_provider(cfg.llm)
    shown = failed = provisional = 0
    for root in cfg.roots:
        root_path = Path(root).expanduser()
        if not root_path.is_dir():
            err_console.print(f"[yellow]Warning:[/] root not found: {root}")
            continue
        subdirs = sorted(
            c for c in root_path.iterdir() if c.is_dir() and c.name not in cfg.ignore
        )
        with console.status(f"Checking {len(subdirs)} projects…") as status:
            for i, child in enumerate(subdirs):
                status.update(f"[{i + 1}/{len(subdirs)}] {child.name}")
                entry, refreshed = scan_project(child, cache)
                if refreshed and provider is not None:
                    try:
                        result = provider.summarize(build_evidence(child))
                        entry["summary"] = result["summary"]
                        entry["keywords"] = result["keywords"]
                        entry["provisional"] = False
                    except ProviderError:
                        failed += 1
                if entry.get("provisional"):
                    provisional += 1
                shown += 1
                _print_block(child, entry)
    if shown == 0:
        console.print("No projects found.")
    elif provisional and provider is None:
        console.print("[dim]No LLM provider configured — showing generated descriptions "
                      "for now; configure one to improve them.[/]")
    elif failed:
        console.print(f"[yellow]{cfg.llm.provider} couldn't summarize {failed} project(s) — "
                      "using short descriptions; they'll retry next run.[/]")
    cache_mod.save_cache(cache, cache_file)


def find_projects(cfg: Config, terms: list[str], cache_file: Path | None = None) -> int:
    """Search name, summary, keywords, stack and path; all terms must match."""
    cache = cache_mod.load_cache(cache_file)
    # pick up projects created or moved since the last scan (deterministic, no LLM)
    for root in cfg.roots:
        root_path = Path(root).expanduser()
        if not root_path.is_dir():
            continue
        for child in root_path.iterdir():
            if child.is_dir() and child.name not in cfg.ignore and str(child) not in cache:
                scan_project(child, cache)
    cache_mod.save_cache(cache, cache_file)

    needles = [t.lower() for t in terms]
    matches = []
    for key, entry in sorted(cache.items()):
        name = Path(key).name
        hay = " ".join([
            name, str(entry.get("summary", "")), str(entry.get("stack", "")),
            ",".join(str(k) for k in entry.get("keywords", [])), key,
        ]).lower()
        if all(t in hay for t in needles):
            matches.append((Path(key), entry))
    for path, entry in matches:
        _print_block(path, entry)
    if not matches:
        console.print("No matches found.")
    return len(matches)


def _print_block(path: Path, entry: dict) -> None:
    lm = None
    if entry.get("last_modified"):
        try:
            lm = datetime.fromisoformat(entry["last_modified"])
        except ValueError:
            pass
    stack = f"  ·  [cyan]{entry['stack']}[/]" if entry.get("stack") else ""
    title = f"[bold]{path.name}[/]{stack}  ·  {rel_time(lm)}"
    if entry.get("provisional"):
        title += "  [dim](provisional)[/]"
    console.print(title)
    console.print(f"  {entry.get('summary', '')}", soft_wrap=True)
    console.print(f"  [dim]{path}[/]", soft_wrap=True)
    console.print()


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    """List project folders in your configured roots with a one-line description."""
    if ctx.invoked_subcommand is not None:
        return  # subcommands (find, ...) take over
    cfg: Config = _setup()
    run_scan(cfg)


def _setup() -> Config:
    """Load the config, running first-run setup on the first launch (phase 6)."""
    try:
        return load_or_create(prompt_fn=_typer_prompt)
    except EOFError:
        console.print("Setup cancelled — no interactive input available.")
        raise typer.Exit(1) from None


@app.command()
def find(terms: list[str] = typer.Argument(help="All terms must match; case-insensitive.")):
    """Search projects by name, summary, keywords, stack and path."""
    cfg = _setup()
    find_projects(cfg, terms)


if __name__ == "__main__":
    main()
