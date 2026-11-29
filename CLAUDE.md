Project: showprojects, a Python CLI (Typer + Rich) that lists project folders with a one-line description, tech stack, last-modified time, and full path, so I can remember what each project is and where it lives. Installable by anyone with pipx install showprojects. Works on Windows, macOS, and Linux.

Commands: only showprojects and showprojects find <terms>. Running showprojects scans direct subfolders of each configured root and prints one block per project: name, stack, last-modified, one-line summary, and the full path on its own line. New or changed projects refresh automatically (with a spinner); nothing else needs to be run. find searches name, summary, keywords, stack, and path, case-insensitive, matching all terms.

Config and cache: use platformdirs for config and cache locations and pathlib everywhere, with no hardcoded paths. Config holds roots, an ignore list, and an [llm] section (provider, model, base_url, api_key_env). It stores the env var name, never the key. On first run with no config, prompt for the projects folder and the provider, then write the config. Cache is JSON keyed by project path. Each entry has a fingerprint, summary, keywords, stack, and a provisional flag.

Fingerprint: hash of the sorted relative file paths (ignoring node_modules, .git, venv, and so on) plus the contents of manifest files (package.json, pyproject.toml, build.gradle, requirements.txt) and README/.about. Editing code inside existing files must not trigger a refresh. Store last-modified separately.

Summaries: build evidence from folder name, manifest dependencies, directory tree (2 to 3 levels), entry-point snippets, docstrings, and symbol names, within a 4 to 6 KB budget. Skip sensitive files (.env, *.pem, *.key, secrets*, credentials*) and redact token-like strings for every provider, local included. If no provider is configured or a call fails, print one friendly line, use a deterministic fallback description (stack plus top-level structure, or "Empty folder"), and mark it provisional so it retries next run. Never crash on provider errors.

Providers (phase 4): define a Provider interface with summarize(evidence) -> {summary, keywords} and three adapters using raw httpx: openai-compatible (covers OpenAI, Ollama local and cloud, LM Studio, OpenRouter), anthropic, and none (default). Use one tolerant JSON parser with a single retry. Test with a mocked HTTP server and a fake provider, with no real API calls in CI.

Secrets: never commit secrets. Add .gitignore, config.example.toml, and a gitleaks pre-commit hook.

Git: never commit or push anything yourself. The user reviews and commits. Prepare the changes and suggest a commit message only.

Phases: 1 skeleton and config, 2 deterministic extraction, 3 cache and fingerprint, 4 evidence builder and providers, 5 find, 6 packaging and first-run setup, 7 README, LICENSE (MIT) and CI test matrix across OSes and Python 3.10 to 3.13, 8 tag-triggered PyPI release with trusted publishing. Finish and test each phase before starting the next.