#!/usr/bin/env python3
"""Download pinned GGUF files with resume and checksum verification (stdlib + curl).

usage: scripts/download-models.py qwen35-9b gemma4-26b
"""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DEEP_RESEARCH_DATA", Path.home() / ".local/share/ai-deep-research"))


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main(names: list[str]) -> int:
    sys.path.insert(0, str(REPO / "src"))
    from deep_research.config import load_models  # stdlib only, so no venv is needed

    models = load_models()
    if not names or any(n not in models for n in names):
        print(__doc__, "available:", ", ".join(models))
        return 2
    dest_dir = DATA / "models"
    dest_dir.mkdir(parents=True, exist_ok=True)
    for name in names:
        m = models[name]
        dest = dest_dir / m["file"]
        if dest.exists():
            print(f"{name}: already present")
            continue
        part = dest.with_name(dest.name + ".part")
        have = part.stat().st_size if part.exists() else 0
        free = shutil.disk_usage(dest_dir).free
        if free < m["size"] - have + 5 * 10**9:
            print(f"{name}: not enough disk space (keeping 5 GB spare)")
            return 1
        url = f"https://huggingface.co/{m['repo']}/resolve/{m['revision']}/{m['file']}"
        if have < m["size"]:
            print(f"{name}: downloading {m['size'] / 1e9:.1f} GB", flush=True)
            subprocess.run(
                [
                    "curl",
                    "-fL",
                    "--retry",
                    "20",
                    "--retry-all-errors",
                    "-C",
                    "-",
                    "--no-progress-meter",
                    "-o",
                    str(part),
                    url,
                ],
                check=True,
            )
        if sha256(part) != m["sha256"]:
            print(f"{name}: checksum mismatch, delete {part} and retry")
            return 1
        part.rename(dest)
        print(f"{name}: verified")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
