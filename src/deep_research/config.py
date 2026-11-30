"""Configuration, paths and secrets."""

import os
import tomllib
from datetime import datetime
from pathlib import Path

ROOT = Path(os.environ.get("DEEP_RESEARCH_ROOT", Path(__file__).resolve().parents[2]))
CONFIG_DIR = ROOT / "config"


def data_dir() -> Path:
    default = Path.home() / ".local/share/ai-deep-research"
    path = Path(os.environ.get("DEEP_RESEARCH_DATA", default))
    path.mkdir(parents=True, exist_ok=True)
    return path


def reports_dir() -> Path:
    path = ROOT / "reports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def merge(base: dict, override: dict) -> dict:
    """Merge tables key by key; any other value in `override` replaces the one in `base`."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_layered(name: str) -> dict:
    """Read config/NAME.default.toml, then apply the optional local config/NAME.toml."""
    settings = tomllib.loads((CONFIG_DIR / f"{name}.default.toml").read_text())
    local = CONFIG_DIR / f"{name}.toml"
    if local.exists():
        settings = merge(settings, tomllib.loads(local.read_text()))
    return settings


def load_config() -> dict:
    return load_layered("research")


def load_models() -> dict:
    return load_layered("models")["models"]


def model_path(name: str) -> Path:
    return data_dir() / "models" / load_models()[name]["file"]


def secret(name: str) -> str:
    """Read an optional key from the environment or .env."""
    if value := os.environ.get(name):
        return value
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name:
                return value.strip().strip("\"'")
    return ""


def in_window(window: str, now: datetime | None = None) -> bool:
    """True if `now` falls in an "HH:MM-HH:MM" window, which may cross midnight."""
    start, end = (datetime.strptime(p.strip(), "%H:%M").time() for p in window.split("-"))
    current = (now or datetime.now()).time()
    if start <= end:
        return start <= current < end
    return current >= start or current < end
