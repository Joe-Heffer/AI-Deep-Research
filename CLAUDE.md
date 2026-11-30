# Local deep research

Resumable research pipeline on local models (llama.cpp Vulkan). Defaults target an 8 GB GPU and 16 GB RAM.

## Commands
- `uv run pytest` and `uv run ruff check .` (no network or model needed)
- `uv run pre-commit run --all-files` (lint, format and file checks, as in CI)
- `uv run research doctor`
- `scripts/start-searxng.sh`; `scripts/install-llama.sh`; `scripts/download-models.py NAME`

## Invariants
- Every model or network call in `pipeline/` goes through `Context.step` with a stable key.
  Code between steps must be deterministic, or resumed jobs diverge. Changing a key or a
  step's result shape breaks jobs that are already half done.
- The model never chooses URLs and has no tools. All fetching goes through `net.Fetcher`.
- Evidence is stored only if `text.find_quote` locates it in the source.
- Any model or web text written to a report passes through `text.sanitise`.
- Only search queries and page requests leave the machine. Never add personal details
  (email, name) to outgoing requests. Cloud search stays off unless a key is set.
- Reports in `reports/` contain untrusted web text.
- `config/*.default.toml` are shared defaults. Machine-specific settings go in the git-ignored
  `config/research.toml` and `config/models.toml`; machine notes go in `CLAUDE.local.md`.
- llama-server defaults to port 8090 and SearXNG to 8888.
