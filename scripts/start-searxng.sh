#!/usr/bin/env bash
# Create a local secret on first use, then start SearXNG on http://127.0.0.1:8888
set -euo pipefail
dir="$(cd "$(dirname "$0")/../searxng" && pwd)"
if [[ ! -f "$dir/.env" ]]; then
  (umask 077; printf 'SEARXNG_SECRET=%s\n' "$(python3 -c 'import secrets; print(secrets.token_hex(32))')" > "$dir/.env")
fi
docker compose --project-directory "$dir" -f "$dir/compose.yaml" up -d "$@"
