"""Environment checks."""

import hashlib
import shutil
import subprocess

import httpx

from .config import data_dir, load_config, load_models, model_path, secret
from .search import SearchError, fallback, searxng
from .server import available_gb, llama_binary, port_in_use


def checks(verify_hashes: bool = False):
    """Yield (status, name, detail) where status is ok, warn or fail."""
    cfg = load_config()
    try:
        out = subprocess.run(
            [llama_binary(), "--list-devices"], capture_output=True, text=True, timeout=60
        )
        devices = [x.strip() for x in out.stdout.splitlines() if "Vulkan" in x and ":" in x]
        devices = [d for d in devices if not d.startswith("Available")]
        yield (
            "ok" if devices else "warn",
            "llama.cpp GPU",
            "; ".join(devices) or "no Vulkan device; models will run on CPU only",
        )
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        yield "fail", "llama.cpp", str(exc)

    models = load_models()
    for name, profile in cfg["profiles"].items():
        spec = models[profile["model"]]
        path = model_path(profile["model"])
        optional = name == "deep-alt"
        if not path.exists() or path.stat().st_size != spec["size"]:
            yield (
                "warn" if optional else "fail",
                f"model ({name})",
                f"missing: scripts/download-models.py {profile['model']}",
            )
            continue
        if verify_hashes:
            with path.open("rb") as f:
                good = hashlib.file_digest(f, "sha256").hexdigest() == spec["sha256"]
            yield (
                "ok" if good else "fail",
                f"model ({name})",
                "checksum ok" if good else "checksum MISMATCH",
            )
        else:
            yield "ok", f"model ({name})", spec["file"]
        free = available_gb()
        if free < profile["min_free_gb"]:
            yield (
                "warn",
                f"memory ({name})",
                f"{free:.1f} GB RAM+VRAM free now, needs {profile['min_free_gb']} GB",
            )

    with httpx.Client(timeout=60, trust_env=False) as client:
        try:
            found = searxng.search(client, cfg["search"]["searxng_url"], "open source software", 10)
            detail = f"{len(found)} results"
            response = client.get(
                f"{cfg['search']['searxng_url']}/search",
                params={"q": "open source software", "format": "json"},
            )
            blocked = response.json().get("unresponsive_engines") or []
            if blocked:
                detail += "; blocked engines: " + ", ".join(f"{e[0]} ({e[1]})" for e in blocked)
            yield "ok" if found and not blocked else "warn", "SearXNG", detail
        except (SearchError, httpx.HTTPError, ValueError) as exc:
            yield "fail", "SearXNG", f"{exc} (start it: scripts/start-searxng.sh)"

    names = fallback.configured(cfg["search"]["fallback"])
    yield "ok", "cloud search fallback", ", ".join(names) if names else "off (no keys set)"
    yield "ok", "OpenAlex key", "set" if secret("OPENALEX_API_KEY") else "not set (optional)"

    port = cfg["server"]["port"]
    yield (
        "warn" if port_in_use(port) else "ok",
        f"port {port}",
        "in use (fine if a job is running)" if port_in_use(port) else "free",
    )
    disk = shutil.disk_usage(data_dir()).free / 1e9
    yield "ok" if disk > 5 else "warn", "disk", f"{disk:.0f} GB free"
    for tool in ("systemd-inhibit", "notify-send"):
        yield "ok" if shutil.which(tool) else "warn", tool, shutil.which(tool) or "not found"
