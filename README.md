# Local deep research

[![CI](https://github.com/Joe-Heffer/AI-Deep-Research/actions/workflows/ci.yml/badge.svg)](https://github.com/Joe-Heffer/AI-Deep-Research/actions/workflows/ci.yml)

Deep research that runs on your own machine, slowly, in the background. A local model plans
the research, reads web pages and papers, collects quotes, writes a report and checks every
claim against its sources. Jobs survive crashes and reboots.

## Setup

Needs Linux, Docker, [uv](https://docs.astral.sh/uv/), curl and a Vulkan driver.

```bash
uv sync
scripts/install-llama.sh                          # pinned llama.cpp (Vulkan), no root
scripts/download-models.py qwen35-9b gemma4-26b   # about 19 GB
scripts/start-searxng.sh                          # private search on 127.0.0.1:8888
uv run research doctor
```

The default models were chosen for a modest machine (8 GB GPU, 16 GB RAM). See
[docs/models.md](docs/models.md) for measured speeds.

## Configure

The defaults are in two files:

| File | Contents |
|---|---|
| `config/research.default.toml` | Ports, search, overnight window, profiles, budgets |
| `config/models.default.toml` | Pinned llama.cpp build and model downloads |

To change something, create `config/research.toml` or `config/models.toml` containing only the
keys that differ. Git ignores both. Tables are merged key by key; other values, including
lists such as `server_args`, are replaced whole. For example:

```toml
# config/research.toml
[schedule]
window = "01:00-07:00"

[profiles.day]          # fix the CPU thread count instead of letting llama.cpp choose
server_args = ["--cache-type-k", "q8_0", "--cache-type-v", "q8_0", "--threads", "6"]

[budgets.mine]          # a new preset: research new "..." -b mine
subquestions = 6
queries = 4
results = 10
pages_per_query = 3
max_pages = 60
chunks_per_page = 6
rounds = 2
evidence_per_section = 28
max_hours = 6.0
```

## Use

```bash
uv run research new "How do heat pumps perform in poorly insulated UK homes?"
uv run research worker            # or run it as a service, below
uv run research list
uv run research status 1
uv run research show 1            # also saved in reports/
```

| Option | Meaning |
|---|---|
| `-p day` (default) | 9B model; runs straight away at low priority |
| `-p deep` | 26B model; runs 23:00-08:00 only; needs most applications closed |
| `-p deep-alt` | 35B model for comparison (download `qwen36-35b` first) |
| `-b quick` / `standard` / `thorough` | About 4 / 30 / 80 pages at most |
| `--now` | Ignore the overnight window |
| `--approve` | Stop after planning so you can edit: `research plan ID`, `research approve ID` |
| `--no-academic` | Web search only, without arXiv and OpenAlex |

`pause`, `resume` and `cancel` take a job ID. A pause takes effect when the current model
call finishes. Profiles, budgets and the time window can be [configured](#configure).

## Run in the background

```bash
scripts/install-services.sh              # starts now and at each login
journalctl --user -u research-worker -f
scripts/install-services.sh --remove
```

The worker loads a model only when there is work, blocks system sleep while a job runs
(it cannot wake a machine that is already asleep), and sends a desktop notification when
done. It runs only while you are logged in unless you enable lingering
(`loginctl enable-linger`).

## What a report tells you

Each sentence links to numbered references with the exact quotes behind it. Quotes are
checked by code to exist in the downloaded text. A model then judges whether they support the
sentence; weak ones are reworded, flagged or removed. The same model writes and judges, and a
source can itself be wrong, so check anything that matters.

## Privacy and safety

- Models run locally. Search queries go to search engines (through SearXNG, and to arXiv and
  OpenAlex); page requests go to the sites read. Your VPN, if any, applies as usual.
- Brave or Tavily are used only if you put a key in `.env`, and only when SearXNG returns
  few results. They receive the query.
- Web pages are untrusted: the model has no tools, private network addresses are blocked, and
  links and HTML are stripped from model and page text in reports.
- The optional Claude Code skill (`.claude/skills/deep-research`) lets Claude operate the
  tool. Anything Claude reads, including reports, goes to Anthropic.

## Evaluate and tune

```bash
uv run research bench --profile day
uv run research bench --profile deep -- --n-gpu-layers 20     # try extra server flags
uv run research eval-queue --profile day && uv run research worker --once
uv run research eval-score
uv run research eval-judge -p day     # does the model catch unsupported claims?
```

## Develop

```bash
uv sync
uv run pre-commit install                 # run the checks on each commit
uv run pre-commit run --all-files         # lint, format and file checks
uv run pytest                             # no network or model needed
```

CI runs the same checks and tests on pull requests and on pushes to `main`.

## Layout

```
config/     default settings, pinned downloads      prompts/   one template per stage
src/        pipeline, search, fetch, worker, CLI    tests/     offline tests
scripts/    install, download, services             evals/     fixed question set
searxng/    private search instance                 docs/      practices, models, fixes
```

Models, binaries, the job database and logs live in `~/.local/share/ai-deep-research/`.
