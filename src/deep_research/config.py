"""Configuration, paths and secrets."""

import os
import tomllib
from datetime import datetime
from pathlib import Path

ROOT = Path(os.environ.get("DEEP_RESEARCH_ROOT", Path(__file__).resolve().parents[2]))


def data_dir() -> Path:
    default = Path.home() / ".local/share/ai-deep-research"
    path = Path(os.environ.get("DEEP_RESEARCH_DATA", default))
    path.mkdir(parents=True, exist_ok=True)
    return path


def reports_dir() -> Path:
    path = ROOT / "reports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_config() -> dict:
    return tomllib.loads((ROOT / "config/research.toml").read_text())


def load_models() -> dict:
    return tomllib.loads((ROOT / "config/models.toml").read_text())["models"]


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
