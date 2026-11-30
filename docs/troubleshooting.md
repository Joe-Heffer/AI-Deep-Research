# Troubleshooting

Start with `uv run research doctor` and `uv run research status ID`.
Model server output is in `~/.local/share/ai-deep-research/llama-server.log`.

| Symptom | What to do |
|---|---|
| Job stays `queued` | Is a worker running? `systemctl --user status research-worker`. Overnight profiles wait for the window; `research resume ID --now` overrides. |
| "only X GB RAM+VRAM free" | Close applications (browsers especially), or use `--profile day`. The worker retries every 15 minutes. |
| Search errors or CAPTCHAs | Shared VPN addresses are often challenged. `doctor` lists blocked engines. Wait, change VPN server yourself, or add a Brave/Tavily key to `.env`. |
| "OpenAlex: HTTPStatusError" | Anonymous OpenAlex searches are rate limited at busy times. The job carries on without it. A free key in `.env` (`OPENALEX_API_KEY`) avoids this, but identifies you to OpenAlex. |
| "SearXNG: ConnectError" | `scripts/start-searxng.sh`. If Docker is not started at boot: `sudo systemctl enable --now docker`. |
| llama-server exits on startup | Read the log. Try fewer GPU layers: add `"--n-gpu-layers", "20"` to the profile's `server_args` in `config/research.toml` (include the default flags; the list is replaced whole). |
| Vulkan crash on this Polaris GPU | A community guide for Windows suggests `GGML_VK_ALLOW_GRAPHICS_QUEUE=1`. It was not needed on the reference machine. |
| Computer sluggish during jobs | Use the `day` profile, set a lower `--threads` in `server_args`, or pause: `research pause ID`. |
| Job `failed` | Fix the cause, then `research resume ID`. Finished steps are not repeated. |
| Poor report | Try `--approve` and edit the plan, a bigger `--budget`, or the `deep` profile. |

Stop everything:

```bash
scripts/install-services.sh --remove
docker compose --project-directory searxng -f searxng/compose.yaml down
```

Delete models and job data: remove `~/.local/share/ai-deep-research/`.
