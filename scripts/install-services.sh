#!/usr/bin/env bash
# Install and start the background worker as a systemd user service.
# Remove with: scripts/install-services.sh --remove
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
names=(research-searxng.service research-worker.service)
if [[ "${1:-}" == "--remove" ]]; then
  systemctl --user disable --now "${names[@]}" || true
  for name in "${names[@]}"; do rm -f "$units/$name"; done
  systemctl --user daemon-reload
  echo "removed (the SearXNG container keeps running; see docs/troubleshooting.md)"
  exit 0
fi
[[ -x "$repo/.venv/bin/research" ]] || { echo "run 'uv sync' first" >&2; exit 1; }
mkdir -p "$units"
for name in "${names[@]}"; do
  sed "s|@REPO@|$repo|g" "$repo/systemd/$name" > "$units/$name"
done
systemctl --user daemon-reload
systemctl --user enable --now "${names[@]}"
systemctl --user --no-pager status research-worker.service | head -5
echo "logs: journalctl --user -u research-worker -f"
