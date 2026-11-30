#!/usr/bin/env bash
# Install the pinned llama.cpp Vulkan build under the data directory (no root needed).
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
data="${DEEP_RESEARCH_DATA:-$HOME/.local/share/ai-deep-research}"
read -r tag url sha < <(PYTHONPATH="$repo/src" python3 -P -c '
from deep_research.config import load_layered
c = load_layered("models")["llama_cpp"]
print(c["tag"], c["url"], c["sha256"])')
dest="$data/llama.cpp/$tag"
if [[ ! -x "$dest/llama-server" ]]; then
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  curl -fL --retry 5 -o "$tmp/llama.tar.gz" "$url"
  echo "$sha  $tmp/llama.tar.gz" | sha256sum -c -
  mkdir -p "$tmp/x" "$dest"
  tar -xzf "$tmp/llama.tar.gz" -C "$tmp/x"
  server="$(find "$tmp/x" -type f -name llama-server -print -quit)"
  [[ -n "$server" ]] || { echo "llama-server not found in archive" >&2; exit 1; }
  cp -a "$(dirname "$server")/." "$dest/"
fi
ln -sfn "$tag" "$data/llama.cpp/current"
echo "llama.cpp $tag installed in $dest"
