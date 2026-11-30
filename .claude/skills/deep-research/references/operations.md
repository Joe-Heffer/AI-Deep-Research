# Operating jobs and the worker

Commands are `uv run research ...`. More detail is in `docs/troubleshooting.md`.

## Statuses

| Status | Meaning | Commands that apply |
|---|---|---|
| `queued` | Waiting for the worker, the night window or a retry delay | `pause`, `cancel`, `resume [--now]` |
| `running` | A step is in progress | `pause`, `cancel` (both act between steps) |
| `awaiting_approval` | Plan ready | `approve`, `cancel` |
| `paused`, `cancelled`, `failed` | Stopped, saved steps kept | `resume [--now]` |
| `done` | Report written | `show` |

The worker runs one job at a time and does not interrupt a running one. Order: `--now` jobs,
then overnight jobs while the window is open, then by age. A `deep` job still running at 08:00
continues the next night.

`resume` on a `queued` job clears a retry delay and its attempt count.

## When something is wrong

Start with `status ID` (stage, last error, recent events), then `doctor`. The model server log
is `~/.local/share/ai-deep-research/llama-server.log`.

| Symptom | Cause and action |
|---|---|
| Stays `queued`, no error | No worker (`systemctl --user status research-worker`), another job ahead, or a `deep` job waiting for 23:00 |
| "only X GB RAM+VRAM free" | Retries every 15 minutes. Ask the user to close applications, or queue it again on `day` |
| "no usable evidence was found" | **Do not just resume:** searches and fetches are saved, including empty and failed ones, so it replays them. Fix the cause (`doctor`, wording of queries) and queue a new job |
| Search errors, CAPTCHA, SearXNG down | Retried with backoff. `scripts/start-searxng.sh` if it is not running. Do not change the user's VPN |
| "OpenAlex: HTTPStatusError", arXiv warnings | Rate limiting; the job continues without that source |
| `failed` for another reason | Fix the cause, then `resume ID`; saved steps are reused |
| Many pages unread | Sites refuse the fetcher or need JavaScript. A new job with different queries may find other sources |
| Computer sluggish | Offer to `pause` the job |

A job keeps the budget it was created with. Changing `config/research.toml` does not alter it.

## Ask the user first

- Stopping or restarting the worker, or removing services. `bench` and `eval-judge` need it
  stopped.
- `cancel` on any job, or `--now` on a `deep` job.
- Editing `.env`, `config/`, `prompts/` or pipeline code in the worker's checkout while jobs
  are unfinished. Prompts are read at every model call and changed step keys or result shapes
  break half-finished jobs.
- Downloading models (many GB).

Use the CLI instead of writing to the job database. Port 8080 belongs to another project; the
model server uses 8090 and SearXNG 8888. API keys go only in `.env`.
