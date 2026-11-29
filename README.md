# showprojects

A terminal catalog of your coding projects. Run `showprojects` in any folder-tree you point it
at, and it prints one block per project: a one-line description, the tech stack, when you last
touched it, and its full path. New or changed projects refresh automatically — nothing to update by hand.

```text
webapp  ·  Node.js + React  ·  4d ago
  Dashboard for tracking habit streaks, built with Vite and Tailwind.
  C:\Users\you\Projects\webapp
```

## Install

```bash
pipx install showprojects
```

## Quick start

```bash
showprojects
```

On first run it asks for your projects folder and an LLM provider, writes the config, and lists
every project. From then on every run is automatic.

To change settings later, or set up the LLM properly, re-run setup at any time:

```bash
showprojects setup
```

It prompts for the projects folder and LLM settings (provider, model, base URL, env-var name for
the API key), showing your current values as defaults — press Enter to keep one. It only writes
the config; run `showprojects` to rescan. To use more than one projects folder, add folders to
the `roots` list.

Search across all your projects:

```bash
showprojects find react dashboard
```

`find` matches case-insensitively across name, summary, keywords, stack and path; all terms must
match.

## Configuration

Config lives in the standard platform location (`platformdirs.user_config_dir("showprojects")`)
and looks like `config.example.toml`. `showprojects setup` writes it interactively; edit it by
hand whenever:

```toml
roots = [ "C:/Users/you/Projects" ]   # each folder is scanned for direct subfolders
ignore = [ "node_modules", ".git", "venv" ]

[llm]
provider = "openai"       # openai | anthropic | none
model = "gpt-4o-mini"
base_url = ""             # for local/custom endpoints, e.g. http://localhost:11434/v1
api_key_env = "SHOWPROJECTS_API_KEY"   # env var NAME only — never the key itself
```

### LLM providers

Descriptions come from one provider over plain HTTP:

| Provider value | Works with |
|---|---|
| `openai` | OpenAI, Ollama (`http://localhost:11434/v1`), LM Studio, OpenRouter — anything chat-completions compatible |
| `anthropic` | Anthropic API (and compatible proxies via `base_url`) |
| `none` | No LLM — short generated descriptions instead |

**Local Ollama** — set `base_url = "http://localhost:11434/v1"`; no API key needed (leave
`api_key_env` pointing at an unset variable).

**Ollama Cloud** — set `base_url = "https://ollama.com/v1"` and pick a cloud model:

```toml
[llm]
provider = "openai"
base_url = "https://ollama.com/v1"
model = "z-ai/glm-4.6"
api_key_env = "SHOWPROJECTS_OLLAMA_KEY"
```

Create the key at ollama.com → account → API keys, then
`setx SHOWPROJECTS_OLLAMA_KEY "your-key"` and open a **new** terminal (`setx` doesn't affect the
current one). Any auth-requiring OpenAI-compatible endpoint follows the same pattern:
`base_url` + env var key.

With no provider configured, or when a call fails, you still get a one-line description
(stack + structure), the entry is marked *provisional*, and it retries on the next run. Provider
errors never crash the tool.

Verify the LLM connection with one tiny real call: `showprojects ping` prints the provider,
model, URL and whether the API-key env var is set in this shell, then reports the response and
latency — or the failure with a targeted hint (unset env var, Ollama not running, wrong base_url).

## Privacy

- The API key is read from the env var named in `api_key_env`; nothing secret is written to disk.
- Evidence sent to any provider (local ones included) never includes `.env`, `*.pem`, `*.key`,
  `secrets*` or `credentials*` files, and token-like strings are redacted first.
- The cache is a plain JSON file storing paths, fingerprints, summaries and keywords.

## How refresh works

Each project gets a fingerprint from its relative file paths plus the contents of manifest files
(`package.json`, `pyproject.toml`, `requirements.txt`, `build.gradle`) and READMEs. Editing code
inside existing files does not trigger a refresh; adding files or changing dependencies does.
`last-modified` is tracked separately.

## Development

```bash
pip install -e ".[dev]"
pytest
```

Python 3.10–3.13, Windows/macOS/Linux. Provider tests use a mocked HTTP transport — no real API
calls.

Secrets hygiene: this repo ships a [gitleaks](https://github.com/gitleaks/gitleaks) pre-commit
hook. Enable it with `pipx install pre-commit && pre-commit install`.

## License

MIT — see [LICENSE](LICENSE).
